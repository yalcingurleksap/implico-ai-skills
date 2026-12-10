#!/usr/bin/env python3
"""Read-only probe of an OData V2/V4 service behind a UI5/Fiori app (GET only).

Collects what a specification needs and writes it as JSON + raw files:
  - $metadata: entity sets, entity types with properties (type, length, label, sap:* flags),
    navigation, function imports / actions / functions
  - annotations (inline in $metadata and separate annotation documents, e.g. the V2
    CATALOGSERVICE annotation model): every <Annotations Target> as plain JSON, vocabulary
    aliases resolved (SAP__UI.LineItem -> UI.LineItem)
  - optional: row count and a few sample rows of one entity set (user fields removed)

Connection: same as fetch_bsp.py (run-api-test profiles, BAS destination via Cloud Connector,
credentials from ~/.config/sap-api-test/credentials.env at run time, never printed).

Usage:
  probe_service.py --dest OIDCLNT200 --manifest <app>/manifest.json --out <dir>
  probe_service.py --system oid200 --service /sap/opu/odata4/.../0001/ --out <dir> \
      --entity OpeningHours --top 3 --count
  probe_service.py --dest OIDCLNT200 --service /sap/opu/odata/ico/DC_STOCK_OVERVIEW_SRV/ \
      --annotations "/sap/opu/odata/IWFND/CATALOGSERVICE;v=2/Annotations(...)/$value/" \
      --entity xICOxDCI_INVENTORY_STOCK_OVRVW --params "p_month='11',p_year='2026'" --top 5 --out <dir>
Run with python3 -I. Output: <out>/probe.json, <out>/metadata.xml, <out>/annotations_<n>.xml.
"""
import argparse
import importlib.util
import json
import os
import re
import sys
import urllib.parse
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location("fetch_bsp", os.path.join(HERE, "fetch_bsp.py"))
fb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(fb)

USER_FIELD_RE = re.compile(r"(?i)(created_?by|changed_?by|last_?changed_?by|ernam|aenam|usnam|uname|"
                           r"e_?mail|phone|telephone|fax|user_?name|username)$")


def local(tag):
    return tag.rsplit("}", 1)[-1]


def short_vocab(namespace):
    """com.sap.vocabularies.UI.v1 -> UI, Org.OData.Capabilities.V1 -> Capabilities."""
    parts = namespace.split(".")
    return parts[-2] if len(parts) >= 2 else namespace


def alias_map(root):
    amap = {}
    for el in root.iter():
        if local(el.tag) in ("Include", "Schema") and el.get("Namespace"):
            if el.get("Alias"):
                amap[el.get("Alias")] = el.get("Namespace")
    return amap


def norm_term(term, amap):
    prefix, _, name = term.rpartition(".")
    ns = amap.get(prefix, prefix)
    return f"{short_vocab(ns)}.{name}" if ns else name


def norm_target(target, amap):
    m = re.match(r"^([\w.]+)\(([\w.]*)\)(.*)$", target)
    if m:  # bound operation: ns.copy(ns.Type)/param
        return f"{m.group(1).rsplit('.', 1)[-1]}({m.group(2).rsplit('.', 1)[-1]}){m.group(3)}"
    head, sep, rest = target.partition("/")
    prefix, _, name = head.rpartition(".")
    if prefix in amap or prefix.startswith(("com.", "SAP__", "cds_")) or "." in prefix:
        head = name
    return head + (sep + rest if sep else "")


SIMPLE_ATTRS = ("String", "Path", "PropertyPath", "NavigationPropertyPath", "AnnotationPath", "Bool",
                "Int", "Decimal", "EnumMember", "Date", "DateTimeOffset", "Guid", "Float")


