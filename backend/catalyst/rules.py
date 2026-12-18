"""The rules the dashboard's figures are worked out with: the bands, values, factors and points in the
rules tables (Rating Bands, Rating Values, Livestock Factors, EA Measures and Ranking Points, in
schema.yaml), typed in on the admin page like any Excel table.

The data tables hold the data as it came. Publishing (catalyst.publish.figures) works out each
figure from them with these rules: a livestock density's rating, the risk tiles, the EA Data page's
values and the ranking. The EA classification facts' upload uses EA Measures too, to keep only the
facts a measure uses (`picks` and `boundary_level`).

Text is compared ignoring case and spaces at the ends, as the original Power BI dashboard's DAX did.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import sqlalchemy as sa

from catalyst.db import Schema

TABLES = ("rating_bands", "rating_values", "livestock_factors", "ea_measures", "ranking_points")
COMPARISONS = ("above", "at or above", "otherwise")
COMBINED_BY = ("average", "median")
STATUS_RULES = ("at or above", "above", "below")
LEVELS = ("high", "good", "moderate", "poor")  # each threshold is that level's lower boundary (upper, if lower is better)
# The EA's boundary facts for each threshold, e.g. "Good/Moderate Boundary - mg/l" is the Good threshold.
BOUNDARIES = {"high": "High/Good", "good": "Good/Moderate", "moderate": "Moderate/Poor", "poor": "Poor/Bad"}
ALL = "All"  # Rating Bands' applies_to for a rule with one set of bands
ECOLOGICAL = "Ecological"  # Ranking Points' item for the ecological status
# Which EA Measures column must match which of a fact's (EA Facts') columns.
FACT_COLUMNS = {"fact_class_item": "class_item", "fact_name": "fact_name", "fact_code": "fact_code",
                "fact_set_type": "set_type"}


class RulesProblem(Exception):
    """A rule can't be used as it's typed. `problems` lists everything wrong."""

    def __init__(self, problems: list[str]):
        self.problems = problems
        super().__init__(" ".join(problems))


def key(text: Any) -> str:
    """Text as it's compared: no case, and spaces at the ends taken off."""
    return str(text if text is not None else "").strip().casefold()


@dataclass
class Rules:
    bands: dict[tuple[str, str], list[dict[str, Any]]] = field(default_factory=dict)  # (rule, applies_to) -> bands, highest first
    values: dict[tuple[str, str], dict[str, str]] = field(default_factory=dict)  # (rule, applies_to) -> value -> level
    livestock_factors: dict[str, dict[str, Any]] = field(default_factory=dict)  # livestock -> its row
    measures: list[dict[str, Any]] = field(default_factory=list)  # EA Measures' rows, by item and position
    points: dict[str, dict[str, float]] = field(default_factory=dict)  # item -> status -> points

    def band(self, rule: str, applies_to: str | None, figure: float | None) -> str | None:
        """The level of the highest band the figure reaches, for the rule's bands for `applies_to` (or its bands
        for All). None if there's no figure, or no such bands."""
        if figure is None:
            return None
        bands = self.bands.get((key(rule), key(applies_to))) or self.bands.get((key(rule), key(ALL)))
        for band in bands or []:
            if band["comparison"] == "otherwise":
                return band["level"]
            if figure > band["value"] or (band["comparison"] == "at or above" and figure == band["value"]):
                return band["level"]
        return None

    def has_band(self, rule: str, applies_to: str | None) -> bool:
        return bool(self.bands.get((key(rule), key(applies_to))) or self.bands.get((key(rule), key(ALL))))

    def level(self, rule: str, applies_to: str, value: Any) -> str | None:
        """The level Rating Values gives the value (e.g. ESME's "No shade"), or None if it isn't listed."""
        if value is None:
            return None
        text = str(value)
        if isinstance(value, float) and value.is_integer():
            text = str(int(value))
        return self.values.get((key(rule), key(applies_to)), {}).get(key(text))

    def ranking_points(self, item: str, status: str | None) -> float | None:
        return self.points.get(key(item), {}).get(key(status)) if status else None


def load(conn: sa.Connection, schema: Schema) -> Rules:
    """The rules, from their tables (a table that isn't in schema.yaml is empty). Raises RulesProblem if a rule
    can't be used as it's typed."""
    rows = {}
    for name in TABLES:
        table = schema.metadata.tables.get(name)
        rows[name] = [dict(r) for r in conn.execute(sa.select(table).order_by(*table.primary_key.columns)).mappings()] if table is not None else []
    return build(rows)


