"""APHA's livestock data: Livestock.

The Animal and Plant Health Agency (APHA) sends, on request, the number of
each kind of livestock in each waterbody and its density per square kilometre
(e.g. APHA Livestock Data Feb 2026.xlsx). The original Power BI dashboard read
it as the "APHA Livestock Data" query.

Only the numbers and densities are kept. Each density's rating and the
Livestock tile (the nitrogen and phosphate the livestock give) are worked out
when the dashboards are published, with Rating Bands and Livestock Factors.
"""

from __future__ import annotations

from dataclasses import dataclass

from catalyst.importers.excel import FileRow

from .common import Input, SourceRow, Step, count, number

NAME = "Catchment Name"


@dataclass(frozen=True)
class Animal:
    name: str  # as on the dashboard (the original's LivestockType table)
    number: str  # APHA's column: how many
    density: str  # APHA's column: how many per km²


ANIMALS = (
    Animal("Beef cattle", "Beef Population", "Beef Density Per SqKm"),
    Animal("Dairy cattle", "Dairy Population", "Dairy Density Per SqKm"),
    Animal("Pigs", "Total Pig Numbers", "Pig Density Per SqKm"),
    Animal("Sheep", "Total Sheep Numbers", "Sheep Density Per SqKm"),
    Animal("Poultry", "Total Poultry Numbers", "Poultry Per SqKm"),
)


def work_out(rows: list[SourceRow], problems: list[str], notes: list[str]) -> dict[str, list[FileRow]]:
    livestock = []
    for row in rows:
        for animal in ANIMALS:
            how_many, note = count(row, animal.number, problems)
            livestock.append(FileRow(row.line, {
                "catchment_id": row.catchment_id,
                "livestock": animal.name,
                "number": how_many,
                "number_note": note,
                "density": number(row, animal.density, problems, blank=0.0),
            }))
    return {"livestock": livestock}


NUMBERS = tuple(a.number for a in ANIMALS)
DENSITIES = tuple(a.density for a in ANIMALS)
STEPS = {
    "livestock": (
        Step(
            ("livestock",), (),
            "A row for each kind of livestock: " + ", ".join(a.name for a in ANIMALS) + ".",
            "DAX table LivestockType",
        ),
        Step(
            ("number", "number_note"), NUMBERS,
            "Each kind's number as APHA gives it, and 0 where it's blank. Where APHA gives a range instead, such as "
            "Less than 5, number is left empty and the range goes in number_note.",
            "DAX measure LivestockType[Total Number]",
        ),
        Step(
            ("density",), DENSITIES,
            "Each kind's number per km² as APHA gives it, and 0 where it's blank. Its rating, and the Livestock tile, "
            "are worked out when publishing.",
            "Power Query, APHA Livestock Data: step Custom1 (blanks replaced by 0)",
        ),
    ),
}

APHA_LIVESTOCK = Input(
    name="apha_livestock",
    title="APHA livestock data",
    provider="The Animal and Plant Health Agency (APHA), sent on request",
    file="APHA Livestock Data Feb 2026.xlsx",
    sheet="Appendix 1 EIR2026_00630",
    headings=(NAME, *(heading for a in ANIMALS for heading in (a.number, a.density))),
    waterbody_heading=NAME,
    query="APHA Livestock Data",
    match="Relationship Waterbody Lookup[water_body_name] to APHA Livestock Data[Catchment Name]",
    steps=STEPS,
    work_out=work_out,
)
