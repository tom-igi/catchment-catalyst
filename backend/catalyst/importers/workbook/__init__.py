"""The workbooks: Catchment data holds every table that isn't downloaded, with the files they're worked out
from and the formulas that work them out; EA classification facts holds EA Scores and EA Thresholds, the same
way (see ONE-WORKBOOK-PLAN.md). The workbook is the master copy: download it, change it in Excel, upload it.

- layout.py    what's where: each input's sheets, and each table's sheet
- upload.py    reads an uploaded workbook, checks it, and compares its tables with the database's
- download.py  the master (the last approved upload), with its grey (downloaded) sheets filled in again
- xlsx.py      reads a workbook Excel has saved, and fills its grey sheets in again inside the file, without
               saving it through openpyxl, which damages Excel 365's newer formulas
- formulas.py  formulas as Excel shows them, and as its files hold them
- first.py     makes the first workbook, from the files last uploaded on their own (before the workbooks)
- working.py   the first workbook's working (yellow) and worked out (green) sheets: its formulas
- write.py     makes a new workbook, with XlsxWriter: the About sheet, and each kind of sheet in its colour
- excel/       checks a workbook in Excel itself, on a Windows machine with Excel (not in Docker)
"""
