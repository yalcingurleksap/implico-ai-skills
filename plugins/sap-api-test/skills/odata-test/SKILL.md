---
name: odata-test
description: Run OData API tests against Implico SAP systems (OID / OKE) instead of Postman - read/query, create/update/delete with CSRF and ETag, RAP actions and functions - from JSON test files in the repo (tests/api/*.json). Use when the user wants to test, call or check an OData/RAP service or service binding in OID or OKE, asks for an "API test" or a Postman replacement, or wants to create or run a test file for a service.
argument-hint: "<test file or service binding> [system, e.g. oid200]"
---

# OData API tests on Implico SAP systems

Runner: `python3 "${CLAUDE_SKILL_DIR}/odata_test.py"` (Python 3, standard library only). On Windows, if `python3` is missing or opens the Microsoft Store, use `py -3` (or `python`). If no Python 3 is installed, tell the user to install it (python.org, "Add python.exe to PATH"; or `winget install Python.Python.3.12`). Test files: `tests/api/<app>.json` in the user's workspace, one file per service.

## Systems
Profiles are in `${CLAUDE_SKILL_DIR}/systems.json` and can be extended in `~/.config/sap-api-test/systems.json` (same format). Show them with `python3 "${CLAUDE_SKILL_DIR}/odata_test.py" --systems`.

| System | Connection | Client | Writes |
|---|---|---|---|
| `oid100` | BAS destination `OIDCLNT100` | 100 | no (development client) |
| `oid200` | BAS destination `OIDCLNT200` | 200 | yes, with confirmation |
| `oke200` | BAS destination `OKECLNT200` | 200 | no |

- **In SAP Business Application Studio** the systems are reachable only through the destinations (`http://<DEST>.dest`, through the BAS proxy). The direct hosts (e.g. `https://ldcioid.devsys.net.sap:44300`) are not reachable from BAS.
- **Outside BAS** (VS Code on a laptop) destinations do not exist. The runner detects that (no `WS_BASE_URL` / `H2O_URL`; override with `SAP_API_TEST_BAS=1/0`) and uses the profile's `directUrl` (OID: `https://ldcioid.devsys.net.sap:44300`). That needs the company network or VPN. A profile without `directUrl` (OKE) needs `SAP_<SYSTEM>_URL` in the credentials file; ask the user for the host.
- `--systems` shows the URL that is used on the current machine.
- Network errors come with a hint: "host not reachable" → VPN / company network (outside BAS) or destination (BAS); `CERTIFICATE_VERIFY_FAILED` → the company CA is not trusted by this Python; `SAP_<SYSTEM>_INSECURE=1` is the quick workaround, tell the user it switches off certificate checks.

## Hard rules
- **Only OData data.** Never change code, objects, customizing or transports through this skill.
- **Writes only on systems with `allowWrite: true`, and every write needs a confirmation in this run.** Write = POST, PATCH, PUT, DELETE and every action call. Before `--allow-write`: show the write steps (`--list`) with method, path and body and ask the user (AskUserQuestion). A confirmation covers one run of one file on one system. Without confirmation use `--read-only`. Never edit a profile to set `allowWrite: true` without the user asking for that explicitly.
- **Clean up test data.** A file with create steps has `cleanup` steps that delete what was created. Mark test records (e.g. a reference field `API-TEST-{runId}`). Use `--no-cleanup` only when the user wants to see the data; then give them the key and offer to delete it later. If a cleanup fails, say exactly what remains and remove it.
- **Credentials only from the user's credentials file or shell:** `SAP_<SYSTEM>_USER` / `SAP_<SYSTEM>_PASSWORD` (e.g. `SAP_OID200_USER`), fallback `SAP_USER` / `SAP_PASSWORD`. The runner reads `~/.config/sap-api-test/credentials.env` (KEY=VALUE, chmod 600; shell variables win; other file: `--env-file` or `SAP_API_TEST_ENV_FILE`). Never read, print or write that file yourself, and never put credentials into test files, Jira or chat. If the user pastes a password into the chat, use it only as an environment variable of the command and recommend changing it.
- **Values from the target system and client.** Customizing differs between clients (e.g. document types). Before a create, read existing records of the service in the target system (`$select`, `$top`) and take valid values from there.
- Write the report in the language the user wrote in.

## Input
`$ARGUMENTS` = a test file, or a service binding / service name, optionally followed by a system name. If it is a binding and no test file exists, create one (step 2).

## Step 1 - Check the setup
1. Pick the system: argument, else `"system"` in the test file. Unknown → show `--systems` and ask.
2. Check without reading its content that `~/.config/sap-api-test/credentials.env` exists (`test -f`), or that `SAP_<SYSTEM>_USER` / `SAP_<SYSTEM>_PASSWORD` (or `SAP_USER` / `SAP_PASSWORD`) are set in the shell (`test -n`).
3. If neither: stop and give the user the one-time setup. They do it in their own terminal, not with `!`, because the transcript would show the password:
   ```
   mkdir -p ~/.config/sap-api-test
   cp "${CLAUDE_SKILL_DIR}/credentials.env.example" ~/.config/sap-api-test/credentials.env
   chmod 600 ~/.config/sap-api-test/credentials.env
   ```
   On Windows (PowerShell or cmd; the file is in the user profile, which only they can read):
   ```
   mkdir "%USERPROFILE%\.config\sap-api-test"
   copy "<skill dir>\credentials.env.example" "%USERPROFILE%\.config\sap-api-test\credentials.env"
   ```
   (in PowerShell use `$env:USERPROFILE` instead of `%USERPROFILE%`; the runner prints the exact commands with full paths when the credentials are missing).
   Then they fill in the lines of their systems in the editor. The runner warns if the file is readable by others and prints which file, system, URL and user it uses at the start (check that line on a 401).
4. `SAP_<SYSTEM>_AUTH=none` (or `"auth": "none"` in a profile) sends no Authorization header, for a BAS destination that adds the credentials itself.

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
6. Start the file with `"$schema": "./schema/odata-test.schema.json"` (VS Code then completes and checks the keys). If `tests/api/schema/odata-test.schema.json` is missing in the workspace, copy it from `${CLAUDE_SKILL_DIR}/odata-test.schema.json`.
7. Check the file with `--list` (the runner rejects unknown keys, duplicate step names, invalid regexes and unknown systems with exit 2), then show it to the user before the first run.

## Test file format
```json
{
  "$schema": "./schema/odata-test.schema.json",
  "name": "POS Web API",
  "description": "Read and deep create checks for the POS Web API",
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
      "expect": { "status": 200, "maxMs": 5000, "json": [ { "path": "_Location", "length": 1 } ] } },
    { "name": "count-sales", "method": "GET", "path": "SalesTransaction",
      "query": { "$filter": "PosHeader eq {hdr}", "$select": "PosSalesTransaction" },
      "expect": { "status": 200, "json": [ { "path": "value", "length": 1 } ] } }
  ],
  "cleanup": [
    { "name": "delete", "method": "DELETE", "path": "PosHeader({hdr})", "expect": { "status": 204 } }
  ]
}
```
- `system`: profile name; `--system` overrides it.
- `path`: relative to `service`; starting with `/` = absolute server path. `sap-client` and `sap-language` are added from the profile. Put query options into `query`, not into `path`, and write them plainly (`"$filter": "A eq {x}"`; spaces are sent as `%20`). String keys need quotes: `Entity('{id}')`.
- `description` (suite and step): optional, shown by `--list --verbose` and in the test viewer.
- `expect`: `status` (number or list), `maxMs` (response time limit), `contains` / `notContains` (raw body), `headers` (`{name: substring}`), `json` (list of checks; dotted path, list index as number: `value.0.Field`):
  - `exists` (default true; `false` = must not exist), `equals`, `notEquals`, `notEmpty`
  - `length` (exact length of a list or string, e.g. "exactly 1 row" = `{"path": "value", "length": 1}`), `minLength`
  - `matches` (regex search), `type` (`string|number|integer|boolean|array|object|null`), `greaterThan` / `lessThan` (numeric, decimal strings allowed)
- The full format with descriptions is in `${CLAUDE_SKILL_DIR}/odata-test.schema.json`.
- `capture`: `{var: "json.path"}`, `"@etag"` (header, else `@odata.etag` in the body), `"@header:Location"`. Use later as `{var}`; `{runId}` is built in. An unknown `{var}` fails the step; in `--read-only` runs a step that needs a value from a skipped write step is skipped.
- Actions: `POST Entity(<key>)/com.sap.gateway.<srvd|srvd_a2x>.<ns>.<service definition>.v0001.<Action>` with the parameters as body; take the exact name from `$metadata`. Functions: `GET`.

## Step 3 - Run
1. `python3 "${CLAUDE_SKILL_DIR}/odata_test.py" <file> --list` → show the plan (system, steps, write steps). With write steps use `--list --verbose`: it prints query, headers and body, which the user must see before confirming.
2. No write steps → run without flags. Write steps → on a read-only system use `--read-only`; on a write system ask (AskUserQuestion: "Run with writes" / "Read-only" / "Cancel"), then `--allow-write` or `--read-only`.
3. All suites at once: pass the folder, e.g. `odata_test.py tests/api --read-only` (all `*.json` in it, sorted; `*.schema.json` and subfolders are ignored; each file runs on its own system). It ends with an overview table. `--only` works with one file only. Ask for write confirmation over the write steps of all files together.
4. Always add `--json-out <scratchpad>/viewer/last-run.json --html-out <scratchpad>/viewer/index.html`. The HTML file is the **test viewer**, a Postman-like page: steps on the left; Request / Response / Checks tabs with URL, query parameters, headers, pretty JSON bodies, expected checks and captured variables; filter, search, arrow keys. Every executed step keeps its full request and response (bodies up to 200,000 characters; Authorization and CSRF token masked, cookies dropped); skipped write steps show the planned request. Outside BAS give the user the full path of `index.html` to open in the browser (or open it: Windows `start "" "<path>"`, macOS `open "<path>"`, Linux `xdg-open "<path>"`). To open it in BAS, serve only that folder in the background, `python3 -m http.server 8790 --bind 127.0.0.1 --directory <scratchpad>/viewer` (skip if it already runs; the page shows the newest run after a reload), and tell the user to open port 8790 (BAS popup "Open in New Tab", or the Ports view). On request also `--junit-out <path>.xml` (CI, Jira/Xray import).
5. A step fails and the cause is unclear → rerun that step (plus the steps that capture its variables) with `--only ... --verbose`.
6. If the user wants to see the created data in the app: `--only <create step>,<read step> --allow-write --no-cleanup`, then give them the key and offer to delete it later.
7. Exit 0 = all passed, 1 = a step failed, 2 = setup error or invalid test file (also: writes on a read-only system), 3 = write steps without a flag.

## Step 4 - Report
- Table per step: name, method + path, HTTP status, time, PASS / FAIL / SKIP (take it from the runner's summary table or the `--json-out` file), and the link to the test viewer.
- For each FAIL: the failing check, `sap-messages`, the start of the body and a likely cause (401 credentials/client, 403 authorization or CSRF, 404 path/key, 412 ETag, 428 If-Match missing, 400 field/payload/ETag format; 502 from the proxy = host not reachable, use the BAS destination).
- Say what data was written and whether the cleanup worked.
- Do not write to Jira unless the user asks.
- When the report is meant for others (team, ticket, review), offer to publish the viewer page as a private artifact; it contains test data of the target client, so ask first.