def value_of(el, amap):
    """Convert an annotation expression (attribute or child element) to plain JSON."""
    t = local(el.tag)
    if t == "Record":
        return record_of(el, amap)
    if t == "Collection":
        return [value_of(x, amap) for x in el]
    if t in ("String",):
        return (el.text or "").strip()
    if t in ("PropertyPath", "NavigationPropertyPath", "AnnotationPath", "Path", "EnumMember", "Bool", "Int",
             "Decimal", "Date"):
        return {t: (el.text or "").strip()}
    for a in SIMPLE_ATTRS:
        if el.get(a) is not None:
            v = el.get(a)
            if a == "String":
                return v
            if a == "Bool":
                return v == "true"
            if a in ("Int", "Decimal"):
                return v
            if a == "EnumMember":
                v = " ".join(norm_term(x.split("/")[0], amap) + ("/" + x.split("/", 1)[1] if "/" in x else "")
                             for x in v.split())
            return {a: v}
    kids = [k for k in el if local(k.tag) != "Annotation"]
    if not kids:
        return True if t == "Annotation" else None  # e.g. <Annotation Term="UI.Hidden"/>
    if len(kids) == 1:
        return value_of(kids[0], amap)
    return [value_of(k, amap) for k in kids]


def record_of(rec, amap):
    out = {}
    if rec.get("Type"):
        out["@type"] = norm_term(rec.get("Type"), amap)
    for pv in rec:
        t = local(pv.tag)
        if t == "PropertyValue":
            out[pv.get("Property")] = value_of(pv, amap)
        elif t == "Annotation":
            out["@" + norm_term(pv.get("Term"), amap)] = value_of(pv, amap)
    return out


def parse_annotations(root, amap, into):
    for ann_block in root.iter():
        if local(ann_block.tag) != "Annotations":
            continue
        target = norm_target(ann_block.get("Target", ""), amap)
        bucket = into.setdefault(target, {})
        for ann in ann_block:
            if local(ann.tag) != "Annotation":
                continue
            key = norm_term(ann.get("Term"), amap) + (("#" + ann.get("Qualifier")) if ann.get("Qualifier") else "")
            bucket[key] = value_of(ann, amap)
    # V4 inline annotations directly on properties / entity types are rare in SAP services; ignored


def parse_metadata(xml_bytes):
    root = ET.fromstring(xml_bytes)
    amap = alias_map(root)
    version = root.get("Version")
    out = {"edmx_version": version, "entity_sets": {}, "entity_types": {}, "operations": [], "aliases": amap}
    for el in root.iter():
        t = local(el.tag)
        if t == "EntitySet":
            out["entity_sets"][el.get("Name")] = {"type": el.get("EntityType", "").rsplit(".", 1)[-1],
                                                  **{k.split("}")[-1]: v for k, v in el.attrib.items()
                                                     if "sap" in k or k.startswith("{http://www.sap")}}
        elif t == "EntityType":
            props = []
            for p in el:
                pt = local(p.tag)
                if pt == "Property":
                    d = {"name": p.get("Name"), "type": p.get("Type")}
                    for k in ("MaxLength", "Precision", "Scale", "Nullable"):
                        if p.get(k) is not None:
                            d[k] = p.get(k)
                    for k, v in p.attrib.items():
                        if k.startswith("{http://www.sap.com/Protocols/SAPData}"):
                            d["sap:" + k.split("}")[1]] = v
                    props.append(d)
            keys = [r.get("Name") for r in el.iter() if local(r.tag) == "PropertyRef"]
            navs = [{"name": n.get("Name"), "type": n.get("Type") or n.get("ToRole")} for n in el
                    if local(n.tag) == "NavigationProperty"]
            out["entity_types"][el.get("Name")] = {"keys": keys, "properties": props, "navigation": navs}
        elif t in ("FunctionImport", "Action", "Function", "ActionImport"):
            params = [{"name": p.get("Name"), "type": p.get("Type")} for p in el if local(p.tag) == "Parameter"]
            d = {"kind": t, "name": el.get("Name"), "bound": el.get("IsBound"), "parameters": params}
            for k, v in el.attrib.items():
                if k.startswith("{http://www.sap.com/Protocols/SAPData}") or k in ("m:HttpMethod",) or "HttpMethod" in k:
                    d[k.split("}")[-1]] = v
            out["operations"].append(d)
    anns = {}
    parse_annotations(root, amap, anns)
    # labels from annotations (V4) into properties
    for tname, et in out["entity_types"].items():
        for p in et["properties"]:
            a = anns.get(f"{tname}/{p['name']}", {})
            for term in ("Common.Label", "Common.QuickInfo", "Common.Heading", "Common.Text", "UI.Hidden",
                         "Core.Computed", "Core.Immutable", "Common.FieldControl"):
                if term in a:
                    p[term] = a[term]
    return out, anns


