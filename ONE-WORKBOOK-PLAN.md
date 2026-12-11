# One workbook: the plan

**Agreed with Tom, 2 December 2026**, with the typed-in tables given a colour of their own (orange). **All four
parts done** (2 and 3 December 2026; see Progress, at the end). Still to do: Tom uploads and approves the EA
classification facts workbook, then the test VM gets the new code and a copy of the database (see "Notes for the
live server", at the end). It was built in four parts, A to D (see "Running it: four parts"), each started by Tom.

## The idea

There would be one Excel workbook, instead of a separate upload for each source file and each Excel table.
The EA's classification facts get a second workbook. The sheets are coloured:

- **Inputs** (blue): the files outside organisations send, pasted in as they come.
- **Working** (yellow): next to each input, the steps from it to the outputs, one short formula per column.
- **Outputs** (green): exactly what goes into the database, one sheet per table, worked out from the inputs
  with Excel formulas, mostly by picking up columns of the working sheets.
- **Typed in** (orange): the tables the Biosphere writes, such as River Status Text. They're typed into
  directly and go into the database exactly as typed.
- **Downloaded** (grey): the tables our importers fill from the EA, River Obstacles and Ordnance Survey. The
  server fills them in on every download, so they can be seen and used in formulas. Changes to them are
  ignored.

Anyone who can read Excel can then follow every figure, from the file it came from to the table it ends up
in, without reading code. The way of working stays the same: download the workbook, make the changes, upload
it, check the preview, approve.

Tom's answers (2 December 2026):

1. **Everyone uses Excel 365**, so its newer formulas (FILTER, UNIQUE, XLOOKUP, VSTACK, LET) can be used.
2. **The workbook is the master copy.** The figures come from its formulas, and people may change those
   formulas. A formula change is uploaded and approved like a data change.
3. **The EA classification facts get a workbook of their own**, set out the same way. The EA's file is 15 MB
   (96,403 rows by 38 columns) and only fills EA Scores and EA Thresholds.
4. **The typed-in tables get a colour of their own** (orange): one sheet each, typed into directly.
5. **Sewage Overflow Pressure stays worked out by the storm overflow importer** (grey). It could move into
   the workbook as formulas later, but then it would only update when the workbook is uploaded.
6. **Sheet names start with the table's number**, e.g. "15 Livestock Pressure".
7. **Colours:** blue for inputs, green for worked out, orange for typed in, grey for downloaded, yellow for
   working.

After the first sample (2 December 2026):

8. **Each input gets a working sheet** (yellow), because the first sample's formulas were too hard to follow.
   Each step is a column of its own with a short formula, e.g. `=IFS(B2#>80, "High", B2#>30, "Medium",
   TRUE, "Low")`, and the green sheets pick up its columns.
9. **An input's headings stay exactly as the file has them**, line breaks and all.
10. **Each heading has a note** saying what the column holds (from `schema.yaml`'s descriptions on the green
    and orange sheets).
11. **Sheet names** are at most 31 characters in Excel, so two tables have shorter ones: **17 Phosphate Point
    or Diffuse** (agreed by Tom) and **3 EA RNAGs** (as this plan already called it).

### Excel on this machine

Excel 365 (version 16.0, build 20625) can be run from the WSL terminal through Windows (`powershell.exe`, as
Tom found, 2 December 2026). The newer formulas work there: SEQUENCE, VSTACK and XLOOKUP were tried. So Claude
can open a workbook in a hidden Excel, let it work everything out, save it, and check it:

- every formula works and there's no repair message;
- what Excel works out;
- how long it takes.

Tom only needs to look at what's a matter of judgement: whether the workbook is easy to follow, and the admin
page.

How it's used:

- **Files are copied to Windows' temp folder** for Excel, which is awkward with WSL paths, and copied back
  after.
- **Each check uses its own hidden Excel**, closed afterwards. Tom's own open workbooks aren't touched. If one
  is ever left running, end EXCEL.EXE in Task Manager.
- **Only this laptop can do this.** The Docker containers and the live server can't run Excel. So the server
  still reads the values Excel saved in the uploaded file, and the tests in Docker use workbooks saved by
  Excel and kept with the tests.

---

## The two workbooks

**Catchment data** (`Catchment data - <date>.xlsx`, about 5 to 8 MB: Water UK's national file is 14,188 rows,
EA Classifications 27,294)

| Sheets | |
|---|---|
| **About** (first) | What each colour means, how to put in a new file, and the two cells the server uses (see Downloading) |
| **Blue** | Waterbody Lookup, APHA livestock, ESME, Natural England habitats, SAGIS source breakdown, SAGIS point vs diffuse, Water UK plans |
| **Yellow, working** | One next to each blue sheet, e.g. APHA working |
| **Green, worked out** | 10 Habitat & Land Use, 12 ESME Risk Levels, 13 Waterbody Figures, 14 Livestock, 15 Livestock Pressure, 16 Phosphate Sources, 17 Phosphate Point or Diffuse, 18 Sewerage Improvements |
| **Orange, typed in** | 11 River Status Text, 19 Datasets, 20 Intervention Types, 21 Intervention Waterbodies, 22 Intervention Unit Costs, 23 Location Text |
| **Grey** | 1 Catchments (without the outlines and river lines, as its download is now), 2 EA Classifications, 3 EA RNAGs, 4 Storm Overflows, 5 Sewage Overflow Pressure, 6 River Obstacles, 7 Postcodes, 24 Locations |

**EA classification facts** (`EA classification facts - <date>.xlsx`, about 15 MB)

| Sheets | |
|---|---|
| **About** | As above |
| **Blue** | EA classification facts (the EA's Classification Data sheet, as sent) |
| **Yellow** | EA working |
| **Green** | 8 EA Scores, 9 EA Thresholds |
| **Grey** | 1 Catchments |

The green, orange and grey sheets start with the table's number, as on the numbered screenshots and the admin page. So
someone looking at a screenshot can go straight to the sheet.

### How the sheets are set out

- **Each input is an Excel table** (Insert > Table) named after it. Formulas then say
  `APHA[Beef Density Per SqKm]` rather than `C2:C93`.
- **Each input has one worked-out column on its right**, **Catchment ID**, with a yellow heading. It shows the
  waterbody each row matched, e.g. `=XLOOKUP(TRIM([@[Catchment Name]]), Catchments[name], Catchments[id], "")`,
  and is empty for rows about somewhere else. You can see there which rows are left out, as the preview
  listed them before.
- **Each input has a working sheet next to it** (yellow tab), named after it (e.g. APHA working): the steps
  from the input to the green sheets, one column each, with a plain heading (Beef density, Beef rating,
  Nitrogen load ...) and a short formula in row 2 that fills the rows below it. A step uses the columns
  before it by their cell, e.g. `B2#` (all of column B's results). The server never reads it.
- **Each green or orange sheet is one table's columns** with the database's column names, and nothing else.
  On a green sheet, each column is one formula in row 2 that fills the rows below it ("spills", in Excel 365),
  mostly picking up a working sheet's column. A cell typed over by mistake then shows #SPILL! instead of
  quietly going into the database. An orange sheet is the table's rows, typed in.
- **Each heading has a note** (hover over it) saying what the column holds.
- **An empty result ("") is an empty cell** in the database.
- **Any Excel error in an output** (#N/A, #SPILL!, #VALUE! and so on) stops the upload, with the sheet,
  column and row. A typo such as an ecological class of "Modrate" is caught this way.
- **The About sheet explains the formulas' words** (`B2#`, `APHA[Catchment ID]`, FILTER, XLOOKUP, IFS,
  VSTACK), each with an example from the workbook.

### An example: APHA working, and 15 Livestock Pressure

APHA working (30 columns):

| Column | Heading | Formula in row 2 |
|---|---|---|
| A | Catchment ID | `=FILTER(APHA[Catchment ID], APHA[Catchment ID]<>"")` (only our waterbodies' rows) |
| B to F | Beef density ... Poultry density | `=FILTER(APHA[Beef Density Per SqKm], APHA[Catchment ID]<>"")` |
| G to K | Beef rating ... Poultry rating | `=IFS(B2#>80, "High", B2#>30, "Medium", TRUE, "Low")` |
| L | Nitrogen load | `=B2#*70 + C2#*110 + D2#*20 + E2#*13 + F2#*0.6` |
| M | Phosphate load | `=B2#*13 + C2#*23 + D2#*5 + E2#*3 + F2#*0.3` |
| N | Nitrogen and phosphate load | `=L2# + M2#` |
| O | Pressure | `=IFS(N2#>40000, "Very High", N2#>20000, "High", N2#>10000, "Medium", N2#>5000, "Low", TRUE, "Very Low")` |
| P to T | Beef number as sent ... | `=FILTER(APHA[Beef Population], APHA[Catchment ID]<>"")` |
| U to Y | Beef number ... | `=IF(ISTEXT(P2#), "", P2#)` (blank where APHA gives a range instead) |
| Z to AD | Beef number note ... | `=IF(ISTEXT(P2#), P2#, "")` (the range, e.g. Less than 5) |

15 Livestock Pressure picks those up: catchment_id is `='APHA working'!A2#`, nitrogen_load
`='APHA working'!L2#`, and so on. 14 Livestock has five rows per waterbody, so it stacks the five kinds with
VSTACK: density is `=VSTACK('APHA working'!B2#, 'APHA working'!C2#, ...)`, the beef rows, then the dairy
rows, and so on. The numbers are written into the formulas, where they can be read, as the Power BI had them.

---

## Downloading

The download is the last approved workbook (the master), exactly as it was uploaded. Only the grey sheets are
filled in again from the database. Two cells on the About sheet:

- **Made from upload**: which approved workbook it is (e.g. 47).
- **Downloaded data as of**: when the grey sheets were filled in. The cell next to it, **Worked out with data
  as of**, is a formula that copies it, so Excel updates it when the file is opened. If the two differ when
  the file is uploaded, it hasn't been opened and saved in Excel since it was downloaded. Its green sheets
  could then be out of date.

The server changes the grey sheets inside the file directly, without opening and saving the whole workbook
in Python. Python's usual Excel library (openpyxl) damages Excel 365's newer formulas when it saves a file.
Step 1 proves this can be done before anything else is built.

## Uploading

1. **Upload** the workbook (each workbook has its own box on the admin page).
2. **Checks.** The file is refused, with the reason, if:
   - it isn't one of the two workbooks, or a sheet the server reads is missing or renamed;
   - it wasn't saved in Excel after it was downloaded (the two About cells differ);
   - an output has an Excel error;
   - someone else's workbook was approved after this one was downloaded. Download the latest and make the
     changes again, as now. With one workbook, two people can't work on it at the same time;
   - an importer has changed the downloaded data since it was downloaded. The page then offers **Get this
     file with today's downloaded data**: the uploaded file with its grey sheets filled in again, to open,
     save in Excel and upload again. Nothing typed is lost.
3. **Preview.** As now, each table's rows added, changed and deleted. New:
   - **Formulas changed**: each output column whose formula differs from the master's, before and after.
   - **Inputs**: each input's rows and how many matched a waterbody (e.g. APHA livestock: 92 rows, 92
     matched, was 92), and any heading that's changed. A sender might move or rename a column. If it's
     pasted in with its headings, Excel renames the heading and the formulas keep using that position. So
     the preview shows it in red before anything changes.
4. **Approve** (re-checked first, as now). Every table changes at once, and the file becomes the master.

Undo works as now: download an earlier approved workbook and upload it again.

---

## What stays the same

The database's tables and columns, the importers, the publish step and the dashboard, the numbered
screenshots, Input for AI, each table's own download on the admin page, and the uploads history.

## What goes

- The source files' code (`importers/inputs/`), with its formulas, and each Excel table's own upload. The
  formulas are in the workbook instead.
- The admin page's Transformation panels (Coming in, What's done, Going out), and the examples kept with each
  upload. The workbook shows the working itself.
- In `schema.yaml`, `filled_by: input` and `filled_by: excel` become `filled_by: workbook`, naming the workbook.

---

## The steps

Steps marked **Excel** are checked in Excel on this laptop, run by Claude (see "Excel on this machine").

| # | Step | Checked by |
|---|---|---|
| 1 | **Prove the file handling.** The server makes a small workbook: a blue input table, green outputs using FILTER and XLOOKUP, an orange sheet and a grey sheet. Excel opens and saves it. The server reads its values and formulas and fills the grey sheet in again inside the file. Excel opens it again: the formulas must still work and there must be no repair message. Adds XlsxWriter, which writes Excel 365 formulas properly. If this fails, everything else waits (see Risks). | **Excel**. The saved files are kept for the tests |
| 2 | **Agree the look** on one source file: APHA livestock with 14 Livestock and 15 Livestock Pressure, plus the About sheet and the colours. | **Tom**: is it easy to follow? |
| 3 | **The first Catchment data workbook**, made once by a script: the blue sheets from the last approved source files, the green sheets with every formula, the orange typed-in sheets, and the grey sheets from the database. Its formulas do what `importers/inputs/` does today. Excel works it out and saves it. | **Excel**: no errors anywhere |
| 4 | **Upload, checks, preview and approve** for it. The test that the formulas are right: uploading the file from step 3 shows **no changes to any table**. Numbers that agree to 12 significant figures count as the same, because Excel and Python can differ in the last digit. | Tests, then the step 3 file shows no changes |
| 5 | **Download**: the master with its grey sheets filled in again, and **Get this file with today's downloaded data**. | Tests; **Excel** |
| 6 | **The EA classification facts workbook**, the same way: the blue facts, the working columns, and green EA Scores and EA Thresholds. Its first upload must also show no changes, and Excel must work it out quickly enough. | **Excel**, timed; then Tom tries it |
| 7 | **The admin page.** Each workbook gets a box (Download, Upload, and any upload waiting or problems) in place of the upload boxes. The diagram's left column becomes the workbooks' input sheets, in the workbook's colours, and the Transformation column goes. Drawn and agreed before it's built. | Tom |
| 8 | **Take out the old**: `importers/inputs/`, the per-table uploads, the examples and their tests, and `schema.yaml`'s `filled_by`. Update README, OPERATING and PROGRESS. Take a backup first, and write notes for the live server. | Tests |

## Running it: four parts

Tom starts each part, e.g. "Do part A of ONE-WORKBOOK-PLAN.md". Within a part, Claude goes from one step to the
next without asking first. It stops only at the points in the table, or when something needs a decision the
plan doesn't cover.

In every part:

- **A database backup is taken before anything changes the local database**
  (`backups/before-<step>-<date>.dump`).
- **The tests pass at the end of each step.**
- **The Progress table below is updated after each step**, so a new session can carry on from it.
- **Nothing is committed.** Each part ends ready for Tom to commit.

| Part | Steps | Where it stops |
|---|---|---|
| **A** | 1 and 2 | **If step 1 fails**, it stops and explains what failed, and whether the fallback (see Risks) would do. **At the end**, it shows Tom the APHA sheets (14 Livestock, 15 Livestock Pressure), the About sheet and the colours, and waits for his OK or changes. |
| **B** | 3, 4, 5 and 6, then step 7's design | **If a formula can't give the same figures as today** and the difference needs a decision, it stops. **At the end**, it shows Tom a drawing of the new admin page (not built yet) and waits for his OK or changes. |
| **C** | 7 | **At the end**, the new admin page works and the old uploads are still there. Tom uploads the workbook once for real before part D. |
| **D** | 8 | It removes the old uploads and code, then stops. |

---

## Risks

- **The file handling (step 1).** The server might not be able to fill in the grey sheets without damaging
  the workbook. The fallback is to build each download again from the master's sheets and formulas, with
  XlsxWriter. The formulas and data would be kept, but anything else people add (their own colours, comments,
  column widths) would be lost.
- **The EA workbook's speed.** It works out about 1,700 medians, each over 96,403 rows. If that's too slow,
  the blue sheet can keep only the 7 columns used, or a working sheet can narrow the rows down first.
- **Pasting in a new file.** Rows can be left over from the old file, or the sender can move a column. The
  preview's row counts and heading changes are there to catch both.
- **Formula changes.** Someone could get a formula wrong. The preview shows the formula before and after and
  every row it changes. It still needs approving, and each approved workbook is kept.
- **Downloaded data changing.** After an importer is run, formulas that use the grey sheets aren't worked out
  again until the workbook is next uploaded. Most only use Catchments, to match names. Catchments only change
  when catchments are imported (e.g. for a new location), so the import notes will say to upload the workbook
  afterwards.
- **Some working stays in code.** The importers keep theirs (reading the storm overflow returns, and Sewage
  Overflow Pressure), and so does the publish step (the latest status, failing elements, the totals).

## Progress

| Part | Step | Status |
|---|---|---|
| A | 1. Prove the file handling | **Done** (2 December 2026). See "Step 1: what was found" below |
| A | 2. Agree the look | **Done** (2 December 2026): Tom OK'd the second sample, with a working sheet. See "Step 2: the sample" below |
| B | 3. The first Catchment data workbook | **Done** (2 December 2026). See "Step 3: the first workbook" below |
| B | 4. Upload, checks, preview and approve | **Done** (2 December 2026). See "Step 4: uploading" below |
| B | 5. Download | **Done** (2 December 2026). See "Step 5: downloading" below |
| B | 6. The EA classification facts workbook | **Done** (2 December 2026), apart from Tom trying it. See "Step 6: the EA classification facts workbook" below |
| B | 7. The admin page's design | **Done** (2 December 2026): Tom OK'd the drawing as it is, with Put it back. See "Step 7: the drawing" below |
| C | 7. The admin page, built | **Done** (3 December 2026). See "Step 7: the admin page, built" below. Tom then uploaded the Catchment data workbook for real (uploads 47 and 48) |
| D | 8. Take out the old | **Done** (3 December 2026). See "Step 8: taking out the old" below. Still to do: the EA classification facts workbook uploaded and approved, and the test VM updated |

### Step 1: what was found (2 December 2026)

It works. The server can fill a grey sheet in again without damaging the workbook.

- **The code** is in `backend/catalyst/importers/workbook/`: `write.py` makes a new workbook with XlsxWriter
  (the About sheet, and each kind of sheet in its colour), `xlsx.py` reads a workbook Excel saved and fills
  its grey sheets in again inside the file, and `formulas.py` turns a formula as Excel shows it into the
  way its file holds it, and back.
- **XlsxWriter doesn't write everything Excel 365 needs**: a spill (`B2#`) has to be written
  `ANCHORARRAY(B2)` and LET's names marked (`_xlpm.load`), or Excel refuses the file. `formulas.py` does
  both, so formulas can be written as Excel shows them.
- **Filling in a grey sheet changes only**: that sheet's rows, its Excel table's size, the About sheet's
  Downloaded data as of, a setting that makes Excel work everything out again when the file is opened, and
  Excel's list of the order it last worked the formulas out in (removed; Excel makes it again). Every other
  file in the workbook stays exactly as Excel saved it.
- **Tried in Excel** (16.0 build 20625): the trial workbook (an input with its yellow Catchment ID, a green
  sheet using FILTER, XLOOKUP, LET, IFS and spills, an orange and a grey sheet) and three refills of its grey
  sheet: a catchment more, a catchment fewer, and a column more with another moved. Each opened with no
  repair and no errors, the green sheet followed the grey one, its formulas were unchanged, and Worked out
  with data as of caught up with Downloaded data as of.
- **A damaged file is caught**: two files damaged on purpose (a heading that doesn't match its table, rows
  out of order) were refused by the hidden Excel (after about a minute), and the check said so.
- **#SPILL! is held as #VALUE!** in the file, with the real error kept aside for older Excels. The server
  reads it as #SPILL!, as Excel shows it.
- **A space before a spill goes inside its brackets** in the file: `, B2#` is `,_xlfn.ANCHORARRAY( B2)`, as
  Excel saves it. Written any other way, Excel shows the spaces in the wrong places (`"High",B2#> 30`), so
  `formulas.py` writes it Excel's way.
- **The check**: `backend/catalyst/importers/workbook/excel/check <workbook> [<saved copy>]`, run in WSL
  (not Docker). It opens the workbook in a hidden Excel of its own, works it out, reports repairs, errors,
  tables and formulas as JSON, and saves Excel's copy if asked. Excel takes a few seconds to quit after it.
- **Tests**: `backend/tests/test_workbook.py` (39 by the end of step 2), using the files Excel saved in
  `backend/tests/fixtures/workbook/`, and `backend/tests/workbook_trial.py`, which makes them.

### Step 2: the sample (2 December 2026)

`Catchment data - sample 2 (APHA working).xlsx`: About, APHA livestock (blue), APHA working (yellow), 14
Livestock and 15 Livestock Pressure (green), and 1 Catchments (grey). Made by
`backend/catalyst/importers/workbook/first.py` (which step 3 extends to the whole workbook) from the last
approved APHA upload (39) and the database.

The first sample (`Catchment data - sample (APHA).xlsx`) worked each green column out from APHA's table in
one long formula (LET, VSTACK of five FILTERs). Tom found those too hard to follow, so the second has a
working sheet (Tom's answers 8 to 11 above).

- **Every figure is today's**: Excel's 460 Livestock rows and 92 Livestock Pressure rows match the database's.
  The only differences are past the 12th significant figure (XlsxWriter writes 16, Excel keeps 17).
- **A blank is 0**: FILTER gives an empty cell as 0, as the importer reads a blank density or number. Text in
  a number column (e.g. Less than 5) goes in number_note instead.
- **APHA's headings are kept exactly as they came**, line breaks and all ("Beef Density⏎Per SqKm"), so the
  formulas show them too (`APHA[Beef Density⏎Per SqKm]`). Tidying them would only last until the next file is
  pasted in: Excel then renames the headings, and rewrites every formula to match.
- **Putting in a new file was tried in Excel** (on the first sample): delete the table's rows, paste the file
  at A1 with its headings. The table grew to fit, its headings became the file's, the formulas followed, and
  every figure was still today's, to the last digit. A shorter file shrank it, and the green sheets followed.
- **Tom's OK** (2 December 2026). He asked why the formulas show in grey below row 2: that's Excel 365's
  spilling (the formula is only in row 2, and fills the rows below). He was happy with it once he knew, so
  nothing was added for it.

### Step 3: the first workbook (2 December 2026)

`Catchment data - first.xlsx` (3.6 MB), made by `backend/catalyst/importers/workbook/first.py` from the last
approved source files and the database, then worked out and saved by Excel:

- **37 sheets**: About; the 7 inputs (Waterbody Lookup, APHA livestock, ESME, Natural England habitats, SAGIS
  source breakdown, SAGIS point vs diffuse, Water UK plans), each followed by its working sheet; the 8 green,
  6 orange and 8 grey sheets, each colour in number order. `layout.py` says what's where (the server finds the
  sheets by these names), `working.py` has each input's steps.
- **Water UK's plans had never been approved here**, so its blue sheet is made from the Reference folder's copy
  (`first.py ... water_company_plans=<file>`). Run through the old code, that copy gives exactly today's 150
  Sewerage Improvements rows.
- **Excel**: no errors on any sheet; it opens and works everything out in about a second.
- **Every figure is today's**: each of the 14 tables that will be uploaded (8 green, 6 orange) matches the
  database: the same rows, and the same values, numbers to 12 significant figures.
- **The test** (`backend/tests/workbook_first.py`, `fixtures/workbook/first.xlsx`): a small workbook made from
  cut-down input files with what's awkward in them (blanks, Less than 5, text where a number goes, values the
  original's formulas don't know, "shaded" in small letters, a habitat with no bands, two overflows at one site,
  an Abbey River in another management catchment). Excel's figures equal the old Python code's for the same
  files, in every table.
- **Where the workbook does differently** (none of these happens in today's files):
  - A habitat twice in one waterbody: Python added the two up; the workbook keeps two rows, and the upload is
    refused because the waterbody and habitat repeat.
  - Two waterbodies with the same name: Python refused the file; XLOOKUP takes the first. (Our 92 names are
    all different.)
  - Water UK's rows only match a waterbody whose management catchment is the row's. Python also matched a
    waterbody with no management catchment (all 92 have one).
  - Text where a number goes: Python listed it under the preview; the workbook leaves it blank (e.g. a
    Waterbody Lookup figure of N/A), or the upload is refused as not a whole number (e.g. an ESME score).
  - The preview's notes about rows left out are replaced by the blank Catchment IDs, and the inputs' row counts
    in the preview (step 4).
  - COUNTIFS (several overflows at a site) would treat a * or ? in a site's name as "anything".

### Step 4: uploading (2 December 2026)

`backend/catalyst/importers/workbook/upload.py` checks a workbook and works out what it would change; the admin
app has `POST /admin/workbooks/<name>/upload`, and the preview and approve pages take workbooks too.

- **The step 3 file shows no changes**: uploaded on this laptop's data, all 14 tables are unchanged (3,582
  rows). The upload takes about 4 seconds and the preview about 7 (it also reads the inputs, and the master's
  formulas to compare). The trial upload was deleted again afterwards (backup taken first:
  `backups/before-workbook-upload-2026-12-02.dump`).
- **The checks**, each with its reason and what to do: not a workbook, or a sheet or Excel table missing or
  renamed; not opened and saved in Excel since it was downloaded (About's *Worked out with data as of* is blank
  in a new file until Excel works it out); another upload approved since it was downloaded (*Made from upload*
  isn't the master's); any Excel error (#N/A ...) on a green or orange sheet, or a value that doesn't suit its
  column, or a repeated key, listed by sheet and cell.
- **Out-of-date downloaded data**: each grey table's fingerprint is kept in the workbook (a name,
  `downloaded_<table>`). If a grey table the formulas use has changed since, the upload is kept with the status
  *out of date*, and its page offers **Get this file with today's downloaded data**
  (`/admin/uploads/<id>/refilled`). When the catchments were last imported (`imported_at`) is left out of the
  fingerprint: no formula uses it, and an import run again with the same data shouldn't make the workbook out
  of date.
- **The preview**: a line per green and orange sheet (to add, change, delete, unchanged; the sheets with changes
  link to their rows below), the inputs (rows, how many are ours, the master's in brackets, and any changed
  heading in red, with a warning), and each formula that isn't the master's, before and after. **Approve** is
  shown even when no table changes, because approving makes the file the master.
- **Tests**: `backend/tests/test_workbook_upload.py` (the first workbook changes nothing and becomes the master;
  a typed-in change; changed formulas and headings; unsaved, superseded, renamed-sheet and out-of-date files).

### Step 5: downloading (2 December 2026)

`GET /admin/workbooks/<name>/download` gives the master with its grey sheets filled in again from today's data,
*Made from upload* set to the master's upload, *Downloaded data as of* to now, and each grey table's fingerprint.
Everything else is the master's, exactly. Before any workbook has been approved it gives the first workbook,
made from the inputs' last approved files (step 3); if an input has never been uploaded there (as Water UK's
plans here), it says so instead.

