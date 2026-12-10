---
name: run-api-test
description: Build, run, and check the run-api-test plugin of this repo (OData API test runner for SAP OID/OKE) before a push. Use when asked to run, test, smoke-test or verify run-api-test or a change to it, to run its test files read-only against OID client 200, to validate the plugins and marketplace, or to take a screenshot of its test viewer.
---

The plugin is a Python CLI, `plugins/run-api-test/skills/odata-test/odata_test.py`; drive it directly, or run every check at once with `.claude/skills/run-api-test/smoke.sh`. All paths below are relative to the repo root.

## Prerequisites

Python 3 (standard library only). Nothing to install with `apt-get`; in SAP Business Application Studio (BAS) Python 3.13 is already there.

For the live run: SAP credentials in `~/.config/sap-api-test/credentials.env` (`SAP_OID200_USER`, `SAP_OID200_PASSWORD`; the folder keeps its old name on purpose). The user maintains that file: never read, print or write it. Check it with `test -f` only.

## Setup

None. The `claude` command is usually not on `PATH` inside the VS Code extension; the scripts use the binary that ships with the extension:

```bash
C=$(command -v claude || ls -d ~/.vscode*/extensions/anthropic.claude-code-*/resources/native-binary/claude | tail -1)
"$C" --version
# -> 2.1.325 (Claude Code)
```

## Run (agent path)

All checks in one go (validate both plugins and the marketplace, syntax, `--systems`, `--list`, write guard, app-analysis finds the profiles, live read-only run with viewer):

```bash
.claude/skills/run-api-test/smoke.sh                                   # plugin examples
.claude/skills/run-api-test/smoke.sh /home/user/projects/test/tests/api /tmp/smoke-ws   # a project's test files
LIVE=0 .claude/skills/run-api-test/smoke.sh                            # offline checks only
# -> one "ok" line per check, then "ALL OK" (exit 0) or "SOMETHING FAILED" (exit 1, log path per failed check)
```

Single commands:

```bash
R=plugins/run-api-test/skills/odata-test/odata_test.py
python3 $R --systems                       # profiles and the URL used on this machine
python3 $R <file|dir> --list --verbose     # plan incl. bodies, no network call
python3 $R <file|dir> --read-only --html-out /tmp/viewer/index.html --json-out /tmp/viewer/last-run.json
python3 $R <file> --read-only --only <step> -v   # one step, full request/response in the terminal
```

Never pass `--allow-write` from this skill. Writes in OID client 200 need the user's confirmation for each run (see the plugin skill `/run-api-test:odata-test`).

| exit | meaning |
|---|---|
| 0 | all passed |
| 1 | a step failed |
| 2 | setup error, invalid test file, unknown system, writes on a read-only system |
| 3 | write steps but neither `--allow-write` nor `--read-only` (the write guard) |

Expected live result in BAS: `System oid200: http://OIDCLNT200.dest, client 200, user <user>`; plugin examples 2 passed, 2 skipped; `/home/user/projects/test/tests/api` 12 passed, 5 skipped.

### Look at the test viewer

The viewer is a static page; screenshot it with headless Chrome through the puppeteer that `app-analysis` sets up (`plugins/app-analysis/skills/run-app-analysis/driver.sh setup` installs puppeteer and unpacks the Chrome libraries into `<work>/tools`):

```bash
T=<work>/tools        # the tools folder of driver.sh setup
LD_LIBRARY_PATH="$T/libs/root/usr/lib/x86_64-linux-gnu:$T/libs/root/lib/x86_64-linux-gnu" \
FONTCONFIG_FILE="$T/libs/fonts.conf" \
node .claude/skills/run-api-test/viewer-shot.mjs "$T/npm" file:///tmp/run-api-test-smoke/index.html /tmp/shots
# -> {"title":"OData Test Viewer","steps":N,"errors":[]}  and /tmp/shots/1-start.png, 2-skipped-write-request.png
```

Look at both PNGs: the start view shows the totals (PASS/FAIL/SKIP) and the first failing step or `metadata`; the second shows `deep-create` with "Not sent" and the planned body. `errors` must be empty.

## Run (human path)

In BAS: `python3 -m http.server 8790 --bind 127.0.0.1 --directory /tmp/run-api-test-smoke`, then open port 8790 (popup "Open in New Tab" or the Ports view). On a laptop: open `index.html` in the browser.

## Test

There is no unit test suite; `smoke.sh` is the check. Run it before every push of a change under `plugins/run-api-test/` or `plugins/app-analysis/`.

## Gotchas

- **`/plugin` in the VS Code extension** - "isn't available in this environment" -> use `"$C" plugin ...` in the terminal (see Setup).
- **Two `/plugin` lines pasted at once** - the second line becomes part of the URL ("Malformed input to a URL function") -> send them one by one.
- **Installed plugin vs. repo** - `~/.claude/plugins/cache/implico-sap/run-api-test/<version>/` is what Claude uses; changes in the repo reach it only after push, `"$C" plugin marketplace update implico-sap` and `"$C" plugin update run-api-test@implico-sap`. Smoke-test the repo copy (this skill) before the push.
- **Profiles for app-analysis** - `fetch_bsp.py` reads `systems.json` from the installed plugin cache (`run-api-test`, fallback `sap-api-test`). In a fresh environment without an installed plugin, only `~/.config/sap-api-test/systems.json` counts, and the smoke check "app-analysis finds the profiles" fails.

## Troubleshooting

- **`libnss3.so: cannot open shared object file`** when the screenshot starts Chrome: the Chrome libraries are not on the path -> set `LD_LIBRARY_PATH` to `<work>/tools/libs/root/...` as above (run `driver.sh setup` first if the folder is missing).
- **`libcups.so.2: cannot open shared object file`**: full Chrome needs more libraries than `driver.sh setup` unpacks -> `viewer-shot.mjs` launches `headless: "shell"` (chrome-headless-shell), which does not need them.
- **`missing credentials`** on the live run: the credentials file is missing or has no `SAP_OID200_*` lines -> the runner prints the setup commands; the user fills in the file, then rerun.
