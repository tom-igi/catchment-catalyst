"""Source files: reading one as it came, and filling its tables with its data, as it came."""

import io
from pathlib import Path

import pytest
import sqlalchemy as sa
from openpyxl import Workbook

from catalyst import rules
from catalyst.admin import examples
from catalyst.db import load_schema
from catalyst.db.sync import apply_changes
from catalyst.importers import inputs
from catalyst.importers.excel import UploadError
from catalyst.importers.inputs import read_sheet, read_sheets, waterbody_lookup

SCHEMA = load_schema()
APHA = inputs.INPUTS["apha_livestock"]
LOOKUP = inputs.INPUTS["waterbody_lookup"]
ESME = inputs.INPUTS["esme"]
HABITAT = inputs.INPUTS["habitat"]
SAGIS = inputs.INPUTS["sagis_phosphate"]
PLANS = inputs.INPUTS["water_company_plans"]
FACTS = inputs.INPUTS["ea_classification_facts"]
LATEST = inputs.INPUTS["ea_latest_classification"]
# A cut-down Waterbody Lookup.xls (an older Excel file, as the original is): Abbey River and Badgworthy
# Water's rows from the real one, Bray with no farms figure, and a waterbody that isn't one of ours.
LOOKUP_FILE = Path(__file__).with_name("fixtures") / "waterbody-lookup.xls"
ABBEY, BADGWORTHY, BRAY = "GB108050014050", "GB108051020570", "GB108050014470"

# APHA's headings, with its line breaks, and some of the columns the original didn't use.
APHA_HEADINGS = (
    "Catchment \nName", "Catchment\nSqKm", "Cattle Units \nwithin Catchment", 'Total "Beef" Units', "Beef \nPopulation",
    "Beef Density\nPer SqKm", 'Total "Dairy" Units', "Dairy \nPopulation", "Dairy Density\nPer SqKm",
    "Pig Units \nwithin Catchment", "Total Pig Numbers", "Pig Density Per SqKm", "Sheep Units \nwithin Catchment",
    "Total Sheep Numbers", "Sheep Density Per SqKm", "Poultry Units \nwithin Catchment", "Total Poultry Numbers",
    "Poultry \nPer SqKm",
)
# Abbey River's row in APHA Livestock Data Feb 2026.xlsx.
ABBEY_ROW = ("Abbey River", 16.992163206999997, 11, 8, 635, 37.370168369051974, "Less than 5", 1245, 73.26907026688143,
             9, 248, 14.594963394527385, 14, 974, 57.320541718829325, 14, 15422, 907.5948607677473)
# Badgworthy Water's: no dairy cattle, pigs or poultry (blank).
BADGWORTHY_ROW = ("Badgworthy Water", 25.484844403, "Less than 5", "Less than 5", 25, 0.9809751868470138, None, None,
                  None, None, None, None, "Less than 5", 26, 1.0202141943208944, None, None, None)


def workbook(*sheets: tuple[str, list[tuple]]) -> bytes:
    book = Workbook()
    book.remove(book.active)
    for name, rows in sheets:
        sheet = book.create_sheet(name)
        for row in rows:
            sheet.append(list(row))
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def apha_file(*rows, sheet="Appendix 1 EIR2026_00630") -> bytes:
    return workbook(("Notes", [("Sent on request",)]), (sheet, [APHA_HEADINGS, *rows]))


def problems_with(call) -> str:
    with pytest.raises(UploadError) as error:
        call()
    return "\n".join(error.value.problems)


@pytest.fixture
def database(engine):
    apply_changes(engine, SCHEMA)
    with engine.begin() as conn:
        for catchment_id, name in [(ABBEY, "Abbey River"), (BADGWORTHY, "Badgworthy Water"), (BRAY, "Bray (Mole to Hole Water)")]:
            conn.execute(sa.text("INSERT INTO catchments (id, name, waterbody_type) VALUES (:id, :name, 'River')"),
                         {"id": catchment_id, "name": name})
        for table, rows in rules.STARTING_ROWS.items():  # the rules, as the migration fills them
            conn.execute(SCHEMA.metadata.tables[table].insert(), rows)
    return engine


def run(database, data, name="APHA Livestock Data Feb 2026.xlsx", source=APHA):
    with database.connect() as conn:
        return source.run(conn, SCHEMA, data, name)


# --- Reading a file as it came ----------------------------------------------------

def test_reads_the_named_sheet_by_its_headings():
    data = workbook(
        ("Notes", [("Catchment Name", "Beef Population"), ("Not this one", 1)]),
        ("Appendix", [("Beef \nPopulation", "Extra", " catchment  NAME "), (635, "x", "Abbey River"), (None, None, None),
                      (25, None, "Badgworthy Water")]),
    )
    rows = read_sheet(data, "file.xlsx", "Appendix", ("Catchment Name", "Beef Population"))
    assert [(r.line, r.cells) for r in rows] == [
        (2, {"Catchment Name": "Abbey River", "Beef Population": 635}),  # case, spaces and line breaks don't matter
        (4, {"Catchment Name": "Badgworthy Water", "Beef Population": 25}),  # empty rows are skipped
    ]