- **The real workbook, refilled** in 1.4 seconds (4.2 MB): Excel opens it with no repair message and no errors,
  works it out and saves it in under 2 seconds, and uploaded it shows no changes to any table.
- **Tests**: `fixtures/workbook/downloaded.xlsx` is the small workbook approved, downloaded and saved in Excel.
  Uploaded, it changes nothing and its formulas are the master's; once it's approved, the copy before it is
  refused. Also: the download has today's grey data and fingerprints but the master's typed-in rows and
  formulas, and can't be uploaded until Excel has worked it out.

### Step 6: the EA classification facts workbook (2 December 2026)

`EA classification facts - first.xlsx`, made by `first.py --workbook ea_facts` from the last approved facts file.
Its uploads are `ea_facts` (not `ea_classification_facts`, which is the source file's own uploads until step 8).

- **Sheets**: About; **EA classification facts** (blue: the EA's Classification Data sheet as sent, 96,402 rows
  and 38 columns, with Catchment ID); four yellow sheets; **8 EA Scores** and **9 EA Thresholds** (green); and
  **1 Catchments** (grey). One more yellow sheet than planned, and two more working sheets, because the steps
  have different numbers of rows:
  - **EA measures**: the rules, as two small tables. For each measure: average or median, decimal places, how
    its status follows from its thresholds (at or above, above, below), and biology's fixed thresholds. And
    which of the EA's facts are a measure's boundaries (e.g. Phosphate, High/Good Boundary - mg/l). These were
    the Power BI's DAX measures; here they can be read in one place.
  - **EA working**: a row per fact, beside the blue sheet's: its value as a number (the EA sends them as text),
    a 1/0 column for each biological measure's filter (e.g. `=(EAFacts[CLASS_ITEM_NAME]="Fish") *
    (EAFacts[FACT_NAME]="EQR")`), the physico-chemical measure by its fact name, and whether it's used.
  - **EA scores working**: the facts for a score, put in order, then a row per score: the average
    (AVERAGEIFS), or the median as the middle fact in order (the two middle ones' average for an even
    number), rounded; its four thresholds; and its status by its rule.
  - **EA thresholds working**: the facts that are boundaries, then a row per waterbody and measure: biology's
    fixed thresholds, or each of the EA's boundaries from the latest year that has it (the largest, if
    several).
- **Excel**: no errors anywhere. It opens and works everything out in 5.8 seconds (working it all out again
  takes 0.8), and saves in 7. Saved, the file is **20 MB** (the EA's own file is 15.6 MB), so workbook uploads
  now allow up to 50 MB (other uploads stay at 20). Uploading it takes about a second, its preview about 3
  (the inputs' row counts now read only what they need; the Catchment data preview went from 7 to 4).
- **Every figure is today's but two**: 9 EA Thresholds' 1,012 rows all match, and 1,702 of 8 EA Scores' 1,704.
  The two are averages of two facts that come to exactly 1.0275 (e.g. 1.008 and 1.047). Python's arithmetic
  made that 1.02749999..., and rounded it to 1.027; Excel rounds halves up, to 1.028, as the dashboard should
  (and as Power BI did). So the first upload of this workbook will show those two changes. Their statuses
  don't change (they're worked out before rounding).
- **Where the workbook does differently** (none of these happens in today's file): a fact that's both a
  biological and a physico-chemical measure's would count for the biological one only; a year written as text
  is left out (Python read "2016" as a year), and so is one that isn't a whole number (Python refused the
  file); Excel's VALUE reads a few more things as numbers than Python did (e.g. "1,000").
- **The preview** doesn't list changes to EA measures' tables, only what they change in 8 and 9 (they hold
  values, not formulas).
- **Tests**: `fixtures/workbook/ea.xlsx`, a small facts file with what's awkward in it (case, n/a, a year the
  page doesn't show, a non-site invertebrate fact, boundaries in two years and two in one year, a waterbody
  with no boundaries, one that isn't ours, and the 1.0275 case), worked out by Excel. Its figures are the
  old code's but for that one. Also its upload, approval and download on the admin page.
- **Still to do**: Tom tries it (open it in Excel, look round the working, change something and see it in the
  preview). Not uploaded here yet: that's for part C.

### Step 7: the drawing (2 December 2026)

**Tom OK'd it as drawn** ("everything looks good, so we can continue"), so part C builds this.

`published/admin-design/index.html` (locally, http://localhost:8080/admin-design/): the admin page with the two
workbooks, drawn in the admin page's own style, with lettered notes on what's changed. Not built (that's part
C). In short:

- **A box for each workbook** at the top, in place of the upload on each source file and Excel table: when it
  was last approved, **Download**, **Upload**, an upload waiting to be checked (with a link to its preview), and
  any problem with the last upload, in the box (including **Get this file with today's downloaded data**).
- **Earlier versions**, to undo. New, not in the plan above: an earlier approved workbook as it was would be
  refused (another has been approved since), so **Put it back** downloads it filled in with today's downloaded
  data and marked as made from the latest. Uploaded, its preview shows what going back changes.
- **The diagram's left column** is the workbooks' blue sheets, grouped by workbook, in blue; the typed-in tables
  share one orange card; the downloaded tables keep their API cards, tagged grey. **The Transformation column
  goes**: a blue sheet joins its tables directly.
- **A table's panel** says which sheets it comes through (blue, yellow, green) and in which workbook, in place
  of the Transformation panels. Download this table and its example rows stay.
- Unchanged: the Publish box, the numbered screenshots, Input for AI, Catchments, Locations and the dashboards.

### Step 7: the admin page, built (3 December 2026)

The admin page is as drawn (`published/admin-design/`), with the old uploads still working until part D.

- **A box for each workbook** (`app.py`'s `_workbook_box`, drawn in `templates/home.html`): its sheets by colour
  (7 blue, 7 yellow, 8 green, 6 orange, 8 grey), the last approved upload, **Download** and **Upload** ("Checking…"
  while it uploads), then any problems with the file just uploaded (in the box now, so `workbook_problems.html`
  went), an upload whose downloaded data was out of date (while it's the last one uploaded) with **Get this file
  with today's downloaded data**, each upload waiting to be checked with the sheets it changes (e.g. "It changes
  11 River Status Text (1 row)"), and **Earlier versions**. After approving or cancelling, the message is shown
  in the box.
- **Put it back** (`/admin/uploads/<id>/put-back`): an earlier approved workbook, filled in with today's downloaded
  data and marked as made from the master. Open it in Excel, save it and upload it: its preview shows what going
  back changes.
- **Before any workbook is approved**, Download makes the first one from the files last uploaded on their own. If
  one never was (here, Water UK's plans), the box says so instead of offering a download that fails.
- **The diagram** is drawn from the workbooks (`diagram.py`'s `workbooks`, and each table's `sheet`): under "In the
  Catchment data workbook", each blue sheet joined to the tables worked out from it, then one orange card for the
  typed-in tables; then the EA classification facts workbook's; then "Downloaded by the importers (grey sheets in
  the workbooks)", with their API cards as before. Each table is in its sheet's colour (green, orange or grey), and
  says Worked out, Typed in or Downloaded. The Transformation column and panels went (the transformations are still
  in the model, and `/admin/tables/<table>/example` still works, until part D takes them out with the source files'
  code).
- **The panels**: a table's says which sheets it comes through (blue, yellow, green; its orange sheet; or its
  download and its grey sheet), in which workbook, its rows and the upload that last changed it, then its download
  and columns as before. A blue sheet's says what the file is, its working sheets, the tables it fills, and how to
  put in a new file (the About sheet's steps). The orange card's lists the typed-in sheets.
- **The old uploads** are listed under the boxes ("The old uploads, one for each file or table"), each opening its
  upload as before (`/admin#upload-<name>`), with a note that a change made with one isn't in the workbook, so the
  workbook's next upload undoes it. Part D takes them out.
- **Tried with the real workbooks** on a copy of the local database (then deleted): `Catchment data - first.xlsx`
  uploaded in 4 seconds and changed no table; approved, downloaded, a change typed into 11 River Status Text, saved
  in Excel and uploaded, it showed that one row; approved, then upload 47 put back through Excel showed it going
  back. The EA workbook (20 MB) uploaded in about a second and changes two EA Scores, as step 6 found. A superseded
  copy, uploaded in the browser, showed its problem in the box; out-of-date downloaded data showed its box too.
- **Tests**: 348 pass. New: the model's workbooks and sheets (`test_diagram.py`); the boxes (waiting, approved,
  earlier versions, problems, out of date, a missing input) and Put it back (`test_workbook_upload.py`).
