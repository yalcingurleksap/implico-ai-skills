#!/usr/bin/env python3
"""First-pass inventory of an SAP BSP / UI5 / Fiori application folder.

Standard library only. Read-only: never writes into the analyzed folder.
Prints JSON with: files, app type guess, manifest facts (id, data sources,
models, routing, inbounds, FE pages/actions), i18n languages, annotation and
metadata files, classic BSP pages, and grep hits for service calls, UI actions
and validations. All hits are CANDIDATES - open the file and verify.

Usage: python3 -I inventory.py <folder> [--max-hits N] [--no-files] [--exclude GLOB ...]
"""
import argparse
import fnmatch
import json
import os
import re
import sys

SKIP_DIRS = {"node_modules", "dist", ".git", "build", "coverage", ".cache",
             ".idea", ".vscode", "bower_components", ".ui5", "test-resources",
             "resources", "__pycache__", ".nyc_output", "gen", "target"}
SKIP_FILE_RE = re.compile(r"(-preload\.js|-preload-dbg\.js|\.min\.js|\.map|"
                          r"sap-ui-cachebuster-info\.json)$", re.I)
TEXT_EXT = {".js", ".ts", ".mjs", ".xml", ".json", ".html", ".htm", ".properties",
            ".abap", ".cds", ".asddls", ".bdef", ".asbdef", ".bsp", ".yaml", ".yml",
            ".txt", ".md", ".css", ".jsx", ".tsx", ".ddls", ".acds", ".srvd",
            ".srvdsrv", ".xs-app", ".edmx"}
MAX_FILE_BYTES = 2_000_000
SECRET_RE = re.compile(
    r"""((?:password|passwd|pwd|secret|token|apikey|api[_-]?key|client[_-]?secret|"""
    r"""authorization|bearer|sap-password|x-csrf-token)\s*["']?\s*[:=]\s*)(["']?)[^"',;\s)]+""",
    re.I)
BASIC_AUTH_RE = re.compile(r"(Basic\s+)[A-Za-z0-9+/=]{8,}")
URL_CRED_RE = re.compile(r"(https?://)[^/\s:@]+:[^/\s@]+@")

