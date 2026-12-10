---
name: run-app-analysis
description: Run, smoke-test and screenshot the SAP app-analysis pipeline - fetch a UI5/Fiori BSP app through the OIDCLNT200 destination, inventory it, probe its live OData service, render the spec diagrams to SVG and screenshot an analysis/<BSP>/README.md in headless Chrome. Use when asked to run/test/check the analysis tooling, render or re-render diagrams, screenshot or preview a spec in analysis/, or smoke-test application-analyzer.
---

# run-app-analysis – drive the app-analysis pipeline

Drives the **analysis pipeline** that produces `analysis/<BSP>/README.md` (technical specs with diagrams) in the current project, built on the sibling skill `application-analyzer` of this plugin. The driver is `"${CLAUDE_SKILL_DIR}/driver.sh"`; run the commands from the project root (the folder that contains `analysis/`). It is **read-only against SAP**: GET requests through the BAS destination `OIDCLNT200` (Cloud Connector), client 200.

## Prerequisites (checked in this container)
- SAP Business Application Studio (destinations `http://<DEST>.dest` only work there), Node 24, Python 3.13, `apt-get` + `dpkg-deb`.
- Skill `application-analyzer` from the same plugin (scripts `fetch_bsp.py`, `inventory.py`, `probe_service.py`, `diagrams.py`); found automatically next to this skill.
- Plugin `sap-api-test` for the system profiles (`OID200` → destination `OIDCLNT200`).
- SAP credentials in `~/.config/sap-api-test/credentials.env` (`SAP_OID200_USER`, `SAP_OID200_PASSWORD`; the user maintains it – never read or print it).
- Headless Chrome in `~/.cache/puppeteer/chrome-headless-shell/` (was present here).

## Setup (once per work folder – installs packages, ask the user first)
```bash
export WORK=${TMPDIR:-/tmp}/run-app-analysis-work   # any scratch folder
"${CLAUDE_SKILL_DIR}/driver.sh" setup
```
Installs mermaid-cli 11.4.2 + jsdom (+ puppeteer, marked) into `$WORK/tools/npm`, and – because Chrome lacks `libnss3`, `libX11`, … and the container has no fonts – downloads the Debian packages in apt user mode and unpacks them into `$WORK/tools/libs` (no root, nothing outside `$WORK`). About 10 s with a warm npm cache.

## Run (agent path)
```bash
export WORK=${TMPDIR:-/tmp}/run-app-analysis-work
"${CLAUDE_SKILL_DIR}/driver.sh" smoke DS_OPENINGHOUR1     # fetch + inventory + probe + render + screenshot
```
Expected: inventory `type: Fiori elements V4`, probe `"count": "62"`, render `up-to-date …svg` (or `OK`), screenshot JSON with `"images": 7, "broken_images": []`. Screenshot: `$WORK/screenshots/DS_OPENINGHOUR1.png` (+ `.html`). **Open the PNG and look at it.**

Single steps:
```bash
"${CLAUDE_SKILL_DIR}/driver.sh" apps 'DS_OPEN*'                         # list BSP apps via the destination
"${CLAUDE_SKILL_DIR}/driver.sh" fetch DS_DISPSTKOVRV1                    # source -> $WORK/src/<BSP>
"${CLAUDE_SKILL_DIR}/driver.sh" inventory DS_DISPSTKOVRV1                # summary + $WORK/inventory/<BSP>.json
"${CLAUDE_SKILL_DIR}/driver.sh" probe DS_OPENINGHOUR1 --entity OpeningHours --count   # -> $WORK/probe/<BSP>/probe.json
"${CLAUDE_SKILL_DIR}/driver.sh" render analysis/DS_DISPSTKOVRV1 --force  # check + mmd -> svg (+ README build if README.src.md)
"${CLAUDE_SKILL_DIR}/driver.sh" screenshot analysis/DS_DISPSTKOVRV1      # README.md -> PNG (first diagram on top)
```
`probe` passes extra arguments to `probe_service.py` (`--entity`, `--params "p_month='11',p_year='2026'"`, `--filter`, `--top N`, `--extra SumOnly=X`). `screenshot <dir> <out.png> --full` takes the whole page.

