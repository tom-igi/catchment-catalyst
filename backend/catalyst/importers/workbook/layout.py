"""What's where in the workbooks: each input's sheets, and the sheet and Excel table of each database table.

The server finds a workbook's sheets by these names when it's uploaded, so they mustn't be renamed in Excel.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import yaml

from catalyst.db import Schema

DIAGRAM = Path(__file__).parents[2] / "admin" / "diagram.yaml"  # each table's number
# A table's sheet is its number and title, but Excel's sheet names are at most 31 characters: these are shorter.
SHORTER = {"ea_rnags": "EA RNAGs", "phosphate_point_diffuse": "Phosphate Point or Diffuse"}


@dataclass(frozen=True)
class InputSheet:
    """A file sent to us (or one sheet of it), pasted into a blue sheet as an Excel table, and its working sheet."""
    input: str  # the name its file was uploaded under on its own before the workbooks (INPUT_TITLES), e.g. apha_livestock
    file_sheet: str | None  # the file's sheet it is (None: its first, or a CSV file)
    sheet: str  # the blue sheet, e.g. APHA livestock
    table: str  # its Excel table, e.g. APHA
    working: str  # its working sheet (yellow), e.g. APHA working
    fills: tuple[str, ...]  # the database tables worked out from it
    more_working: tuple[str, ...] = ()  # any more yellow sheets its working takes, e.g. EA scores working


CATCHMENT_DATA = (
    InputSheet("waterbody_lookup", "Waterbody Lookup", "Waterbody Lookup", "Lookup", "Waterbody Lookup working",
               ("waterbody_figures",)),
    InputSheet("apha_livestock", "Appendix 1 EIR2026_00630", "APHA livestock", "APHA", "APHA working", ("livestock", "livestock_pressure")),
    InputSheet("esme", None, "ESME", "ESME", "ESME working", ("esme_risk_levels",)),
    InputSheet("habitat", None, "Natural England habitats", "Habitats", "Habitats working", ("habitat_land_use",)),
    InputSheet("sagis_phosphate", "Phosphate Source breakdown", "SAGIS source breakdown", "SAGISSources",
               "SAGIS sources working", ("phosphate_sources",)),
    InputSheet("sagis_phosphate", "Phosphate Point vs Diffuse", "SAGIS point vs diffuse", "SAGISSplit",
               "SAGIS split working", ("phosphate_point_diffuse",)),
    InputSheet("water_company_plans", "Water Company Asset Plans", "Water UK plans", "WaterUK", "Water UK working",
               ("sewerage_improvements",)),
)


EA_FACTS = (
    InputSheet("ea_classification_facts", "Classification Data", "EA classification facts", "EAFacts", "EA working",
               ("ea_scores", "ea_thresholds"), ("EA measures", "EA scores working", "EA thresholds working")),
)

# Each input's file, as its uploads were called when it was uploaded on its own (until 3 December 2026). The first
# workbook is made from the last approved one (first.py).
INPUT_TITLES = {
    "waterbody_lookup": "Waterbody Lookup",
    "apha_livestock": "APHA livestock data",
    "esme": "ESME river waterbodies",
    "habitat": "Natural England habitats",
    "sagis_phosphate": "SAGIS phosphate sources",
    "water_company_plans": "Water UK storm overflow plans",
    "ea_classification_facts": "EA classification facts",
}


@dataclass(frozen=True)
class Layout:
    """One of the two workbooks."""
    name: str  # what its uploads are for (the uploads table's uploaded_to), and its tables' `workbook` in schema.yaml
    title: str  # its About sheet's title, and its file's name
    inputs: tuple[InputSheet, ...]
    ea: bool = False  # the EA classification facts workbook: its only grey sheet is Catchments
    summary: str = ""  # what's in it, in a line, for its box on the admin page

    def tables(self, schema: Schema) -> list[str]:
        """The database tables it fills (worked out or typed in: `workbook` in schema.yaml), by number."""
        return [t for t in _numbered(schema) if schema.metadata.tables[t].info.get("workbook") == self.name]

    def downloaded(self, schema: Schema) -> list[str]:
        """The downloaded tables it has (grey), by number: every numbered table that no workbook fills."""
        return ["catchments"] if self.ea else [t for t in _numbered(schema) if kind(schema, t) == "downloaded"]

    def colours(self, schema: Schema) -> dict[str, int]:
        """How many sheets of each colour it has (but its About sheet), e.g. {"blue": 7, ...}."""
        tables = [kind(schema, t) for t in self.tables(schema)]
        return {
            "blue": len(self.inputs),
            "yellow": sum(1 + len(i.more_working) for i in self.inputs),
            "green": tables.count("worked out"),
            "orange": tables.count("typed in"),
            "grey": len(self.downloaded(schema)),
        }

    def worked_out(self) -> list[str]:
        """The tables its formulas work out (green), each from one of its inputs."""
        return [t for i in self.inputs for t in i.fills]


CATCHMENT_DATA_BOOK = Layout(
    "catchment_data", "Catchment data", CATCHMENT_DATA,
    summary="The files we're sent, the working that turns them into the dashboard's tables, and what we type in.",
)
# Not ea_classification_facts: that was its source file's own uploads, before the workbooks.
EA_FACTS_BOOK = Layout(
    "ea_facts", "EA classification facts", EA_FACTS, ea=True,
    summary="The EA's classification facts, and the EA Data page's scores and thresholds worked out from them.",
)
WORKBOOKS = {layout.name: layout for layout in (CATCHMENT_DATA_BOOK, EA_FACTS_BOOK)}


@cache
def numbers() -> dict[str, int]:
    """Each table's number, as on the admin page and the numbered screenshots."""
    return yaml.safe_load(DIAGRAM.read_text(encoding="utf-8"))["numbers"]