def test_a_renamed_sheet_is_found_by_its_headings():
    data = workbook(("Notes", [("Something else",)]), ("Appendix 2 EIR2026_00999", [("Catchment Name",), ("Abbey River",)]))
    rows = read_sheet(data, "file.xlsx", "Appendix 1 EIR2026_00630", ("Catchment Name",))
    assert [r.cells for r in rows] == [{"Catchment Name": "Abbey River"}]


def test_missing_columns_are_named():
    data = workbook(("Appendix", [("Catchment Name", "Beef Population")]))
    problems = problems_with(lambda: read_sheet(data, "file.xlsx", "Appendix", ("Catchment Name", "Beef Population", "Pigs")))
    assert problems == "Row 1 is missing this column: Pigs. The columns it needs are: Catchment Name, Beef Population, Pigs."
    data = workbook(("One", [("Catchment Name",)]), ("Two", [("Pigs",)]))
    assert "None of the sheets has every column it needs" in problems_with(
        lambda: read_sheet(data, "file.xlsx", None, ("Catchment Name", "Pigs")))


def test_reads_older_excel_workbooks():
    rows = read_sheet(LOOKUP_FILE.read_bytes(), "Waterbody Lookup.xls", "Waterbody Lookup", ("WBID", "FARMS"))
    assert [r.cells for r in rows][:1] == [{"WBID": "GB108050014050", "FARMS": 24.0}]
    assert rows[2].cells == {"WBID": "GB108050014470", "FARMS": None}  # an empty cell
    assert "This isn't an older Excel workbook (.xls)" in problems_with(lambda: read_sheet(b"no", "file.xls", None, ("WBID",)))


def test_reads_excel_workbooks_and_csv_files_only():
    rows = read_sheet("Catchment Name,Pigs\r\nAbbey River,248\r\n".encode("utf-8-sig"), "file.csv", None, ("Catchment Name", "Pigs"))
    assert [r.cells for r in rows] == [{"Catchment Name": "Abbey River", "Pigs": "248"}]
    assert "file.ods isn't a kind of file that can be read here" in problems_with(lambda: read_sheet(b"x", "file.ods", None, ("Pigs",)))
    assert "This isn't an Excel workbook (.xlsx)" in problems_with(lambda: read_sheet(b"not excel", "file.xlsx", None, ("Pigs",)))


# --- APHA's livestock data ---------------------------------------------------------

def test_apha_livestock_keeps_each_kinds_number_and_density(database):
    result = run(database, apha_file(ABBEY_ROW, BADGWORTHY_ROW, ("Somewhere Else",) + ABBEY_ROW[1:]))
    assert list(result.tables) == ["livestock"]  # its ratings and the Livestock tile are worked out when publishing
    livestock = {(r.values["catchment_id"], r.values["livestock"]): r for r in result.tables["livestock"]}
    assert len(livestock) == 10  # five kinds in each of the two catchments
    beef = livestock[ABBEY, "Beef cattle"]
    assert beef.line == 2  # the row in the file it's from
    assert beef.values == {"catchment_id": ABBEY, "livestock": "Beef cattle", "number": 635, "number_note": None,
                           "density": pytest.approx(37.370168369051974)}
    # Blank: 0, as the original showed.
    assert livestock[BADGWORTHY, "Poultry"].values == {"catchment_id": BADGWORTHY, "livestock": "Poultry", "number": 0,
                                                       "number_note": None, "density": 0.0}
    assert result.rows_read == 3
    assert result.notes == [
        "1 row isn't for a catchment in the Catchments table, so it is left out: Somewhere Else.",
        "The file has no row for 1 catchment in the Catchments table: Bray (Mole to Hole Water).",
    ]


def test_apha_keeps_a_range_instead_of_a_number(database):
    row = list(ABBEY_ROW)
    row[APHA_HEADINGS.index("Dairy \nPopulation")] = "Less than 5"
    result = run(database, apha_file(tuple(row)))
    dairy = next(r.values for r in result.tables["livestock"] if r.values["livestock"] == "Dairy cattle")
    assert (dairy["number"], dairy["number_note"], dairy["density"]) == (None, "Less than 5", pytest.approx(73.26907026688143))


def test_apha_problems_are_listed(database):
    bad = list(ABBEY_ROW)
    bad[APHA_HEADINGS.index("Pig Density Per SqKm")] = "lots"
    problems = problems_with(lambda: run(database, apha_file(tuple(bad), ABBEY_ROW)))
    assert "Rows 2 and 3 are both for Abbey River. Each can only appear once." in problems
    data = apha_file(tuple(bad))
    assert "Row 2, Pig Density Per SqKm: 'lots' isn't a number." in problems_with(lambda: run(database, data))
    assert "Row 1 is missing" in problems_with(lambda: run(database, workbook(("Sheet", [("Catchment Name", "Pigs")]))))


# --- Waterbody Lookup -------------------------------------------------------------