- **Next, before part D**: Tom uploads `Catchment data - first.xlsx` and `EA classification facts - first.xlsx`
  (in his Downloads) in their boxes, checks each preview and approves them.

### Step 8: taking out the old (3 December 2026)

Before it, Tom uploaded and approved the Catchment data workbook for real: upload 47 (`Catchment data -
first.xlsx`) changed one River Status Text row, and upload 48 put it back, so River Status Text is as it was on
2 December. The EA classification facts workbook isn't uploaded yet. A backup from just before step 8 is
`backups/before-take-out-the-old-2026-12-03.dump`.

- **Gone:** the source files' Python (`importers/inputs/`); each source file's and each table's own upload
  (`/admin/inputs/<name>/upload`, `/admin/tables/<table>/upload`) and the list of them under the boxes; the
  Transformation examples (`admin/examples.py`, `/admin/tables/<table>/example`) and the diagram's transformations
  (`diagram.yaml`'s `transformation`, `inputs` and `example` entries, which it now refuses). `excel/` keeps what the
  workbooks use: each table's download, and reading a row back in and comparing (`read_row`, `duplicates`,
  `compare`).
- **`schema.yaml`:** `filled_by: input` and `filled_by: excel` are now `filled_by: workbook`, with `workbook:
  catchment_data` or `workbook: ea_facts`. The schema tool checks that a workbook is named, and `layout.check`
  checks that the workbooks and `schema.yaml` agree. The uploads table's `examples` column is dropped (`schema apply
  --allow-data-loss`), and its descriptions now say what it holds before and after the workbooks.
- **Kept:** the maker of the first workbooks (`first.py` and `working.py`). Until a workbook has been approved, its
  Download makes the first one from the source files last uploaded on their own: the EA box needs it until Tom
  approves one. The rules it used from the old Python (the EA's measures and years, the classes, the ratings) are
  in `working.py` now, and `first.py` reads the source files itself (`.xls` too, so `xlrd` stays).
- **The old uploads stay as history:** each still has its page (`/admin/uploads/<id>`), saying it was "uploaded to
  APHA livestock data on its own, before the workbooks" and which tables it filled, and its file can still be
  downloaded. One still waiting (none was) could only be cancelled. An upload to a table that has since gone (e.g.
  Farms) isn't shown, as before. Old addresses still work: `/admin/tables/<table>` opens the table on the admin page,
  and `#upload-<table>` or `#transform-<table>` opens its panel.
