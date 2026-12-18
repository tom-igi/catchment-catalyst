"""What the dashboard works out from a location's data: each catchment's
ecological status, the counts on the Overview, the EA scoring grid (its
values, thresholds and statuses, from the EA's facts), the ranking, the Risk
Levels tiles, the livestock ratings, the habitat shares, the failing elements
and reasons, the phosphate sources, the storm overflow spills, the points on
the small maps, the Sewerage Data page's treatment works, permits and priority flags, the EA Inspections
tab's tables for the waterbody's operational catchment, the Catchment Dashboard's totals for the whole location or one
of its operational catchments, and Intervention Management's summary and lists
of waterbodies.

Every figure is worked out here, when publishing (README.md, "Where the
figures are worked out"). The data tables hold the data as it came, and the
bands, factors and points the figures are worked out with are in the rules
tables (catalyst.rules), so changing a rule changes the dashboard at the next
publish, with no data to upload again.

Like collect.py, this knows nothing about web pages. Each figure copes with its
table not existing (it's simply empty), so the dashboard shows an empty panel
until the table is added.
"""

from __future__ import annotations

import math
import re
import statistics
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from functools import cached_property
from typing import Any

from catalyst import rules as rules_tables

from .collect import Location, slug

CLASSIFICATIONS = "ea_classifications"
RNAGS = "ea_rnags"
OVERFLOWS = "storm_overflows"
OBSTACLES = "river_obstacles"
FACTS = "ea_facts"
HABITAT = "habitat_land_use"
RIVER_TEXT = "river_status_text"
LIVESTOCK = "livestock"
ESME = "esme_indicators"
PHOSPHATE = "phosphate_sources"
PHOSPHATE_SPLIT = "phosphate_point_diffuse"
IMPROVEMENTS = "sewerage_improvements"
TREATMENT_WORKS = "treatment_works"  # SWW's treatment works and their phosphate permits
WATERBODY_FIGURES = "waterbody_figures"  # the Waterbody Lookup's: 2025 class, river system, farms and sewerage properties
LATEST_CLASSES = "ea_latest_classes"  # the EA's 2025 invertebrates class, from its file for all of England
LOCATION_TEXT = "location_text"
INSPECTION_FIGURES = "ea_inspection_figures"  # the EA's inspections of farms, by operational catchment (kept by location)
INSPECTION_ACTIONS = "ea_inspection_actions"
# The EA Inspections tab's tables of figures, in order, as on the Power BI. A figure goes in the last table whose word is
# in its name (so "Number of enforcement actions / non-compliant inspections" is Enforcement), or else Inspections. By
# words rather than by each figure's name, as the names have years in (e.g. "Total EA inspections (2020 to 2026)"), so
# a new file's figures still go in the right table.
INSPECTION_TABLES = {"Inspections": None, "Compliance": "compliance", "Enforcement": "enforcement"}
INSPECTION_TOTAL = "Total"  # the actions' total, the Enforcement actions table's last row
INTERVENTION_TYPES = "intervention_types"
INTERVENTION_WATERBODIES = "intervention_waterbodies"
OVERFLOW_YEARS = 3  # years of storm overflow spills in the Sewerage Data page's table, as on the Power BI (since 2026)
ECOLOGICAL = "Ecological"  # the classification item the maps are coloured by
CLASSIFICATION_YEARS = 3  # years shown in the "EA Ecological Classification" panel
SCORING_YEARS = 4  # years shown on the EA Data page, besides "Latest"

# The classification items on the EA Data page, in the EA's order (as on the
# original dashboard). The EA classifies many more, mostly single chemicals:
# they aren't shown.
SCORING_ITEMS = [
    "Ecological",
    "Biological quality elements",
    "Fish",
    "Invertebrates",
    "Macrophytes and Phytobenthos Combined",
    "Macrophytes Sub Element",
    "Phytobenthos Sub Element",
    "Physico-chemical quality elements",
    "Ammonia (Phys-Chem)",
    "Dissolved oxygen",
    "Phosphate",
    "Temperature",
    "pH",
    "Acid Neutralising Capacity",
    "Hydromorphological Supporting Elements",
    "Hydrological Regime",
    "Morphology",
    "Specific pollutants",
    "Chemical",
]
# The measured values shown with each classification item are in EA Measures (catalyst.rules), each with its
# item: an item with one measure shows it in its own row (e.g. "Fish (EQR)" instead of "Fish"); one with several
# keeps its row of statuses, with a row for each measure below it. Measures of an item not listed above go at the
# bottom.
# Best first. Statuses not listed are counted after these.
STATUS_ORDER = ["High", "Good", "Moderate", "Poor", "Bad"]

# The groups of elements whose status the EA Data page works out in its newest year (2025), where the EA hasn't
# classified that year yet, as the Power BI does. Each is a classification item above.
BIOLOGICAL = "Biological quality elements"
FISH = "Fish"
INVERTEBRATES = "Invertebrates"
COMBINED = "Macrophytes and Phytobenthos Combined"
COMBINED_ELEMENTS = ("Macrophytes Sub Element", "Phytobenthos Sub Element")
PHYS_CHEM = "Physico-chemical quality elements"
PHYS_CHEM_ELEMENTS = ("Ammonia (Phys-Chem)", "Dissolved oxygen", "Phosphate", "Temperature")
PHYS_CHEM_LOWEST = "Moderate"  # physico-chemical elements can't make it worse than Moderate
PH = "pH"
HYDROMORPHOLOGY = "Hydromorphological Supporting Elements"

# The Risk Levels tiles, by the name the templates ask for them by: each tile's name on the dashboard, which is
# also its rule's name in Rating Bands (or its applies_to under ESME in Rating Values). Named as on the Power BI
# since December 2026 (SWW Overflows was Untreated Sewage, and Private Sewage was Sewage (Private)).
RISK_NAMES = {
    "sww_treated_sewage": "SWW Treated Sewage",
    "sww_overflows": "SWW Overflows",
    "private_sewage": "Private Sewage",
    "livestock": "Livestock",
    "runoff": "Runoff",
    "modification": "Modification",
    "invasive_species": "Invasive Species",
    "overheating": "Overheating",
    "running_dry": "Running Dry",
}
# The five tiles from ESME's indicators: each tile's column in ESME Indicators.
ESME_COLUMNS = {
    "modification": "habitat_quality",
    "runoff": "runoff_and_infiltration",
    "running_dry": "abstraction_sustainability",
    "invasive_species": "invasive_species_found",
    "overheating": "river_shade",
}
ESME_RULE = "ESME"  # their rule in Rating Values
LIVESTOCK_DENSITY = "Livestock density"  # rules in Rating Bands that aren't a tile's
HABITAT_COVERAGE = "Habitat coverage"
# SAGIS's split of the phosphate (Phosphate Continuous and Diffuse), in order.
DISCHARGES = ["Continuous", "Diffuse"]
CONTINUOUS = "Continuous"  # SAGIS's share of the phosphate from treated sewage (the SWW Treated Sewage tile)
TREATED_SEWAGE_YEAR = 2025  # the SAGIS year the SWW Treated Sewage tile uses, as on the Power BI
PHOSPHATE_ITEM = "Phosphate"  # the classification item of EA Measures' phosphate measure
MAIN_PRESSURE_NONE = "N/A"  # Main pressure where the lookup has none and the waterbody is at Good, as its info says
# The Sewerage Data page's Priority Flags: each one's label, and its column in Sewerage Improvements.
PRIORITY_FLAGS = {"Bathing water": "bathing_water", "Shellfish water": "shellfish_water",
                  "Ecological priority": "ecological_priority"}

