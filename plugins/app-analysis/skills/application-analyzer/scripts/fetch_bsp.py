#!/usr/bin/env python3
"""Download the source of a UI5/Fiori BSP application through a BTP destination
(Cloud Connector) or a direct URL - GET requests only, nothing is written to SAP.

Standard library only. Connection settings follow the run-api-test plugin:
  system profiles  systems.json of the run-api-test plugin, ~/.config/sap-api-test/systems.json
  credentials      SAP_<SYSTEM>_USER / SAP_<SYSTEM>_PASSWORD (fallback SAP_USER / SAP_PASSWORD)
                   from the shell or ~/.config/sap-api-test/credentials.env (read at run time,
                   never printed); SAP_<SYSTEM>_AUTH=none for a destination that adds credentials
  URL              profile "url" (BAS destination http://<DEST>.dest, which goes through the
                   Cloud Connector), outside BAS the profile "directUrl", or SAP_<SYSTEM>_URL
  TLS              SAP_<SYSTEM>_INSECURE=1 switches off certificate checks (say so to the user)

Modes (auto = adt, then icf):
  adt  ADT file store /sap/bc/adt/filestore/ui5-bsp/objects/... : full file tree as deployed
       (needs the /sap/bc/adt path open in the Cloud Connector and ADT authorization)
  icf  the app's runtime path /sap/bc/ui5_ui5/<ns>/<app>/ : manifest.json, Component-preload.js
       (unpacked into single files), i18n, metadata/annotation files named in the manifest

Usage:
  fetch_bsp.py --system oid200 --app /UI5/RTA_FEV4 --out <new folder>
  fetch_bsp.py --dest OIDCLNT200 --client 200 --app ZMY_APP --out <new folder>
  fetch_bsp.py --system oid200 --list 'Z*'          # find apps (ADT mode only)
Classic BSP pages (Business Server Pages) are not served as source by these paths: use abapGit,
SE80 export, or a read-only SAP tool (O2PAGDIR/O2PAGCON) instead.
"""
import argparse
import base64
import fnmatch
import glob
import json
import os
import re
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

CONFIG_DIR = os.path.expanduser("~/.config/sap-api-test")
IN_BAS = (os.environ.get("SAP_API_TEST_BAS") == "1" or
          (os.environ.get("SAP_API_TEST_BAS") != "0" and bool(os.environ.get("WS_BASE_URL") or os.environ.get("H2O_URL"))))
BINARY_EXT = {".png", ".jpg", ".jpeg", ".gif", ".ico", ".svg", ".woff", ".woff2", ".ttf", ".eot",
              ".zip", ".pdf", ".mp4", ".webp", ".bmp", ".otf"}
SKIP_RE = re.compile(r"(Component-preload(-dbg)?\.js|\.map)$", re.I)
MAX_BYTES = 5_000_000
ATOM = "{http://www.w3.org/2005/Atom}"


def die(msg, code=2):
    print("ERROR: " + msg, file=sys.stderr)
    sys.exit(code)


