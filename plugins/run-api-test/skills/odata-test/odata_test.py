#!/usr/bin/env python3
"""OData API test runner for Implico SAP systems (OID / OKE) - a Postman replacement.

Reads JSON test files, runs their steps against OData services and reports
PASS/FAIL per step. Python 3 standard library only.

Systems (profiles) come from systems.json next to this script and can be
extended or overridden by
  ~/.config/sap-api-test/systems.json   (personal)
  $SAP_API_TEST_SYSTEMS                  (path to a JSON file)
A profile: {"url": "http://OIDCLNT200.dest", "client": "200", "language": "EN",
            "allowWrite": true, "insecure": false, "auth": "basic", "description": "..."}

Choosing the system: --system NAME, else "system" in the test file,
else $SAP_API_TEST_DEFAULT_SYSTEM.

Credentials, NAME in upper case, from the shell or from the credentials file
~/.config/sap-api-test/credentials.env (KEY=VALUE lines, chmod 600; the shell wins;
other file: --env-file PATH or $SAP_API_TEST_ENV_FILE):
  SAP_<NAME>_USER / SAP_<NAME>_PASSWORD   e.g. SAP_OID200_USER
  SAP_USER / SAP_PASSWORD                 fallback for all systems
  SAP_<NAME>_URL                          optional URL override
BAS destinations (http://<DEST>.dest) work only in SAP Business Application Studio.
Elsewhere (e.g. VS Code on a laptop) the runner uses the profile's "directUrl";
SAP_API_TEST_BAS=1/0 overrides the BAS detection.
  SAP_<NAME>_AUTH=none                    send no Authorization header (BAS destination with
                                          its own credentials; also "auth": "none" in the profile)
  SAP_<NAME>_INSECURE=1                   do not verify the TLS certificate
NO_COLOR set = plain output without colors.

Built-in variable: {runId} = yyyymmddHHMMSS of the run (unless the file defines it).

Usage:
  odata_test.py --systems                   list the system profiles
  odata_test.py FILE|DIR [...]              run one or more test files; DIR = all *.json in it
  odata_test.py FILE --list [--verbose]     show the plan (with query/headers/body), no network call
  odata_test.py FILE --read-only            run only read steps (write steps skipped)
  odata_test.py FILE --allow-write          run all steps incl. POST/PATCH/PUT/DELETE
  odata_test.py FILE --system NAME          run against another system profile
  odata_test.py FILE --only NAME[,NAME]     run only the named steps (one file only)
  odata_test.py FILE --no-cleanup           keep created data (only when the user asks for it)
  odata_test.py FILE --verbose              print request and response of every step
  odata_test.py FILE --env-file PATH        credentials file instead of the default one
  odata_test.py FILE --json-out PATH        also write the result as JSON
  odata_test.py FILE --html-out PATH        also write the test viewer (Postman-like HTML page)
  odata_test.py FILE --junit-out PATH       also write a JUnit XML report (CI, Jira/Xray)

Exit codes: 0 all passed, 1 a step failed, 2 usage/config error (also an invalid test file
            or writes on a read-only system), 3 write steps but neither --allow-write nor --read-only.
"""
import argparse
import base64
import glob
import html
import http.cookiejar
import json
import os
import re
import ssl
import stat
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

WRITE_METHODS = {"POST", "PATCH", "PUT", "MERGE", "DELETE"}
HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_DIR = os.path.expanduser("~/.config/sap-api-test")
DEFAULT_ENV_FILE = os.path.join(CONFIG_DIR, "credentials.env")
VAR_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
BODY_LIMIT = 200_000          # characters of a response body kept for the report
SECRET_HEADERS = {"authorization", "x-csrf-token"}
DROP_HEADERS = {"cookie", "set-cookie"}

SUITE_KEYS = {"$schema", "name", "system", "description", "service", "stopOnFailure", "variables", "steps", "cleanup"}
STEP_KEYS = {"name", "description", "method", "path", "query", "headers", "body", "expect", "capture"}
EXPECT_KEYS = {"status", "contains", "notContains", "headers", "json", "maxMs"}
JSON_KEYS = {"path", "exists", "equals", "notEquals", "minLength", "length", "notEmpty",
             "matches", "type", "greaterThan", "lessThan"}
METHODS = {"GET", "HEAD"} | WRITE_METHODS
JSON_TYPES = {"string": str, "boolean": bool, "array": list, "object": dict, "null": type(None)}

IN_BAS = (os.environ.get("SAP_API_TEST_BAS") == "1" or
          (os.environ.get("SAP_API_TEST_BAS") != "0" and bool(os.environ.get("WS_BASE_URL") or os.environ.get("H2O_URL"))))


def setup_hint():
    example = os.path.join(HERE, "credentials.env.example")
    if os.name == "nt":
        cmds = f'  mkdir "{CONFIG_DIR}"\n  copy "{example}" "{DEFAULT_ENV_FILE}"'
    else:
        cmds = f"  mkdir -p {CONFIG_DIR}\n  cp {example} {DEFAULT_ENV_FILE}\n  chmod 600 {DEFAULT_ENV_FILE}"
    return ("Set up the credentials once in a file that only you can read:\n" + cmds +
            "\nThen fill in the lines for your systems in the editor, e.g. SAP_OID200_USER=... and "
            "SAP_OID200_PASSWORD=...\n(do not type the password into a shell command, it lands in the history).")


if os.name == "nt":
    os.system("")                      # switches the Windows console to ANSI escape codes (colors)
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(errors="replace")   # cp1252 consoles: no crash on characters they cannot show
    except (AttributeError, ValueError):
        pass

USE_COLOR = sys.stdout.isatty() and not os.environ.get("NO_COLOR")
COLORS = {"PASS": "32", "FAIL": "31", "SKIP": "33", "WRITE": "35", "dim": "2", "bold": "1"}


def paint(text, key):
    return f"\033[{COLORS[key]}m{text}\033[0m" if USE_COLOR else text


# ---------------------------------------------------------------- helpers
def die(msg, code=2):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def warn(msg):
    print(paint(f"WARNING: {msg}", "SKIP"), file=sys.stderr)


def subst(value, variables, missing):
    """Replace {var} in strings, recursively in dicts/lists."""
    if isinstance(value, str):
        whole = VAR_RE.fullmatch(value)
        if whole and whole.group(1) in variables:
            return variables[whole.group(1)]   # keep the original type (number, bool)

        def repl(m):
            name = m.group(1)
            if name in variables:
                return str(variables[name])
            missing.add(name)
            return m.group(0)
        return VAR_RE.sub(repl, value)
    if isinstance(value, dict):
        return {k: subst(v, variables, missing) for k, v in value.items()}
    if isinstance(value, list):
        return [subst(v, variables, missing) for v in value]
    return value


