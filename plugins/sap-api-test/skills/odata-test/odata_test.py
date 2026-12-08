#!/usr/bin/env python3
"""OData API test runner for Implico SAP systems (OID / OKE) - a Postman replacement.

Reads a JSON test file, runs its steps against an OData service and reports
PASS/FAIL per step. Python 3 standard library only.

Systems (profiles) come from systems.json next to this script and can be
extended or overridden by
  ~/.config/sap-api-test/systems.json   (personal)
  $SAP_API_TEST_SYSTEMS                  (path to a JSON file)
A profile: {"url": "http://OIDCLNT200.dest", "client": "200", "language": "EN",
            "allowWrite": true, "insecure": false, "description": "..."}

Choosing the system: --system NAME, else "system" in the test file,
else $SAP_API_TEST_DEFAULT_SYSTEM.

Credentials (environment only, never in files), NAME in upper case:
  SAP_<NAME>_USER / SAP_<NAME>_PASSWORD   e.g. SAP_OID200_USER
  SAP_USER / SAP_PASSWORD                 fallback for all systems
  SAP_<NAME>_URL                          optional URL override

Built-in variable: {runId} = yyyymmddHHMMSS of the run (unless the file defines it).

Usage:
  odata_test.py --systems                   list the system profiles
  odata_test.py FILE --list                 show the plan, no network call
  odata_test.py FILE --read-only            run only read steps (write steps skipped)
  odata_test.py FILE --allow-write          run all steps incl. POST/PATCH/PUT/DELETE
  odata_test.py FILE --system NAME          run against another system profile
  odata_test.py FILE --only NAME[,NAME]     run only the named steps
  odata_test.py FILE --no-cleanup           keep created data (only when the user asks for it)
  odata_test.py FILE --json-out PATH        also write the result as JSON

Exit codes: 0 all passed, 1 a step failed, 2 usage/config error,
            3 file has write steps but neither --allow-write nor --read-only given.
"""
import argparse
import base64
import http.cookiejar
import json
import os
import re
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

WRITE_METHODS = {"POST", "PATCH", "PUT", "MERGE", "DELETE"}
VAR_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")
HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- helpers
def die(msg, code=2):
    print(f"ERROR: {msg}", file=sys.stderr)
    sys.exit(code)


def load_systems():
    systems = {}
    files = [os.path.join(HERE, "systems.json"),
             os.path.expanduser("~/.config/sap-api-test/systems.json")]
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


# ---------------------------------------------------------------- client
class Client:
    def __init__(self, base, service, user, password, client, language, insecure):
        self.base = base.rstrip("/")
        self.service = "/" + service.strip("/") + "/"
        self.client = client
        self.language = language
        self.auth = "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()
        self.csrf = None
        ctx = ssl.create_default_context()
        if insecure:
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
        return full + sep + urllib.parse.urlencode(params, safe="$,()'=")

    def send(self, method, path, query=None, headers=None, body=None):
        hdrs = {"Authorization": self.auth}
        hdrs["Accept"] = "application/xml" if path.split("?")[0].endswith("$metadata") else "application/json"
        data = None
        if body is not None:
            data = json.dumps(body).encode() if not isinstance(body, str) else body.encode()
            hdrs["Content-Type"] = "application/json"
        if method in WRITE_METHODS and self.csrf:
            hdrs["X-CSRF-Token"] = self.csrf
        hdrs.update(headers or {})
        req = urllib.request.Request(self.url(path, query), data=data, method=method, headers=hdrs)
        start = time.time()
        try:
            resp = self.opener.open(req, timeout=120)
            status, rh, raw = resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as e:
            status, rh, raw = e.code, e.headers, e.read()
        ms = int((time.time() - start) * 1000)
        return status, rh, raw.decode("utf-8", errors="replace"), ms

    def fetch_csrf(self):
        status, rh, _, _ = self.send("GET", "", headers={"X-CSRF-Token": "Fetch"})
        token = rh.get("x-csrf-token")
        if not token:
            raise RuntimeError(f"no CSRF token (HTTP {status})")
        self.csrf = token


