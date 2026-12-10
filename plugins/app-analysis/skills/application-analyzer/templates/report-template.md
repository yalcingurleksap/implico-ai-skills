<!--
Specification template. Write README.src.md from this, then: diagrams.py render + diagrams.py build -> README.md.
Audience: someone who has never seen the app. Explain every term once (glossary), show the screen, say what one
record/row means, explain the data logic with an example from real data, end with findings and open questions.
Every statement: Confirmed (source) / Inferred (reason) / Unknown. Drop sections that do not apply (e.g. no
calculated values), but keep the numbering consistent. Reference examples: templates/examples/*.md
-->
# <App title> (<BSP name>) – Technical Specification

| | |
|---|---|
| Application | **<Title>** – Fiori app ID **<Fxxxx>** |
| BSP / UI5 application | `<BSP>` (app ID `<sap.app.id>`) |
| Launchpad intent | `<SemanticObject-action>` or Unknown |
| Product area | <e.g. Implico RFNO, package …> |
| System | <system, clients read> |
| Document date | <DD Mon YYYY> |
| Status | Analysis of the current state (as-is). Nothing was changed in the system. |

> **Who should read this?** Anyone who has never seen this app … terms are explained in section 2.
>
> **Labels:** **Confirmed** = seen in the code or the system (source given). **Inferred** = derived by reasoning, not tested (reason given). **Unknown** = cannot be determined from the available sources.

---

## Contents
<numbered links>

## 1. Summary
<What the app does in plain words, for whom, the main functions, read-only or not, the 1-2 things a newcomer must know (e.g. calculated numbers, two kinds of plants), record count from the system.>

## 2. Glossary
| Term | Meaning |
|---|---|
<Fiori/launchpad, UI5/BSP, Fiori elements template used, OData version, service type (RAP / SEGW), CDS, BDEF/draft/validation/determination/feature control (if RAP), DPC_EXT (if SEGW), SAP tables used, business terms of the app, authorization objects>

## 3. Business purpose and users
**Problem / question the app answers** · **User** (Inferred/Unknown role) · **What users can do** (list) · **What users cannot do** (list, with where it is done instead)

## 4. <Core concept | What one row means>
Table: screen label | technical field | table column / source | type | filled by | rule. Meaning of special values. A real example (2-5 rows from the probe sample, user fields removed).

## 5. Architecture
{{img:architecture|Architecture}}

Layer table (UI, service, projection/DPC, business object/CDS, code classes, data) + UI settings from manifest (initial load, variants, min UI5, flex, own annotation file empty?).

## 6. Screens
{{img:navigation|Navigation}}

Per page: ASCII sketch of the layout + table: element | content | source (annotation / manifest / fragment).

## 7. Use cases
### 7.1 <name>
Numbered steps in business language, each with its source. Sequence diagram for the main 1-2 use cases:
{{img:sequence-<name>|<Name> – sequence}}

## 8. Buttons and actions
Table: button | where | technical operation | values sent | enabled when | source. Say which buttons come from the framework.
{{img:actions|Actions}}

## 9. <Business rules and checks | Where the numbers come from>
Rules table: ID | rule | when | where (UI/backend) | what the user sees | source | status. Plus explicitly absent checks (e.g. "From < To: not checked").
For reports: the data logic step by step with an example.
{{img:dataflow|Data flow}}

## 10. <Values the system calculates>  (numbers, descriptions, counts – algorithm + real examples)

## 11. Authorization
Table: operation/level | check | source. DCL content (read via table ACMDCLSRC if get_source cannot). Mismatches → findings.

## 12. Data model and data origin
{{img:entities|Entities}}

Tables: table | content | this app (reads / writes) | filled by (writer, standard SAP process, customizing, other app). "How a new record comes into existence."

## 13. Messages  (message class texts from T100, where used, unused ones)

## 14. Dependencies and configuration  (customizing tables, number ranges, other apps, extensibility)

## 15. Technical object list  (type | object | package)

## 16. Findings and risks
| ID | Finding | Impact | Source | Recommendation |
F1, F2, … Every finding verified against the code before publishing (see SKILL.md self-check).

## 17. Open questions  (business and technical, numbered)

## 18. Sources and method
Table: source | how (fetch_bsp / probe_service / OID read tools / table reads) | used for. Line-number convention. Diagram note: sources in diagrams/*.mmd, rendered images diagrams/*.svg.
