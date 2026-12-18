# Power BI update, 18 December 2026: what's changed, and the plan

Tom (18 December 2026): the Power BI dashboard has been updated, and ours needs to match it. The new copy is in
`Reference/ReferenceData/Waterbody Scorecards - new/`.

**What was compared:**

1. The new `.pbix` against the old copy in `Reference/ReferenceData/Waterbody Scorecards/`. Both were decoded
   with pbixray: every table's data, formula, query and relationship, every page and visual, and the five tabs'
   bookmarks.
2. Every file in the new folder against the old folder.
3. The new Power BI's five Waterbody Dashboard tabs against our published pages, panel by panel. Abbey River
   was used as the example.

**In short:** the two Power BI files hardly differ (part 1 below). But our dashboard was built from an earlier
version, and the Power BI has moved on since then. The 11 December check of the live dashboard first noticed
this (PROGRESS.md). Part 2 lists everything that differs from ours, with the Power BI's own formulas. That
is the work.

---

## Part 1. What changed between the old and new Power BI files

| What | Change | For us |
|---|---|---|
| Data | Every table's data is the same in both files. Three source files changed on disk (SAGIS Phosphate source, Waterbody Lookup, River Obstacles), but they hold the same data: they were re-saved, and SAGIS gained a "Pivot table" sheet. | Nothing to load again. |
| Formulas | No formula, query or relationship changed. The only addition is one table, `NDevon2025withWKT` (catchment outlines as text, from `Catchment polygons`). | Nothing: it only feeds the test page below. |
| New "Map testing" page | A second test page: a shape map and an Azure map drawing outlines from the new table. It isn't one of the dashboard's tabs. | Nothing. |
| Risk info texts | "ESME" is now spelled out the first time: "ESME (Ecosystem Service Map Explorer) modelling". This is in River Status's info (on the Runoff line) and Land Use Data's (on the Modification line). | Step 1. |
| Maps | The obstacles and storm overflow maps now start zoomed in on North Devon, not the whole world. | Nothing: ours already fits each map to the waterbody. |
| Saved on the wrong tab (looks accidental) | The file was saved while showing **Land Use Data**, so the report now opens there, not on River Status. The River Status tab's bookmark doesn't control the intervention table, so the table now **never shows**. Before, it showed because the file had been saved on River Status. | Keep River Status first and keep its intervention table. Worth telling whoever edits the Power BI. |
| Catchment Summaries | Saved with Torridge and "Intervention hypothesis" selected. | Nothing: that's only what was selected when saved. |
| Livestock (an internal page) | Its table is sorted differently. | Nothing. |
| New notes in the folder | `Data sources catalogue.xlsx`: each visual's source file and how it's made. Also short `Data source(s).txt` notes in CSO Spill Data, EA Phosphate data, Habitats and SWW Discharge Permits. | Useful for the admin page's descriptions. No dashboard change. |

---

## Part 2. What the Power BI shows that ours doesn't

### River Status

- **R1. Nine risk tiles, not eight, with two renamed.** In the Power BI's order, by column:
  - Left column: SWW Treated Sewage (new), SWW Overflows (was Untreated Sewage), Private Sewage (was
    Sewage (Private)), Invasive Species.
  - Right column: Runoff, Livestock, Running Dry, Overheating, Modification.

  Ours has eight tiles, in a different order, with the old names.
- **R2. The SWW Treated Sewage tile.** Phosphate from treated sewage (2025) = the waterbody's SAGIS
  "Continuous" share in 2025 (%) / 100 × its latest phosphate. The latest phosphate is the median of the EA's
  phosphate facts for the latest of 2025, 2022, 2019 and 2016 that has any. The level is:
  - Very Low: under 0.005
  - Low: 0.005 to 0.01
  - Medium: 0.01 to 0.02
  - High: 0.02 to 0.03
  - Very High: above 0.03

  The tile is blank where either figure is missing. The bands go into Rating Bands, like the other tiles.
