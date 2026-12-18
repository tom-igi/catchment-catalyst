"""The EA's latest classification: EA Latest Classes, one row per waterbody.

The EA's classification of every river waterbody in England for its latest
year, as one file: "WFD River, Canal and SWT Water Bodies Cycle 4
Classification 2025" (WFD_River_Canal_and_SWT_Water_Bodies_Cycle_4_
Classification_2025.xlsx), from the EA's Data Services Platform. A row per
waterbody, with a column per element (e.g. INVERTEBRATES_CLASS). The original
Power BI dashboard read it as the "WFD 2025 Classifications" query, for the
EA Data page's 2025 Invertebrates row.

Only its year and invertebrates class are kept: the EA Data page's Catchment
Data Explorer results (EA Classifications) don't have this year yet. The
page's other statuses for that year (Biological quality elements and so on)
are worked out when the dashboards are published, from the facts and this
class, as the Power BI does (catalyst.publish.figures). Its ecological class
comes from the Waterbody Lookup, as on the Power BI.

The file covers all of England, so most of its rows are left out: only the
catchments in the Catchments table are kept.
"""

from __future__ import annotations

from typing import Any

from catalyst.importers.excel import FileRow

from .common import Input, SourceRow, Step

SHEET = "WFD 2025 Classifications"  # as the Biosphere named it; another name is found by its headings
ID, YEAR, INVERTEBRATES = "WATER_BODY_ID", "CLASSIFICATION_YEAR", "INVERTEBRATES_CLASS"
TABLE = "ea_latest_classes"
CLASSES = ("High", "Good", "Moderate", "Poor", "Bad")  # the classes it can be (any case)


def work_out(rows: list[SourceRow], problems: list[str], notes: list[str]) -> dict[str, list[FileRow]]:
    found = []
    for row in rows:
        year = _year(row.cells.get(YEAR))
        if year is None:
            problems.append(f"{row.where}, {YEAR}: {row.cells.get(YEAR)!r} isn't a year.")
            continue
        found.append(FileRow(row.line, {
            "catchment_id": row.catchment_id,
            "year": year,
            "invertebrates_class": _class(row, INVERTEBRATES, problems),
        }))
    return {TABLE: found}


def _year(value: Any) -> int | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return int(number) if number.is_integer() else None


def _class(row: SourceRow, heading: str, problems: list[str]) -> str | None:
    """One of the EA's five classes, written as the dashboard's colours expect, or None if it's blank."""
    value = row.cells.get(heading)
    if value is None or not str(value).strip():
        return None
    known = {name.casefold(): name for name in CLASSES}.get(str(value).strip().casefold())
    if known is None:
        problems.append(f"{row.where}, {heading}: {value!r} isn't one of {', '.join(CLASSES[:-1])} or {CLASSES[-1]}.")
    return known


EA_LATEST_CLASSIFICATION = Input(
    name="ea_latest_classification",
    title="EA latest classification",
    provider="The EA, who publish each year's classification of every waterbody in England",
    file="WFD_River_Canal_and_SWT_Water_Bodies_Cycle_4_Classification_2025.xlsx",
    sheet=SHEET,
    headings=(ID, YEAR, INVERTEBRATES),
    waterbody_heading=ID,
    by_id=True,
    query="WFD 2025 Classifications",
    match="Relationship WFD 2025 Classifications[WATER_BODY_ID] to Waterbody Lookup[WBID]",
    url="https://environment.data.gov.uk/dataset/0efd50a1-ce1a-4958-a414-198d32798204",
    steps={TABLE: (
        Step(
            ("year",), (YEAR,),
            "As it is (2025 in the cycle 4 file): the EA Data page's column its class goes in.",
            "None: the Power BI's 2025 column names its year in each measure (e.g. InvertsClass2025)",
        ),
        Step(
            ("invertebrates_class",), (INVERTEBRATES,),
            "As it is: High, Good, Moderate, Poor or Bad, or left empty where the EA has none. It's the EA Data "
            "page's Invertebrates status for that year, and counts towards that year's Biological quality elements. "
            "The file's other classes aren't kept: that year's other statuses are worked out when publishing, as on "
            "the original dashboard.",
            "The measure WFD 2025 Classifications[InvertsClass2025], in the EA Data table's 2025 column",
        ),
    )},
    work_out=work_out,
)