def ui_summary(anns):
    """Compact view of the screen-relevant annotations per entity type."""
    keep = ("UI.HeaderInfo", "UI.LineItem", "UI.SelectionFields", "UI.Facets", "UI.HeaderFacets",
            "UI.Identification", "UI.FieldGroup", "UI.PresentationVariant", "UI.SelectionPresentationVariant",
            "Capabilities.InsertRestrictions", "Capabilities.UpdateRestrictions", "Capabilities.DeleteRestrictions",
            "Capabilities.FilterRestrictions", "Common.DraftRoot", "Common.SideEffects", "Common.SemanticKey")
    out = {}
    for target, terms in anns.items():
        if "/" in target:
            hidden = [k for k in terms if k in ("UI.Hidden", "UI.HiddenFilter")]
            if hidden:
                out.setdefault("_hidden_fields", {})[target] = hidden
            continue
        sel = {k: v for k, v in terms.items() if k.split("#")[0] in keep}
        if sel:
            out[target] = sel
    return out


def strip_row(row, keep_user):
    clean = {}
    for k, v in row.items():
        if k.startswith(("__", "@odata")) or isinstance(v, dict) and "__deferred" in v:
            continue
        if not keep_user and USER_FIELD_RE.search(k):
            clean[k] = "[REDACTED]"
            continue
        clean[k] = v
    return clean