def test_waterbody_lookup_keeps_what_only_it_has(database):
    result = run(database, LOOKUP_FILE.read_bytes(), "Waterbody Lookup.xls", source=LOOKUP)
    assert list(result.tables) == ["waterbody_figures"]  # one table, a row per waterbody
    lookup = {r.values["catchment_id"]: r.values for r in result.tables["waterbody_figures"]}
    assert lookup[ABBEY] == {
        "catchment_id": ABBEY, "ecological_class_year": 2025, "ecological_class": "Moderate", "river_system": "Coastal",
        "number_of_farms": 24, "public_sewerage_properties": 526, "private_sewerage_properties": 610, "main_pressure": "Mix",
    }  # not its ranking, area, river length or rivers: they're worked out, or from the EA
    assert {i: row["number_of_farms"] for i, row in lookup.items()} == {ABBEY: 24, BADGWORTHY: 2, BRAY: None}  # Bray's is blank
    # Matched by ID: the waterbody that isn't one of ours is left out.
    assert result.notes == ["1 row isn't for a catchment in the Catchments table, so it is left out: GB000000000000."]


def test_waterbody_lookup_lists_text_in_its_figures_and_refuses_an_unknown_class():
    def row(line, **cells):
        return inputs.common.SourceRow(line, cells, catchment_id=f"GB{line}")

    problems, notes = [], []
    tables = waterbody_lookup.work_out([
        row(2, **{"FARMS": "N/A", "ecological_class": " moderate "}),
        row(3, **{"ecological_class": "Moderat"}),
    ], problems, notes)
    assert notes == ["Row 2, FARMS: 'N/A' isn't a number, so it's left empty."]
    two, three = (r.values for r in tables["waterbody_figures"])
    assert two["number_of_farms"] is None  # left empty
    assert (two["ecological_class_year"], two["ecological_class"]) == (2025, "Moderate")  # written as the EA does
    assert problems == ["Row 3, ecological_class: 'Moderat' isn't one of High, Good, Moderate, Poor or Bad."]


# --- The EA's latest classification -------------------------------------------------

# Some of the columns of the EA's file for all of England (WFD_River_Canal_and_SWT_Water_Bodies_Cycle_4_
# Classification_2025.xlsx), with Abbey River's real row.
LATEST_HEADINGS = ("WATER_BODY_ID", "WATER_BODY_NAME", "CLASSIFICATION_YEAR", "ECOLOGICAL_CLASS", "FISH_CLASS",
                   "INVERTEBRATES_CLASS")


def latest_file(*rows, sheet="WFD 2025 Classifications") -> bytes:
    return workbook((sheet, [LATEST_HEADINGS, *rows]))


def test_the_eas_latest_classification_keeps_its_year_and_invertebrates_class(database):
    result = run(database, latest_file(
        (ABBEY, "Abbey River", 2025, "Moderate", None, "Good"),
        (BADGWORTHY, "Badgworthy Water", 2025, "Good", "High", None),  # the EA has no invertebrates class
        ("GB104028047150", "King's Brook Catchment (trib of Soar)", 2025, "Moderate", None, "Good"),
    ), "WFD_River_Canal_and_SWT_Water_Bodies_Cycle_4_Classification_2025.xlsx", source=LATEST)
    assert list(result.tables) == ["ea_latest_classes"]
    assert {r.values["catchment_id"]: r.values for r in result.tables["ea_latest_classes"]} == {
        ABBEY: {"catchment_id": ABBEY, "year": 2025, "invertebrates_class": "Good"},  # not its other classes
        BADGWORTHY: {"catchment_id": BADGWORTHY, "year": 2025, "invertebrates_class": None},
    }
    assert result.notes == [  # it's for all of England
        "1 row isn't for a catchment in the Catchments table, so it is left out: GB104028047150.",
        "The file has no row for 1 catchment in the Catchments table: Bray (Mole to Hole Water).",
    ]


def test_the_eas_latest_classification_refuses_an_unknown_class_or_year(database):
    data = latest_file((ABBEY, "Abbey River", 2025, "Moderate", None, "Goood"),
                       (BRAY, "Bray (Mole to Hole Water)", "twenty", "Good", None, "High"), sheet="Sheet1")
    problems = problems_with(lambda: run(database, data, "Cycle 4.xlsx", source=LATEST))  # a sheet by another name
    assert "Row 2, INVERTEBRATES_CLASS: 'Goood' isn't one of High, Good, Moderate, Poor or Bad." in problems
    assert "Row 3, CLASSIFICATION_YEAR: 'twenty' isn't a year." in problems


# --- ESME ---------------------------------------------------------------------------

ESME_HEADINGS = "FID,WB_CAT,MNCAT_NAME,WB_ID,WB_NAME,aa,aa_r1,aa_r2,iv,iv_r17,wf,wf_r24,ws,ws_r27,wq,wq_r10"


def esme_file(*rows: str) -> bytes:
    return ("\r\n".join([ESME_HEADINGS, *rows]) + "\r\n").encode("utf-8-sig")  # as ESME exports it