def build(rows: dict[str, list[dict[str, Any]]]) -> Rules:
    """The rules from each table's rows (by table name). Raises RulesProblem listing everything wrong."""
    problems: list[str] = []
    rules = Rules()
    typed: dict[tuple[str, str], str] = {}  # (rule, applies_to) -> as typed, for a problem's words
    for row in rows.get("rating_bands", []):
        comparison = key(row["comparison"])
        where = f"Rating Bands: {row['rule']}, {row['applies_to']}, {row['level']}"
        if comparison not in COMPARISONS:
            problems.append(f"{where} has the comparison {row['comparison']!r}, which should be {', '.join(COMPARISONS[:-1])} or {COMPARISONS[-1]}.")
            continue
        if comparison != "otherwise" and row["value"] is None:
            problems.append(f"{where} needs a value, as it's {comparison}.")
            continue
        rules.bands.setdefault((key(row["rule"]), key(row["applies_to"])), []).append(
            {"level": row["level"], "comparison": comparison, "value": row["value"]}
        )
        typed.setdefault((key(row["rule"]), key(row["applies_to"])), f"{row['rule']}, {row['applies_to']}")
    for (rule, applies_to), bands in rules.bands.items():
        # Highest first, "at or above" before "above" at the same value, then "otherwise".
        bands.sort(key=lambda b: (b["comparison"] == "otherwise", -(b["value"] or 0), b["comparison"] != "at or above"))
        if sum(b["comparison"] == "otherwise" for b in bands) > 1:
            problems.append(f"Rating Bands: {typed[rule, applies_to]} has more than one band that's otherwise.")
    for row in rows.get("rating_values", []):
        rules.values.setdefault((key(row["rule"]), key(row["applies_to"])), {})[key(row["value"])] = row["level"]
    rules.livestock_factors = {row["livestock"]: row for row in rows.get("livestock_factors", [])}
    for row in rows.get("ea_measures", []):
        where = f"EA Measures: {row['measure']}"
        if key(row["combined_by"]) not in COMBINED_BY:
            problems.append(f"{where} is combined by {row['combined_by']!r}, which should be average or median.")
        if key(row["status_rule"]) not in STATUS_RULES:
            problems.append(f"{where} has the status rule {row['status_rule']!r}, which should be {', '.join(STATUS_RULES[:-1])} or {STATUS_RULES[-1]}.")
        if not any(row.get(column) for column in FACT_COLUMNS):
            problems.append(f"{where} doesn't say which facts are its values (fact_class_item, fact_name, fact_code or fact_set_type).")
        if bool(row.get("ranking_worst") is None) != bool(row.get("ranking_best") is None):
            problems.append(f"{where} needs both ranking_worst and ranking_best, or neither.")
        elif row.get("ranking_group") and row.get("ranking_worst") is None:
            problems.append(f"{where} is in the ranking group {row['ranking_group']}, so needs ranking_worst and ranking_best.")
        rules.measures.append({**row, "combined_by": key(row["combined_by"]), "status_rule": key(row["status_rule"])})
    rules.measures.sort(key=lambda m: (key(m["class_item"]), m["position"], key(m["measure"])))
    for row in rows.get("ranking_points", []):
        rules.points.setdefault(key(row["item"]), {})[key(row["status"])] = row["points"]
    if problems:
        raise RulesProblem(problems)
    return rules


# --- EA Measures and the EA's facts -------------------------------------------------

def picks(measure: dict[str, Any], fact: dict[str, Any]) -> bool:
    """Whether the fact (a row of EA Facts, or of the EA's file as it's read) is one of the measure's values."""
    wanted = {column: measure.get(column) for column in FACT_COLUMNS if measure.get(column)}
    return bool(wanted) and all(key(fact.get(FACT_COLUMNS[column])) == key(text) for column, text in wanted.items())


def boundary_level(measure: dict[str, Any], fact: dict[str, Any]) -> str | None:
    """Which of the measure's thresholds the fact is (high, good, moderate or poor), if it's one of the EA's
    boundary facts the measure reads them from (e.g. "Good/Moderate Boundary - mg/l" for Phosphate), or None."""
    item, unit = measure.get("boundary_class_item"), measure.get("boundary_unit")
    if not item or not unit or key(fact.get("class_item")) != key(item):
        return None
    name = key(fact.get("fact_name"))
    return next((level for level, words in BOUNDARIES.items() if name == key(f"{words} Boundary - {unit}")), None)


