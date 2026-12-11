"""Inside a workbook Excel has saved: reading its sheets, and filling some of it in again.

An Excel file (.xlsx) is a zip of XML files: the workbook (xl/workbook.xml, with the sheets' names), one file
per sheet (xl/worksheets/sheet1.xml, ...), one per Excel table (xl/tables/table1.xml, ...), and the text
the cells share (xl/sharedStrings.xml). openpyxl, Python's usual Excel library, rewrites every one of them
when it saves a workbook, and damages Excel 365's newer formulas on the way (FILTER, XLOOKUP, a range that
spills). So the server never saves a workbook that way:

- `read` goes through the XML itself: each cell's value as Excel last worked it out (or as it was typed),
  its formula as Excel shows it, and any Excel error (#N/A, #SPILL!, ...).
- `refill` fills a grey sheet's Excel table in again, and sets the cells the About sheet names (e.g.
  Downloaded data as of). It rewrites only those sheets' rows and the tables' sizes, and leaves every other
  file in the zip exactly as Excel saved it. It tells Excel to work every formula out again when the file
  is next opened, as the figures that used the old rows are out of date until then.
"""

from __future__ import annotations

import datetime
import decimal
import io
import math
import posixpath
import re
import zipfile
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from catalyst.importers.excel import cell_value

from .formulas import shown

MAIN = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE_REL = "http://schemas.openxmlformats.org/package/2006/relationships"
EXCEL_DAY_0 = datetime.datetime(1899, 12, 30)  # Excel's dates are days since this
MOST_TEXT = 32_767  # characters in a cell
RICH = "http://schemas.microsoft.com/office/spreadsheetml/2017/richdata"
# Excel 365's newer errors, which its files hold as #VALUE! with the real one kept aside (in xl/richData),
# for older Excels: by its number there.
NEWER_ERRORS = {8: "#SPILL!", 9: "#CALC!", 10: "#FIELD!", 11: "#BLOCKED!", 12: "#UNKNOWN!", 13: "#CONNECT!",
                14: "#BUSY!"}
ROW_XML = re.compile(rb'<row\b[^>]*?\br="(\d+)"[^>]*?(?:/>|>(.*?)</row>)', re.S)
FILLED_XML = re.compile(rb"<v>[^<]|<t\b[^>]*>[^<]")  # a value, or inline text, that isn't empty
ESCAPED = re.compile(r"_x[0-9A-Fa-f]{4}_")  # how Excel writes a character XML can't hold, e.g. _x000D_


class WorkbookError(ValueError):
    """The file isn't a workbook this can read or fill in, and why."""


@dataclass(frozen=True)
class Cell:
    value: Any = None  # text, a number, True or False, as Excel last worked it out or as typed; None if empty
    formula: str | None = None  # as Excel shows it, e.g. =B2# + C2#. Only where it's typed, not a spill's other cells
    error: str | None = None  # the Excel error it shows instead of a value, e.g. #N/A


@dataclass(frozen=True)
class Table:
    """An Excel table (Insert > Table) in the workbook."""
    name: str
    sheet: str  # the sheet it's on
    ref: str  # the cells it covers, headings included, e.g. A1:F93
    columns: tuple[str, ...]
    formulas: dict[str, str] = field(default_factory=dict)  # a column worked out by a formula -> it, as Excel shows it
    part: str = ""  # its file in the zip
    sheet_part: str = ""


