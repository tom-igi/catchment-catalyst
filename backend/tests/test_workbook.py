"""The workbooks (ONE-WORKBOOK-PLAN.md): formulas, reading a workbook Excel saved, and filling it in again.

The workbooks in fixtures/workbook were saved by Excel itself (see workbook_trial.py), as Excel can't
run here: trial.xlsx as made, trial-<how>.xlsx after `refill` filled its grey sheet in again, and
errors.xlsx with formulas that show Excel errors.
"""

import datetime
import io
import re
import zipfile
from pathlib import Path

import pytest

from catalyst.importers.workbook import xlsx
from catalyst.importers.workbook.formulas import in_file, shown
from catalyst.importers.workbook.write import DOWNLOADED_AS_OF, MADE_FROM_UPLOAD, WORKED_OUT_AS_OF
from catalyst.importers.workbook.xlsx import WorkbookError

from . import workbook_trial as trial

FIXTURES = Path(__file__).parent / "fixtures" / "workbook"
PRESSURE = "15 Livestock Pressure"


def fixture(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def table_rows(book: xlsx.Workbook, sheet: str) -> list[list]:
    return book.values(sheet)[1:]


def serial(when: datetime.datetime) -> float:
    return (when - datetime.datetime(1899, 12, 30)) / datetime.timedelta(days=1)


# --- Formulas ---------------------------------------------------------------------------

@pytest.mark.parametrize("formula, held", [
    ('=FILTER(APHA[Catchment ID], APHA[Catchment ID]<>"")', '=_xlfn._xlws.FILTER(APHA[Catchment ID], APHA[Catchment ID]<>"")'),
    ("=B2# + C2#", "=_xlfn.ANCHORARRAY(B2) +_xlfn.ANCHORARRAY( C2)"),  # as Excel saves it, checked 2 Dec 2026
    ('=IFS(B2#>80, "High", B2#>30, "Medium", TRUE, "Low")',
     '=_xlfn.IFS(_xlfn.ANCHORARRAY(B2)>80, "High",_xlfn.ANCHORARRAY( B2)>30, "Medium", TRUE, "Low")'),
    ("=VSTACK('APHA working'!A2#, 'APHA working'!B2#)",
     "=_xlfn.VSTACK(_xlfn.ANCHORARRAY('APHA working'!A2),_xlfn.ANCHORARRAY( 'APHA working'!B2))"),
    ("='15 Livestock Pressure'!$B$2# * 2", "=_xlfn.ANCHORARRAY('15 Livestock Pressure'!$B$2) * 2"),
    ("=SUM(Totals!D2#)", "=SUM(_xlfn.ANCHORARRAY(Totals!D2))"),
    ('=XLOOKUP(TRIM([@[Catchment Name]]), Catchments[name], Catchments[id], "")',
     '=_xlfn.XLOOKUP(TRIM([[#This Row],[Catchment Name]]), Catchments[name], Catchments[id], "")'),
    ("=[@Beef]*70", "=[[#This Row],Beef]*70"),
    ('=LET(load, D2#, IFS(load>10000, "Very High", TRUE, "Low"))',
     '=_xlfn.LET(_xlpm.load,_xlfn.ANCHORARRAY( D2), _xlfn.IFS(_xlpm.load>10000, "Very High", TRUE, "Low"))'),
    ("=LET(matched, APHA[Catchment ID]<>\"\", n, ROWS(FILTER(APHA[Name], matched)), n*5)",
     "=_xlfn.LET(_xlpm.matched, APHA[Catchment ID]<>\"\", _xlpm.n, ROWS(_xlfn._xlws.FILTER(APHA[Name], _xlpm.matched)), _xlpm.n*5)"),
    # Text in quotes stays as it is, even if it looks like a formula.
    ('=IF(A2="B2# or LET(x", "FILTER(", A2)', '=IF(A2="B2# or LET(x", "FILTER(", A2)'),
    ('=VSTACK(A2#, "say ""B2#""")', '=_xlfn.VSTACK(_xlfn.ANCHORARRAY(A2), "say ""B2#""")'),
])
def test_formulas_as_excel_files_hold_them(formula, held):
    assert in_file(formula) == held
    assert shown(held) == formula


def test_a_table_name_or_function_isnt_taken_for_a_let_name():
    # n is a LET name here, so it's marked; N( is a function and N[ a table, so they aren't.
    assert in_file("=LET(n, 1, N(n) + SUM(N[x]))") == "=_xlfn.LET(_xlpm.n, 1, N(_xlpm.n) + SUM(N[x]))"


# --- Reading a workbook Excel saved ---------------------------------------------------------

def test_reads_what_excel_worked_out():
    book = xlsx.read(fixture("trial.xlsx"))
    assert list(book.sheets) == ["About", "APHA livestock", PRESSURE, "11 River Status Text", "1 Catchments"]
    assert table_rows(book, PRESSURE) == [
        ["GB108050008080", 175, 32.5, 207.5, "Low", "West Okement"],  # a blank density counts as 0
        ["GB108050014460", 6630.9, pytest.approx(1337.91), pytest.approx(7968.81), "High", "Langham Lake"],
        ["GB108050014340", 14027, 2831.3, 16858.3, "Very High", "Lower Little River Dart"],
    ]
    # The input's Catchment ID column: Bradwell Stream isn't one of the catchments yet, so it's empty.
    assert [row[3] for row in table_rows(book, "APHA livestock")] == ["GB108050008080", "GB108050014460", None, "GB108050014340"]
    # Text that starts with = is text, as typed.
    assert table_rows(book, "11 River Status Text")[1] == ["GB108050014460", "=Not a formula, as it was typed"]


def test_reads_formulas_as_excel_shows_them():
    book = xlsx.read(fixture("trial.xlsx"))
    number, cells = list(book.rows(PRESSURE))[1]
    assert number == 2
    assert [cell.formula for cell in cells] == [
        '=FILTER(APHA[Catchment ID], APHA[Catchment ID]<>"")',
        '=FILTER(APHA[Beef Density Per SqKm]*70 + APHA[Dairy Density Per SqKm]*110, APHA[Catchment ID]<>"")',
        '=FILTER(APHA[Beef Density Per SqKm]*13 + APHA[Dairy Density Per SqKm]*23, APHA[Catchment ID]<>"")',
        "=B2# + C2#",
        '=LET(load, D2#, IFS(load>10000, "Very High", load>5000, "High", load>1000, "Medium", TRUE, "Low"))',
        "=XLOOKUP(A2#, Catchments[id], Catchments[name])",
    ]
    # Only the cell a formula is typed in has it; the rest of the spill only has values.
    assert all(cell.formula is None for _, cells in list(book.rows(PRESSURE))[2:] for cell in cells)


def test_reads_the_excel_tables():
    book = xlsx.read(fixture("trial.xlsx"))
    apha = book.table("apha")  # names are found ignoring case, as in Excel
    assert (apha.name, apha.sheet, apha.ref) == ("APHA", "APHA livestock", "A1:D5")
    assert apha.columns == ("Catchment Name", "Beef Density Per SqKm", "Dairy Density Per SqKm", "Catchment ID")
    assert apha.formulas == {"Catchment ID": '=XLOOKUP(TRIM(APHA[@[Catchment Name]]), Catchments[name], Catchments[id], "")'}
    assert book.table("Catchments").ref == "A1:C4"
    with pytest.raises(WorkbookError, match="no Excel table called Livestock"):
        book.table("Livestock")


def test_reads_the_about_cells():
    book = xlsx.read(fixture("trial.xlsx"))
    assert book.where(DOWNLOADED_AS_OF) == ("About", "B25")
    assert book.cell(MADE_FROM_UPLOAD).value == 47
    assert book.cell(DOWNLOADED_AS_OF).value == book.cell(WORKED_OUT_AS_OF).value == trial.DOWNLOADED
    assert book.cell(WORKED_OUT_AS_OF).formula == "=B25"


def test_reads_excel_errors():
    book = xlsx.read(fixture("errors.xlsx"))
    errors = {(number, column): cell.error for number, cells in book.rows(PRESSURE)
              for column, cell in enumerate(cells, start=1) if cell and cell.error}
    # A2 can't spill over the text typed in A4; IFS has no band for the third; 1/0 in the second row.
    assert errors == {(2, 1): "#SPILL!", (4, 2): "#N/A", (3, 3): "#DIV/0!"}


def test_refuses_a_file_that_isnt_a_workbook():
    with pytest.raises(WorkbookError, match="isn't an Excel workbook"):
        xlsx.read(b"catchment_id,pressure\n")
    with pytest.raises(WorkbookError, match="no sheet called Livestock"):
        list(xlsx.read(fixture("trial.xlsx")).rows("Livestock"))


# --- Filling in the grey sheets ---------------------------------------------------------------

@pytest.mark.parametrize("how", list(trial.REFILLS))
def test_refill_changes_only_the_grey_sheet_and_the_about_cell(how):
    saved = fixture("trial.xlsx")
    before, after = zipfile.ZipFile(io.BytesIO(saved)), zipfile.ZipFile(io.BytesIO(trial.refill(saved, how)))
    changed = {name for name in after.namelist() if after.read(name) != before.read(name)}
    assert changed == {
        "xl/worksheets/sheet5.xml",  # 1 Catchments
        "xl/tables/table3.xml",  # its size
        "xl/worksheets/sheet1.xml",  # About: Downloaded data as of
        "xl/workbook.xml",  # work everything out again when it's next opened
        "xl/_rels/workbook.xml.rels", "[Content_Types].xml",  # without the old calculation order
    }
    assert set(before.namelist()) - set(after.namelist()) == {"xl/calcChain.xml"}
    assert re.search(r'<calcPr\b[^>]*fullCalcOnLoad="1"', after.read("xl/workbook.xml").decode())
    assert "calcChain" not in after.read("[Content_Types].xml").decode()


@pytest.mark.parametrize("how", list(trial.REFILLS))
def test_refill_fills_in_the_table_and_the_about_cell(how):
    columns, rows, downloaded = trial.REFILLS[how]
    book = xlsx.read(trial.refill(fixture("trial.xlsx"), how))
    catchments = book.table("Catchments")
    assert catchments.columns == columns
    assert catchments.ref == f"A1:{xlsx.column_letter(len(columns))}{len(rows) + 1}"
    assert book.values("1 Catchments") == [
        list(columns), *[[serial(v) if isinstance(v, datetime.datetime) else v for v in row] for row in rows]]
    assert book.cell(DOWNLOADED_AS_OF).value == downloaded
    # Excel hasn't worked it out again yet: that's how an upload knows it wasn't opened and saved.
    assert book.cell(WORKED_OUT_AS_OF).value == trial.DOWNLOADED
    assert book.cell(MADE_FROM_UPLOAD).value == 47


def test_refill_keeps_the_formats():
    book = xlsx.read(trial.refill(fixture("trial.xlsx"), "grown"))
    sheet = book.zip.read(book.sheets["1 Catchments"]).decode()
    saved = xlsx.read(fixture("trial.xlsx"))
    old = saved.zip.read(saved.sheets["1 Catchments"]).decode()
    style = lambda xml, ref: re.search(rf'<c r="{ref}" s="(\d+)"', xml)[1]  # noqa: E731
    assert style(sheet, "A1") == style(old, "A1")  # the heading's
    assert style(sheet, "C5") == style(old, "C2")  # a new row's date


@pytest.mark.parametrize("how, rows", [
    ("grown", [
        ["GB108050008080", 175, 32.5, 207.5, "Low", "West Okement"],
        ["GB108050014460", 6630.9, pytest.approx(1337.91), pytest.approx(7968.81), "High", "Langham Lake"],
        ["GB108050014310", pytest.approx(19220.3), pytest.approx(3945.89), pytest.approx(23166.19), "Very High", "Bradwell Stream"],
        ["GB108050014340", 14027, 2831.3, 16858.3, "Very High", "Lower Little River Dart"],
    ]),
    ("shrunk", [
        ["GB108050008080", 175, 32.5, 207.5, "Low", "West Okement"],
        ["GB108050014460", 6630.9, pytest.approx(1337.91), pytest.approx(7968.81), "High", "Langham Lake"],
    ]),
])
def test_excel_works_out_a_refilled_workbook_again(how, rows):
    """What Excel made of a refilled workbook: the green sheet follows the grey one, and its formulas are as
    they were."""
    saved, refilled = xlsx.read(fixture("trial.xlsx")), xlsx.read(fixture(f"trial-{how}.xlsx"))
    assert table_rows(refilled, PRESSURE) == rows
    assert refilled.cell(WORKED_OUT_AS_OF).value == refilled.cell(DOWNLOADED_AS_OF).value == trial.REFILLS[how][2]
    for sheet in saved.sheets:
        formulas = lambda book: [c.formula for _, cells in book.rows(sheet) for c in cells if c and c.formula]  # noqa: E731
        assert formulas(refilled) == formulas(saved)
        errors = [c.error for _, cells in refilled.rows(sheet) for c in cells if c and c.error]
        assert errors == []
    assert refilled.table("APHA").formulas == saved.table("APHA").formulas


def test_excel_keeps_a_refilled_tables_new_columns():
    refilled = xlsx.read(fixture("trial-new-column.xlsx"))
    assert refilled.table("Catchments").columns == ("name", "id", "imported_at", "area_ha")
    assert table_rows(refilled, PRESSURE)[0][5] == "West Okement"  # Catchments[name] found where it moved


def test_refill_refuses_what_it_cant_do():
    saved = fixture("trial.xlsx")
    with pytest.raises(WorkbookError, match="no Excel table called Rivers"):
        xlsx.refill(saved, tables={"Rivers": (("id",), [])})
    with pytest.raises(WorkbookError, match="Row 2 has 1 values, but the table has 2 columns"):
        xlsx.refill(saved, tables={"Catchments": (("id", "name"), [("GB108050008080",)])})
    with pytest.raises(WorkbookError, match="more than an Excel cell holds"):
        xlsx.refill(saved, tables={"Catchments": (("id",), [("x" * 40_000,)])})
    with pytest.raises(WorkbookError, match="no cell called downloaded"):
        xlsx.refill(saved, cells={"downloaded": "today"})


def test_refill_with_no_rows_leaves_an_empty_row():
    book = xlsx.read(xlsx.refill(fixture("trial.xlsx"), tables={"Catchments": (("id", "name"), [])}))
    assert book.table("Catchments").ref == "A1:B2"  # an Excel table always has a row
    assert book.values("1 Catchments") == [["id", "name"]]


def test_refill_writes_text_exactly():
    awkward = ["<b> & \"quoted\"", "  spaces either side  ", "=1+1", "line\nbreak", "_x0041_ as typed", "a\r\nb"]
    book = xlsx.read(xlsx.refill(fixture("trial.xlsx"), tables={"Catchments": (("name",), [(t,) for t in awkward])}))
    assert [row[0] for row in table_rows(book, "1 Catchments")] == awkward


def test_refill_writes_values_as_excel_holds_them():
    when = datetime.datetime(2026, 12, 2, 15, 45, tzinfo=datetime.UTC)  # 15:45 in UK time too, in December
    book = xlsx.read(xlsx.refill(fixture("trial.xlsx"), tables={"Catchments": (
        ("text", "whole", "number", "yes", "when", "day", "list", "empty"),
        [("GB1", 7, 0.1 + 0.2, True, when, datetime.date(2026, 12, 2), ["GB1", "GB2"], None)],
    )}))
    assert table_rows(book, "1 Catchments") == [
        ["GB1", 7, 0.1 + 0.2, True, serial(datetime.datetime(2026, 12, 2, 15, 45)), 46358, "GB1, GB2"]]


@pytest.mark.parametrize("ref, sheet_data, expected", [
    # The cell is there: it's changed, keeping its format.
    ("B2", '<row r="2"><c r="A2"/><c r="B2" s="4" t="s"><v>0</v></c></row>',
     '<row r="2"><c r="A2"/><c r="B2" s="4" t="inlineStr"><is><t xml:space="preserve">new</t></is></c></row>'),
    # Its row is there, but not the cell: it goes in its place in the row.
    ("B2", '<row r="2"><c r="A2"/><c r="C2"/></row>',
     '<row r="2"><c r="A2"/><c r="B2" t="inlineStr"><is><t xml:space="preserve">new</t></is></c><c r="C2"/></row>'),
    ("B2", '<row r="2" ht="20"/>', '<row r="2" ht="20"><c r="B2" t="inlineStr"><is><t xml:space="preserve">new</t></is></c></row>'),
    # Its row isn't there: it goes in its place among the rows.
    ("B2", '<row r="1"/><row r="3"/>',
     '<row r="1"/><row r="2"><c r="B2" t="inlineStr"><is><t xml:space="preserve">new</t></is></c></row><row r="3"/>'),
])
def test_setting_a_cell(ref, sheet_data, expected):
    sheet = f"<worksheet><sheetData>{sheet_data}</sheetData></worksheet>"
    assert xlsx._set_cell(sheet, ref, "new") == f"<worksheet><sheetData>{expected}</sheetData></worksheet>"


# --- The first Catchment data workbook ---------------------------------------------------------

def test_first_workbook_is_set_out_as_agreed(engine):
    from catalyst.importers.workbook import download
    from catalyst.importers.workbook.layout import CATCHMENT_DATA

    from . import workbook_first
    from .workbook_first import ABBEY_ROW, APHA_HEADINGS

    workbook_first.fill(engine)
    book = xlsx.read(workbook_first.make(engine))
    # About; each input (blue) with its working (yellow); then worked out (green), typed in (orange) and
    # downloaded (grey), each by its number.
    inputs = [name for i in CATCHMENT_DATA for name in (i.sheet, i.working)]
    numbered = [s.split(" ", 1)[0] for s in list(book.sheets)[1 + len(inputs):]]
    assert list(book.sheets)[:1 + len(inputs)] == ["About", *inputs]
    assert numbered == ["10", "12", "13", "14", "15", "16", "17", "18", "11", "19", "20", "21", "22", "23",
                        "1", "2", "3", "4", "5", "6", "7", "24"]
    assert "17 Phosphate Point or Diffuse" in book.sheets and "3 EA RNAGs" in book.sheets
    # APHA's file as it came, headings and all, with the worked out Catchment ID on its right.
    apha = book.table("APHA")
    assert (apha.columns, apha.ref) == ((*APHA_HEADINGS, "Catchment ID"), "A1:S4")
    # (XlsxWriter writes numbers to 16 significant figures, so the 17th can differ.)
    assert book.values("APHA livestock")[1][:18] == [pytest.approx(v, rel=1e-15) if isinstance(v, float) else v
                                                     for v in ABBEY_ROW]
    assert apha.formulas["Catchment ID"] == '=XLOOKUP(TRIM([@[Catchment \nName]]), Catchments[name], Catchments[id], "")'
    assert book.table("WaterUK").formulas["Catchment ID"] == (
        '=XLOOKUP(TRIM([@[Water Body]]) & " in " & TRIM([@[Management Catchment]]), '
        'Catchments[name] & " in " & Catchments[management_catchment], Catchments[id], "")')
    # The working sheets: one short step in each column, using the inputs' headings as the files have them.
    steps = working_steps(book, "APHA working")
    assert steps["Beef density"] == '=FILTER(APHA[Beef Density\nPer SqKm], APHA[Catchment ID]<>"")'
    assert steps["Beef rating"] == '=IFS(B2#>80, "High", B2#>30, "Medium", TRUE, "Low")'
    assert steps["Nitrogen load"] == "=B2#*70 + C2#*110 + D2#*20 + E2#*13 + F2#*0.6"
    assert steps["Nitrogen and phosphate load"] == "=L2# + M2#"
    assert steps["Beef number"] == '=IF(ISTEXT(P2#), "", P2#)'
    steps = working_steps(book, "Waterbody Lookup working")
    assert steps["Farms"] == '=FILTER(IF(ISNUMBER(Lookup[FARMS]), Lookup[FARMS], ""), Lookup[Catchment ID]<>"")'
    assert steps["Private sewerage rating"] == ('=IFS(P2#="", "", P2#<0.1, "Very Low", P2#<0.15, "Low", P2#<0.3, '
                                                '"Medium", P2#<1, "High", TRUE, "Very High")')
    assert working_steps(book, "ESME working")["Overheating"] == (
        '=SWITCH(J2#, "No shade", "High", "Medium shade", "Medium", "Shaded", "Low", "")')
    # The green sheets pick up the working columns.
    assert list(working_steps(book, PRESSURE).values()) == [f"='APHA working'!{c}2#" for c in "ALMNO"]
    assert working_steps(book, "14 Livestock")["density"] == "=VSTACK(" + ", ".join(
        f"'APHA working'!{c}2#" for c in "BCDEF") + ")"
    assert working_steps(book, "16 Phosphate Sources")["percent"] == (
        "=FILTER('SAGIS sources working'!H2#, 'SAGIS sources working'!I2#)")
    # The typed-in and downloaded tables, as Excel tables.
    assert book.table("RiverStatusText").sheet == "11 River Status Text"
    assert book.table("Catchments").ref == "A1:O4"
    # Worked out with data as of is blank until Excel works it out, so an upload that wasn't opened is refused.
    assert book.cell(DOWNLOADED_AS_OF).value and book.cell(WORKED_OUT_AS_OF).value in ("", None)
    assert book.cell(WORKED_OUT_AS_OF).formula == f"={book.where(DOWNLOADED_AS_OF)[1]}"
    # The downloaded tables' fingerprints, to tell when one has changed since.
    with engine.connect() as conn:
        prints = download.fingerprints(conn, workbook_first.SCHEMA, ["catchments"])
    assert book.constant("downloaded_catchments") == prints["downloaded_catchments"]


def working_steps(book: xlsx.Workbook, sheet: str) -> dict[str, str]:
    """A working or worked out sheet's formulas, by their headings."""
    (_, headings), (_, formulas) = list(book.rows(sheet))[:2]
    return {h.value: f.formula for h, f in zip(headings, formulas)}


def test_first_workbook_works_out_what_python_did(engine):
    """Excel's figures in fixtures/workbook/first.xlsx (made by workbook_first.py) are the ones the old Python
    code works out from the same files: every worked out table, and the typed-in one, has no changes."""
    from catalyst.importers.excel import compare
    from catalyst.importers.workbook.layout import CATCHMENT_DATA_BOOK, numbers
    from catalyst.importers.workbook.upload import SAME_DIGITS, table_rows

    from . import workbook_first

    workbook_first.fill(engine)
    schema = workbook_first.SCHEMA
    book = xlsx.read((FIXTURES / "first.xlsx").read_bytes())
    checked = {}
    with engine.connect() as conn:
        for table in numbers():
            if table not in CATCHMENT_DATA_BOOK.tables(schema):  # downloaded, or the EA workbook's
                continue
            comparison = compare(conn, schema.metadata.tables[table], table_rows(book, schema, table), digits=SAME_DIGITS)
            assert not comparison.has_changes, (table, comparison)
            checked[table] = comparison.unchanged
    assert checked == {
        "habitat_land_use": 7, "river_status_text": 1, "esme_risk_levels": 3, "waterbody_figures": 3, "livestock": 10,
        "livestock_pressure": 2, "phosphate_sources": 5, "phosphate_point_diffuse": 4, "sewerage_improvements": 4,
        "datasets": 0, "intervention_types": 0, "intervention_waterbodies": 0, "intervention_unit_costs": 0,
        "location_text": 0,
    }


def test_every_table_has_a_sheet_name_excel_takes():
    """Excel's sheet names are at most 31 characters, without / \\ ? * [ ] or :."""
    import yaml

    from catalyst.db import load_schema
    from catalyst.importers.workbook.layout import DIAGRAM, sheet_name

    schema = load_schema()
    tables = yaml.safe_load(DIAGRAM.read_text(encoding="utf-8"))["numbers"]
    assert len(tables) == 24
    for name in (sheet_name(schema, table) for table in tables):
        assert len(name) <= 31 and not set(name) & set("/\\?*[]:"), name


# --- The first EA classification facts workbook -------------------------------------------------------------

def test_ea_workbook_is_set_out_as_agreed(engine):
    from . import workbook_first

    workbook_first.fill(engine)
    workbook_first.fill_ea(engine)
    book = xlsx.read(workbook_first.make_ea(engine))
    assert list(book.sheets) == ["About", "EA classification facts", "EA measures", "EA working", "EA scores working",
                                 "EA thresholds working", "8 EA Scores", "9 EA Thresholds", "1 Catchments"]
    assert book.table("EAFacts").formulas["Catchment ID"] == (
        '=XLOOKUP(TRIM([@[WATERBODY_ID]]), Catchments[id], Catchments[id], "")')
    measures = book.values("EA measures")
    assert measures[0][:9] == ["Measure", "Values", "Decimals", "Status", "Thresholds", "High", "Good", "Moderate", "Poor"]
    assert measures[1][:9] == ["Fish (EQR)", "average", 3, "at or above", "fixed", 0.7, 0.4, 0.2, 0.03]
    assert measures[6][:9] == ["Ammonia (mg/l)", "median", 3, "below", "the EA's", None, None, None, None]
    assert measures[1][10:] == ["Ammonia (Phys-Chem)", "High/Good Boundary - mg/l", "Ammonia (mg/l)", "High"]
    steps = working_steps(book, "EA working")
    assert steps["Value"] == '=IF(EAFacts[FACTVALUE]="", "", IFERROR(VALUE(EAFacts[FACTVALUE]), ""))'
    assert steps["Fish (EQR)"] == '=(EAFacts[CLASS_ITEM_NAME]="Fish") * (EAFacts[FACT_NAME]="EQR")'
    assert steps["Measure"].startswith('=IFS(B2#, "Fish (EQR)", C2#, "Inverts NTAXA (EQR)",')
    steps = working_steps(book, "EA scores working")
    assert steps["Median"] == "=(N2# + O2#) / 2"
    assert steps["Lower middle"] == "=INDEX(G2#, M2# + INT((L2# - 1) / 2))"
    assert working_steps(book, "8 EA Scores")["value"] == "='EA scores working'!U2#"
    assert working_steps(book, "9 EA Thresholds")["poor"] == (
        "=FILTER('EA thresholds working'!W2#, 'EA thresholds working'!X2#)")
    assert book.table("Catchments").sheet == "1 Catchments"


def test_ea_workbook_works_out_what_python_did(engine):
    """Excel's figures in fixtures/workbook/ea.xlsx are the old Python code's, but for a value that's exactly half
    way: Excel rounds 1.0275 up, as the dashboard should (Python's floating point made it 1.02749999... and 1.027)."""
    from catalyst.importers.excel import compare
    from catalyst.importers.workbook.upload import SAME_DIGITS, table_rows

    from . import workbook_first
    from .workbook_first import ABBEY

    workbook_first.fill(engine)
    workbook_first.fill_ea(engine)
    schema = workbook_first.SCHEMA
    book = xlsx.read((FIXTURES / "ea.xlsx").read_bytes())
    with engine.connect() as conn:
        scores = compare(conn, schema.metadata.tables["ea_scores"], table_rows(book, schema, "ea_scores"), digits=SAME_DIGITS)
        thresholds = compare(conn, schema.metadata.tables["ea_thresholds"], table_rows(book, schema, "ea_thresholds"),
                             digits=SAME_DIGITS)
    assert not thresholds.has_changes and thresholds.unchanged == 5 + 5 + 2  # biology's for both, phosphate, ammonia
    assert (scores.added, scores.removed, scores.unchanged) == ([], [], 13)
    [changed] = scores.changed
    assert changed.row.values["catchment_id"] == ABBEY and changed.row.values["measure"] == "Inverts ASPT (EQR)"
    assert (changed.old["value"], changed.row.values["value"], changed.columns) == (1.027, 1.028, ["value"])


def test_ea_workbook_picks_a_fact_for_each_measure():
    """EA working's columns pick the facts for each measure, in the measures' order (the picks were checked against
    the old Python's filters before it was taken out, and ea.xlsx's figures still are)."""
    from catalyst.importers.workbook.working import BIOLOGY, CHEMISTRY, MEASURES

    assert list(BIOLOGY) + list(CHEMISTRY) == [m.name for m in MEASURES]
