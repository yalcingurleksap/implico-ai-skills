# app-analysis

Read-only analysis of SAP UI5/Fiori BSP applications. Claude downloads the app, reads its live OData service and its backend, and writes a **technical specification for someone who has never seen the app**: purpose, glossary, screens, use cases, buttons, business rules, data logic with real examples, authorization, data origin, findings and open questions – with rendered diagrams (SVG).

Nothing is changed in SAP: the scripts only send GET requests, and backend sources are read with read-only tools.

## Skills

| Skill | Use it for |
|---|---|
| `application-analyzer` | "Analyze app F7461", "explain what DS_OPENINGHOUR1 does", "write a technical spec for this Fiori app". Result: `analysis/<BSP>/README.md` + `diagrams/` in your project. |
| `run-app-analysis` | Run, smoke-test or screenshot the pipeline: fetch an app, probe its service, re-render diagrams, take a screenshot of a spec. |

Supported apps: Fiori elements V4 (RAP), Fiori elements V2 (Gateway/SEGW, CDS), UI5 freestyle (also legacy apps without `manifest.json`), classic BSP (Business Server Pages).

## Install

```
/plugin marketplace add https://github.com/yalcingurleksap/implico-ai-skills.git
/plugin install app-analysis@implico-sap
```

Send the two lines one after the other. In the VS Code extension use the terminal instead (see the [main README](../../README.md#install)). Install `sap-api-test@implico-sap` as well – this plugin uses its system profiles and credentials file.

## Requirements

- Python 3 and Node.js (BAS has both).
- The `sap-api-test` setup: credentials in `~/.config/sap-api-test/credentials.env` (`SAP_OID200_USER`, `SAP_OID200_PASSWORD`, …) and a reachable system – in SAP Business Application Studio through the destinations `OIDCLNT100`, `OIDCLNT200`, `OKECLNT200`.
- For the backend part: SAP read tools in Claude Code (e.g. the OID MCP server). Without them the specification covers the front end and the live service only and marks the backend as unknown.
- Diagrams: the first rendering installs Mermaid CLI, Chrome libraries and fonts into a scratch folder (no root needed; Claude asks first).

## Scripts (also usable by hand)

| Script | What it does |
|---|---|
| `application-analyzer/scripts/fetch_bsp.py` | List apps and download an app's files via a destination (ADT file store, ICF fallback) |
| `application-analyzer/scripts/inventory.py` | First-pass inventory: app type, services, routes, actions, validations, mock setup |
| `application-analyzer/scripts/probe_service.py` | Live `$metadata`, annotations (labels, columns, filters, facets, actions), count and sample rows |
| `application-analyzer/scripts/diagrams.py` | Set up Mermaid rendering, render `.mmd` to `.svg`, syntax check, build the README with images |
| `run-app-analysis/driver.sh` | All of the above as one command line (`smoke`, `apps`, `fetch`, `inventory`, `probe`, `render`, `screenshot`) |

Examples of finished specifications: `skills/application-analyzer/templates/examples/`.