def get_path(data, path):
    """Dotted path with numeric list indices: value.0.TransactionNumber"""
    cur = data
    for part in path.split(".") if path else []:
        if isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                raise KeyError(path)
        elif isinstance(cur, dict) and part in cur:
            cur = cur[part]
        else:
            raise KeyError(path)
    return cur


def is_write(step):
    return step.get("method", "GET").upper() in WRITE_METHODS


def as_number(v):
    """OData may send decimals as strings (IEEE754Compatible); compare them as numbers."""
    if isinstance(v, bool):
        raise ValueError
    return float(v)


def type_ok(v, want):
    if want == "number":
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if want == "integer":
        return isinstance(v, int) and not isinstance(v, bool)
    return isinstance(v, JSON_TYPES[want])


def mask(headers):
    """Headers for logs and reports: secrets masked, cookies dropped."""
    out = {}
    for k, v in headers.items():
        if k.lower() in DROP_HEADERS:
            continue
        out[k] = "***" if k.lower() in SECRET_HEADERS and v not in ("Fetch", "Required", "required") else v
    return out


def indent(text, prefix):
    return "\n".join(prefix + line for line in text.splitlines())


def pretty(text):
    try:
        return json.dumps(json.loads(text), indent=2, ensure_ascii=False)
    except (ValueError, TypeError):
        return text


def validate(suite):
    """Catch typos in the test file before anything is sent (e.g. 'minlength' would be ignored silently)."""
    errs = []
    if not isinstance(suite, dict):
        return ["the file must contain a JSON object"]
    errs += [f"unknown top-level key {k!r}" for k in suite.keys() - SUITE_KEYS]
    if not suite.get("service"):
        errs.append("'service' is missing")
    names = set()
    for group in ("steps", "cleanup"):
        for i, s in enumerate(suite.get(group, [])):
            where = f"{group}[{i}] {s.get('name', '?')!r}"
            if not s.get("name"):
                errs.append(f"{where}: 'name' is missing")
            elif s["name"] in names:
                errs.append(f"{where}: duplicate step name")
            names.add(s.get("name"))
            errs += [f"{where}: unknown key {k!r}" for k in s.keys() - STEP_KEYS]
            if s.get("method", "GET").upper() not in METHODS:
                errs.append(f"{where}: unknown method {s.get('method')!r}")
            exp = s.get("expect") or {}
            errs += [f"{where}: unknown expect key {k!r}" for k in exp.keys() - EXPECT_KEYS]
            for a in exp.get("json", []):
                if "path" not in a:
                    errs.append(f"{where}: json check without 'path'")
                errs += [f"{where}: unknown json check {k!r} (path {a.get('path')!r})" for k in a.keys() - JSON_KEYS]
                if "type" in a and a["type"] not in set(JSON_TYPES) | {"number", "integer"}:
                    errs.append(f"{where}: unknown type {a['type']!r}")
                if "matches" in a:
                    try:
                        re.compile(a["matches"])
                    except re.error as e:
                        errs.append(f"{where}: invalid regex {a['matches']!r}: {e}")
    return errs


# ---------------------------------------------------------------- environment
def load_env_file(path):
    """KEY=VALUE lines ('export ' prefix and quotes allowed). Shell variables win over the file."""
    mode = os.stat(path).st_mode
    if os.name != "nt" and mode & (stat.S_IRWXG | stat.S_IRWXO):   # Windows has no Unix permission bits
        warn(f"{path} can be read by other users; run: chmod 600 {path}")
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].lstrip()
            key, sep, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if not sep or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
                die(f"{path} line {n}: expected KEY=VALUE")
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                value = value[1:-1]
            os.environ.setdefault(key, value)


def load_systems():
    systems = {}
    files = [os.path.join(HERE, "systems.json"), os.path.join(CONFIG_DIR, "systems.json")]
    if os.environ.get("SAP_API_TEST_SYSTEMS"):
        files.append(os.environ["SAP_API_TEST_SYSTEMS"])
    for path in files:
        if not os.path.isfile(path):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError) as e:
            die(f"cannot read systems file {path}: {e}")
        for name, prof in data.get("systems", {}).items():
            systems.setdefault(name.lower(), {}).update(prof)
    return systems


def load_credentials(env_file_arg):
    path = os.path.expanduser(env_file_arg or os.environ.get("SAP_API_TEST_ENV_FILE") or DEFAULT_ENV_FILE)
    if os.path.isfile(path):
        load_env_file(path)
        return path
    if env_file_arg:
        die(f"credentials file not found: {path}")
    return None


def is_destination(url):
    return (urllib.parse.urlsplit(url).hostname or "").endswith(".dest")


def connection(sys_name, prof):
    """Connection settings of one system; returns (conn, error, error_is_about_credentials)."""
    up = sys_name.upper()
    auth = (os.environ.get(f"SAP_{up}_AUTH") or prof.get("auth") or "basic").lower()
    if auth not in ("basic", "none"):
        return None, f"{sys_name}: auth must be 'basic' or 'none', not {auth!r}", False
    user = os.environ.get(f"SAP_{up}_USER") or os.environ.get("SAP_USER")
    password = os.environ.get(f"SAP_{up}_PASSWORD") or os.environ.get("SAP_PASSWORD")
    if auth == "basic" and not (user and password):
        return None, f"{sys_name}: set SAP_{up}_USER and SAP_{up}_PASSWORD (or SAP_USER / SAP_PASSWORD)", True
    base = (os.environ.get(f"SAP_{up}_URL") or prof.get("url") or "").rstrip("/")
    if not base:
        return None, f"{sys_name}: no url in the profile and SAP_{up}_URL not set", False
    if not os.environ.get(f"SAP_{up}_URL") and is_destination(base) and not IN_BAS:
        if not prof.get("directUrl"):
            return None, (f"{sys_name}: {base} is a BAS destination and works only in SAP Business Application "
                          f"Studio; set SAP_{up}_URL to the system's host, e.g. https://host:port "
                          f"(in the credentials file or the shell), or add \"directUrl\" to the profile"), False
        base = prof["directUrl"].rstrip("/")
    return {
        "system": sys_name,
        "base": base,
        "client": str(prof.get("client") or ""),
        "language": prof.get("language") or "",
        "insecure": bool(prof.get("insecure")) or os.environ.get(f"SAP_{up}_INSECURE") == "1",
        "auth": "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode() if auth == "basic" else None,
        "user": user if auth == "basic" else None,
    }, None, False