def fixed_thresholds(measure: dict[str, Any]) -> dict[str, float | None] | None:
    """The measure's own thresholds, if any are typed in (biology's); None to read the EA's boundaries."""
    found = {level: measure.get(level) for level in LEVELS}
    return found if any(v is not None for v in found.values()) else None


# --- The rules to start with ----------------------------------------------------------
# The original Power BI dashboard's numbers (its DAX measures and Power Query steps), and the North Devon
# Biosphere's for the ranking (EA Standardised Scoring.xlsx). catalyst.importers.store_data fills the rules
# tables with them once; after that they're changed on the admin page like any Excel table.

def _bands(rule: str, applies_to: str, comparison: str, bands: tuple[tuple[str, float], ...], otherwise: str) -> list[dict]:
    rows = [{"rule": rule, "applies_to": applies_to, "level": level, "comparison": comparison, "value": value}
            for level, value in bands]
    return rows + [{"rule": rule, "applies_to": applies_to, "level": otherwise, "comparison": "otherwise", "value": None}]


def _measure(measure: str, class_item: str, position: int, combined_by: str, decimals: int, status_rule: str,
             ranking: tuple[str, float, float] | None = None, fixed: tuple[float, float, float, float] | None = None,
             boundary: tuple[str, str] | None = None, **facts: str) -> dict:
    group, worst, best = ranking or (None, None, None)
    return {
        "measure": measure, "class_item": class_item, "position": position,
        **{column: facts.get(column) for column in FACT_COLUMNS},
        "combined_by": combined_by, "decimals": decimals, "status_rule": status_rule,
        **dict(zip(LEVELS, fixed or (None,) * 4)),
        "boundary_class_item": boundary[0] if boundary else None, "boundary_unit": boundary[1] if boundary else None,
        "ranking_group": group, "ranking_worst": worst, "ranking_best": best,
    }


_SCORE_LEVELS = (("5", "Very Low"), ("4", "Low"), ("3", "Medium"), ("2", "High"), ("1", "Very High"))
_LIVESTOCK = (  # kind, nitrogen kg, phosphate kg, its density rating's Medium above and High above
    ("Beef cattle", 70, 13, 30, 80), ("Dairy cattle", 110, 23, 40, 100), ("Pigs", 20, 5, 30, 100),
    ("Sheep", 13, 3, 100, 300), ("Poultry", 0.6, 0.3, 1000, 5000),
)
_HABITATS = (("Farmland", 60, 40), ("Not Farmed", 40, 8), ("Urban", 6, 3), ("Wetland", 20, 5), ("Woodland", 20, 10))
_EQR = "Macrophytes and Phytobenthos"

