<!-- Reference example produced with this skill on 2026-12-10 (copied from analysis/DS_DISPSTKOVRV1/README.md). Image links point to diagrams/ of the original folder. Use it for depth, tone and structure; do not copy content. -->
# Display Stock Overview (DS_DISPSTKOVRV1) – Technical Specification

| | |
|---|---|
| Application | **Display Stock Overview** – Fiori app ID **F7461** ("Stock for period") |
| BSP / UI5 application | `DS_DISPSTKOVRV1` (app ID `scsd.sdm.dc.dispstckovrv`) |
| Launchpad intent | `InventoryReport-display` |
| Product area | Implico RFNO, package `/ICO/REPORTING` |
| System | OID (development: client 100, test: client 200) |
| Document date | 10 Dec 2026 |
| Status | Analysis of the current state (as-is). Nothing was changed in the system. |

> **Who should read this?** Anyone who has never seen this app: a new developer, consultant, tester or support colleague. No prior knowledge is needed; terms are explained in [section 2](#2-glossary).
>
> **Labels:** **Confirmed** = seen in the code or the system (source given). **Inferred** = derived from the code by reasoning, not tested (reason given). **Unknown** = cannot be determined from the available sources.

---

## Contents
1. [Summary](#1-summary)
2. [Glossary](#2-glossary)
3. [Business purpose and users](#3-business-purpose-and-users)
4. [What one row means](#4-what-one-row-means)
5. [Architecture](#5-architecture)
6. [Screen](#6-screen)
7. [Use cases](#7-use-cases)
8. [Buttons and actions](#8-buttons-and-actions)
9. [Where the numbers come from](#9-where-the-numbers-come-from)
10. [Filters, rules and checks](#10-filters-rules-and-checks)
11. [Authorization](#11-authorization)
12. [Data model and data origin](#12-data-model-and-data-origin)
13. [Dependencies and configuration](#13-dependencies-and-configuration)
14. [Technical object list](#14-technical-object-list)
15. [Findings and risks](#15-findings-and-risks)
16. [Open questions](#16-open-questions)
17. [Sources and method](#17-sources-and-method)

---

## 1. Summary

**Display Stock Overview** is a **read-only report**. For a chosen month it shows:
- the stock quantity per material,
- the stock value, prices and price control,
- split by valuation type, plant and the customer-defined plant classification (e.g. "TE – Third-party plant (Europe)").

The user picks a **period (month/year)**; the default is last month. The app then shows the stock **as it was in that month**. It uses current valuation data when the month is still the current one, and **history data** for older months.

There are two display modes:
- **Detail** (default): one row per material, valuation type, plant classification and plant.
- **Show sums only = Yes**: one row per material, valuation type and plant classification, summed over all plants.

The app cannot create or change data. There are no create, edit or delete functions, and the service is used for reading only. *Confirmed: only GET requests; Fiori elements List Report without object page or actions.*

In client 200, November 2026 returns **1,519 detail rows**; with "Show sums only" and TDP = Yes it returns **1,083 rows**.

---

## 2. Glossary

| Term | Meaning |
|---|---|
| **Fiori / Fiori Launchpad** | SAP's web user interface. The launchpad is the home page with app tiles. |
| **UI5 / BSP application** | Browser code of the app, stored in SAP as a "BSP application" (here `DS_DISPSTKOVRV1`). |
| **Fiori elements V2, List Report** | SAP template that builds a filter bar + table from backend descriptions (annotations). This app adds a small **controller extension** and **custom filters**. |
| **OData V2 / Gateway service** | Data protocol between the app and SAP. The service `/ICO/DC_STOCK_OVERVIEW_SRV` was built in transaction SEGW (project `/ICO/DC_STOCK_OVERVIEW`) on top of a CDS view. |
| **DPC_EXT** | The ABAP class of a Gateway service in which developers override the standard data reading. Here `/ICO/CL_DC_STOCK_OVERV_DPC_EXT` (used for "Show sums only"). |
| **CDS view with parameters** | A database view that needs input values. Here `p_year` and `p_month`, the selected period. |
| **UNION** | Combines the rows of two queries into one result. The main view consists of two parts ("branches", section 9). |
| **Material valuation (MBEW)** | SAP table with the current stock quantity and value per material and valuation area (here: plant). |
| **History tables (MBEWH, MARDH, MCHBH)** | SAP keeps the end-of-period state of a month in these tables when the next month's first movement is posted. The app reads them for past months. |
| **Storage location stock (MARD) / batch stock (MCHB)** | Unrestricted stock per storage location, or per batch. |
| **Valuation type (`bwtar`)** | Sub-division of a material's valuation (split valuation), e.g. by origin or tax status. In branch 2 of the view it holds the **batch** number. |
| **Price control (`vprsv`)** | `S` = standard price, `V` = moving average price. |
| **Plant classification (`taxkn`)** | Implico customizing (table `/ico/moc_wk`) that assigns plants and storage locations to a class, e.g. `TE` "Third-party plant (Europe)". Screen label "Cust.-Def. Plant Cl.". |
| **TDP valuation level (`tdp`)** | Calculated Yes/No flag that marks the rows that should be counted (section 9.4). What "TDP" stands for is not defined in the code (open question 1). |
| **Variant** | Saved filter settings of a user. |
| **DCL / access control** | CDS rule that limits which rows a user may see, based on authorization objects. |

---

## 3. Business purpose and users

**Question the app answers:** "How much stock did we have of each material at the end of month X, and what was it worth, by plant classification?" This is typically needed for month-end reporting, reconciliation and stock analyses.

**User:** Stock or finance controllers. *Inferred from the app title and content.* Which PFCG role contains the app is **unknown**.

**What users can do:**
- choose a period and filter by material, valuation type, plant classification, plant and total stock,
- switch between detail rows and sums,
- show only the "TDP valuation level" rows,
- sort, change columns, save variants,
- export to Excel; the sheet is named after the period, e.g. `11-2026`.

**What users cannot do:** change data, see individual stock movements, or drill into a row (the app has no detail page).

---

## 4. What one row means

**Detail mode:** one row = one material × valuation type (or batch) × plant classification × plant × currency, for the selected period.

| Column (screen label) | Technical field | Meaning | Source table |
|---|---|---|---|
| **Material** (+ description) | `matnr`, `matnr_desc` | Material number and description in the user's language (English if missing) | MBEW / MARD / MCHB, MAKT |
| **Valuation Type** | `bwtar` | Valuation type; in branch 2 the batch | MBEW-BWTAR / MCHB-CHARG |
| **Cust.-Def. Plant Cl.** (+ text) | `taxkn`, `taxkn_desc` | Plant classification and its text | `/ico/moc_wk`, `/ico/moc_stvt` |
| **Plant** | `bwkey` | Valuation area = plant | MBEW-BWKEY / MARD-WERKS |
| **Total Stock** | `lbkum` (+ unit `meins`) | Quantity at the end of the period | MBEW(H)-LBKUM or MARD(H)-LABST / MCHB(H)-CLABS |
| **Total Value** | `salk3` (+ currency `waers`) | Stock value | MBEW(H)-SALK3; **0 in branch 2** |
| **Price control** | `vprsv` | `S` or `V` | MBEW(H); empty in branch 2 |
| **Moving price** | `verpr` | Moving average price | MBEW(H); 0 in branch 2 |
| **Standard price** | `stprs` | Standard price | MBEW(H); 0 in branch 2 |
| **Price unit** | `peinh` | Prices refer to this quantity | MBEW(H); 0 in branch 2 |
| **TDP Valuation Level** | `tdp` | Yes/No, see 9.4 | calculated |
| (hidden) Batch Management | `split_valuation` | Plant-level batch management flag of the material | MARC-XCHAR |

*Confirmed: CDS `/ICO/DCI_INVENTORY_STOCK_OVRVW`, live `$metadata` (labels), annotation model `/ICO/DC_STOCK_OVERVIEW_ANNO_MDL` (`UI.LineItem`).*

**Example (client 200, November 2026):**

| Material | Classification | Plant | Total Stock | Total Value | Price control | Standard price | Why |
|---|---|---|---|---|---|---|---|
| 332 Material for SDP Billing | TE | GP02 | 0 UGL | 0.00 EUR | S | 55.00 | Branch 1, plant with one classification |
| 332 Material for SDP Billing | TE | GP01 | 3,997,609.100 UGL | 0.00 (no currency) | – | 0.00 | Branch 2, plant with several classifications: quantity only |

---

## 5. Architecture

![Architecture](diagrams/architecture.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart LR
  user(["User<br/>stock / finance controller"]) --> flp["Fiori Launchpad<br/>InventoryReport-display<br/>F7461 Display Stock Overview"]
  flp --> app["UI5 app DS_DISPSTKOVRV1<br/>Fiori elements V2 List Report<br/>+ controller extension + custom filters"]
  app -->|"OData V2, read only"| srv["Gateway service /ICO/DC_STOCK_OVERVIEW_SRV<br/>SEGW project /ICO/DC_STOCK_OVERVIEW"]
  srv --> dpc["DPC_EXT /ICO/CL_DC_STOCK_OVERV_DPC_EXT<br/>Sums only = own ABAP SQL"]
  srv --> cds["CDS view /ICO/DCI_INVENTORY_STOCK_OVRVW<br/>parameters p_year, p_month"]
  dpc --> cds
  cds --> mm[("SAP MM valuation and stock tables<br/>MBEW, MBEWH, MARD, MARDH, MCHB, MCHBH")]
  cds --> wk[("/ico/moc_wk<br/>plant classification customizing")]
  cds --> dcl["Access control /ICO/DCAC_INVENTORY_STOCK_OVRV<br/>M_MATE_WRK, M_MATE_MAT"]
```

</details>

| Layer | Object | Role |
|---|---|---|
| User interface | BSP `DS_DISPSTKOVRV1` | Fiori elements V2 List Report; controller extension `ext/controller/ListReportExt.controller.js`; custom filter fragment `ext/fragments/CustomFilter.fragment.xml` |
| Service | `/ICO/DC_STOCK_OVERVIEW_SRV` (SEGW project `/ICO/DC_STOCK_OVERVIEW`, model `/ICO/DC_STOCK_OVERVIEW_MDL`, annotation model `/ICO/DC_STOCK_OVERVIEW_ANNO_MDL`) | Exposes the CDS view as OData V2, plus value helps |
| Service code | `/ICO/CL_DC_STOCK_OVERV_DPC_EXT` | Reads the "SumOnly" URL parameter; if set, builds the sums with its own ABAP SQL |
| Main view | `/ICO/DCI_INVENTORY_STOCK_OVRVW` (+ metadata extension `/ICO/DCMX_INVENTORY_STOCK_OVRVW`) | UNION of branch 1 and branch 2 (section 9) |
| Helper views | `/ICO/DCI_CURRENT_INVENTORY`, `/ICO/DCI_HISTORY_INVENTORY`, `/ICO/DCI_INVENTORY_CLOSEST_MO`, `/ICO/DCI_CUST_PLANT_CLASS`, `/ICO/DCI_INVENTORY_MULT_CLASS`, `/ICO/DCI_INVENTORY_BY_LOCATION`, `/ICO/DCI_INVNT_LOCATIN_CLOS_MO`, `/ICO/DCI_PLANT_CLASS_FULL` | Current values, history values, plant classification, storage location breakdown |
| Access control | `/ICO/DCAC_INVENTORY_STOCK_OVRV` | Row filter by plant and material authorization (section 11) |
| Data | SAP MM tables + `/ico/moc_wk` | Read only |

**User interface settings** (`manifest.json`):
- No data is loaded at start (`loadDataOnAppLaunch: never`); the user must press **Go**.
- Responsive table, condensed layout.
- Page variants including table filters (`smartVariantManagement`, `enableTableFilterInPageVariant`).
- Minimum UI5 version 1.141.
- `defaultCountMode: Inline`: the row count is requested together with the data.

---

## 6. Screen

![Navigation](diagrams/navigation.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart TD
  flp(("Launchpad tile")) --> lr["List Report<br/>filter bar + stock table"]
  lr -->|"Go"| lr
  lr -->|"Export to Excel"| xl["Excel file<br/>sheet name MM-YYYY"]
  lr -->|"Save / load variant"| lr
```

</details>

The app has **one page**: a filter bar and a table.

```
┌─ Display Stock Overview ─────────────────────────────────────────────────────────┐
│ *Period [11-2026 📅]  Material [   ]  Valuation Type [   ]  Cust.-Def. Plant Cl. [ ] │
│ Plant [   ]  Total Stock [   ]  *Show sums only [No ▾]  TDP Valuation Level [  ▾]    │
│                                                                    (Go) (Adapt)  │
├──────────────────────────────────────────────────────────────────────────────────┤
│ Inventory Items (1,519)                                  [⚙ settings] [Export ⤓] │
│ Material │ Val.Type │ Plant Cl. │ Plant │ Total Stock │ Total Value │ Price ctrl │ │
│          │          │           │       │             │             │ Moving pr. │ │
│          │          │           │       │             │             │ Std price  │ │
│          │          │           │       │             │             │ Price unit │ TDP │
└──────────────────────────────────────────────────────────────────────────────────┘
```

| Element | Content | Source |
|---|---|---|
| Custom filter **Period** | Month/year date picker (`MM-yyyy`), marked mandatory, default = **last month** | `CustomFilter.fragment.xml`, `ListReportExt.onInit` / `_generateDefaultPeriod` |
| Custom filter **Show sums only** | Yes / No, marked mandatory, default No | `CustomFilter.fragment.xml` |
| Custom filter **TDP Valuation Level** | Yes / No / empty (= no filter), default empty | `CustomFilter.fragment.xml` |
| Standard filters | Material, Valuation Type, Cust.-Def. Plant Cl., Plant, Total Stock (with value helps) | annotation `UI.SelectionFields` |
| Table columns | Material, Valuation Type, Cust.-Def. Plant Cl., Plant, Total Stock, Total Value, Price control, Moving price, Standard price, Price unit, TDP Valuation Level | annotation `UI.LineItem` |
| Table title | "Inventory Items" | CDS `@UI.headerInfo` |
| Hidden | Currency, unit, year/month, batch management flag | `UI.Hidden` |

---

## 7. Use cases

### 7.1 Show the stock of a month

1. The user opens the app. The table is empty; Period is preset to last month.
2. The user sets the filters and presses **Go**.
3. Before the request, the controller extension (`onBeforeRebindTableExtension`):
   - builds the request path with the period: `/xICOxDCI_INVENTORY_STOCK_OVRVW(p_month='11',p_year='2026')/Set`,
   - adds the filter `tdp eq true/false` if TDP is set,
   - adds the URL parameter `SumOnly=X` or `SumOnly= `.
4. The backend returns the rows (section 9). The table shows them with the row count.

![Go – sequence](diagrams/sequence-go.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
sequenceDiagram
  actor U as User
  participant UI as List Report + ListReportExt
  participant GW as Gateway DPC_EXT
  participant CDS as CDS /ICO/DCI_INVENTORY_STOCK_OVRVW
  U->>UI: choose Period, Show sums only, TDP, other filters
  U->>UI: Go
  UI->>UI: onBeforeRebindTableExtension - build path with p_month, p_year, add tdp filter, add custom parameter SumOnly
  UI->>GW: GET .../xICOxDCI_INVENTORY_STOCK_OVRVW(p_month,p_year)/Set ?$filter ... &SumOnly=X or blank
  alt SumOnly = X
    GW->>CDS: own ABAP SQL - SUM per material, valuation type, plant classification
    CDS-->>GW: rows of all plants
    GW-->>UI: one row per material + valuation type + classification, plant empty
  else SumOnly blank
    GW->>CDS: standard SADL read with filters, sort, paging
    CDS-->>GW: one row per material, valuation type, plant classification, plant
    GW-->>UI: detail rows
  end
  UI-->>U: table filled
```

</details>

### 7.2 Show totals over all plants

As 7.1, but with **Show sums only = Yes**. The backend groups by material, valuation type, plant classification, unit and currency and adds up the quantities and values. The **Plant** column is empty. Prices are not meaningful in this mode (finding F2).

**Recommendation for users:** set **TDP Valuation Level = Yes** together with sums, so that split-valued materials are not counted twice (section 9.4).

### 7.3 Export to Excel

The standard export button creates an Excel file. The extension contains a method `onBeforeExport` that would set the sheet name to the period, e.g. `11-2026`.

*Unknown whether it runs:* `onBeforeExport` is not a standard Fiori elements V2 extension hook, and no event binding to it was found in the app (manifest, fragment). If it is not called, the sheet gets the default name. See open question 7.

### 7.4 Save and reuse a filter set (variant)

The variant stores the standard filters and **Show sums only** and **TDP** (`getCustomAppStateDataExtension`). The **period is not stored**: after loading a variant, the period is still last month (or what the user set). *Confirmed: only `SumOnly` and `TDP` are saved.*

---

## 8. Buttons and actions

| Button / control | Where | What happens | Enabled | Source |
|---|---|---|---|---|
| **Go** | Filter bar | Reads data (7.1) | Always | Fiori elements, `onBeforeRebindTableExtension` |
| **Adapt Filters** | Filter bar | Show/hide filter fields | Always | Fiori elements |
| **Period date picker** | Filter bar | Sets the period; an invalid entry turns the field red | Always | `handlePeriodChange` |
| **Export to Excel** | Table toolbar | Downloads the table; sheet name = period only if `onBeforeExport` is called (unverified, 7.3) | Always | Fiori elements, `onBeforeExport` |
| **Table settings** | Table toolbar | Columns, sort, filter, group | Always | Fiori elements |
| **Variant management** | Page title | Save/load filter sets | Always | `smartVariantManagement` |

There are no buttons that change data, and no row navigation.

![Actions](diagrams/actions.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart TD
  go["Go"] --> p{"Period filled and valid?"}
  p -- "invalid date" --> e1["Date picker turns red<br/>no other check, see finding F7"]
  p -- "yes" --> s{"Show sums only = Yes?"}
  s -- "yes" --> r1["Aggregated rows, plant column empty"]
  s -- "no" --> r2["Detail rows per plant"]
  ex["Export to Excel"] --> x1["Sheet name = selected period MM-YYYY<br/>only if onBeforeExport is called"]
  var["Save variant"] --> v1["Stores filters + Sums only + TDP<br/>Period is not stored, default = last month"]
```

</details>

---

## 9. Where the numbers come from

This is the core of the app. All logic is in CDS views (read-only). *Confirmed: sources of the views listed in section 14.*

![Data flow – where the numbers come from](diagrams/dataflow.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart TD
  wk[("/ico/moc_wk<br/>plant + storage location to classification")] --> pc["/ICO/DCI_CUST_PLANT_CLASS<br/>count of classifications per plant"]
  wk --> pcf["/ICO/DCI_PLANT_CLASS_FULL<br/>classification per storage location"]
  pc --> q{"Plant has exactly one classification?"}
  q -- "yes" --> b1["Branch 1: valuation data"]
  q -- "no, several" --> b2["Branch 2: storage location breakdown"]
  mbew[("MBEW current valuation")] --> cur["/ICO/DCI_CURRENT_INVENTORY"]
  mbewh[("MBEWH valuation history")] --> clo["/ICO/DCI_INVENTORY_CLOSEST_MO<br/>latest history month not after selected period"]
  clo --> hist["/ICO/DCI_HISTORY_INVENTORY"]
  cur --> b1
  hist -->|"used if MBEW period is later than the selected period"| b1
  mard[("MARD / MARDH unrestricted stock")] --> loc["/ICO/DCI_INVENTORY_BY_LOCATION"]
  mchb[("MCHB / MCHBH batch stock")] --> loc
  pcf --> loc
  loc --> lclo["/ICO/DCI_INVNT_LOCATIN_CLOS_MO + /ICO/DCI_INVENTORY_MULT_CLASS<br/>sum per material, plant, batch, classification"]
  lclo --> b2
  b1 --> u["/ICO/DCI_INVENTORY_STOCK_OVRVW = UNION"]
  b2 -->|"quantity only, value and prices 0"| u
  u --> ui["Table in the app"]
```

</details>

### 9.1 Two kinds of plants

The customizing table `/ico/moc_wk` assigns a **plant classification** (`taxkn`) per plant and storage location. A storage location `****` means "all storage locations of the plant that are not listed separately" (`/ICO/DCI_PLANT_CLASS_FULL`).

View `/ICO/DCI_CUST_PLANT_CLASS` counts the different classifications per plant:
- **exactly one** → the plant is reported in **branch 1** with full valuation data;
- **more than one** → the plant is reported in **branch 2**, split by storage location classification, **quantities only**;
- **no entry** → the plant is **not reported at all** (inner join; finding F6).

### 9.2 Branch 1 – plants with one classification (quantity and value)

1. **Current values** come from the material valuation (MBEW) via `/ICO/DCI_CURRENT_INVENTORY`. Currency = company code currency (T001); unit = base unit (MARA).
2. If the **current period in MBEW is later** than the selected month, the app uses **history values** (MBEWH) instead:
   - `/ICO/DCI_INVENTORY_CLOSEST_MO` finds the latest history month **not after** the selected month;
   - `/ICO/DCI_HISTORY_INVENTORY` reads that history row.
3. Each field takes the history value if there is one, otherwise the current value (`case when hist.x is null then curr.x else hist.x`).

**Example:** the selected period is October 2026. MBEW is already in December 2026, and the last history record not after October is August 2026 (no movements in September/October). The row then shows the August end-of-month values, which are still valid for October.

### 9.3 Branch 2 – plants with several classifications (quantity only)

1. `/ICO/DCI_INVENTORY_BY_LOCATION` collects the stock per storage location:
   - materials **with batch management** in the plant: batch stock MCHB / MCHBH (unrestricted, `CLABS`), batch number in "Valuation Type";
   - materials **without batch management**: storage location stock MARD / MARDH (unrestricted, `LABST`), valuation type empty.
   - Each storage location gets its classification from `/ICO/DCI_PLANT_CLASS_FULL`.
2. `/ICO/DCI_INVNT_LOCATIN_CLOS_MO` finds, per storage location and batch, the latest month not after the selected month.
3. `/ICO/DCI_INVENTORY_MULT_CLASS` adds up the quantities per material, plant, batch and classification.
4. **Value, prices and currency are not available** in this branch: they are set to 0 / empty (finding F5).

### 9.4 TDP valuation level

`tdp` = **Yes** when:
- the material has **no** batch management in the plant, **or**
- it has batch management **and** the row has a valuation type / batch.

`tdp` = **No** for rows of batch-managed materials **without** valuation type. *Inferred:* these are the summary (header) rows of split-valued materials in MBEW, which already contain the total of their valuation-type rows. Adding up all rows would therefore count such stock **twice**; filtering TDP = Yes avoids that.

### 9.5 "Show sums only" (DPC_EXT)

When the URL parameter `SumOnly=X` arrives, the class `/ICO/CL_DC_STOCK_OVERV_DPC_EXT` does **not** use the standard read. Instead it runs its own ABAP SQL on the CDS view (`get_aggregated_stocks`):

- **Grouped by:** material, valuation type, plant classification, unit, currency, batch management flag, TDP, texts.
- **Summed:** total stock, total value, **standard price** (finding F2).
- **Set to empty or 0:** plant, price control, moving price, price unit.
- **Filters applied:** material, valuation type, plant classification, plant, TDP (before summing) and total stock, total value (after summing). Other filters are ignored (finding F9).
- **Sorting:** the requested sort plus the key fields, so that paging is stable.
- **Paging:** `UP TO skip+top ROWS`, then the first `skip` rows are removed.
- **Count:** a separate count query with the same grouping.

---

## 10. Filters, rules and checks

| ID | Rule | Where | What the user sees | Source | Status |
|---|---|---|---|---|---|
| R-01 | Period is mandatory; default = first day of last month | UI | Filter marked with `*`, prefilled | Fragment `mandatory`, `_generateDefaultPeriod` | Confirmed |
| R-02 | Invalid period entry is marked red | UI | Field red | `handlePeriodChange` | Confirmed |
| R-03 | The period is passed as CDS parameters `p_month`, `p_year` | UI → backend | – | `onBeforeRebindTableExtension` | Confirmed |
| R-04 | TDP filter: Yes → `tdp eq true`, No → `tdp eq false`, empty → no filter | UI | – | `onBeforeRebindTableExtension` | Confirmed |
| R-05 | "Show sums only" is sent as URL parameter `SumOnly`, not as a filter | UI → DPC_EXT | – | `onBeforeRebindTableExtension`, `xicoxdci_invento_get_entityset` | Confirmed |
| R-06 | Data is loaded only after **Go** | UI | Empty table at start | `loadDataOnAppLaunch: never` | Confirmed |
| R-07 | Material filter values are converted to internal format (leading zeros) in sums mode | Backend | – | `CONVERSION_EXIT_MATN1_INPUT` in `get_aggregated_stocks` | Confirmed |
| R-08 | Only plants with a classification in `/ico/moc_wk` are shown | Backend | Missing plants | `/ICO/DCI_INVENTORY_STOCK_OVRVW` inner join | Confirmed |
| R-09 | Rows the user is not authorized for are hidden | Backend (DCL) | Fewer rows | `/ICO/DCAC_INVENTORY_STOCK_OVRV` | Confirmed (see F1) |
| – | No backend validation of the period (e.g. future month) | – | A future month returns current values | No check in DPC_EXT or CDS | Inferred |

There are no messages of its own; errors come from Gateway/Fiori elements standard handling.

---

## 11. Authorization

| Level | Rule | Source |
|---|---|---|
| Launchpad | User needs a role with the tile/target mapping `InventoryReport-display` | `manifest.json` inbound; role **unknown** |
| Service | Gateway service must be assigned to the user's role (standard ICF/Gateway authorization) | Standard |
| Rows (DCL) | `bwkey` must be in the user's `M_MATE_WRK` / `WERKS` values with `ACTVT 03`, **and** `matnr` is compared with the user's `M_MATE_MAT` / `BEGRU` values with `ACTVT 03` | `/ICO/DCAC_INVENTORY_STOCK_OVRV` |

The second condition compares the **material number** with **authorization group** values. Authorization groups are short codes (4 characters), not material numbers. *Inferred effect:* users who have `BEGRU = *` see everything; users with specific BEGRU values see **no rows**. See finding F1.

The views carry `@AccessControl.authorizationCheck: #NOT_REQUIRED`. The DCL is still applied because it exists (`#NOT_REQUIRED` only suppresses the warning). This also covers the sums mode, because its ABAP SQL reads the same CDS view.

---

## 12. Data model and data origin

![Service entities](diagrams/entities.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
erDiagram
  STOCK_OVERVIEW_PARAMETERS ||--o{ STOCK_OVERVIEW_ROW : "Set"
  STOCK_OVERVIEW_PARAMETERS {
    string p_year PK
    string p_month PK
  }
  STOCK_OVERVIEW_ROW {
    string matnr PK
    string bwtar PK
    string taxkn PK
    string bwkey PK
    string waers PK
    decimal lbkum
    decimal salk3
    string vprsv
    decimal verpr
    decimal stprs
    decimal peinh
    string meins
    boolean split_valuation
    boolean tdp
  }
  TAXKN_VALUE_HELP ||--o{ STOCK_OVERVIEW_ROW : "taxkn"
  TAXKN_VALUE_HELP {
    string taxkn PK
    string spras PK
    string taxknDescription
  }
```

</details>

### 12.1 Service entities

| Entity set | Content |
|---|---|
| `xICOxDCI_INVENTORY_STOCK_OVRVW` (+ `/Set`) | The report rows; called with the period parameters |
| `xICOxDCI_TAXKN_VH` | Value help for plant classification |
| `xICOxDCI_VALUATION_TYPE_VH`, `I_NominationDestValnTypeVH` | Value helps for valuation type |
| `I_Material` | Value help for material |
| `SHSM_MT001W` | Value help for plant |

### 12.2 Tables and who fills them

**The app only reads.** It has no write path. All data is created by other SAP processes:

| Table | Content | Filled by |
|---|---|---|
| MBEW / MBEWH | Current / historical valuation per material and plant | SAP MM goods movements and invoice postings; period closing (MMPV) moves the period and writes history |
| MARD / MARDH | Stock per storage location (current / history) | SAP MM goods movements |
| MCHB / MCHBH | Batch stock per storage location (current / history) | SAP MM goods movements |
| MARC, MARA, MAKT, T001K, T001 | Material master and company code data | Material master maintenance, customizing |
| `/ico/moc_wk` | Plant / storage location classification | **Customizing** (delivery class C, maintenance allowed) |
| `/ico/moc_stv(t)` | Classification codes and texts | Customizing |

*The "filled by" column for SAP tables describes standard SAP behaviour, not code in this app.*

---

## 13. Dependencies and configuration

| Dependency | Why | Where configured |
|---|---|---|
| `/ico/moc_wk` | Without an entry a plant does not appear; the number of classes decides branch 1 or 2 | Customizing table |
| MM period (MMPV) | History tables are written when the period moves | Standard SAP |
| Material authorizations `M_MATE_WRK`, `M_MATE_MAT` | Row visibility | PFCG roles |
| Gateway service activation `/ICO/DC_STOCK_OVERVIEW_SRV` | App can call the service | `/IWFND/MAINT_SERVICE` |
| Reuse libraries | `utils/locate-reuse-libs.js` loads shared libraries from the launchpad | Launchpad |

---

## 14. Technical object list

| Type | Object | Package |
|---|---|---|
| BSP (UI5 app) | `DS_DISPSTKOVRV1` | – |
| Gateway project / service | `/ICO/DC_STOCK_OVERVIEW` / `/ICO/DC_STOCK_OVERVIEW_SRV` | `/ICO/REPORTING` |
| Model / annotation model | `/ICO/DC_STOCK_OVERVIEW_MDL` / `/ICO/DC_STOCK_OVERVIEW_ANNO_MDL` | `/ICO/REPORTING` |
| Gateway classes | `/ICO/CL_DC_STOCK_OVERV_MPC(_EXT)`, `/ICO/CL_DC_STOCK_OVERV_DPC(_EXT)` | `/ICO/REPORTING` |
| Main CDS view + metadata extension | `/ICO/DCI_INVENTORY_STOCK_OVRVW`, `/ICO/DCMX_INVENTORY_STOCK_OVRVW` | `/ICO/REPORTING` |
| Access control | `/ICO/DCAC_INVENTORY_STOCK_OVRV` | `/ICO/REPORTING` |
| Helper CDS views | `/ICO/DCI_CURRENT_INVENTORY`, `/ICO/DCI_HISTORY_INVENTORY`, `/ICO/DCI_INVENTORY_CLOSEST_MO`, `/ICO/DCI_CUST_PLANT_CLASS`, `/ICO/DCI_PLANT_CLASS_FULL`, `/ICO/DCI_INVENTORY_MULT_CLASS`, `/ICO/DCI_INVENTORY_BY_LOCATION`, `/ICO/DCI_INVNT_LOCATIN_CLOS_MO` | – |
| Customizing tables | `/ICO/MOC_WK`, `/ICO/MOC_STV`, `/ICO/MOC_STVT` | – |

---

## 15. Findings and risks

All inferred from the code and a few read-only calls; not tested with business users.

| ID | Finding | Impact | Source | Recommendation |
|---|---|---|---|---|
| **F1** | DCL compares the **material number** with the `BEGRU` (authorization group) values of `M_MATE_MAT` | Users with restricted material authorization groups see no rows; the material authorization group is not really checked | `/ICO/DCAC_INVENTORY_STOCK_OVRV` | Compare the material's authorization group (MARA-BEGRU via an association), not `matnr` |
| **F2** | Sums mode adds up **standard prices** (`SUM( stprs )`) | The "Standard price" column shows a meaningless number in sums mode | DPC_EXT `get_aggregated_stocks` | Set it to 0 like the moving price, or calculate value ÷ quantity |
| **F3** | In sums mode, rows from branch 1 (with currency) and branch 2 (no currency) are grouped separately | The same material + classification can appear twice: once with value, once with quantity only | DPC_EXT groups by `waers` | Explain in user documentation, or handle branch 2 separately |
| **F4** | The two branches measure stock differently: branch 1 = total valuated stock (MBEW-LBKUM, includes quality inspection, blocked stock etc.); branch 2 = **unrestricted** stock only (MARD-LABST, MCHB-CLABS) | Quantities of plants with several classifications can be lower than their valuated stock | `/ICO/DCI_INVENTORY_BY_LOCATION` | Confirm with the business; add other stock types if needed |
| **F5** | Branch 2 has no value, prices or currency | Value columns are 0 for plants with several classifications (seen in client 200: plant GP01, 3,997,609 UGL, value 0) | Main view, second SELECT | Confirm whether values are needed; if yes, derive them from MBEW per batch/valuation type |
| **F6** | Plants without entry in `/ico/moc_wk` are not shown at all | Stock can be missing from the report without any notice | Inner join `/ICO/DCI_CUST_PLANT_CLASS` | Document as prerequisite, or show unclassified plants with an empty classification |
| **F7** | An invalid or cleared period only turns the field red; Go is not blocked | Clearing the field may cause a script error (`getFullYear` of null) and no data | `handlePeriodChange`, `onBeforeRebindTableExtension` | Check the period before rebinding and show a message |
| **F8** | If a material's current MBEW period is later than the selected month and **no history** exists for or before that month (e.g. the material was created later), the **current** values are shown | Report shows stock that did not exist in the selected month | Left outer join + `case when hist… is null then curr…` | Return 0 / exclude when no history ≤ period exists and MBEW period > period |
| **F9** | Sums mode applies only some filters; e.g. a table filter on price control or moving price is ignored; the standard price filter is read but never used | Filtered results can differ between detail and sums mode | DPC_EXT `get_aggregated_stocks` (`lt_stprs_selopt` unused) | Apply all filters, or block them in sums mode |
| **F10** | Sums rows have technical keys with empty/zero values (`p_year='0000'`, `bwkey=''`) | No visible effect today (no detail page); may break future navigation | Response of the sums request | Fill the keys |
| **F11** | Performance: views are large (`sizeCategory #XL`), with unions over history tables and date casts; two small requests took about 10 seconds in client 200 | Slow response for large selections | Observed runtime, view definitions | Measure with real volumes; consider restricting by plant |
| **F12** | Naming: field `split_valuation` is MARC-XCHAR (batch management, label "Batch Management"), and in branch 2 the "Valuation Type" column contains **batch numbers** | Confusing for users and developers | Views | Rename or document |

---

## 16. Open questions

1. What does "TDP" stand for in "TDP Valuation Level", and is the meaning in 9.4 (avoid double counting of split-valued materials) correct? (Business)
2. Why are plants with several classifications shown without values (F5)? Is this a known limitation?
3. Should blocked and quality inspection stock be included for plants with several classifications (F4)?
4. Which role contains the app, and who are the users?
5. Content of the metadata extension `/ICO/DCMX_INVENTORY_STOCK_OVRVW` (could not be read with the available tool; the screen was taken from the live annotations).
6. Is the period meant as "end of month" stock? The app uses the latest history record not after the month, which is the end-of-month state, but for the **current** month it shows today's values.
7. Is `onBeforeExport` actually called on export (sheet name = period)? Test once in the system.

---

## 17. Sources and method

All access was **read-only**; nothing was changed in SAP.

| Source | How | Used for |
|---|---|---|
| UI5 app files (`manifest.json`, `ListReportExt-dbg.controller.js`, `CustomFilter.fragment.xml`, `i18n`, `localService`) | BTP destination `OIDCLNT200` (Cloud Connector), ADT file store, skill `application-analyzer` / `fetch_bsp.py` | Screen, filters, front-end logic |
| Live `$metadata` (English) and annotation model | OData GET, client 200, `run-api-test` runner (`--read-only`) | Labels, columns, filters, value helps |
| Sample data, November 2026 | OData GET, client 200, `$top=5`, detail and sums mode | Examples, row counts, findings F5, F10, F11 |
| CDS views, DCL, Gateway classes | OID MCP read tools; DCL source via table `ACMDCLSRC` | Data logic, authorization, sums mode |
| Table `/ICO/MOC_WK` definition | OID MCP `get_table` | Customizing |

**Diagrams:** sources in `diagrams/*.mmd`, rendered images in `diagrams/*.svg` (Mermaid CLI 11.4.2, mermaid 11.17.2, 10 Dec 2026). If you change a `.mmd` file, render the `.svg` again.