def test_esme_keeps_five_indicators(database):
    data = esme_file(
        f"2715,River,North Devon,{ABBEY},Abbey River,Category,3,x,Category,One species,Category,2,Category,5,Category,Shaded",
        f"2716,River,North Devon,{BADGWORTHY},Badgworthy Water,Category,1,x,Category,No,Category,3,Category,4,Category,",
        "2717,River,Elsewhere,GB000000000000,Not ours,Category,5,x,Category,No,Category,5,Category,5,Category,Shaded",
    )
    result = run(database, data, "ESME_River_water_bodies_Phase_4_-8564305916099105313.csv", source=ESME)
    rows = {r.values["catchment_id"]: r.values for r in result.tables["esme_indicators"]}
    assert rows[ABBEY] == {
        "catchment_id": ABBEY, "habitat_quality": 3, "runoff_and_infiltration": 2, "abstraction_sustainability": 5,
        "invasive_species_found": "One species", "river_shade": "Shaded",
    }  # the tiles' levels are worked out when publishing, from Rating Values
    assert rows[BADGWORTHY]["river_shade"] is None  # blank
    assert result.notes == [
        "1 row isn't for a catchment in the Catchments table, so it is left out: GB000000000000.",
        "The file has no row for 1 catchment in the Catchments table: Bray (Mole to Hole Water).",
    ]
    bad = esme_file(f"1,River,North Devon,{ABBEY},Abbey River,Category,high,x,Category,No,Category,2,Category,5,Category,Shaded")
    assert "Row 2, aa_r1: 'high' isn't a score from 1 to 5." in problems_with(lambda: run(database, bad, "esme.csv", source=ESME))


# --- Natural England habitats -------------------------------------------------------

def habitat_file(*rows: tuple) -> bytes:
    lines = ["water_body_name,Simplified_Habitat_Type,FREQUENCY,SUM_SHAPE_Area"] + [",".join(map(str, row)) for row in rows]
    return ("\r\n".join(lines) + "\r\n").encode("utf-8-sig")


def test_habitat_keeps_each_area_as_it_came(database):
    data = habitat_file(
        ("Abbey River", "Farmland", 1, "10824429.229850200936198"),  # Abbey River's rows in the real file
        ("Abbey River", "Urban", 1, "682494.707142735947855"),
        ("Badgworthy Water", "Bog", 1, ""),
    )
    result = run(database, data, "Nat Eng Simplified Habitat.csv", source=HABITAT)
    rows = {(r.values["catchment_id"], r.values["habitat"]): r.values["area_m2"] for r in result.tables["habitat_land_use"]}
    assert rows == {(ABBEY, "Farmland"): 10824429.229850200936198, (ABBEY, "Urban"): 682494.707142735947855,
                    (BADGWORTHY, "Bog"): 0.0}  # in m²; the shares and coverage are worked out when publishing


def test_a_habitat_can_only_appear_once_for_a_waterbody(database):
    data = habitat_file(("Badgworthy Water", "Woodland", 1, "1000000"), ("Badgworthy Water", "woodland", 2, "1000000"))
    assert "Rows 2 and 3 are both for woodland in Badgworthy Water. Each habitat can only appear once for a waterbody." in \
        problems_with(lambda: run(database, data, "Nat Eng Simplified Habitat.csv", source=HABITAT))


# --- SAGIS phosphate (two sheets) -------------------------------------------------

SAGIS_HEADINGS = ("Management catchment", "Waterbody ID", "Waterbody name", "Source", "% contribution at end of AMP7 (2025)",
                  "% contribution at end of AMP8 (2030)", "Change")


def sagis_file(breakdown, split, split_name="Phosphate Point vs Diffuse"):
    return workbook((split_name, [SAGIS_HEADINGS, *split]),  # in the original's order
                    ("Phosphate Source breakdown", [SAGIS_HEADINGS + (None, None), *breakdown]))


def test_sagis_fills_both_tables_from_their_sheets(database):
    data = sagis_file(
        breakdown=[("North Devon", ABBEY, "Abbey River", "STW (SWW)", 35.877, 30.5, -5.377, None, None),
                   ("North Devon", ABBEY, "Abbey River", "Livestock", 44.194, 44.194, 0, None, None),
                   ("North Devon", BADGWORTHY, "Badgworthy Water", "Arable", 0, None, None, None, None)],
        split=[("North Devon", ABBEY, "Abbey River", "Diffuse", 64.008, 64.008, 0),
               ("North Devon", ABBEY, "Abbey River", "Continuous", 35.992, 35.992, 0)],
    )
    result = run(database, data, "SAGIS Phosphate source.xlsx", source=SAGIS)
    sources = {(r.values["catchment_id"], r.values["source"], r.values["year"]): r.values["percent"] for r in result.tables["phosphate_sources"]}
    assert sources == {
        (ABBEY, "STW (SWW)", 2025): 35.877, (ABBEY, "STW (SWW)", 2030): 30.5,
        (ABBEY, "Livestock", 2025): 44.194, (ABBEY, "Livestock", 2030): 44.194,
        (BADGWORTHY, "Arable", 2025): 0,  # 2030 is blank: no row
    }
    split = {(r.values["source"], r.values["year"]): r.values["percent"] for r in result.tables["phosphate_point_diffuse"]}
    assert split == {("Diffuse", 2025): 64.008, ("Diffuse", 2030): 64.008, ("Continuous", 2025): 35.992, ("Continuous", 2030): 35.992}
    assert result.rows_read == 5  # both sheets


