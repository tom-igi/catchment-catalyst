"""Waterbody Lookup: Waterbody Figures, one row per waterbody.

The original Power BI dashboard's central table (Waterbody Lookup.xls), typed
up by the North Devon Biosphere: one row per waterbody. Only what nothing else
has is kept: its 2025 ecological class, its river system, its number of farms,
its properties on public and private sewerage, and its main pressure (River
Status's Main pressure box, since December 2026).

The rest isn't read: its area, river length and rivers up and downstream come
from the EA (Catchments), and its ranking is worked out when the dashboards
are published (catalyst.publish.figures), from the EA's facts and
classifications, as the Biosphere's EA Standardised Scoring workbook did.
"""

from __future__ import annotations

from catalyst.importers.excel import FileRow

from .common import Input, SourceRow, Step, count

ID, CLASS, SYSTEM = "WBID", "ecological_class", "River System"
FARMS, PUBLIC, PRIVATE = "FARMS", "SWW Sewerage", "Private Sewerage"
PRESSURE = "Main pressure"
TABLE = "waterbody_figures"  # the one table it fills
CLASS_YEAR = 2025  # the year of its ecological class: the EA's cycle 4 classification
CLASSES = ("High", "Good", "Moderate", "Poor", "Bad")  # the ecological classes it can be (any case)


def work_out(rows: list[SourceRow], problems: list[str], notes: list[str]) -> dict[str, list[FileRow]]:
    lookup = []
    for row in rows:
        ecological_class = _ecological_class(row, problems)
        system, pressure = row.cells.get(SYSTEM), row.cells.get(PRESSURE)
        lookup.append(FileRow(row.line, {
            "catchment_id": row.catchment_id,
            "ecological_class_year": CLASS_YEAR if ecological_class else None,
            "ecological_class": ecological_class,
            "river_system": str(system) if system is not None else None,
            "number_of_farms": _whole(row, FARMS, problems, notes),
            "public_sewerage_properties": _whole(row, PUBLIC, problems, notes),
            "private_sewerage_properties": _whole(row, PRIVATE, problems, notes),
            "main_pressure": str(pressure) if pressure is not None else None,
        }))
    return {TABLE: lookup}


def _ecological_class(row: SourceRow, problems: list[str]) -> str | None:
    """One of the EA's five, written as the dashboard's colours and counts expect (a typo would colour the map grey
    and count as a class of its own), or None if it's blank."""
    status = row.cells.get(CLASS)
    if status is None:
        return None
    known = {name.casefold(): name for name in CLASSES}.get(str(status).strip().casefold())
    if known is None:
        problems.append(f"{row.where}, {CLASS}: {status!r} isn't one of {', '.join(CLASSES[:-1])} or {CLASSES[-1]}.")
    return known


def _whole(row: SourceRow, heading: str, problems: list[str], notes: list[str]) -> int | None:
    """A whole number, or None if it's blank. Text (e.g. N/A) is left empty too, with a note in the preview, so a
    waterbody doesn't lose its figure without anyone seeing why."""
    value, text = count(row, heading, problems, blank=None)
    if text is not None:
        notes.append(f"{row.where}, {heading}: {text!r} isn't a number, so it's left empty.")
    return value


STEPS = {
    TABLE: (
        Step(
            ("ecological_class_year",), (CLASS,),
            f"{CLASS_YEAR}, where it has an ecological class: the year of the lookup's classes (the EA's cycle 4 "
            "classification).",
            "The measure Waterbody Lookup[ClassECO2025]",
        ),
        Step(
            ("ecological_class",), (CLASS,),
            f"As typed. The EA's Catchment Data Explorer doesn't have {CLASS_YEAR} yet, so the maps, the class counts, "
            f"the ranking and {CLASS_YEAR} in EA Ecological Classification use this (2019 and 2022 still come from EA "
            "Classifications).",
            "Waterbody Lookup[ecological_class]: the map's colours, and the measure ClassECO2025 in the EA Ecological "
            "Classification card",
        ),
        Step(
            ("river_system",), (SYSTEM,),
            "As typed, for River Information. Its area, river length and rivers up and downstream come from the EA.",
            "Waterbody Lookup[River System], shown by the measure Waterbody Lookup[Value] in the River Info table",
        ),
        Step(
            ("number_of_farms",), (FARMS,),
            "As typed. Where it's blank, it's left empty, so no number is shown.",
            "Waterbody Lookup[FARMS], shown by the measure Number of Farms",
        ),
        Step(
            ("public_sewerage_properties", "private_sewerage_properties"), (PUBLIC, PRIVATE),
            "As typed. Private sewerage per hectare, the Private Sewage tile, is worked out when publishing.",
            "Waterbody Lookup[SWW Sewerage] and [Private Sewerage], shown by the measures SWW Sewerage HTML and Sewerage HTML",
        ),
        Step(
            ("main_pressure",), (PRESSURE,),
            "As typed (e.g. Mix). Where it's blank, it's left empty: River Status shows N/A for a waterbody at Good.",
            "Waterbody Lookup[Main pressure], shown by the measure Main Pressure2 in the Main pressure card",
        ),
    ),
}

WATERBODY_LOOKUP = Input(
    name="waterbody_lookup",
    title="Waterbody Lookup",
    provider="The North Devon Biosphere, who keep it up to date by hand",
    file="Waterbody Lookup.xls",
    sheet="Waterbody Lookup",
    headings=(ID, CLASS, FARMS, PUBLIC, PRIVATE, SYSTEM, PRESSURE),
    waterbody_heading=ID,
    by_id=True,
    query="Waterbody Lookup",
    match="Waterbody Lookup is the central table: the others join to its WBID or water_body_name",
    steps=STEPS,
    work_out=work_out,
)
