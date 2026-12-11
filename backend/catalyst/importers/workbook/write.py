"""Making a new workbook, with XlsxWriter: the About sheet, and a sheet of each kind in its colour.

XlsxWriter writes Excel 365's newer formulas properly, as openpyxl doesn't. It only makes new files: a
workbook that Excel has saved is filled in again with xlsx.refill, never made again here.

The kinds of sheet, each with its own colour (on its tab, and its headings):

- Input (blue): a file sent to us, as an Excel table, with a worked out (yellow) Catchment ID column on
  its right.
- Working (yellow): next to each input, the steps from it to the worked out tables, one column each: a short
  formula in row 2 that fills the rows below it. The server doesn't read it.
- Worked out (green): a database table's columns, each one formula in row 2 that fills the rows below, mostly
  picking up a working sheet's columns.
- Typed in (orange): a database table's rows, typed in, as an Excel table.
- Downloaded (grey): a database table's rows, filled in again on every download, as an Excel table.
"""

from __future__ import annotations

import io
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import xlsxwriter

from catalyst.importers.excel import cell_value

from .formulas import in_file


@dataclass(frozen=True)
class Kind:
    name: str  # as the About sheet says it
    colour: str  # the colour on its tab, and in the About sheet's list
    heading: str  # its headings' fill, a paler shade
    ink: str  # text in its colour, a darker shade that's easy to read
    meaning: str  # what it means, for the About sheet


INPUT = Kind(
    "Input", "#4472C4", "#DDEBF7", "#2F5597",
    "A file sent to us, pasted in as it came. The yellow column on its right is worked out: the waterbody "
    "each row is for, or blank if it isn't one of ours.",
)
WORKED_OUT = Kind(
    "Worked out", "#70AD47", "#E2EFDA", "#548235",
    "A table in the database, worked out from the inputs, mostly by picking up columns of their working "
    "sheets. Each column is one formula, in row 2, that fills the rows below it. Don't type over it: change "
    "the formula in row 2.",
)
TYPED_IN = Kind(
    "Typed in", "#ED7D31", "#FCE4D6", "#C55A11",
    "A table in the database, typed in. It goes into the database exactly as typed.",
)
DOWNLOADED = Kind(
    "Downloaded", "#A5A5A5", "#EDEDED", "#595959",
    "A table in the database that's downloaded from the EA, Ordnance Survey or River Obstacles. It's filled "
    "in again each time this workbook is downloaded, so formulas can use it. Changes to it are ignored.",
)
WORKING = Kind(
    "Working", "#FFC000", "#FFF2CC", "#806000",
    "The steps from an input to the worked out tables, next to the input: one column for each step, each one "
    "formula in row 2 that fills the rows below it. The yellow column on an input is working too. The server "
    "doesn't read it.",
)
KINDS = (INPUT, WORKING, WORKED_OUT, TYPED_IN, DOWNLOADED)

# The About sheet's cells the server reads and fills in, by their names in the workbook.
MADE_FROM_UPLOAD = "made_from_upload"
DOWNLOADED_AS_OF = "downloaded_data_as_of"
WORKED_OUT_AS_OF = "worked_out_with_data_as_of"


@dataclass(frozen=True)
class Column:
    """A column of a database table's sheet: its name in the database, its formula (on a worked out sheet),
    and what it holds (a note on its heading)."""
    name: str
    formula: str | None = None
    note: str | None = None
    number_format: str | None = None  # e.g. @ for text, yyyy-mm-dd for a date
    width: float | None = None  # on a working or worked out sheet, for long text; otherwise from its heading


@dataclass(frozen=True)
class Sheet:
    name: str
    kind: Kind
    holds: str  # for the About sheet's list of sheets


