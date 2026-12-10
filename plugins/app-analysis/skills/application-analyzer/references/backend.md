# Backend tracing (read-only)

Use when the user has SAP read tools (e.g. the OID MCP server: `search_object`, `get_source`, `get_class_include`, `get_table`, `run_query`) or the backend source is in the folder. **Read only**: never write, activate, lock or create anything (see the user's SAP read-only rules). Re-read sources in this run; never rely on memory.

## 1. From the app to the service
| App says | Service type | Next |
|---|---|---|
| `/sap/opu/odata4/<ns>/<binding>/srvd/<ns>/<srvd>/0001/` | RAP / OData V4 | Service binding `<ns><binding>` → service definition `<srvd>` (`get_source SRVB/SRVD`) |
| `/sap/opu/odata4/…/srvd_a2x/…` | RAP Web API (V4) | as above |
| `/sap/opu/odata/<ns>/<NAME>_SRV/` + annotation model URI `…CATALOGSERVICE…Annotations(TechnicalName='…_ANNO_MDL')` | SEGW (Gateway V2) | `search_object <ns>*<name>*` → project (IWPR), `…_MPC(_EXT)`, `…_DPC(_EXT)`; CDS view if "referenced data source" |
| `/sap/opu/odata/sap/<NAME>_CDS/` | CDS `@OData.publish: true` (V2) | the CDS view `<NAME>` |
| `/sap/bc/…` (ICF) | REST / HTTP handler | ICF node handler class (`run_query` on ICFSERVICE/ICFHANDLER) |

## 2. Per stack: what to read

**RAP (managed/unmanaged)**
1. SRVD: exposed entities and aliases.
2. C (projection) view + projection BDEF (+ projection behavior class, e.g. `augment`, `precheck`).
3. TP/R view + BDEF: persistent/draft tables, `mapping for`, fields (`readonly`, `mandatory`, `features`), operations, actions/functions + parameters (abstract entities), validations/determinations + triggers, side effects, `authorization master (global/instance)`, `etag`, `lock`.
4. Behavior pool: `get_class_include <class> implementations` (local classes = CCIMP). It can be large: list the methods with line ranges first (regex `METHOD (\w+)` … `ENDMETHOD`), then read only what you need. Cite as "BP line N" and define that convention in the report.
   - Feature control (`get_instance_features`), authorization (`get_global_authorizations`, `get_instance_authorizations`, helper classes), validations (messages, `%element`), determinations, actions.
   - Beware: `MODIFY … UPDATE FIELDS ( … )` overrides `%control` – check which statement wins before calling something a bug.
5. Virtual elements: `@ObjectModel.virtualElementCalculatedBy` → class `if_sadl_exit_calc_element_read~calculate`.
6. Messages: exception class constants → message class → `run_query` on T100 (`sprsl = 'E'`). Search all `cx=>` references to find unused messages.

**SEGW (Gateway V2)**
1. DPC_EXT: which `*_GET_ENTITYSET` / `*_GET_ENTITY` / `*_CREATE_ENTITY` / `EXECUTE_ACTION` are redefined. Custom URL parameters (read from `~request_uri`), own SQL, paging/sorting/count handling.
2. MPC_EXT: model changes (annotations, value helps).
3. Data source CDS view(s): follow `select from` / joins / unions down to the tables. Parameter views: how the UI passes parameters (binding path `Entity(p1=…,p2=…)/Set`).

**CDS (any)**
- Every view in the chain: joins (inner join = rows can disappear), unions (branches with different meaning), `case`/`coalesce` fallbacks, parameters, associations used for texts.
- Access control: `search_object` finds the DCLS; `get_source` cannot read it → `run_query "SELECT dclname, source FROM acmdclsrc WHERE dclname = '<DCL>'"`. Check that each aspect compares the right field (e.g. `matnr` vs `BEGRU`).
- Metadata extensions (DDLX) cannot be read with `get_source`: take the screen layout from the live `$metadata`/annotations (`probe_service.py`) and say so.

**Customizing / master data used by the logic**
- `get_table <table>`: delivery class (`C` = customizing), maintenance allowed, foreign keys. `run_query` for a few rows to give examples (no personal data).
- Number ranges: `run_query` on NRIV (`object = '<NR object>'`) – intervals are client-specific; say which client you read.

## 3. Live system facts (via probe_service.py, GET only)
- English labels, list columns, filters, facets, actions, restrictions, side effects, hidden fields.
- Record count and 2-5 sample rows for examples (user fields are redacted by the script).
- For report apps: one realistic selection (e.g. last month) to show a typical result and to observe runtime.
- Read in the client the user names (test client, e.g. 200); code is client-independent, customizing and data are not.

## 4. Writers ("who fills the table")
- RAP BO of this app (create/update/delete/actions), other apps' BOs (`search_object` on the table name, `where-used`), standard SAP processes (MM postings, period closing) – mark those as "standard SAP behaviour", not as code found.
- Customizing tables: delivery class C + maintenance view/SM30.
- Never guess: if not found, "No write path found in the analyzed sources".

## 5. Known traps
- Mock metadata in `localService/` can be in another language or outdated – prefer the live `$metadata`.
- Nested facets: a collection facet's label is the section title; reference facets inside are sub-sections.
- `#NOT_REQUIRED` on a CDS view still applies an existing DCL (it only suppresses the warning).
- History tables (MBEWH, MARDH, MCHBH …) hold end-of-period values and are only written when the next period has a movement – "latest record ≤ period" logic is normal.
