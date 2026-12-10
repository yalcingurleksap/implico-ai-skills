# Application Analyzer - checklist

Use with SKILL.md. Each section lists what to extract and the patterns to search. All search hits are candidates: open the file and confirm before reporting. Exclude `node_modules/`, `dist/`, `.git/`, `build/`, `coverage/`, `.cache/`, `resources/` copies of UI5, `*-preload.js`, `Component-preload.js` (generated bundles; use only if no other source exists, and say so).

Files stored on one line (minified manifest from a preload bundle; inventory `single_line_file: true`): cite `file` + JSON path, e.g. `manifest.json sap.ui5.routing.targets.ProductsList` (prefer the ADT download from `fetch_bsp.py`, which keeps the original formatting).

Deployed BSP downloads usually contain minified `X.js` plus readable `X-dbg.js`: read and cite the `-dbg` file (the script does this and lists the skipped twins). If only minified files exist, cite `file:line:col` and say the source is minified.

## 1. Inventory and app type

| Evidence | Type |
|---|---|
| `manifest.json` + `sap.ui5.dependencies.libs` has `sap.fe.templates` / `sap.fe.core`, routing targets with `"type": "Component"` and `"name": "sap.fe.templates.*"` | Fiori elements V4 |
| `sap.ui.generic.app` section, or libs `sap.suite.ui.generic.template` | Fiori elements V2 |
| `sap.ovp` section | Overview page (FE V2/V4 by libs) |
| `manifest.json` without the above, views in `view/` / `webapp/view` | UI5 freestyle |
| No `manifest.json`; metadata in `Component.js` (`metadata: { routing, config }`, `createMetaData(`) and/or `Configuration.js` (`sap.ca.scfld.md.ConfigurationBase`, `serviceList[].serviceUrl`, `masterCollection`, `detailPageRoutes`) | UI5 freestyle, legacy (pre-1.30 / scaffolding). Take identity, services and routes from these files; the launchpad intent is then not in the source (Unknown, it lives in the catalog). `sap.ca.scfld` adds implicit `master`/`detail` routes and base-class handlers (`_handleSelect`, `_handleItemPress`, header/footer buttons via `getHeaderFooterOptions`): report them as **Inferred (framework default, not in source)**. `mockedDataSource` + `model/*.json` = mock data |
| `*.htm` / `*.bsp` with `<% ... %>` or `<htmlb:` / `<bsp:` tags, `OnInitialization`, `OnInputProcessing`, `OnLayout`, `OnRequest`, `OnCreate`, `OnManipulation`, `CL_BSP_CONTROLLER2`, `*.do` controllers | Classic BSP |
| abapGit export: `*.wapa.xml` (BSP app), page source in `*.wapa.<page>` files, event handlers/page attributes inside the XML | Classic BSP or UI5 BSP (decide by content) |
| Both a UI5 `manifest.json` and BSP pages | Mixed: ask the user which part is in scope, or report both |

Note also: `ui5.yaml`/`ui5-deploy.yaml` (deploy target BSP name, package, transport - redact the transport if the user wants), `package.json` (tooling, scripts), `xs-app.json`, `.abapgit.xml`.

## 2. Identity (manifest.json)
- `sap.app`: `id`, `type` (application/component/library), `title`, `description` (resolve `{{key}}` from `i18n/i18n.properties`), `applicationVersion.version`, `ach`, `sourceTemplate.id` (generator, e.g. `@sap/generator-fiori:lrop`), `crossNavigation.inbounds` (`semanticObject`, `action`, `signature.parameters`), `crossNavigation.outbounds`.
- `sap.ui`: `technology`, `deviceTypes`, `fullWidth`.
- `sap.ui5`: `dependencies.minUI5Version`, `dependencies.libs`, `dependencies.components`, `rootView`, `contentDensities`, `extends` (component extension: `extensions.sap.ui.viewExtensions`, `controllerExtensions`, `viewReplacements`).
- `sap.fiori`: `registrationIds` (Fiori ID, e.g. F1234), `archeType`.
- `sap.platform.abap.uri` (BSP path, e.g. `/sap/bc/ui5_ui5/sap/<bsp>`), `sap.cloud`.
- Classic BSP: application name (folder or `.wapa.xml`), start page (default page / `default.htm`), page list with type (page with flow logic, view, page fragment, controller).