# (category, regex, applies-to extensions or None for all text files)
JS = {".js", ".ts", ".mjs", ".jsx", ".tsx", ".html", ".htm"}
XMLV = {".xml"}
ABAP = {".abap", ".htm", ".bsp", ".xml"}
PATTERNS = [
    # --- service calls -----------------------------------------------------
    ("ajax", r"\$\.(ajax|get|post|getJSON)\s*\(|jQuery\.(ajax|get|post|getJSON)\s*\(", JS),
    ("fetch", r"(?<![\w.])fetch\s*\(", JS),
    ("xhr", r"new\s+XMLHttpRequest", JS),
    ("sap_url", r"/sap/(opu|bc|public)/[\w/.\-~%$]*", None),
    ("external_url", r"https?://(?!www\.w3\.org|schemas\.|docs\.oasis-open\.org|schemas\.microsoft\.com|sap\.github\.io|github\.com/SAP)[\w.\-]+[^\s\"'<>)]*", JS | {".json", ".yaml", ".yml"}),
    ("odata_model", r"sap[./]ui[./]model[./]odata[./](v2[./]|v4[./])?ODataModel|new\s+ODataModel\s*\(", JS),
    ("json_model_load", r"\.loadData\s*\(|new\s+JSONModel\s*\(\s*[\"'`]", JS),
    ("v2_read", r"\.read\s*\(\s*[\"'`/]", JS),
    ("v2_write", r"\.(create|update|remove|createEntry|submitChanges|resetChanges)\s*\(", JS),
    ("callFunction", r"\.callFunction\s*\(", JS),
    ("submitBatch", r"\.submitBatch\s*\(", JS),
    ("v4_context", r"\.(bindContext|bindList|requestObject|requestContexts|requestProperty)\s*\(", JS),
    ("v4_execute", r"\.(execute|invoke)\s*\(", JS),
    ("v4_write", r"(?<!cache)(?<!caches)(?<!Map)(?<!Set)\.(delete|setProperty)\s*\(", JS),
    ("runtime_loading", r"importScripts\s*\(|navigator\.serviceWorker|serviceWorker\.register|\beval\s*\(|new\s+Function\s*\(|<script[^>]+src=\"https?://", JS),
    ("mock_setup", r"sap/ui/core/util/MockServer|MockServer\b|FEMockserver|mockserver|sap/fe/test|ui5-middleware-simpleproxy|fiori-tools-proxy|localService/", JS | {".json", ".yaml", ".yml"}),
    ("fe_api", r"editFlow\.\w+\s*\(|extensionAPI\.\w+|getTransactionController|invokeActions?\s*\(", JS),
    ("ushell_service", r"(sap\.ushell\.Container|Container)\.getService(Async)?\s*\(\s*[\"'`]\w+", JS),
    ("router_nav", r"\.navTo\s*\(|\.display\s*\(\s*[\"'`]|toExternal\s*\(|hrefForExternal|URLHelper\.", JS),
    # --- UI actions -------------------------------------------------------
    ("ui_actions", r"\b(press|detailPress|itemPress|submit|search|select|tabSelect|selectionChange|rowSelectionChange|liveChange|change|beforeOpen|valueHelpRequest|delete|navButtonPress|confirm|cancel|close|refresh|cellClick|beforeRebindTable|initialise|loadItems|suggest|uploadComplete)\s*=\s*\"[^\"]+\"", XMLV | {".html", ".htm"}),
    ("ui_actions", r"\bon[A-Z]\w*\s*=\s*\"[^\"]*\"|<(?:x|p)?htmlb:(?:button|buttonGroupItem|link|menuItem|tabStripItem|breadCrumbItem)\b|followUpMenuId\s*=|<input[^>]+type=\"?(?:submit|button)|<button\b|<form[^>]*action=", {".htm", ".bsp", ".html"}),
    ("ui_actions", r"\bon(?:CellClick|RowSelection|HeaderClick|Select|Click|NavigationClick)\b|ONCELLCLICK", {".abap"}),
    ("ui_actions_js", r"getHeaderFooterOptions|oEditBtn|oPositiveAction|oNegativeAction|buttonList|aAdditionalSettingButtons|onEditPress|onBtnPressed|onBtnClick|new\s+(sap\.m\.)?(Button|MenuItem|OverflowToolbarButton)\s*\(|attachPress\s*\(", JS),
    ("fe_actions_annotation", r"UI\.DataFieldForAction|UI\.DataFieldForIntentBasedNavigation|DataFieldForAction|DataFieldForIntentBasedNavigation", {".xml", ".cds", ".asddls", ".ddls", ".acds"}),
    ("visibility", r"\b(visible|enabled|editable)\s*=\s*\"\{[^\"]*\}\"|UI\.Hidden|OperationAvailable|requiresSelection", XMLV | {".json", ".cds"}),
    # --- $metadata / annotations (Fiori elements: rules live here) --------
    ("metadata_operations", r"<(Action|Function|ActionImport|FunctionImport)\s+Name=\"[^\"]+\"[^>]*", {".xml", ".edmx"}),
    ("metadata_entity_sets", r"<EntitySet\s+Name=\"[^\"]+\"[^>]*", {".xml", ".edmx"}),
    ("annotation_rules", r"Nullable=\"false\"|sap:(creatable|updatable|deletable)=\"false\"|Common\.FieldControl|Core\.(Immutable|Computed|OperationAvailable)|Capabilities\.(Insert|Update|Delete)Restrictions|UI\.(CreateHidden|UpdateHidden|DeleteHidden|Hidden)|Common\.SideEffects|Common\.ValueList\b|Validation\.(Pattern|Minimum|Maximum|AllowedValues)|Common\.DraftRoot|Common\.Messages", {".xml", ".edmx", ".cds", ".asddls"}),
    ("annotation_ui", r"UI\.(LineItem|Facets|HeaderFacets|SelectionFields|FieldGroup|HeaderInfo|Identification|PresentationVariant|SelectionPresentationVariant|Chart|DataPoint|ReferenceFacet|CollectionFacet)\b|Capabilities\.(FilterRestrictions|SortRestrictions|SearchRestrictions)|Communication\.Contact|Common\.(Text|Label|DraftRoot|DraftNode|SemanticKey)\b", {".xml", ".edmx", ".cds", ".asddls"}),
    # --- validation and messages -----------------------------------------
    ("validation_client", r"required\s*=\s*\"true\"|maxLength\s*[=:]|constraints\s*[:=]|valueState(Text)?\s*=|setValueState\s*\(|ValidationException|validationError|parseError|sap\.ui\.model\.type\.|getMessageManager\s*\(|MessageManager|Messaging\.", JS | XMLV),
    ("messages", r"MessageBox\.(show|error|warning|confirm|information|success|alert)\s*\(|MessageToast\.show\s*\(|MessagePopover|MessageView", JS | XMLV),
    # --- classic BSP / ABAP -----------------------------------------------
    ("abap_call_function", r"CALL\s+FUNCTION\s+'[^']+'", ABAP | {".abap"}),
    ("abap_select", r"\bSELECT\b[\s\S]{0,80}?\bFROM\b\s+[\w/]+", {".abap", ".htm", ".bsp"}),
    ("abap_write", r"^\s*(INSERT|MODIFY|UPDATE|DELETE)\s+(?!ENTITIES|ADJACENT|TABLE\s+lt|lt_|ls_|gt_|<)[\w/]+|MODIFY\s+ENTITIES", {".abap", ".htm", ".bsp"}),
    ("abap_http", r"cl_http_client=>|cl_rest_|if_http_client", {".abap", ".htm", ".bsp"}),
    ("bsp_navigation", r"navigation->(goto_page|next_page|set_parameter|exit|call_application)|call_controller|create_controller|call_view|create_view|<bsp:(call|goto|parameter)\b|comp_id\s*=|m_parent", {".abap", ".htm", ".bsp", ".xml"}),
    ("bsp_controller_methods", r"METHODS?\s+(do_init|do_request|do_handle_event|do_handle_data|do_finish_input|do_initattributes|do_init_attributes)\b|\b(do_init|do_request|do_handle_event|do_handle_data|do_finish_input)\s+REDEFINITION", {".abap"}),
    ("bsp_state", r"set_cookie|get_cookie|keep_context|session_manager|get_form_field|get_header_field|application->\w+", {".abap", ".htm", ".bsp"}),
    ("abap_auth", r"AUTHORITY-CHECK|authorization\s+(master|instance)|@AccessControl", {".abap", ".htm", ".bsp", ".bdef", ".asbdef", ".cds", ".asddls"}),
    ("rap_behavior", r"^\s*(validation|determination|action|static\s+action|function|create|update|delete|persistent\s+table|draft\s+table|field\s*\()\b", {".bdef", ".asbdef"}),
]
COMPILED = [(c, re.compile(p, re.M | (re.I if c.startswith(("abap", "bsp", "rap")) else 0)), exts)
            for c, p, exts in PATTERNS]