- **The tests:** the figures the old Python worked out from the test files are kept in
  `tests/fixtures/workbook/worked-out-in-python.json`, so `test_workbook.py` still checks that the workbooks'
  formulas give the same. Before the code was taken out, the first workbooks made from the test files were checked
  to be the same before and after the move (apart from when they were made). The per-table upload tests became
  workbook tests (`test_workbook_upload.py`: deleting rows warned about, an out-of-date preview, cancelling, an
  approval waiting for a publish), and `test_admin.py` tests the old uploads' pages. **276 pass** (348 before: the
  old code's own tests went with it).
- **Checked in a browser:** the admin page has no errors, the two boxes and the diagram are as before, and each
  panel opens from its address.
- **Docs:** README ("From the workbooks"), OPERATING (§5), PLAN (§4.4) and PROGRESS describe the workbooks.
- **Nothing is committed.** The deleted files show as deleted in `git status`, and the new ones as untracked.

#### Notes for the live server (the shared test VM)

The VM is updated by copying the laptop's database, as it has been since 12 November (PROGRESS.md, "Deployed to
the test VM"). The copy brings the approved workbooks with it, and the uploads table without its `examples`
column. A `git pull` and `schema apply` alone wouldn't do: the VM has no approved workbook, and its first one
can't be made there, because Water UK's plans were never uploaded on their own. Best done after the EA workbook
is approved here, so both go across. After committing and pushing, on the laptop:

