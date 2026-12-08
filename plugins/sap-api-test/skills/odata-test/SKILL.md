---
name: odata-test
description: Run OData API tests against Implico SAP systems (OID / OKE) instead of Postman - read/query, create/update/delete with CSRF and ETag, RAP actions and functions - from JSON test files in the repo (tests/api/*.json). Use when the user wants to test, call or check an OData/RAP service or service binding in OID or OKE, asks for an "API test" or a Postman replacement, or wants to create or run a test file for a service.
argument-hint: "<test file or service binding> [system, e.g. oid200]"
---

# OData API tests on Implico SAP systems

Runner: `python3 "${CLAUDE_SKILL_DIR}/odata_test.py"` (Python 3, standard library only). Test files: `tests/api/<app>.json` in the user's workspace, one file per service.

## Systems
Profiles are in `${CLAUDE_SKILL_DIR}/systems.json` and can be extended in `~/.config/sap-api-test/systems.json` (same format). Show them with `python3 "${CLAUDE_SKILL_DIR}/odata_test.py" --systems`.

| System | Connection | Client | Writes |
|---|---|---|---|
| `oid100` | BAS destination `OIDCLNT100` | 100 | no (development client) |
| `oid200` | BAS destination `OIDCLNT200` | 200 | yes, with confirmation |
| `oke200` | BAS destination `OKECLNT200` | 200 | no |

- From SAP Business Application Studio, the systems are reachable only through the destinations (`http://<DEST>.dest`, through the BAS proxy). The direct hosts (e.g. `https://ldcioid.devsys.net.sap:44300`) are not reachable from BAS.
- Outside BAS, the user sets `SAP_<SYSTEM>_URL` to the direct host.

## Hard rules
- **Only OData data.** Never change code, objects, customizing or transports through this skill.
- **Writes only on systems with `allowWrite: true`, and every write needs a confirmation in this run.** Write = POST, PATCH, PUT, DELETE and every action call. Before `--allow-write`: show the write steps (`--list`) with method, path and body and ask the user (AskUserQuestion). A confirmation covers one run of one file on one system. Without confirmation use `--read-only`. Never edit a profile to set `allowWrite: true` without the user asking for that explicitly.
- **Clean up test data.** A file with create steps has `cleanup` steps that delete what was created. Mark test records (e.g. a reference field `API-TEST-{runId}`). Use `--no-cleanup` only when the user wants to see the data; then give them the key and offer to delete it later. If a cleanup fails, say exactly what remains and remove it.
- **Credentials only from the environment:** `SAP_<SYSTEM>_USER` / `SAP_<SYSTEM>_PASSWORD` (e.g. `SAP_OID200_USER`), fallback `SAP_USER` / `SAP_PASSWORD`. Never write them into files, test files, Jira or chat. If they are missing, tell the user to set them in their shell profile. If the user pastes a password into the chat, use it only as an environment variable of the command and recommend changing it.
- **Values from the target system and client.** Customizing differs between clients (e.g. document types). Before a create, read existing records of the service in the target system (`$select`, `$top`) and take valid values from there.
- Write the report in the language the user wrote in.

## Input
`$ARGUMENTS` = a test file, or a service binding / service name, optionally followed by a system name. If it is a binding and no test file exists, create one (step 2).

## Step 1 - Check the setup
1. Pick the system: argument, else `"system"` in the test file. Unknown → show `--systems` and ask.
2. Check without printing values that `SAP_<SYSTEM>_USER` / `SAP_<SYSTEM>_PASSWORD` (or `SAP_USER` / `SAP_PASSWORD`) are set.

## Step 2 - Create a test file (when none exists)
1. Read the service binding, service definition, projection views and behavior definitions (with the SAP MCP read tools if available, otherwise ask the user for the sources). Re-read; never from memory.
2. Service path (OData V4): `/sap/opu/odata4/<ns>/<binding>/<group>/<ns>/<service definition>/0001/`, lowercase, namespace without slashes. `<group>` is `srvd` for UI services and `srvd_a2x` for Web APIs (`provider contracts odata_v4_webapi`). Examples: `/ICO/RNUI_TRANSACTION_V4` → `/sap/opu/odata4/ico/rnui_transaction_v4/srvd/ico/rnui_transaction/0001/`; `/ICO/RNWA_POSV4` → `/sap/opu/odata4/ico/rnwa_posv4/srvd_a2x/ico/rnwa_pos/0001/`. Verify with the first `$metadata` step; on 404 ask the user for the URL from the service binding in ADT.
3. Read `$metadata` (read-only run) and check every field of a payload: name, type (`Edm.Date` = `"2026-12-07"`, `Edm.TimeOfDay` = `"10:15:00"`, `Edm.Decimal` = number, `Edm.Guid` = key without quotes), max length.
4. Before adding write steps, read the behavior pool:
   - validations (mandatory values)
   - additional save / `save_modified` (does a create start background processing?)
   - instance features (which fields and operations are allowed in which status; fields set read-only → no PATCH test)
   - draft: if the **projection** BDEF has no `use draft`, the service works on active instances only (no `IsActiveEntity`, no draft actions)
   - ETag: the service sends one only if the projection BDEF has `use etag`. Then PATCH/DELETE need `If-Match` (capture `@etag`). Without `use etag` do not send `If-Match` (400 "The etag could not be parsed").
5. Order: `$metadata` → list with `$top` → read one (capture key) → `$expand` to children → writes (create → read back → update → action) → `cleanup` (delete). Deep create through compositions is one POST with nested arrays (`"_Child": [ {...} ]`).
6. Show the file to the user before the first run.

## Test file format
```json
{
  "name": "POS Web API",
  "system": "oid200",
  "service": "/sap/opu/odata4/ico/rnwa_posv4/srvd_a2x/ico/rnwa_pos/0001/",
  "stopOnFailure": true,
  "variables": { "top": 5 },
  "steps": [
    { "name": "metadata", "method": "GET", "path": "$metadata", "expect": { "status": 200, "contains": ["PosHeader"] } },
    { "name": "list", "method": "GET", "path": "PosHeader", "query": { "$top": "{top}" },
      "expect": { "status": 200, "json": [ { "path": "value", "exists": true } ] } },
    { "name": "create", "method": "POST", "path": "PosHeader",
      "body": { "ExtReferenceId": "API-TEST-{runId}", "_Location": [ { "LocationIdExt": "TEST" } ] },
      "expect": { "status": 201 }, "capture": { "hdr": "PosHeader" } },
    { "name": "read-back", "method": "GET", "path": "PosHeader({hdr})", "query": { "$expand": "_Location" },
      "expect": { "status": 200, "json": [ { "path": "_Location", "minLength": 1 } ] } }
  ],
  "cleanup": [
    { "name": "delete", "method": "DELETE", "path": "PosHeader({hdr})", "expect": { "status": 204 } }
  ]
}
```
- `system`: profile name; `--system` overrides it.
- `path`: relative to `service`; starting with `/` = absolute server path. `sap-client` and `sap-language` are added from the profile.
- `expect`: `status` (number or list), `contains` / `notContains` (raw body), `headers` (`{name: substring}`), `json` (list of `{path, exists, equals, minLength, notEmpty}`; dotted path, list index as number: `value.0.Field`).
- `capture`: `{var: "json.path"}`, `"@etag"` (header, else `@odata.etag` in the body), `"@header:Location"`. Use later as `{var}`; `{runId}` is built in. An unknown `{var}` fails the step; in `--read-only` runs a step that needs a value from a skipped write step is skipped.
- Actions: `POST Entity(<key>)/com.sap.gateway.<srvd|srvd_a2x>.<ns>.<service definition>.v0001.<Action>` with the parameters as body; take the exact name from `$metadata`. Functions: `GET`.

## Step 3 - Run
1. `python3 "${CLAUDE_SKILL_DIR}/odata_test.py" <file> --list` → show the plan (system, steps, write steps).
2. No write steps → run without flags. Write steps → on a read-only system use `--read-only`; on a write system ask (AskUserQuestion: "Run with writes" / "Read-only" / "Cancel"), then `--allow-write` or `--read-only`.
3. Add `--json-out <scratchpad or /tmp>/<file name>-<timestamp>.json`.
4. Exit 0 = all passed, 1 = a step failed, 2 = setup error (also: writes on a read-only system), 3 = write steps without a flag.

## Step 4 - Report
- Table per step: name, method + path, HTTP status, time, PASS / FAIL / SKIP.
- For each FAIL: the failing check, `sap-messages`, the start of the body and a likely cause (401 credentials/client, 403 authorization or CSRF, 404 path/key, 412 ETag, 428 If-Match missing, 400 field/payload/ETag format; 502 from the proxy = host not reachable, use the BAS destination).
- Say what data was written and whether the cleanup worked.
- Do not write to Jira unless the user asks.