def redact(s):
    s = BASIC_AUTH_RE.sub(r"\1[REDACTED]", s)
    s = re.sub(r"(Bearer\s+)[A-Za-z0-9._~+/=-]{8,}", r"\1[REDACTED]", s)
    s = SECRET_RE.sub(lambda m: m.group(0) if "[REDACTED]" in m.group(0)
                      else m.group(1) + m.group(2) + "[REDACTED]", s)
    s = URL_CRED_RE.sub(r"\1[REDACTED]@", s)
    return s


MINIFIED_TWINS = []
EXCLUDED = []
# mock data / metadata: URL hits there are counted, not listed (they bury real calls)
MOCK_RE = re.compile(r"(^|/)(localService|mockdata|mockserver|mock|model|data|test|tests|webapp/test)/[^/]*\.(json|xml)$"
                     r"|(^|/)metadata\.xml$|\.edmx$", re.I)
URL_CATS = {"sap_url", "external_url"}
COMMENT_RE = re.compile(r"^\s*(//|/\*|\*|\"|<!--)")


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".git"))
        names = set(filenames)
        for f in sorted(filenames):
            p = os.path.join(dirpath, f)
            if SKIP_FILE_RE.search(f) or os.path.islink(p):
                continue
            # deployed BSP apps ship minified X.js next to readable X-dbg.js: read the -dbg one
            dbg = re.sub(r"(\.controller)?\.js$", lambda m: "-dbg" + (m.group(1) or "") + ".js", f)
            if f.endswith(".js") and "-dbg" not in f and dbg in names:
                MINIFIED_TWINS.append(os.path.relpath(p, root))
                continue
            yield p