# Failing elements: the original's ten items (its "Failing Parameters" measures), when Moderate, Poor or Bad in the
# catchment's latest classification year. Matched ignoring case, as Power BI does (the EA writes e.g. "Dissolved
# oxygen" and "Phytobenthos Sub Element"). Anything else the EA classifies (e.g. Hydrological Regime, a single
# chemical, "Moderate or less") isn't listed, as on the original.
FAILING_ITEMS = {item.casefold() for item in (
    "Fish", "Invertebrates", "Macrophytes sub element", "Phytobenthos sub element", "Ammonia (Phys-Chem)",
    "Dissolved Oxygen", "Phosphate", "pH", "Specific pollutants", "Temperature",
)}
FAILING_STATUSES = {"Moderate", "Poor", "Bad"}
# RNAG activities that say nothing about the cause, so aren't listed (as on the original), ignoring case.
NO_REASONS = {"not applicable", "unknown (pending investigation)", "other (not in list, must add details in comments)"}
SUSPECT_DATA = "Suspect data"  # a source type: listed as e.g. "Suspect data (Fish)", as on the original


@dataclass
class Cell:
    """A cell of the EA scoring grid: a status (e.g. Moderate) or a measured value (e.g. 0.36), and the status that colours it."""
    text: str
    status: str | None


@dataclass
class ScoringRow:
    item: str  # the row's name: a classification item (e.g. Fish) or a measure (e.g. Fish (EQR))
    by_year: dict[int, Cell] = field(default_factory=dict)
    thresholds: dict[str, Any] | None = None  # poor, moderate, good, high, for a measure

    @property
    def latest(self) -> Cell | None:
        return self.by_year[max(self.by_year)] if self.by_year else None


@dataclass
class Area:
    """A part of the location on the Catchment Dashboard: a management or operational catchment."""
    kind: str  # "management" or "operational"
    ea_id: int | None
    name: str
    slug: str  # its folder in catchment-dashboard/, or "" for a management catchment that's the whole location
    catchment_ids: list[str]
    parent: str | None = None  # an operational catchment's management catchment


@dataclass
class Total:
    """A figure added up over several catchments, and how many of them had a figure."""
    value: float | None
    known: int  # catchments with a figure
    of: int  # catchments

    @property
    def partial(self) -> bool:
        return self.value is not None and self.known < self.of


@dataclass
class Discharges:
    """The Sewerage Data page's table: the hours each storm overflow spilled, each year."""
    years: list[int]  # oldest first
    sites: list[tuple[str, dict[int, float]]]  # (overflow, year -> hours), for those with any hours
    company: str | None  # the water company, if there's only one

    def year_total(self, year: int) -> float | None:
        """The hours all the overflows spilled that year, or None if none of them has a figure for it (left blank, as
        on the Power BI)."""
        hours = [by_year[year] for _, by_year in self.sites if year in by_year]
        return math.fsum(hours) if hours else None


@dataclass
class Inspections:
    """The EA Inspections tab's figures, for the operational catchment a waterbody is in."""
    area: str | None  # the operational catchment, if the waterbody has one
    tables: list[tuple[str, list[tuple[str, float | None]]]]  # Inspections, Compliance, Enforcement: (figure, value)
    actions: list[tuple[str, int | None]]  # the Enforcement actions table: (kind, how many)
    total: int | None  # all the actions, as the EA's file gives it (None if it has no Total row)

    @property
    def found(self) -> bool:
        return any(rows for _, rows in self.tables) or bool(self.actions) or self.total is not None


@dataclass
class SummaryPart:
    """A part of Intervention Management's summary table (e.g. Secondary interventions), with its total."""
    name: str
    rows: list[dict[str, Any]]  # its intervention types, by number

    @property
    def cost(self) -> float:
        return sum(row["summary_cost"] or 0 for row in self.rows)

    @property
    def available(self) -> float:
        """The cost that funding is available for: each type's cost times its % available."""
        return sum((row["summary_cost"] or 0) * (row["percent_available"] or 0) / 100 for row in self.rows)

    @property
    def to_find(self) -> float:
        return self.cost - self.available


@dataclass
class Scoring:
    """The EA Data page's grid: a row per classification item, a column per year."""
    years: list[int]  # newest first
    rows: list[ScoringRow]


@dataclass
class Measured:
    """One of EA Measures' measures for a catchment, worked out from its EA Facts."""
    values: dict[int, float]  # year -> its value, as worked out (not rounded)
    shown: dict[int, float]  # year -> as the EA Data page shows it (rounded, halves up)
    statuses: dict[int, str]  # year -> its status, from its value (before rounding) and thresholds
    thresholds: dict[str, float | None] | None  # high, good, moderate, poor; None if it has none


