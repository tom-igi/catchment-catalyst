# One workbook: the plan

**Agreed with Tom, 2 December 2026**, with the typed-in tables given a colour of their own (orange). Not
started. It's built in four parts, A to D (see "Running it: four parts"), each started by Tom.

## The idea

There would be one Excel workbook, instead of a separate upload for each source file and each Excel table.
The EA's classification facts get a second workbook. The sheets are coloured:

- **Inputs** (blue): the files outside organisations send, pasted in as they come.
- **Outputs** (green): exactly what goes into the database, one sheet per table, worked out from the inputs
  with Excel formulas.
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
| **Green, worked out** | 10 Habitat & Land Use, 12 ESME Risk Levels, 13 Waterbody Figures, 14 Livestock, 15 Livestock Pressure, 16 Phosphate Sources, 17 Phosphate Point / Diffuse, 18 Sewerage Improvements |
| **Orange, typed in** | 11 River Status Text, 19 Datasets, 20 Intervention Types, 21 Intervention Waterbodies, 22 Intervention Unit Costs, 23 Location Text |
| **Grey** | 1 Catchments (without the outlines and river lines, as its download is now), 2 EA Classifications, 3 EA RNAGs, 4 Storm Overflows, 5 Sewage Overflow Pressure, 6 River Obstacles, 7 Postcodes, 24 Locations |

**EA classification facts** (`EA classification facts - <date>.xlsx`, about 15 MB)

| Sheets | |
|---|---|
| **About** | As above |
| **Blue** | EA classification facts (the EA's Classification Data sheet, as sent) |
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
- **Each green or orange sheet is one table's columns** with the database's column names, and nothing else.
  On a green sheet, each column is one formula in row 2 that fills the rows below it ("spills", in Excel 365).
  A cell typed over by mistake then shows #SPILL! instead of quietly going into the database. An orange sheet
  is the table's rows, typed in.
- **An empty result ("") is an empty cell** in the database.
- **Any Excel error in an output** (#N/A, #SPILL!, #VALUE! and so on) stops the upload, with the sheet,
  column and row. A typo such as an ecological class of "Modrate" is caught this way.
- **A working sheet** (yellow tab) only where a step really needs one, perhaps in the EA workbook. The server
  never reads it.

### An example: 15 Livestock Pressure

| Column | Formula in row 2 |
|---|---|
| catchment_id | `=FILTER(APHA[Catchment ID], APHA[Catchment ID]<>"")` |
| nitrogen_load | `=FILTER(APHA[Beef Density Per SqKm]*70 + APHA[Dairy Density Per SqKm]*110 + APHA[Pig Density Per SqKm]*20 + APHA[Sheep Density Per SqKm]*13 + APHA[Poultry Per SqKm]*0.6, APHA[Catchment ID]<>"")` |
| phosphate_load | The same, with 13, 23, 5, 3 and 0.3 |
| nitrogen_and_phosphate_load | `=B2# + C2#` (the two columns before it, added up) |
| pressure | `=IFS(D2#>40000, "Very High", D2#>20000, "High", D2#>10000, "Medium", D2#>5000, "Low", TRUE, "Very Low")` |

14 Livestock has five rows per waterbody, so it stacks the five kinds with VSTACK: the beef rows, then the
dairy rows, and so on. The numbers are written into the formulas, where they can be read, as the Power BI had
them.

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
| A | 1. Prove the file handling | Not started |
| A | 2. Agree the look | Not started |
| B | 3. The first Catchment data workbook | Not started |
| B | 4. Upload, checks, preview and approve | Not started |
| B | 5. Download | Not started |
| B | 6. The EA classification facts workbook | Not started |
| B | 7. The admin page's design | Not started |
| C | 7. The admin page, built | Not started |
| D | 8. Take out the old | Not started |