## 3. Services and data sources
manifest:
- `sap.app.dataSources.<name>`: `uri`, `type` (`OData` default, `JSON`, `ODataAnnotation`, `XML`), `settings.odataVersion` (default `2.0`), `settings.localUri`, `settings.annotations`.
- `sap.ui5.models.<name>` (empty name = default model): `dataSource`, `type` (`sap.ui.model.odata.v2.ODataModel`, `...v4.ODataModel`, `sap.ui.model.json.JSONModel`, `sap.ui.model.resource.ResourceModel`), `settings` (`defaultBindingMode`, `defaultCountMode`, `operationMode`, `autoExpandSelect`, `groupId`, `synchronizationMode`, `useBatch`, `refreshAfterChange`), `preload`.

Code patterns (JS/TS):
| Pattern | Meaning |
|---|---|
| `new ODataModel(`, `sap/ui/model/odata/v2/ODataModel`, `sap/ui/model/odata/v4/ODataModel`, `sap.ui.model.odata.ODataModel` | model created in code (find the URI) |
| `.read(` on a V2 model | V2 read (entity set path in the first argument) |
| `.create(`, `.update(`, `.remove(`, `.createEntry(`, `.submitChanges(`, `.setProperty(` + `submitChanges` | V2 write |
| `.callFunction(` | V2 function import (check `method: "POST"` = action-like) |
| `.bindList(`, `.bindContext(`, `.requestObject(`, `.requestContexts(` | V4 read |
| `.bindContext("/Action(...)")` / `.bindContext("Namespace.Action(...)")` + `.execute(` / `.invoke(` | V4 bound/unbound action or function |
| `.create(` on a V4 list binding, `.delete(`, `.setProperty(` on V4 context, `.submitBatch(` | V4 write |
| `editFlow.invokeAction(`, `extensionAPI.invokeActions(`, `extensionAPI.getTransactionController()` | FE action / transaction calls |
| `$.ajax(`, `jQuery.ajax(`, `$.get(`, `$.post(`, `fetch(`, `new XMLHttpRequest`, `.loadData(` on JSONModel | REST / ICF / static JSON |
| `/sap/opu/odata/`, `/sap/opu/odata4/`, `/sap/bc/`, `/sap/public/`, `http://`, `https://` | hard-coded URIs (ICF services, external APIs) |
| `sap.ushell.Container.getService(`, `getServiceAsync(` - `CrossApplicationNavigation`, `Navigation`, `UserInfo`, `Personalization` | launchpad services |

Classic BSP / ABAP patterns:
`CALL FUNCTION '...'` (add `DESTINATION` = RFC to another system), `SELECT ... FROM`, `INSERT|MODIFY|UPDATE|DELETE <table>`, `cl_http_client=>create*`, `cl_rest_*`, `NEW zcl_...( )`, `=>` and `->` method calls, `navigation->goto_page( )`, `navigation->next_page( )`, `navigation->set_parameter( )`, `call_controller`, `create_controller`, `call_view`, `create_view`, `runtime->server->request->get_form_field( )`, `cl_bsp_*`, `<form action=`, `<a href=`, `onclick=`, `htmlb:button onClick=`, `<htmlb:inputField ... >`, `messages->add_message( )`.

Per service in the report: name, protocol + version, URI, operations (read entity sets, write ops, actions/functions), used in (`file:line` list).

