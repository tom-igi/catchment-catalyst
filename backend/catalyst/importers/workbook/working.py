"""The working sheets (yellow) of the first Catchment data workbook, and the formulas of its worked out sheets
(green). They did what the source files' Python did (importers/inputs/, until 3 December 2026), one short step per
column: the rules it used are below.

Each input's function gives its working sheet's columns, and each table's columns worked out from them,
mostly picking up a working column. A working column's formula fills the rows below it ("spills"), and
the next step uses all of it as e.g. B2#.

Only first.py uses this, once: after that, the workbook is the master copy, and its formulas are changed in
Excel.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from typing import Any

from .layout import InputSheet
from .write import Column
from .xlsx import column_letter

Notes = dict[str, str | None]  # a table's columns -> what each holds (schema.yaml's descriptions)
Worked = dict[str, tuple[Column, ...]]  # each table worked out -> its columns

# --- The rules the formulas follow (the original Power BI dashboard's) --------------------------------------

# The Waterbody Lookup
CLASS_YEAR = 2025  # the year of its ecological class: the EA's cycle 4 classification
CLASSES = ("High", "Good", "Moderate", "Poor", "Bad")  # the ecological classes it can be (any case)
# Private sewerage rating, from private sewerage per hectare: the first it's below.
PRIVATE_RATING = ((0.1, "Very Low"), (0.15, "Low"), (0.3, "Medium"), (1.0, "High"))
HIGHEST_RATING = "Very High"


@dataclass(frozen=True)
class Indicator:
    """One of ESME's indicators, and its Risk Levels tile."""
    column: str  # ESME's column
    name: str  # ESME's name for it
    value: str  # the table's column for ESME's value
    level: str  # ...and for the risk level: the tile
    tile: str  # the tile's name on the dashboard
    levels: dict | None = None  # a category -> its level; None for a 1-5 score (SCORE_LEVELS)


SCORE_LEVELS = {5: "Very Low", 4: "Low", 3: "Medium", 2: "High", 1: "Very High"}
INDICATORS = (
    Indicator("aa_r1", "R1 River Habitat Quality Index", "habitat_quality", "modification", "Modification"),
    Indicator("wf_r24", "R24 Runoff and Infiltration", "runoff_and_infiltration", "runoff", "Runoff"),
    Indicator("ws_r27", "R27 Abstraction sustainability", "abstraction_sustainability", "running_dry", "Running Dry"),
    Indicator("iv_r17", "R17 Invasive non-native species", "invasive_species_found", "invasive_species",
              "Invasive Species", {"No": "Low", "One species": "High"}),
    Indicator("wq_r10", "R10 River shade", "river_shade", "overheating", "Overheating",
              {"No shade": "High", "Medium shade": "Medium", "Shaded": "Low"}),
)

# Natural England's habitats: relative coverage, from a habitat's share of the waterbody: (High at or above, Medium at
# or above).
COVERAGE = {
    "Farmland": (0.60, 0.40),
    "Not Farmed": (0.40, 0.08),
    "Urban": (0.06, 0.03),
    "Wetland": (0.20, 0.05),
    "Woodland": (0.20, 0.10),
}


@dataclass(frozen=True)
class Measure:
    """One of the EA Data page's measures (the original's DAX measures)."""
    name: str  # as on the EA Data page, and in EA Scores
    how: str  # how a year's facts make its value: "average" or "median"
    decimals: int
    rule: str  # how its status follows from its thresholds (STATUS_RULES, below)
    fixed: tuple[float, float, float, float] | None = None  # high, good, moderate, poor; or None to read the EA's
    boundary: tuple[str, str] | None = None  # (class item, unit) of the boundary facts its thresholds are


EA_YEARS = (2016, 2019, 2022, 2025)  # the years the original's EA Data page shows
LEVELS = ("high", "good", "moderate", "poor")  # each threshold is that level's lower boundary (upper, if lower is better)
BOUNDARIES = {"high": "High/Good", "good": "Good/Moderate", "moderate": "Moderate/Poor", "poor": "Poor/Bad"}
MEASURES = (
    Measure("Fish (EQR)", "average", 3, "at_or_above", (0.7, 0.4, 0.2, 0.03)),
    Measure("Inverts NTAXA (EQR)", "average", 3, "above", (0.8, 0.68, 0.56, 0.47)),
    Measure("Inverts ASPT (EQR)", "average", 3, "above", (0.97, 0.86, 0.72, 0.59)),
    Measure("Macrophytes Sub Element (EQR)", "average", 3, "above", (0.8, 0.6, 0.4, 0.2)),
    Measure("Phytobenthos Sub Element (EQR)", "average", 3, "above", (0.8, 0.6, 0.4, 0.2)),
    Measure("Ammonia (mg/l)", "median", 3, "below", boundary=("Ammonia (Phys-Chem)", "mg/l")),
    Measure("Dissolved Oxygen (%)", "median", 2, "above", boundary=("Dissolved oxygen", "% saturation")),
    Measure("Phosphate (mg/l)", "median", 3, "below", boundary=("Phosphate", "mg/l")),
    Measure("Temperature (C)", "median", 2, "below", boundary=("Temperature", "celsius")),
    Measure("pH Lower", "median", 2, "above", boundary=("pH Lower", "pH Unit")),
    Measure("pH Upper", "median", 2, "below", boundary=("pH Upper", "pH Unit")),
)


def heading_key(text: Any) -> str:
    """A heading as it's compared: no case, and spaces and line breaks made single spaces."""
    return " ".join(str(text if text is not None else "").split()).casefold()