class Workbook:
    """An Excel workbook (.xlsx), read from its bytes."""

    def __init__(self, data: bytes):
        self.data = data
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(data))
            root = ET.fromstring(self.zip.read("xl/workbook.xml"))
        except (zipfile.BadZipFile, KeyError, ET.ParseError):
            raise WorkbookError("This isn't an Excel workbook (.xlsx).") from None
        rels = _relationships(self.zip, "xl/workbook.xml")
        self.sheets: dict[str, str] = {}  # each sheet's name -> its file in the zip, in the workbook's order
        for sheet in root.iter(f"{{{MAIN}}}sheet"):
            self.sheets[sheet.get("name")] = rels[sheet.get(f"{{{REL}}}id")][0]
        self.names: dict[str, str] = {  # each name the workbook gives a cell or range -> where, e.g. About!$B$20
            name.get("name").casefold(): name.text or ""
            for name in root.iter(f"{{{MAIN}}}definedName") if name.get("localSheetId") is None
        }
        self.tables: dict[str, Table] = {}  # by name, ignoring case (as Excel does)
        for sheet, part in self.sheets.items():
            for target, kind in _relationships(self.zip, part).values():
                if kind.endswith("/table"):
                    table = _table(self.zip.read(target), sheet, target, part)
                    self.tables[table.name.casefold()] = table
        self._shared: list[str] | None = None
        self._newer_errors: dict[str, str] | None = None

    def table(self, name: str) -> Table:
        try:
            return self.tables[name.casefold()]
        except KeyError:
            raise WorkbookError(f"The workbook has no Excel table called {name}.") from None

    def constant(self, name: str) -> str | None:
        """The text a name stands for, if it's a constant (e.g. ="a1b2c3"), or None."""
        found = re.fullmatch(r'"((?:[^"]|"")*)"', self.names.get(name.casefold(), ""))
        return found[1].replace('""', '"') if found else None

    def where(self, name: str) -> tuple[str, str]:
        """The sheet and cell a name gives, e.g. downloaded_data_as_of -> ("About", "B20")."""
        found = re.fullmatch(r"(?:'((?:[^']|'')+)'|([^'!]+))!\$?([A-Z]{1,3})\$?(\d+)", self.names.get(name.casefold(), ""))
        if not found:
            raise WorkbookError(f"The workbook has no cell called {name}.")
        sheet = (found[1] or "").replace("''", "'") or found[2]
        return sheet, f"{found[3]}{found[4]}"

    def cell(self, name: str) -> Cell:
        """The cell a name gives, e.g. downloaded_data_as_of."""
        sheet, ref = self.where(name)
        row, column = split_ref(ref)
        for number, cells in self.rows(sheet):
            if number == row:
                return cells[column - 1] if column <= len(cells) and cells[column - 1] else Cell()
            if number > row:
                break
        return Cell()

    def rows(self, sheet: str) -> Iterator[tuple[int, list[Cell | None]]]:
        """Each row of the sheet with anything in it: its number (from 1) and its cells, None where empty."""
        try:
            part = self.sheets[sheet]
        except KeyError:
            raise WorkbookError(f"The workbook has no sheet called {sheet}.") from None
        shared, newer_errors = self.shared_strings(), self.newer_errors()
        c, v, f, t, row_tag = (f"{{{MAIN}}}{tag}" for tag in ("c", "v", "f", "t", "row"))
        cells: list[Cell | None] = []
        column = 0
        with self.zip.open(part) as stream:
            for _, element in ET.iterparse(stream):
                if element.tag == c:
                    ref = element.get("r")
                    column = split_ref(ref)[1] if ref else column + 1
                    cells.extend([None] * (column - len(cells)))
                    cells[column - 1] = _cell(element, shared, newer_errors, v, f, t)
                elif element.tag == row_tag:
                    if any(cells):
                        yield int(element.get("r")), cells
                    cells, column = [], 0
                    element.clear()

    def filled(self, sheet: str, column: int) -> Iterator[tuple[int, bool, bool]]:
        """Each row of the sheet: its number, whether any cell but `column`'s (from 1) has something in it, and
        whether that column's has. Much quicker than `rows` for a big sheet, when what's in them doesn't matter."""
        try:
            part = self.sheets[sheet]
        except KeyError:
            raise WorkbookError(f"The workbook has no sheet called {sheet}.") from None
        own = re.compile(rb'<c\b[^>]*?\br="' + column_letter(column).encode() + rb'\d+"[^>]*?(?:/>|>(.*?)</c>)', re.S)
        for row in ROW_XML.finditer(self.zip.read(part)):
            content = row[2] or b""
            found = own.search(content)
            if found is None:
                yield int(row[1]), bool(FILLED_XML.search(content)), False
            else:
                rest = content[:found.start()] + content[found.end():]
                yield int(row[1]), bool(FILLED_XML.search(rest)), bool(found[1] and FILLED_XML.search(found[1]))

    def values(self, sheet: str) -> list[list[Any]]:
        """The sheet's values, row by row from row 1 (an error as its text, e.g. #N/A): for looking at it."""
        grid: list[list[Any]] = []
        for number, cells in self.rows(sheet):
            grid.extend([] for _ in range(number - len(grid)))
            grid[number - 1] = [None if cell is None else cell.error or cell.value for cell in cells]
        return grid

    def shared_strings(self) -> list[str]:
        if self._shared is None:
            self._shared = []
            try:
                root = ET.fromstring(self.zip.read("xl/sharedStrings.xml"))
            except KeyError:
                return self._shared
            for item in root.iter(f"{{{MAIN}}}si"):
                self._shared.append(_text(item))
        return self._shared


    def newer_errors(self) -> dict[str, str]:
        """Which error each cell with a newer one has (#SPILL!, #CALC!, ...): its vm (in the cell) -> the error.

        The chain in the file: the cell's vm is a row of the value metadata (from 1), which names one of
        the rich values (xl/metadata.xml), and that's an _error whose errorType is the error's number
        (xl/richData)."""
        if self._newer_errors is not None:
            return self._newer_errors
        self._newer_errors = {}
        try:
            metadata = ET.fromstring(self.zip.read("xl/metadata.xml"))
            values = ET.fromstring(self.zip.read("xl/richData/rdrichvalue.xml"))
            structures = ET.fromstring(self.zip.read("xl/richData/rdrichvaluestructure.xml"))
        except KeyError:
            return self._newer_errors
        types = [t.get("name") for t in metadata.iterfind(f"{{{MAIN}}}metadataTypes/{{{MAIN}}}metadataType")]
        rich = [bk.find(f".//{{{RICH}}}rvb") for future in metadata.iterfind(f"{{{MAIN}}}futureMetadata")
                if future.get("name") == "XLRICHVALUE" for bk in future.iterfind(f"{{{MAIN}}}bk")]
        keys = [[k.get("n") for k in s.iterfind(f"{{{RICH}}}k")] if s.get("t") == "_error" else []
                for s in structures.iterfind(f"{{{RICH}}}s")]
        held = [(int(rv.get("s")), [x.text for x in rv.iterfind(f"{{{RICH}}}v")]) for rv in values.iterfind(f"{{{RICH}}}rv")]
        for vm, bk in enumerate(metadata.iterfind(f"{{{MAIN}}}valueMetadata/{{{MAIN}}}bk"), start=1):
            rc = bk.find(f"{{{MAIN}}}rc")
            try:
                if types[int(rc.get("t")) - 1] != "XLRICHVALUE":
                    continue
                structure, numbers = held[int(rich[int(rc.get("v"))].get("i"))]
                number = int(dict(zip(keys[structure], numbers))["errorType"])
            except (AttributeError, IndexError, KeyError, TypeError, ValueError):
                continue  # not an error, or not one this knows
            if number in NEWER_ERRORS:
                self._newer_errors[str(vm)] = NEWER_ERRORS[number]
        return self._newer_errors


