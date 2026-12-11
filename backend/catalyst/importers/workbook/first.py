"""Makes the first Catchment data workbook, or the first EA classification facts workbook, once, from the last
approved source files and the database (ONE-WORKBOOK-PLAN.md, steps 3 and 6). After that, the workbook is the
master copy: its formulas are changed in Excel, not here. (The source files were uploaded on their own until
3 December 2026. Their uploads are still in the uploads table, under each input's name, e.g. apha_livestock.)

    docker compose run --rm -v "$PWD/<folder>:/out" --entrypoint python importer \\
        -m catalyst.importers.workbook.first [--workbook ea_facts] /out/<file>.xlsx [<input>=<file> ...]

e.g. water_company_plans=/ref/National\\ Plan\\ Data\\ -\\ updated.xlsx, for an input whose file has never been
approved here (mount its folder too). Only reads the database.
"""

from __future__ import annotations

import csv
import io
import os
import re
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import sqlalchemy as sa
import xlrd
from openpyxl import load_workbook

from catalyst.db import Schema, load_schema
from catalyst.importers.excel import UploadError

from .download import database_table, fingerprints, now
from .layout import CATCHMENT_DATA_BOOK, WORKBOOKS, InputSheet, Layout, kind, numbers, sheet_name, table_name
from .working import WORKING, Rules, Source, catchment_id
from .write import Column, NewWorkbook

TITLE = "Catchment data"
FIRST = "None yet: this is the first"  # its About sheet's Made from upload
ABOUT = ("Everything on the dashboards that isn't downloaded from the EA, Ordnance Survey or River Obstacles, and "
         "how each figure is worked out: from the files we're sent (blue), through the working (yellow), to the "
         "tables in the database (green); and what we type in (orange).")
HOLDS = {  # what each blue sheet holds, for the About sheet
    "Waterbody Lookup": "The North Devon Biosphere's Waterbody Lookup: each waterbody's ranking, ecological class, "
                        "area, river, farms and sewerage, kept up to date by hand.",
    "APHA livestock": "APHA's livestock numbers and densities in each waterbody, as the Animal and Plant Health Agency "
                      "sent them (on request).",
    "ESME": "ESME's scores for each river waterbody (the Ecosystem Service Map Explorer, from Defra and the EA), as "
            "exported.",
    "Natural England habitats": "Each waterbody's area of each habitat, from Natural England's habitat map, added up "
                                "in GIS.",
    "SAGIS source breakdown": "The EA's SAGIS phosphate modelling: where each waterbody's phosphate comes from (the "
                              "file's Phosphate Source breakdown sheet).",
    "SAGIS point vs diffuse": "The EA's SAGIS phosphate modelling: each waterbody's phosphate split into Continuous and "
                              "Diffuse (the same file's Phosphate Point vs Diffuse sheet).",
    "Water UK plans": "Water UK's national storm overflows plan: a row per storm overflow in England, with the planned "
                      "improvements.",
}
CATCHMENT_NOTE = "The waterbody this row is for (its ID in 1 Catchments), or blank if it isn't one of ours."
READING = (
    ("B2#", "All the rows of results that start at B2. In Excel 365, one formula in B2 fills the column below it."),
    ("APHA[Catchment ID]", "A column of an Excel table, by its heading: here, the table called APHA."),
    ("'APHA working'!B2#", "All the rows that start at B2, on the sheet called APHA working."),
    ("FILTER", 'Only some of the rows. FILTER(APHA[Beef Density Per SqKm], APHA[Catchment ID]<>"") is APHA\'s beef '
               "densities, for the rows with a Catchment ID: the waterbodies that are ours. It gives a blank as 0."),
    ("XLOOKUP", 'Looks something up. XLOOKUP(name, Catchments[name], Catchments[id], "") is the ID of the waterbody '
                "with that name, or blank if there isn't one."),
    ("IF", 'One thing or another. IF(B2#="", "", B2#/1000) is blank where B is blank, otherwise B ÷ 1,000.'),
    ("IFS", 'The first that\'s true. IFS(B2#>80, "High", B2#>30, "Medium", TRUE, "Low") is High above 80, Medium '
            "above 30, and otherwise Low."),
    ("SWITCH", 'Picks by what it is. SWITCH(B2#, 5, "Very Low", 4, "Low", "") is Very Low for 5, Low for 4, and '
               "blank for anything else."),
    ("VSTACK", "Lists one under another. VSTACK(B2#, C2#) is column B's rows, then column C's."),
    ("SUMIFS, COUNTIFS", "Add up, or count, the rows that match. SUMIFS(D2#, A2#, A2#) is, for each row, the D of every "
                         "row with the same A, added up."),
    ("ISNUMBER, ISTEXT", "Whether it's a number, or text."),
    ("IFERROR", 'IFERROR(B2#/C2#, "") is blank where B ÷ C can\'t be worked out (e.g. one is blank).'),
    ("(B2#>=2000)*(B2#<=2100)", "Both are true: B is from 2000 to 2100."),
    ("Ctrl+Shift+U", "Click a long formula and press these to see it whole: the formula bar gets taller."),
)
NEW_FILE = (
    "Open the file that was sent, select its headings and rows (click its top left cell, then press "
    "Ctrl+Shift+End) and copy them. (A CSV file opens in Excel too.)",
    "Here, go to its blue sheet. Click in the table, press Ctrl+A to select its rows, right-click them and choose "
    "Delete > Table Rows.",
    "Click the table's first heading (A1) and paste. The table grows to fit the new rows, and its headings become "
    "the file's.",
    "Check the yellow Catchment ID column: a blank one is a row for somewhere that isn't one of our waterbodies, "
    "so it's left out.",
    "SAGIS's file has two sheets, each with a blue sheet here: do both.",
)
UPLOADING = (
    "Save the workbook in Excel.",
    "Upload it on the admin page, in Catchment data's box.",
    "Check the preview: what will change in each table, any formula that's changed, and each input's rows and "
    "headings.",
    "Approve it. Publish then puts it on the dashboards.",
)

