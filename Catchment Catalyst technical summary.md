# Catchment Catalyst: technical summary

Based on the code in `/opt/catchment-catalyst` on 9 December 2026: the `main` branch (last commit 2 December) plus uncommitted work from 3 December, which replaced the per-file uploads with two Excel workbooks (§3). Figures come from the local development database and a test run on 9 December. **(unsure)** marks anything not recorded in the code, or inferred. No credentials or personal data are included.

---

## 1. Overview

**What it does.** Catchment Catalyst rebuilds the North Devon Biosphere's Power BI "Waterbody Scorecard" dashboard as a platform meant to be reusable for any area. It works per Water Framework Directive (WFD) river waterbody:

1. It downloads national open data: EA boundaries, classifications, reasons for not achieving good (RNAGs), storm overflow returns, River Obstacles and postcodes.
2. It combines this with agency and partner files and with written text, all uploaded on an admin page through two Excel workbooks.
3. It stores everything in PostgreSQL/PostGIS.
4. It works out the dashboard figures, mostly with fixed scoring rules copied from the original Power BI.
5. It publishes a static website for each location. North Devon is the only location so far.

| Component | Where | Role |
|---|---|---|
| Database and schema tool | `backend/catalyst/db/` | `schema.yaml` defines all 26 tables (5 core, 21 data). A tool compares it with the database and applies the changes, all or nothing. |
| API importers | `backend/catalyst/importers/api/` | One module per national source. Each downloads and checks the data, shows a preview, asks before saving, replaces its table and keeps the raw download. |
| Workbooks | `backend/catalyst/importers/workbook/` | Two Excel 365 workbooks (Catchment data; EA classification facts) fill every table that isn't downloaded. |
| Admin page | `backend/catalyst/admin/` | FastAPI app with a per-person login: workbook download and upload, preview and approval, putting back earlier versions, a data diagram, an Excel download of any table, Publish, and "Input for AI". |
| Publish step and dashboard | `backend/catalyst/publish/` | `collect.py` gathers the data, `figures.py` works out the figures, and `site.py` with Jinja2 templates writes plain HTML pages. Maps use Leaflet on OpenStreetMap. |

**Tech stack.**

- **Code:** Python 3.12 (SQLAlchemy, GeoAlchemy2, FastAPI, Jinja2, openpyxl, xlrd, XlsxWriter), plain JavaScript and Leaflet. About 8,800 lines of Python, 4,300 of tests and 4,800 of templates, JS and CSS.
- **Database:** PostgreSQL 17 with PostGIS 3.5.
- **Packaging:** Docker Compose, the same containers locally and live.
- **Users' software:** Excel 365 desktop.
- **Hosting:** a demo runs on IGI's shared Azure test VM behind a shared Caddy reverse proxy, waiting for a DNS record. The planned dedicated VM, nightly backups to Azure Blob Storage and HTTPS for each location aren't built yet (`PLAN.md` §5–6).

**Delivery.** Each location gets a folder of static pages with the data written into the HTML (`published/<location>/`), with no API calls or server code. Data managers can also download any table as Excel, and an "Input for AI" text file for each waterbody. There are no PDF reports and no public data API.

---

## 2. Data sources

"National" means a national dataset that the code already handles for any area. "ND" means the file used is specific to North Devon. Licences are as recorded in the code and notes.