# ---------------------------------------------------------------- checks
def check(exp, status, headers, text):
    exp = exp or {}
    errors = []
    want = exp.get("status")
    if want is not None:
        allowed = want if isinstance(want, list) else [want]
        if status not in allowed:
            errors.append(f"status {status}, expected {allowed}")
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
            p = a["path"]
            try:
                v = get_path(doc, p)
            except KeyError:
                if a.get("exists", True):
                    errors.append(f"{p}: missing")
                continue
            if a.get("exists") is False:
                errors.append(f"{p}: exists but should not")
            if "equals" in a and v != a["equals"]:
                errors.append(f"{p}: {v!r} != {a['equals']!r}")
            if "minLength" in a and (not hasattr(v, "__len__") or len(v) < a["minLength"]):
                errors.append(f"{p}: length < {a['minLength']}")
            if a.get("notEmpty") and v in (None, "", [], {}):
                errors.append(f"{p}: empty")
    return errors


def capture(step, headers, text, variables):
    caps = step.get("capture", {})
    if not caps:
        return []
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
    return errors


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?")
    ap.add_argument("--systems", action="store_true", help="list the system profiles")
    ap.add_argument("--system")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--allow-write", action="store_true")
    ap.add_argument("--read-only", action="store_true")
    ap.add_argument("--only")
    ap.add_argument("--no-cleanup", action="store_true", help="keep the created data (user wants to see it)")
    ap.add_argument("--json-out")
    args = ap.parse_args()

    systems = load_systems()
    if args.systems:
        for name, p in sorted(systems.items()):
            w = "write" if p.get("allowWrite") else "read-only"
            print(f"{name:10} {p.get('url', '?'):28} client {p.get('client', '-'):4} {w:9} {p.get('description', '')}")
        return 0
    if not args.file:
        ap.error("test file missing")

    try:
        with open(args.file, encoding="utf-8") as f:
            suite = json.load(f)
    except (OSError, ValueError) as e:
        die(f"cannot read {args.file}: {e}")

    sys_name = (args.system or suite.get("system") or os.environ.get("SAP_API_TEST_DEFAULT_SYSTEM") or "").lower()
    if not sys_name:
        die("no system: use --system or set \"system\" in the test file. Known: " + ", ".join(sorted(systems)))
    if sys_name not in systems:
        die(f"unknown system {sys_name!r}. Known: " + ", ".join(sorted(systems)))
    prof = systems[sys_name]

    steps = suite.get("steps", [])
    cleanup = suite.get("cleanup", [])
    if args.only:
        names = {n.strip() for n in args.only.split(",")}
        steps = [s for s in steps if s.get("name") in names]
    writes = [s for s in steps + cleanup if is_write(s)]

    if args.list:
        print(f"Suite: {suite.get('name')}  system: {sys_name} ({prof.get('url')}, client {prof.get('client')})"
              f"  service: {suite.get('service')}")
        for label, group in (("step", steps), ("cleanup", cleanup)):
            for s in group:
                w = "WRITE" if is_write(s) else "read "
                print(f"  [{w}] {label:7} {s.get('name')}: {s.get('method', 'GET').upper()} {s.get('path', '')}")
        print(f"{len(writes)} write step(s)." + ("" if prof.get("allowWrite") else f" System {sys_name} is read-only."))
        return 0

    if args.allow_write and not prof.get("allowWrite"):
        die(f"system {sys_name} is read-only (allowWrite is false in its profile); use --read-only")
    if writes and not (args.allow_write or args.read_only):
        print("Write steps found; run with --allow-write (after confirmation) or --read-only:")
        for s in writes:
            print(f"  {s.get('name')}: {s.get('method').upper()} {s.get('path')}")
        return 3

    up = sys_name.upper()
    user = os.environ.get(f"SAP_{up}_USER") or os.environ.get("SAP_USER")
    password = os.environ.get(f"SAP_{up}_PASSWORD") or os.environ.get("SAP_PASSWORD")
    if not user or not password:
        die(f"credentials missing: set SAP_{up}_USER and SAP_{up}_PASSWORD (or SAP_USER / SAP_PASSWORD)")

    cl = Client(os.environ.get(f"SAP_{up}_URL") or prof.get("url", ""), suite.get("service", ""),
                user, password, str(prof.get("client", "")), prof.get("language"),
                bool(prof.get("insecure")) or os.environ.get(f"SAP_{up}_INSECURE") == "1")
    variables = {"runId": time.strftime("%Y%m%d%H%M%S")}
    variables.update(suite.get("variables", {}))
    results = []
    wrote = False
    skipped_capture = set()   # variables that a skipped write step would have captured
    print(f"System {sys_name}: {cl.base}, client {cl.client}")

    def run(step, phase):
        nonlocal wrote
        name = step.get("name", "?")
        method = step.get("method", "GET").upper()
        if is_write(step) and not args.allow_write:
            skipped_capture.update(step.get("capture", {}).keys())
            results.append({"phase": phase, "name": name, "result": "SKIP", "reason": "write step, --read-only"})
            print(f"SKIP  {name} (write step)")
            return True
        missing = set()
        path = subst(step.get("path", ""), variables, missing)
        query = subst(step.get("query"), variables, missing)
        headers = subst(step.get("headers"), variables, missing)
        body = subst(step.get("body"), variables, missing)
        expect = subst(step.get("expect"), variables, missing)
        if missing and missing <= skipped_capture:
            results.append({"phase": phase, "name": name, "result": "SKIP",
                            "reason": "needs " + ", ".join(sorted(missing)) + " from a skipped write step"})
            print(f"SKIP  {name} (needs {', '.join(sorted(missing))} from a skipped write step)")
            return True
        if missing:
            msg = "unknown variable(s): " + ", ".join(sorted(missing))
            results.append({"phase": phase, "name": name, "result": "FAIL", "errors": [msg]})
            print(f"FAIL  {name}: {msg}")
            return False
        try:
            if method in WRITE_METHODS and cl.csrf is None:
                cl.fetch_csrf()
            status, rh, text, ms = cl.send(method, path, query, headers, body)
            if status == 403 and method in WRITE_METHODS and (rh.get("x-csrf-token") or "").lower() == "required":
                cl.fetch_csrf()
                status, rh, text, ms = cl.send(method, path, query, headers, body)
        except Exception as e:  # network / TLS / CSRF
            results.append({"phase": phase, "name": name, "result": "FAIL", "errors": [str(e)]})
            print(f"FAIL  {name}: {e}")
            return False
        if method in WRITE_METHODS:
            wrote = True
        errors = check(expect, status, rh, text) + capture(step, rh, text, variables)
        res = "PASS" if not errors else "FAIL"
        results.append({"phase": phase, "name": name, "method": method, "path": path, "status": status,
                        "ms": ms, "result": res, "errors": errors,
                        "sapMessages": rh.get("sap-messages"), "body": text[:2000] if errors else None})
        print(f"{res}  {name}: {method} {path} -> {status} ({ms} ms)")
        for e in errors:
            print(f"      - {e}")
        if errors and rh.get("sap-messages"):
            print(f"      sap-messages: {rh.get('sap-messages')}")
        if errors and text:
            print("      body: " + text[:500].replace("\n", " "))
        return not errors

    ok = True
    for s in steps:
        if not run(s, "step"):
            ok = False
            if suite.get("stopOnFailure", True):
                break
    if wrote and args.no_cleanup:
        print("Cleanup skipped (--no-cleanup): created data stays in the system.")
    elif wrote:
        for s in cleanup:
            ok = run(s, "cleanup") and ok

    passed = sum(r["result"] == "PASS" for r in results)
    failed = sum(r["result"] == "FAIL" for r in results)
    skipped = sum(r["result"] == "SKIP" for r in results)
    print(f"\n{suite.get('name')} on {sys_name}: {passed} passed, {failed} failed, {skipped} skipped")
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump({"suite": suite.get("name"), "system": sys_name, "client": cl.client,
                       "results": results, "variables": variables}, f, indent=2)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