- **R3. A Main pressure box** under "What is happening now?". It reads, for example, "Main pressure: Mix". It
  has an info button: "We have used the data shown in this dashboard to assess the main pressure preventing
  this waterbody achieving "Good" ecological status. "Mix" means a mixture of agricultural and wastewater
  sources. "N/A" means the waterbody is already at "Good" status."

  The data is the Waterbody Lookup's **Main pressure** column. Its counts are Mix 27, Agriculture 22, Fish 14,
  Wastewater 13, Special case 4 and N/A 12 (all 12 at Good). (The review first said those 12 were blank. In
  fact the file has "N/A" typed in, which the reading tool had taken as empty. So the Power BI shows "Main
  pressure: N/A" too.) Our Waterbody Lookup upload doesn't read this column yet. If it's ever left blank for
  a waterbody at Good, ours shows "N/A" anyway.
- **R4. The Risk Levels info text** gains a first line: "SWW Treated Sewage: Based upon Source of Phosphate
  2025 (%) and Latest Phosphate measurement." It also spells out ESME, as in part 1.
- **R5. The intervention table.** The Power BI's is grouped **Primary** and **Contingency**, with short names
  (e.g. "Soil Health & Runoff Reduction", "Investment in STW") and leads such as "Multiple" and "NDBF". It
  comes from its own spreadsheet, `Improvement Information/Interventions table.xlsx`: 316 rows for all 92
  waterbodies, £412m in all.

  Ours comes from Intervention Waterbodies, the website's intervention detail pages. That's 293 rows for 83
  waterbodies, £391m, grouped Priority and Secondary, with each row linking to its Intervention Management
  page.

  The two disagree on more than names. For Abbey River, storm overflow investment is Contingency in the Power
  BI but Priority in ours. **Decision needed (question 1).**

### EA Data

- **E1. The 2025 column has a status for each group of elements.** These are Biological quality elements,
  Invertebrates, Macrophytes and Phytobenthos Combined, Physico-chemical, pH and Hydromorphological. Ours
  leaves them blank in 2025. The Power BI works them out like this:
  - **Biological**: the worst of three things. The first is fish, from the latest fish value (2025, else
    2022, 2019, 2016): under 0.03 Bad, under 0.2 Poor, under 0.4 Moderate, under 0.7 Good, otherwise High.
    The second is the invertebrates status, but see below. The third is the combined macrophytes and
    phytobenthos status.

    The invertebrates part looks like a slip in the Power BI. It comes from a measure named
    `Inverts2025DELETE`, which takes the worst invertebrates status for **2019, or else 2016**. It doesn't
    use 2025's or 2022's. The Invertebrates row just below uses the 2025 class. **Decision needed
    (question 4).**
  - **Invertebrates**: the EA's 2025 class (the cycle 4 classification file).
  - **Macrophytes and Phytobenthos Combined**: the lower of the latest macrophytes and latest phytobenthos
    values (each 2025, else 2022, 2019, 2016). Above 0.8 High, above 0.6 Good, above 0.4 Moderate, above 0.2
    Poor, otherwise Bad.
  - **Physico-chemical**: from the 2025 results of its elements. Any Moderate, Poor or Bad gives Moderate;
    otherwise any Good gives Good; otherwise High. Where there are no 2025 results, it shows 2022's status.
  - **pH**: the EA's 2025 pH status, else 2022's.
  - **Hydromorphological**: Good if hydrology is "Supports Good" or "Not Good", or morphology is "Not High".
    High if either is High. Where there are no 2025 results, it shows 2022's status.

  Note that the Power BI shows 2022's status in the 2025 column where the EA has nothing for 2025. We'll do
  the same, to match.
- **E2. A message under the table** for five waterbodies:
  - Taw Estuary and Coney Gut: "This is a heavily modified river and the classification is elevated to
    Moderate".
  - Venn: "This river is reduced to Moderate as it is failing on specific pollutants".
  - Lower River Lew (Torridge) and Upper River Mere: "The EA has confirmed that Phosphate should be at Good
    status. We will update this table ASAP".

  Ours has no message. The Understanding text even says "A banner at the bottom of the table indicates these
  exceptions". This is text typed per waterbody, so it can be a new column in River Status Text.
- **E3. The table's info text** is different. The Power BI has six points: Latest Status is the most recent
  data; grey cells mean no data; physico-chemical elements count no lower than Moderate; the latest
  thresholds are used; the Coney Gut and Taw Estuary exception; the Venn exception. Ours says "The
  Environment Agency's Water Framework Directive classifications for each river, 2009 to 2022…". This was
  already different before this update.

### Land Use Data

- **L1. Its Risk Levels info text** lists only the six tiles on this page, with ESME spelled out at
  Modification. Ours repeats River Status's full list.
- (Already different before: the habitat table's last column is "Habitat Rating" in the Power BI, and
  "Relative Coverage" in ours.)

### Sewerage Data, reworked into three sections

- **S1. Sewage Treatment Works (continuous discharge of treated sewage)**, a new section at the top:
  - "Properties on SWW sewerage: 526".
  - **Treatment works in catchment**: a list of names.
  - **Phosphate Permits (mg/l)**: each works with a limit, using the AMP8 limit, or else the AMP7 limit.
  - The **SWW Treated Sewage** tile, with its own info button.
  - **Estimated phosphate (mg/l) from STWs 2025: 0.023**, and the same for 2030 (with the 2030 share). Each
    has an info button: "Calculated using the Latest Phosphate measurement from the EA classification and the
    % phosphate apportionment to Continuous Discharge from EA modelling".

  The works and permits come from a source file we don't load yet: `SWW Discharge Permits/V2 with Waterbody
  info North Devon Biosphere - Nutrient and Storm Overflows - with permit levels.xlsx`, sheet SWW Phosphate
  Limits (151 works, from SWW, October 2026). Each works is matched to a waterbody by its Waterbody ID. Works
  marked "Coastal Catchment" have none, and aren't shown on any waterbody.
- **S2. The South West Water Asset Improvement Plans table**, as now, plus a **Priority Flags** box:
  - Bathing water: Y/N
  - Shellfish water: Y/N
  - Ecological priority: Y/N

  Each is Y if any of the waterbody's overflows in Water UK's plan file says Y. Our Water UK upload needs to
  read those three columns.
- **S3. Storm Overflows (intermittent discharges)**: the Intermittent Discharges text, the **SWW Overflows**
  tile with its own info button, the outlet map, and the spills table. The table now shows **2023 to 2025
  only**, with a Total row but no Total column. Ours shows 2021 to 2025 and both totals.
- **S4. Private Sewerage**: properties on private sewerage, private sewerage per ha, and the **Private
  Sewage** tile with its own info button.
- **S5. Gone:** the Source of Phosphate table (Continuous and Diffuse) and the Continuous Discharge
  paragraph. The SAGIS figures stay in the database, as the new tile uses them.

### EA Inspections, a new fifth tab

- **I1. A line of text:** "This waterbody is part of the Torridge operational catchment. The regulatory data
  shown below is for this operational catchment for the period Oct 2020 to Aug 2026."
- **I2. Four small tables** for the waterbody's operational catchment, values as in the file (e.g. 0.68):
  - **Inspections**: total EA inspections (2020 to 2026), the average a year, total number of farms, and
    inspections per farm.
  - **Compliance**: overall non-compliance rate, Farming Rules for Water non-compliance rate, and SSAFO
    slurry, silage and 4 months storage non-compliance.
  - **Enforcement**: number of enforcement actions, and enforcement actions per non-compliant inspection.
  - **Enforcement actions**: by type (clean & dirty water separation, slurry stores, silage clamps, …) and in
    total.
- **I3. A map of the operational catchment**, coloured by 2025 class. The Power BI shows a picture hosted on
  the Biosphere's website (one per operational catchment). **Decision needed (question 2).**
- **I4. Source:** `EA Inspections data/EA Regulatory Enforcement.xlsx`, from an FOI request to the EA in
  October 2026. It has two sheets, a row per operational catchment and figure, all aggregate (no farms named).
  It needs a new source-file upload and two tables. They're about operational catchments, not single
  waterbodies, so they'd sit with the location's tables (location plus operational catchment name).

### Understanding the dashboard (on the website's page, not in the .pbix)

- **U1.** The website's page now has text under **Sewerage Data** and **EA Inspection Data**. Ours has the
  headings with nothing under them. **Decision needed (question 3).**

### Checked and the same

The map, ranking and its info, EA Ecological Classification, Failing Elements, RNAGs, Why / What / Intervention
hypothesis, River Information, habitat, obstacles, phosphate sources, farms and livestock all match. So do
the livestock nitrogen and phosphate factors: the Power BI's formula uses poultry 0.6 kg N and sheep 3 kg P a
head, as ours does. The website's Understanding text says 0.7 and 5, so that text is out of step with both
dashboards. That's one for the Biosphere, or for our location text.

---

## Questions for Tom

**Answered 18 December 2026:** Tom agreed with all four recommendations: (1) load the Power BI's Interventions
table for River Status, leaving Intervention Management on the website's lists; (2) draw the EA Inspections map
ourselves; (3) copy the website's Understanding text; (4) use the 2025 invertebrates class in the 2025
biological status.

1. **River Status's intervention table (R5).** Two options:
   - (a) **Recommended:** load the Power BI's `Interventions table.xlsx` as a new source file and show it as
     the Power BI does (Primary / Contingency). Intervention Management keeps the website's lists. The two
     would then disagree in places, as they already do between the Power BI and the website.
   - (b) Keep ours (Intervention Waterbodies, linked to Intervention Management). It stays one list, but it
     won't match the Power BI.
2. **EA Inspections map (I3).** Two options:
   - **Recommended:** draw it ourselves from the outlines we already have, in the EA's colours. It works for
     any location, and doesn't depend on the Biosphere's website.
   - Show the Biosphere's pictures, as the Power BI does.
3. **Understanding text (U1).** Copy the website's Sewerage Data and EA Inspection Data text into our
   location text? (I'd read it from the live page.)
4. **2025 biological status (E1).** Two options:
   - **Recommended:** use the 2025 invertebrates class, as the Invertebrates row does. Biology would then
     differ from the Power BI where invertebrates changed after 2019.
   - Copy the Power BI as it is, using 2019's (else 2016's) invertebrates status.

---

## Plan

Each step is built, tested and published locally, then stops for Tom to look at. Back up the database before
any change to its structure, and don't commit: Tom commits.

| Step | What | Covers |
|---|---|---|
| 1 | River Status: nine tiles in the Power BI's order and names; the SWW Treated Sewage tile (new Rating Bands rows); Main pressure (the Waterbody Lookup upload reads it, plus a new column in Waterbody Figures); the info texts. | R1–R4, L1 |
| 2 | EA Data: the 2025 statuses, the message under the table (new River Status Text column, filled with the five messages), and the info text. | E1–E3 |
| 3 | Sewerage Data in three sections: a new source file for SWW's permits (new table, Treatment Works); the Water UK upload reads the three flags; estimated phosphate from STWs 2025 and 2030; spills for the last 3 years; the Source of Phosphate table and Continuous Discharge paragraph taken off. | S1–S5 |
| 4 | EA Inspections tab: new source file and two tables, the new page (on every waterbody, with the tab added to the others), and its map. | I1–I4 |
| 5 | River Status's intervention table, as Tom decides. | R5 |
| 6 | Understanding text, if wanted; then check against the Power BI for a few waterbodies (Abbey River, Langham Lake, Venn, Taw Estuary, one at Good); update PROGRESS.md and the admin page's descriptions (from the Data sources catalogue). | U1 |

## Progress

| Step | Status |
|---|---|
| Review | Done 18 December 2026 |
| 1 | Done 18 December 2026, locally (see below). |
| 2 | Done 18 December 2026, locally (see below). |
| 3 | Done 18 December 2026, locally (see below). Tom looked: good. |
| 4 | Done 18 December 2026, locally (see below). Waiting for Tom to look. |
| 5–6 | To do |

### Step 1, done 18 December 2026

- **River Status** has the Power BI's nine tiles in its order: the heading top left, then down the left
  column (SWW Treated Sewage, SWW Overflows, Private Sewage, Invasive Species) and down the right (Runoff,
  Livestock, Running Dry, Overheating, Modification). It also has a **Main pressure** box with its info
  button, under "What is happening now?". The Sewerage Data page's two tiles have their new names.
- **SWW Treated Sewage** is worked out at publish (`figures.treated_sewage_phosphate`, `latest_phosphate`),
  with its bands in Rating Bands. It was checked against the Power BI's own formula on the .pbix's data for
  all 92 waterbodies: the same figure (2025 and 2030) and the same level for every one. The levels are 28
  Very Low, 12 Low, 15 Medium, 11 High and 25 Very High; one waterbody has no SAGIS figures, so it's blank,
  as on the Power BI.
- **Main pressure**: a new column in Waterbody Figures, `main_pressure`, read by the Waterbody Lookup
  upload.
- **Info texts**: River Status's Risk Levels text (now with SWW Treated Sewage, and ESME spelled out), a new
  one for Land Use Data's six tiles (`land_use_risk_levels`), and Main pressure's (`main_pressure`).
- **The local database** was backed up first (`backups/before-powerbi-update-2026-12-18.dump`). Then the
  schema was applied (one new column, nothing deleted). Then three uploads were approved through the admin
  page: upload 62, `Waterbody Lookup.xls` from the new folder (only main_pressure changed, all 92 rows);
  upload 63, Rating Bands (the two tiles' rules renamed, and SWW Treated Sewage's five bands added); and
  upload 64, Datasets (the three info texts). Then everything was published.
- Also: the publish summary no longer lists the "i"-only panels (Risk Levels and so on) as tables with 0
  rows.
- Tests: 301 passing.

**On the live server, after updating the code:** run `schema apply`. Then upload `Waterbody Lookup.xls`.
Then download **Rating Bands** and **Datasets** from the local admin page and upload them there. Until
Rating Bands is uploaded, the renamed tiles show no level.

### Step 2, done 18 December 2026

- **The 2025 column's group statuses** are worked out when publishing, as the Power BI does. This covers
  Biological quality elements, Macrophytes and Phytobenthos Combined, Physico-chemical, pH and
  Hydromorphological (`figures._work_out_groups`). They're worked out only where the EA has no status of its
  own for that year, so once the Catchment Data Explorer has 2025, the EA's own statuses take over. They use
  the statuses we already work out from the facts and EA Measures' thresholds (Fish (EQR), the two sub
  elements, the physico-chemical values, pH Lower and Upper), so no new rules were needed. Physico-chemical
  goes no lower than Moderate. Where a waterbody has no 2025 physico-chemical or pH values, it shows 2022's
  status, and Hydromorphological always does, as on the Power BI.
- **2025 Invertebrates** comes from a new source file: the EA's latest classification for all of England,
  `WFD_River_Canal_and_SWT_Water_Bodies_Cycle_4_Classification_2025.xlsx` (in `EA WFD Data`). It fills a
  new table, **EA Latest Classes**, which keeps only the year and the invertebrates class. The facts file
  couldn't do this: it only has 2025 invertebrates for the 21 waterbodies sampled that year. Bradiford
  Water and Philham Water have no 2025 class, so their Invertebrates 2025 is blank, as on the Power BI.
- **Question 4, as agreed:** the biological status counts the 2025 invertebrates class (or, without one,
  the EA's latest earlier status). With the 2025 data, this gives the same as the Power BI for all 92
  waterbodies.
- **Checked against the Power BI:** the Power BI's formulas, worked out on the .pbix's own data, give the
  same six 2025 statuses for all 92 waterbodies (552 cells). The "Latest" column matches as well, and so
  does the Power BI's worked-out Latest ecological status, which equals the EA's 2025 class we show.
- **The message under the table** is a new River Status Text column, `ea_data_message`, filled for the five
  waterbodies. It's shown in bold under the table (without the Power BI's asterisks).
- **The info text** is the Power BI's six points (Datasets, `ea_classifications`).
- **The admin page's map** now lists EA Latest Classes in the EA Data panel. It also lists step 1's
  additions, which had been missed: the Main pressure box, and the SWW Treated Sewage tile's tables in Risk
  Levels.
- **The local database** was backed up first (`backups/before-powerbi-update-step-2-2026-12-18.dump`).
  The schema was applied (one new table, one new column, nothing deleted). Three uploads were approved:
  upload 65, the EA's latest classification (92 rows; the other 3,836 are elsewhere in England); upload
  66, River Status Text (the five messages); and upload 67, Datasets (the info text). Then everything was
  published.
- Tests: 305 passing.

**On the live server, after updating the code:** run `schema apply`. Upload the EA's cycle 4 file to
**EA latest classification**. Then download **River Status Text** and **Datasets** from the local admin
page and upload them there. (Do Datasets after step 1's, or just once with both.)


### Step 3, done 18 December 2026

- **Sewerage Data is in the Power BI's three sections**, in its colours (orange, purple and pink; ours are the
  same hues in our palette):
  - **Sewage Treatment Works (continuous discharge of treated sewage)**, across the top: properties on SWW
    sewerage; the treatment works in the waterbody; their **Phosphate Permits (mg/l)** (each works with a limit:
    AMP8's, else AMP7's); the **SWW Treated Sewage** tile with its own "i"; the **estimated phosphate (mg/l) from
    STWs** for 2025 and 2030 with one "i" for both (one "i" box per text on a page); and the **Asset
    Improvement Plans** table, with **Priority Flags** beside it, as on the Power BI.
  - **Storm Overflows (intermittent discharges)**: the text, the **SWW Overflows** tile with its "i", the spills
    table (2023 to 2025, a Total row but no Total column; a year with no figures is blank, not 0) and the outlet
    map. The map still has every overflow with figures in any year, as the Power BI's map has no year filter.
  - **Private Sewerage**: properties on private sewerage, per ha, and the **Private Sewage** tile with its "i".
  - Gone: the Source of Phosphate table, the Continuous Discharge paragraph and the navy Risk Levels panel.
    Location Text's `continuous_discharge` column is kept, but not shown (say if it should go).
- **A new source file, SWW phosphate permits** (`importers/inputs/sww_permits.py`): SWW's October 2026 workbook,
  sheet SWW Phosphate Limits. It fills a new table, **Treatment Works**, a row per works as it came (number, name,
  Existing in 2025, the AMP7, AMP8 and AMP9 limits and statuses), matched by its Waterbody ID. Of 151 works, 134
  are in our waterbodies (63 of them have one or more), 14 have no Waterbody ID (the coastal ones) and 3 are in
  waterbodies outside North Devon's 92. Every source file's preview now says how many rows have no waterbody.
- **The Water UK upload reads the three flags** (bathing water, shellfish water, ecological priority) into
  three new columns of Sewerage Improvements, as they are (Y, N or Unknown). A flag is Y if any of the
  waterbody's overflows has Y, otherwise N (also where it has none, as on the Power BI).
- **Checked against the Power BI's own data, all 92 waterbodies:** the works lists, the permits and the
  three flags are the same for every one; the estimates are the same as the Power BI's formula rounded as it
  does (184 of 184). The spills table's yearly totals are the same for 81; 9 are 1 hour out, because the Power
  BI rounds each overflow to 0.1 hour before adding up; and 2 include an overflow the Power BI misses (ALSWEAR
  NO 1 in Mole (Bray to Yeo), and FRITHELSTOCK STONE in Langtree Lake, 2024 and 2025: their returns name the
  waterbody "MOLE" and "TIDAL TORRIDGE", so the Power BI's match by name misses them; ours goes by the
  waterbody ID in the return). Neither is new in this step.
- **The admin page:** Treatment Works is in Sewage and phosphate, and the Sewerage Data page's panels are
  listed again for each table (diagram.yaml). The four new "i" texts are Datasets rows (`sww_treated_sewage`,
  `sww_overflows`, `private_sewage`, `phosphate_from_stws`), with the Power BI's words.
- **The local database** was backed up first (`backups/before-powerbi-update-step-3-2026-12-18.dump`). The schema
  was applied (one new table, three new columns, nothing deleted). Three uploads were approved: upload 68, SWW's
  permits file (134 works); upload 69, `National Plan Data - updated.xlsx` again (only the three flags changed,
  on all 150 of North Devon's overflows); and upload 70, Datasets (the four "i" texts). Then everything was
  published.
- Tests: 312 passing.

**On the live server, after updating the code:** run `schema apply`. Upload SWW's
`V2 with Waterbody info North Devon Biosphere - Nutrient and Storm Overflows - with permit levels.xlsx` to **SWW
phosphate permits**, and `National Plan Data - updated.xlsx` to **Water UK storm overflow plans** again. Then
download **Datasets** from the local admin page and upload it there (it has steps 1 to 3's texts). Until Water
UK's file is uploaded again, the Priority Flags are blank.

### Step 4, done 18 December 2026

- **A fifth Waterbody Dashboard tab, EA Inspections**, on every waterbody, with the tab added to the other four.
  It has the same column down the left as the others. Then, as on the Power BI:
  - **A line of text**: "This waterbody is part of the Torridge operational catchment. The regulatory data shown
    below is for this operational catchment for the period Oct 2020 to Aug 2026." The period is a new Location
    Text column, `ea_inspections_period`, as it's only in the note at the top of the EA's file (change it when a
    new file comes). Before a waterbody is chosen, it says the data is for the operational catchment a waterbody
    is in, and to pick one. By its formulas, the Power BI's tables would then add up the three operational
    catchments, rates and all (e.g. an overall non-compliance rate of 1.88), so ours leaves them empty, as the
    other tabs do.
  - **Four tables** down the left: Inspections, Compliance, Enforcement and Enforcement actions, with the values
    as in the file (e.g. 0.7). Each is A to Z, as the Power BI sorts them, with the actions' Total as the last
    row, in bold. The Power BI picks each table's figures by their exact names; ours goes by the words in them
    ("enforcement", then "compliance", otherwise Inspections), as some names have the years in ("Total EA
    inspections (2020 to 2026)"), so a new file's figures still land in the right table. It gives the same
    tables.
  - **The map (question 2, as agreed): drawn by us.** The operational catchment's waterbodies, coloured by 2025
    class in the same colours as the map on the left, with the waterbody outlined and the rest of the location
    faded, as on the Catchment Dashboard. It can't be clicked (the map on the left does that). Before a waterbody
    is chosen, it shows the whole location, as the Power BI's North Devon picture does. `map.js` now draws every
    map on a page (with one download of the outlines), and has `data-outlined` for a waterbody marked without
    fading the others.
- **A new source file, EA inspections of farms** (`importers/inputs/ea_inspections.py`): the EA's `EA Regulatory
  Enforcement.xlsx`, both sheets. It fills two new tables, **EA Inspection Figures** (a row per figure) and **EA
  Inspection Actions** (a row per kind of action, and Total), as they came. Its rows are for operational
  catchments, not waterbodies, so the tables are kept by location (with Locations on the admin page, in a new
  subgroup): each row is matched by name to the Catchments table's operational catchments, and goes to every
  location with a waterbody in it. Source files can now do this (`by_operational_catchment` in
  `importers/inputs/common.py`), and the admin page's "What goes where" follows one operational catchment.
- **Checked against the Power BI's own data:** all 56 rows (33 figures, 23 actions) are the same as its EA
  Inspection KPIs and EA Inspection Actions tables, and every one of the 92 waterbodies is in the same
  operational catchment as in its WFD 2025 Classifications table. Each operational catchment's actions add up
  to its Total (582, 581 and 15).
- **The admin page's map** lists the new tab's panels and tables (diagram.yaml).
- **The local database** was backed up first (`backups/before-powerbi-update-step-4-2026-12-18.dump`). The schema
  was applied (two new tables, one new column, nothing deleted). Two uploads were approved: upload 71, the EA's
  file (33 figures and 23 actions, all for North Devon), and upload 72, Location Text (only the period, "Oct 2020
  to Aug 2026"). Then everything was published.
- Tests: 316 passing.

**On the live server, after updating the code:** run `schema apply`. Upload `EA Regulatory Enforcement.xlsx` to
**EA inspections of farms**. Then download **Location Text** from the local admin page and upload it there (or
type the period into the live one's). Until then, the tab's tables are empty and its text gives no period.

---

**Next, after this plan:** [WORKED-OUT-PLAN.md](WORKED-OUT-PLAN.md), how it's worked out with a screenshot
for every dashboard panel on the admin page (Tom, 18 December 2026).