def test_sagis_needs_both_sheets_by_name(database):
    data = sagis_file(breakdown=[], split=[], split_name="Point and diffuse")
    assert "The workbook has no sheet called Phosphate Point vs Diffuse. Its sheets are: Point and diffuse, Phosphate Source breakdown." \
        in problems_with(lambda: run(database, data, "sagis.xlsx", source=SAGIS))
    twice = sagis_file(breakdown=[], split=[("North Devon", ABBEY, "Abbey River", "Diffuse", 1, "lots", 0),
                                          ("North Devon", ABBEY, "Abbey River", "diffuse", 2, 2, 0)])
    problems = problems_with(lambda: run(database, twice, "sagis.xlsx", source=SAGIS))
    assert "Phosphate Point vs Diffuse, row 2, % contribution at end of AMP8 (2030): 'lots' isn't a number." in problems
    assert "Phosphate Point vs Diffuse: rows 2 and 3 are both for diffuse in the same waterbody." in problems


def test_several_sheets_are_read_from_one_opening_of_the_file():
    data = workbook(("A", [("WBID", "x"), ("GB1", 1)]), ("B", [("WBID", "y"), ("GB2", 2)]))
    a, b = read_sheets(data, "file.xlsx", [("A", ("WBID", "x")), ("B", ("WBID", "y"))], by_name=True)
    assert [(r.sheet, r.where, r.cells) for r in a + b] == [("A", "A, row 2", {"WBID": "GB1", "x": 1}), ("B", "B, row 2", {"WBID": "GB2", "y": 2})]
    assert "The sheet B's row 1 is missing this column: z." in problems_with(
        lambda: read_sheets(data, "file.xlsx", [("A", ("WBID",)), ("B", ("WBID", "z"))], by_name=True))


# --- Water UK's storm overflow plans ------------------------------------------------

PLAN_HEADINGS = ("Unique ID", "Water company", "EA site name", "Management Catchment", "Water Body", "Spill improvements planned?",
                 "Rainfall Improvement Target Delivery Year", "Improvements List",
                 "Predicted average annual spill frequency following scheme implementation where applicable",
                 # the three Priority Flags, with their headings as Water UK writes them (line breaks and all)
                 "Does this discharge into or near a bathing water? (<1 km upstream in hydraulic continuity of coastal,\n"
                 "5km upstream of inland)",
                 "Does this discharge into or near a shellfish water? (<1 km upstream in hydraulic continuity)",
                 "Is this an ecological high priority site? (as defined in Annex 1 of the Storm Overflows Discharge "
                 "Reduction Plan)")


def test_water_company_plans_keep_a_row_per_overflow(database):
    data = workbook(("Water Company Asset Plans", [
        PLAN_HEADINGS,
        ("SWW0562", "South West Water", "OKEHAMPTON STW", "North Devon", "Abbey River", 2035, "Y", "Increased pass forward flow", 6,
         "N", "Y", "N"),
        ("SWW0563", "South West Water", "OKEHAMPTON STW", "North Devon", "Abbey River", 2035, "Y", "Storage", 10, "N", "N", "Unknown"),
        ("SWW0001", "South West Water", "HIGH BICKINGTON STW", "North Devon", "Abbey River", "Y", 2030, "Storage", None,  # the right way round
         None, None, None),
        ("SWW0002", "South West Water", "HARTLAND STW", "North Devon", "Not part of a river WB catchment", 2035, "Y", "Storage", 10,
         "Y", "N", "N"),
        ("ANH0001", "Anglian Water", "SOMEWHERE STW", "Welland", "Tove (US Greens Norton)", 2040, None, "Storage", 10, "N", "N", "N"),
        ("TW0001", "Thames Water", "ELSEWHERE STW", "Kennet", "Abbey River", 2040, None, "Storage", 10, "Y", "Y", "Y"),  # another Abbey River
        (None, "South West Water", "NOWHERE STW", "North Devon", None, 2035, "Y", "Storage", 10, "N", "N", "N"),  # no waterbody
    ]))
    with database.begin() as conn:
        conn.execute(sa.text("UPDATE catchments SET management_catchment = 'North Devon'"))
    result = run(database, data, "National Plan Data - updated.xlsx", source=PLANS)
    rows = {r.values["unique_id"]: r.values for r in result.tables["sewerage_improvements"]}
    assert rows["SWW0562"] == {"catchment_id": ABBEY, "unique_id": "SWW0562", "site_name": "OKEHAMPTON STW",
                               "improvements": "Increased pass forward flow", "completion_year": 2035,
                               "predicted_spills_per_year": 6,  # named with its ID on the dashboard (test_publish.py)
                               "bathing_water": "N", "shellfish_water": "Y", "ecological_priority": "N"}  # the flags, as they are
    assert rows["SWW0563"]["ecological_priority"] == "Unknown" and rows["SWW0001"]["bathing_water"] is None
    assert rows["SWW0563"]["predicted_spills_per_year"] == 10  # its own row, not added to the other
    assert rows["SWW0001"]["completion_year"] == 2030  # the year under its own heading
    assert set(rows) == {"SWW0562", "SWW0563", "SWW0001"}
    assert result.notes[:3] == [
        "1 row has no Water Body, so it is left out.",
        "2 rows aren't for a catchment in the Catchments table, so they are left out: "
        "Not part of a river WB catchment, Tove (US Greens Norton).",
        "1 row has the name of a catchment in the Catchments table but is in another Management Catchment, so it is "
        "left out: Abbey River (Kennet).",
    ]


