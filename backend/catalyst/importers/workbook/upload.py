"""Uploading a workbook: its checks, and what it would change (ONE-WORKBOOK-PLAN.md, step 4).

A green (worked out) or orange (typed in) sheet is a database table's columns, under their names in row 1.
Its rows are read from what Excel worked out and saved, and checked (catalyst.importers.excel's read_row and
duplicates): each value must suit its column, and the key can't repeat. An Excel error
(#N/A, #SPILL! ...) anywhere in it stops the upload too.

Before that, the workbook is refused if:
- a sheet the server reads is missing or renamed, or it isn't the workbook at all;
- it hasn't been opened and saved in Excel since it was downloaded (its About sheet's two times differ);
- another upload of it has been approved since it was downloaded (its Made from upload isn't the last);
- a downloaded (grey) table its formulas use has changed since it was downloaded (an importer has run).
  Its file can then be filled in again with today's downloaded data, to open, save and upload again.

The preview also lists each input's rows, how many matched a waterbody and any heading that's changed, and
each formula that isn't the master's (the last approved upload's).
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field

import sqlalchemy as sa

from catalyst.db import Schema
from catalyst.importers.excel import Comparison, FileRow, UploadError, compare, duplicates, read_row

from . import xlsx
from .download import FINGERPRINT, database_table, fingerprint
from .layout import InputSheet, Layout, sheet_name, table_name
from .write import DOWNLOADED_AS_OF, MADE_FROM_UPLOAD, WORKED_OUT_AS_OF
from .xlsx import Workbook, WorkbookError, column_letter

MOST_ERRORS = 10  # listed for a sheet
SAME_DIGITS = 12  # numbers that agree to this many significant figures are the same (Excel and Python can differ
#                   in the last digit)
APPROVED = "approved"


class OutOfDate(UploadError):
    """The downloaded data a workbook's formulas use has changed since it was downloaded."""

    def __init__(self, problems: list[str], tables: list[str]):
        super().__init__(problems)
        self.tables = tables


@dataclass
class InputRows:
    """An input's rows in an upload: how many, how many are for one of our waterbodies, and its headings."""
    sheet: str
    rows: int
    matched: int
    headings: list[str]
    before: InputRows | None = None  # in the master

    @property
    def headings_changed(self) -> list[tuple[str | None, str | None]]:
        """Each heading that isn't as it was in the same place: (was, now)."""
        if self.before is None:
            return []
        old, new = self.before.headings, self.headings
        return [(old[i] if i < len(old) else None, new[i] if i < len(new) else None)
                for i in range(max(len(old), len(new)))
                if (old[i] if i < len(old) else None) != (new[i] if i < len(new) else None)]


@dataclass
class FormulaChange:
    """A formula that isn't the master's: on a working or worked out sheet (by its heading), or an input's
    worked out column. None for a column that isn't there."""
    sheet: str
    column: str
    before: str | None
    after: str | None


@dataclass
class WorkbookChanges:
    """What an upload of a workbook would change: a Comparison for each table it fills, and what's new in it."""
    comparisons: dict[str, Comparison]
    inputs: list[InputRows] = field(default_factory=list)
    formulas: list[FormulaChange] = field(default_factory=list)
    master: int | None = None  # the last approved upload of the workbook, if any

    @property
    def rows_in_file(self) -> int:
        return sum(len(c.added) + len(c.changed) + c.unchanged for c in self.comparisons.values())

    @property
    def has_changes(self) -> bool:
        return any(c.has_changes for c in self.comparisons.values())

    @property
    def fingerprint(self) -> str:
        """Identifies exactly these changes, to every table (see Comparison.fingerprint)."""
        parts = sorted(f"{name} {c.fingerprint}" for name, c in self.comparisons.items())
        return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def changes(conn: sa.Connection, schema: Schema, layout: Layout, data: bytes, summary: bool = True) -> WorkbookChanges:
    """Check an uploaded workbook and compare it with the tables. Raises UploadError (OutOfDate if its
    downloaded data has changed since it was downloaded) listing every problem. With `summary`, says what's
    new in its inputs and formulas too (the preview's; approving doesn't need them)."""
    try:
        book = xlsx.read(data)
    except WorkbookError:
        raise UploadError([f"This isn't an Excel workbook (.xlsx). Upload the {layout.title} workbook, saved in Excel."]) from None
    _check_sheets(book, schema, layout)
    _check_saved(book, layout)
    master = last_approved(conn, layout)
    _check_master(book, layout, master)
    _check_downloaded(conn, schema, layout, book)

    problems, comparisons = [], {}
    for table in layout.tables(schema):
        try:
            rows = table_rows(book, schema, table)
            comparisons[table] = compare(conn, schema.metadata.tables[table], rows, digits=SAME_DIGITS)
        except UploadError as e:
            problems.extend(e.problems if e.problems[0].startswith(sheet_name(schema, table))
                            else [f"{sheet_name(schema, table)}: {p}" for p in e.problems])
    if problems:
        raise UploadError(problems)
    found = WorkbookChanges(comparisons, master=master.id if master is not None else None)
    if summary:
        before = xlsx.read(file(conn, master.id)) if master is not None else None
        found.inputs = [_input_rows(book, i, _input_rows(before, i) if before else None) for i in layout.inputs]
        found.formulas = _formula_changes(before, book, schema, layout) if before else []
    return found