# --- The EA classification facts workbook ---

EA_ABOUT = ("The EA's classification facts for our waterbodies, and how the EA Data page's scores and thresholds are "
            "worked out from them: from the facts the EA sends (blue), through the working (yellow), to the tables in "
            "the database (green).")
EA_HOLDS = {
    "EA classification facts": "The EA's classification facts, as the EA sends them on request (the Classification "
                               "Data sheet of North Devon WB Classification Facts Data.xlsx): a row per fact per "
                               "monitoring site per year, e.g. a site's fish EQR, a phosphate reading, or a waterbody's "
                               "boundary for phosphate.",
}
EA_READING = (
    ("B2#", READING[0][1]),
    ("EAFacts[FACTVALUE]", "A column of an Excel table, by its heading: here, the table of the EA's facts."),
    ("'EA working'!B2#", "All the rows that start at B2, on the sheet called EA working."),
    ("FILTER", "Only some of the rows. FILTER(EAFacts[CAL_YEAR], 'EA working'!J2#) is the years of the facts for a "
               "score (where EA working's column J is 1)."),
    ("XLOOKUP", "Looks something up. XLOOKUP(B2#, EAMeasures[Measure], EAMeasures[Decimals]) is each measure's "
                "decimal places, from the table on EA measures."),
    ("IF, IFS, SWITCH", "One thing or another; the first that's true; picks by what it is (as in the Catchment data "
                        "workbook)."),
    ("VALUE", "Text as a number: VALUE(\"0.36\") is 0.36."),
    ("(B2#=\"Fish\") * (C2#=\"EQR\")", "Both are true: 1 if they are, otherwise 0."),
    ("A2# & \" | \" & B2#", "Puts two together, e.g. GB108050014520 | Fish (EQR)."),
    ("SORTBY, UNIQUE", "Puts rows in order (by a column, then another); lists each different one once."),
    ("COUNTIFS, AVERAGEIFS, MAXIFS", "Count, average, or find the largest of, the rows that match. "
                                     "AVERAGEIFS(D2#, E2#, H2#) is, for each H, the average of D where E is that H."),
    ("XMATCH, INDEX", "Where something is in a list; what's at a place in a list."),
    ("SEQUENCE, ROWS, MOD, ROUNDUP", "1, 2, 3 and so on; how many rows; what's left after dividing; rounded up."),
    ("ROUND", "ROUND(B2#, 3) is B to 3 decimal places, halves up."),
    ("Ctrl+Shift+U", READING[-1][1]),
)
EA_NEW_FILE = (
    "Open the file the EA sent and go to its Classification Data sheet. Select its headings and rows (click A1, then "
    "press Ctrl+Shift+End) and copy them.",
    NEW_FILE[1],
    NEW_FILE[2],
    "Check the yellow Catchment ID column: a blank one is a fact about a waterbody that isn't one of ours, so it's "
    "left out.",
)
EA_UPLOADING = (
    UPLOADING[0],
    "Upload it on the admin page, in EA classification facts' box.",
    UPLOADING[2],
    UPLOADING[3],
)