# ---------------------------------------------------------------- client
class Client:
    def __init__(self, conn, service):
        self.base = conn["base"]
        self.service = "/" + service.strip("/") + "/"
        self.client = conn["client"]
        self.language = conn["language"]
        self.auth = conn["auth"]
        self.csrf = None
        ctx = ssl.create_default_context()
        if conn["insecure"]:
            ctx.check_hostname = False
            ctx.verify_mode = ssl.CERT_NONE
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()),
            urllib.request.HTTPSHandler(context=ctx),
        )

    def url(self, path, query):
        if path.startswith("/"):
            full = self.base + path          # absolute path on the server
        else:
            full = self.base + self.service + path
        params = dict(query or {})
        if self.client:
            params.setdefault("sap-client", self.client)
        if self.language:
            params.setdefault("sap-language", self.language)
        sep = "&" if "?" in full else "?"
        # quote (not quote_plus): a space becomes %20, so "$filter": "A eq 1" works as written
        return full + sep + urllib.parse.urlencode(params, safe="$,()'=:", quote_via=urllib.parse.quote)

    def send(self, method, path, query=None, headers=None, body=None, verbose=False):
        hdrs = {"Authorization": self.auth} if self.auth else {}
        hdrs["Accept"] = "application/xml" if path.split("?")[0].endswith("$metadata") else "application/json"
        data = None
        if body is not None:
            data = json.dumps(body).encode() if not isinstance(body, str) else body.encode()
            hdrs["Content-Type"] = "application/json"
        if method in WRITE_METHODS and self.csrf:
            hdrs["X-CSRF-Token"] = self.csrf
        hdrs.update(headers or {})
        url = self.url(path, query)
        if verbose:
            print(paint(f"      > {method} {url}", "dim"))
            for k, v in hdrs.items():
                if k.lower() in ("authorization", "x-csrf-token") and v != "Fetch":
                    v = "***"
                print(paint(f"      > {k}: {v}", "dim"))
            if body is not None:
                shown = body if isinstance(body, str) else json.dumps(body, indent=2, ensure_ascii=False)
                print(paint(indent(shown, "      > "), "dim"))
        req = urllib.request.Request(url, data=data, method=method, headers=hdrs)
        start = time.time()
        try:
            resp = self.opener.open(req, timeout=120)
            status, rh, raw = resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as e:
            status, rh, raw = e.code, e.headers, e.read()
        ms = int((time.time() - start) * 1000)
        text = raw.decode("utf-8", errors="replace")
        self.last = {
            "request": {"method": method, "url": url, "headers": mask(hdrs), "body": body},
            "response": {"status": status, "ms": ms, "headers": mask(dict(rh.items())),
                         "body": text[:BODY_LIMIT], "size": len(text), "truncated": len(text) > BODY_LIMIT},
        }
        if verbose:
            print(paint(f"      < HTTP {status} ({ms} ms)", "dim"))
            for k in ("Content-Type", "ETag", "Location", "sap-messages"):
                if rh.get(k):
                    print(paint(f"      < {k}: {rh.get(k)}", "dim"))
            if text:
                print(paint(indent(pretty(text)[:2000], "      < "), "dim"))
        return status, rh, text, ms

    def fetch_csrf(self, verbose=False):
        status, rh, _, _ = self.send("GET", "", headers={"X-CSRF-Token": "Fetch"}, verbose=verbose)
        token = rh.get("x-csrf-token")
        if not token:
            raise RuntimeError(f"no CSRF token (HTTP {status})")
        self.csrf = token


# ---------------------------------------------------------------- checks
def check(exp, status, headers, text, ms=0):
    exp = exp or {}
    errors = []
    want = exp.get("status")
    if want is not None:
        allowed = want if isinstance(want, list) else [want]
        if status not in allowed:
            errors.append(f"status {status}, expected {allowed}")
    if "maxMs" in exp and ms > exp["maxMs"]:
        errors.append(f"took {ms} ms, limit {exp['maxMs']} ms")
    for s in exp.get("contains", []):
        if s not in text:
            errors.append(f"body does not contain {s!r}")
    for s in exp.get("notContains", []):
        if s in text:
            errors.append(f"body contains {s!r}")
    for name, sub in exp.get("headers", {}).items():
        val = headers.get(name)
        if val is None or sub not in val:
            errors.append(f"header {name}={val!r}, expected to contain {sub!r}")
    if exp.get("json"):
        try:
            doc = json.loads(text)
        except ValueError:
            errors.append("response is not JSON")
            doc = None
        for a in exp["json"] if doc is not None else []:
            errors += check_json(doc, a)
    return errors


def check_json(doc, a):
    p = a["path"]
    try:
        v = get_path(doc, p)
    except KeyError:
        return [f"{p}: missing"] if a.get("exists", True) else []
    errors = []
    if a.get("exists") is False:
        errors.append(f"{p}: exists but should not")
    if "equals" in a and v != a["equals"]:
        errors.append(f"{p}: {v!r} != {a['equals']!r}")
    if "notEquals" in a and v == a["notEquals"]:
        errors.append(f"{p}: is {v!r}, should not be")
    has_len = hasattr(v, "__len__") and not isinstance(v, (int, float))
    if "length" in a and (not has_len or len(v) != a["length"]):
        errors.append(f"{p}: length {len(v) if has_len else 'n/a'}, expected {a['length']}")
    if "minLength" in a and (not has_len or len(v) < a["minLength"]):
        errors.append(f"{p}: length {len(v) if has_len else 'n/a'}, expected >= {a['minLength']}")
    if a.get("notEmpty") and v in (None, "", [], {}):
        errors.append(f"{p}: empty")
    if "matches" in a and (v is None or not re.search(a["matches"], str(v))):
        errors.append(f"{p}: {v!r} does not match /{a['matches']}/")
    if "type" in a and not type_ok(v, a["type"]):
        errors.append(f"{p}: type {type(v).__name__}, expected {a['type']}")
    for key, op, sym in (("greaterThan", lambda x, y: x > y, ">"), ("lessThan", lambda x, y: x < y, "<")):
        if key in a:
            try:
                if not op(as_number(v), as_number(a[key])):
                    errors.append(f"{p}: {v!r} is not {sym} {a[key]!r}")
            except (TypeError, ValueError):
                errors.append(f"{p}: {v!r} is not a number")
    return errors


def capture(step, headers, text, variables):
    caps = step.get("capture", {})
    got = {}
    if not caps:
        return [], got
    errors = []
    doc = None
    for var, src in caps.items():
        if src == "@etag":
            val = headers.get("ETag")
            if val is None:                     # $expand responses carry it in the body only
                try:
                    val = (json.loads(text) or {}).get("@odata.etag")
                except (ValueError, AttributeError):
                    val = None
        elif src.startswith("@header:"):
            val = headers.get(src[len("@header:"):])
        else:
            if doc is None:
                try:
                    doc = json.loads(text)
                except ValueError:
                    doc = {}
            try:
                val = get_path(doc, src)
            except KeyError:
                val = None
        if val is None:
            errors.append(f"capture {var} <- {src}: not found")
        else:
            variables[var] = val
            got[var] = val
    return errors, got


