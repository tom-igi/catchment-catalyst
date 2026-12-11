"""Tables as Excel files, and replacing a table's rows: the code the workbooks' uploads share.

- workbook.write_table: any table as an Excel file, for its download on the admin page.
- workbook.read_row and workbook.duplicates: a sheet's rows read back in, each value checked against its column,
  and its keys.
- replace.compare: new rows compared with the table's, for a preview of what will be added, changed and deleted.
- replace.replace: once approved, the table's rows are replaced with the new ones.

Until 3 December 2026 each table filled by Excel was also uploaded on its own (1 to 1), with this code.
The workbooks (catalyst.importers.workbook) fill them now.
"""

from .replace import Changed, Comparison, compare, key_columns, lock, replace
from .workbook import (FileRow, UploadError, cell_value, downloadable_columns, duplicates, read_row, show_value, type_label,
                       write_table)

__all__ = [
    "Changed", "Comparison", "FileRow", "UploadError", "cell_value", "compare", "downloadable_columns", "duplicates",
    "key_columns", "lock", "read_row", "replace", "show_value", "type_label", "write_table",
]