| Dataset | Provider | Used for | Format | Spatial / time resolution | Obtained | Updates | Licence | Scope |
|---|---|---|---|---|---|---|---|---|
| WFD river waterbody catchments | EA Catchment Data Explorer (CDE) | The units: boundary, river line, catchment hierarchy, area, length, upstream/downstream | Shapefile per waterbody (API); length and up/downstream scraped from the EA's web page | Polygon per waterbody, cycle 3 | API (`importer catchments`) | Each planning cycle | OGL | National |
| WFD classifications | EA CDE | Status maps, EA Data grid, failing elements | CSV per management catchment | Waterbody × element × year, 2009–2022 | API | Each cycle (2025 not in CDE yet) | OGL | National |
| RNAGs | EA CDE | "EA RNAGs" panel | CSV per management catchment | Waterbody × element × activity | API | Each cycle | OGL | National |
| Storm overflow annual returns (EDM) | EA / water companies | Spill table, outlet map, Untreated Sewage tile | Zipped xlsx per year, all companies | Point per overflow, yearly from 2021 | Download | Yearly; corrected in place | OGL | National |
| River Obstacles | EA and The Rivers Trust | Obstacle table and map | ArcGIS feature service | Points, current | Paged API | Unknown | CC BY-SA 4.0 | National |
| Code-Point Open | Ordnance Survey | Postcode search | Zipped CSV for GB | Postcode centres | Download | Quarterly | OS OpenData, credit required | National |
| Map tiles | OpenStreetMap | Base map | Tiles, loaded by the browser | n/a | Live | Live | Tile policy: light use only | National |
| WFD classification facts | EA | EA Data page: measured EQRs and chemistry, thresholds | xlsx, 96,402 rows × 38 columns | Site facts by waterbody; years 2016, 2019, 2022, 2025 | Manual file **(unsure: probably requested from the EA)** | Ad hoc | Not recorded | ND extract |
| SAGIS phosphate apportionment | EA (SAGIS model) | Phosphate sources; point vs diffuse | xlsx, 2 sheets, 910 rows | Waterbody × source; 2025 and 2030 scenarios | Manual file **(unsure how obtained)** | Model runs | Not recorded; marked "low confidence" | ND |
| ESME river waterbodies, Phase 4 | Defra/EA, as the code describes it **(unsure)** | Runoff, Modification, Running Dry, Invasive Species, Overheating tiles | CSV, 92 rows | Per waterbody | Manual export, already filtered | Unknown | Not recorded | ND export |
| Livestock numbers and densities | APHA | Livestock table and pressure tile | xlsx | Per waterbody, Feb 2026; small counts as ranges | Environmental Information Regulations (EIR) request | Ad hoc | Reuse terms not recorded | ND |
| Habitat map, summed per waterbody | Natural England (2022/23) | Habitat and land use | CSV, 459 rows | Waterbody × 5 habitat classes | GIS overlay done outside the system **(who did it isn't recorded)** | Snapshot | Not recorded | ND processing |
| National storm overflows plan | Water UK | Planned sewerage improvements | xlsx, 14,187 rows | Per overflow | Manual download | Ad hoc | Not recorded | National |
| Waterbody Lookup | North Devon Biosphere | Ranking ("68/92"), 2025 ecological class, area, length, river system, farm count, properties on public and private sewerage | .xls, 92 rows | Per waterbody | Supplied by partner, kept by hand | By hand | Partner's | ND |
| River Status Text; intervention types, waterbodies and unit costs; location text; "i" text | Biosphere (the River Status Text is drafted with an AI chat and checked by a person); interventions copied from the Biosphere's website | River Status, Intervention Management, narrative panels | Typed into the workbook | Per waterbody (293 intervention rows, 12 types) or per location | Manual | When rewritten | Partner's | ND |
| Catchment Insights questions | Biosphere website | Catchment Insights view | YAML in the code (`publish/content/north-devon/`) | Per location | Code change | n/a | n/a | ND |

The underlying sources of the lookup's farm and sewerage property counts aren't recorded **(unsure)**. The farm count comes from a farm list containing personal data, which is deliberately never loaded. Some of the original dashboard's files aren't loaded, because no panel uses them: EA inspections, SWW discharge permits, CaSTCo eutrophication risk and RNAG programmes of measures.

---

## 3. Processing and analysis

The code has no statistical models or machine learning. Its methods are joins on EA IDs or names, PostGIS spatial joins, sums, averages and medians, and fixed threshold rules copied from the original Power BI's DAX and Power Query. SAGIS and ESME are used as supplied.

| # | Step | Method | Automation | Judgement / effort |
|---|---|---|---|---|
| 1 | Choose the area | Management catchment IDs in `imports/catchments.json` (North Devon: `3062`) | Manual | Minutes |
| 2 | Import catchments | Shapefile reprojected to WGS84; area from the boundary (`ST_Area`); length and links scraped from the web page; rivers only | Automated (preview, then confirm) | A few minutes for 92 |
| 3 | Import classifications and RNAGs | CSV per management catchment, filtered to the imported IDs | Automated | Short **(not timed)** |
| 4 | Import storm overflows | Every return since 2021; columns found by their headings; linked to waterbodies by the WFD ID in the return. Untreated Sewage tile: latest year's total hours (>1,440 Very High … >120 Low) | Automated | 1–2 min, about 18 MB |
| 5 | Import obstacles and postcodes | Download for the box around all catchments, then point-in-polygon in PostGIS | Automated | Minutes |
| 6 | Create the location | SQL `INSERT` (no admin screen) | Manual | Minutes |
| 7 | Get agency and partner files | APHA EIR request, EA extracts, ESME export, habitat GIS overlay, Water UK download, updating the Waterbody Lookup | Manual, outside the system | Not recorded; my estimate is weeks of lead time for requests and hours of GIS work |
| 8 | Catchment data workbook | Paste each file into its blue sheet. Yellow "working" sheets apply one Excel 365 formula per step; green sheets pick up the results (rules below) | Partly: the formulas run themselves; pasting, saving, uploading and review are manual | Minutes per file |
| 9 | EA classification facts workbook | For each waterbody, measure and year: average of biology EQR facts, median of physico-chemical facts. Thresholds fixed for biology, from the EA's boundary facts for chemistry; status from value vs thresholds | Partly | Excel takes about 6 s to work it out; about 20 MB |
| 10 | Typed-in content | River Status Text for each waterbody, interventions with costs and funding, location text. "Input for AI" exports a waterbody's data to paste into an AI chat | Manual, expert | The largest human effort; my estimate is days to weeks for 92 waterbodies |
| 11 | Upload, preview, approve | Checks, then a diff for each table (details below) | Automated checks, human approval | About 4 s upload, 7 s preview |
| 12 | Publish | `figures.py` works out the figures (details below); pages are written to a new folder and swapped in | Automated (button) | About 4 s for North Devon |

**Workbook rules (step 8).** Rows are matched to waterbodies by EA ID (Lookup, ESME, SAGIS, EA facts) or by name (APHA, habitats; Water UK by name plus management catchment). The rules:

- **Livestock:** density bands for each kind. Nitrogen and phosphate loads are density times a fixed per-animal factor, and the load gives a five-band pressure.
- **Habitat:** each habitat's share of the waterbody, then High/Medium/Low bands.
- **Private sewerage:** properties per hectare, in five bands.
- **ESME:** scores mapped to risk levels.

**Upload checks (step 11).** The server reads the values Excel saved; it can't recalculate formulas. It refuses a file that hasn't been saved in Excel since it was downloaded, that another approved upload has superseded, or whose downloaded data has since changed. It also refuses Excel errors, wrong types, repeated keys and unknown catchment IDs. The preview shows the rows added, changed and deleted in each table, and every changed formula or heading. Approval replaces all the tables at once.

**Publish (step 12).** `figures.py` works out:

- the latest ecological status (the lookup's 2025 class, otherwise the EA's latest);
- failing elements (10 items at Moderate or worse);
- RNAG activities in the latest cycle;
- the EA Data grid;
- the last five years of overflows;
- totals for the location and each operational catchment;
- the intervention summary totals.

**The ranking ("68/92") isn't calculated by the system.** It is typed into the partner's lookup. The dashboard's "i" text says it's normalised EA 2025 parameter scores, averaged, and capped so that a Moderate river can't rank above a Poor one.

---

## 4. Spatial units and scale

- **Unit:** the WFD river waterbody catchment (cycle 3), called a "catchment" in the code and keyed by its EA ID (e.g. `GB108050008080`). It rolls up to operational catchment, management catchment and location (a name plus a list of IDs). Point data: storm overflows, obstacles, postcode centres.
- **No field or farm units.** Farms are a count per waterbody, and livestock is APHA's figures per waterbody.
- **North Devon:**
  - management catchment 3062: 92 river waterbodies (its 6 lakes are left out);
  - 3 operational catchments (52, 37 and 3 waterbodies);
  - about 216,500 ha and about 1,018 km of river.
- **Rows in the local database:**
  - EA classifications 27,294; postcodes 5,104; EA scores 1,704; phosphate sources 1,456; EA thresholds 1,012;
  - storm overflows 755 (about 150 overflows in 57 waterbodies); RNAGs 513; livestock 460; habitat 459;
  - obstacles 423; intervention waterbodies 293; each one-row-per-waterbody table 92.
- **Data volumes:**
  - database 54 MB, of which 25 MB is the kept uploaded files;
  - raw downloads on disk 84 MB;
  - Catchment data workbook about 4.7 MB; EA facts input about 15 MB;
  - published site 18 MB, 379 pages.
- **Scale arithmetic:**
  - The EA facts file has about 1,050 rows per waterbody. Excel's 1,048,576-row limit therefore fills at about 1,000 waterbodies, roughly 10–11 areas the size of North Devon.
  - The importers and the publish step grow in proportion to the number of waterbodies. The catchments importer makes two EA requests per waterbody with pauses, so 1,000 waterbodies would take about an hour **(estimate)**.

---

## 5. Catchment-specific parts

**Tailored to North Devon:**

- **Area:** `imports/catchments.json` lists `3062`; the location row was added with SQL.
- **Waterbody Lookup:** a partner spreadsheet. The workbook formulas refer to its North Devon headings (e.g. "Biosphere Ranking", "SWW Sewerage"). It also supplies the 2025 ecological class, because CDE stops at 2022.
- **Inputs:** six of the seven pasted files are North Devon extracts (APHA, ESME, SAGIS, EA facts, the habitat overlay, the Lookup). Only Water UK's file is national.
- **Thresholds:** copied from the original North Devon Power BI: livestock bands and nitrogen/phosphate factors, habitat bands, private sewerage bands, overflow-hours bands, ESME mappings and EA measure rules. They now live as formulas in the master workbook; `importers/workbook/working.py` records how they were first set up. The rules aren't specific to an area, but their calibration isn't documented **(unsure whether they suit other catchments)**.
- **Content:** River Status Text, intervention data, location text and "i" text are typed in. Catchment Insights is a YAML file in the code (questions only). The Intervention Management templates copy the Biosphere website's layout. The postcode example is hard-coded (`publish/templates/macros.html`). The card images are cut from North Devon screenshots.
- **Manual corrections and one-offs:**
  - name spellings fixed by hand;
  - six lookup river names that don't match the EA's;
  - intervention figures loaded exactly as the website shows them, even where they disagree;
  - gaps left blank rather than guessed;
  - the first data load used one-off scripts kept outside the project;
  - `workbook/first.py` built the first workbook.

**Already generic:**

- the five API importers (they work from any management catchment; storm overflows are read for every water company);
- `collect.py` and most of `figures.py`;
- the schema tool and the admin page;
- the water company's name, taken from the data.

**To set up a new catchment today:**

1. Add its management catchment IDs and run the five importers (under an hour).
2. Insert a location row with SQL.
3. Get its own APHA request, EA facts and SAGIS extracts, ESME export and habitat overlay, and build a Lookup equivalent with a ranking, farm counts and sewerage property counts.
4. Paste them into the workbook. Each upload replaces whole tables, though, so locations would have to share one workbook until replacing one location's rows is built (`PLAN.md` §3.4, "later"). Waterbody names would also have to be unique for the name matching.
5. Write the waterbody texts, intervention data, location text and an insights YAML (a code change).
6. Publish, then set up DNS and the reverse proxy.

---

## 6. Outputs

| Output | Content | For | Level |
|---|---|---|---|
| Waterbody Dashboard (River Status, EA Data, Land Use Data, Sewerage Data tabs) | Status map, ranking, classification history, failing elements, RNAGs, eight risk tiles, written diagnosis and intervention hypothesis, interventions, EA measures vs thresholds, habitat, livestock, phosphate sources, overflow spills and map, planned improvements, obstacles, postcode search | Public, partners | Per waterbody |
| Catchment Dashboard | Whole-area map, class counts, totals; filter by operational catchment | Public, partners | Location / operational catchment |
| Intervention Management | Critical path, unit costs, summary (cost, funding, gap), the waterbodies for each intervention type, community action | Partners, funders | Location, with waterbody lists |
| Catchment Insights | Questions only, "under development" | Public | Location |
| Admin page | Workbook round trip, previews, version history, table downloads, numbered screenshots, Publish | Data managers | n/a |
| Input for AI | One waterbody's data plus its immediate upstream and downstream neighbours, as text | Text authors | Per waterbody |

**Not produced:**

- reports, an API or scenario modelling;
- any calculated prioritisation. The intervention portfolio is typed in from the Biosphere's own work, and the system only displays it and adds it up;
- anything at farm or field level.

Seven alternative dashboard designs exist as static pages with data frozen on 18 November, outside git.

---

## 7. Uncertainty, provenance and versioning

- **Recorded:**
  - `uploads` keeps every uploaded workbook file, who uploaded it and when, its status, and the rows added, changed and deleted in each table. Any earlier version can be restored ("Put it back").
  - The preview shows formula changes.
  - Each workbook carries the ID of the upload it came from and fingerprints of the downloaded data it used.
  - `publishes` records when and by whom.
  - Importers keep their raw downloads in timestamped folders on disk (`imports/raw/`).
- **Not recorded:**
  - No row carries its source or version.
  - Importer runs aren't logged in the database.
  - A publish isn't linked to the uploads or imports it used (only through timestamps).
  - The code (method) version isn't stored with the results.
  - Earlier published versions aren't kept.
- **Uncertainty:**
  - The system calculates none.
  - Stored as supplied: the EA's certainty fields (stored, not shown), typed-in confidence for hypotheses ("Med-High") and costings, APHA's "Less than 5" ranges, and caveats in the "i" text.
  - Partial totals say so, e.g. "(2 of 92 waterbodies)".
- **Re-running:**
  - Importers replace whole tables after a preview and a confirmation; older data survives only in the raw files and backups.
  - Workbook uploads show a diff and need approval; out-of-date ones are refused.
  - Nothing goes public until Publish, which rebuilds every location from the database.
  - Backups are manual `pg_dump` files; nightly backups aren't set up.

---

## 8. Structure and extensibility

- **Modularity:**
  - `schema.yaml` drives the database, the admin diagram, the Excel downloads and the value checks. Every data table must link to `catchments` by `catchment_id` (or have a `location_id`), and the schema tool enforces this.
  - The importers are separate modules sharing a few helpers (`importers/api/common.py`); there's deliberately no plug-in framework.
  - The publish step separates data (`collect.py`, `figures.py`) from pages (`site.py`, templates), so another front end could reuse the data half.
- **Dependencies:** `catchments` is the hub. The importers fetch data for the catchments in it; the workbooks match rows against a copy of it; publishing reads every table; the admin page uses the workbook and publish code.
- **Adding a dataset:**
  - *From an API:* a table in `schema.yaml` (`filled_by: api`), an importer module and its command (`importers/__main__.py`), a number in `admin/diagram.yaml`, a panel in `figures.py` and the templates, and tests.
  - *From a file:* a table (`filled_by: workbook`), an `InputSheet` in `importers/workbook/layout.py`, the blue, yellow and green sheets added by hand in Excel, a number and a panel.
  - Either way, a new table needs a place in a template to appear on the dashboard.
- **APIs:** there is no public data API. The dashboard is static: data embedded in the HTML, a GeoJSON file per location, and a postcode file per district. The admin page is server-rendered HTML behind a login.

---

## 9. Testing and validation

- **Automated:**
  - 276 pytest tests, all passing on 9 December 2026 (104 s). Each test that needs a database gets a fresh PostGIS one.
  - They cover the schema tool, each importer (against saved EA files, not live services), the workbooks (made, uploaded, downloaded, refilled), the admin page and the publish step.
  - The workbook tests use files that real Excel saved, as Excel can't run in Docker. Formulas are checked in Excel itself only on one Windows laptop (`importers/workbook/excel/check`).
  - There's no CI; the tests are run by hand.
- **Checked against the original dashboard (one-off, documented in `PROGRESS.md` and `POWERBI-INPUTS-PLAN.md`):**
  - the risk tiles match for all 92 waterbodies;
  - EA scores match for 1,704 values, apart from 10 rounding differences;
  - storm overflow hours match for 90 of 92 waterbodies (the difference comes from matching by ID, not name);
  - the workbook formulas equal the earlier Python (`tests/fixtures/workbook/worked-out-in-python.json`);
  - a review of the original Power BI found 19 issues (4 High), almost none repeated (`POWERBI-BUG-REPORT.md`).
- **Not done:** no validation against observed outcomes (whether the risk tiles or hypotheses match measured failures or improvements) and no sensitivity testing of the thresholds. The methods are inherited, not independently validated.

---

## 10. Known limitations and bottlenecks

- **State:**
  - The two-workbook change isn't committed or deployed, and the EA facts workbook isn't approved yet.
  - There's no CI, no nightly backups and no monitoring, on one shared VM, and the DNS record is pending.
  - Locations are set up with SQL. There's a single admin role for all locations, with logins in an environment file.
  - The Overview tab is switched off, and Catchment Insights is a placeholder.
- **Fragile:**
  - River length and upstream/downstream links are scraped from EA web pages.
  - Only river waterbodies are imported, so estuaries, coastal waters and lakes are missing (some neighbours have no name, and coastal-town postcodes count as "outside").
  - About a third of South West Water's overflows have no WFD ID and are dropped.
  - 2025 classes come from the hand-kept lookup, and failing elements stop at 2022.
  - OpenStreetMap tiles are free for light use only.
  - The intervention figures disagree with each other at their source.
- **Won't scale as built:**
  - Each workbook upload replaces whole tables, with one master workbook.
  - Name matching: XLOOKUP silently takes the first of two waterbodies with the same name.
  - Excel's row limit, and the dependence on Excel 365 (the server can't recalculate).
  - River Obstacles downloads one box around all catchments, which for far-apart locations would cover most of England.

**Biggest bottlenecks to many catchments, in my view:**

1. **Area-specific inputs gathered and prepared by hand.** Six of the seven pasted files are North Devon extracts or partner spreadsheets. Cutting the manual effort mainly means national sources processed in the database: habitat overlays in PostGIS, a ranking calculated in code, and 2025 classes from the EA.
2. **Expert-written content for every waterbody.** River Status Text, hypotheses and the intervention portfolio are all hand-written. The only AI support is a text export pasted into an outside chat.
3. **A workbook design built for one location.** See "Won't scale as built".
4. **Locations aren't first-class.** They're set up with SQL, some content is in code files, and there are no per-location permissions.
5. **Operations and provenance.** There's no CI, backups or monitoring, and results aren't linked to the data and method versions behind them.

The strength to build on: the database, the national importers, the review-before-publish workflow and the publish step already work by waterbody ID for any management catchment.