def test_each_overflow_needs_its_own_id(database):
    data = workbook(("Water Company Asset Plans", [
        PLAN_HEADINGS,
        ("SWW0562", "South West Water", "OKEHAMPTON STW", "North Devon", "Abbey River", 2035, "Y", "Storage", 6, "N", "N", "N"),
        ("SWW0562", "South West Water", "OKEHAMPTON STW", "North Devon", "Abbey River", 2035, "Y", "Storage", 6, "N", "N", "N"),
        (None, "South West Water", "OKEHAMPTON STW", "North Devon", "Abbey River", 2035, "Y", "Storage", 6, "N", "N", "N"),
    ]))
    problems = problems_with(lambda: run(database, data, "National Plan Data - updated.xlsx", source=PLANS))
    assert "Rows 2 and 3 are both SWW0562." in problems and "Row 4: has no Unique ID." in problems


# --- SWW's treatment works and phosphate permits ------------------------------------

PERMITS = inputs.INPUTS["sww_permits"]
PERMIT_HEADINGS = ("WWTW NUMBER", "WWTW DESCRIPTION", "Existing in 2025", "AMP7 limit", "AMP8", "AMP8 limit", "AMP9",
                   "AMP9 limit", "Waterbody ID", "Waterbody Name")


def permits_file(*rows) -> bytes:
    """SWW's workbook: its permits sheet (with real rows), and one of its other sheets, which isn't read."""
    return workbook(("SWW overflows AMP8", [("Catchment", "Site Name")]), ("SWW Phosphate Limits", [PERMIT_HEADINGS, *rows]))


def test_sww_permits_keep_a_row_per_treatment_works(database):
    result = run(database, permits_file(
        (53938, "HARTLAND_STW_HARTLAND", "Yes", 0.7, "Committed", 0.25, None, None, ABBEY, "Abbey River"),
        (52999, "SOMEWHERE ELSE_STW_ABBEY", None, None, None, None, "Under consideration", 0.5, ABBEY, "Abbey River"),
        (52617, "ALSWEAR NO 1 S T_STW_ALSWEAR", None, None, None, None, None, None, "GB108050014120", "Crooked Oak"),
        (52621, "ASHFORD MEADOWSIDE_STW_ASHFORD", None, None, None, None, None, None, None, "Coastal Catchment"),
        (54261, "BRATTON FLEMING S T_STW_BRATTON FLEMING", None, None, None, None, None, None, None, None),
    ), "V2 with Waterbody info North Devon Biosphere - Nutrient and Storm Overflows - with permit levels.xlsx",
        source=PERMITS)
    assert list(result.tables) == ["treatment_works"]
    rows = {r.values["works_number"]: r.values for r in result.tables["treatment_works"]}
    assert rows == {
        53938: {"catchment_id": ABBEY, "works_number": 53938, "works_name": "HARTLAND_STW_HARTLAND", "existing_in_2025": "Yes",
                "amp7_limit": 0.7, "amp8_status": "Committed", "amp8_limit": 0.25, "amp9_status": None, "amp9_limit": None},
        52999: {"catchment_id": ABBEY, "works_number": 52999, "works_name": "SOMEWHERE ELSE_STW_ABBEY", "existing_in_2025": None,
                "amp7_limit": None, "amp8_status": None, "amp8_limit": None, "amp9_status": "Under consideration", "amp9_limit": 0.5},
    }  # two works in one waterbody; the limit shown is picked when publishing (test_publish.py)
    assert result.notes[:2] == [
        "2 rows have no Waterbody ID, so they are left out.",  # e.g. those marked Coastal Catchment
        "1 row isn't for a catchment in the Catchments table, so it is left out: GB108050014120.",
    ]


def test_sww_permits_refuse_a_works_twice_or_a_limit_that_isnt_a_number(database):
    problems = problems_with(lambda: run(database, permits_file(
        (53938, "HARTLAND_STW_HARTLAND", "Yes", "0.7 mg/l", None, None, None, None, ABBEY, "Abbey River"),
        (53938, "HARTLAND_STW_HARTLAND", "Yes", 0.7, None, None, None, None, ABBEY, "Abbey River"),
        (None, "NO NUMBER_STW", None, None, None, None, None, None, ABBEY, "Abbey River"),
    ), "permits.xlsx", source=PERMITS))
    assert "Row 2, AMP7 limit: '0.7 mg/l' isn't a number." in problems
    assert "Rows 2 and 3 are both works number 53938." in problems
    assert "Row 4: has no WWTW NUMBER." in problems


# --- The EA's inspections of farms, by operational catchment -------------------------

INSPECTIONS = inputs.INPUTS["ea_inspections"]


def inspections_file(figures, actions) -> bytes:
    """The EA's workbook: its note, then the two sheets the Power BI read, with real rows."""
    return workbook(("Notes", [("Environment Agency regulatory enforcement data (data from Oct 2020 to Aug 2026)",)]),
                    ("EA Inspection KPIs", [("Operational Catchment", "Metric", "Value"), *figures]),
                    ("EA Inspection Actions", [("Operational Catchment", "Action", "Value"), *actions]))