def read(data: bytes) -> Workbook:
    return Workbook(data)


# --- Reading ---------------------------------------------------------------------------

def split_ref(ref: str) -> tuple[int, int]:
    """A cell's row and column numbers, from 1: B20 -> (20, 2)."""
    found = re.fullmatch(r"\$?([A-Z]{1,3})\$?(\d+)", ref)
    if not found:
        raise WorkbookError(f"{ref} isn't a cell.")
    column = 0
    for letter in found[1]:
        column = column * 26 + ord(letter) - 64
    return int(found[2]), column


def column_letter(column: int) -> str:
    letters = ""
    while column:
        column, rest = divmod(column - 1, 26)
        letters = chr(65 + rest) + letters
    return letters


def _relationships(archive: zipfile.ZipFile, part: str) -> dict[str, tuple[str, str]]:
    """What a file in the zip refers to: each Id -> (the file it names, its kind)."""
    folder, name = posixpath.split(part)
    try:
        root = ET.fromstring(archive.read(posixpath.join(folder, "_rels", name + ".rels")))
    except KeyError:
        return {}
    found = {}
    for rel in root.iter(f"{{{PACKAGE_REL}}}Relationship"):
        target = rel.get("Target")
        if rel.get("TargetMode") == "External":
            continue
        target = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target))
        found[rel.get("Id")] = (target, rel.get("Type"))
    return found