# ---------------------------------------------------------------- run
def network_hint(e):
    """Add the likely fix to network and TLS errors."""
    text = str(e)
    if "CERTIFICATE_VERIFY_FAILED" in text:
        return text + " (the company CA is not trusted by this Python; install it, or set SAP_<NAME>_INSECURE=1)"
    if isinstance(e, (urllib.error.URLError, OSError)) and not isinstance(e, urllib.error.HTTPError):
        where = "BAS destination / proxy" if IN_BAS else "VPN or company network"
        return text + f" (host not reachable: check the {where} and the URL)"
    return text


def run_suite(plan, conn, args):
    suite, steps, cleanup = plan["suite"], plan["steps"], plan["cleanup"]
    cl = Client(conn, suite["service"])
    variables = {"runId": time.strftime("%Y%m%d%H%M%S")}
    variables.update(suite.get("variables", {}))
    results = []
    state = {"wrote": False}
    skipped_capture = set()   # variables that a skipped write step would have captured
    who = f"user {conn['user']}" if conn["user"] else "no Authorization header"
    print(paint(f"{suite.get('name')}  ({plan['file']})", "bold"))
    print(paint(f"System {conn['system']}: {conn['base']}, client {conn['client'] or '-'}, {who}", "dim"))

    def record(res, phase, step, method, path, msg, **extra):
        results.append({"phase": phase, "name": step.get("name", "?"), "description": step.get("description"),
                        "method": method, "path": path, "write": method in WRITE_METHODS, "result": res, **extra})
        print(f"{paint(res, res)}  {step.get('name', '?')}{msg}")

    def planned(step):
        """What a skipped step would have sent (placeholders not replaced)."""
        return {k: step[k] for k in ("path", "query", "headers", "body") if step.get(k) is not None}

    def run(step, phase):
        method = step.get("method", "GET").upper()
        if is_write(step) and not args.allow_write:
            skipped_capture.update(step.get("capture", {}).keys())
            record("SKIP", phase, step, method, step.get("path", ""), " (write step)",
                   reason="write step, --read-only", planned=planned(step), expect=step.get("expect"))
            return True
        missing = set()
        path = subst(step.get("path", ""), variables, missing)
        query = subst(step.get("query"), variables, missing)
        headers = subst(step.get("headers"), variables, missing)
        body = subst(step.get("body"), variables, missing)
        expect = subst(step.get("expect"), variables, missing)
        if missing and missing <= skipped_capture:
            reason = "needs " + ", ".join(sorted(missing)) + " from a skipped write step"
            record("SKIP", phase, step, method, step.get("path", ""), f" ({reason})",
                   reason=reason, planned=planned(step), expect=step.get("expect"))
            return True
        if missing:
            msg = "unknown variable(s): " + ", ".join(sorted(missing))
            record("FAIL", phase, step, method, step.get("path", ""), f": {msg}", errors=[msg],
                   planned=planned(step), expect=step.get("expect"))
            return False
        cl.last = None
        try:
            if method in WRITE_METHODS and cl.csrf is None:
                cl.fetch_csrf(args.verbose)
            status, rh, text, ms = cl.send(method, path, query, headers, body, args.verbose)
            if status == 403 and method in WRITE_METHODS and (rh.get("x-csrf-token") or "").lower() == "required":
                cl.fetch_csrf(args.verbose)
                status, rh, text, ms = cl.send(method, path, query, headers, body, args.verbose)
        except Exception as e:  # network / TLS / CSRF
            e = network_hint(e)
            record("FAIL", phase, step, method, path, f": {e}", errors=[str(e)],
                   request={"method": method, "url": cl.url(path, query), "headers": mask(headers or {}), "body": body},
                   expect=expect)
            return False
        if method in WRITE_METHODS:
            state["wrote"] = True
        cap_errors, captured = capture(step, rh, text, variables)
        errors = check(expect, status, rh, text, ms) + cap_errors
        res = "PASS" if not errors else "FAIL"
        record(res, phase, step, method, path, f": {method} {path} -> {status} ({ms} ms)",
               status=status, ms=ms, errors=errors, sapMessages=rh.get("sap-messages"),
               body=text[:2000] if errors else None, expect=expect, captured=captured,
               request=cl.last["request"], response=cl.last["response"])
        for e in errors:
            print(f"      - {e}")
        if errors and rh.get("sap-messages"):
            print(f"      sap-messages: {rh.get('sap-messages')}")
        if errors and text and not args.verbose:
            print("      body: " + text[:500].replace("\n", " "))
        return not errors

    start = time.time()
    ok = True
    for s in steps:
        if not run(s, "step"):
            ok = False
            if suite.get("stopOnFailure", True):
                break
    cleanup_skipped = bool(state["wrote"] and args.no_cleanup)
    if cleanup_skipped:
        print(paint("Cleanup skipped (--no-cleanup): created data stays in the system.", "SKIP"))
    elif state["wrote"]:
        for s in cleanup:
            ok = run(s, "cleanup") and ok
    report = {"file": plan["file"], "suite": suite.get("name"), "description": suite.get("description"),
              "system": conn["system"], "client": conn["client"], "baseUrl": conn["base"],
              "service": suite["service"], "ok": ok, "wrote": state["wrote"], "cleanupSkipped": cleanup_skipped,
              "durationMs": int((time.time() - start) * 1000), "results": results, "variables": variables}
    report["counts"] = {k: sum(r["result"] == k for r in results) for k in ("PASS", "FAIL", "SKIP")}
    print_summary(report)
    return report


# ---------------------------------------------------------------- console output
def table(head, rows, color_last=True):
    widths = [max(len(x) for x in col) for col in zip(head, *rows)]
    print(paint("  ".join(c.ljust(w) for c, w in zip(head, widths)).rstrip(), "bold"))
    print("  ".join("-" * w for w in widths))
    for row in rows:
        cells = "  ".join(c.ljust(w) for c, w in zip(row[:-1], widths[:-1]))
        last = paint(row[-1], row[-1]) if color_last else row[-1]
        print(f"{cells}  {last}")


def print_plan(plan, verbose):
    suite = plan["suite"]
    print(paint(f"Suite: {suite.get('name')}  ({plan['file']})", "bold"))
    prof = plan["profile"]
    print(f"System: {plan['system']} ({prof.get('url')}, client {prof.get('client')}"
          f"{'' if prof.get('allowWrite') else ', read-only'})")
    print(f"Service: {suite.get('service')}")
    if suite.get("description"):
        print(suite["description"])
    for label, group in (("step", plan["steps"]), ("cleanup", plan["cleanup"])):
        for s in group:
            tag = paint("WRITE", "WRITE") if is_write(s) else "read "
            print(f"  [{tag}] {label:7} {s.get('name')}: {s.get('method', 'GET').upper()} {s.get('path', '')}")
            if verbose:
                if s.get("description"):
                    print(f"            {s['description']}")
                for key in ("query", "headers", "body"):
                    if s.get(key) is not None:
                        print(indent(f"{key}: " + json.dumps(s[key], indent=2, ensure_ascii=False), "            "))
    print(f"{len(plan['writes'])} write step(s).")