def load_env_file(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("export "):
                line = line[7:].lstrip()
            key, sep, value = line.partition("=")
            key, value = key.strip(), value.strip()
            if sep and re.fullmatch(r"[A-Za-z_]\w*", key):
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                    value = value[1:-1]
                os.environ.setdefault(key, value)


def load_systems():
    systems = {}
    files = []
    for plugin in ("run-api-test", "sap-api-test"):   # sap-api-test = name before 2.0.0
        files = sorted(glob.glob(os.path.expanduser(
            f"~/.claude/plugins/cache/*/{plugin}/*/skills/odata-test/systems.json")))[-1:]
        if files:
            break
    files += [os.path.join(CONFIG_DIR, "systems.json"), os.environ.get("SAP_API_TEST_SYSTEMS") or ""]
    for path in files:
        if path and os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                for name, prof in json.load(f).get("systems", {}).items():
                    systems.setdefault(name.lower(), {}).update(prof)
    return systems


def connection(a):
    env_file = os.path.expanduser(os.environ.get("SAP_API_TEST_ENV_FILE") or os.path.join(CONFIG_DIR, "credentials.env"))
    if os.path.isfile(env_file):
        load_env_file(env_file)
    if a.system:
        prof = load_systems().get(a.system.lower())
        if prof is None:
            die(f"unknown system {a.system!r}; known: {', '.join(sorted(load_systems())) or 'none'}")
        name = a.system
    elif a.dest:
        url = f"http://{a.dest}.dest"
        # reuse the profile (and its SAP_<PROFILE>_* credentials) that points at this destination
        match = [(n, p) for n, p in load_systems().items() if (p.get("url") or "").rstrip("/").lower() == url.lower()]
        name, prof = match[0] if match else (a.dest, {"url": url})
        prof = dict(prof, url=url)
    elif a.url:
        prof = {"url": a.url, "client": a.client or ""}
        name = a.cred_name or "SAP"
    else:
        die("give --system, --dest or --url")
    up = (a.cred_name or name).upper()
    base = (os.environ.get(f"SAP_{up}_URL") or prof.get("url") or "").rstrip("/")
    if (urllib.parse.urlsplit(base).hostname or "").endswith(".dest") and not IN_BAS and not os.environ.get(f"SAP_{up}_URL"):
        if not prof.get("directUrl"):
            die(f"{base} is a BAS destination (Cloud Connector) and works only in SAP Business Application Studio; "
                f"set SAP_{up}_URL or use --url outside BAS")
        base = prof["directUrl"].rstrip("/")
    auth = (os.environ.get(f"SAP_{up}_AUTH") or prof.get("auth") or "basic").lower()
    hdr = None
    if auth == "basic":
        user = os.environ.get(f"SAP_{up}_USER") or os.environ.get("SAP_USER")
        pwd = os.environ.get(f"SAP_{up}_PASSWORD") or os.environ.get("SAP_PASSWORD")
        if not (user and pwd):
            die(f"credentials missing: set SAP_{up}_USER / SAP_{up}_PASSWORD in {env_file} (chmod 600) "
                f"or the shell - the user does this, never paste passwords into chat")
        hdr = "Basic " + base64.b64encode(f"{user}:{pwd}".encode()).decode()
    ctx = ssl.create_default_context()
    if prof.get("insecure") or os.environ.get(f"SAP_{up}_INSECURE") == "1":
        ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE
    return {"name": name, "base": base, "client": str(a.client or prof.get("client") or ""),
            "auth": hdr, "ctx": ctx, "user_known": hdr is not None}


def get(conn, path, accept="*/*"):
    """GET only. Returns (status, bytes, content-type)."""
    q = {"sap-client": conn["client"]} if conn["client"] else {}
    url = conn["base"] + path + (("&" if "?" in path else "?") + urllib.parse.urlencode(q) if q else "")
    req = urllib.request.Request(url, method="GET", headers={"Accept": accept})
    if conn["auth"]:
        req.add_header("Authorization", conn["auth"])
    try:
        with urllib.request.urlopen(req, context=conn["ctx"], timeout=60) as r:
            return r.status, r.read(MAX_BYTES + 1), r.headers.get("Content-Type", "")
    except urllib.error.HTTPError as e:
        return e.code, e.read(2000), e.headers.get("Content-Type", "")
    except urllib.error.URLError as e:
        die(f"network error for {conn['base']}: {e.reason} "
            f"(BAS: check the destination and Cloud Connector; outside BAS: VPN / host)")


# ------------------------------------------------------------------ ADT file store
def adt_path(full):
    return "/sap/bc/adt/filestore/ui5-bsp/objects/" + urllib.parse.quote(full, safe="") + "/content"


def adt_walk(conn, app, rel, files, folders):
    st, body, _ = get(conn, adt_path(app + rel), "application/atom+xml")
    if st != 200:
        return st
    root = ET.fromstring(body)
    for e in root.findall(ATOM + "entry"):
        title = e.findtext(ATOM + "title") or ""
        kind = (e.find(ATOM + "category").get("term") if e.find(ATOM + "category") is not None else "")
        sub = title[len(app):] if title.startswith(app) else "/" + title.split("/")[-1]
        if kind == "folder":
            if sub in folders:
                continue
            folders.append(sub)
            s2 = adt_walk(conn, app, sub, files, folders)
            if s2 != 200:
                return s2
        elif sub not in files:
            files.append(sub)
    return 200


def adt_list_apps(conn, pattern):
    st, body, _ = get(conn, "/sap/bc/adt/filestore/ui5-bsp/objects?name=" + urllib.parse.quote(pattern),
                      "application/atom+xml")
    if st != 200:
        die(f"ADT app list: HTTP {st}: {body[:300]!r}")
    root = ET.fromstring(body)
    n = 0
    for e in root.findall(ATOM + "entry"):
        title, summ = e.findtext(ATOM + "title") or "", e.findtext(ATOM + "summary") or ""
        # the server may ignore ?name=, so filter here as well (case-insensitive, also on the description)
        if fnmatch.fnmatch(title.upper(), pattern.upper()) or fnmatch.fnmatch(summ.upper(), pattern.upper()):
            print(f"{title}\t{summ}")
            n += 1
    print(f"{n} app(s) match {pattern!r}", file=sys.stderr)


# ------------------------------------------------------------------ ICF runtime path
def icf_base(app):
    m = re.fullmatch(r"/([^/]+)/(.+)", app)
    ns, name = (m.group(1), m.group(2)) if m else ("sap", app)
    return f"/sap/bc/ui5_ui5/{ns.lower()}/{name.lower()}/"


def js_string(raw):
    """Decode a JS single- or double-quoted string literal."""
    q, inner = raw[0], raw[1:-1]
    if q == "'":
        inner = re.sub(r"\\'", "'", inner).replace('"', '\\"').replace("\\\\\"", '\\"')
    return json.loads('"' + inner + '"')


def unpack_preload(js):
    """Component-preload.js -> {relative path: text}. Supports sap.ui.predefine,
    sap.ui.require.preload and jQuery.sap.registerPreloadedModules."""
    out = {}
    m = re.search(r"//@ui5-bundle\s+(\S+)/Component-preload\.js", js)
    prefix = (m.group(1) + "/") if m else ""
    marks = [(mm.start(), mm.group(1)) for mm in re.finditer(r'sap\.ui\.predefine\(\s*["\']([^"\']+)["\']', js)]
    block = re.search(r"sap\.ui\.require\.preload\(|jQuery\.sap\.registerPreloadedModules\(", js)
    ends = [x[0] for x in marks[1:]] + [block.start() if block and block.start() > (marks[-1][0] if marks else 0) else len(js)]
    for (start, name), end in zip(marks, ends):
        rel = name[len(prefix):] if name.startswith(prefix) else name
        out[rel if rel.endswith(".js") else rel + ".js"] = js[start:end].rstrip() + "\n"
    if block:
        body = js[block.end():]
        for mm in re.finditer(r'["\']([\w\-./@]+\.(?:js|json|xml|properties|html|css))["\']\s*:\s*'
                              r'(\'(?:\\.|[^\'\\])*\'|"(?:\\.|[^"\\])*")', body):
            name = mm.group(1)
            try:
                out[name[len(prefix):] if prefix and name.startswith(prefix) else name] = js_string(mm.group(2))
            except ValueError:
                out[name] = mm.group(2)  # keep raw if it cannot be decoded
    return out


# ------------------------------------------------------------------ main
def save(out_dir, rel, data, written):
    rel = rel.lstrip("/")
    if ".." in rel.split("/"):
        return
    p = os.path.join(out_dir, rel)
    os.makedirs(os.path.dirname(p) or out_dir, exist_ok=True)
    with open(p, "wb") as f:
        f.write(data if isinstance(data, bytes) else data.encode("utf-8"))
    written.append(rel)


def main():
    ap = argparse.ArgumentParser(description="Download UI5 BSP source via destination (GET only)")
    ap.add_argument("--system", help="run-api-test profile, e.g. oid200")
    ap.add_argument("--dest", help="BAS destination name, e.g. OIDCLNT200 (Cloud Connector)")
    ap.add_argument("--url", help="direct base URL https://host:port")
    ap.add_argument("--client", help="sap-client (overrides the profile)")
    ap.add_argument("--cred-name", help="NAME for SAP_<NAME>_USER/PASSWORD (default: system or dest)")
    ap.add_argument("--app", help="BSP application name, e.g. /UI5/RTA_FEV4 or ZMY_APP")
    ap.add_argument("--out", help="new or empty output folder")
    ap.add_argument("--mode", choices=["auto", "adt", "icf"], default="auto")
    ap.add_argument("--list", metavar="PATTERN", help="list apps matching PATTERN (ADT) and exit")
    ap.add_argument("--with-binaries", action="store_true", help="also download images/fonts")
    a = ap.parse_args()
    conn = connection(a)
    print(f"system {conn['name']}, URL {conn['base']}, client {conn['client'] or '(default)'}, "
          f"{'basic auth' if conn['user_known'] else 'no Authorization header'}, GET only", file=sys.stderr)
    if a.list:
        adt_list_apps(conn, a.list)
        return 0
    if not (a.app and a.out):
        die("--app and --out are required")
    app = a.app.upper() if not a.app.startswith("/") else "/" + "/".join(x.upper() for x in a.app.strip("/").split("/"))
    out = os.path.abspath(a.out)
    if os.path.exists(out) and os.listdir(out):
        die(f"output folder {out} is not empty")
    os.makedirs(out, exist_ok=True)
    written, skipped, notes, mode_used, binaries = [], [], [], None, []

    if a.mode in ("auto", "adt"):
        files, folders = [], []
        st = adt_walk(conn, app, "", files, folders)
        if st == 200 and files:
            mode_used = "adt"
            for rel in files:
                ext = os.path.splitext(rel)[1].lower()
                if SKIP_RE.search(rel):
                    skipped.append(f"{rel} (generated bundle / source map)")
                    continue
                if ext in BINARY_EXT and not a.with_binaries:
                    binaries.append(rel)
                    continue
                st2, data, _ = get(conn, adt_path(app + rel), "application/octet-stream")
                if st2 != 200:
                    skipped.append(f"{rel} (HTTP {st2})")
                elif len(data) > MAX_BYTES:
                    skipped.append(f"{rel} (larger than {MAX_BYTES} bytes)")
                else:
                    save(out, rel, data, written)
        else:
            notes.append(f"ADT file store not usable (HTTP {st}, {len(files)} files): "
                         f"/sap/bc/adt may be closed in the Cloud Connector or not authorized")
            if a.mode == "adt":
                die(notes[-1])

    if mode_used is None:
        mode_used = "icf"
        base = icf_base(app)
        st, data, _ = get(conn, base + "manifest.json", "application/json")
        if st != 200:
            die(f"GET {base}manifest.json -> HTTP {st}. App not found on this path, or the ICF node is "
                f"inactive / not exposed in the Cloud Connector. {'; '.join(notes)}")
        save(out, "manifest.json", data, written)
        manifest = json.loads(data.decode("utf-8", "replace"))
        st, pre, _ = get(conn, base + "Component-preload.js", "application/javascript")
        if st == 200:
            for rel, text in unpack_preload(pre.decode("utf-8", "replace")).items():
                if rel != "manifest.json":
                    save(out, rel, text, written)
        else:
            notes.append(f"Component-preload.js: HTTP {st}")
            for rel in ("Component.js", "Component-dbg.js"):
                st, d, _ = get(conn, base + rel)
                if st == 200:
                    save(out, rel, d, written)
        # files named in the manifest
        wanted = set()
        for ds in ((manifest.get("sap.app") or {}).get("dataSources") or {}).values():
            lu = (ds.get("settings") or {}).get("localUri")
            if lu:
                wanted.add(lu)
            if ds.get("type") == "ODataAnnotation" and not ds.get("uri", "").startswith("/"):
                wanted.add(ds["uri"])
        i18n = (manifest.get("sap.app") or {}).get("i18n")
        if isinstance(i18n, str):
            wanted.add(i18n)
        for f in ("Component.js", "index.html", "i18n/i18n.properties", "localService/metadata.xml",
                  "serviceWorker.js", "serviceWorkerClient.js", "xs-app.json"):
            wanted.add(f)
        for rel in sorted(wanted):
            rel = rel.lstrip("./")
            if rel in written:
                continue
            st, d, _ = get(conn, base + rel)
            if st == 200 and len(d) <= MAX_BYTES:
                save(out, rel, d, written)
        notes.append("ICF mode: only files in the preload and files named in the manifest were fetched; "
                     "the full file tree (mock data, tests, images) needs ADT mode")

    with open(os.path.join(out, "SOURCE.txt"), "w", encoding="utf-8") as f:
        f.write(f"Downloaded read-only (GET only) by application-analyzer/scripts/fetch_bsp.py\n"
                f"app: {app}\nsystem: {conn['name']}\nURL: {conn['base']}\nclient: {conn['client']}\n"
                f"mode: {mode_used}\n\nnotes:\n" + "".join(f"- {n}\n" for n in notes) +
                f"\nfiles written ({len(written)}):\n" + "".join(f"  {w}\n" for w in written) +
                f"\nskipped ({len(skipped)}):\n" + "".join(f"  {s}\n" for s in skipped) +
                f"\nbinary files not downloaded ({len(binaries)}; use --with-binaries): "
                + ", ".join(sorted({os.path.dirname(b) or "/" for b in binaries})) + "\n")
    print(json.dumps({"out": out, "mode": mode_used, "written": len(written), "skipped": len(skipped), "binaries_not_downloaded": len(binaries),
                      "notes": notes}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
