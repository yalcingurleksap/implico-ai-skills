<!-- Reference example produced with this skill on 2026-12-10 (copied from analysis/DS_OPENINGHOUR1/README.md). Image links point to diagrams/ of the original folder. Use it for depth, tone and structure; do not copy content. -->
# Define Opening Hours (DS_OPENINGHOUR1) – Technical Specification

| | |
|---|---|
| Application | **Define Opening Hours** – Fiori app ID **F9269** |
| BSP / UI5 application | `DS_OPENINGHOUR1` (app ID `scsd.rfno.loc.openinghour`) |
| Product area | Implico RFNO (Retail Fuel Network Operations), component `IS-OIL-DS-RFNO` |
| System | OID (development: client 100, test: client 200) |
| Document date | 10 Dec 2026 |
| Status | Analysis of the current state (as-is). Nothing was changed in the system. |

> **Who should read this?** Anyone who has never seen this app: a new developer, consultant, tester or support colleague. No prior knowledge is needed; every term is explained in [section 2](#2-glossary).
>
> **Labels:** **Confirmed** = seen in the code or the system (source given). **Inferred** = derived from the code by reasoning, not tested (reason given). **Unknown** = cannot be determined from the available sources.

---

## Contents
1. [Summary](#1-summary)
2. [Glossary](#2-glossary)
3. [Business purpose and users](#3-business-purpose-and-users)
4. [Core concept: the opening hours set](#4-core-concept-the-opening-hours-set)
5. [Architecture](#5-architecture)
6. [Screens](#6-screens)
7. [Use cases](#7-use-cases)
8. [Buttons and actions](#8-buttons-and-actions)
9. [Business rules and checks](#9-business-rules-and-checks)
10. [Values the system calculates](#10-values-the-system-calculates)
11. [Authorization](#11-authorization)
12. [Data model and data origin](#12-data-model-and-data-origin)
13. [Messages](#13-messages)
14. [Dependencies and configuration](#14-dependencies-and-configuration)
15. [Technical object list](#15-technical-object-list)
16. [Findings and risks](#16-findings-and-risks)
17. [Open questions](#17-open-questions)
18. [Sources and method](#18-sources-and-method)

---

## 1. Summary

**Define Opening Hours** is a Fiori app for maintaining the **weekly opening hours** of fuel service stations (locations). Each record is an **opening hours set**. A set contains:
- a description text,
- a factory calendar, which decides which days are working days,
- an opening (From) and closing (To) time for 8 days: Monday to Sunday plus "Vacation" (holidays).

A set is defined once and can be assigned to many stations. The assignment itself is not made in this app but in the **Location Management** app. This app only shows how many stations, and which ones, use a set.

When a set is saved, the system calculates two values:
- The **Opening Hours Set** number (e.g. `50180`). Its first digit tells how many days, counted from Monday, share the same hours.
- A readable **description** (e.g. `MO-FR 06:00-22:00, SA-SU 00:00-00:00, VA 06:00-22:00`).

The app **changes data**: users can create, edit, copy, bulk-edit and delete sets. As of 10 Dec 2026, client 200 holds **62 sets**.

---

## 2. Glossary

| Term | Meaning |
|---|---|
| **Fiori / Fiori Launchpad** | SAP's web user interface. The launchpad is the home page where users see their apps as tiles. |
| **UI5 / BSP application** | The user interface code that runs in the browser. In the SAP system it is stored as a "BSP application" (here `DS_OPENINGHOUR1`). |
| **Fiori elements** | SAP's ready-made screen templates. Developers do not draw the screens; they are generated from descriptions in the backend (annotations). This app uses two templates: **List Report** (list page) and **Object Page** (detail page). |
| **Annotation** | A screen description attached to backend CDS views: "show this field in the list", "put this button here", "this field's label is …". |
| **OData V4** | The data protocol between the user interface and the SAP backend (JSON over HTTP). |
| **Service / service binding** | The OData endpoint the backend exposes. Here `/ICO/RNUI_OH_OPENINGHOURSV4`. |
| **CDS view** | A "virtual table" defined on top of database tables. Organized in layers: R (basic), TP (transactional), C (consumption / screen). |
| **RAP** | ABAP RESTful Application Programming Model. SAP's model for business objects: data plus behaviour (create, checks, actions). |
| **BDEF (behavior definition)** | The "behaviour contract" of a RAP business object: which operations exist, which fields are mandatory or read-only, which checks run. |
| **Behavior implementation (BP class)** | The ABAP code of the checks and actions declared in the BDEF. Here `/ICO/CL_RNR_OPENINGHOURSBP`. |
| **Projection** | The "view" of the business object that is exposed to the screen. It selects what is exposed (`/ICO/RNC_OH_OpeningHoursTP`). |
| **Draft** | When a user presses Edit, changes are first kept in a draft. On Save the checks run and the record becomes "active". Draft tables end in `…D` (`/ico/rnm_scpd`). |
| **Validation** | A check that runs on Save. If it fails, the record does not become active. |
| **Determination** | A calculation the system does automatically after an event (e.g. assigning the set number). |
| **Feature control** | Making a field or button enabled, disabled or read-only depending on the state. |
| **Side effect** | Tells the screen which parts to reload after a field changes. |
| **Factory calendar** | SAP calendar that defines which weekdays are working days and which days are holidays (e.g. `01`, `W8`). |
| **Number range** | SAP's sequence number generator (transaction SNRO). Here object `/ICO/RNOH`. |
| **Location / service station** | A fuel station. The screen calls them "Assigned Service Stations". |
| **Opening Hours Set / Sales Set** | The main record of this app (section 4). Technical field name `SalesSet`, screen label "Opening Hours Set". |
| **Authorization object** | SAP definition that controls what a user may do. Here `/ICO/RNOH`, field `ACTVT` (01 create, 02 change, 03 display, 06 delete). |

---

## 3. Business purpose and users

**Problem:** Maintaining the opening hours of hundreds of stations one by one is laborious and error-prone. Most stations follow the same pattern (e.g. weekdays 06:00–22:00).

**Solution:** Hours are defined once as a **template (set)** and then assigned to stations. When a set changes, every station using it keeps using the same hours, because the assignment points to the set, not to the individual times.

**User:** The person responsible for station master data. *Inferred: the app is of type "transactional" and maintains master data (`manifest.json` `sap.fiori.archeType`).* Which PFCG role contains the app is **unknown**.

**What users can do in this app:**
- list, search and filter sets,
- create a new set,
- change a set (with a draft),
- copy a set,
- enter the same hours for several days at once (Bulk Edit),
- delete a set that is not assigned to any station,
- see which stations use a set and navigate to a station.

**What users cannot do in this app:**
- **Assign a set to a station.** This is done in the Location Management app (section 12.3).
- **Enter a date-specific exception** (e.g. early closing on 31 December). The model has no such field. *Confirmed: CDS and table fields.*

---

## 4. Core concept: the opening hours set

A set is one row in table `/ico/rnm_scp`. All fields shown on the screen:

| Screen label | Technical field (CDS) | Table column | Type | Filled by | Rule |
|---|---|---|---|---|---|
| – (hidden key) | `OpeningHours` | `scp_uuid` | UUID | System | Automatic, read-only |
| **Opening Hours Set** | `SalesSet` | `sales_set` | text, 5 digits | System, on Save | Read-only, see 10.1 |
| **Opening Hours Text** | `TextOpeningHours` | `/ico/rnm_scpt-description` | text | User | Mandatory on create |
| **Description** | `GeneratedDescription` | – (not stored) | text, 256 | System, on every read | Calculated, see 10.2 |
| **Factory Calender** | `FactoryCalendar` | `fakcal` | calendar ID | User | **Mandatory** |
| **Monday From / To** | `WorkDay1BeginOfService` / `…EndOfService` | `w1_bos` / `w1_eos` | time | User | Enabled only if Monday is a working day in the calendar |
| **Tuesday … Sunday From / To** | `WorkDay2…7…` | `w2…w7_bos/eos` | time | User | Same rule for the respective day |
| **Vacation From / To** | `WorkDay8BeginOfService` / `…EndOfService` | `w8_bos` / `w8_eos` | time | User | For holidays. Different rule, see finding F3 |
| **Assigned Service Stations** | `LocationCount` | – (counted) | number | System | Number of stations using the set |
| Created / Last Changed By / At | `CreatedBy`, `CreatedAt`, `LastChangedBy`, `LastChangedAt` | `created_*`, `last_changed_*` | user, timestamp | System | Read-only |

**Meaning of the times:**
- `00:00–00:00` means **closed**. *Inferred: the system resets the hours of non-working days to this value.*
- "Vacation" holds the hours for days the factory calendar marks as holidays (QuickInfo "Workday 8"; Bulk Edit treats this day according to the calendar's holiday setting).

**Texts:** The set text is language-dependent (`/ico/rnm_scpt`, key: set + language). The "Opening Hours Text" field on the screen shows and changes the text **in the user's logon language**:
- A user logged on in German writes the German text.
- If no text exists in that language yet, a new language row is created on save.

*Confirmed: projection class `/ICO/CL_RNC_OH_OPENINGHOURS_BP`, method `augment`, `language = sy-langu`.* Texts in other languages are not visible on this screen.

---

## 5. Architecture

![Architecture](diagrams/architecture.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart LR
  user(["User<br/>master data owner"]) --> flp["Fiori Launchpad<br/>F9269 Define Opening Hours"]
  flp --> app["UI5 app DS_OPENINGHOUR1<br/>Fiori elements V4: list + detail"]
  app -->|"OData V4"| srv["Service /ICO/RNUI_OH_OPENINGHOURSV4"]
  srv --> cv["Projection layer<br/>/ICO/RNC_OH_OpeningHoursTP<br/>+ projection BDEF + metadata extension"]
  cv --> bo["RAP business object /ICO/RNR_OpeningHoursTP<br/>managed + draft<br/>class /ICO/CL_RNR_OPENINGHOURSBP"]
  bo --> t1[("/ico/rnm_scp<br/>set header and hours")]
  bo --> t2[("/ico/rnm_scpt<br/>set texts")]
  bo -->|"reads"| fc["I_FactoryCalendarBasic<br/>SAP factory calendar"]
  bo -->|"draws number"| nr["Number range /ICO/RNOH"]
  cv -->|"reads"| loc[("/ico/rnm_locscp<br/>location assignments")]
  locapp["Location Management app<br/>/ICO/RNC_LM_LocOpeningHoursTP"] -->|"writes"| loc
  cv -->|"builds description"| gen["/ICO/RN_CL_OH_GENERATED_TEXT<br/>+ day abbreviations /ico/rn_wdnr"]
```

</details>

**Layers (top to bottom):**

| Layer | Object | Role |
|---|---|---|
| User interface | BSP `DS_OPENINGHOUR1` | Fiori elements List Report + Object Page. No own code; `Component.ts` is an empty class. |
| Service | Binding `/ICO/RNUI_OH_OPENINGHOURSV4`, definition `/ICO/RNUI_OH_OPENINGHOURS` | Exposes three entities: `OpeningHours`, `OpeningHoursText`, `OpeningHoursLocation` |
| Projection | `/ICO/RNC_OH_OpeningHoursTP` (+ BDEF, metadata extension, class `/ICO/CL_RNC_OH_OPENINGHOURS_BP`) | Screen fields, calendar name, station count, calculated description |
| Business object | `/ICO/RNR_OpeningHoursTP` + BDEF (managed, draft) | All rules, checks and actions |
| Application code | `/ICO/CL_RNR_OPENINGHOURSBP` | ABAP code of the checks, actions and feature control |
| Data | `/ico/rnm_scp`, `/ico/rnm_scpt` (+ draft tables `…d`) | Persistent data |

**User interface settings** (`manifest.json`):
- Service URL: `/sap/opu/odata4/ico/rnui_oh_openinghoursv4/srvd/ico/rnui_oh_openinghours/0001/`
- Minimum UI5 version: 1.147.0
- Devices: desktop, tablet, phone
- `flexEnabled: true`: key users can adapt the screen.
- The app's own annotation file (`annotations/annotation.xml`) is empty. The whole screen comes from backend annotations.

---

## 6. Screens

![Navigation](diagrams/navigation.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart TD
  flp(("Launchpad<br/>tile")) --> lr["List page<br/>OpeningHoursList"]
  lr -->|"click a row"| op["Detail page<br/>OpeningHoursObjectPage"]
  lr -->|"Create"| op
  lr -->|"Copy, one row selected"| op
  op -->|"back"| lr
  op -->|"Location link"| locapp["Location app<br/>target defined in the launchpad"]
```

</details>

### 6.1 List page (OpeningHoursList)

When the app opens, the list **loads immediately** (`initialLoad: Enabled`) and refreshes whenever a filter changes (`liveMode: true`).

```
┌─ Define Opening Hours ───────────────────────────────────────────────────────┐
│ [Opening Hours Set ▾] [Description ▾] [Factory Calender ▾]       (Go)         │
├──────────────────────────────────────────────────────────────────────────────┤
│ Opening Hours (62)                                   [Create] [Copy] [Delete] │
│ ○ Set   │ Description                       │ Calendar │ Stations │ Changed   │
│ ○ 50180 │ MO-FR 06:00-22:00, SA-SU 00:00-…  │ W8       │ 3        │ …         │
│ ○ 80130 │ MO-VA 00:00-00:00                 │ 01       │ 4        │ …         │
└──────────────────────────────────────────────────────────────────────────────┘
```

| Element | Content | Source |
|---|---|---|
| Filters | Opening Hours Set, Description, Factory Calender | `$metadata` `UI.SelectionFields` |
| Columns | Opening Hours Set, Description, Factory Calender, Assigned Service Stations, Last Changed By, Last Changed At | `UI.LineItem` |
| Table | Single selection; Excel export and copy to clipboard are **disabled** | `manifest.json` `controlConfiguration` |
| Buttons | Create, Copy, Delete | Section 8 |
| Saved views | Page variant (filters + table settings can be saved) | `variantManagement: Page` |

### 6.2 Detail page (OpeningHoursObjectPage)

```
┌─ Header: <Opening Hours Text>  /  <Description> ───────────── [Edit] [Delete] ┐
│ Administrative Data: Opening Hours Set, Created By/At, Last Changed By/At     │
├─ Opening Hour Configuration ──────────────────────────────────────────────────┤
│ Opening Hours Text: ______      Factory Calender: ____  [Bulk Edit]           │
├─ Opening Hours ───────────────────────────────────────────────────────────────┤
│ Monday From __:__ To __:__   Tuesday From … To …   …   Vacation From … To …   │
├─ Assigned Service Stations ───────────────────────────────────────────────────┤
│ Location (link) │ Location Name                                               │
└───────────────────────────────────────────────────────────────────────────────┘
```

| Section | Fields | Note |
|---|---|---|
| Header | Opening Hours Text (title), Description (subtitle) | `UI.HeaderInfo` |
| Administrative Data | Opening Hours Set, Created By/At, Last Changed By/At | In the header, read-only (`editableHeaderContent: false`) |
| Opening Hour Configuration (sub-section "Opening Hour") | Opening Hours Text, Factory Calender + **Bulk Edit** button | Collection facet `C_General_Info` → `FieldGroup#FGR_GENERAL`; button from `UI.Identification` |
| Opening Hours | 8 sub-sections (WD1–WD8), each From / To | Collection facet `OH` → `FieldGroup#WD1…WD8` |
| Assigned Service Stations | Location (link to another app), Location Name | `_OpeningHoursLocation`, read-only |

---

## 7. Use cases

### 7.1 Create a new set

1. The user presses **Create** on the list. The system opens an empty draft. *Confirmed: BDEF `create`, `with draft`.*
2. All hour fields are **locked** because there is no calendar yet. *Confirmed: feature control, BP lines 243–298.*
3. The user enters **Opening Hours Text** (mandatory) and **Factory Calender** (mandatory).
4. When the calendar changes, the system reads it:
   - it resets the hours of non-working days to `00:00` (determination `factoryCalendarFieldChange`, lines 485–580),
   - it reloads the screen (side effect `field FactoryCalendar affects $self`).
   - Now only the hour fields of **working days** are enabled.
5. The user enters hours one by one or with **Bulk Edit** (7.3).
6. The user presses **Create** (Save). The system runs its checks (section 9):
   - **calendar empty:** error 002 "Factory calendar cannot be empty"; the record stays a draft;
   - **text empty:** error 007 (`mandatoryFields`);
   - **checks pass:** the system assigns the **set number** (10.1) and the record becomes active.

![Create a set – sequence](diagrams/sequence-create.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
sequenceDiagram
  actor U as User
  participant UI as Fiori elements screen
  participant BO as RAP business object
  participant NR as Number range /ICO/RNOH
  U->>UI: Create
  UI->>BO: create new draft
  BO-->>UI: empty draft, hour fields locked
  U->>UI: enter text and factory calendar
  UI->>BO: FactoryCalendar changed
  BO->>BO: factoryCalendarFieldChange - reset hours of non-working days
  BO-->>UI: side effect - record reloads, working-day fields open
  U->>UI: enter hours or use Bulk Edit
  U->>UI: Create / Save
  UI->>BO: Prepare + Activate
  BO->>BO: fieldValidation and mandatoryFields
  alt calendar or text empty
    BO-->>UI: error 002 or 007, record stays a draft
  else checks passed
    BO->>NR: interval = number of days with the same hours, counted from Monday
    NR-->>BO: next number, e.g. 50181
    BO-->>UI: record active, Opening Hours Set filled
  end
```

</details>

### 7.2 Change a set

1. On the detail page the user presses **Edit**; a draft opens. (Authorization needed for the Edit button: finding F1.)
2. Calendar, text and hours are changed; the rules are the same as in 7.1.
3. On Save the checks run again. The set number is **reassigned** in one case: after the change, the "number of days with the same hours from Monday" no longer matches the number's first digit (lines 362–399). So when the hour pattern changes, the set number can change too.
4. Every station using the set sees the new hours, because the assignment points to the set. *Inferred: the assignment table only stores the set key (`/ico/rnm_locscp-scp_uuid`).*

### 7.3 Enter hours in bulk (Bulk Edit)

1. Enabled only **in draft mode** (after Edit or Create) and **when a calendar is set** (lines 299–301).
2. When the dialog opens, defaults are proposed: From `09:00`, To `23:59:59`. Days that are working days in the calendar are ticked (`GetDefaultsForEditForTime`, lines 771–802).
3. The user chooses days (`wd1`–`wd8`) and times and confirms.
4. The system:
   - writes these times to days that are ticked **and** are working days in the calendar,
   - resets non-working days to `00:00`,
   - handles "Vacation" according to the calendar's **holiday setting** (lines 582–666).
5. All hour fields on the screen are reloaded (side effect).

![Bulk Edit – sequence](diagrams/sequence-bulkedit.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
sequenceDiagram
  actor U as User
  participant UI as Fiori elements screen
  participant BO as RAP business object
  participant FC as I_FactoryCalendarBasic
  U->>UI: Edit, then Bulk Edit
  UI->>BO: GetDefaultsForEditForTime
  BO->>FC: read working days of the calendar
  BO-->>UI: default 09:00 - 23:59:59, working days ticked
  U->>UI: choose days and hours, OK
  UI->>BO: bulkEditForTime wd1..wd8, wdfrom, wdto
  BO->>FC: read working days again
  BO->>BO: write hours to ticked working days, reset non-working days
  BO-->>UI: side effect - 16 hour fields reload
  U->>UI: Save
```

</details>

### 7.4 Copy a set

1. The user selects one row on the list and presses **Copy**.
2. The system creates a new draft. Copied: calendar, all 16 hour fields, texts in all languages. The **set number is not copied**; it is assigned again on Save (lines 676–770).
3. If the source set has no text, warning 006 "No opening hours text found" appears and no copy is created.

### 7.5 Delete a set

1. **Delete** is enabled only if **no station** uses the set (lines 226–234).
2. To delete a set that is assigned, the assignments must first be removed in Location Management.

### 7.6 See the stations using a set

The "Assigned Service Stations" section on the detail page lists the stations. The **Location** field is a link (`DataFieldWithIntentBasedNavigation`) that opens the location app. The target app is defined in the launchpad configuration; which app it is is **unknown**.

---

## 8. Buttons and actions

| Button | Location | Technical operation | Values sent | Enabled when | Source |
|---|---|---|---|---|---|
| **Create** | List | `create` + draft | – | Authorization `ACTVT 01` | BDEF, BP line 669 |
| **Copy** | List (row selected) | factory action `copy` | selected set | Authorization `ACTVT 02` (see F2) | `UI.LineItem` DataFieldForAction, BP 674 |
| **Delete** | List and detail | `delete` | selected set | No station assigned and authorization `ACTVT 06` | BP 226–234, 670 |
| **Edit** | Detail | draft action `Edit` | – | Feature control: `ACTVT 06`; global authorization: `ACTVT 02` (see F1) | BP 303, 672 |
| **Bulk Edit** | Detail, "Opening Hour Configuration" section | action `bulkEditForTime` (+ function `GetDefaultsForEditForTime`) | `wd1`…`wd8` (days), `wdfrom`, `wdto` | In draft mode, calendar set and authorization `ACTVT 02` | `UI.Identification`, BP 299–301 |
| **Save / Create** | Detail (draft) | `Prepare` + `Activate` | – | In draft mode | BDEF |
| **Discard Draft** | Detail (draft) | `Discard` | – | In draft mode | BDEF |
| **Location** link | Detail, station list | Cross-app navigation (intent navigation) | Location | Always | `$metadata` |

The standard Fiori elements buttons (Create, Edit, Delete, Save, Discard) are generated from the backend definition; the user interface has no code for them.

![Actions and their conditions](diagrams/actions.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart TD
  subgraph List
    c1["Create"] --> a1{"Global authorization /ICO/RNOH ACTVT 01?"}
    a1 -- no --> x1["Button hidden or error"]
    a1 -- yes --> d1["New draft opens"]
    cp["Copy"] --> a2{"ACTVT 02?"}
    a2 -- yes --> d2["Hours and texts copied to a new draft<br/>set number not copied"]
    a2 -- no --> x2["Blocked"]
    del["Delete"] --> l1{"Set assigned to a location?"}
    l1 -- yes --> x3["Delete disabled"]
    l1 -- no --> a3{"ACTVT 06?"}
    a3 -- yes --> ok3["Deleted"]
    a3 -- no --> x4["Blocked"]
  end
  subgraph Detail
    ed["Edit"] --> a4{"ACTVT 06 and ACTVT 02?<br/>see finding F1"}
    a4 -- yes --> d4["Draft opens"]
    a4 -- no --> x5["Edit disabled"]
    be["Bulk Edit"] --> b1{"In draft mode, calendar filled, ACTVT 02?"}
    b1 -- yes --> d5["Bulk Edit dialog"]
    b1 -- no --> x6["Button disabled"]
    sv["Save"] --> v1{"Calendar and text filled?"}
    v1 -- no --> e1["Error message, stays a draft"]
    v1 -- yes --> s1["Active record + set number"]
  end
```

</details>

---

## 9. Business rules and checks

| ID | Rule | When | Where | What the user sees | Source | Status |
|---|---|---|---|---|---|---|
| BR-01 | Factory calendar is mandatory | Save | Backend (`fieldValidation`) | Error 002 "Factory calendar cannot be empty", field highlighted | BP 444–484, BDEF `field ( mandatory )` | Confirmed |
| BR-02 | Set text is mandatory | Create, text change, Save | Backend (projection `mandatory : create`, projection `augment`, text node `mandatoryFields`) | Error 007 "Opening hours text cannot be empty", text field highlighted | Projection BDEF, projection class `augment`, BP 23–78 | Confirmed |
| BR-03 | Hour fields are locked while the calendar is empty | On screen load | Backend feature control | Fields greyed out | BP 243–298 | Confirmed |
| BR-04 | Hours can only be entered for days that are working days in the calendar | On screen load | Backend feature control | Non-working days greyed out | BP 243–298 | Confirmed |
| BR-05 | When the calendar changes, hours of non-working days are reset | Calendar change | Backend determination | Hours become `00:00` | BP 485–580 | Confirmed |
| BR-06 | A set assigned to a station cannot be deleted | On screen load | Backend feature control | Delete disabled | BP 226–234 | Confirmed |
| BR-07 | Bulk Edit only in draft mode and with a calendar | On screen load | Backend feature control | Button disabled | BP 299–301 | Confirmed |
| BR-08 | The set number is assigned by the system and cannot be changed | Save | Backend determination | Field read-only | BDEF `readonly`, BP 313–410 | Confirmed |
| BR-09 | If no number can be drawn, the record is still saved with a warning | Save | Backend | Warning 001 "Opening hours set number generator is not working" | BP 349–351 | Confirmed |
| BR-10 | The text language cannot be changed afterwards | Edit | BDEF `readonly : update` | Field read-only | BDEF text node | Confirmed |
| – | **Is the opening time before the closing time?** | – | – | **Not checked** | `fieldValidation` only checks the calendar | Confirmed (absence) |
| – | **A second set with identical hours** | – | – | **Not prevented.** Message 004 "This record already exist" exists but is not used | No call of `bl_oh_create_duplicate` | Confirmed (absence) |

All checks run **in the backend**. The user interface has no check code of its own; mandatory markers and disabled fields come from the backend.

---

## 10. Values the system calculates

### 10.1 Opening Hours Set number

**When:** On Save (determination `detSalesSetId`, on create and update). If the number is empty, a new number is assigned. If it is filled but the hour pattern no longer matches the first digit, a new number is assigned as well.

**How** (BP lines 313–443):
1. The days are lined up: Monday, Tuesday, …, Sunday, Vacation (8 days).
2. Starting from Monday, the system counts the consecutive days that have **the same From and To time** as Monday. It stops at the first day that differs. The result is between 1 and 8.
3. This count is the **interval number** in number range `/ICO/RNOH`:

| Interval | Number block | Meaning |
|---|---|---|
| 1 | 10000–19999 | Only Monday is unique (Tuesday differs) |
| 2 | 20000–29999 | Monday–Tuesday identical |
| 5 | 50000–59999 | Monday–Friday identical (typical weekday pattern) |
| 7 | 70000–79999 | Whole week identical, Vacation different |
| 8 | 80000–89999 | All 8 days identical |

4. The next number is drawn and leading zeros are removed.

**Examples (real records in client 200):**

| Set | Hours (summary) | Why this first digit |
|---|---|---|
| `50180` | Mon–Fri 06:00–22:00, Sat–Sun closed, Vacation 06:00–22:00 | First 5 days identical |
| `80130` | All 8 days 00:00–00:00 | All 8 days identical |
| `20000` | Mon–Tue 00:30–00:00, rest 00:00 | First 2 days identical |

> Number range intervals are client-specific. The table above was read in client 100. Client 200 was not checked; its records follow the same pattern.

### 10.2 Description (generated text)

**When:** Calculated on every read, never stored (virtual element, class `/ICO/RN_CL_OH_GENERATED_TEXT`, helper `/ICO/RN_CL_OPENINGHOURS_HELPER`).

**How:**
1. The 8 days are processed in order. **Consecutive days with identical hours** form a group.
2. Each group is written as `<first day>-<last day> <From>-<To>` (a one-day group shows only that day). Groups are separated by commas.
3. Day abbreviations come from table `/ico/rn_wdnr` in the user's language, falling back to English if missing. Current entries: English `MO TU WE TH FR SA SU VA`, German `MO TU MI TH FR SA SU FE`. **There are no Turkish entries**, so Turkish users see English abbreviations.
4. The time separator (`:`) and range separator (`-`) can be changed in customizing view `/ICO/RNR_OpeningHoursDeviator`. It is currently empty, so the defaults apply.

**Example:** `MO-FR 06:00-22:00, SA-SU 00:00-00:00, VA 06:00-22:00`

### 10.3 Assigned Service Stations (count)

View `/ICO/RNR_LocOpenHoursGrpCount` counts the rows per set in assignment table `/ico/rnm_locscp` (`count(*)`, `group by OpeningHours`).

---

## 11. Authorization

**Authorization object:** `/ICO/RNOH`, field `ACTVT` (BP lines 82–153).

| Operation | Activity checked in code | Expected activity | Note |
|---|---|---|---|
| Create | 01 | 01 | ✓ |
| Update (changing fields) | **01** | 02 | Finding F2 |
| Delete | 06 | 06 | ✓ |
| Edit (global authorization) | 02 | 02 | ✓ |
| Edit (button enabled?) | **06** | 02 | Finding F1 |
| Bulk Edit | 02 | 02 | ✓ |
| Copy | 02 | 01 (creates a new record) | Finding F2 |

- The checks are **global**: per user, not per record. The instance authorization method (`get_instance_authorizations`, BP lines 309–312) is empty.
- **Read restrictions:** the CDS views have `@AccessControl.authorizationCheck: #MANDATORY` and access control objects exist (`/ICO/RNACC_OH_OPENINGHOURSTP`, `/ICO/RNACR_OPENINGHOURS`, etc.). Their content could not be read in this analysis (**unknown**).

---

## 12. Data model and data origin

![Entities](diagrams/entities.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
erDiagram
  OPENING_HOURS ||--o{ OPENING_HOURS_TEXT : "_OpeningHoursText"
  OPENING_HOURS ||--o{ LOCATION_ASSIGNMENT : "_OpeningHoursLocation"
  FACTORY_CALENDAR ||--o{ OPENING_HOURS : "FactoryCalendar"
  OPENING_HOURS {
    uuid OpeningHours PK
    string SalesSet
    string FactoryCalendar
    time WorkDay1BeginOfService
    time WorkDay1EndOfService
    time WorkDay8BeginOfService
    time WorkDay8EndOfService
    int LocationCount
    string GeneratedDescription
  }
  OPENING_HOURS_TEXT {
    uuid OpeningHours PK
    string Language PK
    string Description
  }
  LOCATION_ASSIGNMENT {
    uuid OpeningHours PK
    string Location PK
    string LocationName
  }
  FACTORY_CALENDAR {
    string FactoryCalendar PK
    string FactoryCalendarName
  }
```

</details>

### 12.1 Tables

| Table | Content | This app | Note |
|---|---|---|---|
| `/ico/rnm_scp` | Set: calendar, set number, 16 hour fields, admin fields | **Reads and writes** | Extensible with custom fields (suffix `OHF`, see `OpeningHours-Extensibility.md`) |
| `/ico/rnm_scpd` | Draft copy of the set | Writes | In draft mode |
| `/ico/rnm_scpt` | Set texts (per language) | Reads and writes | |
| `/ico/rnm_scptd` | Draft copy of the texts | Writes | |
| `/ico/rnm_locscp` | Station ↔ set assignment | **Reads only** | Written by Location Management |
| `/ico/rn_wdnr` | Day abbreviations (per language) | Reads | Customizing |

### 12.2 Data flow

![Data flow](diagrams/dataflow.svg)

<details><summary>Diagram source (Mermaid)</summary>

```mermaid
flowchart LR
  subgraph Tables
    scp[("/ico/rnm_scp")]
    scpt[("/ico/rnm_scpt")]
    locscp[("/ico/rnm_locscp")]
    fcal[("SAP factory calendar")]
  end
  subgraph CDS
    r["/ICO/RNR_OpeningHours"]
    tp["/ICO/RNR_OpeningHoursTP"]
    c["/ICO/RNC_OH_OpeningHoursTP"]
    cnt["/ICO/RNR_LocOpenHoursGrpCount"]
    cl["/ICO/RNC_OH_OpeningHoursLoc"]
  end
  subgraph Screen
    f1["Opening Hours Set"]
    f2["Description"]
    f3["Opening Hours Text"]
    f4["Factory Calender"]
    f5["Monday From ... Vacation To"]
    f6["Assigned Service Stations count"]
    f7["Assigned Service Stations list"]
  end
  scp --> r --> tp --> c
  scpt --> tp
  fcal --> c
  locscp --> cnt --> tp
  locscp --> cl
  c -->|"SalesSet"| f1
  c -->|"GeneratedDescription, calculated in ABAP"| f2
  c -->|"TextOpeningHours"| f3
  c -->|"FactoryCalendar + name"| f4
  c -->|"WorkDay1..8 Begin/End"| f5
  c -->|"LocationCount"| f6
  cl -->|"Location, LocationName"| f7
```

</details>

### 12.3 How a new set and a new assignment come into existence

- **Set:** In this app, with **Create** or **Copy** (section 7). No other write path (interface, job, data migration) was found in this analysis.
- **Station assignment:** Not in this app. Table `/ico/rnm_locscp` is written by the business object of the Location Management app (`/ICO/RNR_LocOpeningHoursTP` / `/ICO/RNC_LM_LocOpeningHoursTP`, packages `/ICO/RN_NG_RAP_LOC_*`). The assignment table also has a line of business (`line_of_business`) and an operation time type (`scp_type`); their meaning is outside the scope of this analysis.

---

## 13. Messages

Message class `/ICO/RN_NG_OP_HO_MSG`, exception class `/ICO/CX_OPENING_HOURS`:

| No. | Text | Type | Used where |
|---|---|---|---|
| 001 | Opening hours set number generator is not working | Warning | Set number could not be drawn (BR-09) |
| 002 | Factory calendar cannot be empty | Error | Calendar empty (BR-01) |
| 003 | You don't have authorization | – | Not used in code |
| 004 | This record already exist | – | Defined, not used |
| 005 | Opening Hours Set cannot be empty | – | Defined, not used |
| 006 | No opening hours text found | Warning | Copy, source set has no text |
| 007 | Opening hours text cannot be empty | Error | Text empty (BR-02): BP line 73 and projection `augment` |

Messages 003, 004 and 005 are not used in either behavior class. *Confirmed: by searching for `/ico/cx_opening_hours=>` references.*

---

## 14. Dependencies and configuration

| Dependency | Purpose | Where configured |
|---|---|---|
| SAP factory calendar (`I_FactoryCalendarBasic`) | Which days are working days; holiday setting | Standard SAP calendar settings (SCAL) |
| Number range `/ICO/RNOH`, intervals 1–8 | Set number | SNRO. **Must exist in every client**; otherwise warning 001 appears and the number stays empty. |
| `/ico/rn_wdnr` | Day abbreviations in the description | Customizing table. Add rows for new languages (e.g. Turkish). |
| `/ICO/RNR_OpeningHoursDeviator` | Separators in the description | Customizing, currently empty |
| Location Management app | Station assignment | Separate app |
| Custom field extensibility | Customer-specific fields | Business context `/ICO/RN_NG_OPENINGHOURS`, suffix `OHF` |

---

## 15. Technical object list

| Type | Object | Package |
|---|---|---|
| BSP (UI5 app) | `DS_OPENINGHOUR1` | – |
| Service binding / definition | `/ICO/RNUI_OH_OPENINGHOURSV4` / `/ICO/RNUI_OH_OPENINGHOURS` | `/ICO/RN_NG_RAP_OPH_UI_OH` |
| Projection view + BDEF + metadata ext. | `/ICO/RNC_OH_OPENINGHOURSTP` | `/ICO/RN_NG_RAP_OPH_UI_OH` |
| Projection text view | `/ICO/RNC_OH_OPENINGHOURSTEXTTP` | `/ICO/RN_NG_RAP_OPH_UI_OH` |
| Station list view + metadata ext. | `/ICO/RNC_OH_OPENINGHOURSLOC` | `/ICO/RN_NG_RAP_OPH_UI_OH` |
| Projection behavior class | `/ICO/CL_RNC_OH_OPENINGHOURS_BP` | `/ICO/RN_NG_RAP_OPH_UI_OH` |
| Business object (TP view + BDEF) | `/ICO/RNR_OPENINGHOURSTP` | `/ICO/RN_NG_RAP_OPH_RES` |
| Text TP view | `/ICO/RNR_OPENINGHOURSTEXTTP` | `/ICO/RN_NG_RAP_OPH_RES` |
| Basic views | `/ICO/RNR_OPENINGHOURS`, `/ICO/RNR_OPENINGHOURSTEXT` | `/ICO/RN_NG_RAP_OPH_RES` |
| Extension view | `/ICO/RNE_OPENINGHOURS` | `/ICO/RN_NG_RAP_OPH_RES` |
| Behavior class | `/ICO/CL_RNR_OPENINGHOURSBP` | `/ICO/RN_NG_RAP_OPH_RES` |
| Bulk Edit parameter | `/ICO/RND_OPENINGHOURSBULK` (abstract entity) | `/ICO/RN_NG_RAP_OPH_IF` |
| Description calculation | `/ICO/RN_CL_OH_GENERATED_TEXT`, `/ICO/RN_CL_OPENINGHOURS_HELPER` | `/ICO/RN_NG_MODEL_OPH` |
| Station count / assignment | `/ICO/RNR_LOCOPENHOURSGRPCOUNT`, `/ICO/RNR_LOCOPENINGHOURSGROUP`, `/ICO/RNR_LOCOPENINGHOURS` | `/ICO/RN_NG_RAP_LOC_RES` |
| Separator customizing | `/ICO/RNR_OPENINGHOURSDEVIATOR` | `/ICO/RN_NG_RAP_OPH_RES` |
| Access control | `/ICO/RNACC_OH_OPENINGHOURSTP`, `/ICO/RNACC_OH_OPENINGHOURSLOC`, `/ICO/RNACR_OPENINGHOURS*` | respective packages |
| Messages / exception | `/ICO/RN_NG_OP_HO_MSG`, `/ICO/CX_OPENING_HOURS` | – |
| Number range object | `/ICO/RNOH` | – |
| Authorization object | `/ICO/RNOH` | – |
| Tables | `/ICO/RNM_SCP`, `/ICO/RNM_SCPD`, `/ICO/RNM_SCPT`, `/ICO/RNM_SCPTD` | – |

---

## 16. Findings and risks

All inferred from the code; not tested in the system.

| ID | Finding | Impact | Source | Recommendation |
|---|---|---|---|---|
| **F1** | Whether the **Edit** button is enabled depends on the **delete** authorization (`ACTVT 06`) | A user with change but no delete authorization does not get Edit. Conversely, a user with only delete authorization sees the button but then fails the global check (`ACTVT 02`). | BP line 303 | Use `is_update_allowed( )` |
| **F2** | The global authorization checks **create** (`ACTVT 01`) for **Update**, and `ACTVT 02` for **Copy** | Authorization roles behave differently than expected | BP lines 671, 674 | Update → 02, Copy → 01 |
| **F3** | **Vacation** hours (day 8) are missing from feature control and from the reset on calendar change, while Bulk Edit handles this day according to the calendar's holiday setting | Vacation fields are always enabled, independent of the calendar. Bulk Edit and manual entry can give different results. | BP 243–298 and 505–546 (no day 8), 626/650 (day 8 in Bulk Edit) | Clarify the intent, then make it consistent |
| **F4** | No From < To check | Overnight or wrong values such as 22:00–06:00 are accepted | BP 444–484 | Decide with the business: are overnight shifts supported? |
| **F5** | Several sets with identical hours can be created; message 004 exists but is not used | Duplicate sets | `/ICO/CX_OPENING_HOURS`, BP | Add a validation if duplicates are unwanted |
| **F6** | If no number can be drawn, the record is saved **without a number** (warning only) | Sets with an empty number | BP 349–351 | Consider raising it to an error |
| **F7** | Label typo "Factory **Calender**" (and `FactoryCalenderText`) | Cosmetic | `$metadata`, C view | Correct to "Calendar" |
| **F8** | The determination for calendar changes flags calendar, set number and Vacation in `%control` but assigns no values. These lines have no effect, because `MODIFY … UPDATE FIELDS ( … )` updates only days 1–7. | No effect today. If someone later replaces `UPDATE FIELDS` with `FROM`, calendar, set number and Vacation would be **cleared**. | BP 548–576 | Remove the dead `%control` lines |
| **F9** | No Turkish day abbreviations | Turkish users see the description with English abbreviations | `/ico/rn_wdnr` | Add rows for language `T` if needed |

---

## 17. Open questions

1. Content of the access control (DCL) objects: which user may see which sets? (Unknown)
2. The metadata extension (DDLX) could not be read. The screen layout was derived from the live `$metadata`; field order and hidden fields may be defined there.
3. Which app does the "Location" link open in the launchpad?
4. Is the set number (`SalesSet`) passed to other systems or reports (e.g. POS, interfaces)? Is the meaning of the first digit used outside this app? (Unknown)
5. Does `00:00–00:00` officially mean "closed", or is "open 24 hours" entered the same way? (Business)
6. Which days exactly does the Vacation day cover: public holidays from the calendar, or separately defined special days? (Business)
7. Does number range `/ICO/RNOH` exist in client 200 and in the other systems?

---

## 18. Sources and method

All access was **read-only**; nothing was changed in SAP.

| Source | How | Used for |
|---|---|---|
| UI5 app files (`manifest.json`, `Component.ts`, `annotations/annotation.xml`, `i18n`) | BTP destination `OIDCLNT200` (Cloud Connector), ADT file store, skill `application-analyzer` / `fetch_bsp.py` | Screen structure, service URL, navigation |
| Live `$metadata` and sample records | OData GET, client 200, `run-api-test` runner (`--read-only`) | Screen fields, labels, buttons, examples, record count |
| Backend code (BDEF, CDS, ABAP classes) | OID MCP read tools (code is client-independent) | Rules, checks, actions, authorization |
| Message texts, number range intervals, day abbreviations | Table reads (T100, NRIV, `/ico/rn_wdnr`), client 100 | Sections 10 and 13 |
| `OpeningHours-Extensibility.md` | This repository | Custom field extensibility |

**Line numbers:** "BP line N" refers to the local implementations include (CCIMP) of class `/ICO/CL_RNR_OPENINGHOURSBP`.

**Diagrams:** sources in `diagrams/*.mmd`, rendered images in `diagrams/*.svg` (Mermaid CLI 11.4.2, mermaid 11.17.2, rendered 10 Dec 2026). If you change a `.mmd` file, render the `.svg` again.