class Steps:
    """A working sheet's columns, in order. Each is found by its heading: steps["Beef density"] is B2# (all
    the rows of the column that starts at B2), and steps.there("Beef density") is 'APHA working'!B2#."""

    def __init__(self, sheet: str, holds: str):
        self.sheet, self.holds = sheet, holds
        self.columns: list[Column] = []

    def add(self, heading: str, formula: str, note: str | None = None, width: float | None = None) -> None:
        self.columns.append(Column(heading, formula, note, width=width))

    def width(self, heading: str) -> float | None:
        return next(c.width for c in self.columns if c.name == heading)

    def __getitem__(self, heading: str) -> str:
        number = next(i for i, c in enumerate(self.columns, start=1) if c.name == heading)
        return f"{column_letter(number)}2#"

    def there(self, heading: str) -> str:
        return f"'{self.sheet}'!{self[heading]}"

    def picked(self, heading: str) -> str:
        """A green column's formula that picks up the working column."""
        return f"={self.there(heading)}"


class Source:
    """An input's Excel table, as formulas name it: its columns by their headings exactly as the file has them
    (found ignoring case, spaces and line breaks)."""

    def __init__(self, sheet: InputSheet, headings: Sequence[str]):
        self.sheet, self.table = sheet, sheet.table
        self.exact = {heading_key(h): h for h in headings}
        self.ours = f'{self.table}[Catchment ID]<>""'  # its rows for one of our waterbodies

    def __getitem__(self, heading: str) -> str:
        """e.g. APHA[Beef Density⏎Per SqKm]."""
        return f"{self.table}[{escaped(self.exact[heading_key(heading)])}]"

    def this_row(self, heading: str) -> str:
        """e.g. [@[Catchment⏎Name]], for the input's own Catchment ID column."""
        return f"[@[{escaped(self.exact[heading_key(heading)])}]]"

    def named(self, heading: str) -> str:
        """The heading on one line, for a note: e.g. Beef Density Per SqKm."""
        return " ".join(self.exact[heading_key(heading)].split())

    def catchment_ids(self) -> str:
        return f"=FILTER({self.table}[Catchment ID], {self.ours})"

    def picked(self, heading: str) -> str:
        """Its rows for our waterbodies. FILTER gives a blank as 0."""
        return f"=FILTER({self[heading]}, {self.ours})"

    def kept(self, heading: str) -> str:
        """Its rows for our waterbodies, with a blank kept blank."""
        column = self[heading]
        return f'=FILTER(IF({column}="", "", {column}), {self.ours})'

    def numbers(self, heading: str) -> str:
        """Its numbers for our waterbodies, with a blank or text (e.g. N/A) left blank."""
        column = self[heading]
        return f'=FILTER(IF(ISNUMBER({column}), {column}, ""), {self.ours})'


def escaped(heading: str) -> str:
    """A heading as a structured reference writes it: ' before [ ] # and '."""
    return "".join("'" + ch if ch in "[]#'" else ch for ch in heading)


def catchment_id(source: Source, heading: str, by_id: bool = False, area: str | None = None) -> str:
    """The formula of an input's Catchment ID column: the waterbody its row is for, by its name (or with
    `by_id`, its ID), or blank if it isn't one of ours. With `area`, the row's management catchment must be
    the waterbody's too, as waterbody names repeat across England."""
    if area:
        return (f"=XLOOKUP(TRIM({source.this_row(heading)}) & \" in \" & TRIM({source.this_row(area)}), "
                f'Catchments[name] & " in " & Catchments[management_catchment], Catchments[id], "")')
    return f'=XLOOKUP(TRIM({source.this_row(heading)}), Catchments[{"id" if by_id else "name"}], Catchments[id], "")'


BLANK = " A blank is left blank."
FILTERED = "Its rows for our waterbodies (with a Catchment ID), in the file's order."


# --- Waterbody Lookup: 13 Waterbody Figures -----------------------------------------------------------------

