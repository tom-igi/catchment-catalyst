"""Importers: the code that fills the tables.

- api/       tables downloaded from an outside service's API, e.g. catchments from
             the EA's Catchment Data Explorer. One module per source.
- workbook/  every other table, from the two Excel workbooks uploaded in the admin
             page: Catchment data, and EA classification facts. Each workbook has
             the files we're sent (blue sheets), the formulas that work the tables
             out from them (yellow and green), and the tables typed in (orange).
- excel/     what both use: each table as an Excel file (its download), and
             comparing a table's new rows with its rows now, then replacing them.

schema.yaml says which fills each table (`filled_by: api` or `workbook`).
"""