class Figures:
    def __init__(self, location: Location):
        self.location = location
        self.rules = location.rules
        self._measured: dict[str, dict[str, Measured]] = {}  # catchment ID -> its measures, as worked out
        # Catchment ID -> (item, year) -> its classification. Where a year was
        # classified in more than one cycle, the latest cycle's is kept.
        self.results: dict[str, dict[tuple[str, int], dict[str, Any]]] = {}
        classifications = location.dataset(CLASSIFICATIONS)
        for catchment_id, rows in (classifications.rows if classifications else {}).items():
            results = self.results.setdefault(catchment_id, {})
            for row in rows:
                key = (row["item"], row["year"])
                if row["status"] and (key not in results or row["cycle"] > results[key]["cycle"]):
                    results[key] = row
        # Catchment ID -> year -> ecological status: the EA's, and from the Waterbody Lookup for a
        # year it doesn't have yet (2025), in place of the EA's, as the original dashboard did.
        self.ecological: dict[str, dict[int, str]] = {}
        for catchment_id, results in self.results.items():
            by_year = {year: row["status"] for (item, year), row in results.items() if item == ECOLOGICAL}
            if by_year:
                self.ecological[catchment_id] = by_year
        lookup = location.dataset(WATERBODY_FIGURES)
        for catchment_id, rows in (lookup.rows if lookup else {}).items():
            for row in rows:
                if row["ecological_class"]:
                    self.ecological.setdefault(catchment_id, {})[row["ecological_class_year"]] = row["ecological_class"]
        self.years = sorted({y for by_year in self.ecological.values() for y in by_year}, reverse=True)

    def status(self, catchment_id: str) -> str | None:
        """The catchment's latest ecological status."""
        by_year = self.ecological.get(catchment_id)
        return by_year[max(by_year)] if by_year else None

    def classification(self, catchment_id: str) -> list[tuple[int, str | None]]:
        """The catchment's ecological status in each of the latest years."""
        by_year = self.ecological.get(catchment_id, {})
        return [(year, by_year.get(year)) for year in self.years[:CLASSIFICATION_YEARS]]

    def status_counts(self) -> list[tuple[str, int]]:
        """How many catchments have each ecological status in the latest year, most first."""
        if not self.years:
            return []
        counts: dict[str, int] = {}
        for by_year in self.ecological.values():
            if self.years[0] in by_year:
                counts[by_year[self.years[0]]] = counts.get(by_year[self.years[0]], 0) + 1
        return sorted(counts.items(), key=lambda item: (-item[1], _rank(item[0], STATUS_ORDER)))

    def statuses(self) -> list[str]:
        """The statuses the maps show (each catchment's latest), best first, for their key."""
        found = {self.status(catchment_id) for catchment_id in self.ecological}
        return sorted(found, key=lambda s: _rank(s, STATUS_ORDER))

    def rivers(self) -> int:
        return sum(1 for c in self.location.catchments if c["waterbody_type"] == "River")

    def scoring_years(self) -> list[int]:
        """The EA Data page's years, newest first: the latest classification years (with a year only the Waterbody
        Lookup and EA Latest Classes have, 2025). Facts from other years aren't shown, as on the original."""
        latest = self.location.dataset(LATEST_CLASSES)
        latest_years = {row["year"] for rows in (latest.rows.values() if latest else []) for row in rows}
        return sorted(
            {year for results in self.results.values() for _, year in results} | set(self.years) | latest_years,
            reverse=True,
        )[:SCORING_YEARS]

    def measured(self, catchment_id: str) -> dict[str, Measured]:
        """Each of EA Measures' measures that the catchment has facts for, by name: its value each year (the average
        or median of its facts), its thresholds (typed in, or the EA's boundaries in the latest year that has them,
        the largest if several) and its statuses. A measure with typed-in thresholds is there without facts of its
        own (with its thresholds), but only for a catchment in the EA's file, one with some facts."""
        if catchment_id not in self._measured:
            facts = self.location.dataset(FACTS)
            rows = facts.rows_for(catchment_id) if facts else []
            found = {}
            for measure in self.rules.measures if rows else []:
                by_year: dict[int, list[float]] = {}
                bounds: dict[str, dict[int, list[float]]] = {}
                for row in rows:
                    if rules_tables.picks(measure, row):
                        by_year.setdefault(row["year"], []).append(row["value"])
                    elif (level := rules_tables.boundary_level(measure, row)) is not None:
                        bounds.setdefault(level, {}).setdefault(row["year"], []).append(row["value"])
                thresholds = rules_tables.fixed_thresholds(measure)
                if thresholds is None and bounds:
                    thresholds = {level: max(bounds[level][max(bounds[level])]) if level in bounds else None
                                  for level in rules_tables.LEVELS}
                if not by_year and thresholds is None:
                    continue
                combine = statistics.fmean if measure["combined_by"] == "average" else statistics.median
                values = {year: combine(found_values) for year, found_values in by_year.items()}
                complete = thresholds is not None and all(thresholds.get(level) is not None for level in rules_tables.LEVELS)
                found[measure["measure"]] = Measured(
                    values=values,
                    shown={year: rounded(value, measure["decimals"]) for year, value in values.items()},
                    statuses={year: _status(measure["status_rule"], value, thresholds) for year, value in values.items()}
                    if complete else {},
                    thresholds=thresholds,
                )
            self._measured[catchment_id] = found
        return self._measured[catchment_id]

    def scoring(self, catchment_id: str) -> Scoring:
        """The EA Data page's grid: the EA's statuses for each item, with the measured values and thresholds where there are any.
        In its newest year (2025), which the EA's Catchment Data Explorer doesn't have yet, the invertebrates come from
        EA Latest Classes, and the groups of elements are worked out (_work_out_groups)."""
        years = self.scoring_years()
        statuses: dict[str, dict[int, str]] = {}  # item -> year -> the EA's status
        for (item, year), row in self.results.get(catchment_id, {}).items():
            if item in SCORING_ITEMS and year in years:
                statuses.setdefault(item, {})[year] = row["status"]
        # Ecological: with a year from Ecological Classes (2025) the EA doesn't have yet, as on the original.
        ecological = {year: status for year, status in self.ecological.get(catchment_id, {}).items() if year in years}
        if ecological:
            statuses[ECOLOGICAL] = ecological
        # Invertebrates: in a year the EA's Catchment Data Explorer doesn't have yet (2025), from EA Latest Classes.
        latest = self._one(LATEST_CLASSES, catchment_id)
        if latest.get("invertebrates_class") and latest["year"] in years:
            statuses.setdefault(INVERTEBRATES, {}).setdefault(latest["year"], latest["invertebrates_class"])
        measured = self.measured(catchment_id)
        if years:
            self._work_out_groups(statuses, measured, years)

        def measure_row(name: str, item_statuses: dict[int, str], prefer_item: bool) -> ScoringRow:
            found = measured[name]
            cells = {}
            for year in {y for y in found.shown if y in years} | (set(item_statuses) if prefer_item else set()):
                own = found.statuses.get(year)
                status = (item_statuses.get(year) or own) if prefer_item else (own or item_statuses.get(year))
                text = measured_text(found.shown[year]) if year in found.shown else (status or "")
                cells[year] = Cell(text, status)
            return ScoringRow(name, cells, found.thresholds)

        rows: list[ScoringRow] = []
        placed: set[str] = set()
        for item in SCORING_ITEMS:
            item_statuses = statuses.get(item, {})
            configured = self._item_measures(item)
            here = [m for m in configured if m in measured]
            placed.update(configured)
            if len(configured) == 1 and here:
                # One measure: its values in the item's row, coloured by the EA's status, as on the original.
                rows.append(measure_row(here[0], item_statuses, prefer_item=True))
                continue
            if item_statuses:
                rows.append(ScoringRow(item, {year: Cell(status, status) for year, status in item_statuses.items()}))
            rows.extend(measure_row(m, item_statuses, prefer_item=False) for m in here)
        for name in sorted(set(measured) - placed, key=str.lower):
            rows.append(measure_row(name, {}, prefer_item=False))
        return Scoring(years, rows)

    def _item_measures(self, item: str) -> list[str]:
        """EA Measures' measures of a classification item (e.g. Inverts NTAXA (EQR) and Inverts ASPT (EQR) for
        Invertebrates), in order."""
        return [m["measure"] for m in self.rules.measures if rules_tables.key(m["class_item"]) == rules_tables.key(item)]

    def _work_out_groups(self, statuses: dict[str, dict[int, str]], measured: dict[str, Measured], years: list[int]) -> None:
        """Fill in the groups of elements' statuses in the EA Data page's newest year (2025), where the EA hasn't
        classified it yet, as the Power BI works them out (its measures MacrophytesPhytoCombined2025, BQE2025,
        PhysChem2025_Status, pH2025 and HydroMorph2025). A status the EA has is kept. The statuses come from the
        measures' values and thresholds in EA Measures (e.g. Fish (EQR) under 0.4 is Poor).

        One difference, decided in December 2026: Biological quality elements counts the Invertebrates row's own
        status (that year's, from EA Latest Classes), where the Power BI's BQE2025 uses 2019's (POWERBI-BUG-REPORT.md,
        P2). With the 2025 data, it comes to the same for every North Devon waterbody."""
        year, before = years[0], years[1] if len(years) > 1 else None

        def of_measures(items: tuple[str, ...], in_year: int | None = None) -> list[str]:
            """The statuses of the items' measures: in that year, or else each one's latest (the newest of the page's
            years it has a value in)."""
            found = []
            for item in items:
                for name in self._item_measures(item):
                    by_year = measured[name].statuses if name in measured else {}
                    status = by_year.get(in_year) if in_year else next((by_year[y] for y in years if y in by_year), None)
                    if status:
                        found.append(status)
            return found

        def latest(item: str) -> str | None:
            by_year = statuses.get(item, {})
            return by_year[max(by_year)] if by_year else None

        def fill(item: str, status: str | None) -> None:
            if status and year not in statuses.get(item, {}):
                statuses.setdefault(item, {})[year] = status

        def year_before(item: str) -> str | None:
            return statuses.get(item, {}).get(before) if before else None

        # Macrophytes and Phytobenthos Combined: the worse of the two sub elements' latest values.
        fill(COMBINED, _worst(of_measures(COMBINED_ELEMENTS)))
        # Biological: the worst of fish's latest value, the invertebrates and the combined macrophytes and phytobenthos.
        fill(BIOLOGICAL, _worst(of_measures((FISH,)) + [s for s in (latest(INVERTEBRATES), latest(COMBINED)) if s]))
        # Physico-chemical: from its elements' values that year (no lower than Moderate); without any, the year before's.
        found = of_measures(PHYS_CHEM_ELEMENTS, year)
        fill(PHYS_CHEM, _better(_worst(found), PHYS_CHEM_LOWEST) if found else year_before(PHYS_CHEM))
        # pH: the worse of pH Lower and pH Upper that year; without either, the year before's.
        found = of_measures((PH,), year)
        fill(PH, _worst(found) if found else year_before(PH))
        # Hydromorphological: the year before's. (The Power BI works it out from that year's hydrology and morphology,
        # which the EA doesn't have for a year it hasn't classified, so it shows the year before's too.)
        fill(HYDROMORPHOLOGY, year_before(HYDROMORPHOLOGY))

    def failing_elements(self, catchment_id: str) -> list[str]:
        """The original's ten items that are Moderate, Poor or Bad in the EA's latest year for the catchment (its
        elements' results are the EA's, so a later year from Ecological Classes doesn't count)."""
        results = self.results.get(catchment_id, {})
        years = [year for item, year in results if item == ECOLOGICAL]
        if not years:
            return []
        year = max(years)
        failing = [
            item for (item, y), row in results.items()
            if y == year and item.casefold() in FAILING_ITEMS and row["status"] in FAILING_STATUSES
        ]
        return sorted(failing, key=str.lower)

    def reasons(self, catchment_id: str) -> list[str]:
        """The reasons the EA gives for not achieving good, in its latest cycle, listed as the original did (its
        RNAG Activity HTML measure): each activity, except those that say nothing about the cause, and "Suspect data
        (Fish)" for an element whose data the EA suspects. (The original also checked that a suspect data row is an
        RNAG, not an RFD. The EA's file here doesn't keep that, and North Devon's one RFD duplicates an RNAG.)"""
        rnags = self.location.dataset(RNAGS)
        rows = rnags.rows_for(catchment_id) if rnags else []
        if not rows:
            return []
        cycle = max(row["cycle"] or 0 for row in rows)
        latest = [row for row in rows if (row["cycle"] or 0) == cycle]
        found = {row["activity"].strip() for row in latest
                 if row["activity"] and row["activity"].strip().casefold() not in NO_REASONS}
        found |= {f"{SUSPECT_DATA} ({row['element']})" for row in latest if row["source_type"] == SUSPECT_DATA and row["element"]}
        return sorted(found, key=str.lower)

    def river_info(self, catchment: dict[str, Any]) -> dict[str, Any]:
        """The River Information box: the EA's area, river length and rivers up and downstream, and the Waterbody
        Lookup's river system. The rivers are (text, catchment ID to link to, or None)."""
        return {
            "area_ha": catchment.get("area_ha"), "length_km": catchment["river_length_km"],
            "river_system": self._one(WATERBODY_FIGURES, catchment["id"]).get("river_system"),
            "upstream": self._river_ids(catchment["upstream_ids"], catchment.get("neighbour_names")),
            "downstream": self._river_ids(catchment["downstream_ids"], catchment.get("neighbour_names")),
        }

    def _river_ids(self, ids: list[str] | None, outside: dict[str, str] | None = None) -> list[tuple[str, str | None]]:
        """Rivers by the EA's IDs: linked if one of the location's catchments, and named from the catchments table, or
        for one that isn't imported (e.g. an estuary), as the EA's page names it (`outside`), or else by its ID."""
        here = self.location.catchment_ids()
        names = {**(outside or {}), **self.location.names}
        return [
            (names[i], i) if i in here else (names.get(i, i), None)
            for i in ids or []
        ]

    def overflows(self, catchment_id: str) -> dict[str, list[dict[str, Any]]]:
        """The catchment's storm overflows' rows (every year), by the name the Sewerage Data page gives each: its
        site name, or where the return has one name for outlets in different places in a year (e.g. MIDDLE MARWOOD
        STW_SSO_MARWOOD, two storm tanks 10 m apart), the name and the outlet's grid reference, e.g. MIDDLE MARWOOD
        STW_SSO_MARWOOD (SS 5331 3739). The return's IDs can't be used: there are none before 2023, and they changed
        in 2024. Rows with the same name and place in a year can't be told apart, so they're one overflow (as the
        original's table, which grouped by site name, had everything)."""
        dataset = self.location.dataset(OVERFLOWS)
        rows = dataset.rows_for(catchment_id) if dataset else []
        places: dict[tuple[str, int], set[str]] = {}
        for row in rows:
            places.setdefault((row["site_name"] or "", row["year"]), set()).add(_place(row.get("grid_reference")))
        several = {name for (name, _), found in places.items() if len(found) > 1}
        named: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            name, place = row["site_name"] or "", _place(row.get("grid_reference"))
            named.setdefault(f"{name} ({place})" if name in several and place else name, []).append(row)
        return named

    def discharges(self, catchment_id: str) -> Discharges:
        overflows = self.location.dataset(OVERFLOWS)
        if not overflows:
            return Discharges([], [], None)
        everywhere = [row for rows in overflows.rows.values() for row in rows]
        years = sorted({row["year"] for row in everywhere})[-OVERFLOW_YEARS:]
        companies = {row["company"] for row in everywhere if row["company"]}
        sites: dict[str, dict[int, float]] = {}
        for name, rows in self.overflows(catchment_id).items():
            for row in rows:
                # Blank hours mean no figure (e.g. no monitor yet): such overflows are left out, as on the original.
                if row["year"] in years and row["spill_hours"] is not None:
                    by_year = sites.setdefault(name, {})
                    by_year[row["year"]] = by_year.get(row["year"], 0) + row["spill_hours"]
        return Discharges(years, sorted(sites.items()), companies.pop() if len(companies) == 1 else None)

    def outlets(self, catchment_id: str) -> list[tuple[float, float, str]]:
        """Where the catchment's overflows are, from their latest year: (latitude, longitude, name). Every overflow
        with spill hours in any year, as the Power BI's map has every year (the table has only the last few)."""
        points = []
        for name, rows in sorted(self.overflows(catchment_id).items()):
            placed = [row for row in rows if row["latitude"] is not None]
            if placed and any(row["spill_hours"] is not None for row in rows):
                latest = max(placed, key=lambda row: row["year"])
                points.append((latest["latitude"], latest["longitude"], name))
        return points

    def obstacles(self, catchment_id: str) -> list[dict[str, Any]]:
        obstacles = self.location.dataset(OBSTACLES)
        rows = obstacles.rows_for(catchment_id) if obstacles else []
        return sorted(rows, key=lambda row: (row["ea_id"] is None, row["ea_id"] or 0))

    def obstacle_points(self, catchment_id: str) -> list[tuple[float, float, str]]:
        """Where the obstacles are: (latitude, longitude, e.g. 'culvert, EA ID 39245')."""
        return [
            (o["latitude"], o["longitude"], ", ".join(str(part) for part in (o["obstacle_type"], o["ea_id"] and f"EA ID {o['ea_id']}") if part))
            for o in self.obstacles(catchment_id)
        ]

    def habitat(self, catchment: dict[str, Any]) -> list[dict[str, Any]]:
        """The catchment's habitats: each one's area in hectares, its share of all the catchment's habitat areas added
        up (%, so the five make 100%, as the original's Habitat % of Catchment did: not of the catchment's own area),
        and its relative coverage from that share, with Rating Bands' Habitat coverage (none for a habitat without
        bands)."""
        habitat = self.location.dataset(HABITAT)
        rows = [{**row, "area_ha": row["area_m2"] / 10_000} for row in (habitat.rows_for(catchment["id"]) if habitat else [])]
        total = math.fsum(row["area_ha"] for row in rows)
        for row in rows:
            row["share"] = 100 * row["area_ha"] / total if total else None
            row["relative_coverage"] = (self.rules.band(HABITAT_COVERAGE, row["habitat"], row["share"])
                                        if self.rules.has_band(HABITAT_COVERAGE, row["habitat"]) else None)
        return rows

    # -------------------------------------------------------------------------
    #  The hand-written analysis (River Status page)
    # -------------------------------------------------------------------------

    def river_text(self, catchment_id: str) -> dict[str, Any]:
        """The catchment's row in River Status Text, or an empty one."""
        return self._one(RIVER_TEXT, catchment_id)

    # -------------------------------------------------------------------------
    #  The Catchment Ranking (the North Devon Biosphere's method, with Ranking Points and EA Measures)
    # -------------------------------------------------------------------------

    def ranking(self, catchment_id: str) -> int | None:
        """The catchment's place among the location's catchments by their ranking score, highest first (two with the
        same score share a place, and the next is left out: 1, 2, 2, 4). None if it has no score."""
        return self._ranks.get(catchment_id)

    def ranked(self) -> int:
        """How many of the location's catchments are ranked (the 92 in "Catchment Ranking: 68/92")."""
        return len(self._ranks)

    @cached_property
    def _ranks(self) -> dict[str, int]:
        scores = {c["id"]: score for c in self.location.catchments if (score := self.ranking_score(c["id"])) is not None}
        return {catchment_id: 1 + sum(other > score for other in scores.values()) for catchment_id, score in scores.items()}

    def ranking_score(self, catchment_id: str) -> float | None:
        """The points for its latest ecological status (Ranking Points), plus the average of its parameters' scores
        (`ranking_parameters`), those it has. None if its status has no points, or it has no parameter."""
        points = self.rules.ranking_points(ECOLOGICAL, self.status(catchment_id))
        known = [score for score in self.ranking_parameters(catchment_id).values() if score is not None]
        if points is None or not known:
            return None
        return points + statistics.fmean(known)

    def ranking_parameters(self, catchment_id: str) -> dict[str, float | None]:
        """Each of the ranking's parameters' scores for the catchment, from 0 to 1 (None where it has none):

        - each of EA Measures' ranking groups (e.g. Invertebrates): the average of its measures' scores, each from
          the measure's latest value as the EA Data page shows it (rounded), on a scale through its thresholds
          (`standardised`). (The Biosphere's workbook used the values before rounding, but for Phosphate's: this
          is closer to its ranking, and is what the public sees.)
        - each of Ranking Points' items but Ecological (e.g. Hydrological Regime): the points for its latest status
          on the EA Data page (the EA's, or where the EA hasn't classified the item that year, the worst of its
          measures' statuses, as for pH in 2025)
        """
        years = self.scoring_years()
        measured = self.measured(catchment_id)
        groups: dict[str, list[float]] = {}
        for measure in self.rules.measures:
            group = measure.get("ranking_group")
            if not group:
                continue
            scores = groups.setdefault(group, [])
            found = measured.get(measure["measure"])
            latest = max((y for y in (found.shown if found else {}) if y in years), default=None)
            if latest is None or found.thresholds is None:
                continue
            score = standardised(found.shown[latest], found.thresholds, measure["ranking_worst"], measure["ranking_best"])
            if score is not None:
                scores.append(score)
        parameters = {group: statistics.fmean(scores) if scores else None for group, scores in groups.items()}
        for item in self.rules.points:
            if item == rules_tables.key(ECOLOGICAL):
                continue
            name = next((i for i in SCORING_ITEMS if rules_tables.key(i) == item), item)
            status = self._latest_status(catchment_id, name, years)
            parameters[name] = self.rules.ranking_points(name, status)
        return parameters

    def _latest_status(self, catchment_id: str, item: str, years: list[int]) -> str | None:
        """The item's status in the latest of these years that has one: the EA's, or the worst of its measures'."""
        the_eas = {year: row["status"] for (found, year), row in self.results.get(catchment_id, {}).items()
                   if rules_tables.key(found) == rules_tables.key(item) and year in years}
        worst: dict[int, str] = {}
        measured = self.measured(catchment_id)
        for measure in self.rules.measures:
            if rules_tables.key(measure["class_item"]) == rules_tables.key(item) and measure["measure"] in measured:
                for year, status in measured[measure["measure"]].statuses.items():
                    if year in years:
                        worst[year] = max(worst.get(year, status), status, key=lambda s: _rank(s, STATUS_ORDER))
        by_year = {**worst, **the_eas}
        return by_year[max(by_year)] if by_year else None

    # -------------------------------------------------------------------------
    #  Risk Levels
    # -------------------------------------------------------------------------

    def risks(self, catchment_id: str, tiles: list[str]) -> list[tuple[str, str | None]]:
        """The Risk Levels tiles: (name, level) for each of the tiles, in that order. None where there's no figure,
        or the rules don't give it a level."""
        catchment = next((c for c in self.location.catchments if c["id"] == catchment_id), {"id": catchment_id})
        levels = []
        for tile in tiles:
            name = RISK_NAMES[tile]
            if tile in ESME_COLUMNS:
                level = self.rules.level(ESME_RULE, name, self._one(ESME, catchment_id).get(ESME_COLUMNS[tile]))
            elif tile == "sww_treated_sewage":
                level = self.rules.band(name, None, self.treated_sewage_phosphate(catchment_id))
            elif tile == "sww_overflows":
                level = self.rules.band(name, None, self.spill_hours(catchment_id))
            elif tile == "private_sewage":
                level = self.rules.band(name, None, self.properties(catchment)["private_per_ha"])
            else:
                load = self.livestock_load(catchment_id)
                level = self.rules.band(name, None, load["total"] if load else None)
            levels.append((name, level))
        return levels

    def latest_phosphate(self, catchment_id: str) -> float | None:
        """The catchment's latest phosphate (mg/l), as the Power BI's LatestPhosphate: the value of EA Measures'
        phosphate measure (the median of its facts, not rounded) in the latest of the EA Data page's years that has
        one. None if it has none."""
        years = self.scoring_years()
        measured = self.measured(catchment_id)
        for measure in self.rules.measures:
            if rules_tables.key(measure["class_item"]) == rules_tables.key(PHOSPHATE_ITEM) and measure["measure"] in measured:
                values = {year: value for year, value in measured[measure["measure"]].values.items() if year in years}
                if values:
                    return values[max(values)]
        return None

    def treated_sewage_phosphate(self, catchment_id: str, year: int = TREATED_SEWAGE_YEAR) -> float | None:
        """The phosphate (mg/l) estimated to come from the water company's treated sewage in that year (the SWW
        Treated Sewage tile, for 2025): SAGIS's Continuous share of the phosphate that year (%) / 100 times the latest
        phosphate, as the Power BI's "Phosphate from Treated Sewage" does. None if either is missing."""
        _, groups = self.phosphate_discharges(catchment_id)
        share = dict(groups).get(CONTINUOUS, {}).get(year)
        latest = self.latest_phosphate(catchment_id)
        return share / 100 * latest if share is not None and latest is not None else None

    def stw_phosphate(self, catchment_id: str) -> list[tuple[int, float | None]]:
        """The Sewerage Data page's estimated phosphate (mg/l) from treatment works, for each of SAGIS's years (2025 and
        2030, if there are none): (year, its treated_sewage_phosphate), None where there's no figure."""
        years, _ = self.phosphate_discharges(catchment_id)
        return [(year, self.treated_sewage_phosphate(catchment_id, year)) for year in years or [TREATED_SEWAGE_YEAR, 2030]]

    def main_pressure(self, catchment_id: str) -> str | None:
        """The main pressure stopping the catchment reaching Good, as the Waterbody Lookup has it (e.g. Mix), or N/A
        where it has none and the catchment is at Good. None if neither."""
        pressure = self._one(WATERBODY_FIGURES, catchment_id).get("main_pressure")
        if pressure:
            return pressure
        return MAIN_PRESSURE_NONE if self.status(catchment_id) == "Good" else None

    def spill_hours(self, catchment_id: str) -> float | None:
        """The hours all the catchment's storm overflows spilled in the latest year of the location's returns (the
        SWW Overflows tile). As on the original, a catchment with no overflows that year has 0 hours, and an
        overflow with no figure adds nothing. None if the location has no returns."""
        overflows = self.location.dataset(OVERFLOWS)
        everywhere = [row for rows in (overflows.rows.values() if overflows else []) for row in rows]
        if not everywhere:
            return None
        year = max(row["year"] for row in everywhere)
        return math.fsum(row["spill_hours"] for row in overflows.rows_for(catchment_id)
                         if row["year"] == year and row["spill_hours"] is not None)

    def livestock_load(self, catchment_id: str) -> dict[str, float] | None:
        """The nitrogen and phosphate the catchment's livestock give, in kg a year per km²: each kind's density times
        its Livestock Factors, added up (the Livestock tile). None if it has no livestock figures."""
        dataset = self.location.dataset(LIVESTOCK)
        rows = dataset.rows_for(catchment_id) if dataset else []
        factors = {rules_tables.key(name): row for name, row in self.rules.livestock_factors.items()}
        used = [(row["density"] or 0.0, factors[rules_tables.key(row["livestock"])]) for row in rows
                if rules_tables.key(row["livestock"]) in factors]
        if not used:
            return None
        nitrogen = math.fsum(density * factor["nitrogen_kg"] for density, factor in used)
        phosphate = math.fsum(density * factor["phosphate_kg"] for density, factor in used)
        return {"nitrogen": nitrogen, "phosphate": phosphate, "total": nitrogen + phosphate}

    def interventions(self, catchment_id: str) -> list[tuple[str, list[dict[str, Any]]]]:
        """The River Status page's interventions: the catchment's rows in Intervention Waterbodies, each with its
        type's name, in the parts of the Intervention Summary table (e.g. Priority interventions), by number."""
        dataset = self.location.dataset(INTERVENTION_WATERBODIES)
        kinds = {row["number"]: row for row in self.intervention_types()}
        groups: dict[str, list[dict[str, Any]]] = {part.name: [] for part in self.intervention_summary()}
        for row in sorted(dataset.rows_for(catchment_id) if dataset else [], key=lambda row: row["intervention"]):
            kind = kinds.get(row["intervention"], {})
            groups.setdefault((kind.get("summary_group") or "").strip(), []).append(
                {**row, "name": kind.get("name") or f"Intervention {row['intervention']}"}
            )
        return [(name, rows) for name, rows in groups.items() if rows]

    # -------------------------------------------------------------------------
    #  Land use and sewerage (Land Use Data and Sewerage Data pages)
    # -------------------------------------------------------------------------

    def farms(self, catchment_id: str) -> int | None:
        return self._one(WATERBODY_FIGURES, catchment_id).get("number_of_farms")

    def livestock(self, catchment: dict[str, Any]) -> list[dict[str, Any]]:
        """The catchment's livestock: number (or its note, e.g. Less than 5), density per km² (100 ha), and its
        density rating, with Rating Bands' Livestock density for its kind."""
        dataset = self.location.dataset(LIVESTOCK)
        return [{**row, "density_rating": self.rules.band(LIVESTOCK_DENSITY, row["livestock"], row["density"])
                 if self.rules.has_band(LIVESTOCK_DENSITY, row["livestock"]) else None}
                for row in (dataset.rows_for(catchment["id"]) if dataset else [])]

    def phosphate(self, catchment_id: str) -> tuple[list[int], list[tuple[str, dict[int, float]]]]:
        """The years, and each source's share of the phosphate in each year (%), by source."""
        dataset = self.location.dataset(PHOSPHATE)
        rows = dataset.rows_for(catchment_id) if dataset else []
        sources: dict[str, dict[int, float]] = {}
        for row in rows:
            sources.setdefault(row["source"], {})[row["year"]] = row["percent"]
        return sorted({row["year"] for row in rows}), sorted(sources.items(), key=lambda item: item[0].lower())

    def phosphate_discharges(self, catchment_id: str) -> tuple[list[int], list[tuple[str, dict[int, float]]]]:
        """The EA's split of the phosphate into Continuous and Diffuse, for the Sewerage Data page."""
        dataset = self.location.dataset(PHOSPHATE_SPLIT)
        rows = dataset.rows_for(catchment_id) if dataset else []
        groups: dict[str, dict[int, float]] = {}
        for row in rows:
            groups.setdefault(row["source"].strip().capitalize(), {})[row["year"]] = row["percent"]
        years = sorted({year for by_year in groups.values() for year in by_year})
        return years, sorted(groups.items(), key=lambda group: _rank(group[0], DISCHARGES))

    def properties(self, catchment: dict[str, Any]) -> dict[str, Any]:
        """Properties on public and private sewerage, and private sewerage per hectare of the catchment (its area from
        its boundary, as the EA works it out). The last is the Private Sewage tile."""
        row = self._one(WATERBODY_FIGURES, catchment["id"])
        private, area = row.get("private_sewerage_properties"), catchment.get("area_ha")
        return {
            "public": row.get("public_sewerage_properties"),
            "private": private,
            "private_per_ha": private / area if private is not None and area else None,
        }

    def improvements(self, catchment_id: str) -> list[dict[str, Any]]:
        """The catchment's planned storm overflow improvements, each named by its site, or where a site has several
        overflows into the waterbody, its site and Water UK's ID, e.g. OKEHAMPTON STW (SWW0562). By name."""
        dataset = self.location.dataset(IMPROVEMENTS)
        rows = dataset.rows_for(catchment_id) if dataset else []
        sites: dict[str, int] = {}
        for row in rows:
            site = row["site_name"] or row["unique_id"]
            sites[site] = sites.get(site, 0) + 1
        named = [{**row, "site_name": site if sites[site] == 1 else f"{site} ({row['unique_id']})"}
                 for row in rows for site in [row["site_name"] or row["unique_id"]]]
        return sorted(named, key=lambda row: row["site_name"].lower())

    def treatment_works(self, catchment_id: str) -> list[dict[str, Any]]:
        """The water company's treatment works that discharge into the catchment, by name, each with the phosphate
        limit on its permit now (`limit`): its AMP8 limit, or its AMP7 limit if it has none for AMP8, as the Power BI's
        Current Phosphate Limit. None if it has neither."""
        dataset = self.location.dataset(TREATMENT_WORKS)
        rows = dataset.rows_for(catchment_id) if dataset else []
        return [{**row, "limit": row["amp8_limit"] if row["amp8_limit"] is not None else row["amp7_limit"]}
                for row in sorted(rows, key=lambda row: row["works_name"])]

    def priority_flags(self, catchment_id: str) -> list[tuple[str, str | None]]:
        """The Sewerage Data page's Priority Flags: (label, Y or N) for each. Y if any of the catchment's overflows in
        Water UK's plan has Y, otherwise N (also where it has none, as on the Power BI). None where its overflows
        have no value at all, e.g. if the plan was uploaded before the flags were read, or there's no plan."""
        dataset = self.location.dataset(IMPROVEMENTS)
        if not dataset:
            return [(label, None) for label in PRIORITY_FLAGS]
        rows = dataset.rows_for(catchment_id)
        flags = []
        for label, column in PRIORITY_FLAGS.items():
            values = [str(row[column]).strip().casefold() for row in rows if row[column] is not None]
            flags.append((label, "Y" if "y" in values else "N" if values or not rows else None))
        return flags

    def inspections(self, catchment: dict[str, Any] | None) -> Inspections:
        """The EA Inspections tab's tables for the operational catchment the catchment is in, from the location's rows of
        EA Inspection Figures and EA Inspection Actions. Each is A to Z, as on the Power BI, with the actions' Total
        last. Empty before a catchment is chosen."""
        area = catchment["operational_catchment"] if catchment else None
        found = self._area_rows(INSPECTION_FIGURES, area)
        tables: dict[str, list[tuple[str, float | None]]] = {title: [] for title in INSPECTION_TABLES}
        for row in sorted(found, key=lambda row: row["metric"].casefold()):
            name = row["metric"].casefold()
            title = next((t for t, word in reversed(INSPECTION_TABLES.items()) if word and word in name), "Inspections")
            tables[title].append((row["metric"], row["value"]))
        actions, total = [], None
        for row in sorted(self._area_rows(INSPECTION_ACTIONS, area), key=lambda row: row["action"].casefold()):
            if row["action"].casefold() == INSPECTION_TOTAL.casefold():
                total = row["value"]
            else:
                actions.append((row["action"], row["value"]))
        return Inspections(area, list(tables.items()), actions, total)

    def _area_rows(self, table: str, area: str | None) -> list[dict[str, Any]]:
        """A table about operational catchments: the location's rows for this one."""
        dataset = self.location.dataset(table)
        if not dataset or not area:
            return []
        return [row for row in dataset.rows_for(self.location.id) if row["operational_catchment"] == area]

    def area_catchments(self, catchment: dict[str, Any] | None) -> list[str]:
        """The IDs of the location's catchments in the same operational catchment as this one (every one before a
        catchment is chosen, and just this one if it has no operational catchment)."""
        if not catchment:
            return [c["id"] for c in self.location.catchments]
        area = catchment["operational_catchment"]
        return [c["id"] for c in self.location.catchments if area and c["operational_catchment"] == area] or [catchment["id"]]

    def company(self) -> str | None:
        """The water company, if the location's storm overflows all belong to one."""
        overflows = self.location.dataset(OVERFLOWS)
        companies = {row["company"] for rows in (overflows.rows.values() if overflows else []) for row in rows if row["company"]}
        return companies.pop() if len(companies) == 1 else None

    # -------------------------------------------------------------------------
    #  About the whole location
    # -------------------------------------------------------------------------

    def location_text(self) -> dict[str, Any]:
        """The location's row in Location Text, or an empty one."""
        return self._one(LOCATION_TEXT, self.location.id)

    def areas(self) -> list[Area]:
        """The location's management catchments, each followed by its operational catchments, by name.

        A management catchment that covers the whole location is the Catchment
        Dashboard's front page, so it has no folder of its own.
        """
        groups: dict[tuple[str, str], tuple[int | None, list[str], str | None]] = {}
        for c in self.location.catchments:
            for kind, name, ea_id, parent in (
                ("management", c["management_catchment"], c["management_catchment_id"], None),
                ("operational", c["operational_catchment"], c["operational_catchment_id"], c["management_catchment"]),
            ):
                if name:
                    groups.setdefault((kind, name), (ea_id, [], parent))[1].append(c["id"])
        everything = {c["id"] for c in self.location.catchments}
        areas = [
            Area(kind, ea_id, name, slug(name), ids, parent)
            for (kind, name), (ea_id, ids, parent) in groups.items()
        ]
        for area in areas:
            if area.kind == "management" and set(area.catchment_ids) == everything:
                area.slug = ""
        # Two areas with the same name (e.g. a management and an operational
        # catchment) get the EA's ID added to their folders, so each has its own.
        clashes = [area for area in areas if area.slug and sum(a.slug == area.slug for a in areas) > 1]
        for area in clashes:
            area.slug = f"{area.slug}-{area.ea_id}"
        management = sorted((a for a in areas if a.kind == "management"), key=lambda a: a.name.lower())
        ordered = []
        for top in management:
            ordered.append(top)
            ordered.extend(sorted((a for a in areas if a.kind == "operational" and a.parent == top.name), key=lambda a: a.name.lower()))
        return ordered

    def latest_year(self) -> int | None:
        return self.years[0] if self.years else None

    def class_counts(self, ids: list[str]) -> list[tuple[str, int | None]]:
        """How many of these catchments have each ecological status in the latest year: every status, best first (None for none)."""
        counts: dict[str, int] = {}
        year = self.latest_year()
        for catchment_id in ids:
            status = self.ecological.get(catchment_id, {}).get(year)
            if status:
                counts[status] = counts.get(status, 0) + 1
        statuses = STATUS_ORDER + sorted((s for s in counts if s not in STATUS_ORDER), key=lambda s: _rank(s, STATUS_ORDER))
        return [(status, counts.get(status)) for status in statuses]

    def total(self, table: str, column: str, ids: list[str]) -> Total:
        """A column added up over these catchments."""
        dataset = self.location.dataset(table)
        known = [row[column] for i in ids for row in (dataset.rows_for(i)[:1] if dataset else []) if row[column] is not None]
        return Total(sum(known) if known else None, len(known), len(ids))

    def overflow_count(self, ids: list[str]) -> int | None:
        """How many storm overflows discharge into these catchments, in the latest year of the returns."""
        overflows = self.location.dataset(OVERFLOWS)
        if not overflows or not overflows.rows:
            return None
        latest = max(row["year"] for rows in overflows.rows.values() for row in rows)
        return sum(1 for i in ids for rows in self.overflows(i).values() if any(row["year"] == latest for row in rows))

    def habitat_totals(self, ids: list[str]) -> tuple[list[dict[str, Any]], Total]:
        """Each habitat's area over these catchments, and its share of all their habitat areas added up (as the
        original's Habitat % of Catchment did over the catchments chosen)."""
        habitat = self.location.dataset(HABITAT)
        covered = [i for i in ids if habitat and habitat.rows_for(i)]
        totals: dict[str, float] = {}
        for i in covered:
            for row in habitat.rows_for(i):
                totals[row["habitat"]] = totals.get(row["habitat"], 0) + row["area_m2"] / 10_000
        whole = sum(totals.values())
        rows = [{"habitat": name, "area_ha": area, "share": 100 * area / whole if whole else None} for name, area in totals.items()]
        return sorted(rows, key=lambda row: row["habitat"].lower()), Total(whole or None, len(covered), len(ids))

    # -------------------------------------------------------------------------
    #  Intervention Management
    # -------------------------------------------------------------------------

    def intervention_types(self) -> list[dict[str, Any]]:
        """The location's types of intervention, by number, each with the summary's No. of RWBs (its rows in
        Intervention Waterbodies) and Estimated Cost (theirs added up; None if none has a cost)."""
        dataset = self.location.dataset(INTERVENTION_WATERBODIES)
        everywhere = [row for rows in (dataset.rows.values() if dataset else []) for row in rows]
        types = []
        for row in self._numbered(INTERVENTION_TYPES):
            mine = [r for r in everywhere if r["intervention"] == row["number"]]
            costs = [r["estimated_cost"] for r in mine if r["estimated_cost"] is not None]
            types.append({**row, "summary_rwbs": len(mine), "summary_cost": math.fsum(costs) if costs else None})
        return types

    def unit_costs(self) -> list[dict[str, Any]]:
        """The types of intervention with a typical cost (Unit Cost of Interventions), by number."""
        return [row for row in self._numbered(INTERVENTION_TYPES) if row["typical_cost"]]

    def intervention_summary(self) -> list[SummaryPart]:
        """The summary table's parts (e.g. Priority interventions), in the order of their lowest numbers."""
        parts: dict[str, list[dict[str, Any]]] = {}
        for row in self.intervention_types():
            parts.setdefault(row["summary_group"].strip(), []).append(row)
        return [SummaryPart(name, rows) for name, rows in parts.items()]

    def intervention_total(self) -> SummaryPart:
        """Every type of intervention, for the summary table's overall total."""
        return SummaryPart("Overall total", self.intervention_types())

    def intervention_waterbodies(self, number: int) -> list[tuple[str, list[dict[str, Any]]]]:
        """The waterbodies that need intervention type `number`, in its groups: (heading, rows), each by
        waterbody name. A group's heading is its line in the type's `groups` (empty if there's no such line)."""
        dataset = self.location.dataset(INTERVENTION_WATERBODIES)
        kind = next((row for row in self.intervention_types() if row["number"] == number), {})
        headings = [line.strip() for line in (kind.get("groups") or "").splitlines() if line.strip()]
        groups: dict[int, list[dict[str, Any]]] = {}
        for catchment in self.location.catchments:  # by name
            for row in dataset.rows_for(catchment["id"]) if dataset else []:
                if row["intervention"] == number:
                    groups.setdefault(row["group_number"], []).append({**row, "catchment_id": catchment["id"], "name": catchment["name"]})
        return [
            (headings[group - 1] if 0 < group <= len(headings) else "", rows)
            for group, rows in sorted(groups.items())
        ]

    def _numbered(self, table: str) -> list[dict[str, Any]]:
        """A location's rows in a table numbered 1, 2, 3, ..., in number order."""
        dataset = self.location.dataset(table)
        return sorted(dataset.rows_for(self.location.id) if dataset else [], key=lambda row: row["number"])

    def _one(self, table: str, key: Any) -> dict[str, Any]:
        """The row for a catchment (or the location) in a table with one row each, or an empty one."""
        dataset = self.location.dataset(table)
        rows = dataset.rows_for(key) if dataset else []
        return rows[0] if rows else {}