@dataclass(frozen=True)
class Texts:
    """What a workbook's About sheet says."""
    about: str
    holds: dict[str, str]  # each blue sheet's
    new_file: tuple[str, ...]
    uploading: tuple[str, ...]
    reading: tuple[tuple[str, str], ...]


TEXTS = {
    "catchment_data": Texts(ABOUT, HOLDS, NEW_FILE, UPLOADING, READING),
    "ea_facts": Texts(EA_ABOUT, EA_HOLDS, EA_NEW_FILE, EA_UPLOADING, EA_READING),
}


def make(conn: sa.Connection, schema: Schema, files: dict[str, bytes | Path] | None = None,
         layout: Layout = CATCHMENT_DATA_BOOK) -> bytes:
    """The workbook. `files`: an input's file to use instead of its last approved upload (e.g. one never
    approved here)."""
    tables = schema.metadata.tables
    notes = {name: {c.name: c.comment for c in table.columns} for name, table in tables.items()}
    texts = TEXTS[layout.name]
    book = NewWorkbook(layout.title, texts.about)

    # --- Inputs (blue), each with its working (yellow) -----------------------------------
    worked: dict[str, tuple[Column, ...]] = {}
    for sheet in layout.inputs:
        headings, rows = source_sheet(conn, sheet, (files or {}).get(sheet.input))
        source = Source(sheet, headings)
        working, (heading, by_id, area) = WORKING[sheet.input]
        book.input(sheet.sheet, sheet.table, texts.holds[sheet.sheet], headings, rows,
                   catchment_id=catchment_id(source, heading, by_id, area), widths=widths(headings, rows),
                   catchment_note=CATCHMENT_NOTE)
        made, from_it = working(source, notes)
        for part in made if isinstance(made, list) else [made]:
            if isinstance(part, Rules):
                book.rules(part.sheet, part.holds, part.tables)
            else:
                book.working(part.sheet, part.holds, part.columns)
        worked.update(from_it)

    # --- The database's tables: worked out (green), typed in (orange), downloaded (grey) --
    for table in sorted(worked, key=lambda t: numbers()[t]):
        book.worked_out(sheet_name(schema, table), tables[table].comment or "", worked[table])
    for table in (t for t in layout.tables(schema) if kind(schema, t) == "typed in"):
        columns, rows = database_table(conn, schema, table)
        book.typed_in(sheet_name(schema, table), table_name(schema, table), tables[table].comment or "", columns, rows)
    for table in layout.downloaded(schema):
        columns, rows = database_table(conn, schema, table)
        book.downloaded(sheet_name(schema, table), table_name(schema, table), tables[table].comment or "", columns, rows)

    return book.finish(made_from_upload=FIRST, downloaded_as_of=now(), new_file=texts.new_file, uploading=texts.uploading,
                       reading=texts.reading, constants=fingerprints(conn, schema, layout.downloaded(schema)))


# --- The source files --------------------------------------------------------------------------------------

class MissingInput(Exception):
    """An input with no approved upload, and no file given for it."""

    def __init__(self, sheet: InputSheet):
        super().__init__(f"No approved upload of {sheet.input}: give its file, e.g. {sheet.input}=<file>.")
        self.sheet = sheet