def table_rows(book: Workbook, schema: Schema, table: str) -> list[FileRow]:
    """The table's rows, from its sheet. Raises UploadError listing every problem."""
    columns = schema.metadata.tables[table]
    sheet = sheet_name(schema, table)
    try:
        lines = book.rows(sheet)
        found = next(lines, None)
    except WorkbookError as e:
        raise UploadError([f"{e} It should be there, with the {table} table's columns."]) from None
    if found is None or found[0] != 1:
        raise UploadError([f"{sheet}: row 1 should have the column names: {', '.join(columns.columns.keys())}."])
    headings = [str(c.value).strip().lower() if c is not None and c.value is not None else "" for c in found[1]]
    expected = list(columns.columns.keys())
    if headings[:len(expected)] != expected or any(headings[len(expected):]):
        raise UploadError([f"{sheet}: row 1 should have exactly these column names, in this order: {', '.join(expected)}. "
                           f"It has: {', '.join(h or '(blank)' for h in headings)}."])
    positions = {name: i for i, name in enumerate(expected)}
    problems: list[str] = []
    errors: list[str] = []
    rows = []
    for line, cells in lines:
        for i, cell in enumerate(cells[:len(expected)]):
            if cell is not None and cell.error:
                errors.append(f"{column_letter(i + 1)}{line} ({expected[i]}) is {cell.error}")
        values = tuple(None if c is None or c.error else c.value for c in cells)
        row = read_row(columns, positions, line, values, problems)
        if row is not None:
            rows.append(row)
    if errors:
        listed = "; ".join(errors[:MOST_ERRORS]) + (f"; and {len(errors) - MOST_ERRORS} more" if len(errors) > MOST_ERRORS else "")
        problems.insert(0, f"{sheet} has Excel errors: {listed}.")
    problems = [p if p.startswith(sheet) else f"{sheet}, {p[0].lower()}{p[1:]}" for p in problems]
    problems.extend(f"{sheet}: {p}" for p in duplicates(columns, rows))
    if problems:
        raise UploadError(problems)
    return rows


def last_approved(conn: sa.Connection, layout: Layout) -> sa.Row | None:
    """The master: the last approved upload of the workbook (its ID, file name, who and when), if any."""
    return conn.execute(sa.text(
        "SELECT id, file_name, uploaded_by, approved_at FROM uploads WHERE uploaded_to = :name AND status = :approved "
        "ORDER BY approved_at DESC, id DESC LIMIT 1"
    ), {"name": layout.name, "approved": APPROVED}).first()


def file(conn: sa.Connection, upload_id: int) -> bytes:
    return bytes(conn.execute(sa.text("SELECT file FROM uploads WHERE id = :id"), {"id": upload_id}).scalar_one())


# --- The checks --------------------------------------------------------------------------------------------

def _check_sheets(book: Workbook, schema: Schema, layout: Layout) -> None:
    missing = [s for s in ("About", *(i.sheet for i in layout.inputs), *(sheet_name(schema, t) for t in layout.tables(schema)))
               if s not in book.sheets]
    tables = [i.table for i in layout.inputs if i.table.casefold() not in book.tables]
    if len(missing) > len(layout.tables(schema)) // 2:
        raise UploadError([f"This isn't the {layout.title} workbook: it doesn't have its sheets. Download it from its box, "
                           "make the changes in that, and upload it."])
    problems = [f"The sheet {s} is missing (or has been renamed). The server reads it by its name, so put it back as it was."
                for s in missing]
    problems += [f"The Excel table {t} is missing (or has been renamed). Put it back as it was: it's the table on its blue sheet."
                 for t in tables if not missing]
    try:
        for name in (MADE_FROM_UPLOAD, DOWNLOADED_AS_OF, WORKED_OUT_AS_OF):
            book.where(name)
    except WorkbookError:
        problems.append("The About sheet's cells under This copy are missing. Download the workbook again, and make the "
                        "changes in that.")
    if problems:
        raise UploadError(problems)


def _check_saved(book: Workbook, layout: Layout) -> None:
    downloaded, worked_out = book.cell(DOWNLOADED_AS_OF).value, book.cell(WORKED_OUT_AS_OF).value
    if str(downloaded) != str(worked_out):
        raise UploadError([
            f"This workbook hasn't been opened and saved in Excel since it was downloaded, so its figures haven't been "
            f"worked out. Open it in Excel (click Enable Editing if it asks), save it, and upload it again."
        ])