def ext_of(path):
    name = os.path.basename(path).lower()
    if name.endswith(".view.xml") or name.endswith(".fragment.xml"):
        return ".xml"
    return os.path.splitext(name)[1]


def read_text(path):
    try:
        if os.path.getsize(path) > MAX_FILE_BYTES:
            return None
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            return fh.read()
    except OSError:
        return None


def load_json(path):
    txt = read_text(path)
    if txt is None:
        return None
    try:
        return json.loads(txt)
    except ValueError:
        # tolerate // comments sometimes found in manifests
        try:
            return json.loads(re.sub(r"^\s*//.*$", "", txt, flags=re.M))
        except ValueError:
            return None


def find_line(text, needle):
    if not text or not needle:
        return None
    idx = text.find(needle)
    return text.count("\n", 0, idx) + 1 if idx >= 0 else None


def load_props(path):
    props = {}
    txt = read_text(path)
    if not txt:
        return props
    for line in txt.splitlines():
        line = line.strip()
        if not line or line[0] in "#!" or "=" not in line:
            continue
        k, v = line.split("=", 1)
        props[k.strip()] = v.strip()
    return props


def resolve_i18n(val, props):
    if isinstance(val, str):
        m = re.fullmatch(r"\{\{(.+?)\}\}", val.strip())
        if m:
            return {"key": m.group(1), "text": props.get(m.group(1))}
    return val