def sheet_name(schema: Schema, table: str) -> str:
    """A database table's sheet: its number and title, e.g. 14 Livestock."""
    return f"{numbers()[table]} {SHORTER.get(table) or schema.metadata.tables[table].info['title']}"


def table_name(schema: Schema, table: str) -> str:
    """A typed-in or downloaded table's Excel table: its title without spaces, e.g. RiverStatusText."""
    words = re.findall(r"[A-Za-z0-9]+", schema.metadata.tables[table].info["title"])
    return "".join(word[0].upper() + word[1:] for word in words)


def kind(schema: Schema, table: str) -> str:
    """worked out (green), typed in (orange) or downloaded (grey). A workbook's table is worked out if one of its
    inputs fills it, and otherwise typed in."""
    info = schema.metadata.tables[table].info
    if info.get("filled_by") != "workbook":
        return "downloaded"
    layout = WORKBOOKS.get(info.get("workbook"))
    return "worked out" if layout is not None and table in layout.worked_out() else "typed in"


def check(schema: Schema) -> list[str]:
    """What's wrong between schema.yaml's `workbook`s, the layouts above and diagram.yaml's numbers, if anything."""
    problems = []
    tables = schema.metadata.tables
    for name, workbook in schema.workbook_tables.items():
        if workbook not in WORKBOOKS:
            problems.append(f"schema.yaml gives {name} the workbook {workbook}, which isn't one of the workbooks "
                            f"({', '.join(WORKBOOKS)})")
        if name not in numbers():
            problems.append(f"{name} is filled by a workbook, so it needs a number in diagram.yaml's numbers (its "
                            "sheet's name starts with it)")
    for layout in WORKBOOKS.values():
        for table in layout.worked_out():
            if table in tables and tables[table].info.get("workbook") != layout.name:
                problems.append(f"The {layout.title} workbook works out {table}, but schema.yaml doesn't say "
                                f"`filled_by: workbook` and `workbook: {layout.name}` for it")
    return problems


def _numbered(schema: Schema) -> list[str]:
    """The tables with a number (each a sheet in the workbooks), by number."""
    return sorted((t for t in numbers() if t in schema.metadata.tables), key=lambda t: numbers()[t])


COLOURS = {"worked out": "green", "typed in": "orange", "downloaded": "grey"}  # each kind of table's sheet
