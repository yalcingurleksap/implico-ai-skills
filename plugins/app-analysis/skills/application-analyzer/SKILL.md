---
name: application-analyzer
description: Analyze an SAP BSP application (UI5/Fiori app deployed as BSP, Fiori elements V2/V4, or classic Business Server Pages) from source on disk or downloaded read-only through a BTP destination / Cloud Connector, trace its backend (RAP, Gateway/SEGW, CDS, DCL) with read-only tools, and write a technical specification a newcomer can understand, with rendered diagrams - purpose, screens, use cases, buttons, rules, data logic, authorization, data origin, findings. Use when the user says "analyze BSP application", "analyze app Fxxxx", "explain what this SAP app does", "which services does this app use", "draw the app flow", "document a Fiori app", "technical spec for this app", "application analysis", "understand this UI5 app".
argument-hint: "<folder | BSP name | Fiori ID> [system or destination, e.g. OIDCLNT200]"
---

# Application Analyzer (SAP BSP / UI5 / Fiori)

Result: `analysis/<BSP>/README.md` – a **technical specification for someone who has never seen the app** – plus `analysis/<BSP>/diagrams/*.mmd` and rendered `*.svg`.

Files (read each when you reach its step):
- [templates/report-template.md](templates/report-template.md) – spec structure; [templates/examples/](templates/examples/) – two real specs (RAP V4 transactional, Gateway V2 report) for depth and tone
- [references/checklist.md](references/checklist.md) – front-end: manifest, code patterns, classic BSP, actions/validations, write path, consistency checks
- [references/backend.md](references/backend.md) – backend tracing per stack (RAP, SEGW, CDS, DCL, messages, number ranges) and tool limits
- [references/mermaid.md](references/mermaid.md) – diagram templates and syntax pitfalls
- scripts in `${CLAUDE_SKILL_DIR}/scripts/` (Python 3 standard library), always called as `python3 -I "${CLAUDE_SKILL_DIR}/scripts/<name>.py" …`:
  [fetch_bsp.py](scripts/fetch_bsp.py) download the app · [inventory.py](scripts/inventory.py) first-pass inventory · [probe_service.py](scripts/probe_service.py) live `$metadata`, annotations, count, sample · [diagrams.py](scripts/diagrams.py) setup/render/check/build

## Rules
1. **Evidence first.** Every statement has a source (`file:line`, object + method/line, annotation, query). Mark **Confirmed** / **Inferred** (give the reason) / **Unknown**. Never invent logic, tables, writers or create paths.
2. **Read-only everywhere.** Never modify the analyzed source. SAP access only with GET (`fetch_bsp.py`, `probe_service.py`) or the user's read tools, and only for the system/destination the user named or already uses. Never write, activate or lock in SAP.
3. **No secrets, no personal data.** Credentials are read by the scripts at run time; never print or ask for them. Redact real people's names, user IDs, e-mails, phone numbers (`[REDACTED]`).
4. **Language.** The document is in **English** unless the user asks for another language; if unsure for a new kind of document, ask once. Chat replies stay in the user's language.
5. **Installs need consent.** `diagrams.py setup` installs npm packages and Chrome libraries into a scratchpad folder: ask before the first run in a session.
6. Ask one short question when the app, system or scope is unclear.

## Method
1. **Get the source.** Folder given → use it. Name or Fiori ID only → find the BSP (`fetch_bsp.py --dest <DEST> --list '*<word>*'`, Fiori ID is in `manifest.json` `sap.fiori.registrationIds`), then `fetch_bsp.py --dest <DEST> --app <BSP> --out <scratchpad>/src/<BSP>` (ADT file store first, ICF fallback; see the script header for errors). Classic BSP without a folder: read O2PAGDIR/O2PAGCON read-only (checklist "Classic BSP specifics") or ask for an abapGit/SE80 export.
2. **Inventory:** `inventory.py <folder> > <scratchpad>/inventory.json`. Candidates only – verify in the files. App type, identity, services, routes, extensions, actions, mock setup.
3. **Front-end logic:** manifest, views/fragments, controller extensions (checklist sections 2–7). Note every standard extension hook and every method that is *not* wired to anything.
4. **Live service:** `probe_service.py --dest <DEST> --manifest <folder>/manifest.json --entity <main set> [--params …] [--filter …] --count --top 5 --out <scratchpad>/probe/<BSP>` → English labels, columns, filters, facets (nested), actions, restrictions, side effects, count, sample rows.
5. **Backend:** follow [references/backend.md](references/backend.md) from the service to tables, classes, DCL, messages, customizing. Large classes: method index first. Big apps: independent parts may go to `Explore` subagents; verify their claims before use.
6. **Write `README.src.md`** from the template, with `{{img:<name>|<Title>}}` placeholders. Explain the data logic with real examples from step 4. Findings F1… with impact and recommendation; open questions separately. Change proposals or diffs only if the user asks (then follow the user's naming rules).
7. **Diagrams:** write `diagrams/*.mmd` (architecture, navigation, 1–2 sequences, actions, dataflow, entities). Then `diagrams.py check`, `diagrams.py render --tools <scratchpad>/mermaid-tools <dir>/diagrams` (after `setup`, rule 5) and `diagrams.py build <dir>/README.src.md`; delete `README.src.md` afterwards. If rendering is impossible, the build keeps the Mermaid source and says "not rendered".

## Self-check before finishing
- **Re-verify every finding** against the code (re-read the lines; check which statement actually wins, whether a method is really called, whether a filter is really applied). For important findings, let a second agent check the code without seeing your conclusion. Downgrade to Inferred/Unknown or drop what does not hold.
- Every service, button (`press=`, FE actions, framework buttons) and rule from the code is in the document; "none found" states what was searched.
- Read-only apps say so; "filled by" names a writer only with evidence or as "standard SAP behaviour".
- Diagrams render (or are syntax-checked) and appear as images in README.md.

Final chat reply (unless the user asked otherwise): one line naming the audience, then 4–8 lines in the user's language – what the app does, the most important findings, what could not be verified – and the path to README.md. Do not paste the document.