def waterbody_lookup(source: Source, notes: dict[str, Notes]) -> tuple[Steps, Worked]:
    work = Steps(source.sheet.working, "The steps from the Waterbody Lookup to 13 Waterbody Figures, one column each.")
    work.add("Catchment ID", source.catchment_ids(), "Each of our waterbodies in the lookup, in its order.")
    work.add("Ranking", source.numbers("Biosphere Ranking"),
             f"{source.named('Biosphere Ranking')}, as typed. A blank or text (e.g. N/A) is left blank.")
    work.add("Ecological class as typed", source.kept("ecological_class"), source.named("ecological_class") + "." + BLANK)
    classes = "{" + ";".join(f'"{c}"' for c in CLASSES) + "}"
    typed = work["Ecological class as typed"]
    work.add("Ecological class", f'=IF({typed}="", "", XLOOKUP(TRIM({typed}), {classes}, {classes}))',
             f"{', '.join(CLASSES[:-1])} or {CLASSES[-1]}, written as the dashboard expects. Anything else (e.g. a typo, "
             "Modrate) is #N/A, which stops the upload.")
    work.add("Ecological class year", f'=IF({work["Ecological class"]}="", "", {CLASS_YEAR})',
             f"{CLASS_YEAR}, where there's a class: the year of the lookup's classes (the EA's cycle 4).")
    work.add("Area (m²)", source.picked("Shape_Area"), source.named("Shape_Area") + ": the catchment's area in m².")
    area = work["Area (m²)"]
    work.add("Area (ha)", f'=IF({area}=0, "", {area}/10000)', "The area in hectares (m² ÷ 10,000), or blank if it's 0.")
    work.add("River length (m)", source.kept("River Length (m)"), source.named("River Length (m)") + "." + BLANK)
    length = work["River length (m)"]
    work.add("River length (km)", f'=IF({length}="", "", {length}/1000)', "The length in km (m ÷ 1,000).")
    for heading in ("River System", "Upstream Rivers", "Downstream Rivers"):
        work.add(heading[0] + heading[1:].lower(), source.kept(heading), "As typed." + BLANK, width=30)
    for heading, text in (("FARMS", "Farms"), ("SWW Sewerage", "Public sewerage"), ("Private Sewerage", "Private sewerage")):
        work.add(text, source.numbers(heading), f"{source.named(heading)}, as typed. A blank or text (e.g. N/A) is left blank.")
    private, hectares = work["Private sewerage"], work["Area (ha)"]
    work.add("Private sewerage per ha", f'=IFERROR({private}/{hectares}, "")',
             "Properties on private sewerage per hectare, or blank if either is blank.")
    per_ha = work["Private sewerage per ha"]
    bands = ", ".join(f'{per_ha}<{below:g}, "{name}"' for below, name in PRIVATE_RATING)
    work.add("Private sewerage rating", f'=IFS({per_ha}="", "", {bands}, TRUE, "{HIGHEST_RATING}")',
             "The Sewage (Private) tile in Risk Levels: the first band it's below.")

    note = notes["waterbody_figures"]
    picked = {
        "catchment_id": "Catchment ID", "ranking": "Ranking", "ecological_class_year": "Ecological class year",
        "ecological_class": "Ecological class", "catchment_area_ha": "Area (ha)", "river_length_km": "River length (km)",
        "river_system": "River system", "upstream_rivers": "Upstream rivers", "downstream_rivers": "Downstream rivers",
        "number_of_farms": "Farms", "public_sewerage_properties": "Public sewerage",
        "private_sewerage_properties": "Private sewerage", "private_sewerage_per_ha": "Private sewerage per ha",
        "private_sewerage_rating": "Private sewerage rating",
    }
    return work, {"waterbody_figures": tuple(Column(c, work.picked(h), note[c], width=work.width(h)) for c, h in picked.items())}


# --- APHA livestock: 14 Livestock, 15 Livestock Pressure ----------------------------------------------------

@dataclass(frozen=True)
class Livestock:
    """A kind of livestock in APHA's file."""
    name: str  # as on the dashboard
    short: str  # in the working sheet's headings, e.g. Beef density
    number: str  # APHA's column: how many
    density: str  # APHA's column: how many per km²
    medium: float  # density rating: Medium above this
    high: float  # ...and High above this
    nitrogen: float  # kg of nitrogen a year, for each one per km²
    phosphate: float  # kg of phosphate a year


KINDS = (  # as on the dashboard; APHA's columns; the density rating's bands; kg of nitrogen, phosphate a year
    Livestock("Beef cattle", "Beef", "Beef Population", "Beef Density Per SqKm", 30, 80, 70, 13),
    Livestock("Dairy cattle", "Dairy", "Dairy Population", "Dairy Density Per SqKm", 40, 100, 110, 23),
    Livestock("Pigs", "Pig", "Total Pig Numbers", "Pig Density Per SqKm", 30, 100, 20, 5),
    Livestock("Sheep", "Sheep", "Total Sheep Numbers", "Sheep Density Per SqKm", 100, 300, 13, 3),
    Livestock("Poultry", "Poultry", "Total Poultry Numbers", "Poultry Per SqKm", 1000, 5000, 0.6, 0.3),
)


def apha_livestock(source: Source, notes: dict[str, Notes]) -> tuple[Steps, Worked]:
    work = Steps(source.sheet.working, "The steps from APHA's file to 14 Livestock and 15 Livestock Pressure, one column each.")
    work.add("Catchment ID", source.catchment_ids(), "The waterbody of each of APHA's rows that's one of ours, in the file's order.")
    for k in KINDS:
        work.add(f"{k.short} density", source.picked(k.density),
                 f"{k.name} per km², as APHA gives it ({source.named(k.density)}). A blank is 0.")
    for k in KINDS:
        density = work[f"{k.short} density"]
        work.add(f"{k.short} rating", f'=IFS({density}>{k.high:g}, "High", {density}>{k.medium:g}, "Medium", TRUE, "Low")',
                 "The original Power BI dashboard's bands for each kind of livestock.")
    work.add("Nitrogen load", "=" + " + ".join(f"{work[f'{k.short} density']}*{k.nitrogen:g}" for k in KINDS),
             "Kg of nitrogen a year per km²: each kind's density times the kg one of it gives a year, added up.")
    work.add("Phosphate load", "=" + " + ".join(f"{work[f'{k.short} density']}*{k.phosphate:g}" for k in KINDS),
             "Kg of phosphate a year per km²: each kind's density times the kg one of it gives a year, added up.")
    work.add("Nitrogen and phosphate load", f"={work['Nitrogen load']} + {work['Phosphate load']}")
    load = work["Nitrogen and phosphate load"]
    work.add("Pressure", f'=IFS({load}>40000, "Very High", {load}>20000, "High", {load}>10000, "Medium", '
                         f'{load}>5000, "Low", TRUE, "Very Low")', "The Livestock tile in Risk Levels.")
    for k in KINDS:
        work.add(f"{k.short} number as sent", source.picked(k.number),
                 f"How many, as APHA gives it ({source.named(k.number)}): a number, or a range such as Less than 5 "
                 "where there are only a few. A blank is 0.")
    for k in KINDS:
        sent = work[f"{k.short} number as sent"]
        work.add(f"{k.short} number", f'=IF(ISTEXT({sent}), "", {sent})', "The number, or blank where APHA gives a range instead.")
    for k in KINDS:
        sent = work[f"{k.short} number as sent"]
        work.add(f"{k.short} number note", f'=IF(ISTEXT({sent}), {sent}, "")',
                 "The range APHA gives instead of a number, e.g. Less than 5.")

    def each_kind(step: str) -> str:
        """The step's rows for each kind of livestock, one under the other: the beef rows, then the dairy ..."""
        return "=VSTACK(" + ", ".join(work.there(f"{k.short} {step}") for k in KINDS) + ")"

    note = notes["livestock"]
    ids = work.there("Catchment ID")
    livestock = (
        Column("catchment_id", "=VSTACK(" + ", ".join([ids] * len(KINDS)) + ")",
               "Each waterbody five times: once for each kind of livestock."),
        Column("livestock", "=VSTACK(" + ", ".join(f'IF({ids}<>"", "{k.name}")' for k in KINDS) + ")",
               (note["livestock"] or "") + ": the beef cattle rows, then the dairy cattle rows, and so on."),
        Column("number", each_kind("number"), note["number"]),
        Column("number_note", each_kind("number note"), note["number_note"]),
        Column("density", each_kind("density"), note["density"]),
        Column("density_rating", each_kind("rating"), note["density_rating"]),
    )
    note = notes["livestock_pressure"]
    pressure = (
        Column("catchment_id", work.picked("Catchment ID")),
        Column("nitrogen_load", work.picked("Nitrogen load"), note["nitrogen_load"]),
        Column("phosphate_load", work.picked("Phosphate load"), note["phosphate_load"]),
        Column("nitrogen_and_phosphate_load", work.picked("Nitrogen and phosphate load"), note["nitrogen_and_phosphate_load"]),
        Column("pressure", work.picked("Pressure"), note["pressure"]),
    )
    return work, {"livestock": livestock, "livestock_pressure": pressure}


