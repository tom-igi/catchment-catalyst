"""Natural England's habitats: Habitat & Land Use.

Each waterbody's area of each simplified habitat type (Farmland, Not Farmed,
Urban, Wetland, Woodland), from Natural England's habitat map, added up in GIS
(Nat Eng Simplified Habitat.csv, a row per waterbody per habitat). The original
Power BI dashboard read it as the "Nat Eng Simplified Habitat" query.

Only the areas are kept, as the file gives them (in m²). Each habitat's
hectares, its share of the waterbody's habitat areas and its relative coverage
are worked out when the dashboards are published, with Rating Bands.
"""

from __future__ import annotations

from catalyst.importers.excel import FileRow

from .common import Input, SourceRow, Step, number

NAME, HABITAT, AREA = "water_body_name", "Simplified_Habitat_Type", "SUM_SHAPE_Area"


def work_out(rows: list[SourceRow], problems: list[str], notes: list[str]) -> dict[str, list[FileRow]]:
    habitats, first_line = [], {}
    for row in rows:
        habitat = row.cells.get(HABITAT)
        if habitat is None:
            problems.append(f"Row {row.line}: {HABITAT} is empty.")
            continue
        key = (row.catchment_id, str(habitat).casefold())
        if key in first_line:
            problems.append(
                f"Rows {first_line[key]} and {row.line} are both for {habitat} in {row.cells.get(NAME)}. Each habitat "
                "can only appear once for a waterbody."
            )
            continue
        first_line[key] = row.line
        habitats.append(FileRow(row.line, {
            "catchment_id": row.catchment_id,
            "habitat": str(habitat),
            "area_m2": number(row, AREA, problems, blank=0.0),
        }))
    return {"habitat_land_use": habitats}


HABITAT_FILE = Input(
    name="habitat",
    title="Natural England habitats",
    provider="Natural England's habitat map (22/23), simplified to five habitat types and added up for each "
             "waterbody in GIS",
    file="Nat Eng Simplified Habitat.csv",
    sheet=None,
    headings=(NAME, HABITAT, AREA),
    waterbody_heading=NAME,
    one_row_each=False,
    query="Nat Eng Simplified Habitat",
    match="Relationship Nat Eng Simplified Habitat[water_body_name] to Waterbody Lookup[water_body_name]",
    steps={"habitat_land_use": (
        Step(
            ("habitat",), (HABITAT,),
            "A row for each habitat: Farmland, Not Farmed, Urban, Wetland or Woodland. Each can only appear once for a "
            "waterbody.",
            "Nat Eng Simplified Habitat[Simplified_Habitat_Type]",
        ),
        Step(
            ("area_m2",), (AREA,),
            "As it is, in m² (0 where it's blank). Its hectares, share and relative coverage are worked out when "
            "publishing.",
            "Nat Eng Simplified Habitat[SUM_SHAPE_Area]",
        ),
    )},
    work_out=work_out,
)
