# run-api-test

_Called `sap-api-test` before 2.0.0._

OData API tests for the Implico SAP systems OID and OKE, run by Claude Code or from the terminal. It replaces Postman collections with JSON test files that live in the project repo (`tests/api/*.json`).

What it does:

- Read and query: `$metadata`, entity sets, `$filter` / `$expand` / `$select`, single reads.
- Create, update, delete: CSRF token, cookies and ETag (`If-Match`) are handled. Deep create through compositions works in one POST.
- RAP actions and functions.
- Checks per step (HTTP status, response time, body text, JSON fields: equals, exact length, regex, type, number ranges), values captured from one response and used in later steps, and cleanup steps that delete the test data.
- Writes only on systems that allow them, and Claude asks before every run that writes.
- Test viewer: a Postman-like HTML page with every request and response of the run (URL, parameters, headers, JSON bodies, checks).
- Run one file or a whole folder; reports as JSON, HTML and JUnit XML (CI, Jira/Xray).
- Test files are checked before anything is sent (typos such as `minlength` are rejected), and VS Code completes and checks them through a JSON schema.

## Install

```
/plugin marketplace add https://github.com/yalcingurleksap/implico-ai-skills.git
/plugin install run-api-test@implico-sap
```

Send the two lines one after the other, not together. In the VS Code extension `/plugin` is not available; use the terminal instead (see the [main README](../../README.md#install)). Newer Claude Code versions also accept one line: `/plugin install run-api-test --marketplace yalcingurleksap/implico-ai-skills`.

## Requirements

- Python 3 (no extra packages). Windows: install from python.org with "Add python.exe to PATH", or `winget install Python.Python.3.12`.
- Your own SAP user with authorization for the service in the target client.
- A way to reach the system:
  - **SAP Business Application Studio:** the destinations `OIDCLNT100`, `OIDCLNT200` and `OKECLNT200` in your subaccount. The OID/OKE hosts are not reachable from BAS directly; ask the BTP subaccount admin if a destination is missing.
  - **VS Code on your computer:** company network or VPN. The runner notices that it is not in BAS and uses the direct host of the profile (`directUrl`, OID: `https://ldcioid.devsys.net.sap:44300`). For systems without `directUrl` (OKE) put `SAP_OKE200_URL=https://<host>:<port>` into your credentials file.

## Set up your credentials

Once, in a file only you can read (never in the repo):

```bash
mkdir -p ~/.config/sap-api-test
cp <plugin>/skills/odata-test/credentials.env.example ~/.config/sap-api-test/credentials.env
chmod 600 ~/.config/sap-api-test/credentials.env
```

Open the file in the editor and fill in your systems:

```
SAP_OID200_USER=<your user>
SAP_OID200_PASSWORD=<your password>
# same pattern for other systems: SAP_OID100_*, SAP_OKE200_*
# or one pair for all systems: SAP_USER / SAP_PASSWORD
```

On Windows (PowerShell):

```powershell
mkdir "$env:USERPROFILE\.config\sap-api-test"
copy "<plugin>\skills\odata-test\credentials.env.example" "$env:USERPROFILE\.config\sap-api-test\credentials.env"
notepad "$env:USERPROFILE\.config\sap-api-test\credentials.env"
```

If the credentials are missing, the runner prints these commands with the full paths of your machine.

Do not type the password into a shell command (it lands in the history). Variables exported in your shell still work and win over the file. On Linux and macOS the runner warns if the file can be read by other users.

## Use it with Claude Code

```
/run-api-test:odata-test tests/api/pos-api.json
/run-api-test:odata-test /ICO/RNWA_POSV4 oid200        # creates a test file from the service binding
```

Claude shows the plan, runs the read steps, asks before any create / update / delete / action, and opens the test viewer (port 8790 in BAS: "Open in New Tab" or the Ports view).

Or just ask in plain words, e.g. "run all API tests read-only" or "create an API test for /ICO/RNUI_XYZ_V4".

## Use it without Claude

The runner is a plain Python script inside the plugin (`skills/odata-test/odata_test.py`):

```bash
R=~/.claude/plugins/.../run-api-test/skills/odata-test/odata_test.py   # or the path in your clone of this repo
python3 $R --systems                                   # list the system profiles
python3 $R tests/api/pos-api.json --list               # show the plan, no network call
python3 $R tests/api/pos-api.json --read-only          # read steps only
python3 $R tests/api/pos-api.json --allow-write        # all steps, incl. writes and cleanup
python3 $R tests/api/pos-api.json --system oke200 --read-only
python3 $R tests/api --read-only                       # all test files in the folder
python3 $R tests/api/pos-api.json --read-only -v       # print every request and response
python3 $R tests/api --read-only --html-out report.html --junit-out report.xml
```

Open `report.html` in a browser to see every request and response (on your computer: double-click it). In BAS: `python3 -m http.server 8790 --bind 127.0.0.1` in the folder of the report, then open port 8790.

On Windows use `py -3` instead of `python3` if `python3` is not found.

Exit codes: 0 all passed, 1 a step failed, 2 setup error or invalid test file, 3 write steps without `--allow-write` / `--read-only`.

## Systems

| Profile | Connection | Client | Writes |
|---|---|---|---|
| `oid100` | `http://OIDCLNT100.dest` | 100 | no |
| `oid200` | `http://OIDCLNT200.dest` | 200 | yes |
| `oke200` | `http://OKECLNT200.dest` | 200 | no |

Add or change profiles for yourself in `~/.config/sap-api-test/systems.json` (same format as `skills/odata-test/systems.json`). Outside BAS, set `SAP_<SYSTEM>_URL` to the direct host, for example `export SAP_OID200_URL=https://ldcioid.devsys.net.sap:44300`.

## Test file format

See `skills/odata-test/examples/pos-api.json` (POS Web API: read, deep create header → location → sales transaction → item → discount, read back, delete) and the "Test file format" section in `skills/odata-test/SKILL.md`.

For completion and checks in VS Code, copy `skills/odata-test/odata-test.schema.json` to `tests/api/schema/` in your project and start each test file with `"$schema": "./schema/odata-test.schema.json"` (Claude does this when it creates a test file).

## Changes

- **2.0.0**: renamed from `sap-api-test` to `run-api-test` (skill command `/run-api-test:odata-test`). Nothing else changed: the credentials file and personal profiles stay in `~/.config/sap-api-test/` and the `SAP_API_TEST_*` variables keep their names. To switch: `claude plugin uninstall sap-api-test@implico-sap`, `claude plugin marketplace update implico-sap`, `claude plugin install run-api-test@implico-sap`.
- **1.1.1**: works in VS Code on Windows, macOS and Linux outside BAS: direct host (`directUrl`) when BAS destinations are not available, Windows setup commands, no false permission warning on Windows, colors and safe output in the Windows console, hints for unreachable hosts and certificate errors, clearer error for missing URLs. `--systems` shows the URL used on the current machine.
- **1.1.0**: test viewer (HTML) with full request/response per step, credentials file `~/.config/sap-api-test/credentials.env`, folder runs with overview, JUnit XML and HTML reports, new checks (`length`, `matches`, `type`, `greaterThan`, `lessThan`, `notEquals`, `maxMs`), test file validation and JSON schema, `--verbose`, colored output with summary table, `auth: none` for destinations with their own credentials. Query values are sent with `%20` for spaces, so `"$filter": "A eq {x}"` works as written.
- **1.0.0**: first version.

## Rules

- Only OData data; no code, objects, customizing or transports.
- Test records are marked (`API-TEST-<runId>`) and deleted by the cleanup steps.
- Passwords never go into files, test files, Jira or chat.
