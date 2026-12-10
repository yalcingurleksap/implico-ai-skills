# Mermaid templates and pitfalls

Each diagram goes to `diagrams/<name>.mmd` (raw Mermaid, no ``` fences) and is embedded in README.md as a ```mermaid block with the same content.

## Pitfalls (check every diagram)
- Quote labels that contain `( ) [ ] { } / : ; , # & < > "` or start with a slash: `A["/sap/opu/odata/sap/ZSRV/"]`. Inside quotes use `#quot;` for `"`.
- Node ids: letters, digits, `_` only. Never use `end`, `graph`, `subgraph`, `class`, `style`, `click` as ids (`end` in lower case breaks flowcharts).
- Edge labels: `A -->|label| B`; quote them if they contain special characters: `A -->|"POST /Orders"| B`.
- sequenceDiagram: participant aliases without spaces (`participant C as Main controller`); no `;` inside message text; `alt`/`else`/`end` must balance; `Note over A,B: text`.
- erDiagram: entity names without `/` or `.`; attributes `type name` with types as simple words (`string`, `decimal`, `date`); relationship labels quoted: `ORDER ||--o{ ITEM : "has"`.
- stateDiagram/flowchart: one statement per line, no trailing `;` needed.
- Keep diagrams to about 30 nodes; split by use case instead.
- Mark unknown parts visibly: dashed edge `-.->` and label `Unknown` / node text `"? (not in source)"`.

## Validation and rendering (scripts/diagrams.py)
- `diagrams.py check --tools <dir> <diagrams dir or files>` – syntax check with mermaid.parse, no browser. Run it after every edit of a `.mmd`.
- `diagrams.py setup --tools <dir>` – once per session, **after asking the user**: installs mermaid-cli 11.4.2 + jsdom into `<dir>/npm`; if Chrome cannot start (typical in SAP BAS: `libnss3.so`, `libX11.so.6` … missing, no fonts, no root) it downloads the Debian packages with apt in user mode (`Dir::State`/`Dir::Cache` inside `<dir>`), unpacks them with `dpkg-deb -x` and writes a `fonts.conf` (DejaVu, Liberation). Nothing outside `<dir>` changes; Chrome itself comes from `~/.cache/puppeteer`.
- `diagrams.py render --tools <dir> <diagrams dir>` – every `.mmd` → `.svg` (white background, skips up-to-date files, `--force` to redo). Sequence and ER diagrams fail with "svg element not in render tree" when fonts are missing – run setup.
- `diagrams.py build README.src.md` – `{{img:name|Title}}` → `![Title](diagrams/name.svg)` + the Mermaid source folded in `<details>`. Many Markdown viewers (e.g. the SAP BAS preview) do not draw ```mermaid blocks, so the image must come first.
- To check the look, render one diagram to PNG (`mmdc … -o x.png -w 1400`) and view it.

## architecture.mmd
```
flowchart LR
  user([Business user]) --> flp["Fiori launchpad<br/>SalesOrder-display"]
  flp --> app["UI5 app z.salesorder<br/>BSP ZSO_DISPLAY"]
  app -->|"OData V2 read"| srv["/sap/opu/odata/sap/ZSO_SRV/"]
  srv -.->|Unknown| be["Backend (not in source)"]
  app -->|"GET JSON"| ext["https://api.example.com"]
```

## navigation.mmd
```
flowchart TD
  start((Start)) --> list["Route list<br/>pattern: ''"]
  list -->|"press row: navTo object"| obj["Route object<br/>pattern: Orders/{id}"]
  obj -->|"nav back"| list
```

## sequence-<usecase>.mmd
```
sequenceDiagram
  actor U as User
  participant V as Worklist view
  participant C as Worklist controller
  participant M as ODataModel V2
  participant S as ZSO_SRV
  U->>V: Search "1000"
  V->>C: onSearch
  C->>M: list binding filter OrderID eq 1000
  M->>S: GET /Orders?$filter=...
  alt success
    S-->>M: 200 entries
    M-->>V: table updated
  else error
    S-->>M: 4xx/5xx
    C-->>U: MessageBox.error
  end
```

## dataflow.mmd
```
flowchart LR
  subgraph Backend
    t1["Table ? (Unknown)"]
  end
  subgraph Service["ZSO_SRV"]
    es1["Orders"]
  end
  subgraph UI
    col1["Column Order ID"]
  end
  t1 -.-> es1
  es1 -->|"OrderID"| col1
```

## actions.mmd
```
flowchart TD
  b1["Button Delete"] --> v1{"Row selected?"}
  v1 -- no --> e1["Button disabled"]
  v1 -- yes --> c1{"MessageBox.confirm OK?"}
  c1 -- no --> x1["Nothing"]
  c1 -- yes --> s1["DELETE /Orders('id')"]
  s1 --> ok["MessageToast deleted + refresh"]
  s1 --> er["MessageBox.error"]
```

## entities.mmd (only with $metadata / annotations in the source)
```
erDiagram
  Order ||--o{ OrderItem : "to_Items"
  Order {
    string OrderID PK
    date CreatedAt
  }
  OrderItem {
    string OrderID PK
    string ItemNo PK
    decimal Quantity
  }
```
