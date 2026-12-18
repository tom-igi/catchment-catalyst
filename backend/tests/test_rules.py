"""The rules the dashboards are worked out with, from their tables (catalyst.rules)."""

import pytest

from catalyst import rules
from catalyst.db import load_schema
from catalyst.db.sync import apply_changes

STARTING = rules.build(rules.STARTING_ROWS)


def band(rule, applies_to, comparison, level, value=None):
    return {"rule": rule, "applies_to": applies_to, "comparison": comparison, "level": level, "value": value}


@pytest.mark.parametrize("hours, level", [(1440, "High"), (1440.01, "Very High"), (720.5, "High"), (240, "Low"), (120, "Very Low"),
                                          (121, "Low"), (0, "Very Low")])
def test_above_bands(hours, level):
    assert STARTING.band("SWW Overflows", None, hours) == level  # bands for All


@pytest.mark.parametrize("per_ha, level", [(0.0, "Very Low"), (0.1, "Low"), (0.149, "Low"), (0.15, "Medium"), (0.99, "High"), (1.0, "Very High")])
def test_at_or_above_bands(per_ha, level):
    assert STARTING.band("Private Sewage", None, per_ha) == level


@pytest.mark.parametrize("mg_per_l, level", [(0.0, "Very Low"), (0.0049, "Very Low"), (0.005, "Low"), (0.0199, "Medium"),
                                             (0.02, "High"), (0.03, "Very High")])
def test_treated_sewage_bands(mg_per_l, level):
    # The Power BI's: under 0.005 Very Low, under 0.01 Low, under 0.02 Medium, under 0.03 High, otherwise Very High.
    assert STARTING.band("SWW Treated Sewage", None, mg_per_l) == level


@pytest.mark.parametrize("applies_to, figure, level", [
    ("Beef cattle", 80, "Medium"), ("Beef cattle", 80.01, "High"), ("Beef cattle", 30, "Low"), ("beef cattle ", 30.5, "Medium"),
    ("Poultry", 5000, "Medium"),
])
def test_bands_for_each_kind(applies_to, figure, level):
    assert STARTING.band("Livestock density", applies_to, figure) == level  # the case and spaces don't matter


def test_no_figure_or_no_bands_is_no_level():
    assert STARTING.band("SWW Overflows", None, None) is None
    assert STARTING.band("Livestock density", "Llamas", 50) is None and not STARTING.has_band("Livestock density", "Llamas")
    assert STARTING.has_band("Habitat coverage", "Urban") and STARTING.has_band("Livestock", "anything")  # All's
    # Without an otherwise band, a figure under the lowest has none.
    assert rules.build({"rating_bands": [band("Rule", "All", "above", "High", 10)]}).band("Rule", None, 5) is None


def test_rating_values():
    assert STARTING.level("ESME", "Running Dry", 4) == "Low"
    assert STARTING.level("ESME", "Running Dry", 4.0) == "Low"  # a whole number however it's read
    assert STARTING.level("esme", "Overheating", " no SHADE ") == "High"  # the case and spaces don't matter
    assert STARTING.level("ESME", "Modification", 6) is None  # not listed
    assert STARTING.level("ESME", "Modification", None) is None


def test_ranking_points():
    assert STARTING.ranking_points("Ecological", "Moderate") == 2
    assert STARTING.ranking_points("Hydrological Regime", "Supports Good") == 0.6
    assert STARTING.ranking_points("Morphology", None) is None and STARTING.ranking_points("Fish", "Good") is None


def test_ea_measures_are_in_their_items_order():
    names = [m["measure"] for m in STARTING.measures if m["class_item"] in ("Invertebrates", "pH")]
    assert names == ["Inverts NTAXA (EQR)", "Inverts ASPT (EQR)", "pH Lower", "pH Upper"]


def test_a_measure_picks_its_facts():
    ntaxa = next(m for m in STARTING.measures if m["measure"] == "Inverts NTAXA (EQR)")
    site = {"class_item": "Invertebrates", "fact_name": "NTAXA EQR", "fact_code": "NTAXA_EQR", "set_type": "Site"}
    assert rules.picks(ntaxa, site)
    assert rules.picks(ntaxa, {**site, "class_item": " INVERTEBRATES"})  # the case and spaces don't matter
    assert not rules.picks(ntaxa, {**site, "set_type": "Water body"})  # every one it gives must match
    phosphate = next(m for m in STARTING.measures if m["measure"] == "Phosphate (mg/l)")
    boundary = {"class_item": "Phosphate", "fact_name": "Good/Moderate Boundary - mg/l"}
    assert rules.boundary_level(phosphate, boundary) == "good" and not rules.picks(phosphate, boundary)
    assert rules.boundary_level(phosphate, {**boundary, "fact_name": "Good/Moderate Boundary - ug/l"}) is None
    assert rules.boundary_level(ntaxa, boundary) is None  # its thresholds are typed in
    assert rules.fixed_thresholds(ntaxa) == {"high": 0.8, "good": 0.68, "moderate": 0.56, "poor": 0.47}
    assert rules.fixed_thresholds(phosphate) is None


def test_rules_that_cant_be_used_are_listed_together():
    fish = next(m for m in rules.STARTING_ROWS["ea_measures"] if m["measure"] == "Fish (EQR)")
    with pytest.raises(rules.RulesProblem) as error:
        rules.build({
            "rating_bands": [band("Rule", "All", "more than", "High", 10), band("Rule", "All", "above", "Medium"),
                             band("Other", "All", "otherwise", "Low"), band("Other", "All", "otherwise", "None")],
            "ea_measures": [
                {**fish, "combined_by": "mean", "status_rule": "under"},
                {**fish, "measure": "No facts", **{column: None for column in rules.FACT_COLUMNS}},
                {**fish, "measure": "Half", "ranking_best": None},
                {**fish, "measure": "Unscaled", "ranking_worst": None, "ranking_best": None},
            ],
        })
    assert error.value.problems == [
        "Rating Bands: Rule, All, High has the comparison 'more than', which should be above, at or above or otherwise.",
        "Rating Bands: Rule, All, Medium needs a value, as it's above.",
        "Rating Bands: Other, All has more than one band that's otherwise.",
        "EA Measures: Fish (EQR) is combined by 'mean', which should be average or median.",
        "EA Measures: Fish (EQR) has the status rule 'under', which should be at or above, above or below.",
        "EA Measures: No facts doesn't say which facts are its values (fact_class_item, fact_name, fact_code or fact_set_type).",
        "EA Measures: Half needs both ranking_worst and ranking_best, or neither.",
        "EA Measures: Unscaled is in the ranking group Fish, so needs ranking_worst and ranking_best.",
    ]


def test_the_starting_rules_fit_their_tables(engine):
    """As the migration fills them (catalyst.importers.store_data), and loaded back."""
    schema = load_schema()
    apply_changes(engine, schema)
    with engine.begin() as conn:
        for table, rows in rules.STARTING_ROWS.items():
            conn.execute(schema.metadata.tables[table].insert(), rows)
    with engine.connect() as conn:
        loaded = rules.load(conn, schema)
    assert loaded.band("Livestock", None, 12_000) == "Medium" and len(loaded.measures) == 11
    assert set(rules.TABLES) <= set(schema.excel_tables)  # typed in, like any Excel table


def test_empty_rules_give_nothing():
    empty = rules.Rules()
    assert empty.band("SWW Overflows", None, 2000) is None and empty.level("ESME", "Runoff", 2) is None
    assert empty.ranking_points("Ecological", "Good") is None and empty.measures == []
