"""A small first Catchment data workbook (ONE-WORKBOOK-PLAN.md, step 3), to test its formulas.

The database is filled as the old way left it: each input's file uploaded on its own and approved, and its
tables as the old Python (catalyst.importers.inputs, taken out 3 December 2026) worked them out, kept in
fixtures/workbook/worked-out-in-python.json. The files are cut-down copies of the real ones, with what's
awkward in them: blanks, "Less than 5", text where a number goes, a value the original's formulas don't
know, a waterbody that isn't ours, two overflows at one site, and a waterbody name that's ours but in
another management catchment. The workbook is then made from the same files
(catalyst.importers.workbook.first), and Excel worked it out and saved it as fixtures/workbook/first.xlsx.
Its green sheets must say exactly what Python worked out.

To make it again (Excel only runs on Windows, so the second step runs outside Docker):

    docker compose run --rm -v "$PWD/backend/tests/fixtures/workbook:/out" --entrypoint python test \\
        -m tests.workbook_first make /out/first-new.xlsx
    backend/catalyst/importers/workbook/excel/check backend/tests/fixtures/workbook/first-new.xlsx \\
        backend/tests/fixtures/workbook/first.xlsx

fixtures/workbook/downloaded.xlsx is first.xlsx approved (as upload 7) and downloaded again, then saved in
Excel: the round trip. Make it again after first.xlsx, the same way, with `download` for `make`.

fixtures/workbook/ea.xlsx is the first EA classification facts workbook (step 6), from EA_FILE: make it again
the same way, with `make-ea` for `make`.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import uuid
from collections.abc import Iterator
from pathlib import Path

import sqlalchemy as sa
from openpyxl import Workbook

from catalyst.db import load_schema
from catalyst.db.sync import apply_changes
from catalyst.importers.workbook import download, first
from catalyst.importers.workbook.layout import CATCHMENT_DATA_BOOK, EA_FACTS_BOOK

SCHEMA = load_schema()
FIXTURES = Path(__file__).with_name("fixtures")
WORKED_OUT = json.loads((FIXTURES / "workbook" / "worked-out-in-python.json").read_text(encoding="utf-8"))

# --- The source files, cut down -------------------------------------------------------------

# A cut-down Waterbody Lookup.xls (an older Excel file, as the original is): Abbey River and Badgworthy
# Water's rows from the real one, Bray with no farms figure, and a waterbody that isn't one of ours.
LOOKUP_FILE = FIXTURES / "waterbody-lookup.xls"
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
ESME_HEADINGS = "FID,WB_CAT,MNCAT_NAME,WB_ID,WB_NAME,aa,aa_r1,aa_r2,iv,iv_r17,wf,wf_r24,ws,ws_r27,wq,wq_r10"
SAGIS_HEADINGS = ("Management catchment", "Waterbody ID", "Waterbody name", "Source", "% contribution at end of AMP7 (2025)",
                  "% contribution at end of AMP8 (2030)", "Change")
PLAN_HEADINGS = ("Unique ID", "Water company", "EA site name", "Management Catchment", "Water Body", "Spill improvements planned?",
                 "Rainfall Improvement Target Delivery Year", "Improvements List",
                 "Predicted average annual spill frequency following scheme implementation where applicable")
FACT_HEADINGS = ("WATERBODY_ID", "WATERBODY_NAME", "CAL_YEAR", "CLASS_ITEM_NAME", "SET_TYPE_NAME", "FACT_NAME", "FACT_CODE", "FACTVALUE")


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


def esme_file(*rows: str) -> bytes:
    return ("\r\n".join([ESME_HEADINGS, *rows]) + "\r\n").encode("utf-8-sig")  # as ESME exports it


def habitat_file(*rows: tuple) -> bytes:
    lines = ["water_body_name,Simplified_Habitat_Type,FREQUENCY,SUM_SHAPE_Area"] + [",".join(map(str, row)) for row in rows]
    return ("\r\n".join(lines) + "\r\n").encode("utf-8-sig")


def sagis_file(breakdown, split, split_name="Phosphate Point vs Diffuse"):
    return workbook((split_name, [SAGIS_HEADINGS, *split]),  # in the original's order
                    ("Phosphate Source breakdown", [SAGIS_HEADINGS + (None, None), *breakdown]))


def fact(wbid, year, item, fact_name, value, code=None, set_type="Site"):
    return (wbid, "", year, item, set_type, fact_name, code, value)


CATCHMENTS = [(ABBEY, "Abbey River"), (BADGWORTHY, "Badgworthy Water"), (BRAY, "Bray (Mole to Hole Water)")]

FILES = {  # each input's file: its name, and what's in it
    "waterbody_lookup": ("Waterbody Lookup.xls", LOOKUP_FILE.read_bytes()),  # Bray has no farms; one isn't ours
    "apha_livestock": ("APHA Livestock Data Feb 2026.xlsx", apha_file(
        ABBEY_ROW, BADGWORTHY_ROW,  # Badgworthy: blanks, and Less than 5
        ("Somewhere Else", 1.5, 1, 1, 10, 6.6, None, None, None, None, None, None, None, None, None, None, None, None),
    )),
    "esme": ("ESME_River_water_bodies_Phase_4_-8564305916099105313.csv", esme_file(
        f"2715,River,North Devon,{ABBEY},Abbey River,Category,3,x,Category,One species,Category,2,Category,5,Category,Shaded",
        f"2716,River,North Devon,{BADGWORTHY},Badgworthy Water,Category,1,x,Category,No,Category,3,Category,4,Category,No shade",
        # Bray: a score and a category the original's formulas don't know, a blank, and "shaded" in small letters
        f"2718,River,North Devon,{BRAY},Bray,Category,6,x,Category,Species present,Category,,Category,1,Category,shaded",
        "2717,River,Elsewhere,GB000000000000,Not ours,Category,5,x,Category,No,Category,5,Category,5,Category,Shaded",
    )),
    "habitat": ("Nat Eng Simplified Habitat.csv", habitat_file(
        ("Abbey River", "Farmland", 1, "10824429.229850200936198"),
        ("Abbey River", "Not Farmed", 1, "1290257.577390282182023"),
        ("Abbey River", "Urban", 1, "682494.707142735947855"),
        ("Abbey River", "Wetland", 1, "2265831.573840452823788"),
        ("Abbey River", "Woodland", 1, "1918200.278752254391945"),
        ("Badgworthy Water", "Woodland", 1, "5000000"),
        ("Badgworthy Water", "Moorland", 1, "20000000"),  # a habitat with no bands
        ("Not Ours", "Farmland", 1, "1000"),
    )),
    "sagis_phosphate": ("SAGIS Phosphate source.xlsx", sagis_file(
        breakdown=[("North Devon", ABBEY, "Abbey River", "STW (SWW)", 35.877, 30.5, -5.377, None, None),
                   ("North Devon", ABBEY, "Abbey River", "Livestock", 44.194, 44.194, 0, None, None),
                   ("North Devon", BADGWORTHY, "Badgworthy Water", "Arable", 0, None, None, None, None),  # 2030 blank
                   ("North Devon", "GB000000000000", "Not ours", "Arable", 5, 5, 0, None, None)],
        split=[("North Devon", ABBEY, "Abbey River", "Diffuse", 64.008, 64.008, 0),
               ("North Devon", ABBEY, "Abbey River", "Continuous", 35.992, 35.992, 0)],
    )),
    "water_company_plans": ("National Plan Data - updated.xlsx", workbook(("Water Company Asset Plans", [
        PLAN_HEADINGS,
        ("SWW0562", "South West Water", "OKEHAMPTON STW", "North Devon", "Abbey River", 2035, "Y", "Increased pass forward flow", 6),
        ("SWW0563", "South West Water", "OKEHAMPTON STW", "North Devon", "Abbey River", 2035, "Y", "Storage", 10),
        ("SWW0001", "South West Water", "HIGH BICKINGTON STW", "North Devon", "Abbey River", "Y", 2030, "Storage", None),
        ("SWW0002", "South West Water", "HARTLAND STW", "North Devon", "Not part of a river WB catchment", 2035, "Y", "Storage", 10),
        ("ANH0001", "Anglian Water", "SOMEWHERE STW", "Welland", "Tove (US Greens Norton)", 2040, None, "Storage", 10),
        ("TW0001", "Thames Water", "ELSEWHERE STW", "Kennet", "Abbey River", 2040, None, "Storage", 10),  # not ours
        ("SWW0100", "South West Water", "BRAY STW", "North Devon", "Bray (Mole to Hole Water)", 2030, None, None, "Not known"),
    ]))),
}
EA_FILE = ("North Devon WB Classification Facts Data.xlsx", workbook(
    ("WFD Class Boundaries Ref", [("x",)]),
    ("Classification Data", [
        FACT_HEADINGS,
        fact(ABBEY, 2025, "Fish", "EQR", "0.5054"), fact(ABBEY, 2025, "FISH", "eqr", "0.4556"),  # the case doesn't matter
        fact(ABBEY, 2016, "Fish", "EQR", "n/a"),  # not a number: left out
        fact(ABBEY, 2013, "Fish", "EQR", "0.9"),  # not a year the page shows
        fact(ABBEY, 2022, "Invertebrates", "NTAXA EQR", "0.7", code="NTAXA_EQR"),
        fact(ABBEY, 2022, "Invertebrates", "NTAXA EQR", "0.9", code="NTAXA_EQR"),
        fact(ABBEY, 2022, "Invertebrates", "NTAXA EQR", "0.1", code="NTAXA_EQR", set_type="Water body"),  # not a site's
        # Their average is exactly 1.0275: Python made it 1.02749999... and 1.027; Excel rounds it to 1.028.
        fact(ABBEY, 2019, "Invertebrates", "ASPT EQR", "1.008", code="ASPT_EQR"),
        fact(ABBEY, 2019, "Invertebrates", "ASPT EQR", "1.047", code="ASPT_EQR"),
        fact(ABBEY, 2025, "Macrophytes Sub Element", "Mean EQR", "0.15", code="MEAN_EQR_SITE", set_type=None),  # Bad
        fact(ABBEY, 2025, "Phytobenthos Sub Element", "Mean EQR", "0.61", code="MEAN_EQR_SITE"),
        fact(ABBEY, 2019, "Phosphate", "Phosphate", "0.0465"),
        *[fact(ABBEY, 2022, "Phosphate", "Phosphate", v) for v in ("0.08", "0.05", "0.07", "0.06")],  # median 0.065
        *[fact(ABBEY, 2025, "Phosphate", "Phosphate", v) for v in ("0.09", "0.01", "0.05")],  # median 0.05
        fact(ABBEY, 2019, "Phosphate", "Good/Moderate Boundary - mg/l", "0.04"),  # an earlier year's boundary
        fact(ABBEY, 2022, "Phosphate", "Good/Moderate Boundary - mg/l", "0.047"),
        fact(ABBEY, 2022, "Phosphate", "Good/Moderate Boundary - mg/l", "0.048"),  # two in a year: the largest
        fact(ABBEY, 2022, "Phosphate", "High/Good Boundary - mg/l", "0.03"),
        fact(ABBEY, 2022, "Phosphate", "Moderate/Poor Boundary - mg/l", "0.1"),
        fact(ABBEY, 2022, "Phosphate", "Poor/Bad Boundary - mg/l", "0.5"),
        fact(ABBEY, 2025, "Ammonia (Phys-Chem)", "Ammonia (PhysChem)", "0.02"),
        fact(ABBEY, 2025, "Ammonia (Phys-Chem)", "High/Good Boundary - mg/l", "0.3"),  # only one of its four
        fact(ABBEY, 2025, "Dissolved oxygen", "Dissolved Oxygen", "89.685"),
        fact(ABBEY, 2025, "Temperature", "Temperature", "14.5"),
        fact(ABBEY, 2025, "pH Lower", "pH (Lower)", "7.1"), fact(ABBEY, 2025, "pH Upper", "pH (Upper)", "7.9"),
        fact(BADGWORTHY, 2022, "Fish", "EQR", "0.1"),  # no boundaries for anything
        fact(BADGWORTHY, 2022, "Fish", "Fish classification", "High"),  # text, and not a measure
        fact("GB000000000000", 2022, "Fish", "EQR", "0.5"),  # not one of ours
    ]),
))
TYPED_IN = {  # a typed-in table's rows
    "river_status_text": [{"catchment_id": ABBEY, "why_failing": "**Phosphate** from the sewage works.\n\nAnd farms.",
                           "happening_now": "=Not a formula", "hypothesis_confidence": "High"}],
}


def fill(engine: sa.Engine) -> None:
    """Fills an empty database as the old way left it: the catchments, each input's file approved on its own and
    its tables as Python worked them out, and a typed-in table's rows."""
    apply_changes(engine, SCHEMA)
    with engine.begin() as conn:
        for catchment_id, name in CATCHMENTS:
            conn.execute(sa.text("INSERT INTO catchments (id, name, waterbody_type, management_catchment) "
                                 "VALUES (:id, :name, 'River', 'North Devon')"), {"id": catchment_id, "name": name})
        for name, (file_name, data) in FILES.items():
            _approved_on_its_own(conn, name, file_name, data)
        for layout_input in CATCHMENT_DATA_BOOK.inputs:
            for table in layout_input.fills:
                _worked_out(conn, table)
        for table, rows in TYPED_IN.items():
            columns = SCHEMA.metadata.tables[table]
            conn.execute(columns.insert(), [{c.name: row.get(c.name) for c in columns.columns} for row in rows])