def operational_catchments(database) -> tuple[int, int]:
    """Abbey River in Torridge and Badgworthy Water in Taw and North Devon Streams, both in North Devon, and
    Badgworthy Water in Exmoor as well; Bray in an operational catchment that's in no location. Returns the two
    locations' IDs."""
    with database.begin() as conn:
        for catchment_id, area in [(ABBEY, "Torridge"), (BADGWORTHY, "Taw and North Devon Streams"), (BRAY, "Exe")]:
            conn.execute(sa.text("UPDATE catchments SET operational_catchment = :area WHERE id = :id"), {"area": area, "id": catchment_id})
        insert = sa.text("INSERT INTO locations (name, catchment_ids) VALUES (:name, :ids) RETURNING id")
        return (conn.scalar(insert, {"name": "North Devon", "ids": [ABBEY, BADGWORTHY]}),
                conn.scalar(insert, {"name": "Exmoor", "ids": [BADGWORTHY]}))


def test_ea_inspections_keep_each_figure_for_its_operational_catchment(database):
    north_devon, exmoor = operational_catchments(database)
    result = run(database, inspections_file([
        ("Torridge", "Total EA inspections (2020 to 2026)", 325),
        ("TORRIDGE", "Overall non-compliance rate", 0.7),  # names are matched ignoring case
        ("Taw and North Devon Streams", "Total number of farms", 2552),
        ("Hartland and Clovelly Streams", "Total number of farms", 62),  # not in the Catchments table
        ("Exe", "Total number of farms", 10),  # no waterbody in a location
        (None, "Total number of farms", 1),
        ("Torridge", "Number of enforcement actions", None),  # blank: no figure
    ], [
        ("Torridge", "Total", 581),
        ("Torridge", "Slurry stores", 163),
        ("Taw and North Devon Streams", "Silage clamps", 81),
    ]), "EA Regulatory Enforcement.xlsx", source=INSPECTIONS)
    assert list(result.tables) == ["ea_inspection_figures", "ea_inspection_actions"]
    figures = [r.values for r in result.tables["ea_inspection_figures"]]
    assert figures == [
        {"location_id": north_devon, "operational_catchment": "Torridge", "metric": "Total EA inspections (2020 to 2026)", "value": 325},
        {"location_id": north_devon, "operational_catchment": "Torridge", "metric": "Overall non-compliance rate", "value": 0.7},
        # Taw and North Devon Streams has waterbodies in both locations, so its rows are in each
        {"location_id": north_devon, "operational_catchment": "Taw and North Devon Streams", "metric": "Total number of farms", "value": 2552},
        {"location_id": exmoor, "operational_catchment": "Taw and North Devon Streams", "metric": "Total number of farms", "value": 2552},
        {"location_id": north_devon, "operational_catchment": "Torridge", "metric": "Number of enforcement actions", "value": None},
    ]
    actions = {(r.values["location_id"], r.values["operational_catchment"], r.values["action"]): r.values["value"]
               for r in result.tables["ea_inspection_actions"]}
    assert actions == {(north_devon, "Torridge", "Total"): 581, (north_devon, "Torridge", "Slurry stores"): 163,
                       (north_devon, "Taw and North Devon Streams", "Silage clamps"): 81,
                       (exmoor, "Taw and North Devon Streams", "Silage clamps"): 81}
    assert result.notes == [
        "1 row has no Operational Catchment, so it is left out.",
        "Rows for 1 operational catchment that isn't in the Catchments table are left out: Hartland and Clovelly Streams.",
        "Rows for 1 operational catchment with no waterbody in a location are left out: Exe.",
    ]
    # What goes where, on the admin page, follows one operational catchment in one location.
    with database.connect() as conn:
        example = examples.for_input(conn, SCHEMA, INSPECTIONS, result)
    assert example["ea_inspection_figures"]["waterbody"] == "Torridge"
    assert example["ea_inspection_figures"]["in"]["columns"] == ["Operational Catchment", "Metric", "Value"]
    assert example["ea_inspection_actions"]["in"]["rows"][:2] == [["Torridge", "Total", 581], ["Torridge", "Slurry stores", 163]]
    first = example["ea_inspection_figures"]["steps"][INSPECTIONS.match_step.text]
    assert first == {"in": [["Operational Catchment", "Torridge", False]],
                     "out": [["location_id", north_devon], ["operational_catchment", "Torridge"]]}


def test_ea_inspections_refuse_a_figure_twice_or_text_for_a_number(database):
    operational_catchments(database)
    problems = problems_with(lambda: run(database, inspections_file([
        ("Torridge", "Total number of farms", 1649),
        ("Torridge", "total number of farms", 1650),
        ("Torridge", None, 3),
        ("Torridge", "Overall non-compliance rate", "70%"),
    ], [
        ("Torridge", "Slurry stores", 16.5),
        ("Torridge", "Silage clamps", "some"),
    ]), "EA Regulatory Enforcement.xlsx", source=INSPECTIONS))
    assert "EA Inspection KPIs: rows 2 and 3 are both total number of farms for Torridge." in problems
    assert "EA Inspection KPIs, row 4: Metric is empty." in problems
    assert "EA Inspection KPIs, row 5, Value: '70%' isn't a number." in problems
    assert "EA Inspection Actions, row 2, Value: 16.5 isn't a whole number." in problems
    assert "EA Inspection Actions, row 3, Value: 'some' isn't a number." in problems


# --- The EA's classification facts --------------------------------------------------