def print_summary(rep):
    rows = []
    for i, r in enumerate(rep["results"], 1):
        call = f"{r.get('method', '')} {r.get('path', '')}".strip() or "-"
        if len(call) > 70:
            call = call[:67] + "..."
        rows.append((str(i), r["phase"], r["name"], call, str(r.get("status", "-")),
                     f"{r['ms']} ms" if "ms" in r else "-", r["result"]))
    print()
    table(("#", "Phase", "Step", "Call", "HTTP", "Time", "Result"), rows)
    c = rep["counts"]
    print()
    print(paint(f"{rep['suite']}: {c['PASS']} passed, {c['FAIL']} failed, {c['SKIP']} skipped "
                f"({rep['durationMs']} ms)", "PASS" if rep["ok"] else "FAIL"))
    print()


def print_overview(reports):
    rows = [(r["suite"], r["system"], str(r["counts"]["PASS"]), str(r["counts"]["FAIL"]), str(r["counts"]["SKIP"]),
             f"{r['durationMs']} ms", "PASS" if r["ok"] else "FAIL") for r in reports]
    print(paint("=== Overview", "bold"))
    table(("Suite", "System", "Passed", "Failed", "Skipped", "Time", "Result"), rows)
    bad = sum(not r["ok"] for r in reports)
    print()
    print(paint(f"{len(reports)} suite(s), {len(reports) - bad} passed, {bad} failed", "FAIL" if bad else "PASS"))


# ---------------------------------------------------------------- report files
def write_json(path, reports, started):
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"startedAt": started, "ok": all(r["ok"] for r in reports), "suites": reports},
                  f, indent=2, ensure_ascii=False)


def write_junit(path, reports, started):
    tot = lambda k: str(sum(r["counts"][k] for r in reports))
    root = ET.Element("testsuites", name="OData API tests", tests=str(sum(len(r["results"]) for r in reports)),
                      failures=tot("FAIL"), skipped=tot("SKIP"),
                      time=f"{sum(r['durationMs'] for r in reports) / 1000:.3f}")
    for rep in reports:
        ts = ET.SubElement(root, "testsuite", name=rep["suite"], tests=str(len(rep["results"])),
                           failures=str(rep["counts"]["FAIL"]), errors="0", skipped=str(rep["counts"]["SKIP"]),
                           time=f"{rep['durationMs'] / 1000:.3f}", timestamp=started.replace(" ", "T"),
                           hostname=rep["baseUrl"])
        props = ET.SubElement(ts, "properties")
        for k, v in (("file", rep["file"]), ("service", rep["service"]), ("system", rep["system"]),
                     ("sap-client", rep["client"])):
            ET.SubElement(props, "property", name=k, value=v)
        for r in rep["results"]:
            tc = ET.SubElement(ts, "testcase", classname=f"{rep['suite']}.{r['phase']}", name=r["name"],
                               time=f"{r.get('ms', 0) / 1000:.3f}")
            if r["result"] == "FAIL":
                errs = r.get("errors") or ["failed"]
                detail = list(errs)
                if r.get("sapMessages"):
                    detail.append("sap-messages: " + r["sapMessages"])
                if r.get("body"):
                    detail.append("body: " + r["body"][:1000])
                ET.SubElement(tc, "failure", message=errs[0], type="AssertionError").text = "\n".join(detail)
            elif r["result"] == "SKIP":
                ET.SubElement(tc, "skipped", message=r.get("reason", ""))
            ET.SubElement(tc, "system-out").text = (
                f"{r.get('method', '')} {r.get('path', '')} -> HTTP {r.get('status', '-')}")
    ET.indent(root)
    ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