Backend tracing (CDS, BDEF, classes, DCL) is **not** scripted: it uses the OID MCP read tools from the agent – see `references/backend.md` of the skill `application-analyzer`.

## Run (human path)
Open `analysis/<BSP>/README.md` in BAS and press Ctrl+Shift+V. The preview shows the SVG images; it does **not** draw ```mermaid blocks.

## Test
There is no test suite. `smoke` on DS_OPENINGHOUR1 (RAP V4) and the single steps on DS_DISPSTKOVRV1 (Gateway V2) are the regression check; both must end with `"broken_images": []`.

## Gotchas
- **No `chromium-cli` here.** The screenshot uses puppeteer from `$WORK/tools/npm` with the cached chrome-headless-shell; the driver sets `LD_LIBRARY_PATH` and `FONTCONFIG_FILE` to the unpacked libs/fonts.
- **Without fonts** flowcharts render but sequence and ER diagrams fail with `svg element not in render tree`.
- **Mermaid writes `width="100%"`** into the SVG: as an `<img>`, small diagrams were stretched to full page width with huge letters. `diagrams.py render` now replaces it with the real pixel width – re-render old SVGs with `--force`.
- **`mmdc` runs with cwd = tools folder**: relative `.mmd` paths failed with `Input file … doesn't exist` (fixed: render uses absolute paths).
- **Draft-enabled RAP entities** (key `IsActiveEntity`): `$count` without a filter returns HTTP 400; `probe_service.py` now adds `IsActiveEntity eq true` automatically (`auto_filter` in probe.json).
- **Parameterized V2 entity sets**: `…(p_month=…,p_year=…)/Set/$count` returns HTTP 500; the probe counts with `$inlinecount=allpages` instead.
- **Destination vs. profile**: credentials are keyed by the sap-api-test profile (`OID200`), not the destination name; `fetch_bsp.py --dest OIDCLNT200` maps it via the profile URL.
- `/UI5/ABAP_REPOSITORY_SRV` is not active in client 200 (403 `/IWFND/MED/170`); `fetch_bsp.py` uses the ADT file store instead (BSP apps are cross-client).
- **`*.dest` hosts resolve only through the BAS proxy** (`HTTP_PROXY=http://127.0.0.1:8887`, set in every BAS terminal). A process started with a cleaned environment (`env -i …`) gets `Name or service not known` – keep `HTTP(S)_PROXY`, `NO_PROXY`, `WS_BASE_URL` and `H2O_URL`.
- `python3` comes from asdf shims: with a stripped environment it fails with `unknown command: python3. Perhaps you have to reshim?` – use a normal or login shell (`bash -l`).
- npm prints `install-scripts … not yet covered by allowScripts` for puppeteer – harmless here because Chrome is already cached; on a machine without `~/.cache/puppeteer` the setup tries `npx puppeteer browsers install chrome-headless-shell` (that path was not exercised in this container).

## Troubleshooting
| Symptom | Fix |
|---|---|
| `chrome-headless-shell: error while loading shared libraries: libnss3.so` | `driver.sh setup` (unpacks libs into `$WORK/tools/libs`) |
| `Error: svg element not in render tree` | fonts missing → `driver.sh setup` |
| `Input file "analysis/…mmd" doesn't exist` | old `diagrams.py`; pass an absolute path or update the skill |
| probe `"count": "HTTP 400"` on a V4 app | draft entity without filter → `--filter "IsActiveEntity eq true"` (automatic in current probe) |
| `credentials missing: set SAP_OIDCLNT200_USER …` | use `--dest OIDCLNT200` with a current `fetch_bsp.py` (profile mapping) or `--system oid200` |
| `network error for http://OIDCLNT200.dest: [Errno -2] Name or service not known` | proxy variables missing – run from a normal BAS terminal (see Gotchas) |
| `unknown command: python3. Perhaps you have to reshim?` | stripped environment – use a login shell |
| `driver: run: driver.sh setup` | tools not installed in this `$WORK` – run setup (ask first) |