FACT_HEADINGS = ("WATERBODY_ID", "WATERBODY_NAME", "CAL_YEAR", "CLASS_ITEM_NAME", "SET_TYPE_NAME", "FACT_NAME", "FACT_CODE",
                 "FACTVALUE", "SITE_ID", "FACT_SET_UID")


def fact(wbid, year, item, fact_name, value, code="CODE", set_type="Site", site=1, fact_set=1):
    return (wbid, "", year, item, set_type, fact_name, code, value, site, fact_set)


def facts_file(*rows) -> bytes:
    return workbook(("WFD Class Boundaries Ref", [("x",)]), ("Classification Data", [FACT_HEADINGS, *rows]))


def test_classification_facts_keep_those_a_measure_uses(database):
    data = facts_file(
        fact(ABBEY, 2025, "Fish", "EQR", "0.5054", site=101), fact(ABBEY, 2025, "FISH", "eqr", "0.4556", site=102),
        fact(ABBEY, 2016, "Fish", "EQR", "n/a"),  # not a number: left out
        fact(ABBEY, 2022, "Invertebrates", "NTAXA EQR", "0.7", code="NTAXA_EQR"),
        fact(ABBEY, 2022, "Invertebrates", "NTAXA EQR", "0.1", code="NTAXA_EQR", set_type="Water body", fact_set=2),
        fact(ABBEY, 2022, "Phosphate", "Phosphate", "0.05", site=7.0),  # a site ID read as a number
        fact(ABBEY, 2022, "Phosphate", "Good/Moderate Boundary - mg/l", "0.047", code="GM", site=7.0),  # for its thresholds
        fact(ABBEY, 2022, "Phosphate", "Arsenic", "0.3"),  # no measure uses it
        fact(ABBEY, 2022, "Phosphate", "Phosphate", "0.05", site=7.0),  # twice in the file: both kept
    )
    result = run(database, data, "North Devon WB Classification Facts Data.xlsx", source=FACTS)
    kept = {(r.values["class_item"], r.values["year"], r.values["site_id"], r.values["fact_set"], r.values["fact_code"],
             r.values["copy"]): (r.values["fact_name"], r.values["set_type"], r.values["value"]) for r in result.tables["ea_facts"]}
    assert kept == {
        ("Fish", 2025, "101", 1, "CODE", 1): ("EQR", "Site", 0.5054),
        ("FISH", 2025, "102", 1, "CODE", 1): ("eqr", "Site", 0.4556),  # the case doesn't matter
        ("Invertebrates", 2022, "1", 1, "NTAXA_EQR", 1): ("NTAXA EQR", "Site", 0.7),  # (not the waterbody's: no measure uses it)
        ("Phosphate", 2022, "7", 1, "CODE", 1): ("Phosphate", "Site", 0.05),
        ("Phosphate", 2022, "7", 1, "GM", 1): ("Good/Moderate Boundary - mg/l", "Site", 0.047),
        ("Phosphate", 2022, "7", 1, "CODE", 2): ("Phosphate", "Site", 0.05),
    }
    assert result.notes[1:] == [  # after the one about the catchments with no rows
        "1 of the facts a measure uses aren't numbers (e.g. blank), so they're left out, as they were on the original.",
        "1 of the facts are in the file twice (differing only in their explanation). Both are kept, as both counted on "
        "the original.",
    ]


def test_classification_facts_need_the_ea_measures(database):
    with database.begin() as conn:
        conn.execute(sa.text("DELETE FROM ea_measures"))
    data = facts_file(fact(ABBEY, 2025, "Fish", "EQR", "0.5"))
    assert "EA Measures is empty" in problems_with(
        lambda: run(database, data, "North Devon WB Classification Facts Data.xlsx", source=FACTS))


def test_classification_facts_list_a_year_that_isnt_one(database):
    data = facts_file(fact(ABBEY, "2022", "Fish", "EQR", "0.5"), fact(ABBEY, "twenty", "Fish", "EQR", "0.5"))
    assert "Row 3: CAL_YEAR 'twenty' isn't a year." in problems_with(
        lambda: run(database, data, "North Devon WB Classification Facts Data.xlsx", source=FACTS))


def test_inputs_and_schema_yaml_agree():
    assert inputs.check(SCHEMA) == []
    assert set(SCHEMA.input_tables.values()) == set(inputs.INPUTS)  # every input is used
    for source in inputs.INPUTS.values():
        assert source.tables and set(source.tables) <= set(SCHEMA.metadata.tables)


def test_every_column_says_how_its_worked_out():
    for source in inputs.INPUTS.values():
        headings = set(source.headings) | {h for more in source.more_sheets.values() for h in more}
        titles = {SCHEMA.metadata.tables[t].info["title"] for t in source.tables}
        for table in source.tables:
            columns = [c.name for c in SCHEMA.metadata.tables[table].columns]
            steps = source.table_steps(table)
            assert {c for step in steps for c in step.columns} == set(columns), table  # each column, and only those
            for step in steps:
                assert step.text.endswith(".") and step.power_bi, (table, step.columns)
                # Each input is one of the file's columns, a column worked out before, or another of its tables.
                for name in step.inputs:
                    assert name in headings or name in columns or name in titles, (table, step.columns, name)
            assert source.file_columns(table), table