# --- ESME: 12 ESME Risk Levels -----------------------------------------------------------------------------

def esme(source: Source, notes: dict[str, Notes]) -> tuple[Steps, Worked]:
    work = Steps(source.sheet.working, "The steps from ESME's file to 12 ESME Risk Levels, one column each.")
    work.add("Catchment ID", source.catchment_ids(), "Each of our waterbodies in ESME's file, in its order.")
    scores = ", ".join(f'{score}, "{level}"' for score, level in SCORE_LEVELS.items())
    for indicator in INDICATORS:
        value = indicator.value.replace("_", " ").capitalize()  # e.g. Habitat quality
        work.add(value, source.kept(indicator.column), f"ESME's {indicator.name} ({indicator.column}), as it is." + BLANK)
        if indicator.levels is None:
            levels = scores
            text = "the risk level for its score, 1 to 5 (5 is the lowest risk)"
        else:
            levels = ", ".join(f'"{text}", "{level}"' for text, level in indicator.levels.items())
            text = "the risk level for what ESME says"
        work.add(indicator.level.replace("_", " ").capitalize(), f'=SWITCH({work[value]}, {levels}, "")',
                 f"The {indicator.tile} tile: {text}. Anything else leaves it blank.")
    note = notes["esme_risk_levels"]
    worked = [Column("catchment_id", work.picked("Catchment ID"))]
    for indicator in INDICATORS:
        for column in (indicator.value, indicator.level):
            worked.append(Column(column, work.picked(column.replace("_", " ").capitalize()), note[column]))
    return work, {"esme_risk_levels": tuple(worked)}


# --- Natural England habitats: 10 Habitat & Land Use ----------------------------------------------------------

def habitat(source: Source, notes: dict[str, Notes]) -> tuple[Steps, Worked]:
    work = Steps(source.sheet.working, "The steps from Natural England's habitats to 10 Habitat & Land Use, one column each.")
    work.add("Catchment ID", source.catchment_ids(), "The waterbody of each row that's one of ours, in the file's order.")
    work.add("Habitat", source.kept("Simplified_Habitat_Type"), source.named("Simplified_Habitat_Type") + ".")
    work.add("Area (m²)", source.picked("SUM_SHAPE_Area"), source.named("SUM_SHAPE_Area") + ": its area in m². A blank is 0.")
    work.add("Area (ha)", f"={work['Area (m²)']}/10000", "Its area in hectares (m² ÷ 10,000).")
    ids, hectares = work["Catchment ID"], work["Area (ha)"]
    work.add("Waterbody's total (ha)", f"=SUMIFS({hectares}, {ids}, {ids})",
             "All the waterbody's habitat areas added up (not the catchment's own area).")
    total = work["Waterbody's total (ha)"]
    work.add("% of waterbody", f'=IF({total}=0, "", {hectares}/{total}*100)', "The habitat's share of the total, in %.")
    habitats = work["Habitat"]
    for heading, which, text in (("High from (%)", 0, "High"), ("Medium from (%)", 1, "Medium")):
        bands = ", ".join(f'"{name}", {limits[which] * 100:g}' for name, limits in COVERAGE.items())
        work.add(heading, f'=SWITCH({habitats}, {bands}, "")',
                 f"The original Power BI dashboard's band for {text}, for each habitat. Blank for any other.")
    percent, high, medium = work["% of waterbody"], work["High from (%)"], work["Medium from (%)"]
    work.add("Relative coverage", f'=IFS({percent}="", "", {high}="", "", {percent}>={high}, "High", '
                                  f'{percent}>={medium}, "Medium", TRUE, "Low")',
             "High, Medium or Low, from the % and the habitat's bands. Blank for a habitat with no bands.")
    note = notes["habitat_land_use"]
    picked = {"catchment_id": "Catchment ID", "habitat": "Habitat", "area_ha": "Area (ha)",
              "percent_of_catchment": "% of waterbody", "relative_coverage": "Relative coverage"}
    return work, {"habitat_land_use": tuple(Column(c, work.picked(h), note[c], width=work.width(h)) for c, h in picked.items())}