def _approved_on_its_own(conn: sa.Connection, name: str, file_name: str, data: bytes) -> None:
    """A source file's upload, approved, as each was before the workbooks."""
    conn.execute(sa.text(
        "INSERT INTO uploads (uploaded_to, file_name, file, uploaded_by, status, rows_in_file, rows_added, "
        "rows_changed, rows_removed) VALUES (:name, :file_name, :file, 'test', 'approved', :rows, 0, 0, 0)"
    ), {"name": name, "file_name": file_name, "file": data, "rows": WORKED_OUT["rows_read"][name]})


def _worked_out(conn: sa.Connection, table: str) -> None:
    """A table's rows, as the old Python worked them out from the files."""
    kept = WORKED_OUT["tables"][table]
    if kept["rows"]:
        conn.execute(SCHEMA.metadata.tables[table].insert(), [dict(zip(kept["columns"], row)) for row in kept["rows"]])


def make(engine: sa.Engine) -> bytes:
    with engine.connect() as conn:
        return first.make(conn, SCHEMA)


def fill_ea(engine: sa.Engine) -> None:
    """After `fill`: the EA's facts approved, and its tables as Python worked them out, as the other files are."""
    with engine.begin() as conn:
        _approved_on_its_own(conn, "ea_classification_facts", *EA_FILE)
        for table in EA_FACTS_BOOK.inputs[0].fills:
            _worked_out(conn, table)


