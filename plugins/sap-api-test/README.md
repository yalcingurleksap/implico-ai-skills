# sap-api-test

OData API tests for the Implico SAP systems OID and OKE, run by Claude Code or from the terminal. It replaces Postman collections with JSON test files that live in the project repo (`tests/api/*.json`).

What it does:

- Read and query: `$metadata`, entity sets, `$filter` / `$expand` / `$select`, single reads.
- Create, update, delete: CSRF token, cookies and ETag (`If-Match`) are handled. Deep create through compositions works in one POST.
- RAP actions and functions.
- Checks per step (HTTP status, body text, JSON fields), values captured from one response and used in later steps, and cleanup steps that delete the test data.
- Writes only on systems that allow them, and Claude asks before every run that writes.

## Requirements

- SAP Business Application Studio with the destinations `OIDCLNT100`, `OIDCLNT200` and `OKECLNT200` in your subaccount. The OID/OKE hosts are not reachable from BAS directly; ask the BTP subaccount admin if a destination is missing.
- Your own SAP user with authorization for the service in the target client.
- Python 3 (no extra packages).

## Set up your credentials

Put them in your shell profile (`~/.bashrc`), never in a file in the repo:

```bash
export SAP_OID200_USER=<your user>
export SAP_OID200_PASSWORD=<your password>
# same pattern for other systems: SAP_OID100_*, SAP_OKE200_*
# or one pair for all systems: SAP_USER / SAP_PASSWORD
```

Open a new terminal (or `source ~/.bashrc`) before you start Claude Code.

## Use it with Claude Code

```
/sap-api-test:odata-test tests/api/pos-api.json
/sap-api-test:odata-test /ICO/RNWA_POSV4 oid200        # creates a test file from the service binding
```

Claude shows the plan, runs the read steps, and asks before any create / update / delete / action.

## Use it without Claude

The runner is a plain Python script inside the plugin (`skills/odata-test/odata_test.py`):

```bash
R=~/.claude/plugins/.../sap-api-test/skills/odata-test/odata_test.py   # or the path in your clone of this repo
python3 $R --systems                                   # list the system profiles
python3 $R tests/api/pos-api.json --list               # show the plan, no network call
python3 $R tests/api/pos-api.json --read-only          # read steps only
python3 $R tests/api/pos-api.json --allow-write        # all steps, incl. writes and cleanup
python3 $R tests/api/pos-api.json --system oke200 --read-only
```

Exit codes: 0 all passed, 1 a step failed, 2 setup error, 3 write steps without `--allow-write` / `--read-only`.

## Systems

| Profile | Connection | Client | Writes |
|---|---|---|---|
| `oid100` | `http://OIDCLNT100.dest` | 100 | no |
| `oid200` | `http://OIDCLNT200.dest` | 200 | yes |
| `oke200` | `http://OKECLNT200.dest` | 200 | no |

Add or change profiles for yourself in `~/.config/sap-api-test/systems.json` (same format as `skills/odata-test/systems.json`). Outside BAS, set `SAP_<SYSTEM>_URL` to the direct host, for example `export SAP_OID200_URL=https://ldcioid.devsys.net.sap:44300`.

## Test file format

See `skills/odata-test/examples/pos-api.json` (POS Web API: read, deep create header → location → sales transaction → item → discount, read back, delete) and the "Test file format" section in `skills/odata-test/SKILL.md`.

## Rules

- Only OData data; no code, objects, customizing or transports.
- Test records are marked (`API-TEST-<runId>`) and deleted by the cleanup steps.
- Passwords never go into files, test files, Jira or chat.
