# Progress

Where the build is up to, the decisions made along the way, and what's next.
For the overall design, see [PLAN.md](PLAN.md). For commands, see [README.md](README.md).

**Last updated:** 18 December 2026. The Power BI has been updated (new copy in `Reference/ReferenceData/Waterbody
Scorecards - new/`). [POWERBI-UPDATE-PLAN.md](POWERBI-UPDATE-PLAN.md) has the review: what changed, everything
ours is missing (nine risk tiles with SWW Treated Sewage, Main pressure, the EA Data 2025 statuses and message,
Sewerage Data in three sections with permits and priority flags, a new EA Inspections tab), four questions
for Tom, and a six-step plan. Tom agreed with all four recommendations. **Step 1 is done locally:** River
Status's nine tiles (with SWW Treated Sewage, checked against the Power BI for all 92 waterbodies), Main pressure
and the info texts; through uploads 62–64. **Step 2 is done locally too:** the EA Data page's 2025 group statuses
(all 552 cells checked against the Power BI), its message and info text; a new source file, the EA's latest
classification (EA Latest Classes); uploads 65–67. Steps 1 and 2 were committed by Tom. **Step 3 is done locally:**
Sewerage Data in the Power BI's three sections (treatment works, storm overflows, private sewerage), with a new
source file, SWW's phosphate permits (Treatment Works), Water UK's priority flags, the estimated phosphate from
treatment works and the last 3 years of spills; checked against the Power BI for all 92 waterbodies; uploads
68–70. Tom looked at it: good. **Step 4 is done locally:** a fifth tab, EA Inspections: the waterbody's operational
catchment's inspections, compliance and enforcement figures in four tables, and a map of the operational catchment
drawn by us (as agreed), coloured by 2025 class. A new source file, the EA's inspections of farms (EA Regulatory
Enforcement.xlsx), fills two new tables kept by location, as its rows are for operational catchments (EA Inspection
Figures and EA Inspection Actions); the period is a new Location Text column. All 56 rows checked against the Power
BI's data; uploads 71–72. Steps 3 and 4 not committed. The plan's "Step 1, done" to "Step 4, done" sections list
what the live server needs.

**Also 18 December 2026: an example of screenshots and "how it's worked out" on the admin page, for Tom to
agree before the rest are done.** Tom asked for screenshots on the admin page again, far right and collapsible,
each with one dashboard table picked out, and between the data tables and each screenshot the calculation from
the tables to it. Built for one panel, Land Use Data's **Habitat and Land Usage**. On screens 1280px and wider the
diagram has two more columns: **How it's worked out** (a box with the formulas, in the row of the first table it
uses, with a line from each of its tables: Habitat & Land Use and Rating Bands) and **On the dashboard** (the
Land Use Data page for Lower Little River Dart with the panel framed in yellow and black, the rest faded; **Hide**
folds it to one line; clicking it opens it full size). Narrower, they go under their row. Clicking the box
(`/admin#worked-land-use-habitat`) shows the calculation with Lower Little River Dart's real numbers, worked out
from the tables as they are now by the publish step's own code: its rows in each table, the steps, a table of
each row worked out (m² → ha → % → its band), and what the page shows (checked by a test against the published
page). New: `catalyst/admin/worked.py` (the panels, and how each is worked out), `catalyst/admin/screenshots/`
(`take.mjs`, its README, the screenshot and `screenshots.json`), `tests/test_worked.py`. Not committed. Tom agreed with it;
doing every other panel is [WORKED-OUT-PLAN.md](WORKED-OUT-PLAN.md), after the Power BI plan.

**Before that:** 11 December 2026 (on the branch `changing-to-store-data`, since merged: the database now holds the data as it came, and the dashboard's figures (ranking, ratings, risk tiles, the EA's values and thresholds, the Intervention Summary's counts and costs) are worked out when publishing, with the rules in five new tables. Intervention Unit Costs is now part of Intervention Types. See "Storing data, working figures out at publish" below.)

---

## Picking up again

**Just running it?** [OPERATING.md](OPERATING.md) has only the essential commands (written for
Tom to run things himself, 29 October 2026).

```bash
docker compose up -d                      # start the local database, admin page and dashboard preview
docker compose run --rm schema plan       # should say "The database already matches schema.yaml."
docker compose run --rm test              # run the tests (316 passing at the last update)
docker compose run --rm publish           # rebuild the dashboard pages (or the admin page's Publish button)
```

- Admin page: <http://localhost:8000/admin> (name `admin`, password `admin`, or Tom's own login; both are
  in `.env`'s `ADMIN_USERS`): a diagram of every table; click any table to download it, a source file's
  **Upload file** or an Excel table's **Upload data** (on the left) to upload it, and **Publish** (at the
  top) to put what's approved on the dashboard
- Dashboard: <http://localhost:8080> (open North Devon; every waterbody has real data in every panel once it's published)

The local database is on `localhost:5434` (database, user and password are all `catalyst`),
for DBeaver or pgAdmin.

**Working style:** one step at a time. Each step is suggested and agreed before it's built,
and optional extras are kept self-contained so they're easy to remove.

---

## Storing data, working figures out at publish (11 December 2026)

Tom (11 December 2026): storing the dashboard's output tables (ranking, ratings and so on) won't scale, so
the database should hold the data and the publish step should do the calculations. Built on the branch
`changing-to-store-data` (from main, keeping the separate source-file uploads; the `big-change-one-excel-file`
branch is left aside). **Not committed yet: Tom is testing it locally.**