def standardised(value: float, thresholds: dict[str, float | None], worst: float | None, best: float | None) -> float | None:
    """A measure's value on a scale from 0 to 1 for the ranking, as the Biosphere's EA Standardised Scoring workbook
    did: 0 at `worst`, 0.2 at its Poor threshold, 0.4 at Moderate, 0.6 at Good, 0.8 at High and 1 at `best`, in
    straight lines between (lower is better where `best` is below `worst`). Beyond either end it's 0 or 1. None if it
    has no scale."""
    if worst is None or best is None or worst == best or any(thresholds.get(level) is None for level in rules_tables.LEVELS):
        return None
    points = [(worst, 0.0), (thresholds["poor"], 0.2), (thresholds["moderate"], 0.4), (thresholds["good"], 0.6),
              (thresholds["high"], 0.8), (best, 1.0)]
    sign = 1 if best > worst else -1
    for (low, low_score), (high, high_score) in reversed(list(zip(points, points[1:]))):
        if sign * value > sign * low:  # above the line's bottom (below it, if lower is better)
            score = high_score if high == low else low_score + 0.2 * (value - low) / (high - low)
            return min(1.0, max(0.0, score))
    return 0.0


def rounded(value: float, decimals: int) -> float:
    """Rounded with halves up, as Excel and Power BI show it (0.0465 is 0.047)."""
    return float(Decimal(repr(value)).quantize(Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP))