## 4. Structure and navigation
- UI5 routing: `sap.ui5.routing.config` (`routerClass`, `viewPath`, `controlId`, `async`), `routes[]` (`name`, `pattern`, `target`), `targets{}` (`viewName`/`name`, `viewLevel`, `type`, `id`, for FE V4 `options.settings.contextPath`/`entitySet`/`navigation`/`controlConfiguration`/`content`). Code navigation: `getRouter().navTo(`, `.display(`, `attachPatternMatched`, `CrossApplicationNavigation.toExternal`, `hrefForExternal`, `sap.m.URLHelper`.
- Views `*.view.xml` / `*.view.js`, fragments `*.fragment.xml` (who opens them: `Fragment.load`, `loadFragment`, `sap.ui.xmlfragment`), controllers `*.controller.js` (`BaseController` inheritance).
- FE V2: `sap.ui.generic.app.pages` tree (ListReport > ObjectPage > sub object pages), `component.settings`, `extends.extensions.sap.ui.controllerExtensions` (`sap.suite.ui.generic.template.ListReport.view.ListReport`), `Actions` in extension.
- FE V4: targets with `sap.fe.templates.ListReport` / `ObjectPage` / custom page; `controlConfiguration["@com.sap.vocabularies.UI.v1.LineItem"].actions`, `content.header.actions`, `content.body.sections`, `extends.extensions["sap.ui.controllerExtensions"]`, `ext/` folder.
- FE V2/V4 without custom views: the screens, fields, actions and rules come from `$metadata`/annotation files (`UI.LineItem`, `UI.FieldGroup`, `UI.Facets`, `UI.HeaderInfo`, `UI.SelectionFields`, `UI.Identification`, `DataFieldForAction`), often inline in `metadata.xml`. Use the inventory lists `metadata_entity_sets`, `metadata_operations`, `annotation_rules`. Standard FE buttons (Create, Edit, Delete, Save, Discard draft) come from the framework: list them as "framework default", with the restriction annotation that enables or hides them (`Capabilities.InsertRestrictions`, `UpdateRestrictions`, `DeleteRestrictions`, `UI.CreateHidden`, draft `Common.DraftRoot`). If the app fetches its own metadata from a mock (service worker, `localService`), say the real backend annotations may differ.
- FE V4 draft vs. non-draft: draft = `Common.DraftRoot` (root) / `Common.DraftNode` plus `IsActiveEntity`, `HasDraftEntity`, `DraftAdministrativeData` and draft actions (`draftEdit`, `draftActivate`, `draftPrepare`). `IsActiveEntity` as key without `DraftRoot` = inconsistent/partial draft model: report it as such. Framework buttons: draft = Create, Edit, Delete, Save, Discard draft (+ draft indicator); non-draft = Create, Edit, Delete, Save, Cancel. Each only when the matching `Capabilities.*Restrictions`/`UI.*Hidden` allow it.
- Classic BSP: pages and their order (start page > ... via `navigation->goto_page` / form `action` / links), layouts, event handlers per page.

## 5. Functional flow
Per route/page: what is shown (controls, tables, forms), entry parameters (route args, startup params `getComponentData().startupParameters`), triggers (press/change/submit/search/selectionChange), calls made, checks before call, success (toast/navigation/refresh) and error (MessageBox/MessageManager/valueState). Then 2-5 main use cases in business language, step by step, each step with `file:line`.

## 6. Data lineage
For each important UI element: control id/label > binding (`{path}`, `{model>path}`, `items="{/Set}"`, `bindElement`, `bindElement({path, parameters:{expand}})`, FE: `UI.LineItem`/`UI.FieldGroup`/`UI.HeaderInfo` annotation records) > entity set/property (`$metadata` in `localService/` if present) > CDS view/table only if backend source is in the folder (DDLS `select from`, `@AbapCatalog.sqlViewName`, BDEF `persistent table`, ABAP `SELECT`). Otherwise "Unknown (backend not in source)".

## 6b. Actions, validations, business rules
Actions/buttons - search: `press=`, `<Button`, `<OverflowToolbarButton`, `<MenuItem`, `<ActionListItem`, `<ToggleButton`, `<SegmentedButtonItem`, `type="Navigation"`, `detailPress=`, `itemPress=`, `<semantic:*Action`, `<f:...Action`, `submit=` (SearchField), `liveChange=`/`change=` handlers that call services; buttons created in JS (`new Button(`, `attachPress(`, scaffolding `getHeaderFooterOptions` with `oEditBtn`/`oPositiveAction`/`buttonList`/`onBtnClick`); ignore hits the script marks `commented` but mention dead code if it hints at a removed write path; manifest FE `actions` blocks (`press`, `requiresSelection`, `enabled`, `visible`), annotations `UI.DataFieldForAction`, `UI.DataFieldForIntentBasedNavigation`, `UI.Identification` with `Determining`; V2 `Common.SideEffects`; classic `htmlb:button onClick`, `<input type="submit"`, `OnInputProcessing` event ids (`event->id`, `htmlb_event->server_event`).
Columns per action: label (resolve i18n), location (page/section/toolbar), trigger (handler name `file:line`), what it calls, parameters sent, visible/enabled condition, confidence.

Visibility/enablement: `visible="{...}"`, `enabled="{...}"`, expression bindings `{= ...}`, formatter functions, view model flags (`viewModel>/busy`, `/editable`), `UI.Hidden`, `UI.OperationAvailable`, `Core.OperationAvailable`, `requiresSelection`, `UpdateRestrictions`/`InsertRestrictions`/`DeleteRestrictions` in annotations.

Client-side validation: `required="true"`, `type="sap.ui.model.type.*"` with `constraints` (`maxLength`, `minimum`, `maximum`, `search` regex, `nullable:false`), `maxLength=`, `valueState=`, `valueStateText=`, `setValueState(`, `ValidationException`, `validationError`/`parseError` handlers, `MessageManager.registerObject`, `sap.ui.getCore().getMessageManager()`, `Messaging.`, checks before calls (`if (!sValue)`, `isEmpty`), `MessageBox.confirm`/`warning` with OK/Cancel before a write.