def main():
    ap = argparse.ArgumentParser(description="Read-only OData probe for app specifications (GET only)")
    ap.add_argument("--system"); ap.add_argument("--dest"); ap.add_argument("--url"); ap.add_argument("--client")
    ap.add_argument("--cred-name")
    ap.add_argument("--manifest", help="app manifest.json: takes the main service and annotation URIs from it")
    ap.add_argument("--service", help="service root URI, e.g. /sap/opu/odata4/.../0001/")
    ap.add_argument("--annotations", action="append", default=[], help="extra annotation document URI (repeatable)")
    ap.add_argument("--lang", default="EN", help="sap-language for labels (default EN)")
    ap.add_argument("--entity", help="entity set for count/sample")
    ap.add_argument("--params", help="V2 parameterized entity: \"p_month='11',p_year='2026'\" -> Entity(...)/Set")
    ap.add_argument("--filter", help="$filter for count/sample")
    ap.add_argument("--select", help="$select for the sample")
    ap.add_argument("--top", type=int, default=0, help="sample rows (0 = none, max 20)")
    ap.add_argument("--count", action="store_true", help="read the row count")
    ap.add_argument("--extra", action="append", default=[], help="extra custom query parameter k=v (e.g. SumOnly=X)")
    ap.add_argument("--keep-user-fields", action="store_true", help="do not redact user/e-mail/phone fields")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()

    service, anno_uris, odata_version = a.service, list(a.annotations), None
    if a.manifest:
        m = json.load(open(a.manifest, encoding="utf-8"))
        ds = (m.get("sap.app") or {}).get("dataSources") or {}
        main_ds = next((v for v in ds.values() if v.get("type", "OData") == "OData"), None)
        if main_ds and not service:
            service = main_ds.get("uri")
            odata_version = (main_ds.get("settings") or {}).get("odataVersion")
        for v in ds.values():
            if v.get("type") == "ODataAnnotation" and str(v.get("uri", "")).startswith("/"):
                anno_uris.append(v["uri"])
    if not service:
        fb.die("give --service or --manifest")
    service = service if service.endswith("/") else service + "/"
    conn = fb.connection(a)
    os.makedirs(a.out, exist_ok=True)
    print(f"system {conn['name']}, URL {conn['base']}, client {conn['client'] or '(default)'}, GET only",
          file=sys.stderr)
    lang = "sap-language=" + urllib.parse.quote(a.lang)

    st, body, _ = fb.get(conn, service + "$metadata?" + lang, "application/xml")
    if st != 200:
        fb.die(f"$metadata: HTTP {st}: {body[:300]!r}")
    open(os.path.join(a.out, "metadata.xml"), "wb").write(body)
    meta, anns = parse_metadata(body)
    v4 = (meta["edmx_version"] or "").startswith("4") or odata_version == "4.0"
    result = {"service": service, "odata_version": "4.0" if v4 else "2.0", "language": a.lang,
              "system": conn["name"], "client": conn["client"], **meta}

    for i, uri in enumerate(anno_uris, 1):
        sep = "&" if "?" in uri else "?"
        st, abody, _ = fb.get(conn, uri + sep + lang, "application/xml")
        result.setdefault("annotation_documents", []).append({"uri": uri, "status": st})
        if st == 200:
            open(os.path.join(a.out, f"annotations_{i}.xml"), "wb").write(abody)
            try:
                aroot = ET.fromstring(abody)
                parse_annotations(aroot, {**alias_map(aroot)}, anns)
            except ET.ParseError as e:
                result["annotation_documents"][-1]["error"] = str(e)
    result["annotations"] = anns
    result["ui_summary"] = ui_summary(anns)

    if a.entity:
        path = f"{a.entity}({a.params})/Set" if a.params else a.entity
        q = {}
        etype = meta["entity_types"].get((meta["entity_sets"].get(a.entity) or {}).get("type", ""), {})
        if a.filter:
            q["$filter"] = a.filter
        elif v4 and "IsActiveEntity" in etype.get("keys", []):
            # draft-enabled RAP entity: $count / reads without this filter return HTTP 400
            q["$filter"] = "IsActiveEntity eq true"
            result["auto_filter"] = q["$filter"]
        for kv in a.extra:
            k, _, v = kv.partition("=")
            q[k] = v
        if a.count:
            if v4:
                st, cbody, _ = fb.get(conn, service + path + "/$count?" + urllib.parse.urlencode(q, quote_via=urllib.parse.quote),
                                      "text/plain")
                result["count"] = cbody.decode().strip() if st == 200 else f"HTTP {st}"
            else:  # V2: $count fails on parameterized sets, $inlinecount works everywhere
                qc = dict(q, **{"$top": "0", "$inlinecount": "allpages", "$format": "json"})
                st, cbody, _ = fb.get(conn, service + path + "?" + urllib.parse.urlencode(qc, quote_via=urllib.parse.quote),
                                      "application/json")
                result["count"] = (json.loads(cbody).get("d", {}).get("__count") if st == 200 else f"HTTP {st}")
        if a.top:
            q2 = dict(q, **{"$top": str(min(a.top, 20))})
            if a.select:
                q2["$select"] = a.select
            if not v4:
                q2["$format"] = "json"
            st, sbody, _ = fb.get(conn, service + path + "?" + urllib.parse.urlencode(q2, quote_via=urllib.parse.quote),
                                  "application/json")
            if st == 200:
                data = json.loads(sbody)
                rows = data.get("value") if v4 else (data.get("d", {}).get("results") or data.get("d", []))
                result["sample"] = [strip_row(r, a.keep_user_fields) for r in (rows or [])]
            else:
                result["sample_error"] = f"HTTP {st}: {sbody[:300].decode('utf-8', 'replace')}"

    with open(os.path.join(a.out, "probe.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, indent=1, ensure_ascii=False)
    print(json.dumps({"out": a.out, "entity_sets": len(meta["entity_sets"]), "operations": len(meta["operations"]),
                      "annotation_targets": len(anns), "ui_targets": [k for k in result["ui_summary"] if not k.startswith("_")],
                      "count": result.get("count"), "sample_rows": len(result.get("sample", []))}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