def manifest_facts(path, rel):
    m = load_json(path)
    if not isinstance(m, dict):
        return {"file": rel, "error": "not parseable JSON"}
    text = read_text(path)
    base = os.path.dirname(path)
    app = m.get("sap.app", {}) or {}
    ui5 = m.get("sap.ui5", {}) or {}
    ui = m.get("sap.ui", {}) or {}
    fiori = m.get("sap.fiori", {}) or {}
    i18n_rel = app.get("i18n")
    if isinstance(i18n_rel, dict):
        i18n_rel = i18n_rel.get("bundleUrl") or i18n_rel.get("bundleName")
    cand = [os.path.join(base, i18n_rel)] if isinstance(i18n_rel, str) and i18n_rel.endswith(".properties") else []
    cand.append(os.path.join(base, "i18n", "i18n.properties"))
    props = {}
    for c in cand:
        if os.path.isfile(c):
            props = load_props(c)
            break

    def L(needle):
        return find_line(text, needle)

    data_sources = {}
    for name, ds in (app.get("dataSources") or {}).items():
        st = ds.get("settings", {}) or {}
        typ = ds.get("type", "OData")
        data_sources[name] = {
            "uri": ds.get("uri"), "type": typ,
            "odataVersion": st.get("odataVersion", "2.0" if typ == "OData" else None),
            "localUri": st.get("localUri"), "annotations": st.get("annotations"),
            "line": L('"%s"' % name)}
    models = {}
    for name, md in (ui5.get("models") or {}).items():
        models[name or "(default)"] = {
            "type": md.get("type"), "dataSource": md.get("dataSource"),
            "settings": md.get("settings"), "preload": md.get("preload"),
            "uri": md.get("uri"), "line": L('"%s"' % name) if name else L('"models"')}
    routing = ui5.get("routing") or {}
    routes = routing.get("routes") or []
    if isinstance(routes, dict):  # old object notation
        routes = [dict(v, name=k) for k, v in routes.items()]
    targets = routing.get("targets") or {}
    tgt_out = {}
    fe_actions = []
    for tname, t in targets.items():
        opts = (t.get("options") or {}).get("settings") or {}
        tgt_out[tname] = {k: v for k, v in {
            "viewName": t.get("viewName"), "name": t.get("name"), "type": t.get("type"),
            "viewLevel": t.get("viewLevel"), "id": t.get("id"),
            "contextPath": opts.get("contextPath"), "entitySet": opts.get("entitySet"),
            "navigation": opts.get("navigation"), "line": L('"%s"' % tname)}.items() if v is not None}
        # FE V4 custom actions
        for cc_key, cc in (opts.get("controlConfiguration") or {}).items():
            for aname, a in ((cc or {}).get("actions") or {}).items():
                fe_actions.append({"target": tname, "control": cc_key, "action": aname,
                                   "def": a, "line": L('"%s"' % aname)})
        for aname, a in (((opts.get("content") or {}).get("header") or {}).get("actions") or {}).items():
            fe_actions.append({"target": tname, "control": "header", "action": aname,
                               "def": a, "line": L('"%s"' % aname)})
        for sname, s in (((opts.get("content") or {}).get("body") or {}).get("sections") or {}).items():
            for aname, a in ((s or {}).get("actions") or {}).items():
                fe_actions.append({"target": tname, "control": "section " + sname, "action": aname,
                                   "def": a, "line": L('"%s"' % aname)})
    # FE V2 pages and extension actions
    gen = m.get("sap.ui.generic.app") or {}
    ext = ((ui5.get("extends") or {}).get("extensions")) or {}
    for ctrl, cdef in (ext.get("sap.ui.controllerExtensions") or {}).items():
        for skey, sdef in ((cdef or {}).get("sap.ui.generic.app") or {}).items():
            for aname, a in ((sdef or {}).get("Actions") or {}).items():
                fe_actions.append({"target": ctrl, "control": skey, "action": aname,
                                   "def": a, "line": L('"%s"' % aname)})
    ctrl_ext = {k: (v or {}).get("controllerName") for k, v in (ext.get("sap.ui.controllerExtensions") or {}).items()}
    i18n_cfg = (app.get("i18n") if isinstance(app.get("i18n"), dict) else {}) or {}
    libs = list(((ui5.get("dependencies") or {}).get("libs") or {}).keys())
    inbounds = ((app.get("crossNavigation") or {}).get("inbounds")) or {}
    outbounds = ((app.get("crossNavigation") or {}).get("outbounds")) or {}
    return {
        "file": rel,
        "id": app.get("id"), "type": app.get("type"),
        "title": resolve_i18n(app.get("title"), props),
        "description": resolve_i18n(app.get("description"), props),
        "applicationVersion": (app.get("applicationVersion") or {}).get("version"),
        "sourceTemplate": (app.get("sourceTemplate") or {}).get("id"),
        "ach": app.get("ach"),
        "dataSources": data_sources, "models": models,
        "minUI5Version": (ui5.get("dependencies") or {}).get("minUI5Version"),
        "libs": libs, "rootView": ui5.get("rootView"),
        "deviceTypes": ui.get("deviceTypes"),
        "fiori": {"registrationIds": fiori.get("registrationIds"), "archeType": fiori.get("archeType")},
        "inbounds": {k: {"semanticObject": v.get("semanticObject"), "action": v.get("action"),
                         "parameters": ((v.get("signature") or {}).get("parameters"))}
                     for k, v in inbounds.items()},
        "outbounds": {k: {"semanticObject": v.get("semanticObject"), "action": v.get("action")}
                      for k, v in outbounds.items()},
        "routing": {"config": routing.get("config"),
                    "routes": [{"name": r.get("name"), "pattern": r.get("pattern"),
                                "target": r.get("target"), "line": L('"%s"' % r.get("name"))}
                               for r in routes],
                    "targets": tgt_out},
        "fe_v2_pages": gen.get("pages"),
        "fe_custom_actions": fe_actions,
        "extends": list(ext.keys()),
        "controller_extensions": ctrl_ext,
        "supportedLocales": i18n_cfg.get("supportedLocales"),
        "flexEnabled": ui5.get("flexEnabled"),
        "single_line_file": text.count("\n") < 3 and len(text) > 500,
        "abap_uri": (m.get("sap.platform.abap") or {}).get("uri"),
        "i18n_keys_loaded": len(props),
    }


LEGACY_PATTERNS = {
    "serviceUrl": r"serviceUrl\s*:\s*[\"']([^\"']+)",
    "masterCollection": r"masterCollection\s*:\s*[\"']([^\"']+)",
    "scaffolding": r"sap\.ca\.scfld\.md\.\w+",
    "routes": r"[\"']?(\w+)[\"']?\s*:\s*\{\s*[\"']?pattern[\"']?\s*:\s*[\"']([^\"']*)[\"']\s*,\s*[\"']?view(?:Name)?[\"']?\s*:\s*[\"']([^\"']+)",
    "viewPath": r"viewPath\s*[\"']?\s*:\s*[\"']([^\"']+)",
    "libs": r"[\"']libs[\"']\s*:\s*\[([^\]]*)\]",
    "componentName": r"(?:ComponentBase|UIComponent)\.extend\s*\(\s*[\"']([^\"']+)",
}