def make_ea(engine: sa.Engine) -> bytes:
    with engine.connect() as conn:
        return first.make(conn, SCHEMA, layout=EA_FACTS_BOOK)


def approved(engine: sa.Engine, data: bytes, file_name: str = "Catchment data.xlsx") -> int:
    """Records `data` as the approved Catchment data workbook (the master), as approving its upload does. Its ID."""
    with engine.begin() as conn:
        return conn.execute(sa.text(
            "INSERT INTO uploads (uploaded_to, file_name, file, uploaded_by, status, approved_at, rows_in_file, "
            "rows_added, rows_changed, rows_removed) VALUES ('catchment_data', :file_name, :file, 'tom', 'approved', "
            "now(), 0, 0, 0, 0) RETURNING id"
        ), {"file_name": file_name, "file": data}).scalar_one()


def downloaded(engine: sa.Engine) -> bytes:
    """fixtures/workbook/first.xlsx approved, then downloaded: the master with its grey sheets filled in again."""
    master = approved(engine, (Path(__file__).parent / "fixtures" / "workbook" / "first.xlsx").read_bytes())
    with engine.connect() as conn:
        return download.refilled(conn, SCHEMA, CATCHMENT_DATA_BOOK, first_file(conn, master), made_from_upload=master)


def first_file(conn: sa.Connection, upload_id: int) -> bytes:
    return bytes(conn.scalar(sa.text("SELECT file FROM uploads WHERE id = :id"), {"id": upload_id}))


@contextlib.contextmanager
def new_database() -> Iterator[sa.Engine]:
    """An empty database of its own, dropped afterwards (as the tests' engine fixture)."""
    url = sa.make_url(os.environ["DATABASE_URL"])
    admin = sa.create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    name = f"first_{uuid.uuid4().hex[:12]}"
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{name}"'))
    engine = sa.create_engine(url.set(database=name))
    try:
        yield engine
    finally:
        engine.dispose()
        with admin.connect() as conn:
            conn.execute(sa.text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


if __name__ == "__main__":
    if sys.argv[1:2] not in (["make"], ["download"], ["make-ea"]) or len(sys.argv) != 3:
        sys.exit(__doc__)
    with new_database() as database:
        fill(database)
        if sys.argv[1] == "make-ea":
            fill_ea(database)
        made = {"make": make, "download": downloaded, "make-ea": make_ea}[sys.argv[1]](database)
        Path(sys.argv[2]).write_bytes(made)