HTML_TEMPLATE = r"""<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>OData Test Viewer</title>
<style>
:root{--bg:#f6f6f3;--panel:#fff;--fg:#1c1c1a;--muted:#6a6a64;--line:#e2e1dc;--hover:#f0efea;--sel:#e8eefc;--sel-line:#3b5bdb;
--pass:#1f7a4d;--pass-bg:#e4f3ea;--fail:#b42318;--fail-bg:#fde8e6;--skip:#8a6100;--skip-bg:#fbf1d9;
--code:#f3f2ee;--key:#7a3e9d;--str:#1f7a4d;--num:#b35900;--bool:#3b5bdb;--null:#8a8a84;
--get:#1f7a4d;--post:#b35900;--patch:#7a3e9d;--put:#3b5bdb;--delete:#b42318;color-scheme:light}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#141413;--panel:#1d1d1b;--fg:#ebeae5;--muted:#a09f98;--line:#33322e;--hover:#262623;--sel:#232b40;--sel-line:#7c95f0;
--pass:#5fcf92;--pass-bg:#15301f;--fail:#ff8a80;--fail-bg:#3a1a17;--skip:#e8bd5b;--skip-bg:#33280f;
--code:#232320;--key:#d3a0f0;--str:#7fd6a2;--num:#f0a868;--bool:#93a8f5;--null:#8a8a84;
--get:#5fcf92;--post:#f0a868;--patch:#d3a0f0;--put:#93a8f5;--delete:#ff8a80;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#141413;--panel:#1d1d1b;--fg:#ebeae5;--muted:#a09f98;--line:#33322e;--hover:#262623;--sel:#232b40;--sel-line:#7c95f0;
--pass:#5fcf92;--pass-bg:#15301f;--fail:#ff8a80;--fail-bg:#3a1a17;--skip:#e8bd5b;--skip-bg:#33280f;
--code:#232320;--key:#d3a0f0;--str:#7fd6a2;--num:#f0a868;--bool:#93a8f5;--null:#8a8a84;
--get:#5fcf92;--post:#f0a868;--patch:#d3a0f0;--put:#93a8f5;--delete:#ff8a80;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.mono,code,pre{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
header{padding:14px 16px;border-bottom:1px solid var(--line);background:var(--panel);display:flex;flex-wrap:wrap;gap:8px 20px;align-items:center}
header h1{font-size:16px;margin:0}
header .meta{color:var(--muted);font-size:13px;display:flex;flex-wrap:wrap;gap:4px 14px}
.totals{display:flex;gap:6px;margin-left:auto;flex-wrap:wrap}
.badge{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.02em;padding:2px 7px;border-radius:999px;white-space:nowrap}
.PASS{color:var(--pass);background:var(--pass-bg)}.FAIL{color:var(--fail);background:var(--fail-bg)}.SKIP{color:var(--skip);background:var(--skip-bg)}
.layout{display:grid;grid-template-columns:minmax(260px,340px) 1fr;height:calc(100vh - 58px)}
aside{border-right:1px solid var(--line);background:var(--panel);overflow:auto;display:flex;flex-direction:column}
.tools{padding:10px;border-bottom:1px solid var(--line);display:flex;gap:6px;position:sticky;top:0;background:var(--panel);z-index:1}
.tools input{flex:1;min-width:0;padding:6px 9px;border:1px solid var(--line);border-radius:7px;background:var(--bg);color:var(--fg);font:inherit}
.tools select{padding:6px;border:1px solid var(--line);border-radius:7px;background:var(--bg);color:var(--fg);font:inherit}
.suite{padding:10px 12px 4px;font-weight:650;font-size:13px;display:flex;gap:6px;align-items:center;justify-content:space-between}
.suite small{display:block;color:var(--muted);font-weight:400;font-size:11.5px;word-break:break-all}
.step{display:grid;grid-template-columns:auto 1fr auto;gap:2px 8px;align-items:center;width:100%;text-align:left;border:0;border-left:3px solid transparent;
background:none;color:inherit;font:inherit;padding:7px 12px;cursor:pointer}
.step:hover{background:var(--hover)}.step.sel{background:var(--sel);border-left-color:var(--sel-line)}
.step .nm{font-size:13px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.step .sub{grid-column:2/4;color:var(--muted);font-size:11.5px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.m{font-size:10.5px;font-weight:800;min-width:44px}
.m-GET{color:var(--get)}.m-POST{color:var(--post)}.m-PATCH,.m-MERGE{color:var(--patch)}.m-PUT{color:var(--put)}.m-DELETE{color:var(--delete)}
main{overflow:auto;padding:16px}
.title{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin-bottom:4px}
.title h2{font-size:17px;margin:0}
.desc{color:var(--muted);margin:0 0 10px}
.urlbar{display:flex;gap:8px;align-items:flex-start;background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:9px 11px;margin-bottom:12px}
.urlbar code{flex:1;word-break:break-all;font-size:12.5px}
.facts{display:flex;flex-wrap:wrap;gap:6px 18px;color:var(--muted);font-size:13px;margin-bottom:12px}
.facts b{color:var(--fg);font-weight:600}
.tabs{display:flex;gap:2px;border-bottom:1px solid var(--line);margin-bottom:12px;overflow-x:auto}
.tab{border:0;background:none;color:var(--muted);font:inherit;font-weight:600;padding:8px 12px;cursor:pointer;border-bottom:2px solid transparent;white-space:nowrap}
.tab.on{color:var(--fg);border-bottom-color:var(--sel-line)}
.tab .n{font-size:11px;margin-left:4px;color:var(--muted)}
h3{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);margin:16px 0 6px;display:flex;justify-content:space-between;align-items:center}
.wrap{overflow-x:auto}
table.kv{border-collapse:collapse;width:100%;font-size:12.5px}
table.kv td{padding:5px 8px;border-bottom:1px solid var(--line);vertical-align:top;word-break:break-all}
table.kv td:first-child{width:32%;color:var(--muted);font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace}
pre{background:var(--code);border-radius:9px;padding:11px 12px;margin:0;font-size:12.5px;line-height:1.5;overflow:auto;max-height:70vh;white-space:pre-wrap;word-break:break-word}
.key{color:var(--key)}.str{color:var(--str)}.num{color:var(--num)}.bool{color:var(--bool)}.null{color:var(--null)}
.copy{border:1px solid var(--line);background:var(--panel);color:var(--muted);border-radius:6px;font:inherit;font-size:11.5px;padding:2px 8px;cursor:pointer;text-transform:none;letter-spacing:0}
.copy:hover{color:var(--fg)}
.note{color:var(--muted);font-size:13px}
.callout{border-radius:9px;padding:10px 12px;margin-bottom:12px;font-size:13px}
.callout.skip{background:var(--skip-bg);color:var(--skip)}.callout.fail{background:var(--fail-bg);color:var(--fail)}.callout.pass{background:var(--pass-bg);color:var(--pass)}
ul.err{margin:0;padding-left:18px}
.empty{color:var(--muted);padding:40px 0;text-align:center}
@media (max-width:800px){.layout{grid-template-columns:1fr;height:auto}aside{max-height:45vh;border-right:0;border-bottom:1px solid var(--line)}main{overflow:visible}}
</style>
<header>
  <h1>OData Test Viewer</h1>
  <div class="meta" id="meta"></div>
  <div class="totals" id="totals"></div>
</header>
<div class="layout">
  <aside>
    <div class="tools">
      <input id="q" type="search" placeholder="Filter steps, paths…" aria-label="Filter steps">
      <select id="f" aria-label="Result filter"><option value="">All</option><option>FAIL</option><option>PASS</option><option>SKIP</option><option value="WRITE">Writes</option></select>
    </div>
    <nav id="list"></nav>
  </aside>
  <main id="detail"></main>
</div>
<script type="application/json" id="data">__DATA__</script>
<script>
(function(){
const D = JSON.parse(document.getElementById('data').textContent);
const $ = id => document.getElementById(id);
const esc = s => String(s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/"/g,'&quot;');
const steps = [];
D.suites.forEach((s, si) => s.results.forEach((r, ri) => steps.push({si, ri, s, r})));
let sel = steps.findIndex(x => x.r.result === 'FAIL'); if (sel < 0) sel = 0;
let tab = null;

function hl(text){
  return text.replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;')
    .replace(/("(\\u[a-fA-F0-9]{4}|\\[^u]|[^\\"])*"(\s*:)?|\b(true|false)\b|\bnull\b|-?\d+(?:\.\d+)?(?:[eE][+\-]?\d+)?)/g, m => {
      let c = 'num';
      if (m[0] === '"') c = /:$/.test(m) ? 'key' : 'str';
      else if (m === 'true' || m === 'false') c = 'bool';
      else if (m === 'null') c = 'null';
      return '<span class="'+c+'">'+m+'</span>';
    });
}
function asText(v){
  if (v === undefined || v === null || v === '') return null;
  if (typeof v !== 'string') return JSON.stringify(v, null, 2);
  try { return JSON.stringify(JSON.parse(v), null, 2); } catch(e) { return v; }
}
let copyId = 0; const copies = {};
function block(title, v, extra){
  const t = asText(v);
  if (t === null) return '<h3>'+esc(title)+'</h3><p class="note">'+(extra || 'none')+'</p>';
  const id = 'c'+(copyId++); copies[id] = t;
  const isJson = typeof v !== 'string' || /^\s*[\[{]/.test(v);
  return '<h3>'+esc(title)+'<button class="copy" data-copy="'+id+'">Copy</button></h3>'
    + (extra ? '<p class="note">'+extra+'</p>' : '')
    + '<pre>'+(isJson ? hl(t) : esc(t))+'</pre>';
}
function kv(title, obj){
  const keys = obj ? Object.keys(obj) : [];
  if (!keys.length) return '<h3>'+esc(title)+'</h3><p class="note">none</p>';
  return '<h3>'+esc(title)+'</h3><div class="wrap"><table class="kv">'
    + keys.map(k => '<tr><td>'+esc(k)+'</td><td class="mono">'+esc(typeof obj[k] === 'string' ? obj[k] : JSON.stringify(obj[k]))+'</td></tr>').join('')
    + '</table></div>';
}
function queryOf(url){
  try { const u = new URL(url); const o = {}; u.searchParams.forEach((v,k) => o[k] = v); return o; } catch(e) { return null; }
}
function sizeOf(n){ return n > 1024 ? (n/1024).toFixed(1)+' KB' : n+' B'; }

function renderHeader(){
  $('meta').innerHTML = ['<span>'+esc(D.startedAt)+'</span>', '<span>'+esc(D.systems)+'</span>',
    '<span class="mono">'+esc(D.baseUrl)+'</span>'].join('');
  const t = {PASS:0, FAIL:0, SKIP:0}; steps.forEach(x => t[x.r.result]++);
  $('totals').innerHTML = ['PASS','FAIL','SKIP'].map(k => '<span class="badge '+k+'">'+t[k]+' '+k+'</span>').join('');
}
function renderList(){
  const q = $('q').value.trim().toLowerCase(), f = $('f').value;
  let html = '', last = -1;
  steps.forEach((x, i) => {
    const r = x.r;
    if (f === 'WRITE' ? !r.write : (f && r.result !== f)) return;
    if (q && !(r.name+' '+r.path+' '+r.method+' '+x.s.suite).toLowerCase().includes(q)) return;
    if (x.si !== last) {
      last = x.si;
      html += '<div class="suite"><div>'+esc(x.s.suite)+'<small>'+esc(x.s.file)+' · '+esc(x.s.system)+'</small></div><span class="badge '+(x.s.ok?'PASS':'FAIL')+'">'+(x.s.ok?'PASS':'FAIL')+'</span></div>';
    }
    html += '<button class="step'+(i===sel?' sel':'')+'" data-i="'+i+'">'
      + '<span class="m m-'+esc(r.method)+'">'+esc(r.method)+'</span>'
      + '<span class="nm">'+esc(r.name)+(r.phase==='cleanup'?' <span class="note">· cleanup</span>':'')+'</span>'
      + '<span class="badge '+r.result+'">'+r.result+'</span>'
      + '<span class="sub mono">'+esc(r.status !== undefined ? r.status+' · '+r.ms+' ms · ' : '')+esc(r.path || '')+'</span>'
      + '</button>';
  });
  $('list').innerHTML = html || '<p class="empty">No steps match.</p>';
  const s = $('list').querySelector('.sel'); if (s) s.scrollIntoView({block:'nearest'});
}
function renderDetail(){
  const x = steps[sel];
  if (!x) { $('detail').innerHTML = '<p class="empty">No steps.</p>'; return; }
  const r = x.r, req = r.request, res = r.response;
  const tabs = [['request','Request'],['response','Response'],['checks','Checks', (r.errors||[]).length || '']];
  if (!tab) tab = r.result === 'FAIL' && res ? 'response' : (res ? 'response' : 'request');
  let h = '<div class="title"><span class="badge '+r.result+'">'+r.result+'</span><span class="m m-'+esc(r.method)+'">'+esc(r.method)+'</span><h2>'+esc(r.name)+'</h2></div>';
  if (r.description) h += '<p class="desc">'+esc(r.description)+'</p>';
  h += '<p class="desc">'+esc(x.s.suite)+' · '+esc(r.phase)+'</p>';
  if (req) h += '<div class="urlbar"><span class="m m-'+esc(req.method)+'">'+esc(req.method)+'</span><code>'+esc(req.url || '')+'</code></div>';
  if (res) h += '<div class="facts"><span>Status <b>'+res.status+'</b></span><span>Time <b>'+res.ms+' ms</b></span><span>Size <b>'+sizeOf(res.size)+'</b></span>'
    + (res.headers && res.headers['Content-Type'] ? '<span>Type <b>'+esc(res.headers['Content-Type'])+'</b></span>' : '') + '</div>';
  if (r.result === 'SKIP') h += '<div class="callout skip">Not sent: '+esc(r.reason || 'skipped')+'. The request below is the planned one; {placeholders} are not filled.</div>';
  if (r.result === 'FAIL') h += '<div class="callout fail"><ul class="err">'+(r.errors||[]).map(e => '<li>'+esc(e)+'</li>').join('')+'</ul></div>';
  h += '<div class="tabs" role="tablist">'+tabs.map(t => '<button class="tab'+(t[0]===tab?' on':'')+'" data-tab="'+t[0]+'">'+t[1]+(t[2]?'<span class="n">'+t[2]+'</span>':'')+'</button>').join('')+'</div>';
  if (tab === 'request') {
    if (req) {
      h += kv('Query parameters', queryOf(req.url));
      h += kv('Headers', req.headers);
      h += block('Body', req.body, req.method === 'GET' ? 'GET request, no body' : null);
    } else if (r.planned) {
      h += kv('Path', {path: r.planned.path});
      h += kv('Query parameters', r.planned.query);
      h += kv('Headers', r.planned.headers);
      h += block('Body (planned)', r.planned.body);
    } else h += '<p class="empty">No request recorded.</p>';
  } else if (tab === 'response') {
    if (res) {
      h += kv('Headers', res.headers);
      h += block('Body', res.body, res.truncated ? 'Truncated: first '+sizeOf(res.body.length)+' of '+sizeOf(res.size)+'.' : (res.body ? null : 'empty body'));
    } else h += '<p class="empty">No response: the request was not sent.</p>';
  } else {
    h += (r.errors && r.errors.length)
      ? '<h3>Result</h3><div class="callout fail"><ul class="err">'+r.errors.map(e => '<li>'+esc(e)+'</li>').join('')+'</ul></div>'
      : (r.result === 'PASS' ? '<h3>Result</h3><div class="callout pass">All checks passed.</div>' : '');
    h += block('Expected', r.expect, 'no checks defined');
    h += kv('Captured variables', r.captured);
    if (r.sapMessages) h += block('sap-messages', r.sapMessages);
  }
  $('detail').innerHTML = h;
}
function select(i){ sel = i; tab = null; renderList(); renderDetail(); $('detail').scrollTop = 0; }

$('list').addEventListener('click', e => { const b = e.target.closest('.step'); if (b) select(+b.dataset.i); });
$('detail').addEventListener('click', e => {
  const t = e.target.closest('.tab'); if (t) { tab = t.dataset.tab; renderDetail(); return; }
  const c = e.target.closest('.copy');
  if (c) { try { navigator.clipboard.writeText(copies[c.dataset.copy]).then(() => { c.textContent = 'Copied'; setTimeout(() => c.textContent = 'Copy', 1200); }, () => { c.textContent = 'Copy failed'; }); } catch(err) { c.textContent = 'Copy failed'; } }
});
$('q').addEventListener('input', renderList);
$('f').addEventListener('change', renderList);
document.addEventListener('keydown', e => {
  if (e.target.tagName === 'INPUT' || e.target.tagName === 'SELECT') return;
  const vis = [...$('list').querySelectorAll('.step')].map(b => +b.dataset.i);
  const p = vis.indexOf(sel);
  if ((e.key === 'ArrowDown' || e.key === 'j') && p < vis.length - 1) { e.preventDefault(); select(vis[p + 1]); }
  if ((e.key === 'ArrowUp' || e.key === 'k') && p > 0) { e.preventDefault(); select(vis[p - 1]); }
});
renderHeader(); renderList(); renderDetail();
})();
</script>
"""


