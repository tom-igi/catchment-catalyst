"""The trial workbook (ONE-WORKBOOK-PLAN.md, step 1), and how it's filled in again.

A small workbook with one sheet of each kind: an input (blue, with its yellow Catchment ID column), a
worked out table (green, with FILTER, XLOOKUP, LET, IFS and spills), a typed in table (orange) and a
downloaded one (grey), and the About sheet's cells. Excel opened and saved what this makes, as
fixtures/workbook/trial.xlsx, and what `refill` made of that, as fixtures/workbook/trial-<how>.xlsx. The
tests read those files, as Excel can't run in Docker.

To make the files again (Excel only runs on Windows, so the second step runs outside Docker):

    docker compose run --rm -v "$PWD/backend/tests/fixtures/workbook:/out" --entrypoint python test \\
        -m tests.workbook_trial make /out/trial-new.xlsx
    backend/catalyst/importers/workbook/excel/check backend/tests/fixtures/workbook/trial-new.xlsx \\
        backend/tests/fixtures/workbook/trial.xlsx
    docker compose run --rm -v "$PWD/backend/tests/fixtures/workbook:/out" --entrypoint python test \\
        -m tests.workbook_trial refill /out/trial.xlsx /out
    (then check each trial-<how>-new.xlsx in Excel as above, saving it as trial-<how>.xlsx; and the same for
    make-errors, saved as errors.xlsx)
"""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

from catalyst.importers.workbook import xlsx
from catalyst.importers.workbook.write import DOWNLOADED_AS_OF, Column, NewWorkbook

CATCHMENTS = [
    ("GB108050008080", "West Okement", datetime.datetime(2026, 11, 3, 9, 30)),
    ("GB108050014460", "Langham Lake", datetime.datetime(2026, 11, 3, 9, 30)),
    ("GB108050014340", "Lower Little River Dart", datetime.datetime(2026, 11, 3, 9, 30)),
]
# The livestock densities, per km²: the last isn't one of the catchments until it's added (see REFILLS).
APHA = [
    ("West Okement", 2.5, None),
    ("Langham Lake", 29.67, 41.4),
    ("Bradwell Stream ", 44.55, 146.38),
    ("Lower Little River Dart", 62.1, 88.0),
]
DOWNLOADED = "2026-12-02 10:00"

# How the grey Catchments table is filled in again, each checked in Excel: its columns, rows, and the time.
REFILLS = {
    # A catchment more: Bradwell Stream's row on the input now has a waterbody.
    "grown": (("id", "name", "imported_at"), [
        *CATCHMENTS, ("GB108050014310", "Bradwell Stream", datetime.datetime(2026, 12, 2, 15, 45, 12))],
        "2026-12-02 15:45"),
    # A catchment fewer.
    "shrunk": (("id", "name", "imported_at"), CATCHMENTS[:2], "2026-12-02 16:00"),
    # A column more, and one moved, as after a change to the database's table.
    "new-column": (("name", "id", "imported_at", "area_ha"), [
        (name, id_, at, area) for (id_, name, at), area in zip(CATCHMENTS, (1834.5, 912.25, 2210.0))],
        "2026-12-02 16:15"),
}


def make() -> bytes:
    book = NewWorkbook("Trial workbook", "A small workbook with a sheet of each kind, to try the file handling.")
    book.input(
        "APHA livestock", "APHA", "The livestock in each waterbody, from APHA.",
        ("Catchment Name", "Beef Density Per SqKm", "Dairy Density Per SqKm"), APHA,
        catchment_id='=XLOOKUP(TRIM([@[Catchment Name]]), Catchments[name], Catchments[id], "")',
    )
    matched = 'APHA[Catchment ID]<>""'
    book.worked_out("15 Livestock Pressure", "The nitrogen and phosphate from livestock.", (
        Column("catchment_id", f"=FILTER(APHA[Catchment ID], {matched})"),
        Column("nitrogen_load", f"=FILTER(APHA[Beef Density Per SqKm]*70 + APHA[Dairy Density Per SqKm]*110, {matched})",
               "Nitrogen from livestock, in kg per year per square kilometre"),
        Column("phosphate_load", f"=FILTER(APHA[Beef Density Per SqKm]*13 + APHA[Dairy Density Per SqKm]*23, {matched})"),
        Column("nitrogen_and_phosphate_load", "=B2# + C2#"),
        Column("pressure", '=LET(load, D2#, IFS(load>10000, "Very High", load>5000, "High", load>1000, "Medium", '
                           'TRUE, "Low"))'),
        Column("catchment_name", "=XLOOKUP(A2#, Catchments[id], Catchments[name])"),
    ))
    book.typed_in("11 River Status Text", "RiverStatusText", "Why each river is failing, typed in.", (
        Column("catchment_id", number_format="@"), Column("why_failing"),
    ), [("GB108050008080", "Run-off from fields"), ("GB108050014460", "=Not a formula, as it was typed")])
    book.downloaded("1 Catchments", "Catchments", "Every waterbody, from the EA.", (
        Column("id", number_format="@"), Column("name", number_format="@"),
        Column("imported_at", number_format="yyyy-mm-dd hh:mm"),
    ), CATCHMENTS)
    return book.finish(made_from_upload=47, downloaded_as_of=DOWNLOADED,
                       new_file=["Paste it over the old one."], uploading=["Save it, and upload it."])


def make_errors() -> bytes:
    """A worked out sheet whose formulas show Excel errors: a value typed where a column spills (#SPILL!),
    a pressure with no band (#N/A) and a division by 0 (#DIV/0!). Saved by Excel as errors.xlsx."""
    book = NewWorkbook("Errors", "Formulas that show Excel errors.")
    book.downloaded("1 Catchments", "Catchments", "Every waterbody.", (Column("id"), Column("name")),
                    [(id_, name) for id_, name, _ in CATCHMENTS])
    book.worked_out("15 Livestock Pressure", "Errors.", (
        Column("catchment_id", "=Catchments[id]"),
        Column("pressure", '=IFS(Catchments[name]="West Okement", "Low", Catchments[name]="Langham Lake", "High")'),
        Column("share", "=1/(ROW(Catchments[id])-3)"),
    ))
    book.book.get_worksheet_by_name("15 Livestock Pressure").write_string(3, 0, "Typed over")
    return book.finish(made_from_upload="", downloaded_as_of=DOWNLOADED)


def refill(saved: bytes, how: str) -> bytes:
    columns, rows, downloaded = REFILLS[how]
    return xlsx.refill(saved, tables={"Catchments": (columns, rows)}, cells={DOWNLOADED_AS_OF: downloaded})


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["make", out]:
            Path(out).write_bytes(make())
        case ["make-errors", out]:
            Path(out).write_bytes(make_errors())
        case ["refill", saved, folder]:
            for how in REFILLS:
                Path(folder, f"trial-{how}-new.xlsx").write_bytes(refill(Path(saved).read_bytes(), how))
        case _:
            sys.exit(__doc__)