```bash
docker compose exec -T db pg_dump -U catalyst -d catalyst -Fc > backups/for-vm-2026-12-03.dump
scp backups/for-vm-2026-12-03.dump <user>@20.39.226.55:/opt/catchment-catalyst/
```

Then on the VM, in `/opt/catchment-catalyst` (the database and its user are both `catalyst`, as in its `.env`):

```bash
git pull
mkdir -p backups
docker compose exec -T db pg_dump -U catalyst -d catalyst -Fc > backups/vm-before-workbooks-2026-12-03.dump  # the VM's own, just in case
docker compose stop admin                       # so nothing is using the database
docker compose exec db dropdb -U catalyst catalyst
docker compose exec db createdb -U catalyst catalyst
docker compose exec -T db pg_restore -U catalyst -d catalyst --no-owner --no-privileges < for-vm-2026-12-03.dump
docker compose up -d --build                    # XlsxWriter is new in requirements.txt
docker compose run --build --rm schema plan     # should say "The database already matches schema.yaml."
docker compose run --build --rm publish
```

On 12 November the VM's database was empty to start with, so the `dropdb` and `createdb` lines are new. If
`pg_restore` stops with an error, restore `backups/vm-before-workbooks-2026-12-03.dump` the same way. Then check
the admin page (through the SSH tunnel, as before): both workbook boxes, a download, and the dashboards.