def _check_master(book: Workbook, layout: Layout, master: sa.Row | None) -> None:
    if master is None:
        return
    made = book.cell(MADE_FROM_UPLOAD).value
    made = int(made) if isinstance(made, float) and made.is_integer() else made
    if made != master.id:
        when = master.approved_at.strftime("%d %B %Y") if master.approved_at else ""
        raise UploadError([
            f"Another {layout.title} workbook has been approved since this one was downloaded: upload {master.id} "
            f"({master.file_name}, by {master.uploaded_by}, {when}). Download the latest from its box, make your "
            "changes in that, and upload it."
        ])


def _check_downloaded(conn: sa.Connection, schema: Schema, layout: Layout, book: Workbook) -> None:
    grey = layout.downloaded(schema)
    text = _formulas_text(book, schema, grey)
    used = [t for t in grey if re.search(rf"(?<![\w.]){re.escape(table_name(schema, t))}\[", text, re.I)]
    changed = [t for t in used if book.constant(FINGERPRINT.format(table=t)) != fingerprint(*database_table(conn, schema, t))]
    if changed:
        titles = [sheet_name(schema, t) for t in changed]
        raise OutOfDate([
            f"{' and '.join(titles)} {'has' if len(titles) == 1 else 'have'} changed since this workbook was downloaded "
            f"(an import has been run), and its formulas use {'it' if len(titles) == 1 else 'them'}, so some figures may "
            "be out of date. Get this file with today's downloaded data, open it in Excel, save it, and upload it "
            "again: nothing typed in it is lost."
        ], changed)


def _formulas_text(book: Workbook, schema: Schema, grey: list[str]) -> str:
    """The XML of everything but the grey sheets, where any formula that uses a grey table is."""
    grey_sheets = {sheet_name(schema, t) for t in grey}
    parts = [part for sheet, part in book.sheets.items() if sheet not in grey_sheets]
    parts += [t.part for t in book.tables.values()] + ["xl/workbook.xml"]
    return "\n".join(book.zip.read(part).decode("utf-8", "replace") for part in parts)


# --- What's new: inputs and formulas ----------------------------------------------------------------------

def _input_rows(book: Workbook, sheet: InputSheet, before: InputRows | None = None) -> InputRows:
    """An input's rows, how many have a Catchment ID, and its headings."""
    try:
        table = book.table(sheet.table)
    except WorkbookError:
        return InputRows(sheet.sheet, 0, 0, [], before)
    (top, left), (bottom, _) = (xlsx.split_ref(r) for r in table.ref.split(":"))
    matched_at = left + table.columns.index("Catchment ID") if "Catchment ID" in table.columns else 0
    rows = matched = 0
    for line, anything, has_id in book.filled(table.sheet, matched_at):  # (the EA's facts are 96,000 rows)
        if top < line <= bottom and anything:
            rows += 1
            matched += has_id
    headings = [c for c in table.columns if c != "Catchment ID"]
    return InputRows(sheet.sheet, rows, matched, headings, before)


def sheet_formulas(book: Workbook, sheet: str) -> dict[str, str]:
    """A working or worked out sheet's formulas, by their headings: each column's in row 2."""
    found = {}
    lines = book.rows(sheet)
    headings = next(lines, None)
    second = next(lines, None)
    if headings is None or headings[0] != 1 or second is None or second[0] != 2:
        return found
    for heading, cell in zip(headings[1], second[1]):
        if heading is not None and heading.value is not None and cell is not None and cell.formula:
            found[str(heading.value)] = cell.formula
    return found


def _formula_changes(before: Workbook, after: Workbook, schema: Schema, layout: Layout) -> list[FormulaChange]:
    found = []
    for sheet in layout.inputs:
        old = before.table(sheet.table).formulas if sheet.table.casefold() in before.tables else {}
        new = after.table(sheet.table).formulas if sheet.table.casefold() in after.tables else {}
        found += _differences(sheet.sheet, old, new)
    working = [name for i in layout.inputs for name in (i.working, *i.more_working)]
    for sheet in [*working, *(sheet_name(schema, t) for t in layout.tables(schema))]:
        old = sheet_formulas(before, sheet) if sheet in before.sheets else {}
        new = sheet_formulas(after, sheet) if sheet in after.sheets else {}
        found += _differences(sheet, old, new)
    return found


def _differences(sheet: str, old: dict[str, str], new: dict[str, str]) -> list[FormulaChange]:
    return [FormulaChange(sheet, column, old.get(column), new.get(column))
            for column in [*old, *(c for c in new if c not in old)] if old.get(column) != new.get(column)]
