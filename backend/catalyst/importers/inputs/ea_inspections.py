"""The EA's inspections of farms: EA Inspection Figures and EA Inspection Actions.

The Environment Agency's regulatory enforcement data for North Devon's farms,
from October 2020 to August 2026, which the Biosphere asked for in a Freedom of
Information request in October 2026 ("EA Regulatory Enforcement.xlsx"). It's
all added up for each operational catchment (no farm is named), on two sheets:
EA Inspection KPIs, a row per figure (inspections, farms, non-compliance rates,
enforcement actions), and EA Inspection Actions, a row per kind of action asked
for, with their total. The original Power BI dashboard read both sheets as they
are, for its EA Inspections tab.

Each row is for an operational catchment, not a waterbody, so the tables are
kept by location: a row goes to each location with a waterbody in that
operational catchment. Its rows are kept as they came. Which of the tab's
tables a figure is in is decided when the dashboards are published
(catalyst.publish.figures).
"""

from __future__ import annotations

from catalyst.importers.excel import FileRow

from .common import Input, SourceRow, Step, count, number

FIGURES, ACTIONS = "EA Inspection KPIs", "EA Inspection Actions"
TABLES = {FIGURES: "ea_inspection_figures", ACTIONS: "ea_inspection_actions"}
AREA, METRIC, ACTION, VALUE = "Operational Catchment", "Metric", "Action", "Value"
NAMES = {FIGURES: METRIC, ACTIONS: ACTION}  # the column naming each sheet's rows


def work_out(rows: list[SourceRow], problems: list[str], notes: list[str]) -> dict[str, list[FileRow]]:
    tables: dict[str, list[FileRow]] = {table: [] for table in TABLES.values()}
    seen: dict[tuple, int] = {}
    for row in rows:
        heading = NAMES[row.sheet]
        name = row.cells.get(heading)
        if name is None:
            problems.append(f"{row.where}: {heading} is empty.")
            continue
        key = (row.sheet, row.location_id, row.area, str(name).casefold())
        if key in seen:
            problems.append(f"{row.sheet}: rows {seen[key]} and {row.line} are both {name} for {row.area}.")
            continue
        seen[key] = row.line
        if row.sheet == FIGURES:
            value = number(row, VALUE, problems)
        else:
            value, text = count(row, VALUE, problems, blank=None)
            if text is not None:
                problems.append(f"{row.where}, {VALUE}: {text!r} isn't a number.")
        tables[TABLES[row.sheet]].append(FileRow(row.line, {
            "location_id": row.location_id, "operational_catchment": row.area, NAMES[row.sheet].lower(): str(name),
            "value": value,
        }))
    return tables


EA_INSPECTIONS = Input(
    name="ea_inspections",
    title="EA inspections of farms",
    provider="The Environment Agency, for a Freedom of Information request from the Biosphere in October 2026",
    file="EA Regulatory Enforcement.xlsx",
    sheet=FIGURES,
    headings=(AREA, METRIC, VALUE),
    more_sheets={ACTIONS: (AREA, ACTION, VALUE)},
    table_sheets={"ea_inspection_actions": ACTIONS},
    waterbody_heading=AREA,
    by_operational_catchment=True,
    one_row_each=False,
    query=f"{FIGURES} and {ACTIONS}",
    match=f"Relationships {FIGURES}[Operational Catchment] and {ACTIONS}[Operational Catchment] to "
          "WFD_2022_NDevon[features.properties.operational_catchment]",
    steps={
        "ea_inspection_figures": (
            Step(("metric", "value"), (METRIC, VALUE),
                 "As they are: a row per figure. The tab shows a figure with \"enforcement\" in its name under "
                 "Enforcement, one with \"compliance\" under Compliance, and the rest under Inspections, A to Z.",
                 f"The EA Inspections tab's tables Inspections, Compliance and Enforcement: Sum({FIGURES}[Value]) by "
                 f"{FIGURES}[Metric], each filtered to its figures"),
        ),
        "ea_inspection_actions": (
            Step(("action", "value"), (ACTION, VALUE),
                 "As they are: a row per kind of action, and Total. The tab lists them A to Z, with Total last.",
                 f"The EA Inspections tab's table Enforcement actions: Sum({ACTIONS}[Value]) by {ACTIONS}[Action]"),
        ),
    },
    work_out=work_out,
)