# --- SAGIS: 16 Phosphate Sources, 17 Phosphate Point or Diffuse ------------------------------------------------

YEARS = {2025: "% contribution at end of AMP7 (2025)", 2030: "% contribution at end of AMP8 (2030)"}


def sagis(source: Source, notes: dict[str, Notes]) -> tuple[Steps, Worked]:
    """For either of SAGIS's two sheets: a row for each source and year that has a figure."""
    (table,) = source.sheet.fills
    work = Steps(source.sheet.working, f"The steps from SAGIS's {source.sheet.file_sheet} sheet to its table, one column each.")
    work.add("Catchment ID", source.catchment_ids(), "The waterbody of each row that's one of ours, in the file's order.")
    work.add("Source", source.kept("Source"), "As SAGIS gives it.")
    for year, heading in YEARS.items():
        work.add(f"{year} %", source.kept(heading), f"{source.named(heading)}." + BLANK)
    ids, sources = work["Catchment ID"], work["Source"]
    work.add("Catchment ID, each year", f"=VSTACK({ids}, {ids})", "The rows twice: once for each year.")
    work.add("Source, each year", f"=VSTACK({sources}, {sources})")
    work.add("Year", "=VSTACK(" + ", ".join(f'IF({ids}<>"", {year})' for year in YEARS) + ")")
    work.add("Percent", "=VSTACK(" + ", ".join(work[f"{year} %"] for year in YEARS) + ")")
    work.add("Has a figure", f'={work["Percent"]}<>""', "A blank percent is no figure, so no row.")
    keep = work.there("Has a figure")
    note = notes[table]
    picked = {"catchment_id": "Catchment ID, each year", "source": "Source, each year", "year": "Year", "percent": "Percent"}
    return work, {table: tuple(Column(c, f"=FILTER({work.there(h)}, {keep})", note[c]) for c, h in picked.items())}


# --- Water UK's plans: 18 Sewerage Improvements ---------------------------------------------------------------

def water_company_plans(source: Source, notes: dict[str, Notes]) -> tuple[Steps, Worked]:
    work = Steps(source.sheet.working, "The steps from Water UK's plans to 18 Sewerage Improvements, one column each.")
    work.add("Catchment ID", source.catchment_ids(), "The waterbody of each overflow that's one of ours, in the file's order.")
    work.add("Unique ID", source.picked("Unique ID"), "Water UK's ID for the overflow.")
    work.add("EA site name", source.kept("EA site name"), "As Water UK gives it." + BLANK, width=30)
    ids, unique, named = work["Catchment ID"], work["Unique ID"], work["EA site name"]
    work.add("Site", f'=IF({named}="", {unique}, {named})', "The site's name, or its Unique ID if it has none.", width=30)
    site = work["Site"]
    work.add("Overflows at the site", f"=COUNTIFS({ids}, {ids}, {site}, {site})",
             "How many overflows the site has into the same waterbody.")
    overflows = work["Overflows at the site"]
    work.add("Site name", f'=IF({overflows}=1, {site}, {site} & " (" & {unique} & ")")',
             "The site, with the overflow's Unique ID where it has several, e.g. OKEHAMPTON STW (SWW0562).", width=36)
    work.add("Improvements", source.kept("Improvements List"), source.named("Improvements List") + "." + BLANK, width=40)
    planned = "Spill improvements planned?"
    delivery = "Rainfall Improvement Target Delivery Year"
    work.add("Spill improvements planned?", source.kept(planned),
             "In this file, this column holds the year the work is due (its heading and the next are swapped).")
    work.add("Delivery year", source.kept(delivery), f"{delivery}: Y or blank in this file.")
    first, second = work["Delivery year"], work["Spill improvements planned?"]
    work.add("Completion year", f'=IF(({first}>=2000)*({first}<=2100), {first}, '
                                f'IF(({second}>=2000)*({second}<=2100), {second}, ""))',
             "The delivery year if it holds a year (2000 to 2100), otherwise the year in Spill improvements planned?.")
    work.add("Predicted spills a year", source.numbers(
        "Predicted average annual spill frequency following scheme implementation where applicable"),
             "Predicted average annual spill frequency following scheme implementation. Blank or text is left blank.")
    note = notes["sewerage_improvements"]
    picked = {"catchment_id": "Catchment ID", "site_name": "Site name", "improvements": "Improvements",
              "completion_year": "Completion year", "predicted_spills_per_year": "Predicted spills a year"}
    return work, {"sewerage_improvements": tuple(Column(c, work.picked(h), note[c], width=work.width(h)) for c, h in picked.items())}


# Each input's working, and how its rows are matched to our waterbodies: (heading, by_id, area heading).
# --- EA classification facts: 8 EA Scores and 9 EA Thresholds -------------------------------------------------

@dataclass(frozen=True)
class Rules:
    """A yellow sheet of rules the working uses: Excel tables typed in (see NewWorkbook.rules)."""
    sheet: str
    holds: str
    tables: tuple[tuple[str, tuple[Column, ...], tuple[tuple, ...]], ...]