- **The tables hold what came in.** Each source file's tables keep its data as it came (APHA's numbers and
  densities, ESME's five values, the habitat areas in m², the EA's facts, a row per storm overflow plan by
  its ID). Nothing is worked out on upload. Gone: EA Scores, EA Thresholds, Livestock Pressure and Sewage
  Overflow Pressure, and the worked-out columns (ratings, shares, ranking, per-hectare figures, the
  Intervention Summary's No. of RWBs and cost). ESME Risk Levels is now ESME Indicators; EA Facts is new.
- **The rules are tables, typed in like any Excel table** (`catalyst/rules.py` reads them): Rating Bands
  (the banded ratings and tiles: livestock density, habitat coverage, the Livestock, Untreated Sewage and
  Sewage (Private) tiles), Rating Values (the ESME tiles), Livestock Factors (nitrogen and phosphate per
  animal), EA Measures (each measured value on the EA Data page: which facts, average or median, rounding,
  thresholds or where the EA's boundaries are, and its part in the ranking) and Ranking Points. They start
  with the original's numbers (`rules.STARTING_ROWS`), and are a new "Rules" block on the admin page.
- **Worked out at publish** (`publish/figures.py`): the ranking (as the Biosphere's EA Standardised Scoring
  workbook does), every rating and tile, the EA Data page's values, thresholds and statuses, private
  sewerage per hectare (with the EA's area), and the Intervention Summary's counts and costs (from
  Intervention Waterbodies). River Information comes from the EA (area from the outline, length,
  upstream and downstream with the names on the EA's pages, kept in Catchments' new `neighbour_names`),
  with only the river system from the Waterbody Lookup.
- **Moving a database over, once:** back it up, then `docker compose run --rm importer store-data`
  (`importers/store_data.py`). Its preview lists the schema changes and which source files will be read
  again; a source file with **NOT read again** has no approved upload, so its table will be empty until
  its file is uploaded. Then `--yes`, then publish. Done locally on 11 December 2026 (backup:
  `backups/before-store-data-2026-12-11.dump`); Water UK's plans had no approved upload (filled by an old
  Excel upload), so `National Plan Data - updated.xlsx` was uploaded and approved afterwards (upload 59).
- **Compared with the database before** (all 92 waterbodies): the risk tiles, density ratings, habitat
  coverage, EA values, statuses and thresholds all match. The ranking matches but for 8 one-place swaps
  between waterbodies scoring 2.740 to 2.748 (the Biosphere's sheet has a slip in 5 NTAXA rows and rounds
  values slightly differently). The Intervention Summary's counts and costs are now added up from
  Intervention Waterbodies, so differ where the typed ones were rounded or out of date (type 1: 40 → 41
  waterbodies, £120m → £123m; type 10: 48 → 50). River Information's lengths are the EA's (a little longer
  than the lookup's), and downstream names are the EA's (e.g. TAW / TORRIDGE, Cornwall North, instead of
  "Sea" or "Taw / Torridge").
- **Still typed in:** % available and % delivered in Intervention Types (nothing to work them out from).
- **The admin page is clearer** (Tom, 11 December 2026: group the rows better, and as "there is really no
  transformation now, it is pretty much just all mapping", show the in, the out and the mapping where the data
  comes from). The rows are in blocks, each in a light box with its name: **Source files**, **Interventions**,
  **Text we write**, **Rules** and **Downloads** (Source files and Downloads became one, below; diagram.yaml's `sections`; Locations' section, Dashboards,
  is the column on the right). The Transformation column is gone, so each source joins straight to its
  tables. Clicking where the data comes from shows, under its upload (or a download's command), **What goes
  where**: a row for each of the file's columns and the table's column(s) it goes into, with one waterbody's
  values, and how it's changed where it is (e.g. matched to a catchment, or a row for each kind of
  livestock); then a few real rows of the file, and the same rows in the table. A source file's rows are its
  steps (`importers/inputs/`); a download's are its `mapping` in diagram.yaml (in place of its steps, every
  column of the table but automatic ones, which a test checks); an Excel table's says each column goes
  straight in. A source that fills two tables has one for each, the one it was opened from first. A table's
  panel says "Comes from …", a link to its source. Old `#transform-…` links open the source.
- **The admin page has a new look** (Tom, 11 December 2026: it "looks very AI based", and should look "much
  more scientific"). Three were made to choose from (a journal figure, a technical drawing, a data portal);
  Tom chose **the data portal**, and the others are gone. Plain and functional, as on a national science
  data service: a black top bar, Arial, flat white boxes with grey borders on light grey blocks, each box's
  kind down its left side (downloads blue, source files purple, Excel green), blue underlined links, a plain
  green button, a yellow focus highlight; no icons on the boxes, no rounded corners or shadows. Light only
  (the dark mode went with the old look). The other admin pages (`base.html`: logging in, previews,
  errors) have it too.
- **Downloads are in with the source files** (Tom, 11 December 2026), in subgroups by subject. Then
  replaced the same day by the blocks below.
- **The admin page's blocks are what one row of each table is about** (Tom, 11 December 2026: "we need to
  completely rethink the layout"). The Catchments and Locations columns on the right, and every line to
  them, are gone: the diagram is where the data comes from, joined to its tables, in four blocks:
  **Locations** (a whole location: Locations, Location Text, Intervention Types),
  **Catchments** (one catchment: Catchments itself first, then subgroups: Waterbodies and their
  classification, Land and farming, Sewage and phosphate, Interventions, Text we write), **Common to all**
  (Datasets) and **Rules**. Each section in diagram.yaml says what its rows are `about` (location,
  catchment or everything), and diagram.py checks it against each table's links (to Locations, to
  Catchments, or neither), so a table in the wrong block stops the page with a message. A section can have
  its own tables (first, without a heading) and `subgroups`. Only the page changed: no table, upload or
  dashboard did.
- **Interventions stay North Devon's, not split** (Tom, 11 December 2026: "they look quite tailored to
  North Devon"). Almost every column is North Devon's plan (the list of 12, its grouping, funding, costs,
  progress, leads, even the unit costs, which its waterbodies' estimated costs use); only the description
  and ecological benefit would read the same anywhere. Revisit only if a second location wants the same
  list (then also give Intervention Waterbodies the location, as it names an intervention by its number in
  North Devon's list). In the Locations block, its rows are in subgroups like Catchments': **Interventions**
  (Intervention Types) and **Text we write** (Location Text), under Locations.
- **Intervention Unit Costs is now part of Intervention Types** (Tom, 11 December 2026: "just use the ones
  you think are most likely to be right, dont duplicate"). Both were typed in, a row per intervention per
  location, so by the rule below they're one table. They repeated five things, written separately (name,
  description, lead, funding route, cost confidence; 33 of the 60 pairs differed). Intervention Types'
  wording is kept for all five: its pages (Interventions Detail) are the ones still being edited on the
  website, and they're North Devon's plan as it is now. None of its five was empty. Unit Costs' own two
  columns came across as `typical_cost` and `cost_notes`; Unit Cost of Interventions shows the types that
  have a typical cost (all 12). So that page now shows the detail pages' lead, funding route and
  confidence, not the website's Unit Cost page's: e.g. no. 12's lead is "To be established", not "Local
  authorities, Environment Agency, catchment partnerships, NGOs and householders", and most confidences are
  now the confidence in the total (no. 5: Low-medium, was medium). The old table's rows are in
  `backups/before-combining-interventions-2026-12-11.dump`. (Its number, 22, went with the rest, below.) On
  any other database (e.g. the VM's), `schema
  apply --allow-data-loss` drops the old table, so download Intervention Types from this one first and
  upload it there afterwards.
- **The website's detail pages, loaded 11 December 2026** (uploads 60 and 61, through the admin page): no.
  1's progress now says 16 waterbodies in AMP9 at £48 million (was 17, £51 million); no. 2's target "less
  than 10 spills per year" (was less than 12; its first line still says 12, as on the website); in no. 1's
  waterbody table, Upper River Yeo (Lapford) is AMP8 (was AMP9) and Chelfham Stream AMP9 (was empty), so
  16 AMP9 and 5 AMP8, as on the website. Not loaded: 16 of no. 1's rows say funding "£3m (pending
  regulatory approval)", which a number can't hold (it would need a note column). The 12 waterbody lists
  and everything else matched.
- **No numbered screenshots, no table numbers** (Tom, 11 December 2026: "I dont want this anymore"). Gone:
  the screenshots page and its link, `catalyst/admin/screenshots/` (the pictures, `screenshots.json`,
  `take.mjs`), `numbers` in `diagram.yaml`, each box's number and the details panel's "Table 20" badge, and
  the column headings' 1 and 2. `dashboard` in `diagram.yaml` stays: each table's details still list its
  panels. They're in git if wanted again.
- **Each table's box gives only its name and rows** (Tom, 11 December 2026): no more **As it came**,
  **Typed in** or **Database command** under the name (`HOLDS` in `diagram.py` is gone). Where it comes from
  is still on the left (API, Source file, Excel, Database command), and in its colour.
- **Locations and Catchments stand out, and so do the subgroups** (Tom, 11 December 2026: "very clearly
  different to the rest"). Each is in a black box, larger, first in its block (`main` in the model:
  the table a block's other rows link to). Each subgroup (e.g. Waterbodies and their classification, Land
  and farming) is a white panel inside the block's grey, with its name along the top over a line.
- **The live Waterbody Dashboard has moved on** (checked 11 December 2026, the Power BI report "Waterbody
  Scorecard Dashboard v9 - waterbody only" on north-devon-waterbody-dashboard.html, against ours, both on
  Langham Lake). Not built yet, waiting for Tom to choose. New there: an **EA Inspections** page (the
  operational catchment's EA farm inspections, compliance rates, enforcement and enforcement actions by type,
  Oct 2020 to Aug 2026, with a map; EA data sent on request, October 2026); a **Main pressure** box on River
  Status (Wastewater, Agriculture, Mix, Fish, Special case, or N/A at Good; typed per waterbody); a ninth risk
  tile, **SWW Treated Sewage** (Source of Phosphate 2025 continuous % / 100 x latest phosphate; Very Low under
  0.005, Low to 0.01, Medium to 0.02, High to 0.03, Very High above), with Untreated Sewage renamed **SWW
  Overflows** and Sewage (Private) **Private Sewage**; and a reworked Sewerage Data page: **Treatment works in
  catchment** and **Phosphate Permits (mg/l)** (both from SWW, October 2026), **Estimated phosphate from STWs
  2025 and 2030** (latest phosphate x the continuous %), **Priority Flags** (bathing water, shellfish water,
  ecological priority, from Water UK's plan file), spills for the last 3 years only, and no Source of
  Phosphate table. River Status's intervention table now groups each waterbody's interventions as **Primary**
  and **Contingency**, with shorter names (e.g. "Soil Health & Runoff Reduction", lead "Multiple"). Data that
  differs: EA Data's 2025 column has each element's 2025 status (ours only the overall class); the page's
  livestock loads say poultry 0.7 kg N and sheep 5 kg P a head (our Livestock Factors have 0.6 and 3); the page's
  "Understanding the dashboard" now has Sewerage Data and EA Inspection Data text (ours are empty).
- **One table per source and kind of row, with one exception** (Tom, 11 December 2026): SAGIS's two sheets
  stay two tables (Phosphate Sources, Phosphate Continuous and Diffuse), as they're two different breakdowns
  of the same phosphate, each adding up to 100%; one table would add up to 200%. Not yet written into the
  rule under Decisions: Tom said "we dont have the logic quite down yet".

---

## What's built

| Part | Where | What it does |
|---|---|---|
| **Database master file** | `backend/catalyst/db/schema.yaml` | Lists every table and column. The only place the database structure is defined. |
| **Schema tool** | `backend/catalyst/db/` | `schema plan` previews changes, `schema apply` makes them. All-or-nothing, refuses to delete data unless told to, handles renames and changes of primary key. |
| **Catchments importer** | `backend/catalyst/importers/api/`, `imports/` | Fills the catchments table from the EA's Catchment Data Explorer, for the management catchments (all their rivers) and IDs in `imports/catchments.json`. Preview first, safe to re-run, keeps the downloaded files. |
| **EA, River Obstacles and postcode importers** | `backend/catalyst/importers/api/` | For every imported catchment: the EA's classifications and RNAGs (`importer classifications`), storm overflow spills from the EA's yearly returns (`importer storm-overflows`), obstacles from River Obstacles (`importer river-obstacles`), and the postcodes inside it from Ordnance Survey's Code-Point Open (`importer postcodes`). Each replaces its table, with a preview first, and keeps the downloads. |
| **Source files** (18 November 2026) | `backend/catalyst/importers/inputs/`, [POWERBI-INPUTS-PLAN.md](POWERBI-INPUTS-PLAN.md) | The files the original Power BI dashboard read, uploaded as they came (`filled_by: input` in `schema.yaml`). Since 11 December 2026 their data goes into the tables as it came, and the figures are worked out when publishing. One file can fill several tables; the preview shows each table's changes, and approving changes them all at once. Seven: APHA's livestock data (Livestock), the Waterbody Lookup (Waterbody Figures), ESME (ESME Indicators), Natural England's habitats (Habitat & Land Use), SAGIS (Phosphate Sources, Phosphate Point / Diffuse), Water UK's plans (Sewerage Improvements) and the EA's classification facts (EA Facts). Improvement Information (River Status Text) was the eighth until 20 November 2026; River Status Text is an Excel table again. |
| **Rules tables** (11 December 2026) | `backend/catalyst/rules.py`, `schema.yaml` | Rating Bands, Rating Values, Livestock Factors, EA Measures and Ranking Points: the rules the publish step works the dashboard's figures out with, typed in like any Excel table. |
| **Excel uploads** | `backend/catalyst/importers/excel/` | For every table marked `filled_by: excel`: download it as Excel, upload an edited copy, see what will be added, changed and deleted, then approve. No code per table. |
| **Admin page** | `backend/catalyst/admin/` | One page behind a login (one name and password per person): a diagram of every table (`diagram.py`, `diagram.yaml`) showing where its data comes from (downloaded or Excel), how the tables join up by Catchment ID, and each table's columns when clicked. Any table can be downloaded as Excel from there; each Excel table has its own **Upload data** box on the left, and the upload's preview is its own page. Made from `schema.yaml` each time it's opened. A **Publish** button at the top rebuilds the dashboards, and says how many uploads have been approved since the last publish. Runs with `docker compose up -d`. |
| **Publish step and dashboard** | `backend/catalyst/publish/`, `published/` | Writes each location's dashboard as plain web pages, laid out like the original (`Reference/ReferenceImages`), with four views chosen by cards across the top of every page. **Waterbody Dashboard:** River Status, EA Data, Land Use Data and Sewerage Data, one waterbody at a time (the Overview tab is built but switched off). **Catchment Dashboard:** the whole location on one big map, with its panels over it, and a page per operational catchment. **Intervention Management:** its five focus areas as on the North Devon Biosphere's pages (Critical Path, Unit Cost of Interventions, Intervention Summary, Interventions Detail with a page per intervention, Community Action). **Catchment Insights:** its eight focus areas' questions, as on the North Devon Biosphere's pages, from a file (`publish/content/north-devon/catchment-insights.yaml`) rather than the database. Every panel now has a table. Previewed at <http://localhost:8080>. |
| **Input for AI** (20 November 2026) | `backend/catalyst/admin/ai_input.py` | At the bottom of the admin page: choose a waterbody and **Download input for AI** gives one text file (`AI input - <waterbody> - <date>.txt`) to give an AI chat, so it can write the waterbody's River Status Text. It has the waterbody's current River Status Text, a summary worked out by the dashboard's own code (status, failing elements, RNAGs, risk tiles, ranking), and its rows in every data table about catchments, then the same for the waterbodies that flow straight into it and the one it flows straight into. Only reads the database. <http://localhost:8000/admin/ai-input?catchment=<ID>>. |
| **Numbered screenshots** (18 November 2026; removed 11 December 2026, Tom didn't want them any more) | `backend/catalyst/admin/screenshots/`, `diagram.yaml` (`numbers`) | Every table on the dashboards has a number (1 Catchments to 24 Locations, in the diagram's order, top to bottom; renumbered 20 November 2026 when the Waterbody Lookup's five tables became one, 13), on its box on the admin page. Screenshots of each dashboard page (the four Waterbody Dashboard tabs, the Catchment Dashboard, Intervention Management's five focus areas and Catchment Insights) have each part numbered with its table's number, at <http://localhost:8000/admin/screenshots>: just the screenshots and one sentence saying the table's box on Your data has the same number (the list of tables under each screenshot was taken off 20 November 2026, as too wordy; `screenshots.json` still records what each number is). Taken by `take.mjs` (Node and a headless Chromium, outside Docker: see its README), which reads the numbers from the admin page. A test fails if a number in `diagram.yaml` no longer matches the screenshots. |
| **Seven dashboard ideas** (18 November 2026) | `published/north-devon-ideas/`, [DASHBOARD-IDEAS-PLAN.md](DASHBOARD-IDEAS-PLAN.md) | Seven differently designed versions of the North Devon dashboard, for choosing a design: a map, a story, a league table, questions, a river network diagram, cause and effect, and a timeline, with a page for choosing between them at <http://localhost:8080/north-devon-ideas/>. Static pages reading one shared data file (`shared/data/north-devon.json`), exported read-only with the publish step's own code and frozen to 18 November 2026. Not made by the publish step and not in git (`published/` isn't tracked), so Publish doesn't change or remove them. |
| **Dev and live setup** | `docker-compose*.yml`, `.env*.example` | The same commands on your machine and on the live server. Only the settings differ. |
| **Tests** | `backend/tests/` | Cover the schema tool, the importers, the Excel uploads, the admin page (and its diagram) and the publish step. |

### Tables so far

| Table | Kind | Holds | Rows |
|---|---|---|---|
| `catchments` | Core | Every EA river waterbody: details, outline, river line, length, upstream/downstream IDs and their names (`neighbour_names`, 11 December 2026). Its area is worked out from the outline. Filled only by the importer. | 92 (every North Devon river) |
| `locations` | Core | ID, name, and the list of catchment IDs | 1 (North Devon, with the 92 catchments) |
| `datasets` | Core, Excel | The text in each "i" button: one row per data table or panel that has one (table name, text) | 9 |
| `rating_bands`, `rating_values`, `livestock_factors`, `ea_measures`, `ranking_points` | Core, Excel (the rules) | The rules the dashboard's figures are worked out with: see "Storing data" above | 50, 20, 5, 11, 15 |
| `uploads` | Core | Every upload: the table or source file it was for (`uploaded_to`), its file name and the file itself (since 20 November 2026), who, when, status, rows added / changed / deleted (and each table's, for a source file) | 67 |
| `publishes` | Core | Every publish of the dashboards: when, and who (empty for the publish command) | 34 |
| `ea_classifications` | Data, EA | The EA's status for each classification item and year (2009 to 2022), per catchment | 27,294 |
| `ea_rnags` | Data, EA | The EA's reasons for not achieving good: element, activity, sector | 513 |
| `storm_overflows` | Data, EA | Each storm overflow's spills (hours, count) per year, 2021 to 2025, with its location | 755 (about 150 overflows into 57 catchments) |
| `river_obstacles` | Data, River Obstacles | Weirs, culverts, fords and so on, with their location | 423 (in 80 catchments) |
| `postcodes` | Data, Ordnance Survey | Each postcode whose centre is inside a catchment, for the postcode search | 5,104 (in all 92) |
| `ea_facts` | Data, source file (EA classification facts) | The EA's facts that EA Measures use, as the EA sends them: a value per monitoring site per year (e.g. a Fish EQR), and the boundaries the thresholds are read from. Replaced EA Scores and EA Thresholds, 11 December 2026 | 11,617 (all 92) |
| `ea_latest_classes` | Data, source file (the EA's latest classification, cycle 4 2025, for all of England) | Each waterbody's 2025 invertebrates class, which the Catchment Data Explorer doesn't have yet: the EA Data page's 2025 Invertebrates, and part of its worked-out 2025 Biological quality elements. Added 18 December 2026 | 92 (2 with no class) |
| `habitat_land_use` | Data, source file (Natural England habitats) | Area of each habitat type, in m² as the file gives it | 459 (all 92) |
| `river_status_text` | Data, Excel (written by the North Devon Biosphere) | Why is the river failing?, What is happening now?, the intervention hypothesis and its confidence; and a message under the EA Data page's table (5 waterbodies, since 18 December 2026) | 92 |
| `esme_indicators` | Data, source file (ESME) | ESME's five values the Modification, Runoff, Running Dry, Invasive Species and Overheating tiles are worked out from (was ESME Risk Levels, with the tiles) | 92 |
| `waterbody_figures` | Data, source file (Waterbody Lookup) | One row per waterbody: the EA's 2025 ecological class, which the Catchment Data Explorer doesn't have yet (the maps, the 2025 classification, the class counts and the ranking); the river system (River Information); the number of farms (none for Upper East Lyn River); and properties on public (SWW) and private sewerage. Was five tables until 20 November 2026; its ranking, area, length, rivers and private sewerage rating went 11 December 2026 (worked out, or from the EA) | 92 |
| `livestock` | Data, source file (APHA) | Number of each kind of livestock (or "Less than 5") and its density per km² | 460 (all 92) |
| `phosphate_sources` | Data, source file (SAGIS) | Each source's % of the phosphate, per year (2025, 2030) | 1,456 (91: none for Bradwell Stream) |
| `phosphate_point_diffuse` | Data, source file (SAGIS) | The EA's Continuous / Diffuse split of the phosphate, per year: the Sewerage Data page's Source of Phosphate | 364 (91) |
| `sewerage_improvements` | Data, source file (Water UK's plans) | The water company's planned improvements, a row per storm overflow by Water UK's ID: site, improvements, completion year, predicted spills | 150 (in 57 waterbodies) |
| `intervention_types` | Data (by location), Excel | Intervention Management: each type of intervention (12), with its line in the summary table (its No. of RWBs and cost are added up from Intervention Waterbodies since 11 December 2026), its Interventions Detail (overview, progress, group headings) and its Unit Cost (typical cost and notes; was the Intervention Unit Costs table until 11 December 2026) | 12 |
| `intervention_waterbodies` | Data, Excel | Intervention Management: where each type of intervention is needed, with its size, cost, funding, delivery and lead | 293 (in 83 waterbodies) |
| `location_text` | Data (by location), Excel | One row per location: the Catchment Dashboard's three texts, the Sewerage Data page's two explanations, the text under each dashboard (with its sections), and Intervention Management's four texts (Critical Path, the Unit Cost purpose, the Summary's introduction, Community Action) | 1 |

`catchments`, the four EA / River Obstacles tables and `postcodes` are filled by importers; the rest of the
data tables by Excel upload.

**Every Excel table now has the real data** (12 November 2026, uploads 21 to 34), from the
original dashboard's files in `Reference/ReferenceData/Waterbody Scorecards` (not in git). The
sample rows (Langham Lake from the screenshots, made-up West Okement) are gone. Each file was
uploaded and approved through the admin page, so it's listed under the table's recent uploads
and kept in `imports/raw/<table>/`. Nothing has been published yet: click **Publish** to put it on
the dashboard. A backup from just before is in `backups/before-scorecard-data-2026-11-12.dump`.

| Table | From (in `Source data/` unless it says Reports) |
|---|---|
| `catchment_rankings`, `farms`, `sewerage_properties` | `Waterbody Lookup/Waterbody Lookup.xls` (Biosphere Ranking, FARMS, SWW Sewerage, Private Sewerage) |
| `risk_levels` | Worked out with the original's own rules (from the `.pbix`): storm overflows from `CSO Spill Data/EDM 2021 to 2025 … Biosphere area.csv` (2025 spill duration), private sewerage per ha from Waterbody Lookup, livestock N + P load from APHA, and Runoff, Modification, Invasive Species, Overheating and Running Dry from `ESME/`. All 92 match the original's export (`Reports/Summary WB data for AI.csv`). |
| `livestock` | `APHA Livestock Data/APHA Livestock Data Feb 2026.xlsx`: five rows per waterbody (a blank is 0, as on the original), density rating by the original's rule |
| `habitat_land_use` | `Habitats/Nat Eng Simplified Habitat.csv` (m² ÷ 10,000), relative coverage by the original's rule |
| `phosphate_sources` | `EA Phosphate data/SAGIS Phosphate source.xlsx`, Source breakdown sheet: 2025 = end of AMP7, 2030 = end of AMP8 |
| `sewerage_improvements` | `SWW Asset Upgrades/National Plan Data - updated.xlsx` (Water UK), North Devon rows whose waterbody is one of the 92 |
| `interventions` | `Improvement Information/Archive/Interventions.xlsx` (240 rows). **Since replaced:** River Status now shows Intervention Waterbodies, and the table was taken out of `schema.yaml` (see Intervention Management) |
| `river_status_text` | `Improvement Information/Improvement Information.xlsx` |
| `ea_scores`, `ea_thresholds` | `Reports/<measure> data.csv`, the original's own exports of its EA Data page (values for 2016, 2019, 2022 and 2025, and thresholds) |
| `location_text` | North Devon's three Catchment Dashboard texts from `Catchment dashboard/Catchment dashboard summaries.xlsx`; the other five columns unchanged |
| `datasets` | The original's "i" button texts, found in the `.pbix` (risk levels, ranking, habitat, livestock, phosphate); Sewerage Improvements' is new wording, from `SWW Asset Upgrades/Source of data.txt`; EA Classifications' unchanged |

The scripts that built and uploaded the files were one-offs, kept outside the project.

---

## Decisions made (and why)

**Database structure**
- **A master file rather than migration scripts.** The structure is easy to read in one place, and git keeps its history.
- **One table per dataset.** Each dataset has different columns, and each Excel file lines up with one table.
- **Every data table must have a `catchment_id`** linked to `catchments`; the schema tool enforces this. Tables keyed by `location_id` will be allowed when the first one is needed.
- **"Catchment" means an EA WFD waterbody,** and "Catchment ID" is its EA ID, matching the concept deck.
- **One source per table.** `catchments` comes only from the EA. Anything entered by hand goes in its own table, linked by ID, so re-imports never overwrite anyone's work.
- **One table per source and kind of row** (Tom, 20 November 2026, after finding the tables' logic confusing). A table is filled from one place, and has one kind of row (one per waterbody, several per waterbody, or one per location), not one table per dashboard panel. So the Waterbody Lookup's five one-row-per-waterbody tables (Catchment Ranking, Ecological Classes, River Information, Farms, Sewerage Properties: left over from when each panel had its own Excel upload) became one, `waterbody_figures`. A figure the lookup doesn't have is left empty rather than the row left out. Catchment Ranking's "i" text stays under `catchment_rankings` in Datasets, as a panel's (like `risk_levels`). The admin page explains this above the diagram (the Data tables description in `diagram.yaml`), and each table's box says what it holds: **As downloaded**, **Worked out** or **Typed in** (`HOLDS` in `diagram.py`; an importer's table that's added up says `worked_out: true` in `diagram.yaml`, as Sewage Overflow Pressure does).
- **EA Scores has `status` (e.g. Poor) and `value` (e.g. 0.16) as separate columns,** so numbers stay numbers. (EA Scores went on 11 December 2026: its values and statuses are worked out at publish from EA Facts.)
- **The database holds data; the publish step works the figures out** (Tom, 11 December 2026, for scaling). Rules that were in code are in tables (Tom chose tables over code), so they can be changed on the admin page. The dashboard's River Information comes from the EA, and the Intervention Summary's counts and costs are added up from Intervention Waterbodies (Tom's choices).

**Catchments and the EA data**
- **Catchment details come from the EA's shapefile download.** It holds more than the GeoJSON: catchment names and IDs, and the hydromorphological designation.
- **River length comes from the EA web page,** because the API doesn't provide it. The current dashboard's lengths match neither source (Langham Lake: dashboard 13.9 km, EA 15.53 km).
- **Area is calculated from the outline.** It matches the EA's figures.
- **"River system" was dropped.** It isn't EA data, and if it's still wanted it would come from a hand-written table.
- **Upstream and downstream are stored as lists of IDs on `catchments`.** Names are looked up there. Estuaries aren't imported yet, so a few won't find a name.

**Filling tables: API, source file or Excel**
- **Source files, as the Power BI dashboard read them** (Tom, 18 November 2026: "the inputs on the left
  match the Excel sheets that go into the PowerBI … the transformation layer matches any formulas or stuff
  that Power BI does"). This replaces "an upload is an exact copy of the table" for the tables the Power BI
  worked out: each file has its own code (`importers/inputs/`), with the original's formulas. Tom's answers
  on scope (keep the importers, only files for today's dashboard, each file fills only its own tables,
  match the Power BI's ecological status) are in [POWERBI-INPUTS-PLAN.md](POWERBI-INPUTS-PLAN.md).
- **A source file is read by its column headings,** from its sheet (or the first with the headings), and
  matched to catchments by waterbody name. Rows for anywhere else are left out and listed in the preview,
  rather than refusing the file.
- **The formulas' numbers are in the code, not a table,** and the admin page shows them in words made from
  the same numbers. (Where each is in the Power BI file is still in the code, each step's `power_bi`, but no
  longer on the page since 20 November 2026.)
- **Each table on the dashboards has a number** (removed 11 December 2026, with the screenshots: Tom "I dont
  want this anymore") (Tom, 18 November 2026: "say I am looking at the dashboard and I think
  I want to update a specific table, I then look at the screenshot and see which number is pointing at it, I then
  find this number in the admin portal"). The numbers are fixed in `diagram.yaml` (a new table gets the next one up),
  so old screenshots stay right; they follow the diagram's order today. Catchments (1) and Locations (28) are
  numbered too, as the waterbodies' names, outlines and the list come from them. The screenshots are taken of
  Lower Little River Dart (GB108050014340), which has something in every panel, at 1600 pixels wide (narrower, the
  EA Data table scrolls). Where a part's data comes from two tables (e.g. the map: outlines from Catchments, colours
  from Ecological Classes), it has both numbers (`screenshots.json` says which is which).
- **One transformation per table** (Tom, 18 November 2026; replaced on 11 December 2026 by **What goes where**
  on each source, see above): the admin page's Transformation column has a box
  for each table, whose panel shows its inputs, the function (a step for each column: from which inputs and
  how) and the table. A test checks every column of every source file's tables is
  explained.
- **Each transformation is shown with real data** (Tom, 20 November 2026, kept in What goes where since 11 December: "an example of the table coming in,
  then the transformation with an actual example, then an example of the table out"). Its panel has three
  parts: **Coming in** (a few rows of the file, with only the columns used), **What's done** (each step, done to
  one waterbody's rows: its inputs' values, then its columns', or in words where that doesn't show it, e.g. "In
  2025, the median of 0.11392, 0.20192, 0.23981 and 0.14571 is 0.173815, which rounds to 0.174") and **Going
  out** (the rows they make in the table). The waterbody is the one with the most rows and figures, the same in
  every table the file fills. A source file's and an Excel table's are made from its last approved file when
  it's uploaded, and kept with the upload (the uploads table's `examples` column, `admin/examples.py`), as the EA
  classification facts file takes 30 seconds to read. Older uploads' were made the first time their panel was
  opened, and they're made again if a step's words change. A downloaded table's is copied into `diagram.yaml`
  (Hole Brook, which has something in every download), as its downloads aren't on the admin container; it says
  which download it's from. Water UK's plans has never had a file approved here, so its panel says so and shows
  the table as it is.
- **Source files first, downloads last** (Tom, 20 November 2026): the admin page's rows go source files, Excel
  tables, then the downloads, so what people upload is at the top. The numbers stay with their tables (as on the
  screenshots), so the page now reads 8 to 23, then 1 to 7. Catchments' line runs along its source's row and up
  into it.
- **Uploads and Publishes are off the admin page** (Tom, 20 November 2026, "so this is just a technical page"):
  `left_off` in `diagram.yaml`. They're still in the database and its backups, each upload is listed in its
  table's or source file's panel, and both can still be downloaded at `/admin/tables/<name>/download`.
- **A source file is one an outside organisation sends; anything the Biosphere writes is an Excel table** (Tom,
  20 November 2026: Improvement Information "is all generated by my colleague, I dont think it counts as a source
  file"). It had been a source file only because the Power BI read it. So River Status Text is an Excel table
  again (`filled_by: excel`), downloaded, edited and uploaded 1 to 1: each text in one cell, bullets as lines
  starting "- " (Alt+Enter between lines), the confidence just e.g. High. The colleague's old layout (a statement
  and 3 to 4 bullet columns, "(confidence: High)") is no longer read, and `importers/inputs/improvement_information.py`
  and its tests are gone. The Waterbody Lookup stays a source file, though the Biosphere keeps it by hand, as it has
  formulas (hectares, km, private sewerage per ha and its rating). On a server where Improvement Information was
  uploaded as a source file, its old upload records stay in the uploads table but aren't shown; cancel any of its
  uploads still waiting for approval before deploying, as they can't be approved any more.
- **The admin page has as few words as it can** (Tom, 20 November 2026: "much too wordy, I want it to be bare
  minimum words"). Gone: the "How the data tables are split" note and its key (each box still says As
  downloaded, Worked out or Typed in), the footer, the column headings' second lines, every mention of Power BI
  (the transformation boxes say **Formulas**; the steps' "In Power BI" lines and "the original" asides are
  gone), and the pages and panels each data table is on (the numbers and the numbered screenshots say that now;
  `dashboard` in `diagram.yaml` stays, as the numbers' check uses it). The numbered screenshots are a bare link.
  A source file's or Excel table's upload is two steps: **Get the latest file** (a source file's last approved
  file, as the example of what to upload; an Excel table's download) and **Upload it** (choose the file, Upload
  and preview), plus any upload waiting to be approved or any problems with the last one. The intro, the
  file's headings, the rules, the recent uploads and the links to the tables are gone. A download's panel is
  its website and command. The table descriptions in `schema.yaml` were shortened to what the data is (no
  "Filled by importer …", no pages it's shown on, no Power BI), and the Transformation panel keeps its detail,
  with shorter words around it. With the dashboard panels gone, the Data tables column is narrow and the
  diagram is at most 1500px wide.
- **Each table says how it's filled** with `filled_by` in the master file: `api` (an importer, in `importers/api/`), `excel` (the admin page, using the shared code in `importers/excel/`) or `input` (a source file uploaded as it came, with its own code in `importers/inputs/`). Only `excel` tables can be uploaded as an edited copy, and source files have their own uploads; every table can be downloaded. The diagram shows which is which.
- **An Excel table's upload is an exact copy of the table.** Same column names (any order), first sheet. No column mapping screen and no code per table. (Source files are the exception: see the first point above.)
- **Each upload replaces the whole table**, rather than only adding rows. One process covers adding, correcting and deleting, so no editing screen is needed. The workflow is: download, edit, upload.
- **The preview is the safety net.** It lists every row to be added, changed and deleted, and warns about deletions (strongly if it would empty the table). Nothing changes until someone approves.
- **Approval re-checks the preview.** If the table changed in between (e.g. the other person uploaded), approval is refused and the fresh preview is shown. This catches someone uploading from an out-of-date download.
- **Every uploaded file is kept, in the database** (the uploads table's `file` column, since 20 November 2026; before that in `imports/raw/<table>/`). Undo means downloading an earlier file and uploading it again. Since 20 November 2026 the admin page only links the last approved one (a source file's upload, step 1); earlier ones are at `/admin/uploads/<id>/file`. In the database, the files are in its backups (a `pg_dump`), and copying the database copies them. The importers' downloads stay in `imports/raw/`: they can always be downloaded again, and some are large. The 46 files there were copied in on 20 November and checked byte for byte; the copies in `imports/raw/` were left where they are.
- **Four example rows in each table's Columns sheet** (Tom, 20 November 2026: "I would like a few more rows in each"). Rows 2 to 5 under a table's columns on the admin page, so its shape shows (e.g. one row per kind of livestock). A column's `example` in schema.yaml is now a list, one value a row, and every column in a table needs as many (a single value is still allowed: one row); schema.py checks it. The rows are real rows from the database (mostly Langham Lake, or four waterbodies for one-row-per-waterbody tables), long text cut short with …, so the old single made-up row 2 was replaced too. Locations and Location Text only have North Devon, so their rows 3 to 5 are places that could be added (Exe, Tamar, South Devon), with "(the Exe's text)" and so on. The column card lists each different example in full.
- **Input for AI** (Tom, 20 November 2026: "go with your recommendations, one step, text, current text"). The Biosphere has an AI write River Status Text, which a colleague checks (the Power BI had a "Summary WB data for AI" export, `Reports/Summary WB data for AI.csv`). So the admin page has a section at the bottom (the rest of the page left as it is): choose a waterbody, download one file. **One step up and downstream**, from the EA's links in Catchments: the waterbodies that flow straight in, and the one it flows into, with the rest of the way down as one line of names (the whole river would be 30+ waterbodies for the lower Taw). **Plain text laid out in Markdown**, not Excel, as every AI reads it, pasted or attached, and it opens in Notepad. **The chosen waterbody's current text is in it**, so the AI can improve it; the neighbours' isn't, so earlier wording isn't copied across. No suggested prompt in it (the colleague has their own). Every data table about catchments is in it with no code per table, except Postcodes (left out), River Status Text (above) and EA Classifications (a grid, an item per row and a year per column, as it's most of the data otherwise); coordinates and row IDs are left out. The files are 27 KB (Welcombe Stream) to 166 KB (Torridge (Lew to Estuary), with 9 neighbours), roughly 7,000 to 40,000 tokens for an AI.
- **No "Work it out again" button** (Tom, 20 November 2026): it was added, then taken out the same day, as it added complications. After a formula changes, download the last approved file from its upload and upload it again; the preview shows what the new formula changes. Its `worked_out_again_from` column was dropped (no upload had used it).
- **Where the figures are worked out** (20 November 2026, README.md "Where the figures are worked out"): when the data comes in, anything that turns one file into each waterbody's figures (unit changes, densities, ratings, pressures, a habitat's share), so the preview shows the figures changing and each table holds what the dashboards show; when the dashboards are published (`figures.py`), anything that needs more than one table, a whole location, or chooses what to show (the latest year, the EA Data grid, failing elements, totals). Considered and not done: keeping the source files' rows in the database and working everything out at Publish, or keeping both (Tom asked, 20 November 2026). The preview would lose the figures, or there'd be twice as many tables, for no gain at this size.
- **Rows are matched by the primary key,** which is also the duplicate check: the same catchment, measure and year twice in a file is refused, with the Excel row numbers.
- **The API importers share only a few small pieces** (`importers/api/common.py`, 11 November 2026): `ImportProblem`, `replace_rows` (empty the table, then insert in batches of 5,000) and `run_folder` (`imports/raw/<table>/<date and time>/`). Each source's downloading and reading stays in its own module, because they really are different. No general framework that runs every importer the same way unless many more sources are added.
- **Excel tables can only have text, number, yes/no and date columns,** and need a primary key made of their own columns (no auto-numbered IDs). The schema tool enforces this. `real` and `numeric` are left out because stored values change slightly, so every upload would show them as changed.

**Admin login**
- **One name and password per person, checked by the Python app,** not a shared login. Uploads then record who made them, and one person can be removed without affecting the other.
- **Only password hashes are stored,** in `ADMIN_USERS` in `.env` (made with `docker compose run --rm admin hash-password <name>`). The login cookie is signed with `ADMIN_SECRET_KEY`, lasts 12 hours, and is never sent with requests from other sites.
- **Microsoft accounts (Entra ID) later,** only if many more people need access.
- **A limit on wrong passwords** (19 November 2026, BUG-REPORT.md C3): after 5 wrong passwords from one address, or
  for one name, in 15 minutes, that address or name waits until the first is 15 minutes old ("Too many wrong
  passwords. Try again in N minutes."), and even the right password is refused meanwhile. Kept in the admin
  container's memory (`passwords.Attempts`). Behind the front door, the visitor's address comes from Caddy's
  X-Forwarded-For (`FORWARDED_ALLOW_IPS` in `docker-compose.front-door.yml`); without that, everyone would share
  one address. Someone guessing at `tom` also makes Tom wait: accepted, as better than unlimited guessing.

**The dashboard**
- **Plain web pages, not a JavaScript app.** The dashboard only shows data (tables and a simple map), so the publish step writes the data straight into the pages, as the admin page does with its diagram. There are no API calls and no build step. React and TypeScript were considered: they'd only pay off for a much more interactive dashboard.
- **The publish step has two halves:** `collect.py` gathers a location's data and knows nothing about web pages; `site.py` and the templates turn it into pages. A different front end could reuse the first half.
- **The pages copy the original dashboard's five tabs and colours** (29 October 2026). Each tab except the Overview has a page per catchment (`<tab>/<catchment ID>/`) and one before a catchment is chosen (`<tab>/`). Clicking the map stays on the same tab, as in the original.
- **The Overview is switched off for now** (Tom, 29 October 2026; he'll bring it back later). It's still built and tested: `SHOW_OVERVIEW = True` in `site.py` brings it back as the front page. Until then the front page is River Status before a catchment is chosen.
- **A panel is shown empty while its table has no rows for the catchment,** with its headings (and table headings) only. Every panel now has a table (5 November 2026), except the Overview's photo and the logo.
- **Calculations are in `figures.py`:** each catchment's latest ecological status (for the map colours and the Overview counts), the EA scoring grid, failing elements, RNAGs, each habitat's % of the catchment, the storm overflow table, and the Catchment Dashboard's totals. Livestock densities, the phosphate split, sewerage per ha, ranking and relative coverage used to be here or typed in; since 18 November 2026 they're worked out when their source file is uploaded (`importers/inputs/`, POWERBI-INPUTS-PLAN.md).
- **A new data table no longer appears by itself:** it needs a place on a page. The original layout has no space for a generic table.
- **The "i" buttons show the table's text from Datasets,** with the table's title as the heading, and are greyed out until it has a row. The text is split into paragraphs and lists like the other hand-written text. A web address in it is shown as plain text, not a link.
- **Tables are sortable** by clicking a heading (a small script, `static/sort.js`). Numbers sort as numbers, and empty cells always go last.
- **Choosing another catchment keeps your place** (Tom, 12 November 2026). Clicking a catchment on a Waterbody Dashboard map, a tab, an upstream or downstream river, or a management / operational catchment button on the Catchment Dashboard opens the new page scrolled to where you were, not at the top. Those pages share a layout, so you stay on the same panel. A small script (`static/keep-scroll.js`) does it for links inside anything marked `data-keep-scroll`, and `map.js` asks it to when its map has `data-keep-scroll`. The position is kept in the browser tab's session storage, only for the page being opened and only for 30 seconds. The view cards at the top still open at the top. Without the script, pages open at the top as before.
- **Maps: Leaflet over OpenStreetMap,** with the catchment outlines coloured by ecological status (the colours are in `style.css`) and the rivers drawn on top. The original has no background map or rivers; Tom preferred them (29 October 2026). Leaflet is copied into the project rather than loaded from elsewhere.
- **One self-contained folder per location** (`published/north-devon/`), so each can later be served at its own address. Each folder is built alongside the old one and swapped in, so a half-written dashboard is never served.
- **A location's web address comes from its name** (North Devon → `north-devon`), for now.

**EA data** (29 October 2026)
- **The EA's real classifications replace EA Scores on the dashboard.** They come from the Catchment Data Explorer (`importer classifications`), one download per management catchment, so all 92 rivers take two downloads. They give a status for each item and year but **no values** (e.g. Fish EQR 0.36). Since 5 November 2026 the values come from EA Scores (Excel), shown beside the EA's statuses (see "The new tables").
- **The latest classification year is 2022.** The Catchment Data Explorer doesn't have 2025 yet (the EA publishes it separately on data.gov.uk), so the side panel shows 2022, 2019 and 2016.
- **Where a year was classified in two cycles** (2019 in cycles 2 and 3), the later cycle is used.
- **The EA Data grid shows the items on the original dashboard** (Ecological, Fish, Phosphate and so on, plus Specific pollutants and Chemical), not the EA's 60-odd single chemicals.
- **Failing elements: the original's ten items** (Fish, Invertebrates, Macrophytes and Phytobenthos sub elements, Ammonia, Dissolved Oxygen, Phosphate, pH, Specific pollutants and Temperature) when Moderate, Poor or Bad in the catchment's latest year, or "None" (Tom, 19 November 2026, BUG-REPORT.md C1). Before, it listed every element below Good, which differed from the original for Venn, Coney Gut, Taw Estuary and West Okement; it now follows the original's 2022 rule for every waterbody.
- **EA RNAGs: the activities the EA gives in its latest cycle,** leaving out "Not applicable". Also matches the original for Langham Lake.
- **Storm overflows are tied to a catchment by the WFD waterbody ID in the EA's return,** not by location. This reproduces the original's figures exactly for Langham Lake. About a third of South West Water's overflows have no waterbody ID (mostly into estuaries and the sea) and are left out; a few on North Devon streams are among them (e.g. Fremington).
- **Storm overflow hours are rounded with halves up** (1462.5 → 1463), as on the original. Durations typed as
  text ("02:30:00", "123:45:00") are read too, as the original did (BUG-REPORT.md C4: 1,450 of Anglian Water's
  2025 cells; none of South West Water's), and a duration in a date-time cell no longer comes out 24 hours high (C5).
- **One name for outlets in different places** (BUG-REPORT.md C9, 19 November 2026): where the return gives two
  outlets in one year the same site name, the Sewerage Data table has a row for each, named with its grid reference,
  e.g. MIDDLE MARWOOD STW_SSO_MARWOOD (SS 5331 3739), and they count as two. The return's IDs can't link the years
  (none before 2023, a new format in 2024), so the grid reference does. Rows with the same name and place in a year
  (WEST STREET SPS_PSCSOEO_SOUTH MOLTON, 2021 and 2022) can't be told apart, so they're still added together, as on
  the original. In 2021 the two are identical (34.98 hours each, 24 spills each), so may be the same overflow listed
  twice in the return: worth asking the EA or South West Water. Blank or "#N/A" hours mean no figure (e.g. no monitor yet), not zero, and an overflow with no figures at all is left out, as on the original. The map shows where each overflow was in its latest year (some moved slightly).
- **The storm overflow returns are read for every water company,** by their column headings, so other locations work too. The years read start at 2021; the dashboard shows the latest five.
- **River obstacles come from River Obstacles** (the EA and The Rivers Trust), via its public map service, and are tied to the catchment whose outline they're inside. Obstacle 39245 in Langham Lake matches the original.
- **Licences:** the EA data is Open Government Licence; River Obstacles is CC BY-SA 4.0. Both are credited in the dashboard's footer. Offering River Obstacles as a download would bring in CC BY-SA's "share alike" condition.

**The postcode search** (Tom, 13 November 2026: "go ahead with option 1, I dont like nearest catchment, just say it is outside the catchments")
- **The Waterbody Dashboard's map panel has a postcode box:** "Click the map to select a river catchment, or enter a postcode", with "EX37 9AY" in light grey in the box until it's clicked (Tom, 13 November 2026: it wasn't clear what the box was for). It's a real postcode, in Langham Lake, so trying it works; a made-up one would say "outside". It's written into `templates/macros.html`, so another location would need its own. A postcode opens the catchment it's in, on the same tab and scrolled to the same place, as clicking the map does, and the page then says "EX36 3AA is in Nadrid Water." beside the Go button (below it if there isn't room).
- **The heading is sized to the panel so it fits on one line** (Tom: "preferably so it all fits on one line"), from 1.05rem down to 0.8rem (the footer's size), where it wraps instead. With Windows' Segoe UI it's on one line on screens 1536 px wide and up (12.8 px there, 16 px at 1920 px), and two lines at 1366 px and below. One line there would need about 11 px text.
- **Still static, with no server code and no outside service.** The publish step writes the location's postcodes into `postcodes/<district>.json` (e.g. `EX36.json`: `{"3AA": "<catchment ID>", ...}`), one small file per district (19 files, 168 KB, the biggest 19 KB). `static/postcode.js` fetches only the one it needs. postcodes.io (a free lookup service) was the other option, turned down because each visitor's postcode would go to a third party and the search would depend on it.
- **The postcodes come from Ordnance Survey's Code-Point Open** (free, OS OpenData licence), the centre point of every postcode in Great Britain, via `importer postcodes`. The importer keeps the postcodes whose centre is inside a catchment's outline (checked in PostGIS, like River Obstacles). A postcode that crosses a boundary goes to the catchment its centre is in.
- **A postcode outside every catchment is just "outside the North Devon catchments"**, with no "nearest catchment" (Tom). That's a lot of the towns: only 5,104 of the 10,183 postcodes around the catchments are inside one. Central Barnstaple (all of EX31 1xx) is outside, as are about 70% of EX31 and EX34 (Ilfracombe) and half of EX39 (Bideford), because they're by the estuaries or the sea, which aren't imported. EX19, EX36, EX37 and EX38 are all, or almost all, inside. Importing estuaries and coastal waters (Open questions) would cover more.
- **A misspelt postcode that looks like a real one also says "outside",** since only the postcodes inside are published. One that isn't shaped like a postcode (e.g. "EX36") says "That doesn't look like a full postcode".
- **The page only says which catchment a postcode is in after checking it,** so a link with `?postcode=` on the end can't make it say something untrue.
- **The footer credits Ordnance Survey, Royal Mail and National Statistics,** as Code-Point Open's licence asks, with the year of the publish. The box and the credit only appear while the Postcodes table has rows for the location.
- **Ordnance Survey updates Code-Point Open every three months** (the one imported is October 2026). Re-run `importer postcodes`, then publish.
- **Tried in a real browser** (headless Chromium): a postcode inside, outside, in a district with no file, half a postcode, one in the catchment already shown, a link naming the wrong catchment, the tab and scroll position kept, and a phone-width screen.
- **Not on the test VM yet.** To put it there: pull, `schema apply`, `importer postcodes`, then publish (all with `--build`).

**Choosing a catchment by name** (Tom, 13 November 2026: "a dropdown where all the catchments are listed … alphabetical and grouped and the user just selects")
- **A list of every waterbody, under the postcode box** on the Waterbody Dashboard's map panel ("Or choose from the list"). Choosing one opens it on the same tab, scrolled to the same place, as clicking the map does. On a waterbody's page, the list shows that waterbody.
- **A to Z, or "By area":** a small switch to the left of the list (Tom, 13 November 2026), or above it when there isn't room for "Or choose from the list" beside it (screens 1366 px wide and below; phones have room), puts the waterbodies under their EA operational catchments instead, A to Z within each: Hartland and Clovelly Streams (3), Taw and North Devon Streams (52) and Torridge (37), the same groups as the Catchment Dashboard's buttons. A to Z is the default. The browser remembers the choice (local storage) for the next page. The switch only appears when a location's waterbodies are in more than one operational catchment.
- **The page lists them A to Z, and `static/catchment-list.js` regroups them,** so nothing else is published. No two North Devon waterbodies share a name.

**The four views** (Tom, 5 November 2026)
- **Cards across the top of every page** choose the view: Waterbody Dashboard (the four tabs we
  already had, unchanged in layout), Catchment Dashboard, Intervention Management and Catchment
  Insights, as in the new reference images (`Overview.jpg`, `Catchment Dashboard.jpg`, ...). The
  current one is greyed. The front page is still the Waterbody Dashboard's River Status.
- **The card pictures are stand-ins,** cut from the reference screenshots
  (`publish/static/cards/`), so they're small. Replace them with the real pictures, keeping the
  names.
- **The "EA Inspections" tab** in the newer Waterbody Dashboard in `Overview.jpg` was left out:
  Tom said to keep the Waterbody Dashboard as in 1–5.jpg.
- **The Catchment Dashboard is one big map with its panels laid over it,** as in the image. On a
  phone the panels go below the map. The map fits the catchments into the space beside the panels.
- **Its operational catchment buttons each open a page** (`catchment-dashboard/torridge/`) with
  the map zoomed to them (the rest faded) and every count and total narrowed to their waterbodies.
  A management catchment that is the whole location is the Catchment Dashboard's front page.
  Its waterbodies can't be clicked (Tom, 13 November 2026; they used to open the Waterbody
  Dashboard). Hovering still shows a waterbody's name and status, with no highlight.
- **The Catchment Dashboard's text is one set per location** (`location_text`), and stays the
  same when an operational catchment is chosen, as a Power BI text box would. Text per
  operational catchment would be a small change if it's wanted.
- **Its figures are added up from the waterbodies' rows** (farms, properties, habitat), so
  nothing is stored twice. When only some waterbodies have figures, the total says so, e.g.
  "(2 of 92 waterbodies)". Habitat % is of the area of the waterbodies with habitat figures.
- **"SWW sewage outflows (CSO & STW)" is counted from the storm overflow returns**: the overflows
  into the location's waterbodies in the latest year (152 for North Devon). The original shows 167
  because it counts every site name in all five years' returns (POWERBI-BUG-REPORT.md, P6); its
  2025 count would be 150. Overflows with no waterbody ID are left out (see Open questions).
  Where the return has one name for outlets in different places in a year, each outlet counts
  (BUG-REPORT.md, C9; none in 2025).
- **The water company's name comes from the storm overflow data** ("South West Water"), so the
  labels say "Properties on South West Water sewerage" rather than "SWW".
- **Intervention Management and Catchment Insights are placeholders:** the focus-area buttons
  work, each showing its name and "This section is under development." Critical Path used to
  show a starting position (rivers, good, failing) from the EA's classifications; Tom had it
  made the same as the others (6 November 2026). A small script (`static/tabs.js`) switches between sections; without it
  every section is shown.

**The new tables** (Tom, 5 November 2026)
- **A table for every panel,** all filled by Excel upload, so the data can be uploaded as it
  arrives. Each shows on the pages as soon as it has rows.
- **Tables about a whole location have a `location_id` instead of a `catchment_id`** (the rule
  in the master file now allows either, but not both). `location_text` is the first. In its
  Excel file, North Devon is location 1. The admin diagram joins it to Locations.
- **Since replaced (18 November 2026, by the source files):** livestock density, % of catchment,
  private sewerage per ha, ranking, relative coverage and density rating are now worked out when
  their source file is uploaded, with the Power BI's formulas, and stored; the Continuous / Diffuse
  split is the EA's own (SAGIS). Risk Levels has gone: each tile is in the table it's worked out in
  (Sewage Overflow Pressure, Sewerage Properties, Livestock Pressure, ESME Risk Levels). Only the
  Catchment Dashboard's totals are still worked out when publishing.
- **Hand-written text is in Excel cells:** Alt+Enter starts a new line, a blank line a new
  paragraph, and lines starting with "- ", "* " or "•" become a list. It's always shown as typed,
  never as HTML.
- **EA Scores now holds the measured values behind the EA's statuses** (e.g. Fish (EQR) 0.36),
  named as on the original's EA Data page; EA Thresholds holds each measure's thresholds, per
  catchment because some depend on the river's type. The EA Data grid places each measure as on
  the original (the list is `MEASURES` in `figures.py`): an item with one measure shows its values
  in its own row (e.g. "Fish (EQR)" instead of "Fish"), coloured by the EA's status; an item with
  several (Invertebrates, pH) keeps its row of statuses with a row for each measure below. Any
  other measure goes at the bottom. Values show at least 2 decimal places, more if given (0.057).
- **The Sewerage page's two explanations** (intermittent and continuous discharges) are the same
  for every waterbody, so they're in Location Text.

**Locations**
- **Just a name and a list of catchment IDs.** Other location details (intro text, photo, branding, contact email) will go in location tables. Whatever saves a location must check the IDs exist, because the database can't check IDs inside a list.

**Hosting**
- **One Azure VM running Docker Compose,** with the option to move to separate Azure services if it grows (PLAN.md §5.5).
- **Caddy for the web server** (when the VM is set up), rather than nginx, because it gets and renews the HTTPS certificates itself. It only does HTTPS and serving files: the login is in the Python app. Until it's added, the live admin page is only reachable through an SSH tunnel.
- **Three Compose files:** shared, dev (loaded automatically) and live (chosen by `COMPOSE_FILE` in the server's `.env`). Passwords on the server have no defaults.
- **The data map is a page in the admin site, behind the login** (Tom, 5 November 2026), rather than a file opened from disk or a page at an unlisted address. The admin page makes it from `schema.yaml` when it's opened, so there's no file to rebuild and it's on the live server with no extra setup.
- **The data map is a flow diagram** (Tom, 5 November 2026), chosen from five designs: where the data comes from → tables → Catchments → dashboards, with a panel of details when a table is clicked. It replaced the original page of text and tables.
- **The data map became the admin page** (Tom, 5 November 2026). Logging in goes straight to the diagram, headed "Your data"; the list of tables and each table's own page are gone. An Excel table's details panel has the download, the upload and its recent uploads (and any upload waiting to be approved, also shown on the table's box). The preview stays a full page, because it can list hundreds of rows; approving or cancelling goes back to the diagram with the table's panel open. An upload's problems are shown in the panel too. Its code moved from `datamap/` into `admin/` (`diagram.py`, `diagram.yaml`, `templates/home.html`), since it's no longer optional. The old addresses (`/admin/data-map`, `/admin/tables/<table>`) redirect to it.
- **Upload on the left, download for every table** (Tom, 5 November 2026). The diagram's key and introduction were removed, and its column headings now say which are tables: "Data tables", "Catchments table", "Locations table". Each Excel table has its own box in the left-hand column ("where the data comes from") with an **Upload data** button, which opens the upload (download, edit, upload, recent uploads, any upload waiting to be approved); approving, cancelling or a problem with the file comes back to it (`/admin#upload-<table>`). Clicking any table, Excel or not, shows its details and a **Download as Excel** button (`/admin#<table>`). Only Excel tables can be uploaded. Map shapes (the catchment outline and river line) are left out of downloads: each is thousands of coordinates, no use in Excel, and the longest North Devon outline (22,555 characters) is already two-thirds of what an Excel cell holds, so bigger catchments elsewhere could go over; lists of IDs become comma-separated text, and times are in UK time.
- **Every table has its own "where the data comes from" box, and a table's panel is only about the table** (Tom, 5 November 2026). Clicking a table shows just its title, its name in the database, its description, **Download as Excel** and its columns; the row count, "one row for each", where it comes from and the Links section were removed. Where its data comes from moved to its box in the left-hand column: one per import command (so EA Classifications and EA RNAGs, both filled by `importer classifications`, share one), and one per other table. The boxes are wide and two lines high, with their button beside "API" (or "Uploaded in Excel"). A downloaded box opens the source's website (`url` in `diagram.yaml`, which must start with https://) and its command (`/admin#from-<table>`, for any of its tables); a housekeeping box opens its note; an Excel table's opens Upload data (`/admin#upload-<table>`). Source names say "EA" rather than "Environment Agency" (only on the admin page: the dashboard's licence credits still say it in full). Catchments stays in the third column, joined by a line to its own box in the top row. Locations has no box on the left: it's the dashboards' list, changed with a database command (see OPERATING.md).
- **A "Transformation" step between where the data comes from and its tables** (Tom, 5 November 2026; the column was removed on 11 December 2026, as it had become only mapping), as the diagram's second column, so data can one day arrive in another layout (e.g. a file someone was sent, uploaded as it is) and be changed to fit the table. Every Excel upload is **1 to 1 for now** (a dashed box, "No change, for now"): the file must already be in the table's layout. Each downloaded source's box says "Reshaped" and, when clicked, lists in a few steps what its importer does to the downloads (`transformation` under `filled` in `diagram.yaml`). Housekeeping tables have none. Clicking opens `/admin#transform-<table>`. The wide layout now needs a screen at least 960px wide (it was 860px); narrower ones get the stacked layout. Only the page shows the step so far: the Excel upload code has no transformation in it yet. When the first one is needed, it would go just before `read_upload` in `importers/excel/workbook.py`, with its steps written under `filled` in `diagram.yaml`.
- **The text under the dashboards is laid out as on the original** (Tom, 6 November 2026; `UnderWaterbodyDashboard.jpg`, `UnderCatchmentDashboard.jpg`): an introduction (on the Waterbody Dashboard, in a grey box), bullets, "Understanding the dashboard", then grey sections that open and close (+ / −), the first one open. It's Tom's text, in Location Text (upload 17), with formatting marks added; the Waterbody one is about 13,500 characters, well within an Excel cell's 32,767. **Every hand-written text box now uses the same few Markdown marks** (`publish/text.py`, using the `markdown-it-py` library): bullets (`-` or `•`, two spaces in for a bullet inside a bullet), `**bold**`, `[words](https://…)` links, `## heading`, `### section` (opens and closes), `#### small heading` and `> grey box`; web and email addresses become links by themselves. Nothing else in Markdown is switched on, so typed HTML, file paths and underscores show as typed, and a link that would run a script isn't made. The rules are in Location Text's description on the admin page. **The contact email column was dropped,** as the email is now in the text itself (it was the same address); the automatic "If you have any queries…" sentence went with it. The text under the dashboards is in Arial, as on the original and like the cards at the top.
- **Datasets is just a table name and its "i" text, uploaded in Excel** (Tom, 6 November 2026). It had a numbered ID, name, description, source, link, date, caveats, "national" and two timestamps, but nothing could fill it (only a database command), and the name and source repeated `schema.yaml` and `diagram.yaml`. Now it's two columns, keyed by the table's name, with one free-text box for whatever the "i" should say. It moved out of Housekeeping into the Excel tables, with its own Upload data box, and its box says it's behind the "i" buttons on every dashboard page. Only 7 of the 17 data tables have an "i" button (EA Classifications, Catchment Ranking, Risk Levels, Habitat & Land Use, Livestock, Phosphate Sources, Sewerage Improvements); a row for any other table is kept but not shown. Changing its primary key needed the schema tool to learn to change keys (`_primary_key_changes` in `db/sync.py`; before, it only warned, and `apply` would have left the table with no key).
- **Each data table's box lists where it's shown on the dashboards** (Tom, 6 November 2026; taken off again 20 November 2026, as the numbered screenshots do it), so someone looking at a panel (e.g. "Intervention hypothesis") can find the table to update. Each box in the "Data tables" column lists the pages and, as small tags, the panels on them. The same panel name can come from different tables on different pages: "Intervention hypothesis" is River Status Text on the River Status tab, but Location Text on the Catchment Dashboard. The list is `dashboard` in `diagram.yaml`, written page by page in the dashboards' order, so it has to be changed by hand when a panel is added, renamed or moved; a test checks every data table is on it. To make room, the page is wider (up to 1840px, from 1440px) and the Data tables column takes most of the extra. On screens 1600px and wider the panels sit beside the table's name; on narrower ones they go under it, so the page is longer there. The Catchments table (River Information, the map outlines) isn't listed, as it isn't in that column.


**The Publish button** (agreed 10 November, built 11 November 2026)
- **A Publish button at the top of the admin page,** rather than publishing automatically after
  every approval, so several uploads can be approved, checked, then published at once, and
  nothing goes public as soon as it's approved. It runs the same code as
  `docker compose run --rm publish` (`publish/run.py`), which takes about 4 seconds for North
  Devon, so the page simply waits for it ("Publishing…").
- **Every publish is recorded in a `publishes` table** (when, and who), by the button and the
  command alike. The box beside the button uses it: "2 uploads approved since the last
  publish, so not on it yet: Datasets and Location Text", or "Everything approved is on it",
  with when and by whom it was last published. Until the first publish is recorded it says
  "No publish recorded yet", as earlier publishes weren't recorded.
- **Only Excel uploads are counted.** The importers don't record their runs, so after an import,
  publish anyway.
- **Only one publish at a time** (a lock in the database), so two people pressing Publish, or a
  double click, can't write the same folders at once. The second waits, then publishes again.
- **The box is on the left, under "Your data",** so it can still be seen beside an open panel,
  e.g. straight after approving an upload. The approval message now ends "It will be on the
  public dashboard once you publish."
- **The admin container can now write to `published/`** (both Compose setups), as the publish
  container could. On the live server, the admin page needs `docker compose up -d --build`
  and `schema apply` for this.

**Intervention Management** (Tom, 12 November 2026: "recreate the intervention management page the same as it is there")
- **Copied from the North Devon Biosphere's own pages,** <https://www.northdevonbiosphere.org.uk/north-devon-catchment-interventions.html>
  and the 16 pages under it, read in a browser (the text, tables and their formatting) and uploaded through the admin page
  (uploads 35 to 38). It isn't in `Reference/ReferenceData`: only `Interventions table.xlsx` is close, and it's an older
  version of the waterbody lists (different counts, and no funding, delivery or groups). A backup from just before is
  `backups/before-intervention-management-2026-11-12.dump`.
- **Three new tables and four Location Text columns** (`schema.yaml`): Intervention Types (one row per type of
  intervention: its summary line, its Interventions Detail overview and progress, and its group headings), Intervention
  Waterbodies (one row per waterbody and type), Intervention Unit Costs (one row per type), and Location Text's
  `critical_path`, `unit_costs_purpose`, `intervention_summary` and `community_action`.
- **The figures are as the website shows them, not added up,** because the website's own figures don't agree with each other
  (Open questions), and the summary's % available is a judgement. Only the summary's "Total" lines are worked out (`SummaryPart`
  in `figures.py`), from the lines above them, so they're 0.1–0.2 different from the website's (e.g. c.£366.1m available, where
  it says c.£366.2m). The overview's figures are kept as written (e.g. "£120m (£42m already secured in AMP8 & AMP9)").
- **Waterbody costs and funding are numbers** (so the tables sort and could be added up later), shown as £3m or £2.04m from a
  million, and £16,000 below (the website mixes £16k, £300,000 and £1,008k). An empty Funding Available shows nothing, as
  on the website, and 0 shows £0.
- **Each waterbody's name links to its River Status page,** which the website's don't. A note after the name (e.g.
  "– active mine impacts") is its own column. The website's spellings Mussell Brook, Wooleigh Brook and Upper Little River
  Dart River are the EA's Mussel Brook, Woolleigh Brook and Upper Little Dart River.
- **Interventions Detail is one page with a second row of tabs** (the twelve interventions), like the focus areas above it,
  rather than a page each as on the website. `tabs.js` now copes with a set of tabs inside another, and a link to
  `#intervention-9` opens both. A type's button says its `button` text (e.g. "Farming rules enforcement"), or its name.
- **A line of just `---` starts a new box** in the Critical Path text (`boxes` in `publish/text.py`), for its three boxes.
- **The layout copies the website's:** yellow panels with pale boxes for Critical Path, Unit Cost and Interventions Detail,
  white for the Summary and Community Action, its blue table headings, light blue and green summary rows, and Arial
  (the website uses Jost). The "under development" note is gone from this view; Catchment Insights keeps it.
- **River Status's interventions come from the same tables** (Tom, 12 November 2026): the waterbody's rows in Intervention
  Waterbodies, as Intervention, Size of Intervention, Estimated Cost and Lead (the columns the original's v9 used), grouped
  as in the Intervention Summary (Priority interventions, then Secondary interventions) rather than Primary / Contingency,
  which the new data doesn't have per waterbody. Each intervention links to its page in Intervention Management. The old
  Interventions table (desired change, lead partner, actions, how we'll know) is out of `schema.yaml`. Tom dropped it from the local database the same day (`schema apply --allow-data-loss`). Its 240 rows are in
  `backups/before-dropping-old-interventions-2026-11-12.dump` and in its kept upload,
  `imports/raw/interventions/2026-11-12_135154_29.xlsx`.
- **Left out:** the two photos on Community Action (people at Taw and Torridge River Champions events). There's no way to add
  pictures to the dashboard yet, and they show identifiable people (Open questions).

**Catchment Insights** (Tom, 12 November 2026: "I don't think we should store this into the database for now")
- **Copied from the North Devon Biosphere's pages** (<https://www.northdevonbiosphere.org.uk/north-devon-catchment-insights.html>
  and its eight focus areas): each focus area's questions, in groups under headings, shown as rows that open (+ / −). None has
  an answer yet (the first in five areas says "..."), and Intervention Strategy, Funding & Delivery and Other are just "TBC",
  as on their pages. The "under development" note stays at the top, as on theirs.
- **In a file, not the database:** `backend/catalyst/publish/content/north-devon/catchment-insights.yaml`, one folder per
  location (by its web address), so another location doesn't show North Devon's questions; a location with no file shows
  "This section is under development." To add an answer, put `answer:` under its question (the same marks as the other
  text: bullets, **bold**, links), then publish. On the live server that's a code change: commit, pull and
  `docker compose run --build --rm publish`. A focus area named differently from its button, or a question with no
  `question:` line, stops the publish with a message rather than going missing (`catchment_insights` in `site.py`).
- **The layout copies theirs:** a blue box per group (#3387a2) with grey rows in capitals, opening to a pale panel, in Arial.
  The rows are plain `<details>`, so they open without any script.

**Loading the Waterbody Scorecards data** (Tom, 12 November 2026: "keep the structure of the
database the same, so literally just adding the data")
- **No change to `schema.yaml` or the code.** Each table's file was built from the sources and
  uploaded through the admin page like any other upload. Where a source doesn't fit a table
  without new columns, it was left out (listed under Open questions).
- **The original's rules were read from its Power BI file** (`Waterbody Scorecard Dashboard
  v9.pbix`: its calculated columns, measures and Power Query steps), so risk levels, density
  ratings and relative coverage are worked out exactly as the original did, not typed in. That
  answers most of PLAN.md §9.3 for now; the rules live only in the built files, so new data
  needs them applying again (or, later, in the code).
- **EA Scores' status is worked out from the thresholds,** as the original coloured its values
  (e.g. phosphate below Good's threshold is Good). The dashboard still prefers the EA's own
  status where it classifies the item itself (e.g. Fish).
- **Values are rounded:** EQRs, ammonia and phosphate to 3 decimal places, dissolved oxygen,
  temperature and pH to 2, so the page shows 0.363 and 89.69 rather than 0.3626 and 89.68999.
  Statuses were worked out before rounding.
- **Phosphate's Continuous is STW (SWW) + CSOs (SWW),** everything else Diffuse. That
  reproduces the EA's "Point" figure in 81 of 91 waterbodies, including Langham Lake's 61.0 /
  39.0. The other 10 (mostly on the Taw and Mole) differ by up to 30 points, because the EA's
  Point figure includes phosphate from upstream. See Open questions.
- **Works with several overflows** (12 sites, e.g. Okehampton STW) have a row per overflow in
  Sewerage Improvements, named with Water UK's ID, e.g. "OKEHAMPTON STW (SWW0562)", because
  the table allows one row per site name in a waterbody. The 24 North Devon overflows Water UK
  marks "Not part of a river WB catchment" are left out.
- **Left out rather than guessed:** Upper East Lyn River's farm count (blank in the source),
  Burcombe Stream's dairy cattle (APHA gives "Less than 5"), Bradwell Stream's phosphate sources
  (not in SAGIS), and the 12 empty rows in the interventions file (waterbodies already at Good).
- **The "i" text for Risk Levels leaves out "SWW Treated Sewage",** the original's ninth risk,
  which has no tile here.
- **`FARM COUNTS 2026_09_11.xlsx` has farmers' names, addresses, phone numbers and emails.**
  Nothing was taken from it: its per-waterbody counts (Sheet3) are the same as Waterbody
  Lookup's FARMS for all 91, so Waterbody Lookup was used. Its personal details must never go
  into the database or the dashboard.

---

**Hosting the demo (11 November 2026)**
- **The client demo goes on IGI's shared test VM** (20.39.226.55), next to Brownfield GIS, rather than on a VM of its own. The dedicated VM in PLAN.md §6.2 is for when the platform is built properly. **Deployed 12 November 2026, waiting for the DNS record** (see "Deployed to the test VM", below).
- **Address: `rivers.smartbiosphere.com`.** Plain English for the public, where "catchment" and "intervention" are jargon. The other options were `riverrecovery` and `riverhealth`. `riveraction` was avoided because River Action is a well-known campaign group. The separate live sensor dashboard (on Azure App Service) will have its own smartbiosphere.com address.
- **A shared front door owns the web ports.** Only one program on a machine can use ports 80 and 443, so a Caddy server from the [front-door](https://github.com/tom-igi/front-door) repo sends each address to its app and gets the HTTPS certificates. So on that VM, this app doesn't run the web server of its own that PLAN.md §5.1 describes. Instead, `docker-compose.front-door.yml` adds a small `web` container for `published/` and moves the database to port 5433.
- **The address opens North Devon directly** (a redirect from `/` to `/north-devon/`), because smartbiosphere.com is North Devon's. The list of locations is still at `/index.html`.
- **The front door gets the certificate on the first visit** (Tom, 12 November 2026), so the address works as soon as smartbiosphere.com's IT person adds the DNS record, with nothing to do on the VM then. `rivers.caddy` in the front-door repo is switched on with Caddy's *on-demand* certificates (`tls { on_demand }`): Caddy doesn't ask Let's Encrypt when it starts, only during the first visit, and visitors can only arrive once the DNS points at the VM. Without it, Caddy would ask straight away, fail while there's no DNS record, and retry less and less often. Tested locally with Caddy 2.10 (the VM's version): it starts without asking, and a visit makes it ask. Until the DNS record is there, the admin page is reached through an SSH tunnel to its container (README.md, step 9).
- **On the live server, the database's files are in `db-data/`** in the app's folder (Tom, 12 November 2026), rather than a Docker volume, so everything for the app is in `/opt/catchment-catalyst`. `docker-compose.prod.yml` does this, so your machine still uses the volume. On the server, `docker compose down -v` no longer deletes the database. Copying the folder isn't a backup: backups still use `pg_dump`.
- **The test VM has room** (12 November 2026): 2.9 GB of memory available (the app uses about 0.5 GB) and 19 GB of disk free. It has no swap. Don't use its `/mnt` disk: that's Azure's temporary disk, wiped when the VM is deallocated.

**Deployed to the test VM (12 November 2026)**
- **Running in `/opt/catchment-catalyst`,** with the front door's `rivers.caddy` switched on (on demand). **Waiting only for the DNS record** (an A record `rivers` → `20.39.226.55`, asked of smartbiosphere.com's IT person). Then check `getent hosts rivers.smartbiosphere.com` on the VM and open <https://rivers.smartbiosphere.com>: the first visit gets the certificate.
- **The data was copied from Tom's laptop** instead of importing and uploading again (README steps 7 and 9): `pg_dump` here, `pg_restore --no-owner --no-privileges` into the VM's empty database (no `schema apply` first), `imports/raw/` copied with `scp`, then `schema plan` and `publish`. Tested locally first in a throwaway live-style copy: every table's rows matched, `schema plan` said the database matches, and the published pages matched (apart from code changed since the laptop's last publish). The README still describes the import-and-upload route; updating it is offered.
- **The live admin login is `tom`** (made with `hash-password`).
- **Before the DNS record, view it through an SSH tunnel** to the containers (their addresses from `docker inspect … catchment-catalyst-web-1 catchment-catalyst-admin-1`): dashboards at <http://localhost:8081/north-devon/>, admin at <http://localhost:8001/admin>.
- **SSH from WSL to the VM** works since WSL's own key was added to the VM's `~/.ssh/authorized_keys` (Windows already had its own, different key).
- **Updating the VM after 20 November 2026: copy the database from the laptop again,** as above. The uploaded files are in the database now (the uploads table's `file` column), so `imports/raw/` no longer needs copying for them, and the admin container no longer mounts `imports/`. The Transformation panels' examples (the uploads table's `examples` column) come with it too. A `git pull` and `schema apply` alone would be refused (the required `file` column can't be added to the VM's existing uploads), which is safe: nothing would change.
- **Still to do:** nightly backups (until then, the only copy of the live data is `backups/catalyst.dump` on the laptop, as of 12 November) and OPERATING.md §2 and §3. **To start again on the VM:** `docker compose down` in the folder first, then `sudo rm -rf /opt/catchment-catalyst` (the database is in `db-data/`, so nothing is left elsewhere apart from Docker images).
- **The dashboards can be embedded** in another site, such as Smart Biosphere's (no `X-Frame-Options`). The admin page can't be.

---

## Open questions

- **Web address for each location:** for now it comes from the name (`north-devon`). North Devon's demo is at `rivers.smartbiosphere.com` (above). For other locations: will each have its own domain, or a path on one shared domain?
- **Managing locations:** add a page to the admin site, or keep using SQL while there are only one or two?
- **Several locations in one table:** when that happens, replace only the rows for the catchments in the file (PLAN.md §3.4), so locations don't have to share one Excel file.
- **Estuaries and coastal waters:** import them too, so every upstream/downstream ID finds a name?
- **When the platform's own VM is set up** (the demo uses the shared test VM, where git access is already set up): is UK South the right region? Does the private repository need a deploy key?
- **EA Data values:** answered (12 November 2026). The original's come from the EA's classification facts (`EA WFD Data/North Devon WB Classification Facts Data.xlsx`, site by site: the mean for biology, the median for physico-chemical). They're in EA Scores now, from the original's exports. An importer could work them out from the facts instead.
- **2025 classifications:** answered for the maps (Tom, 18 November 2026: "Maybe we better use the 2025 data"): the Waterbody Lookup's 2025 class (the same as the EA's 2025 file for all 92) now colours the maps, gives 2025 in the "EA Ecological Classification" panel and the Catchment Dashboard's counts, as on the original (see POWERBI-INPUTS-PLAN.md, step 2). Failing elements and the EA Data page's status rows still stop at 2022 until the EA's data has 2025 (or step 9). What follows was written before that: the EA's 2025 file is now in `EA WFD Data/` (`WFD_River_Canal_and_SWT_Water_Bodies_Cycle_4_Classification_2025.xlsx`), and the text under the Waterbody Dashboard already says the map shows 2025. Until it's loaded into EA Classifications, the map, the "EA Ecological Classification" panel, failing elements and the Catchment Dashboard's counts all show 2022. On the EA Data page, the 2025 column has only EA Scores' values: its status rows (Ecological, Invertebrates and so on) are empty. EA Classifications is filled by `importer classifications`, which replaces every row, so 2025 rows added by hand would be lost at the next import. **Decided (Tom, 12 November 2026): don't change the importer; wait for the Catchment Data Explorer.** On 12 November 2026 it still stopped at 2022 (cycle 3). The EA published the 2025 (cycle 4) results separately on its data services platform and plans to update the Catchment Data Explorer in December 2026. Then re-run `importer classifications` (and publish). The 2025 file has the same 92 waterbody IDs as ours.
- **Interventions: which layout?** Answered (12 November 2026): River Status now uses Intervention Management's tables, which have the newer layout (intervention, size, cost, lead).
- **Storm overflows with no waterbody ID:** also tie them to a catchment by location? That would add a few North Devon stream outfalls (e.g. Fremington) the original doesn't show.
- **Catchment Dashboard text per operational catchment?** For now one set per location. The text for Hartland and Clovelly Streams, Taw and North Devon Streams, and Torridge is written (`Catchment dashboard/Catchment dashboard summaries.xlsx`) but has nowhere to go without a new table or columns.
- **The card pictures:** the real images for the four cards (the stand-ins are cut from the screenshots).
- **Intervention Management's figures disagree on the website itself** (loaded as shown; worth fixing at the source):
  Investment in STWs is 40 waterbodies and £120m in the summary, "13 highest priority, 27 secondary" in its overview,
  but its tables list 41 (13 + 21 + 7, £123m); poultry manure is £1.5m in the summary, £1.9m in its overview, and its
  rows add up to £1.85m (and its overview says £0.4m is available, its rows £0); riparian tree planting is 48 waterbodies
  but its table lists 50; fish habitat is 7 in its overview, 8 in the summary and table, and "six" in its progress; private
  sewerage costs £170,000 but has a £180,000 gap, and its progress says 18 waterbodies for 17 rows; dairy/beef's overview
  says £1.5m is available, its rows £0; the summary's bullets say £387.9m and £18.9m, its total row £388.0m and £19.0m.
  Upper River Yeo (Lapford) is AMP9 but finishes 2025-2030 for phosphate. Once they agree, the summary's figures could be
  added up from Intervention Waterbodies instead of typed in.
- **Community Action's photos:** add them (the dashboard would need a place for pictures), or leave them out?
- **Phosphate Continuous / Diffuse:** done (18 November 2026, POWERBI-INPUTS-PLAN.md step 7): the Sewerage Data page now shows the EA's own figures. Before that: the original shows the EA's own Point / Diffuse figures (`SAGIS Phosphate source.xlsx`, "Phosphate Point vs Diffuse" sheet), which include phosphate from upstream, so adding up the sources can't always match. Adding up is within 0.5 points for 81 of 91 waterbodies; the other 10 differ by up to 30. To match exactly, the EA's figures need a table (or two columns) of their own.
- **Not loaded, as the tables have nowhere for them:** the EA's inspection figures per operational catchment (`EA Inspections data/`), SWW's phosphate permit limits per works (`SWW Discharge Permits/`), the original's ninth risk ("SWW Treated Sewage", from phosphate and SAGIS), its "Main pressure" per waterbody and its eutrophication risk (`CaSTCo EA Eutrophication Risk/`), the EA's programmes of measures (`EA RNAG POM Data/RNAG POM.xlsx`), Change Needed To Achieve Good / Moderate, and the Standardised Scoring workings behind the ranking. Already in the database from their original sources: the EA's classifications and RNAGs, storm overflow spills, river obstacles and the catchment outlines.
- The remaining questions in PLAN.md §9.3 (branding, admin users). Ranking, risk levels, rating bands and phosphate sources now follow the original's rules (above).

---

## Suggested next steps

- **Next: [ONE-WORKBOOK-PLAN.md](ONE-WORKBOOK-PLAN.md)** (agreed with Tom, 2 December 2026, not started). One
  master Excel 365 workbook replaces every source-file and Excel-table upload: blue inputs, green outputs
  worked out by formulas, orange typed-in tables, grey downloaded data. The EA classification facts get a second
  workbook set out the same way. It's run in four parts, A to D, each started by Tom ("Do part A of
  ONE-WORKBOOK-PLAN.md"), with Claude stopping only where the plan says. Part A's step 1 proves the server can
  fill in the grey sheets without damaging the workbook. Excel 365 can be run from WSL (`powershell.exe`, the plan's "Excel on this machine"),
  so Claude checks the files in Excel itself.
- **[BUG-REPORT.md](BUG-REPORT.md) (our code): done** (19 November 2026). C1 to C15 are fixed, except C7, which
  waits for the North Devon Biosphere to say whether the EA has corrected Lower River Lew's and Upper River Mere's
  phosphate. Not committed yet, and not published locally (press Publish to see C1, C9 and C13 on the dashboard).
  **To put it on the test VM:** pull, `docker compose up -d --build` (the admin page, for the login limit and its
  `FORWARDED_ALLOW_IPS`), then Publish. No `schema apply` is needed, and no file needs uploading again.
- **Work through [POWERBI-BUG-REPORT.md](POWERBI-BUG-REPORT.md)** (the original Power BI: 4 High, 6 Medium, 8 Low,
  1 Nit), each saying whether our dashboard copies it, one item at a time.

0. **Source files: all nine steps built** (18 November 2026; [POWERBI-INPUTS-PLAN.md](POWERBI-INPUTS-PLAN.md),
   with its open points at the end). Every Power BI source file the dashboard needs is now a "Source file" on the
   admin page, with the Power BI's formulas as its transformation; their real files were uploaded and approved
   locally (uploads 39 to 45), `importer storm-overflows` run, and the local preview published. Backups from just
   before each step are in `backups/` (`before-*-2026-11-18.dump`). Not committed yet. **To put it on the test
   VM:** the new code (rebuilt: `xlrd` was added), `schema apply --allow-data-loss` (drops `risk_levels` and
   `phosphate_sources.discharge`), the seven files uploaded on the admin page there (Waterbody Lookup, APHA,
   ESME, habitat, SAGIS, Water UK's plans, EA classification facts; River Status Text is an Excel table, already filled), `importer
   storm-overflows`, then Publish.
1. **Choose a design from the seven ideas** at <http://localhost:8080/north-devon-ideas/> (built 18 November 2026, [DASHBOARD-IDEAS-PLAN.md](DASHBOARD-IDEAS-PLAN.md)), or a mix of them. Once one is picked, the next job is changing the publish step (`backend/catalyst/publish/`) to produce it. To see newer data in them before then, export the data again (the plan's section 3).
2. **Look over the four views at <http://localhost:8080>** (published 13 November 2026, with the real data and the postcode search), then put the postcode search on the test VM (see "The postcode search").
3. **Decide the open questions the data raised:** the interventions layout, the operational catchment texts and the EA's Point / Diffuse figures (Open questions). In December 2026, check the Catchment Data Explorer for the 2025 classifications and re-run `importer classifications`.
4. **Finish the demo on the shared test VM:** deployed 12 November 2026, waiting for the DNS record. Once it's in, check the address, then set up nightly backups and fill in OPERATING.md §2 and §3.
5. **Answers for Catchment Insights,** as they're written (in its content file), and the TBC focus areas' questions; move them into the database if they're to be edited on the admin page.
6. **Move the original's rules into the code** (risk levels, density ratings, relative coverage), so new data needs only its raw figures uploading: under way as the source files ([POWERBI-INPUTS-PLAN.md](POWERBI-INPUTS-PLAN.md)). Livestock's are done.
7. **Have GitHub run the tests on every push** (offered, not yet agreed).
8. **More from the EA, if wanted:** the Catchment Data Explorer also has `objectives` (target status and date per item), `investigations` and `site-classifications` (monitoring sites) per management catchment.

---

## Things to know

- **The EA sometimes sends an error page instead of a file,** so the importer retries. For an ID it doesn't recognise, it answers "error 500" rather than "not found".
- **If the EA changes its waterbody web page,** the importer stops with a clear error and its page-reading code needs updating (`backend/catalyst/importers/api/catchments.py`). The other importers stop the same way if a download's columns change.
- **Importing all 92 catchments takes a few minutes** (two downloads each, with a pause between). The storm overflow import downloads about 18 MB (one file per year) and takes a minute or two to read.
- **The EA replaces storm overflow files in place when it corrects them,** so re-run `importer storm-overflows` now and then. The downloaded files are kept in `imports/raw/storm_overflows/`.
- **On the live server, always use `--build`** with `docker compose run`. The code is built into the image there, so without it the old version runs.
- **`docker compose down -v` deletes the local database.** Plain `docker compose down` keeps it.
- **After a change to `requirements*.txt`, rebuild:** `docker compose up -d --build` and `docker compose run --build --rm test`. Code changes need no rebuild locally, because the admin page restarts by itself.
- **On the live server, every `docker compose` command needs `ADMIN_USERS` and `ADMIN_SECRET_KEY` in `.env`,** even commands that don't use the admin page. Make the `ADMIN_USERS` entries on your own machine.
- **The admin page's port is 8000, and the dashboard preview's is 8080** (change `ADMIN_PORT` or `WEB_PORT` in `.env` if either is taken).
- **The dashboard doesn't update by itself:** after approving uploads (or running an importer), click **Publish** on the admin page, or run `docker compose run --rm publish`.
- **Browsers keep copies of the dashboard's styles, scripts and map file,** so every link to them ends with `?v=` and a fingerprint of the files (`version()` in `publish/site.py`). It changes whenever one of them does, so a publish is always seen straight away. (Before this, a browser could show an old stylesheet: Ctrl+F5 fixes that.)
- **OpenStreetMap's map images are free for light use only** (their tile usage policy). Fine for now; a busy public site may need a paid map provider, which is a one-line change in `static/map.js`.
