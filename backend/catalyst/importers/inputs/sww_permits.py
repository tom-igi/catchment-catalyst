"""South West Water's treatment works and their phosphate permits: Treatment Works.

A workbook SWW sent the North Devon Biosphere in October 2026, "V2 with
Waterbody info North Devon Biosphere - Nutrient and Storm Overflows - with
permit levels.xlsx". Its sheet SWW Phosphate Limits has a row per sewage
treatment works (151): SWW's number and name for it, the phosphate limit on
its permit in AMP7, AMP8 and (being considered) AMP9, and the waterbody it
discharges into, which the Biosphere added. The original Power BI dashboard
read it as the "SWW Phosphate Limits" query, for the Sewerage Data page's
list of treatment works and their Phosphate Permits (mg/l).

Its rows are kept as they are. The limit the page shows (AMP8's, or AMP7's
where there's none for AMP8) is picked when the dashboards are published
(catalyst.publish.figures). Works with no Waterbody ID (those the Biosphere
marked Coastal Catchment) aren't in a waterbody, so they're left out, as they
aren't shown on the Power BI either.
"""

from __future__ import annotations

from catalyst.importers.excel import FileRow

from .common import Input, SourceRow, Step, count, number

SHEET = "SWW Phosphate Limits"
NUMBER, NAME, EXISTING = "WWTW NUMBER", "WWTW DESCRIPTION", "Existing in 2025"
AMP7_LIMIT, AMP8, AMP8_LIMIT, AMP9, AMP9_LIMIT = "AMP7 limit", "AMP8", "AMP8 limit", "AMP9", "AMP9 limit"
WATERBODY = "Waterbody ID"
TABLE = "treatment_works"


def work_out(rows: list[SourceRow], problems: list[str], notes: list[str]) -> dict[str, list[FileRow]]:
    works, first_line = [], {}
    for row in rows:
        works_number, text = count(row, NUMBER, problems, blank=None)
        name = row.cells.get(NAME)
        if works_number is None:
            problems.append(f"{row.where}, {NUMBER}: {text!r} isn't a number." if text else f"{row.where}: has no {NUMBER}.")
            continue
        if name is None:
            problems.append(f"{row.where}: has no {NAME}.")
            continue
        if works_number in first_line:
            problems.append(f"Rows {first_line[works_number]} and {row.line} are both works number {works_number}.")
            continue
        first_line[works_number] = row.line
        works.append(FileRow(row.line, {
            "catchment_id": row.catchment_id,
            "works_number": works_number,
            "works_name": str(name),
            "existing_in_2025": _text(row, EXISTING),
            "amp7_limit": number(row, AMP7_LIMIT, problems),
            "amp8_status": _text(row, AMP8),
            "amp8_limit": number(row, AMP8_LIMIT, problems),
            "amp9_status": _text(row, AMP9),
            "amp9_limit": number(row, AMP9_LIMIT, problems),
        }))
    return {TABLE: works}


def _text(row: SourceRow, heading: str) -> str | None:
    value = row.cells.get(heading)
    return str(value) if value is not None else None


SWW_PERMITS = Input(
    name="sww_permits",
    title="SWW phosphate permits",
    provider="South West Water, who sent the Biosphere its treatment works and their phosphate permits in October 2026",
    file="V2 with Waterbody info North Devon Biosphere - Nutrient and Storm Overflows - with permit levels.xlsx",
    sheet=SHEET,
    headings=(NUMBER, NAME, EXISTING, AMP7_LIMIT, AMP8, AMP8_LIMIT, AMP9, AMP9_LIMIT, WATERBODY),
    waterbody_heading=WATERBODY,
    by_id=True,
    one_row_each=False,
    query=SHEET,
    match=f"Relationship {SHEET}[Waterbody ID] to WFD 2025 Classifications[WATER_BODY_ID], and on to the Waterbody Lookup",
    steps={TABLE: (
        Step(("works_number", "works_name"), (NUMBER, NAME),
             "As they are: a row for each works. The page lists each waterbody's works by name.",
             f"The Sewerage Data page's table of {SHEET}[WWTW DESCRIPTION], headed Treatment works in catchment"),
        Step(("existing_in_2025",), (EXISTING,), "As it is (Yes, or empty). Not shown.", "Not used"),
        Step(("amp7_limit", "amp8_status", "amp8_limit"), (AMP7_LIMIT, AMP8, AMP8_LIMIT),
             "As they are, in mg/l. The page's Phosphate Permits (mg/l) shows each works with a limit: its AMP8 limit, "
             "or its AMP7 limit if it has none for AMP8.",
             f"The measure {SHEET}[Current Phosphate Limit]: COALESCE([AMP8 limit], [AMP7 limit])"),
        Step(("amp9_status", "amp9_limit"), (AMP9, AMP9_LIMIT), "As they are. Not shown yet.", "Not used"),
    )},
    work_out=work_out,
)