def write_html(path, reports, started):
    """Postman-like viewer: steps on the left, request / response / checks on the right."""
    systems = sorted({(r["system"], r["client"], r["baseUrl"]) for r in reports})
    data = {"startedAt": started, "suites": reports,
            "systems": ", ".join(f"{n} (client {c})" for n, c, _ in systems),
            "baseUrl": ", ".join(sorted({b for _, _, b in systems}))}
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    with open(path, "w", encoding="utf-8") as f:
        f.write(HTML_TEMPLATE.replace("__DATA__", payload))


# ---------------------------------------------------------------- main
def collect_files(paths):
    files = []
    for p in paths:
        if os.path.isdir(p):
            found = sorted(f for f in glob.glob(os.path.join(p, "*.json")) if not f.endswith(".schema.json"))
            if not found:
                die(f"no *.json test files in {p}")
            files += found
        else:
            files.append(p)
    return files


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", metavar="FILE_OR_DIR")
    ap.add_argument("--systems", action="store_true", help="list the system profiles")
    ap.add_argument("--system", help="system profile (overrides \"system\" in the test files)")
    ap.add_argument("--list", action="store_true", help="show the plan, no network call")
    ap.add_argument("--allow-write", action="store_true", help="run write steps (only after confirmation)")
    ap.add_argument("--read-only", action="store_true", help="skip write steps")
    ap.add_argument("--only", help="comma-separated step names (one file only)")
    ap.add_argument("--no-cleanup", action="store_true", help="keep the created data (user wants to see it)")
    ap.add_argument("-v", "--verbose", action="store_true", help="print requests and responses")
    ap.add_argument("--env-file", help=f"credentials file (default {DEFAULT_ENV_FILE})")
    ap.add_argument("--json-out", help="also write the result as JSON")
    ap.add_argument("--junit-out", help="also write a JUnit XML report")
    ap.add_argument("--html-out", help="also write the test viewer (HTML)")
    args = ap.parse_args()
    if args.allow_write and args.read_only:
        die("use either --allow-write or --read-only")

    systems = load_systems()
    if args.systems:
        where = "BAS" if IN_BAS else "outside BAS"
        print(f"Running {where}; URL = the one used here (SAP_<NAME>_URL wins).")
        for name, p in sorted(systems.items()):
            w = "write" if p.get("allowWrite") else "read-only"
            url = os.environ.get(f"SAP_{name.upper()}_URL") or p.get("url", "?")
            if not os.environ.get(f"SAP_{name.upper()}_URL") and is_destination(url) and not IN_BAS:
                url = p.get("directUrl") or f"{url} (BAS only: set SAP_{name.upper()}_URL)"
            print(f"{name:10} {url:40} client {p.get('client', '-'):4} {w:9} {p.get('description', '')}")
        return 0
    if not args.files:
        ap.error("test file or folder missing")

    plans, problems = [], []
    for fn in collect_files(args.files):
        try:
            with open(fn, encoding="utf-8") as f:
                suite = json.load(f)
        except (OSError, ValueError) as e:
            problems.append(f"{fn}: cannot read: {e}")
            continue
        errs = validate(suite)
        sys_name = ""
        if isinstance(suite, dict):
            sys_name = (args.system or suite.get("system") or os.environ.get("SAP_API_TEST_DEFAULT_SYSTEM") or "").lower()
            if not sys_name:
                errs.append('no system: use --system or set "system" in the test file. Known: ' + ", ".join(sorted(systems)))
            elif sys_name not in systems:
                errs.append(f"unknown system {sys_name!r}. Known: " + ", ".join(sorted(systems)))
        problems += [f"{fn}: {e}" for e in errs]
        if not errs:
            plans.append({"file": fn, "suite": suite, "system": sys_name, "profile": systems[sys_name],
                          "steps": suite.get("steps", []), "cleanup": suite.get("cleanup", [])})
    if problems:
        die("invalid test file(s):\n  - " + "\n  - ".join(problems))
    if args.only:
        if len(plans) != 1:
            die("--only works with exactly one test file")
        names = {n.strip() for n in args.only.split(",")}
        unknown = names - {s.get("name") for s in plans[0]["steps"]}
        if unknown:
            die("unknown step(s) in --only: " + ", ".join(sorted(unknown)))
        plans[0]["steps"] = [s for s in plans[0]["steps"] if s.get("name") in names]
    for p in plans:
        p["writes"] = [s for s in p["steps"] + p["cleanup"] if is_write(s)]

    if args.list:
        for p in plans:
            print_plan(p, args.verbose)
            print()
        return 0

    if args.allow_write:
        blocked = sorted({p["system"] for p in plans if p["writes"] and not p["profile"].get("allowWrite")})
        if blocked:
            die("read-only system(s) (allowWrite is false in the profile): " + ", ".join(blocked) + "; use --read-only")
    if any(p["writes"] for p in plans) and not (args.allow_write or args.read_only):
        print("Write steps found; run with --allow-write (after confirmation) or --read-only:")
        for p in plans:
            for s in p["writes"]:
                print(f"  {p['file']} [{p['system']}]: {s.get('name')}: {s.get('method').upper()} {s.get('path')}")
        return 3

    env_file = load_credentials(args.env_file)
    conns, missing, config = {}, [], []
    for name in sorted({p["system"] for p in plans}):
        conn, err, about_credentials = connection(name, systems[name])
        if err:
            (missing if about_credentials else config).append(err)
        conns[name] = conn
    if config:
        die("connection settings:\n  - " + "\n  - ".join(config + missing))
    if missing:
        where = f"credentials file {env_file}" if env_file else f"no credentials file at {DEFAULT_ENV_FILE}"
        die("missing credentials (" + where + "):\n  - " + "\n  - ".join(missing) + "\n" + setup_hint())

    started = time.strftime("%Y-%m-%d %H:%M:%S")
    if env_file:
        print(paint(f"Credentials: {env_file}", "dim"))
    print()
    reports = [run_suite(p, conns[p["system"]], args) for p in plans]
    if len(reports) > 1:
        print_overview(reports)

    for opt, writer in ((args.json_out, write_json), (args.junit_out, write_junit), (args.html_out, write_html)):
        if opt:
            writer(opt, reports, started)
            print(paint(f"Report: {opt}", "dim"))
    return 0 if all(r["ok"] for r in reports) else 1


if __name__ == "__main__":
    sys.exit(main())