# Which facts are each biological measure's values: the file's columns and what they must say (the original's
# filters, which the old Python's MEASURES had too). Each physico-chemical one's are by
# FACT_NAME alone.
BIOLOGY = {
    "Fish (EQR)": (("CLASS_ITEM_NAME", "Fish"), ("FACT_NAME", "EQR")),
    "Inverts NTAXA (EQR)": (("CLASS_ITEM_NAME", "Invertebrates"), ("FACT_CODE", "NTAXA_EQR"), ("SET_TYPE_NAME", "Site")),
    "Inverts ASPT (EQR)": (("CLASS_ITEM_NAME", "Invertebrates"), ("FACT_CODE", "ASPT_EQR"), ("SET_TYPE_NAME", "Site")),
    "Macrophytes Sub Element (EQR)": (("CLASS_ITEM_NAME", "Macrophytes Sub Element"), ("FACT_CODE", "MEAN_EQR_SITE")),
    "Phytobenthos Sub Element (EQR)": (("CLASS_ITEM_NAME", "Phytobenthos Sub Element"), ("FACT_CODE", "MEAN_EQR_SITE")),
}
CHEMISTRY = {"Ammonia (mg/l)": "Ammonia (PhysChem)", "Dissolved Oxygen (%)": "Dissolved Oxygen", "Phosphate (mg/l)": "Phosphate",
             "Temperature (C)": "Temperature", "pH Lower": "pH (Lower)", "pH Upper": "pH (Upper)"}
STATUS_RULES = {  # the measures' rules, as EA measures writes them, and what each means
    "at_or_above": ("at or above", "High at or above the High threshold, Good at or above Good, and so on; Bad below Poor"),
    "above": ("above", "High above the High threshold, Good above Good, and so on; Bad at or below Poor"),
    "below": ("below", "lower is better: High below the High threshold, Good below Good, and so on; Bad at or above Poor"),
}
LEVEL_NAMES = ("High", "Good", "Moderate", "Poor")
FIXED, THE_EAS = "fixed", "the EA's"


def ea_rules() -> Rules:
    """EA measures: each measure's rules (the original's DAX measures), and which facts are a measure's
    thresholds."""
    measures = (
        Column("Measure", note="As on the EA Data page, and in 8 EA Scores."),
        Column("Values", note="How a year's facts make its value: their average (the EQRs) or their median (the readings)."),
        Column("Decimals", note="The value is rounded to this many decimal places, as the dashboard shows it (halves up). "
                                "Its status is worked out before it's rounded."),
        Column("Status", note="How its status follows from its thresholds. "
                              + " ".join(f"{word}: {meaning}." for word, meaning in STATUS_RULES.values())),
        Column("Thresholds", note=f"{FIXED}: the ones here (biology's). {THE_EAS}: each waterbody's boundaries, from the "
                                  "facts (see EA boundaries, on the right), in the latest year that has each."),
        *(Column(level, note=f"The {level} threshold, where it's {FIXED}. Each is that level's lower boundary (its upper, "
                             "where lower is better).") for level in LEVEL_NAMES),
    )
    measure_rows = tuple(
        (m.name, m.how, m.decimals, STATUS_RULES[m.rule][0], FIXED if m.fixed else THE_EAS, *(m.fixed or (None,) * 4))
        for m in MEASURES
    )
    boundaries = (
        Column("Class item", note="CLASS_ITEM_NAME"),
        Column("Fact name", note="FACT_NAME"),
        Column("Measure", note="The measure whose thresholds these facts are."),
        Column("Threshold", note="Which of its thresholds."),
    )
    boundary_rows = tuple(
        (m.boundary[0], f"{BOUNDARIES[level]} Boundary - {m.boundary[1]}", m.name, level.capitalize())
        for m in MEASURES if m.boundary for level in LEVELS
    )
    return Rules("EA measures", "The rules the working follows (the original's DAX measures): how each measure's value "
                 "and status are worked out, and which of the EA's facts are a measure's thresholds.",
                 (("EAMeasures", measures, measure_rows), ("EABoundaries", boundaries, boundary_rows)))