def source_sheet(conn: sa.Connection, sheet: InputSheet, file: bytes | Path | None = None) -> tuple[list[str], list[list[Any]]]:
    """An input's sheet of its last approved upload (or of `file`): its headings and rows, as they came. A CSV
    file's numbers are numbers, as when Excel opens it, and a column with neither a heading nor anything in it
    is left out."""
    if file is None:
        found = conn.execute(sa.text(
            "SELECT file, file_name FROM uploads WHERE uploaded_to = :name AND status = 'approved' ORDER BY id DESC LIMIT 1"
        ), {"name": sheet.input}).first()
        if found is None:
            raise MissingInput(sheet)
        data, file_name = bytes(found.file), found.file_name
    elif isinstance(file, Path):
        data, file_name = file.read_bytes(), file.name
    else:
        data, file_name = file, f"{sheet.input}.xlsx"
    suffix = Path(file_name).suffix.lower()
    sheets = {".csv": _csv_sheets, ".xls": _xls_sheets}.get(suffix, _xlsx_sheets)(data)
    names = [name for name, _ in sheets]
    _, found_lines = sheets[names.index(sheet.file_sheet) if sheet.file_sheet in names else 0]
    lines = [[_as_excel_opens(v, suffix) for v in line] for line in found_lines]
    while lines and not any(v is not None for v in lines[-1]):
        lines.pop()
    width = max(len(line) for line in lines)
    lines = [line + [None] * (width - len(line)) for line in lines]
    used = [i for i in range(width) if any(line[i] is not None for line in lines)]
    headings: list[str] = []
    for i in used:  # as Excel names a table's headings: Column8 for an empty one, Name2 for a second Name
        heading = str(lines[0][i]) if lines[0][i] is not None else f"Column{i + 1}"
        n, name = 1, heading
        while name.casefold() in (h.casefold() for h in headings):
            n += 1
            name = f"{heading}{n}"
        headings.append(name)
    return headings, [[line[i] for i in used] for line in lines[1:]]


def _xlsx_sheets(data: bytes) -> list[tuple[str, Iterator[tuple]]]:
    try:
        workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception:  # openpyxl raises many kinds of error for files it can't read
        raise UploadError(["This isn't an Excel workbook (.xlsx) that can be read."]) from None
    sheets = []
    for worksheet in workbook.worksheets:
        worksheet.reset_dimensions()  # read every row, even if the file says it has fewer
        sheets.append((worksheet.title, worksheet.iter_rows(values_only=True)))
    return sheets


def _xls_sheets(data: bytes) -> list[tuple[str, Iterator[tuple]]]:
    try:
        workbook = xlrd.open_workbook(file_contents=data)
    except Exception:  # xlrd raises several kinds of error for files it can't read
        raise UploadError(["This isn't an older Excel workbook (.xls) that can be read."]) from None
    return [(sheet.name, (tuple(sheet.row_values(r)) for r in range(sheet.nrows))) for sheet in workbook.sheets()]


def _csv_sheets(data: bytes) -> list[tuple[str, Iterator[tuple]]]:
    for encoding in ("utf-8-sig", "cp1252"):  # Power BI read most as UTF-8, a few as Windows' own
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise UploadError(["This CSV file's text can't be read."])
    return [("", (tuple(row) for row in csv.reader(io.StringIO(text))))]


NUMBER = re.compile(r"-?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?")


def _as_excel_opens(value: Any, suffix: str) -> Any:
    """A cell's value as Excel has it: an empty cell is None, and a CSV file's number is a number."""
    if value == "" or value is None:
        return None
    if suffix == ".csv" and isinstance(value, str) and NUMBER.fullmatch(value.strip()):
        number = float(value)
        return int(number) if number.is_integer() and "." not in value and "e" not in value.lower() else number
    return value


def widths(headings: list[str], rows: list[list[Any]]) -> dict[str, float]:
    """A width for each column that fits most of what's in it (up to 40), and its heading's longest word."""
    return {h: min(max([10, *(len(str(r[i])) + 2 for r in rows[:200] if r[i] is not None),
                        *(len(word) + 2 for word in h.split())]), 40)
            for i, h in enumerate(headings)}


if __name__ == "__main__":
    args = sys.argv[1:]
    chosen = CATCHMENT_DATA_BOOK
    if args[:1] == ["--workbook"] and len(args) > 1 and args[1] in WORKBOOKS:
        chosen, args = WORKBOOKS[args[1]], args[2:]
    if not args or not all("=" in a for a in args[1:]):
        sys.exit(__doc__)
    given: dict[str, bytes | Path] = {name: Path(path) for name, path in (a.split("=", 1) for a in args[1:])}
    engine = sa.create_engine(os.environ["DATABASE_URL"])
    with engine.connect() as connection:
        try:
            Path(args[0]).write_bytes(make(connection, load_schema(), given, chosen))
        except MissingInput as e:
            sys.exit(str(e))