def _table(xml: bytes, sheet: str, part: str, sheet_part: str) -> Table:
    root = ET.fromstring(xml)
    columns, formulas = [], {}
    for column in root.iter(f"{{{MAIN}}}tableColumn"):
        name = _unescaped(column.get("name"))
        columns.append(name)
        formula = column.find(f"{{{MAIN}}}calculatedColumnFormula")
        if formula is not None and formula.text:
            formulas[name] = shown(formula.text)
    return Table(root.get("displayName") or root.get("name"), sheet, root.get("ref"), tuple(columns), formulas,
                 part, sheet_part)


def _cell(element: ET.Element, shared: list[str], newer_errors: dict[str, str], v: str, f: str, t: str) -> Cell | None:
    kind = element.get("t", "n")
    value_element = element.find(v)
    text = value_element.text if value_element is not None else None
    formula_element = element.find(f)
    formula = shown(formula_element.text) if formula_element is not None and formula_element.text else None
    if kind == "e":
        return Cell(None, formula, newer_errors.get(element.get("vm", ""), text or "#VALUE!"))
    if kind == "inlineStr":
        inline = element.find(f"{{{MAIN}}}is")
        value: Any = _text(inline) if inline is not None else None
    elif text is None:
        value = None
    elif kind == "s":
        value = shared[int(text)]
    elif kind in ("str", "d"):
        value = _unescaped(text)
    elif kind == "b":
        value = text == "1"
    else:
        value = int(text) if re.fullmatch(r"-?\d+", text) else float(text)
    if value == "":
        value = None  # an empty result ("") is an empty cell
    if value is None and formula is None:
        return None
    return Cell(value, formula)


def _text(item: ET.Element) -> str:
    """The text of a shared or typed-in string: its own, or its runs' (rich text), but not its phonetic guide."""
    plain = item.find(f"{{{MAIN}}}t")
    if plain is not None:
        return _unescaped(plain.text or "")
    return _unescaped("".join(run.text or "" for run in item.iterfind(f"{{{MAIN}}}r/{{{MAIN}}}t")))


def _unescaped(text: str) -> str:
    return ESCAPED.sub(lambda m: chr(int(m[0][2:6], 16)), text) if "_x" in text else text


# --- Filling in ---------------------------------------------------------------------------