def _status(rule: str, value: float, thresholds: dict[str, float]) -> str:
    """A value's status from its thresholds (EA Measures' status_rule): High if it's above (or at, or below) the High
    threshold, and so on, Bad if it's none of them."""
    for level in rules_tables.LEVELS:
        limit = thresholds[level]
        if (rule == "at or above" and value >= limit) or (rule == "above" and value > limit) or (rule == "below" and value < limit):
            return level.capitalize()
    return "Bad"


def measured_text(value: float | None) -> str:
    """A measured value or threshold as on the original's EA Data page: at least 2 decimal places (0.36, 89.69,
    100.00), more if given (0.057)."""
    if value is None:
        return ""
    text = f"{value:.2f}"
    return text if float(text) == value else re.sub(r"0+$", "", f"{value:.6f}")


def _worst(statuses: list[str]) -> str | None:
    """The worst of some statuses (e.g. Poor of Good and Poor), or None if there are none."""
    return max(statuses, key=lambda s: _rank(s, STATUS_ORDER)) if statuses else None


def _better(first: str | None, second: str) -> str | None:
    """The better of two statuses (e.g. Moderate of Poor and Moderate); None if the first is."""
    return min(first, second, key=lambda s: _rank(s, STATUS_ORDER)) if first else None


def _rank(name: str, order: list[str]) -> tuple[int, str]:
    """Sorts names by their place in order, then any others alphabetically."""
    lowered = [o.lower() for o in order]
    key = name.strip().lower()
    return (lowered.index(key), "") if key in lowered else (len(order), key)


def _place(grid_reference: str | None) -> str:
    """A grid reference written one way, so the same place matches across years: SS53313739 and SS 5331 3739 are
    both SS 5331 3739. Empty if there isn't one."""
    text = "".join((grid_reference or "").split()).upper()
    match = re.fullmatch(r"([A-Z]{2})(\d+)", text)
    if not match or len(match.group(2)) % 2:
        return text
    letters, digits = match.groups()
    half = len(digits) // 2
    return f"{letters} {digits[:half]} {digits[half:]}"