STARTING_ROWS: dict[str, list[dict[str, Any]]] = {
    "rating_bands": [
        *(row for kind, _, _, medium, high in _LIVESTOCK
          for row in _bands("Livestock density", kind, "above", (("High", high), ("Medium", medium)), "Low")),
        *_bands("Livestock", ALL, "above",
                (("Very High", 40000), ("High", 20000), ("Medium", 10000), ("Low", 5000)), "Very Low"),
        # Phosphate (mg/l) from treated sewage: the Power BI's "Treated SWW sewerage rating 2025" (December 2026).
        *_bands("SWW Treated Sewage", ALL, "at or above",
                (("Very High", 0.03), ("High", 0.02), ("Medium", 0.01), ("Low", 0.005)), "Very Low"),
        # The original counted seconds: 5,184,000 s is 1,440 hours, and so on. (This tile was Untreated Sewage, and
        # the next Sewage (Private), until the Power BI renamed them in December 2026.)
        *_bands("SWW Overflows", ALL, "above",
                (("Very High", 1440), ("High", 720), ("Medium", 240), ("Low", 120)), "Very Low"),
        *_bands("Private Sewage", ALL, "at or above",
                (("Very High", 1.0), ("High", 0.3), ("Medium", 0.15), ("Low", 0.1)), "Very Low"),
        *(row for habitat, high, medium in _HABITATS
          for row in _bands("Habitat coverage", habitat, "at or above", (("High", high), ("Medium", medium)), "Low")),
    ],
    "rating_values": [
        *({"rule": "ESME", "applies_to": tile, "value": value, "level": level}
          for tile in ("Modification", "Runoff", "Running Dry") for value, level in _SCORE_LEVELS),
        {"rule": "ESME", "applies_to": "Invasive Species", "value": "No", "level": "Low"},
        {"rule": "ESME", "applies_to": "Invasive Species", "value": "One species", "level": "High"},
        {"rule": "ESME", "applies_to": "Overheating", "value": "No shade", "level": "High"},
        {"rule": "ESME", "applies_to": "Overheating", "value": "Medium shade", "level": "Medium"},
        {"rule": "ESME", "applies_to": "Overheating", "value": "Shaded", "level": "Low"},
    ],
    "livestock_factors": [
        {"livestock": kind, "nitrogen_kg": nitrogen, "phosphate_kg": phosphate} for kind, nitrogen, phosphate, _, _ in _LIVESTOCK
    ],
    "ea_measures": [
        _measure("Fish (EQR)", "Fish", 1, "average", 3, "at or above", ("Fish", 0, 1), (0.7, 0.4, 0.2, 0.03),
                 fact_class_item="Fish", fact_name="EQR"),
        _measure("Inverts NTAXA (EQR)", "Invertebrates", 1, "average", 3, "above", ("Invertebrates", 0, 1.7),
                 (0.8, 0.68, 0.56, 0.47), fact_class_item="Invertebrates", fact_code="NTAXA_EQR", fact_set_type="Site"),
        _measure("Inverts ASPT (EQR)", "Invertebrates", 2, "average", 3, "above", ("Invertebrates", 0, 1.3),
                 (0.97, 0.86, 0.72, 0.59), fact_class_item="Invertebrates", fact_code="ASPT_EQR", fact_set_type="Site"),
        # The original never coloured these two Bad (it used Moderate's rule twice); here a value at or below the
        # Poor threshold is Bad, as for the other EQRs (BUG-REPORT.md, C8).
        _measure("Macrophytes Sub Element (EQR)", "Macrophytes Sub Element", 1, "average", 3, "above", (_EQR, 0, 1),
                 (0.8, 0.6, 0.4, 0.2), fact_class_item="Macrophytes Sub Element", fact_code="MEAN_EQR_SITE"),
        _measure("Phytobenthos Sub Element (EQR)", "Phytobenthos Sub Element", 1, "average", 3, "above", (_EQR, 0, 1),
                 (0.8, 0.6, 0.4, 0.2), fact_class_item="Phytobenthos Sub Element", fact_code="MEAN_EQR_SITE"),
        _measure("Ammonia (mg/l)", "Ammonia (Phys-Chem)", 1, "median", 3, "below", ("Ammonia", 3, 0),
                 boundary=("Ammonia (Phys-Chem)", "mg/l"), fact_name="Ammonia (PhysChem)"),
        _measure("Dissolved Oxygen (%)", "Dissolved oxygen", 1, "median", 2, "above", ("Dissolved oxygen", 0, 100),
                 boundary=("Dissolved oxygen", "% saturation"), fact_name="Dissolved Oxygen"),
        _measure("Phosphate (mg/l)", "Phosphate", 1, "median", 3, "below", ("Phosphate", 0.6, 0),
                 boundary=("Phosphate", "mg/l"), fact_name="Phosphate"),
        _measure("Temperature (C)", "Temperature", 1, "median", 2, "below", ("Temperature", 40, 0),
                 boundary=("Temperature", "celsius"), fact_name="Temperature"),
        _measure("pH Lower", "pH", 1, "median", 2, "above", boundary=("pH Lower", "pH Unit"), fact_name="pH (Lower)"),
        _measure("pH Upper", "pH", 2, "median", 2, "below", boundary=("pH Upper", "pH Unit"), fact_name="pH (Upper)"),
    ],
    "ranking_points": [
        *({"item": ECOLOGICAL, "status": status, "points": points}
          for status, points in (("High", 4), ("Good", 3), ("Moderate", 2), ("Poor", 1), ("Bad", 0))),
        *({"item": "pH", "status": status, "points": points}
          for status, points in (("High", 0.8), ("Good", 0.7), ("Moderate", 0.5), ("Poor", 0.3), ("Bad", 0.1))),
        *({"item": "Hydrological Regime", "status": status, "points": points}
          for status, points in (("High", 0.8), ("Supports Good", 0.6), ("Does Not Support Good", 0.4))),
        *({"item": "Morphology", "status": status, "points": points} for status, points in (("High", 0.8), ("Not High", 0.6))),
    ],
}