Server-side rules (only with backend source): BDEF `validation`, `determination`, `action`, `precheck`, `authorization master/instance`, `features`, `field ( mandatory | readonly )`, `etag`, `lock`; behavior pool `FAILED`/`REPORTED`/`new_message`; ABAP `AUTHORITY-CHECK`; DCL `@MappingRole`. Without backend: report which messages the UI expects (`MessageBox.error(`, `MessageToast.show(`, `MessagePopover`, `error:` callbacks, `oError.responseText` parsing, `sap-message` header) and mark the rules Unknown.

## 6c. Table population and write path
Read-only evidence (all must hold to call it read-only, list what was checked): no V2 `create/update/remove/submitChanges/callFunction POST`, no V4 `create/delete/setProperty/execute/invoke`, no FE actions, no `$.ajax` POST/PUT/DELETE, `defaultBindingMode` OneWay or no editable fields, annotations restrict updates (if present), BDEF without `create`/`update` (if present). If some writes exist, list exactly which entity/operation.

For every read source, writers only from the folder:
- `INSERT|MODIFY|UPDATE|DELETE <table>` (also `FROM TABLE`, `MODIFY ENTITIES`), RAP behavior implementations (`lhc_*`, `lsc_*` save/`save_modified`), function modules (`*_UPDATE`, `IN UPDATE TASK`), reports, background jobs (`JOB_OPEN`/`JOB_SUBMIT`, `cl_apj_*`), interface/IDoc handlers (`IDOC_INPUT_*`, `*_INBOUND`, `*_IF`, `*_REPL`, proxies `ii_*`), CDS view definitions to trace a view back to tables.
- Customizing indicators: delivery class C, maintenance view, `SM30`, `SPRO`, `VIEWCLUSTER`, `@ObjectModel.usageType.dataClass: #CUSTOMIZING`, BC set.
- Master data indicators: `dataClass: #MASTER`, references to another app/transaction.
- Nothing found: write exactly "No write path found in the provided source" and mark Unknown. Never guess.

New record: read-only app > "This app cannot create records." Then how a record is created today per evidence (writer found) or Unknown. Change proposal (service op, validation, authorization, UI action) only if the user asks, in a separate "Proposal" section.

## Classic BSP specifics (read for every classic app)
- **Header** (abapGit `.wapa.xml`, export header, or SE80 properties): start page, application class (`APPLCLAS`), stateful flag, session management, theme, ICF path (`/sap/bc/bsp/<namespace>/<app>/`; SAP-namespace apps: path Unknown unless in source). Put these in "Application facts".
- **Page directory**: per page its type (page with flow logic, view `V`, page fragment `X`, controller `C` `*.do` with class), page attributes (auto = filled from form fields/navigation parameters), generated page classes `CL_O2*` (not source, do not analyze).
- **Where the logic is** - check all and say which exist: page event handlers (`OnCreate`, `OnRequest`, `OnInitialization`, `OnInputProcessing`, `OnManipulation`, `OnLayout`), controller methods (`DO_INIT`, `DO_REQUEST`, `DO_HANDLE_EVENT`, `DO_HANDLE_DATA`, `DO_FINISH_INPUT`, `DO_INITATTRIBUTES`), inline ABAP in `<% %>` scriptlets of the layout, application class methods.
- **Event declared but not handled**: an `onClick="x"` with no code reading `event->id`/`htmlb_event->server_event`/`cl_htmlb_manager=>get_event_ex` and no handler method = "event raised, no server handler found" (state what was searched). Never invent the effect.
- **Sub-controllers / composition**: `<bsp:call comp_id="..." url="..."/>`, `<bsp:parameter name value>` (maps to a controller/view attribute of the same name), `create_controller`/`call_view`, `controller->m_parent`; one `comp_id` = one controller instance (shared state). Show as composition edges in navigation.mmd.
- **Services in classic BSP** are rarely OData: list Open SQL reads, `CALL FUNCTION` (RFC with `DESTINATION`), class methods, `cl_http_client` calls, plus HTTP inputs the page reads (form fields `get_form_field`, URL parameters, headers, cookies) in the services table with protocol "Open SQL", "RFC", "HTTP form field", "Cookie" etc.
- **Texts**: OTR (`<%= otr(...) %>`, `otr_trim`, `cl_bsp_runtime=>get_otr_text`) and the layout language replace i18n files; OTR texts are not in the export unless provided (Unknown).
- **MIME objects** (images, CSS, JS in the MIME repository) are usually not exported: list referenced MIME paths, mark content Unknown.
- **Tag-library behaviour** counts as client-side validation/formatting: `type="date"|"BCD"|"integer"`, `required`/`invalid`, `disabled`, `xhtmlb:protectDoubleSubmit`, `maxlength`.
- **Caching/delta**: page `BROWSER_CACHE`/`SERVER_CACHE`, compression, delta handling, partial page refresh (`htmlb:content` / `xhtmlb` blocks) go to cross-cutting notes.