def ea_classification_facts(source: Source, notes: dict[str, Notes]) -> tuple[list[Steps | Rules], Worked]:
    """EA working: a row for each fact, as in the blue sheet (which measure it is, if any, and whether it's one
    of a measure's thresholds); EA scores working: each score from its facts; EA thresholds working: each
    waterbody's thresholds for each measure."""
    T = source.table
    ours = f'({T}[Catchment ID]<>"")'
    years = "{" + "; ".join(map(str, EA_YEARS)) + "}"

    # EA working: a row for each fact.
    work = Steps(source.sheet.working, "A row for each of the EA's facts, as on the blue sheet: its value as a number, "
                                       "which measure's value it is, and which threshold it is.")
    value = source["FACTVALUE"]
    work.add("Value", f'=IF({value}="", "", IFERROR(VALUE({value}), ""))',
             "FACTVALUE as a number. The EA sends the values as text (e.g. 0.36); one that isn't a number (e.g. High) "
             "is left blank.")
    for name, criteria in BIOLOGY.items():
        said = " and ".join(f"{heading} is {text}" for heading, text in criteria)
        work.add(name, "=" + " * ".join(f'({source[heading]}="{text}")' for heading, text in criteria),
                 f"1 if the fact is one of {name}'s values ({said}), otherwise 0.")
    facts = "{" + "; ".join(f'"{f}"' for f in CHEMISTRY.values()) + "}"
    names = "{" + "; ".join(f'"{n}"' for n in CHEMISTRY) + "}"
    work.add("Physico-chemical measure", f'=XLOOKUP({source["FACT_NAME"]}, {facts}, {names}, "")',
             "The physico-chemical measure the fact is a reading of, by its FACT_NAME, or blank.", width=26)
    work.add("Measure", "=IFS(" + ", ".join(f'{work[name]}, "{name}"' for name in BIOLOGY)
             + f', TRUE, {work["Physico-chemical measure"]})', "The measure the fact is a value of, or blank.", width=30)
    work.add("For a score", f'=({work["Measure"]}<>"") * ({work["Value"]}<>"") * {ours} * '
                            f'ISNUMBER(XMATCH({source["CAL_YEAR"]}, {years}))',
             "1 if it's a measure's value, it's a number, it's one of our waterbodies, and its year is one the EA Data "
             f"page shows ({', '.join(map(str, EA_YEARS))}).")
    work.add("Threshold", f'=XLOOKUP({source["CLASS_ITEM_NAME"]} & " | " & {source["FACT_NAME"]}, '
                          'EABoundaries[Class item] & " | " & EABoundaries[Fact name], '
                          'EABoundaries[Measure] & " | " & EABoundaries[Threshold], "")',
             "The measure and threshold the fact is, if it's one of EA boundaries' (on EA measures), e.g. "
             "Phosphate (mg/l) | High.", width=30)
    work.add("For a threshold", f'=({work["Threshold"]}<>"") * ({work["Value"]}<>"") * {ours} * '
                                f'ISNUMBER({source["CAL_YEAR"]})',
             "1 if it's a threshold, it's a number, it's one of our waterbodies, and it has a year.")

    # EA scores working: the facts for a score, then each score.
    scores = Steps(source.sheet.more_working[1], "Each score (a waterbody's measure in a year) worked out from its facts: "
                                                  "their average, or their median (the middle one, in order).")
    used = work.there("For a score")
    scores.add("Fact's catchment ID", f"=FILTER({T}[Catchment ID], {used})", "The facts for a score (see EA working).")
    scores.add("Fact's measure", f'=FILTER({work.there("Measure")}, {used})', width=30)
    scores.add("Fact's year", f'=FILTER({source["CAL_YEAR"]}, {used})')
    scores.add("Fact's value", f'=FILTER({work.there("Value")}, {used})')
    ids, measures, fact_years, values = (scores[h] for h in ("Fact's catchment ID", "Fact's measure", "Fact's year", "Fact's value"))
    scores.add("Fact's score", f'={ids} & " | " & {measures} & " | " & {fact_years}', "The score it's for.", width=48)
    score = scores["Fact's score"]
    scores.add("Score, in order", f"=SORTBY({score}, {score}, 1, {values}, 1)",
               "The facts put in order: by score, then value, so a score's facts are together, smallest first.", width=48)
    scores.add("Value, in order", f"=SORTBY({values}, {score}, 1, {values}, 1)")
    in_order, values_in_order = scores["Score, in order"], scores["Value, in order"]
    scores.add("Score", f"=UNIQUE({in_order})", "Each score: a waterbody's measure in a year.", width=48)
    each = scores["Score"]
    scores.add("Catchment ID", f"=XLOOKUP({each}, {score}, {ids})")
    scores.add("Measure", f"=XLOOKUP({each}, {score}, {measures})", width=30)
    scores.add("Year", f"=XLOOKUP({each}, {score}, {fact_years})")
    scores.add("Facts", f"=COUNTIFS({in_order}, {each})", "How many facts it has.")
    scores.add("First, in order", f"=XMATCH({each}, {in_order})", "Where its facts start in Value, in order.")
    count, start = scores["Facts"], scores["First, in order"]
    scores.add("Lower middle", f"=INDEX({values_in_order}, {start} + INT(({count} - 1) / 2))",
               "Its middle fact, in order (the lower of the two middle ones, if it has an even number).")
    scores.add("Upper middle", f"=INDEX({values_in_order}, {start} + INT({count} / 2))",
               "Its middle fact, in order (the upper of the two middle ones, if it has an even number).")
    scores.add("Median", f'=({scores["Lower middle"]} + {scores["Upper middle"]}) / 2')
    scores.add("Average", f"=AVERAGEIFS({values}, {score}, {each})")
    measure = scores["Measure"]
    scores.add("Values", f"=XLOOKUP({measure}, EAMeasures[Measure], EAMeasures[Values])", "average or median (EA measures).")
    scores.add("Value", f'=IF({scores["Values"]}="average", {scores["Average"]}, {scores["Median"]})')
    scores.add("Decimals", f"=XLOOKUP({measure}, EAMeasures[Measure], EAMeasures[Decimals])")
    scores.add("Rounded", f'=ROUND({scores["Value"]}, {scores["Decimals"]})', "Halves up, as the dashboard shows it.")

    # EA thresholds working: the facts that are thresholds, then each waterbody's thresholds for each measure.
    thresholds = Steps(source.sheet.more_working[2], "Each waterbody's thresholds for each measure: biology's are fixed "
                                                     "(EA measures); for the readings, the EA's boundaries for the "
                                                     "waterbody, from the latest year that has each (the largest, if "
                                                     "there are several).")
    used = work.there("For a threshold")
    thresholds.add("Fact's catchment ID", f"=FILTER({T}[Catchment ID], {used})", "The facts that are thresholds (see EA working).")
    thresholds.add("Fact's threshold", f'=FILTER({work.there("Threshold")}, {used})', width=30)
    thresholds.add("Fact's year", f'=FILTER({source["CAL_YEAR"]}, {used})')
    thresholds.add("Fact's value", f'=FILTER({work.there("Value")}, {used})')
    thresholds.add("Fact's key", f'={thresholds["Fact's catchment ID"]} & " | " & {thresholds["Fact's threshold"]}', width=48)
    thresholds.add("Waterbody", f"=SORT(UNIQUE(FILTER({T}[Catchment ID], {ours})))", "Each of our waterbodies in the facts.")
    thresholds.add("Row", '=SEQUENCE(ROWS({}) * ROWS(EAMeasures[Measure]))'.format(thresholds["Waterbody"]),
                   "A row for each waterbody and measure: 1, 2, 3 and so on.")
    row = thresholds["Row"]
    thresholds.add("Catchment ID", f'=INDEX({thresholds["Waterbody"]}, ROUNDUP({row} / ROWS(EAMeasures[Measure]), 0))',
                   "Each waterbody, once for each measure.")
    thresholds.add("Measure", f"=INDEX(EAMeasures[Measure], MOD({row} - 1, ROWS(EAMeasures[Measure])) + 1)",
                   "Each measure in EA measures, in turn.", width=30)
    measure = thresholds["Measure"]
    thresholds.add("Key", f'={thresholds["Catchment ID"]} & " | " & {measure}', width=40)
    thresholds.add("Thresholds", f"=XLOOKUP({measure}, EAMeasures[Measure], EAMeasures[Thresholds])",
                   f"{FIXED} or {THE_EAS} (EA measures).")
    key, keys, fact_years, fact_values = (thresholds[h] for h in ("Key", "Fact's key", "Fact's year", "Fact's value"))
    for level in LEVEL_NAMES:
        thresholds.add(f"{level}: latest year", f'=MAXIFS({fact_years}, {keys}, {key} & " | {level}")',
                       f"The latest year with the EA's {level} boundary for the waterbody (0 if none).")
        latest = thresholds[f"{level}: latest year"]
        thresholds.add(f"{level}: the EA's", f'=IF({latest}=0, "", MAXIFS({fact_values}, {keys}, {key} & " | {level}", '
                                             f"{fact_years}, {latest}))",
                       "The boundary in that year (the largest, if there are several).")
        thresholds.add(level, f'=IF({thresholds["Thresholds"]}="{FIXED}", XLOOKUP({measure}, EAMeasures[Measure], '
                              f'EAMeasures[{level}]), {thresholds[f"{level}: the EA's"]})')
    thresholds.add("Has thresholds", "=" + " + ".join(f'({thresholds[level]}<>"")' for level in LEVEL_NAMES) + " > 0",
                   "A row for 9 EA Thresholds: biology's always; a reading's where the EA gives any of its boundaries.")

    # Each score's status, from its thresholds.
    scored_key = f'{scores["Catchment ID"]} & " | " & {scores["Measure"]}'
    for level in LEVEL_NAMES:
        scores.add(level, f'=XLOOKUP({scored_key}, {thresholds.there("Key")}, {thresholds.there(level)}, "")',
                   f"Its {level} threshold (EA thresholds working).")
    scores.add("Status rule", f"=XLOOKUP({scores['Measure']}, EAMeasures[Measure], EAMeasures[Status])",
               "at or above, above, or below (EA measures).")
    v, (high, good, moderate, poor) = scores["Value"], (scores[level] for level in LEVEL_NAMES)
    for rule, (word, meaning) in STATUS_RULES.items():
        op = {"at_or_above": ">=", "above": ">", "below": "<"}[rule]
        scores.add(f"If {word}", f'=IFS({v}{op}{high}, "High", {v}{op}{good}, "Good", {v}{op}{moderate}, "Moderate", '
                                 f'{v}{op}{poor}, "Poor", TRUE, "Bad")', meaning[0].upper() + meaning[1:] + ".")
    scores.add("Status", f'=IF(({high}="") + ({good}="") + ({moderate}="") + ({poor}=""), "", SWITCH({scores["Status rule"]}, '
                         + ", ".join(f'"{word}", {scores[f"If {word}"]}' for word, _ in STATUS_RULES.values()) + "))",
               "By its rule; blank if it hasn't all four thresholds. From the value before it's rounded.")

    note_scores, note_thresholds = notes["ea_scores"], notes["ea_thresholds"]
    picked_scores = {"catchment_id": "Catchment ID", "measure": "Measure", "year": "Year", "status": "Status", "value": "Rounded"}
    keep = thresholds.there("Has thresholds")
    picked_thresholds = {"catchment_id": "Catchment ID", "measure": "Measure", "poor": "Poor", "moderate": "Moderate",
                         "good": "Good", "high": "High"}
    return [ea_rules(), work, scores, thresholds], {
        "ea_scores": tuple(Column(c, scores.picked(h), note_scores[c], width=scores.width(h)) for c, h in picked_scores.items()),
        "ea_thresholds": tuple(Column(c, f"=FILTER({thresholds.there(h)}, {keep})", note_thresholds[c],
                                      width=thresholds.width(h)) for c, h in picked_thresholds.items()),
    }


WORKING = {
    "waterbody_lookup": (waterbody_lookup, ("WBID", True, None)),
    "apha_livestock": (apha_livestock, ("Catchment Name", False, None)),
    "esme": (esme, ("WB_ID", True, None)),
    "habitat": (habitat, ("water_body_name", False, None)),
    "sagis_phosphate": (sagis, ("Waterbody ID", True, None)),
    "water_company_plans": (water_company_plans, ("Water Body", False, "Management Catchment")),
    "ea_classification_facts": (ea_classification_facts, ("WATERBODY_ID", True, None)),
}