def refill(data: bytes, tables: Mapping[str, tuple[Sequence[str], Sequence[Sequence[Any]]]] | None = None,
           cells: Mapping[str, Any] | None = None, constants: Mapping[str, str] | None = None) -> bytes:
    """The workbook with each of `tables` (an Excel table's name -> its column names and rows) filled in
    again, each of `cells` (a name the workbook gives a cell, e.g. downloaded_data_as_of -> its value) set,
    and each of `constants` (a name -> the text it stands for) given or added. Everything else stays as
    Excel saved it.

    Each table is the only thing on its sheet: the whole sheet is written again, with the table's
    headings and number formats as they were. Its size changes to fit the rows, so formulas that use it
    by name (e.g. Catchments[id]) use them all."""
    book = Workbook(data)
    files = {info.filename: book.zip.read(info) for info in book.zip.infolist()}
    texts: dict[str, str] = {}  # the files changed, as text

    def text(part: str) -> str:
        if part not in texts:
            texts[part] = files[part].decode("utf-8")
        return texts[part]

    refilled_sheets = set()
    for name, (columns, rows) in (tables or {}).items():
        table = book.table(name)
        others = [t.name for t in book.tables.values() if t.sheet_part == table.sheet_part and t.name != table.name]
        if others:
            raise WorkbookError(f"The sheet {table.sheet} has other Excel tables besides {table.name}: {', '.join(others)}.")
        top, left = split_ref(table.ref.split(":")[0])
        texts[table.sheet_part], ref = _fill_sheet(text(table.sheet_part), top, left, list(columns), rows)
        texts[table.part] = _resize_table(text(table.part), ref, list(columns))
        refilled_sheets.add(table.sheet)
    for name, value in (cells or {}).items():
        sheet, ref = book.where(name)
        if sheet in refilled_sheets:
            raise WorkbookError(f"The cell {name} is on {sheet}, which is filled in again.")
        texts[book.sheets[sheet]] = _set_cell(text(book.sheets[sheet]), ref, value)

    # Work every formula out again when the file is next opened.
    workbook = text("xl/workbook.xml")
    for name, value in (constants or {}).items():
        workbook = _set_constant(workbook, name, value)
    if re.search(r"<calcPr\b", workbook):
        workbook = re.sub(r"<calcPr\b([^>]*?)\s*(/?)>", _full_calc_on_load, workbook, count=1)
    else:
        workbook = re.sub(r"(</sheets>(?:\s*<definedNames>.*?</definedNames>)?)", r'\1<calcPr fullCalcOnLoad="1"/>',
                          workbook, count=1, flags=re.S)
    texts["xl/workbook.xml"] = workbook

    # The list of cells with formulas, in the order Excel last worked them out. Excel makes it again; an
    # out-of-date one can make it say the file needs repairing.
    if "xl/calcChain.xml" in files:
        del files["xl/calcChain.xml"]
        texts["xl/_rels/workbook.xml.rels"] = re.sub(
            r'<Relationship\b[^>]*?Type="[^"]*/calcChain"[^>]*/>', "", text("xl/_rels/workbook.xml.rels"))
        texts["[Content_Types].xml"] = re.sub(
            r'<Override\b[^>]*?PartName="/xl/calcChain\.xml"[^>]*/>', "", text("[Content_Types].xml"))

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for info in book.zip.infolist():
            if info.filename not in files:
                continue
            content = texts[info.filename].encode("utf-8") if info.filename in texts else files[info.filename]
            new = zipfile.ZipInfo(info.filename, info.date_time)
            new.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(new, content)
    return out.getvalue()


def _set_constant(workbook: str, name: str, value: str) -> str:
    """workbook.xml with the name standing for the text `value` (a definedName, as Excel writes ="text")."""
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", name):
        raise WorkbookError(f"{name} can't be a name in a workbook.")
    element = f'<definedName name="{name}">{_escaped(chr(34) + value.replace(chr(34), chr(34) * 2) + chr(34))}</definedName>'
    pattern = re.compile(rf'<definedName name="{re.escape(name)}"(?:\s[^>]*)?>.*?</definedName>', re.S | re.I)
    if pattern.search(workbook):
        return pattern.sub(lambda _: element, workbook, count=1)
    if "<definedNames>" in workbook:
        return workbook.replace("<definedNames>", "<definedNames>" + element, 1)
    return re.sub(r"(</sheets>)", lambda m: m[1] + f"<definedNames>{element}</definedNames>", workbook, count=1)


def _full_calc_on_load(found: re.Match) -> str:
    attributes = re.sub(r'\s*fullCalcOnLoad="[^"]*"', "", found[1])
    return f'<calcPr{attributes} fullCalcOnLoad="1"/>'