class NewWorkbook:
    """A new workbook. Add its sheets in order, then `finish` it for its bytes. The About sheet comes first."""

    def __init__(self, title: str, about: str):
        self.title, self.about_text = title, about
        self.buffer = io.BytesIO()
        self.book = xlsxwriter.Workbook(self.buffer, {
            "in_memory": True,
            "strings_to_formulas": False,  # text that starts with = stays text
            "strings_to_urls": False,
            "default_date_format": "yyyy-mm-dd hh:mm",
        })
        self.book.set_size(1600, 1000)
        self.sheets: list[Sheet] = []
        self.about = self.book.add_worksheet("About")
        self.about.set_tab_color("#FFFFFF")
        self._formats: dict[tuple, Any] = {}

    def format(self, **properties) -> Any:
        key = tuple(sorted(properties.items()))
        if key not in self._formats:
            self._formats[key] = self.book.add_format({"font_name": "Calibri", "font_size": 11, "valign": "top",
                                                       **properties})
        return self._formats[key]

    def heading(self, kind: Kind, wrap: bool = False) -> Any:
        return self.format(bold=True, bg_color=kind.heading, bottom=1, border_color="#808080", text_wrap=wrap)

    # --- The kinds of sheet --------------------------------------------------------------

    def input(self, sheet: str, table: str, holds: str, headings: Sequence[str], rows: Sequence[Sequence[Any]],
              catchment_id: str, widths: dict[str, float] | None = None, catchment_note: str | None = None) -> None:
        """A file sent to us, as the Excel table `table`, with a worked out Catchment ID column on its right
        (`catchment_id`: its formula, e.g. =XLOOKUP(TRIM([@Name]), Catchments[name], Catchments[id], ""))."""
        worksheet = self._add(sheet, INPUT, holds)
        if catchment_note:
            worksheet.write_comment(0, len(headings), catchment_note, {"x_scale": 2, "y_scale": 1.2})
        columns = [{"header": h, "header_format": self.heading(INPUT, wrap=True)} for h in headings]
        columns.append({"header": "Catchment ID", "header_format": self.heading(WORKING, wrap=True),
                        "formula": in_file(catchment_id)})
        data = [[cell_value(v) for v in row] for row in rows]
        worksheet.add_table(0, 0, max(len(data), 1), len(columns) - 1,
                            {"name": table, "columns": columns, "data": data, "style": None})
        for i, heading in enumerate([*headings, "Catchment ID"]):
            worksheet.set_column(i, i, (widths or {}).get(heading, 14))
        worksheet.set_row(0, 45)
        worksheet.freeze_panes(1, 0)

    def working(self, sheet: str, holds: str, columns: Sequence[Column]) -> None:
        """The steps from an input to the worked out tables: each column one formula in row 2 that fills the
        rows below it, named by its heading (e.g. Beef density)."""
        self._formulas(self._add(sheet, WORKING, holds), WORKING, columns)

    def rules(self, sheet: str, holds: str, tables: Sequence[tuple[str, Sequence[Column], Sequence[Sequence[Any]]]]) -> None:
        """Rules the working uses (yellow), each an Excel table of what's typed in, side by side with a column
        between them: (its name, its columns, its rows)."""
        worksheet = self._add(sheet, WORKING, holds)
        first = 0
        for table, columns, rows in tables:
            worksheet.add_table(0, first, max(len(rows), 1), first + len(columns) - 1, {
                "name": table, "style": None, "data": [[cell_value(v) for v in row] for row in rows],
                "columns": [{"header": c.name, "header_format": self.heading(WORKING)} for c in columns],
            })
            for i, column in enumerate(columns):
                if column.note:
                    worksheet.write_comment(0, first + i, column.note, {"x_scale": 2, "y_scale": 1.5})
                widest = max((len(str(row[i] if row[i] is not None else "")) for row in rows), default=0)
                worksheet.set_column(first + i, first + i, column.width or min(max(len(column.name) + 3, widest + 2, 8), 45))
            first += len(columns) + 1
        worksheet.freeze_panes(1, 0)

    def worked_out(self, sheet: str, holds: str, columns: Sequence[Column]) -> None:
        """A database table's columns, each one formula in row 2 that fills the rows below it."""
        self._formulas(self._add(sheet, WORKED_OUT, holds), WORKED_OUT, columns)

    def _formulas(self, worksheet: Any, kind: Kind, columns: Sequence[Column]) -> None:
        for i, column in enumerate(columns):
            worksheet.write_string(0, i, column.name, self.heading(kind))
            if column.note:
                worksheet.write_comment(0, i, column.note, {"x_scale": 2, "y_scale": 1.2})
            worksheet.write_dynamic_array_formula(1, i, 1, i, in_file(column.formula),
                                                  self.format(num_format=column.number_format) if column.number_format else None)
            worksheet.set_column(i, i, column.width or max(len(column.name) + 3, 14))
        worksheet.freeze_panes(1, 0)

    def typed_in(self, sheet: str, table: str, holds: str, columns: Sequence[Column], rows: Sequence[Sequence[Any]]) -> None:
        """A database table's rows, typed in, as the Excel table `table`."""
        self._table(self._add(sheet, TYPED_IN, holds), TYPED_IN, table, columns, rows)

    def downloaded(self, sheet: str, table: str, holds: str, columns: Sequence[Column], rows: Sequence[Sequence[Any]]) -> None:
        """A database table's rows, as the Excel table `table`, to be filled in again on every download."""
        self._table(self._add(sheet, DOWNLOADED, holds), DOWNLOADED, table, columns, rows)

    def _add(self, name: str, kind: Kind, holds: str) -> Any:
        worksheet = self.book.add_worksheet(name)
        worksheet.set_tab_color(kind.colour)
        self.sheets.append(Sheet(name, kind, holds))
        return worksheet

    def _table(self, worksheet: Any, kind: Kind, table: str, columns: Sequence[Column], rows: Sequence[Sequence[Any]]) -> None:
        data = [[cell_value(v) for v in row] for row in rows]
        worksheet.add_table(0, 0, max(len(data), 1), len(columns) - 1, {
            "name": table, "style": None, "data": data,
            "columns": [{"header": c.name, "header_format": self.heading(kind),
                         **({"format": self.format(num_format=c.number_format)} if c.number_format else {})}
                        for c in columns],
        })
        for i, column in enumerate(columns):
            if column.note:
                worksheet.write_comment(0, i, column.note, {"x_scale": 2, "y_scale": 1.2})
            widest = max((len(str(row[i] if row[i] is not None else "")) for row in data[:200]), default=0)
            worksheet.set_column(i, i, min(max(len(column.name) + 3, widest + 2, 10), 60),
                                 self.format(num_format=column.number_format) if column.number_format else None)
        worksheet.freeze_panes(1, 0)

    # --- The About sheet -----------------------------------------------------------------

    def finish(self, made_from_upload: int | str, downloaded_as_of: str, new_file: Sequence[str] = (),
               uploading: Sequence[str] = (), reading: Sequence[tuple[str, str]] = (),
               constants: dict[str, str] | None = None) -> bytes:
        """The workbook's bytes, with its About sheet written: what it is, the colours, its sheets, how to read
        the formulas (`reading`: each a word in them and what it means), how to put in a new file and upload it,
        and the cells the server reads. `constants`: names the workbook gives text (e.g. the downloaded data's
        fingerprints)."""
        about, f = self.about, self.format
        about.set_column(0, 0, 30)
        about.set_column(1, 1, 110)
        about.hide_gridlines(2)
        wrap = f(text_wrap=True)
        bold = f(bold=True)
        row = 0
        about.write_string(row, 0, self.title, f(bold=True, font_size=16))
        row += 1
        about.merge_range(row, 0, row, 1, self.about_text, wrap)
        about.set_row(row, 30)
        row += 2

        about.write_string(row, 0, "The colours", bold)
        row += 1
        for kind in KINDS:
            dark = kind in (INPUT, WORKED_OUT, TYPED_IN)
            about.write_string(row, 0, kind.name, f(bg_color=kind.colour, font_color="#FFFFFF" if dark else "#000000", bold=True))
            about.write_string(row, 1, kind.meaning, wrap)
            row += 1
        row += 1

        about.write_string(row, 0, "The sheets", bold)
        row += 1
        for sheet in self.sheets:
            about.write_url(row, 0, f"internal:'{sheet.name}'!A1", f(font_color=sheet.kind.ink, underline=1, bold=True),
                            string=sheet.name)
            about.write_string(row, 1, sheet.holds, wrap)
            row += 1
        row += 1

        if reading:
            about.write_string(row, 0, "Reading the formulas", bold)
            row += 1
            for word, meaning in reading:
                about.write_string(row, 0, word, f(font_name="Consolas", font_size=10))
                about.write_string(row, 1, meaning, wrap)
                row += 1
            row += 1

        for heading, steps in (("Putting in a new file", new_file), ("Uploading it", uploading)):
            if not steps:
                continue
            about.write_string(row, 0, heading, bold)
            row += 1
            for n, step in enumerate(steps, start=1):
                about.write_string(row, 0, f"{n}.", f(align="right"))
                about.write_string(row, 1, step, wrap)
                row += 1
            row += 1

        about.write_string(row, 0, "This copy", bold)
        row += 1
        cells = (
            (MADE_FROM_UPLOAD, "Made from upload", made_from_upload),
            (DOWNLOADED_AS_OF, "Downloaded data as of", downloaded_as_of),
        )
        for name, label, value in cells:
            about.write_string(row, 0, label)
            about.write(row, 1, value, f(align="left"))
            self.book.define_name(name, f"=About!$B${row + 1}")
            row += 1
        about.write_string(row, 0, "Worked out with data as of")
        # Its value until Excel works it out: not the time, so a file not yet opened in Excel is caught.
        about.write_formula(row, 1, f"=B{row}", f(align="left"), "")
        self.book.define_name(WORKED_OUT_AS_OF, f"=About!$B${row + 1}")
        row += 1
        about.write_string(
            row, 1, "If these two differ, the workbook hasn't been opened and saved in Excel since it was downloaded. "
            "Open it, click Enable Editing if Excel asks, save it, and then upload it.", f(text_wrap=True, italic=True))
        for name, value in (constants or {}).items():
            self.book.define_name(name, '="' + value.replace('"', '""') + '"')
        about.activate()
        self.book.close()
        return self.buffer.getvalue()