def legacy_facts(path, rel):
    """Apps without manifest.json: metadata in Component.js / Configuration.js."""
    text = read_text(path) or ""
    out = {"file": rel}
    for k, rx in LEGACY_PATTERNS.items():
        found = []
        for m in re.finditer(rx, text):
            g = m.groups() or (m.group(0),)
            val = g if len(g) > 1 else g[0]
            if k == "routes":
                val = {"name": g[0], "pattern": g[1], "view": g[2]}
            found.append({"value": val,
                          "line": text.count("\n", 0, m.start()) + 1, "col": m.start() - text.rfind("\n", 0, m.start())})
        if found:
            out[k] = found
    return out if len(out) > 1 else None


def guess_type(manifests, classic_pages, legacy=None):
    if manifests:
        mf = manifests[0]
        libs = set(mf.get("libs") or [])
        tgts = (mf.get("routing") or {}).get("targets") or {}
        names = " ".join(str(t.get("viewName", "")) for t in tgts.values())
        if libs & {"sap.fe.templates", "sap.fe.core"} or "sap.fe.templates" in names:
            kind = "Fiori elements V4"
        elif "sap.suite.ui.generic.template" in libs or mf.get("fe_v2_pages"):
            kind = "Fiori elements V2"
        else:
            kind = "UI5 freestyle"
        if classic_pages:
            kind += " + classic BSP pages (mixed - ask scope)"
        return kind
    if legacy:
        sc = any("scaffolding" in l for l in legacy)
        kind = "UI5 freestyle (legacy, no manifest.json" + ("; sap.ca.scfld scaffolding)" if sc else ")")
        if classic_pages:
            kind += " + classic BSP pages (mixed - ask scope)"
        return kind
    if classic_pages:
        return "classic BSP"
    return "unknown (no manifest.json, no BSP pages)"


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("folder")
    ap.add_argument("--max-hits", type=int, default=400, help="max hits per category")
    ap.add_argument("--no-files", action="store_true", help="omit the per-file list")
    ap.add_argument("--exclude", action="append", default=[], metavar="GLOB",
                    help="skip files matching this glob (repeatable), e.g. '*.parsed.xml'")
    a = ap.parse_args()
    root = os.path.abspath(a.folder)
    if not os.path.isdir(root):
        print(json.dumps({"error": "folder not found: %s" % a.folder}))
        return 2

    files, manifests, i18n_langs, anno, metadata, classic_pages, skipped_big = [], [], set(), [], [], [], []
    hits = {}
    legacy = []
    mock_url_hits = {}
    classic_controllers, classic_handlers = [], []
    js_sources = []
    ext_count = {}
    total = 0
    for p in walk(root):
        rel = os.path.relpath(p, root)
        if any(fnmatch.fnmatch(rel, g) or fnmatch.fnmatch(os.path.basename(rel), g) for g in a.exclude):
            EXCLUDED.append(rel)
            continue
        try:
            size = os.path.getsize(p)
        except OSError:
            continue
        total += size
        files.append({"path": rel, "bytes": size})
        e = ext_of(p)
        ext_count[e or "(none)"] = ext_count.get(e or "(none)", 0) + 1
        base = os.path.basename(p).lower()
        if base == "manifest.json" or base.endswith(".manifest.json"):
            manifests.append(manifest_facts(p, rel))
        m = re.match(r"i18n(?:_([a-z]{2}(?:_[A-Za-z]{2})?))?\.properties$", base)
        if base in ("component.js", "component-dbg.js", "configuration.js", "configuration-dbg.js"):
            lf = legacy_facts(p, rel)
            if lf:
                legacy.append(lf)
        if m:
            i18n_langs.add(m.group(1) or "(default)")
        if base == "metadata.xml" or base.endswith(".edmx") or "$metadata" in base:
            metadata.append(rel)
        if e == ".xml" and ("annotation" in base or "/annotations/" in rel.replace(os.sep, "/")):
            anno.append(rel)
        if e not in TEXT_EXT and not base.endswith((".view.xml", ".fragment.xml")):
            continue
        text = read_text(p)
        if text is None:
            skipped_big.append(rel)
            continue
        if e in {".htm", ".bsp"} and re.search(r"<%|<htmlb:|<bsp:|<xhtmlb:|<phtmlb:", text):
            classic_pages.append(rel)
        elif ".wapa." in base and e in {".htm", ".bsp", ".xml", ""}:
            classic_pages.append(rel)
        elif e == ".abap" and re.search(r"CL_BSP_CONTROLLER2|INHERITING\s+FROM\s+cl_bsp_controller|do_request\s+REDEFINITION", text, re.I):
            classic_controllers.append(rel)
        elif e == ".abap" and re.search(r"OnInitialization|OnInputProcessing|OnManipulation|OnLayout|OnRequest|OnCreate", base, re.I):
            classic_handlers.append(rel)
        if e in {".js", ".ts", ".mjs"}:
            js_sources.append(text)
        lines = text.splitlines()
        is_mock = bool(MOCK_RE.search(rel.replace(os.sep, "/")))
        for cat, rx, exts in COMPILED:
            if exts is not None and e not in exts:
                continue
            if is_mock and cat in URL_CATS:
                n = len(rx.findall(text))
                if n:
                    mock_url_hits[rel] = mock_url_hits.get(rel, 0) + n
                continue
            lst = hits.setdefault(cat, [])
            if len(lst) >= a.max_hits:
                continue
            for mt in rx.finditer(text):
                ln = text.count("\n", 0, mt.start()) + 1
                line_txt = lines[ln - 1].strip() if ln <= len(lines) else ""
                hit = {"file": rel, "line": ln, "match": redact(mt.group(0))[:160]}
                if len(line_txt) > 500:  # minified: give column and a window instead of the line
                    col = mt.start() - (text.rfind("\n", 0, mt.start()) + 1)
                    hit.update(col=col + 1, minified=True,
                               text=redact(lines[ln - 1][max(0, col - 80):col + 120]).strip())
                else:
                    hit["text"] = redact(line_txt)[:200]
                    if COMMENT_RE.match(line_txt) or (e != ".abap" and re.match(r"^\s*\*", line_txt)):
                        hit["commented"] = True
                if e in {".abap"} and re.match(r"^\s*(\*|\")", line_txt):
                    hit["commented"] = True
                lst.append(hit)
                if len(lst) >= a.max_hits:
                    break

    # handlers referenced in XML views/fragments but not defined in any JS file
    js_text = "\n".join(js_sources)
    missing = []
    for h in hits.get("ui_actions", []):
        mt = re.search(r'=\s*"\.?([A-Za-z_$][\w$]*)"', h.get("match", ""))
        if not mt or not h["file"].endswith(".xml"):
            continue
        name = mt.group(1)
        if not re.search(r"\b%s\s*[:=]\s*(async\s+)?function|\b%s\s*\(" % (re.escape(name), re.escape(name)), js_text):
            missing.append({"handler": name, "file": h["file"], "line": h["line"]})

    locale_gaps = []
    for mf in manifests:
        for loc in (mf.get("supportedLocales") or []):
            if loc and loc.replace("-", "_").lower() not in {l.lower() for l in i18n_langs}:
                locale_gaps.append({"manifest": mf.get("file"), "locale": loc, "issue": "declared in supportedLocales, no i18n_%s.properties" % loc})

    out = {
        "root": root,
        "i18n_locale_gaps": locale_gaps,
        "handlers_not_defined_in_source": missing,
        "app_type_guess": guess_type(manifests, classic_pages, legacy),
        "legacy_component": legacy,
        "minified_twins_skipped": MINIFIED_TWINS,
        "totals": {"files": len(files), "bytes": total, "by_extension": dict(sorted(ext_count.items()))},
        "manifests": manifests,
        "classic_bsp_pages": sorted(set(classic_pages)),
        "classic_bsp_controllers": classic_controllers,
        "classic_bsp_event_handlers": classic_handlers,
        "excluded_by_option": EXCLUDED,
        "i18n_languages": sorted(i18n_langs),
        "metadata_files": metadata,
        "annotation_files": anno,
        "skipped_large_files": skipped_big,
        "hits": {k: v for k, v in hits.items() if v},
        "url_hits_in_mock_or_metadata_files": mock_url_hits,
        "hit_counts": {k: len(v) for k, v in hits.items() if v},
        "note": "Line numbers refer to the file read (X-dbg.js when it exists). All hits are candidates from regex search; verify each in the file before reporting. Secrets are redacted.",
    }
    if not a.no_files:
        out["files"] = files
    json.dump(out, sys.stdout, indent=1, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