def _fill_sheet(xml: str, top: int, left: int, columns: list[str], rows: Sequence[Sequence[Any]]) -> tuple[str, str]:
    """The sheet with only the table on it, with these columns and rows; and the cells the table now covers."""
    start = xml.find("<sheetData")
    if start < 0:
        raise WorkbookError("A sheet has no cells part.")
    opening_end = xml.index(">", start)
    if xml[opening_end - 1] == "/":
        end = opening_end + 1
        old = ""
    else:
        end = xml.index("</sheetData>", start) + len("</sheetData>")
        old = xml[opening_end + 1:end - len("</sheetData>")]

    heading_styles, row_styles = _styles(old, top), _styles(old, top + 1)
    column_styles = _column_styles(xml)
    parts = []
    cells = [_cell_xml(f"{column_letter(left + i)}{top}", name, heading_styles.get(left + i))
             for i, name in enumerate(columns)]
    parts.append(f'<row r="{top}">{"".join(cells)}</row>')
    for n, row in enumerate(rows, start=top + 1):
        if len(row) != len(columns):
            raise WorkbookError(f"Row {n} has {len(row)} values, but the table has {len(columns)} columns.")
        cells = []
        for i, value in enumerate(row):
            column = left + i
            style = row_styles.get(column, column_styles.get(column))
            cells.append(_cell_xml(f"{column_letter(column)}{n}", cell_value(value), style))
        parts.append(f'<row r="{n}">{"".join(cells)}</row>')

    last_row = top + max(len(rows), 1)  # an Excel table has at least one row, even if it's empty
    ref = f"{column_letter(left)}{top}:{column_letter(left + len(columns) - 1)}{last_row}"
    xml = xml[:start] + "<sheetData>" + "".join(parts) + "</sheetData>" + xml[end:]
    xml = re.sub(r'<dimension ref="[^"]*"\s*/>', f'<dimension ref="{ref}"/>', xml, count=1)
    return xml, ref


def _styles(sheet_data: str, row: int) -> dict[int, str]:
    """Each column's style (its number in the workbook's list of styles) in a row, e.g. a date's format."""
    found = re.search(rf'<row\b[^>]*\br="{row}"[^>]*?(?:/>|>(.*?)</row>)', sheet_data, flags=re.S)
    if not found or not found[1]:
        return {}
    styles = {}
    for cell in re.finditer(r'<c\b([^>]*?)/?>', found[1]):
        ref, style = re.search(r'\br="([A-Z]+\d+)"', cell[1]), re.search(r'\bs="(\d+)"', cell[1])
        if ref and style:
            styles[split_ref(ref[1])[1]] = style[1]
    return styles


def _column_styles(xml: str) -> dict[int, str]:
    """Each column's own style, where it has one (<cols>), for a table that had no rows."""
    styles = {}
    for col in re.finditer(r"<col\b([^>]*?)/?>", xml):
        low, high, style = (re.search(rf'\b{a}="(\d+)"', col[1]) for a in ("min", "max", "style"))
        if low and high and style:
            for column in range(int(low[1]), min(int(high[1]), 16384) + 1):
                styles[column] = style[1]
    return styles


def _cell_xml(ref: str, value: Any, style: str | None) -> str:
    s = f' s="{style}"' if style else ""
    if value is None:
        return f'<c r="{ref}"{s}/>' if style else ""
    if isinstance(value, bool):
        return f'<c r="{ref}"{s} t="b"><v>{int(value)}</v></c>'
    if isinstance(value, (int, float, decimal.Decimal)):
        if isinstance(value, float) and not math.isfinite(value):
            return f'<c r="{ref}"{s}/>' if style else ""
        return f'<c r="{ref}"{s}><v>{value!r}</v></c>' if isinstance(value, float) else f'<c r="{ref}"{s}><v>{value}</v></c>'
    if isinstance(value, datetime.datetime):
        return f'<c r="{ref}"{s}><v>{(value - EXCEL_DAY_0) / datetime.timedelta(days=1)!r}</v></c>'
    if isinstance(value, datetime.date):
        return f'<c r="{ref}"{s}><v>{(value - EXCEL_DAY_0.date()).days}</v></c>'
    if isinstance(value, datetime.time):
        seconds = value.hour * 3600 + value.minute * 60 + value.second + value.microsecond / 1e6
        return f'<c r="{ref}"{s}><v>{seconds / 86400!r}</v></c>'
    text = str(value)
    if len(text) > MOST_TEXT:
        raise WorkbookError(f"{ref} would have {len(text):,} characters, more than an Excel cell holds ({MOST_TEXT:,}).")
    return f'<c r="{ref}"{s} t="inlineStr"><is><t xml:space="preserve">{_escaped(text)}</t></is></c>'


