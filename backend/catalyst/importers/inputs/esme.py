"""ESME: the indicators behind the Runoff, Modification, Invasive Species, Overheating and Running Dry tiles.

The Ecosystem Service Map Explorer (ESME), from Defra's Natural Capital and
Ecosystem Assessment programme and the EA, scores every river waterbody on
indicators of what its river and land can do (exported as
ESME_River_water_bodies_Phase_4_-8564305916099105313.csv). The original Power
BI dashboard read five of them, for five of its Risk Levels tiles.

Only ESME's values are kept. Each tile's level is worked out when the
dashboards are published, with Rating Values.
"""

from __future__ import annotations

from dataclasses import dataclass

from catalyst.importers.excel import FileRow

from .common import Input, SourceRow, Step, count

QUERY = "ESME_River_water_bodies_Phase_4_-8564305916099105313"  # the original's query (table) for it
TABLE = "esme_indicators"


@dataclass(frozen=True)
class Indicator:
    column: str  # ESME's column
    name: str  # ESME's name for it
    value: str  # the table's column for ESME's value
    tile: str  # the Risk Levels tile it's for
    score: bool = True  # a score from 1 to 5 (otherwise text, e.g. Shaded)


INDICATORS = (
    Indicator("aa_r1", "R1 River Habitat Quality Index", "habitat_quality", "Modification"),
    Indicator("wf_r24", "R24 Runoff and Infiltration", "runoff_and_infiltration", "Runoff"),
    Indicator("ws_r27", "R27 Abstraction sustainability", "abstraction_sustainability", "Running Dry"),
    Indicator("iv_r17", "R17 Invasive non-native species", "invasive_species_found", "Invasive Species", score=False),
    Indicator("wq_r10", "R10 River shade", "river_shade", "Overheating", score=False),
)


def work_out(rows: list[SourceRow], problems: list[str], notes: list[str]) -> dict[str, list[FileRow]]:
    found = []
    for row in rows:
        values = {"catchment_id": row.catchment_id}
        for indicator in INDICATORS:
            if indicator.score:
                value, text = count(row, indicator.column, problems, blank=None)
                if text is not None:
                    problems.append(f"Row {row.line}, {indicator.column}: {text!r} isn't a score from 1 to 5.")
            else:
                value = row.cells.get(indicator.column)
                value = str(value) if value is not None else None
            values[indicator.value] = value
        found.append(FileRow(row.line, values))
    return {TABLE: found}


def _step(indicator: Indicator) -> Step:
    kind = "a score from 1 to 5" if indicator.score else "as text"
    return Step(
        (indicator.value,), (indicator.column,),
        f"{indicator.name}, {kind}, as it is. The {indicator.tile} tile is worked out from it when publishing.",
        f"{QUERY}[{indicator.column}], read by the DAX measure {QUERY}[{indicator.tile}]",
    )


ESME = Input(
    name="esme",
    title="ESME river waterbodies",
    provider="The Ecosystem Service Map Explorer (ESME: Defra's Natural Capital and Ecosystem Assessment, with the EA), "
             "exported for the river waterbodies",
    file=QUERY + ".csv",
    sheet=None,
    headings=("WB_ID", *(indicator.column for indicator in INDICATORS)),
    waterbody_heading="WB_ID",
    by_id=True,
    query=QUERY,
    match=f"Relationship {QUERY}[WB_ID] to Waterbody Lookup[WBID]",
    steps={TABLE: tuple(_step(indicator) for indicator in INDICATORS)},
    work_out=work_out,
    url="https://experience.arcgis.com/experience/70114cd2e0464dfcb9b1426af826893d/page/Homepage",
)
