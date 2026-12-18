"""Water UK's storm overflow plans: Sewerage Improvements.

Water UK's national storm overflows plan (National Plan Data - updated.xlsx,
from water.org.uk/overflows-plan): a row per storm overflow in England, with
the water company's planned improvements, the year they're due and the spills
a year expected afterwards. The original Power BI dashboard read it as the
"Water Company Asset Plans" query, matched it to waterbodies by name, and
showed each site's improvements list, predicted spills and year. Waterbody
names repeat across England, so here a row must also be in the waterbody's
management catchment.

In this file two headings are the wrong way round: "Spill improvements
planned?" holds the delivery year, and "Rainfall Improvement Target Delivery
Year" holds Y or blank. The original showed the first (as the year), and so
does this; if a later file puts the year under the right heading, that's used.

Three of its columns say whether the overflow is near a bathing water or a
shellfish water, or an ecological high priority site (Y or N; sometimes
Unknown for the last). They're kept as they are: the Sewerage Data page's
Priority Flags say Y where any of the waterbody's overflows does, as the
Power BI's Bathing water flag and the others do.

Each overflow keeps its own row, by Water UK's Unique ID. (The original's
table added up rows with the same site and improvements list, so two overflows
at one works showed as one row with their years added together.) Where a site
has several in a waterbody, the dashboard names each with its ID, e.g.
OKEHAMPTON STW (SWW0562).
"""

from __future__ import annotations

from catalyst.importers.excel import FileRow

from .common import Input, SourceRow, Step, count

SHEET = "Water Company Asset Plans"
ID, SITE, WATER_BODY, AREA = "Unique ID", "EA site name", "Water Body", "Management Catchment"
IMPROVEMENTS = "Improvements List"
PLANNED, DELIVERY = "Spill improvements planned?", "Rainfall Improvement Target Delivery Year"
SPILLS = "Predicted average annual spill frequency following scheme implementation where applicable"
BATHING = ("Does this discharge into or near a bathing water? (<1 km upstream in hydraulic continuity of coastal, "
           "5km upstream of inland)")
SHELLFISH = "Does this discharge into or near a shellfish water? (<1 km upstream in hydraulic continuity)"
ECOLOGICAL = ("Is this an ecological high priority site? (as defined in Annex 1 of the Storm Overflows Discharge "
              "Reduction Plan)")
FLAGS = {"bathing_water": BATHING, "shellfish_water": SHELLFISH, "ecological_priority": ECOLOGICAL}


def year(row: SourceRow) -> int | None:
    """The year the work is due: from the delivery year's column if it holds a year, otherwise (as in this file,
    whose headings are swapped) from the column headed Spill improvements planned?. None if neither does."""
    for heading in (DELIVERY, PLANNED):
        value, _ = count(row, heading, [], blank=None)  # Y, N or text isn't a year: no problem, just not this column
        if value is not None and 2000 <= value <= 2100:
            return value
    return None


def work_out(rows: list[SourceRow], problems: list[str], notes: list[str]) -> dict[str, list[FileRow]]:
    improvements, first_line = [], {}
    for row in rows:
        unique_id = row.cells.get(ID)
        if unique_id is None:
            problems.append(f"{row.where}: has no {ID}.")
            continue
        key = (row.catchment_id, str(unique_id))
        if key in first_line:
            problems.append(f"Rows {first_line[key]} and {row.line} are both {unique_id}.")
            continue
        first_line[key] = row.line
        spills, _ = count(row, SPILLS, problems, blank=None)
        site, text = row.cells.get(SITE), row.cells.get(IMPROVEMENTS)
        improvements.append(FileRow(row.line, {
            "catchment_id": row.catchment_id,
            "unique_id": str(unique_id),
            "site_name": str(site) if site is not None else None,
            "improvements": str(text) if text is not None else None,
            "completion_year": year(row),
            "predicted_spills_per_year": spills,
            **{column: _flag(row, heading) for column, heading in FLAGS.items()},
        }))
    return {"sewerage_improvements": improvements}


def _flag(row: SourceRow, heading: str) -> str | None:
    """A Y or N column as it is (Water UK writes Y, N or Unknown), or None if it's empty."""
    value = row.cells.get(heading)
    return str(value) if value is not None else None


WATER_COMPANY_PLANS = Input(
    name="water_company_plans",
    title="Water UK storm overflow plans",
    provider="Water UK's national storm overflows plan, a row per storm overflow in England",
    file="National Plan Data - updated.xlsx",
    sheet=SHEET,
    headings=(WATER_BODY, AREA, ID, SITE, IMPROVEMENTS, PLANNED, DELIVERY, SPILLS, BATHING, SHELLFISH, ECOLOGICAL),
    waterbody_heading=WATER_BODY,
    area_heading=AREA,
    one_row_each=False,
    query=SHEET,
    match=f"Relationship {SHEET}[Water Body] to Waterbody Lookup[water_body_name]",
    url="https://www.water.org.uk/overflows-plan",
    steps={"sewerage_improvements": (
        Step(
            ("unique_id", "site_name"), (ID, SITE),
            f"As they are: a row for each overflow. Where a site has several overflows into one waterbody, the "
            f"dashboard names each with its {ID}, e.g. OKEHAMPTON STW (SWW0562).",
            f"The Scorecard's table of {SHEET}: EA site name and Improvements List",
        ),
        Step(("improvements",), (IMPROVEMENTS,), "As it is.", f"{SHEET}[Improvements List]"),
        Step(
            ("completion_year",), (PLANNED, DELIVERY),
            f"The column headed {PLANNED}, which in this file holds the year (its heading and {DELIVERY}'s are the "
            f"wrong way round). If {DELIVERY} holds a year, that's used instead.",
            f"Sum({SHEET}[Spill improvements planned?]) in the Scorecard's table",
        ),
        Step(
            ("predicted_spills_per_year",), (SPILLS,), "As it is.",
            f"Sum({SHEET}[Predicted average annual spill frequency …]) in the Scorecard's table",
        ),
        Step(
            tuple(FLAGS), (BATHING, SHELLFISH, ECOLOGICAL),
            "As they are: Y or N (or Unknown). The page's Priority Flags say Y for each where any of the waterbody's "
            "overflows has Y, and otherwise N.",
            f"The measures {SHEET}[Bathing water flag], [Shellfish water flag] and [Ecological priority flag]: "
            "Y if COUNTROWS of the waterbody's rows with Y > 0, else N (the Priority Flags box)",
        ),
    )},
    work_out=work_out,
)