## Consistency checks (cheap, often revealing)
- Handlers referenced in views but defined nowhere: inventory `handlers_not_defined_in_source` (framework-inherited, or a real bug - say which).
- Fragments/dialogs never loaded, controllers/modules never required, stylesheets never included -> dead code.
- Commented-out calls (inventory `commented: true`): report under "Dead or inactive code"; they are not a write path.
- Function imports/actions in `$metadata` that the app never calls; V2 `sap:creatable/updatable/deletable="false"` and V4 `Capabilities.*Restrictions` as read-only evidence (from mock metadata: note the real service may differ).
- i18n keys used in views/controllers but missing in `i18n.properties`; mock data that does not match the metadata.
- `core:ExtensionPoint` in views (legacy extensibility) and `extends` in Component/manifest (extension apps).
- Manifest vs. metadata: every `controlConfiguration` key (`<navProp>/@UI.LineItem`), `navigation` key, `contextPath`/`entitySet` must exist in `$metadata`; annotation `Path`/`PropertyPath` targets must exist on the entity type. Missing ones = dead configuration (report with both locations).
- `supportedLocales` vs. existing `i18n_*.properties` (inventory `i18n_locale_gaps`).

## Read-only: what counts
Business-data writes (OData/RFC/SQL create, update, delete, actions with side effects) decide "read-only". User-level settings (FLP Personalization, variants, table personalization, cookies, session state) do not, but list them in the write-path section as "user settings only".
- Writes that only reach a client-side mock (service worker, MockServer, `localService`) are not backend writes: say "writes go to the mock only; real backend behaviour Unknown".
- `flexEnabled: true` = key-user adaptation (RTA) can store UI changes in the layered repository (LREP): UI configuration, not business data - mention under cross-cutting.

## ICF path
UI5 BSP: `sap.platform.abap.uri` if present; otherwise `/sap/bc/ui5_ui5/<namespace>/<bsp>` (e.g. `/UI2/EPM_SO` -> `/sap/bc/ui5_ui5/ui2/epm_so`), marked Inferred. Classic BSP: `/sap/bc/bsp/<namespace>/<app>/<startpage>`, Inferred unless in source.

## Technical, demo or test apps
If the code shows the app is a test, demo or sample (tester-oriented texts, intentional dumps, hard-coded data), state it at the start of the summary with the evidence and describe "use cases" as test scenarios. Do not invent a business purpose.

## 7. Cross-cutting
- Authorizations: `@sap/xsuaa` scopes in `xs-security.json`, `sap.platform.cf`, PFCG hints, `AUTHORITY-CHECK`, `@AccessControl.authorizationCheck`, role checks in code.
- External libraries/CDNs: `sap.ui.define` dependencies outside `sap/`, `<script src="https://...">` in `index.html` (`sap-ui-core.js` bootstrap URL, `data-sap-ui-*` attributes), `thirdparty`, `libs/`.
- i18n: list `i18n_*.properties` files = languages; `supportedLocales`, `fallbackLocale`.
- Error handling: `ErrorHandler.js`, `attachRequestFailed`, `attachMetadataFailed`.
- Caching: `cacheBusting`, `sap-ui-cachebuster-info.json`, `preload`, `earlyRequests`, V4 `groupId`.
- Mock data: `localService/mockserver.js`, `metadata.xml`, `mockdata/*.json`, `test/flpSandbox.html`, `ui5-mock.yaml`, `XMLMetadata/`, a service worker that intercepts OData calls (`importScripts(...FEMockserver...)`), demo-kit file lists (`demoapp.json`) - inventory `mock_setup`. Say the report used them only for structure, not for real data, and whether the deployed app itself runs against the mock (then the real service may not exist: Unknown).
- Runtime loading and security: inventory `runtime_loading` (`importScripts`, service worker registration and scope, `eval`, `new Function`, external `<script src>`): list each with the URL/scope; a CDN fallback (e.g. `https://ui5.sap.com`) is an external dependency.