def _escaped(text: str) -> str:
    """Text as an Excel file holds it: XML's own characters escaped, _xHHHH_ kept as typed, and a carriage
    return as Excel writes it."""
    text = ESCAPED.sub(lambda m: "_x005F" + m[0], text)
    return escape(text).replace("\r", "_x000D_")


def _set_cell(xml: str, ref: str, value: Any) -> str:
    """The sheet with the cell set to the value (keeping its format), or added if it's empty."""
    value = cell_value(value)
    found = re.search(rf'<c\b(?=[^>]*\br="{ref}")([^>]*?)(?:/>|>.*?</c>)', xml, flags=re.S)
    if found:
        style = re.search(r'\bs="(\d+)"', found[1])
        new = _cell_xml(ref, value, style[1] if style else None)
        return xml[:found.start()] + new + xml[found.end():]

    row_number, column = split_ref(ref)
    new = _cell_xml(ref, value, None)
    row = re.search(rf'<row\b[^>]*\br="{row_number}"[^>]*?(/?)>', xml)
    if row and row[1]:  # an empty row: <row r="5"/>
        return xml[:row.start()] + row[0][:-2] + ">" + new + "</row>" + xml[row.end():]
    if row:
        end = xml.index("</row>", row.end())
        for cell in re.finditer(r'<c\b[^>]*\br="([A-Z]+)\d+"', xml[row.end():end]):
            if split_ref(cell[1] + "1")[1] > column:
                at = row.end() + cell.start()
                return xml[:at] + new + xml[at:]
        return xml[:end] + new + xml[end:]
    for later in re.finditer(r'<row\b[^>]*\br="(\d+)"', xml):
        if int(later[1]) > row_number:
            return xml[:later.start()] + f'<row r="{row_number}">{new}</row>' + xml[later.start():]
    if "<sheetData/>" in xml:
        return xml.replace("<sheetData/>", f'<sheetData><row r="{row_number}">{new}</row></sheetData>', 1)
    return xml.replace("</sheetData>", f'<row r="{row_number}">{new}</row></sheetData>', 1)


def _resize_table(xml: str, ref: str, columns: list[str]) -> str:
    """The table covering `ref`, with these columns (keeping each existing column's own details)."""
    xml = re.sub(r'(<table\b[^>]*?\bref=")[^"]*(")', rf"\g<1>{ref}\2", xml, count=1)
    # Filtering or sorting the rows that were there means nothing for the new ones.
    xml = re.sub(r"<autoFilter\b([^>]*?)(?:/>|>.*?</autoFilter>)",
                 lambda m: "<autoFilter" + re.sub(r'\bref="[^"]*"', f'ref="{ref}"', m[1]) + "/>", xml, count=1, flags=re.S)
    xml = re.sub(r"<sortState\b.*?(?:/>|</sortState>)", "", xml, flags=re.S)

    existing = {}
    for column in re.finditer(r"<tableColumn\b[^>]*?(?:/>|>.*?</tableColumn>)", xml, flags=re.S):
        name = re.search(r'\bname="([^"]*)"', column[0])
        ids = re.search(r'\bid="(\d+)"', column[0])
        existing[_unescaped(_xml_unescaped(name[1])).casefold()] = (column[0], int(ids[1]))
    if [k for k in existing] == [c.casefold() for c in columns]:
        return xml
    next_id = max((i for _, i in existing.values()), default=0) + 1
    new = []
    for name in columns:
        if name.casefold() in existing:
            new.append(existing[name.casefold()][0])
        else:
            new.append(f'<tableColumn id="{next_id}" name={_attribute(name)}/>')
            next_id += 1
    return re.sub(r"<tableColumns\b.*?</tableColumns>",
                  lambda _: f'<tableColumns count="{len(columns)}">{"".join(new)}</tableColumns>', xml, count=1, flags=re.S)


def _xml_unescaped(text: str) -> str:
    return text.replace("&lt;", "<").replace("&gt;", ">").replace("&quot;", '"').replace("&apos;", "'").replace("&amp;", "&")


def _attribute(text: str) -> str:
    return '"' + escape(_escaped(text), {'"': "&quot;", "\n": "_x000a_"}) + '"'
