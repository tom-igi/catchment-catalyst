"""The publish step: each location's dashboard, as web pages."""

import json
import re

import pytest
import sqlalchemy as sa

from catalyst import rules
from catalyst.db import load_schema
from catalyst.db.sync import apply_changes
from catalyst.importers.api import catchments, classifications
from catalyst.publish import collect, figures, last_publish, publish_all, site
from catalyst.publish.__main__ import main
from catalyst.publish.collect import PublishProblem
from catalyst.publish.text import formatted

from .test_import_catchments import EAST_OKEMONT, WEST_OKEMENT, FakeEA

SCHEMA = load_schema()


@pytest.fixture
def database(engine):
    """Both test catchments, in a North Devon location, with the EA's real
    classifications and RNAGs for West Okement only, and the rules as they start."""
    apply_changes(engine, SCHEMA)
    found, _ = catchments.fetch([WEST_OKEMENT, EAST_OKEMONT], FakeEA())
    with engine.begin() as conn:
        catchments.save(conn, SCHEMA, found)
        conn.execute(sa.text("INSERT INTO locations (name, catchment_ids) VALUES ('North Devon', :ids)"),
                     {"ids": [WEST_OKEMENT, EAST_OKEMONT]})
        classifications.save(conn, SCHEMA, classifications.read(classifications.fetch([3062], FakeEA()), {WEST_OKEMENT}))
        for table, rows in rules.STARTING_ROWS.items():
            conn.execute(SCHEMA.metadata.tables[table].insert(), rows)
    return engine


def gather(engine) -> collect.Location:
    with engine.connect() as conn:
        (row,) = collect.locations(conn, SCHEMA)
        return collect.collect(conn, SCHEMA, row)


def publish(engine, out_dir):
    return site.write_location(gather(engine), out_dir)


def test_a_page_for_each_tab_and_catchment(database, tmp_path):
    folder = publish(database, tmp_path)
    assert folder == tmp_path / "north-devon"

    page = (folder / "index.html").read_text()  # River Status, while the Overview is switched off
    assert ">Overview</a>" not in page
    assert '<a href="river-status/" aria-current="page">River Status</a>' in page
    version = site.version(folder)
    assert f'data-geojson="catchments.geojson?v={version}" data-links="river-status/"' in page

    for tab in ["river-status", "ea-data", "land-use", "sewerage", "ea-inspections"]:
        page = (folder / tab / "index.html").read_text()  # before a catchment is chosen
        assert "Select a river catchment on the map" in page
        assert f'<a href="../{tab}/" aria-current="page">' in page
        for catchment_id in [WEST_OKEMENT, EAST_OKEMONT]:
            page = (folder / tab / catchment_id / "index.html").read_text()
            assert f'data-links="../../{tab}/" data-selected="{catchment_id}"' in page
            assert f'<a href="../../ea-data/{catchment_id}/">EA Data</a>' in page or tab == "ea-data"
            assert f'src="../../assets/map.js?v={version}"' in page

    page = (folder / "river-status" / WEST_OKEMENT / "index.html").read_text()
    assert '<h1 class="title-bar">West Okement</h1>' in page
    for asset in ["style.css", "map.js", "sort.js", "leaflet/leaflet.js"]:
        assert (folder / "assets" / asset).is_file()


def test_the_overview_can_be_switched_back_on(database, tmp_path, monkeypatch):
    monkeypatch.setattr(site, "SHOW_OVERVIEW", True)
    folder = publish(database, tmp_path)
    page = (folder / "index.html").read_text()
    assert '<a href="./" aria-current="page">Overview</a>' in page
    assert "Ecological status of North Devon Catchment rivers (2022)" in page
    assert "<td>Poor</td>" in page
    assert '<a href="./">Overview</a>' in (folder / "river-status" / "index.html").read_text().replace('href="../"', 'href="./"')


def test_the_side_shows_the_classification_failing_elements_and_reasons(database, tmp_path):
    folder = publish(database, tmp_path)
    page = (folder / "sewerage" / WEST_OKEMENT / "index.html").read_text()
    assert '<li class="status-poor"><span>2022</span><strong>Poor</strong></li>' in page
    assert '<li class="status-moderate"><span>2016</span><strong>Moderate</strong></li>' in page
    assert "<li>Fish</li>" in page  # Poor in 2022
    assert "<li>Abandoned mine</li>" in page  # an RNAG
    assert "<li>Not applicable</li>" not in page
    page = (folder / "sewerage" / EAST_OKEMONT / "index.html").read_text()  # no results: shown empty
    assert '<li class="status-none"><span>2022</span><strong></strong></li>' in page
    assert "<li>Fish</li>" not in page
    assert "<li>None</li>" in page  # no RNAGs, as on the original


def test_ea_data_shows_each_result_coloured_by_its_status(database, tmp_path):
    page = (publish(database, tmp_path) / "ea-data" / WEST_OKEMENT / "index.html").read_text()
    assert page.index(">Ecological</th>") < page.index(">Fish</th>")  # the EA's order, not alphabetical
    assert '<td class="status-poor">Poor</td>' in page
    assert '<td class="status-not-high">Not High</td>' in page  # Morphology
    assert ">Mercury and Its Compounds</th>" not in page  # single chemicals aren't shown
    assert [f'<th scope="col">{year}</th>' in page for year in (2022, 2019, 2016, 2015, 2014)] == [True] * 4 + [False]


def test_land_use_shows_the_river_information_and_habitat(database, tmp_path):
    insert(database, "habitat_land_use", [{"catchment_id": WEST_OKEMENT, "habitat": "Woodland", "area_m2": 1_500_000},
                                          {"catchment_id": WEST_OKEMENT, "habitat": "Farmland", "area_m2": 8_500_000}])
    location = gather(database)
    habitat = {row["habitat"]: row for row in figures.Figures(location).habitat(location.catchments[1])}
    assert location.catchments[1]["id"] == WEST_OKEMENT
    # Its hectares, its share of the habitat areas added up, and its coverage from the share (Rating Bands).
    assert (habitat["Woodland"]["area_ha"], habitat["Woodland"]["share"], habitat["Woodland"]["relative_coverage"]) == (150, 15, "Medium")
    assert habitat["Farmland"]["relative_coverage"] == "High"  # 85%: 60% or more
    page = (publish(database, tmp_path) / "land-use" / WEST_OKEMENT / "index.html").read_text()
    assert f"<td>{WEST_OKEMENT}</td>" in page
    assert "<td>Woodland</td>" in page and ">15.0%</td>" in page
    page = (publish(database, tmp_path) / "land-use" / EAST_OKEMONT / "index.html").read_text()
    assert "<td>Woodland</td>" not in page


def test_a_habitat_without_bands_has_no_coverage(database):
    insert(database, "habitat_land_use", [{"catchment_id": WEST_OKEMENT, "habitat": "Bog", "area_m2": 1_000_000}])
    location = gather(database)
    (bog,) = figures.Figures(location).habitat(location.catchments[1])
    assert (bog["share"], bog["relative_coverage"]) == (100, None)


def test_river_information_is_the_eas_with_the_waterbody_lookups_river_system(database, tmp_path):
    insert(database, "waterbody_figures", [{"catchment_id": WEST_OKEMENT, "river_system": "Torridge"}])
    with database.begin() as conn:  # East Okemont flows into West Okement (it doesn't), and into an estuary
        conn.execute(sa.text("UPDATE catchments SET downstream_ids = ARRAY[:west, 'GB540805015500'],"
                             " neighbour_names = '{\"GB540805015500\": \"TAW / TORRIDGE\"}' WHERE id = :east"),
                     {"west": WEST_OKEMENT, "east": EAST_OKEMONT})
    location = gather(database)
    numbers = figures.Figures(location)
    west, east = (next(c for c in location.catchments if c["id"] == i) for i in (WEST_OKEMENT, EAST_OKEMONT))
    info = numbers.river_info(west)
    assert (round(info["area_ha"], 2), info["length_km"], info["river_system"]) == (3174.75, 21.13, "Torridge")  # its area from its outline
    assert info["upstream"] == []
    assert info["downstream"] == [("Middle River Okement", None)]  # not imported: named as its EA page names it
    assert numbers.river_info(east)["downstream"] == [("West Okement", WEST_OKEMENT), ("TAW / TORRIDGE", None)]
    assert numbers.river_info(east)["river_system"] is None  # not in the Waterbody Lookup
    page = (publish(database, tmp_path) / "land-use" / WEST_OKEMENT / "index.html").read_text()
    assert '<tr><th scope="row">River System</th><td>Torridge</td></tr>' in page
    assert "<td>3,174.7</td>" in page and "<td>21.13</td>" in page
    page = (tmp_path / "north-devon" / "land-use" / EAST_OKEMONT / "index.html").read_text()
    assert f'<a href="../../land-use/{WEST_OKEMENT}/">West Okement</a>' in page


def test_rivers_are_named_from_the_catchments_then_their_ea_pages():
    location = collect.Location("Here", "here", [{"id": "A", "name": "Hole Water"}], {"A": "Hole Water", "B": "Nadrid Water"}, [], {})
    numbers = figures.Figures(location)
    assert numbers._river_ids(["A", "B", "C", "D"], {"A": "HOLE WATER", "C": "TAW / TORRIDGE"}) == [
        ("Hole Water", "A"),  # one of the location's: linked
        ("Nadrid Water", None),  # imported, but in another location
        ("TAW / TORRIDGE", None),  # not imported: its EA page's name
        ("D", None),  # nothing to name it by
    ]
    assert numbers._river_ids(None) == []


def test_rnags_are_listed_as_on_the_original():
    def rnag(activity, source_type="Diffuse source", element="Fish", cycle=3):
        return {"cycle": cycle, "element": element, "activity": activity, "source_type": source_type}

    rows = [
        rnag("Poor nutrient management"), rnag("Poor nutrient management", element="Phosphate"),
        rnag("Not applicable"), rnag("Unknown (pending investigation)"), rnag("OTHER (NOT IN LIST, MUST ADD DETAILS IN COMMENTS)"),
        rnag("Not applicable", source_type="Suspect data", element="Invertebrates"),
        rnag("Abandoned mine", cycle=2),  # an earlier cycle
    ]
    dataset = collect.Dataset("ea_rnags", "EA RNAGs", None, [], {"A": rows}, None)
    numbers = figures.Figures(collect.Location("Here", "here", [], {}, [dataset], {}))
    assert numbers.reasons("A") == ["Poor nutrient management", "Suspect data (Invertebrates)"]


def test_info_buttons_show_the_datasets_table(database, tmp_path):
    with database.begin() as conn:
        conn.execute(sa.text(
            "INSERT INTO datasets (table_name, info_text) "
            "VALUES ('ea_classifications', 'From the Environment Agency.\n\n2025 is <provisional>.')"
        ))
    page = (publish(database, tmp_path) / "ea-data" / WEST_OKEMENT / "index.html").read_text()
    assert 'popovertarget="info-ea_classifications"' in page
    assert "<h3>EA Classifications</h3>" in page  # the table's title
    assert "<p>From the Environment Agency.</p>\n<p>2025 is &lt;provisional&gt;.</p>" in page  # in paragraphs, as text
    page = (publish(database, tmp_path) / "land-use" / WEST_OKEMENT / "index.html").read_text()
    assert 'popovertarget="info-habitat_land_use"' not in page  # no datasets row yet: greyed out
    assert '<span class="info" aria-hidden="true">i</span>' in page


def test_the_risk_levels_info_button_is_a_panels(database, tmp_path):
    # Risk Levels is made from several tables, so its "i" text is under the panel's name, not a table's. Land Use
    # Data's lists only its own six tiles, so has its own, as on the Power BI; so does Main pressure.
    with database.begin() as conn:
        conn.execute(sa.text("INSERT INTO datasets (table_name, info_text) VALUES ('risk_levels', '- Livestock: APHA data.'), "
                             "('land_use_risk_levels', '- Runoff: ESME.'), ('main_pressure', 'Mix means both.')"))
    folder = publish(database, tmp_path)
    text = (folder / "river-status" / WEST_OKEMENT / "index.html").read_text()
    assert 'popovertarget="info-risk_levels"' in text and "<h3>Risk Levels</h3>" in text
    assert "<li>Livestock: APHA data.</li>" in text and "<li>Runoff: ESME.</li>" not in text
    text = (folder / "sewerage" / WEST_OKEMENT / "index.html").read_text()
    assert "info-risk_levels" not in text  # its tiles each have their own (test_sewerage_has_the_power_bis_three_sections)
    text = (folder / "land-use" / WEST_OKEMENT / "index.html").read_text()
    assert 'popovertarget="info-land_use_risk_levels"' in text and "<h3>Risk Levels</h3>" in text
    assert "<li>Runoff: ESME.</li>" in text and "<li>Livestock: APHA data.</li>" not in text
    text = (folder / "river-status" / WEST_OKEMENT / "index.html").read_text()
    assert 'popovertarget="info-main_pressure"' in text and "<h3>Main Pressure</h3>" in text and "<p>Mix means both.</p>" in text


def test_the_catchment_ranking_info_button_is_a_panels(database, tmp_path):
    # Catchment Ranking is one column of the Waterbody Lookup, so its "i" text is under the panel's name too.
    with database.begin() as conn:
        conn.execute(sa.text("INSERT INTO datasets (table_name, info_text) VALUES ('catchment_rankings', 'From the EA''s 2025 data.')"))
    text = (publish(database, tmp_path) / "river-status" / WEST_OKEMENT / "index.html").read_text()
    assert 'popovertarget="info-catchment_rankings"' in text and "<h3>Catchment Ranking</h3>" in text
    assert "<p>From the EA's 2025 data.</p>" in text


def test_figures_cope_with_a_missing_table(database):
    location = gather(database)
    location.datasets = [d for d in location.datasets if d.table not in ("ea_classifications", "ea_rnags", "habitat_land_use")]
    numbers = figures.Figures(location)
    assert numbers.status(WEST_OKEMENT) is None
    assert numbers.status_counts() == []
    assert numbers.classification(WEST_OKEMENT) == []
    assert numbers.scoring(WEST_OKEMENT).rows == []
    assert numbers.failing_elements(WEST_OKEMENT) == []
    assert numbers.reasons(WEST_OKEMENT) == []
    assert numbers.habitat(location.catchments[0]) == []


def result(item, year, status, cycle=3, level="Element"):
    return {"item": item, "year": year, "cycle": cycle, "level": level, "status": status, "certainty": None}


def with_results(results: dict[str, list[dict]]) -> figures.Figures:
    dataset = collect.Dataset("ea_classifications", "EA Classifications", None, [], results, None)
    return figures.Figures(collect.Location("Here", "here", [], {}, [dataset], {}))


def test_status_counts_are_most_first():
    numbers = with_results({
        "A": [result("Ecological", 2022, "Good")],
        "B": [result("Ecological", 2022, "Poor")],
        "C": [result("Ecological", 2022, "Poor")],
        "D": [result("Ecological", 2019, "Bad")],  # not this year
    })
    assert numbers.status_counts() == [("Poor", 2), ("Good", 1)]
    assert numbers.statuses() == ["Good", "Poor", "Bad"]
    assert numbers.classification("D") == [(2022, None), (2019, "Bad")]


def test_a_year_the_ea_doesnt_have_comes_from_the_waterbody_lookup(database, tmp_path):
    # The Waterbody Lookup's 2025 class, as the original dashboard had it.
    insert(database, "waterbody_figures", [
        {"catchment_id": WEST_OKEMENT, "ecological_class_year": 2025, "ecological_class": "Good"},
        {"catchment_id": EAST_OKEMONT, "ecological_class_year": 2025, "ecological_class": "Bad"},
    ])
    numbers = figures.Figures(gather(database))
    assert numbers.status(WEST_OKEMENT) == "Good"  # the map's colour
    assert [year for year, _ in numbers.classification(WEST_OKEMENT)] == [2025, 2022, 2019]
    assert numbers.classification(WEST_OKEMENT)[:2] == [(2025, "Good"), (2022, "Poor")]  # 2022 is still the EA's
    assert numbers.latest_year() == 2025 and numbers.status_counts() == [("Good", 1), ("Bad", 1)]
    assert "Fish" in numbers.failing_elements(WEST_OKEMENT)  # from the EA's latest year (2022), which has the elements
    grid = {row.item: row for row in numbers.scoring(WEST_OKEMENT).rows}
    assert grid["Ecological"].by_year[2025] == figures.Cell("Good", "Good")  # the EA Data page's 2025, as on the original
    assert grid["Ecological"].by_year[2022] == figures.Cell("Poor", "Poor")
    page = (publish(database, tmp_path) / "sewerage" / WEST_OKEMENT / "index.html").read_text()
    assert '<li class="status-good"><span>2025</span><strong>Good</strong></li>' in page


def test_a_year_classified_twice_uses_the_later_cycle():
    numbers = with_results({"A": [result("Ecological", 2019, "Good", cycle=2), result("Ecological", 2019, "Poor", cycle=3)]})
    assert numbers.status("A") == "Poor"


def test_failing_elements_are_the_originals_ten_items_below_good_in_the_latest_year():
    numbers = with_results({"A": [
        result("Ecological", 2022, "Moderate", level="Ecological, chemical or quantitative status"),
        result("Fish", 2022, "Moderate"),
        result("Invertebrates", 2022, "Good"),
        result("Phosphate", 2019, "Poor"),  # an earlier year
        result("Mercury and Its Compounds", 2022, "Fail"),  # a chemical
        result("Macrophytes and Phytobenthos Combined", 2022, "Moderate"),  # not one of the ten
        result("Phytobenthos Sub Element", 2022, "Moderate", level="Sub Element"),  # "sub element" ignoring case
        result("Biological quality elements", 2022, "Moderate", level="Component"),
        result("Specific pollutants", 2022, "Moderate", level="Component"),  # listed, not its single chemicals
        result("Zinc", 2022, "Moderate"),
        result("Hydrological Regime", 2022, "Does Not Support Good"),  # not one of the ten
        result("Mitigation Measures Assessment", 2022, "Moderate or less"),
        result("Dissolved oxygen", 2022, "Moderate or less"),  # not Moderate, Poor or Bad
        result("Temperature", 2022, "Bad"),
    ]})
    assert numbers.failing_elements("A") == ["Fish", "Phytobenthos Sub Element", "Specific pollutants", "Temperature"]


def overflow(year, site, hours, latitude=50.96, longitude=-4.0, grid_reference=None):
    return {"catchment_id": WEST_OKEMENT, "year": year, "company": "South West Water", "site_name": site,
            "spill_hours": hours, "latitude": latitude, "longitude": longitude, "grid_reference": grid_reference}


def test_sewerage_shows_each_overflows_hours_a_year(database, tmp_path):
    with database.begin() as conn:
        conn.execute(SCHEMA.metadata.tables["storm_overflows"].insert(), [
            overflow(2022, "HIGH BICKINGTON", 1563.19),
            overflow(2023, "HIGH BICKINGTON", 2896.43, latitude=50.97),
            overflow(2022, "YARNSCOMBE", 1462.5),
            overflow(2021, "YARNSCOMBE", None),  # no figure that year
            overflow(2021, "NO MONITOR", None),  # no figures at all: left out, as on the original
            overflow(2024, "SOMEWHERE ELSE", 4.0),
            overflow(2021, "OLD ONE", 7.0, latitude=50.9),  # only in a year before the table's
        ])
    folder = publish(database, tmp_path)
    page = (folder / "sewerage" / WEST_OKEMENT / "index.html").read_text()
    assert "South West Water Intermittent Sewage Discharges (hrs per year)" in page
    # The last three years of the returns, as on the Power BI: a Total row, but no Total column.
    assert re.findall(r'<th scope="col" data-type="number" class="num">(\d+)</th>', page) == ["2022", "2023", "2024"]
    table = page.split("Intermittent Sewage Discharges")[1].split("</table>")[0]
    assert '<th scope="row">Total</th>' in table and 'class="num">Total</th>' not in table
    assert ">1463</td>" in page  # 1462.5, rounded half up as on the original
    assert '<td class="num">3026</td>' in page  # 2022's total
    assert '<td class="num">2896</td>' in page and '<td class="num">4</td>' in page  # 2023's and 2024's
    assert "NO MONITOR" not in page and "<td>OLD ONE</td>" not in page
    numbers = figures.Figures(gather(database))
    assert numbers.discharges(WEST_OKEMENT).year_total(2021) is None  # nothing that year: blank, not 0
    # The map has every overflow with a figure in any year, as the Power BI's has every year, at its latest place.
    assert 'data-points=\'[[50.97, -4.0, "HIGH BICKINGTON"], [50.9, -4.0, "OLD ONE"], [50.96, -4.0, "SOMEWHERE ELSE"], ' \
           '[50.96, -4.0, "YARNSCOMBE"]]\'' in page
    page = (folder / "sewerage" / EAST_OKEMONT / "index.html").read_text()
    assert "HIGH BICKINGTON" not in page


def test_overflows_with_one_name_in_different_places_are_shown_and_counted_separately(database):
    marwood = "MIDDLE MARWOOD STW_SSO_MARWOOD"
    with database.begin() as conn:
        conn.execute(SCHEMA.metadata.tables["storm_overflows"].insert(), [
            overflow(2024, marwood, 32.32, grid_reference="SS53323739", latitude=50.1),
            overflow(2024, marwood, 2284.33, grid_reference="SS53313739", latitude=50.2),
            overflow(2023, marwood, 2636.56, grid_reference="SS 5331 3739", latitude=50.3),  # written another way
            overflow(2023, marwood, 0, grid_reference="SS 5332 3739", latitude=50.4),
            overflow(2025, marwood, 744.19, grid_reference="SS53313739", latitude=50.5),
            overflow(2023, "WEST STREET", 5.84, grid_reference="SS 7093 2567"),  # the same name and place: can't be told apart
            overflow(2023, "WEST STREET", 11.14, grid_reference="SS 7093 2567"),
            overflow(2024, "WEST STREET", 40.68, grid_reference="SS70932567"),
            overflow(2023, "HIGH BICKINGTON", 1.0, grid_reference="SS 1 1"),  # moved, but never two in a year: one row
            overflow(2025, "HIGH BICKINGTON", 2.0, grid_reference="SS 2 2"),
        ])
    numbers = figures.Figures(gather(database))
    assert numbers.discharges(WEST_OKEMENT).sites == [
        ("HIGH BICKINGTON", {2023: 1.0, 2025: 2.0}),
        (f"{marwood} (SS 5331 3739)", {2023: 2636.56, 2024: 2284.33, 2025: 744.19}),
        (f"{marwood} (SS 5332 3739)", {2023: 0, 2024: 32.32}),
        ("WEST STREET", {2023: pytest.approx(16.98), 2024: 40.68}),
    ]
    assert [name for _, _, name in numbers.outlets(WEST_OKEMENT)] == [
        "HIGH BICKINGTON", f"{marwood} (SS 5331 3739)", f"{marwood} (SS 5332 3739)", "WEST STREET"]
    assert numbers.outlets(WEST_OKEMENT)[1][0] == 50.5  # its latest place
    assert numbers.overflow_count([WEST_OKEMENT]) == 2  # in 2025: High Bickington and one Marwood outlet
    with database.begin() as conn:
        conn.execute(SCHEMA.metadata.tables["storm_overflows"].insert(),
                     [overflow(2025, marwood, 1.0, grid_reference="SS 5332 3739")])
    assert figures.Figures(gather(database)).overflow_count([WEST_OKEMENT]) == 3


def test_land_use_shows_the_river_obstacles(database, tmp_path):
    with database.begin() as conn:
        conn.execute(SCHEMA.metadata.tables["river_obstacles"].insert(), [
            {"id": "b", "ea_id": 39245, "catchment_id": WEST_OKEMENT, "site_name": None, "obstacle_type": "culvert", "origin": "artificial",
             "latitude": 50.95, "longitude": -4.0},
            {"id": "a", "ea_id": 775, "catchment_id": WEST_OKEMENT, "site_name": "Sticklepath Weir", "obstacle_type": "weir",
             "origin": "artificial", "latitude": 50.96, "longitude": -4.0},
        ])
    page = (publish(database, tmp_path) / "land-use" / WEST_OKEMENT / "index.html").read_text()
    assert page.index("<td>775</td>") < page.index("<td>39245</td>")
    assert "<td>Sticklepath Weir</td>" in page
    assert '[50.95, -4.0, "culvert, EA ID 39245"]' in page


def test_the_map_has_each_outline_river_and_status(database, tmp_path):
    folder = publish(database, tmp_path)
    features = json.loads((folder / "catchments.geojson").read_text())["features"]
    assert sorted((f["properties"]["id"], f["properties"]["layer"], f["geometry"]["type"], f["properties"]["status"])
                  for f in features) == [
        (WEST_OKEMENT, "catchment", "Polygon", "Poor"),
        (WEST_OKEMENT, "river", "MultiLineString", "Poor"),
        (EAST_OKEMONT, "catchment", "Polygon", None),
        (EAST_OKEMONT, "river", "MultiLineString", None),
    ]


def test_publishing_again_replaces_the_old_pages(database, tmp_path):
    publish(database, tmp_path)
    with database.begin() as conn:
        conn.execute(sa.text("UPDATE locations SET catchment_ids = :ids"), {"ids": [WEST_OKEMENT]})
    folder = publish(database, tmp_path)
    assert (folder / "river-status" / WEST_OKEMENT).is_dir()
    assert not (folder / "river-status" / EAST_OKEMONT).exists()
    assert sorted(p.name for p in tmp_path.iterdir()) == ["north-devon"]  # nothing left over


def test_catchments_that_arent_imported_stop_the_publish(database, tmp_path):
    with database.begin() as conn:
        conn.execute(sa.text("UPDATE locations SET catchment_ids = :ids"), {"ids": [WEST_OKEMENT, "GB999"]})
    with pytest.raises(PublishProblem, match="North Devon lists catchment IDs that aren't in the catchments table: GB999"):
        publish(database, tmp_path)


def test_the_command_publishes_every_location(database, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", database.url.render_as_string(hide_password=False))
    monkeypatch.setenv("PUBLISHED_DIR", str(tmp_path))
    (tmp_path / "north-devon-ideas").mkdir()  # someone's own folder: not mentioned
    (tmp_path / "old-name").mkdir()  # a location's old folder: mentioned
    (tmp_path / "old-name" / "catchments.geojson").write_text("{}")
    assert main([]) == 0
    out = capsys.readouterr().out
    assert "North Devon: 2 catchment(s)" in out
    assert "old-name isn't a current location's folder" in out and "north-devon-ideas" not in out
    assert '<a href="north-devon/">North Devon</a>' in (tmp_path / "index.html").read_text()
    assert [p.published_by for p in publishes(database)] == [None]  # recorded, as the command


def publishes(engine) -> list[sa.Row]:
    with engine.connect() as conn:
        return conn.execute(sa.text("SELECT * FROM publishes ORDER BY id")).all()


def test_each_publish_is_recorded(database, tmp_path):
    with database.connect() as conn:
        assert last_publish(conn, SCHEMA) is None
    (location,) = publish_all(database, SCHEMA, tmp_path / "out", published_by="tom")
    assert location.name == "North Devon"
    assert (tmp_path / "out" / "north-devon" / "index.html").is_file()
    assert (tmp_path / "out" / "index.html").is_file()
    publish_all(database, SCHEMA, tmp_path / "out", published_by="alex")
    first, second = publishes(database)
    assert (first.published_by, second.published_by) == ("tom", "alex")
    assert first.published_at <= second.published_at
    with database.connect() as conn:
        assert last_publish(conn, SCHEMA).id == second.id


def test_a_publish_that_fails_is_not_recorded(database, tmp_path):
    not_a_folder = tmp_path / "a file"
    not_a_folder.write_text("")
    with pytest.raises(OSError):  # the pages can't be written
        publish_all(database, SCHEMA, not_a_folder)
    with database.begin() as conn:
        conn.execute(sa.text("UPDATE locations SET catchment_ids = :ids"), {"ids": [WEST_OKEMENT, "GB999"]})
    with pytest.raises(PublishProblem, match="GB999"):
        publish_all(database, SCHEMA, tmp_path / "out")
    with database.begin() as conn:
        conn.execute(sa.text("DELETE FROM locations"))
    with pytest.raises(PublishProblem, match="There are no locations to publish yet"):
        publish_all(database, SCHEMA, tmp_path / "out")
    assert publishes(database) == []
    assert not (tmp_path / "out").exists()  # nothing written


@pytest.mark.parametrize("name, expected", [
    ("North Devon", "north-devon"),
    ("  Exe & Culm (Devon) ", "exe-culm-devon"),
])
def test_web_addresses_come_from_the_name(name, expected):
    assert collect.slug(name) == expected


# --- The four views and the new tables ----------------------------------------

def insert(engine, table, rows):
    with engine.begin() as conn:
        conn.execute(SCHEMA.metadata.tables[table].insert(), rows)


def location_id(engine):
    with engine.connect() as conn:
        return conn.scalar(sa.text("SELECT id FROM locations"))


def test_every_page_has_the_four_views(database, tmp_path):
    folder = publish(database, tmp_path)
    pages = {
        "river-status": folder / "river-status" / WEST_OKEMENT / "index.html",
        "catchment-dashboard": folder / "catchment-dashboard" / "index.html",
        "intervention-management": folder / "intervention-management" / "index.html",
        "catchment-insights": folder / "catchment-insights" / "index.html",
    }
    for view, path in pages.items():
        page = path.read_text()
        assert page.count('class="view-card"') == 4
        assert page.count('aria-current="page">\n    <img') == 1  # one card is the current one
        assert f'href="{"../../" if view == "river-status" else "../"}{view}/" aria-current="page"' in page
    assert (folder / "assets" / "cards" / "catchment.jpg").is_file()
    page = (folder / "index.html").read_text()  # the front page is the Waterbody Dashboard
    assert '<a class="view-card" href="river-status/" aria-current="page">' in page


def test_choosing_another_catchment_or_tab_keeps_your_place(database, tmp_path):
    folder = publish(database, tmp_path)
    page = (folder / "land-use" / WEST_OKEMENT / "index.html").read_text()
    assert f'<script src="../../assets/keep-scroll.js?v={site.version(folder)}"></script>' in page
    assert '<nav class="tabs" aria-label="Waterbody Dashboard pages" data-keep-scroll>' in page
    assert 'data-keep-scroll role="img"' in page  # the map: another catchment's page is laid out the same
    assert '<th scope="row">Upstream Rivers</th><td data-keep-scroll>' in page
    page = (folder / "catchment-dashboard" / "index.html").read_text()
    assert '<ul class="area-buttons operational" data-keep-scroll>' in page
    assert 'data-keep-scroll role="img"' not in page  # its map's catchments can't be clicked
    assert (folder / "assets" / "keep-scroll.js").is_file()


def test_river_status_shows_the_text_risks_interventions_and_ranking(database, tmp_path):
    insert(database, "river_status_text", [{
        "catchment_id": WEST_OKEMENT, "why_failing": "Fish are poor.\n\nThe reasons:\n- Metals\n- Mining",
        "happening_now": "<b>Surveys</b>", "intervention_hypothesis": "Treat the mine water.", "hypothesis_confidence": "Med-High",
    }])
    insert(database, "storm_overflows", [overflow(2025, "HIGH BICKINGTON", 1000.0), overflow(2025, "YARNSCOMBE", 500.0),
                                         overflow(2024, "YARNSCOMBE", 9000.0)])  # not the latest year
    insert(database, "esme_indicators", [{"catchment_id": WEST_OKEMENT, "abstraction_sustainability": 4}])
    here = location_id(database)
    insert(database, "intervention_types", [
        {"location_id": here, "number": 3, "name": "Less metal", "summary_group": "Priority interventions"},
        {"location_id": here, "number": 12, "name": "Fish passage", "summary_group": "Secondary interventions"},
    ])
    insert(database, "intervention_waterbodies", [
        {"catchment_id": WEST_OKEMENT, "intervention": 12, "group_number": 1, "estimated_cost": 500_000, "lead": "WRT"},
        {"catchment_id": WEST_OKEMENT, "intervention": 3, "group_number": 1, "estimated_cost": 250_000, "lead": "EA"},
    ])
    page = (publish(database, tmp_path) / "river-status" / WEST_OKEMENT / "index.html").read_text()
    assert "<p>Fish are poor.</p>\n<p>The reasons:</p>\n<ul>\n<li>Metals</li>\n<li>Mining</li>\n</ul>" in page
    assert "&lt;b&gt;Surveys&lt;/b&gt;" in page  # text is shown as typed, never as HTML
    assert "Intervention hypothesis (confidence: Med-High)" in page
    # 1,500 hours in 2025: above 1,440 (Rating Bands). ESME's 4: Low (Rating Values). No ESME value: no level.
    assert '<li class="risk-very-high"><span class="risk-name">SWW Overflows</span><span class="risk-level">Very High</span></li>' in page
    assert '<li class="risk-low"><span class="risk-name">Running Dry</span><span class="risk-level">Low</span></li>' in page
    assert '<li class="risk-none"><span class="risk-name">Modification</span><span class="risk-level"></span></li>' in page
    assert "Catchment Ranking: 1/1" in page  # of the location's ranked rivers: East Okemont has no classifications
    assert page.index("PRIORITY INTERVENTIONS") < page.index("Less metal") < page.index("SECONDARY INTERVENTIONS") < page.index("Fish passage")
    assert '<a href="../../intervention-management/#intervention-12">Fish passage</a>' in page  # its page on Intervention Management
    assert '<td class="num">£500,000</td>' in page
    page = (tmp_path / "north-devon" / "river-status" / EAST_OKEMONT / "index.html").read_text()
    assert "Fish are poor" not in page and "Catchment Ranking:</h2>" in page
    # No overflows in the latest year: 0 hours, as on the original.
    assert '<li class="risk-very-low"><span class="risk-name">SWW Overflows</span><span class="risk-level">Very Low</span></li>' in page


def test_river_status_has_the_power_bis_nine_tiles_and_main_pressure(database, tmp_path):
    insert(database, "ea_facts", facts(
        *[("Phosphate", 2022, "Phosphate", v) for v in (0.05, 0.057, 0.06)],  # the latest year with phosphate: its median
        ("Phosphate", 2019, "Phosphate", 0.2),
    ))
    insert(database, "phosphate_point_diffuse", [
        {"catchment_id": WEST_OKEMENT, "source": source, "year": year, "percent": percent}
        for year, continuous in ((2025, 40.0), (2030, 20.0)) for source, percent in (("Continuous", continuous), ("Diffuse", 100 - continuous))
    ])
    insert(database, "waterbody_figures", [
        {"catchment_id": WEST_OKEMENT, "ecological_class_year": None, "ecological_class": None, "main_pressure": "Special case"},
        {"catchment_id": EAST_OKEMONT, "ecological_class_year": 2025, "ecological_class": "Good", "main_pressure": None},  # at Good, with none
    ])
    numbers = figures.Figures(gather(database))
    assert numbers.latest_phosphate(WEST_OKEMENT) == pytest.approx(0.057)
    # SWW Treated Sewage: the Continuous share in 2025 / 100 x the latest phosphate (and 2030's share, for 2030).
    assert numbers.treated_sewage_phosphate(WEST_OKEMENT) == pytest.approx(0.0228)
    assert numbers.treated_sewage_phosphate(WEST_OKEMENT, 2030) == pytest.approx(0.0114)
    assert numbers.treated_sewage_phosphate(EAST_OKEMONT) is None  # no phosphate, no share
    assert (numbers.main_pressure(WEST_OKEMENT), numbers.main_pressure(EAST_OKEMONT)) == ("Special case", "N/A")
    assert numbers.main_pressure("GB000000000000") is None  # not at Good: nothing to say

    folder = publish(database, tmp_path)
    page = (folder / "river-status" / WEST_OKEMENT / "index.html").read_text()
    # The Power BI's nine, in its order: down the left column, then down the right.
    assert re.findall(r'<span class="risk-name">([^<]+)</span>', page) == [
        "SWW Treated Sewage", "SWW Overflows", "Private Sewage", "Invasive Species",
        "Runoff", "Livestock", "Running Dry", "Overheating", "Modification",
    ]
    # 0.0228 mg/l: at or above 0.02 (Rating Bands' SWW Treated Sewage), so High.
    assert '<li class="risk-high"><span class="risk-name">SWW Treated Sewage</span><span class="risk-level">High</span></li>' in page
    assert "<h2>Main pressure: Special case</h2>" in page
    page = (folder / "river-status" / EAST_OKEMONT / "index.html").read_text()
    assert "<h2>Main pressure: N/A</h2>" in page
    assert '<li class="risk-none"><span class="risk-name">SWW Treated Sewage</span><span class="risk-level"></span></li>' in page


def facts(*rows: tuple) -> list[dict]:
    """West Okement's rows in EA Facts: (class item, year, fact name, value, and optionally fact code and set type),
    each from its own monitoring site."""
    return [{"catchment_id": WEST_OKEMENT, "class_item": item, "year": year, "site_id": str(site), "fact_set": 1,
             "fact_code": rest[0] if rest else "CODE", "copy": 1, "fact_name": name,
             "set_type": rest[1] if len(rest) > 1 else "Site", "value": value}
            for site, (item, year, name, value, *rest) in enumerate(rows)]


def test_ea_data_shows_the_values_and_thresholds(database, tmp_path):
    insert(database, "ea_facts", facts(
        ("Fish", 2022, "EQR", 0.35), ("Fish", 2022, "EQR", 0.37),  # the average
        ("Invertebrates", 2022, "NTAXA EQR", 0.97, "NTAXA_EQR"),
        ("Invertebrates", 2022, "NTAXA EQR", 0.1, "NTAXA_EQR", "Water body"),  # not a site's: not this measure's
        *[("Phosphate", 2022, "Phosphate", v) for v in (0.05, 0.057, 0.06)],  # the median
        ("Phosphate", 2019, "Good/Moderate Boundary - mg/l", 0.04),  # an earlier year's boundary
        ("Phosphate", 2022, "High/Good Boundary - mg/l", 0.03),
        ("Phosphate", 2022, "Good/Moderate Boundary - mg/l", 0.047), ("Phosphate", 2022, "Good/Moderate Boundary - mg/l", 0.048),
        ("Phosphate", 2022, "Moderate/Poor Boundary - mg/l", 0.1), ("Phosphate", 2022, "Poor/Bad Boundary - mg/l", 0.5),
        ("Something else", 2022, "Something", 1.5),
    ))
    insert(database, "ea_measures", [rules._measure("Something else", "Something else", 1, "average", 1, "above", fact_name="Something")])
    numbers = figures.Figures(gather(database))
    measured = numbers.measured(WEST_OKEMENT)
    assert measured["Fish (EQR)"].values == {2022: pytest.approx(0.36)} and measured["Fish (EQR)"].statuses == {2022: "Moderate"}
    assert measured["Phosphate (mg/l)"].values == {2022: 0.057}
    # Its thresholds: the EA's boundaries in the latest year with them, the largest if there are several.
    assert measured["Phosphate (mg/l)"].thresholds == {"high": 0.03, "good": 0.048, "moderate": 0.1, "poor": 0.5}
    assert measured["Phosphate (mg/l)"].statuses == {2022: "Moderate"}  # lower is better: below 0.1, not below 0.048
    assert measured["Something else"].statuses == {}  # no thresholds: no status
    scoring = numbers.scoring(WEST_OKEMENT)
    rows = {row.item: row for row in scoring.rows}
    # One measure: shown in the item's row, coloured by the EA's status (Fish was Poor in 2022), as on the original.
    assert "Fish" not in rows
    assert rows["Fish (EQR)"].by_year[2022] == figures.Cell("0.36", "Poor")
    assert rows["Fish (EQR)"].by_year[2019] == figures.Cell("Poor", "Poor")  # no value that year: the EA's status
    assert rows["Fish (EQR)"].thresholds["good"] == 0.4
    # Several measures: the item's row of statuses, then a row for each, coloured by its own status.
    items = [row.item for row in scoring.rows]
    assert items.index("Invertebrates") + 1 == items.index("Inverts NTAXA (EQR)")
    assert rows["Inverts NTAXA (EQR)"].by_year[2022] == figures.Cell("0.97", "High")
    assert rows["Phosphate (mg/l)"].latest.text == "0.057"
    assert items[-1] == "Something else"  # not one of the EA's items on the original: at the bottom
    page = (publish(database, tmp_path) / "ea-data" / WEST_OKEMENT / "index.html").read_text()
    assert '<td class="status-poor">0.36</td>' in page
    assert '<td class="status-good">0.40</td>' in page  # a threshold


def test_ea_data_works_out_2025s_groups_as_the_power_bi_does(database, tmp_path):
    # West Okement's 2022 statuses (the EA's): Fish Poor, Invertebrates Good, Physico-chemical High, pH High,
    # Hydromorphological Not High. 2025 isn't the EA's yet: its invertebrates class is from EA Latest Classes.
    insert(database, "ea_latest_classes", [{"catchment_id": WEST_OKEMENT, "year": 2025, "invertebrates_class": "Poor"}])
    phosphate_boundaries = [("Phosphate", 2025, f"{name} Boundary - mg/l", value) for name, value in (
        ("High/Good", 0.03), ("Good/Moderate", 0.048), ("Moderate/Poor", 0.1), ("Poor/Bad", 0.5))]
    insert(database, "ea_facts", facts(
        ("Fish", 2022, "EQR", 0.5),  # Good: its latest value
        ("Fish", 2016, "EQR", 0.1),
        ("Macrophytes Sub Element", 2019, "Mean EQR", 0.9, "MEAN_EQR_SITE"),  # High
        ("Phytobenthos Sub Element", 2025, "Mean EQR", 0.55, "MEAN_EQR_SITE"),  # Moderate: the worse of the two
        ("Phosphate", 2025, "Phosphate", 0.7), *phosphate_boundaries,  # Bad, but physico-chemical is no lower than Moderate
    ))
    insert(database, "ea_classifications", [  # a status the EA has for 2025 is kept
        {"catchment_id": WEST_OKEMENT, "item": "Ammonia (Phys-Chem)", "year": 2025, "cycle": 4, "status": "Good"}])
    numbers = figures.Figures(gather(database))
    scoring = numbers.scoring(WEST_OKEMENT)
    assert scoring.years == [2025, 2022, 2019, 2016]
    in_2025 = {row.item: row.by_year[2025].text for row in scoring.rows if 2025 in row.by_year}
    assert in_2025 == {
        "Invertebrates": "Poor",  # the EA's file
        "Macrophytes and Phytobenthos Combined": "Moderate",
        "Biological quality elements": "Poor",  # the worst of Good, Poor and Moderate
        "Phytobenthos Sub Element (EQR)": "0.55",
        "Physico-chemical quality elements": "Moderate",
        "Ammonia (Phys-Chem)": "Good",  # the EA's (no facts, so the item's own row)
        "Phosphate (mg/l)": "0.70",
        "pH": "High",  # no pH values in 2025: 2022's
        "Hydromorphological Supporting Elements": "Not High",  # 2022's
    }
    rows = {row.item: row for row in scoring.rows}
    assert rows["Biological quality elements"].latest == figures.Cell("Poor", "Poor")
    assert rows["Biological quality elements"].by_year[2022].text == "Poor"  # the EA's own, as before

    # Without a 2025 invertebrates class, biology counts the latest the EA has (2022's Good).
    with database.begin() as conn:
        conn.execute(sa.text("UPDATE ea_latest_classes SET invertebrates_class = NULL"))
    rows = {row.item: row for row in figures.Figures(gather(database)).scoring(WEST_OKEMENT).rows}
    assert 2025 not in rows["Invertebrates"].by_year
    assert rows["Biological quality elements"].by_year[2025].text == "Moderate"


def test_ea_data_shows_its_message_under_the_table(database, tmp_path):
    insert(database, "river_status_text", [{"catchment_id": WEST_OKEMENT, "ea_data_message": "This is a **heavily** modified river"}])
    folder = publish(database, tmp_path)
    page = (folder / "ea-data" / WEST_OKEMENT / "index.html").read_text()
    assert '<div class="scoring-message"><p>This is a <strong>heavily</strong> modified river</p></div>' in page
    assert page.index("</table>") < page.index("scoring-message")
    assert "scoring-message" not in (folder / "ea-data" / EAST_OKEMONT / "index.html").read_text()


@pytest.mark.parametrize("rule, value, status", [
    ("at or above", 0.4, "Good"), ("at or above", 0.0299, "Bad"),  # higher is better: Fish
    ("above", 0.4, "Moderate"), ("above", 0.03, "Bad"),
    ("below", 0.03, "Good"), ("below", 0.5, "Bad"),  # lower is better: phosphate
])
def test_a_values_status_follows_its_measures_rule(rule, value, status):
    thresholds = {"high": 0.7, "good": 0.4, "moderate": 0.2, "poor": 0.03}
    if rule == "below":
        thresholds = {"high": 0.02, "good": 0.04, "moderate": 0.1, "poor": 0.5}
    assert figures._status(rule, value, thresholds) == status


def test_macrophytes_and_phytobenthos_can_be_bad():
    # The original's colour rule never showed them Bad (POWERBI-BUG-REPORT.md P11, BUG-REPORT.md C8).
    measures = {m["measure"]: m for m in rules.STARTING_ROWS["ea_measures"]}
    for name in ("Macrophytes Sub Element (EQR)", "Phytobenthos Sub Element (EQR)"):
        measure = measures[name]
        statuses = [figures._status(measure["status_rule"], v, rules.fixed_thresholds(measure)) for v in (0.15, 0.2, 0.21, 0.41)]
        assert statuses == ["Bad", "Bad", "Poor", "Moderate"]


@pytest.mark.parametrize("value, decimals, shown", [(0.4805, 3, 0.481), (0.0465, 3, 0.047), (89.685, 2, 89.69), (0.4804, 3, 0.48)])
def test_values_are_rounded_with_halves_up(value, decimals, shown):
    assert figures.rounded(value, decimals) == shown


THRESHOLDS = {"high": 0.7, "good": 0.4, "moderate": 0.2, "poor": 0.03}  # Fish's


@pytest.mark.parametrize("value, score", [
    (0.0, 0.0), (0.03, 0.2), (0.115, 0.3), (0.4, 0.6), (0.7, 0.8), (0.85, 0.9), (1.0, 1.0),
    (1.2, 1.0), (-0.1, 0.0),  # beyond either end
])
def test_a_measures_ranking_score_is_on_a_scale_through_its_thresholds(value, score):
    assert figures.standardised(value, THRESHOLDS, 0, 1) == pytest.approx(score)


def test_a_ranking_score_can_be_lower_is_better():
    phosphate = {"high": 0.02, "good": 0.04, "moderate": 0.1, "poor": 0.5}
    assert figures.standardised(0.6, phosphate, 0.6, 0) == 0.0
    assert figures.standardised(0.04, phosphate, 0.6, 0) == pytest.approx(0.6)
    assert figures.standardised(0.03, phosphate, 0.6, 0) == pytest.approx(0.7)
    assert figures.standardised(0.0, phosphate, 0.6, 0) == 1.0
    assert figures.standardised(0.3, {**phosphate, "poor": None}, 0.6, 0) is None  # without every threshold: none
    assert figures.standardised(0.3, phosphate, None, None) is None  # not in the ranking (pH)


def test_the_ranking_adds_the_ecological_points_to_the_average_of_the_parameters(database):
    insert(database, "ea_facts", facts(("Fish", 2022, "EQR", 0.4)))
    # East Okemont: Good, with only a High morphology.
    insert(database, "ea_classifications", [
        {"catchment_id": EAST_OKEMONT, "item": item, "year": 2022, "cycle": 3, "level": "Element", "status": status}
        for item, status in [("Ecological", "Good"), ("Morphology", "High")]
    ])
    numbers = figures.Figures(gather(database))
    west = numbers.ranking_parameters(WEST_OKEMENT)
    assert west["Fish"] == pytest.approx(0.6)  # 0.4 is Good's threshold
    assert west["Invertebrates"] is None  # no facts
    assert numbers.ranking_parameters(EAST_OKEMONT) == {
        "Fish": None, "Invertebrates": None, "Macrophytes and Phytobenthos": None, "Ammonia": None, "Dissolved oxygen": None,
        "Phosphate": None, "Temperature": None, "pH": None, "Hydrological Regime": None, "Morphology": 0.8,
    }
    assert numbers.ranking_score(EAST_OKEMONT) == 3 + 0.8  # Good's 3 points, and the average of the one it has
    known = [v for v in west.values() if v is not None]
    assert numbers.ranking_score(WEST_OKEMENT) == pytest.approx(1 + sum(known) / len(known))  # Poor's 1 point
    assert (numbers.ranking(EAST_OKEMONT), numbers.ranking(WEST_OKEMENT), numbers.ranked()) == (1, 2, 2)


@pytest.mark.parametrize("value, shown", [(0.36, "0.36"), (0.2, "0.20"), (100, "100.00"), (0.057, "0.057"), (89.69, "89.69")])
def test_measured_values_have_at_least_two_decimal_places(value, shown):
    assert figures.measured_text(value) == shown


def test_land_use_shows_farms_livestock_and_phosphate(database, tmp_path):
    insert(database, "waterbody_figures", [{"catchment_id": WEST_OKEMENT, "number_of_farms": 68}])
    insert(database, "livestock", [
        {"catchment_id": WEST_OKEMENT, "livestock": "Sheep", "number": 5558, "number_note": None, "density": 150.25},
        {"catchment_id": WEST_OKEMENT, "livestock": "Dairy cattle", "number": None, "number_note": "Less than 5", "density": 0.3},
        {"catchment_id": WEST_OKEMENT, "livestock": "Beef cattle", "number": 900, "number_note": None, "density": 80.5},
    ])
    insert(database, "esme_indicators", [{"catchment_id": WEST_OKEMENT, "runoff_and_infiltration": 2}])
    insert(database, "habitat_land_use", [{"catchment_id": WEST_OKEMENT, "habitat": "Woodland", "area_m2": 5_000_000}])
    insert(database, "phosphate_sources", [
        {"catchment_id": WEST_OKEMENT, "source": source, "year": year, "percent": percent}
        for year in (2025, 2030) for source, percent in [("STW (SWW)", 60.9), ("Livestock", 29.1), ("Arable", 10.0)]
    ])
    insert(database, "phosphate_point_diffuse", [  # the EA's own split: not the sources added up
        {"catchment_id": WEST_OKEMENT, "source": source, "year": year, "percent": percent}
        for year in (2025, 2030) for source, percent in [("Diffuse", 45.5), ("Continuous", 54.5)]
    ])
    location = gather(database)
    numbers = figures.Figures(location)
    # Each kind's density rating (Rating Bands' Livestock density for it): Sheep's Medium is above 100, Beef's High above 80.
    ratings = {row["livestock"]: row["density_rating"] for row in numbers.livestock(location.catchments[1])}
    assert ratings == {"Sheep": "Medium", "Dairy cattle": "Low", "Beef cattle": "High"}
    # The Livestock tile: each density times its Livestock Factors, added up.
    load = numbers.livestock_load(WEST_OKEMENT)
    assert load["nitrogen"] == pytest.approx(150.25 * 13 + 0.3 * 110 + 80.5 * 70)
    assert load["total"] == pytest.approx(150.25 * 16 + 0.3 * 133 + 80.5 * 83) == pytest.approx(9125.4)
    page = (publish(database, tmp_path) / "land-use" / WEST_OKEMENT / "index.html").read_text()
    assert "Number of Farms: 68" in page
    assert '<td class="num" data-sort="5558">5,558</td>' in page
    assert ">150.2</td>" in page  # sheep per km², as APHA gives it
    assert '<td class="num" data-sort="">Less than 5</td>' in page  # APHA gives no number
    # The Livestock tile is from the livestock's load (above 5,000: Low), and Runoff from ESME's indicator (2: High).
    assert '<li class="risk-low"><span class="risk-name">Livestock</span><span class="risk-level">Low</span></li>' in page
    assert '<li class="risk-high"><span class="risk-name">Runoff</span><span class="risk-level">High</span></li>' in page
    assert "<td>High</td>" in page  # Woodland's relative coverage: 100% of the habitat areas
    assert '<th scope="col" data-type="number" class="num">2030 (%)</th>' in page
    years, groups = figures.Figures(location).phosphate_discharges(WEST_OKEMENT)
    assert years == [2025, 2030]
    assert groups == [("Continuous", {2025: 54.5, 2030: 54.5}), ("Diffuse", {2025: 45.5, 2030: 45.5})]  # Continuous first


def test_sewerage_shows_the_properties_plans_and_location_text(database, tmp_path):
    insert(database, "waterbody_figures", [{"catchment_id": WEST_OKEMENT, "public_sewerage_properties": 54478, "private_sewerage_properties": 500}])
    insert(database, "sewerage_improvements", [
        {"catchment_id": WEST_OKEMENT, "unique_id": "SWW0001", "site_name": "HIGH BICKINGTON STW", "completion_year": 2035},
        {"catchment_id": WEST_OKEMENT, "unique_id": "SWW0562", "site_name": "OKEHAMPTON STW", "completion_year": 2035},
        {"catchment_id": WEST_OKEMENT, "unique_id": "SWW0563", "site_name": "OKEHAMPTON STW", "completion_year": 2040},
    ])
    insert(database, "location_text", [{"location_id": location_id(database), "intermittent_discharges": "When it rains.",
                                        "about_waterbody_dashboard": "Email someone@example.org"}])
    page = (publish(database, tmp_path) / "sewerage" / WEST_OKEMENT / "index.html").read_text()
    assert "<dt>Properties on Private Sewerage:</dt><dd>500</dd>" in page
    assert "<strong>Properties on public sewerage:</strong> 54,478" in page  # with a thousands separator, as on the original
    assert "<dt>Private sewerage per ha of catchment:</dt><dd>0.16</dd>" in page  # of its 3,174.75 ha, from its outline
    assert '<li class="risk-medium"><span class="risk-name">Private Sewage</span><span class="risk-level">Medium</span></li>' in page
    assert "<td>HIGH BICKINGTON STW</td>" in page
    assert "<td>OKEHAMPTON STW (SWW0562)</td>" in page and "<td>OKEHAMPTON STW (SWW0563)</td>" in page  # a site with two
    assert "<p>When it rains.</p>" in page
    assert 'Email <a href="mailto:someone@example.org">someone@example.org</a>' in page  # the text under the dashboard


def test_ea_inspections_shows_the_operational_catchments_figures(database, tmp_path):
    here = location_id(database)
    figure = {"location_id": here, "operational_catchment": "Torridge"}
    insert(database, "ea_inspection_figures", [
        {**figure, "metric": "Total EA inspections (2020 to 2026)", "value": 325},
        {**figure, "metric": "Average number of EA inspections per year", "value": 56},
        {**figure, "metric": "Total number of farms", "value": 1649},
        {**figure, "metric": "Overall non-compliance rate", "value": 0.7},
        {**figure, "metric": "SSAFO slurry non-compliance", "value": 0.24},
        {**figure, "metric": "Number of enforcement actions", "value": 6},
        {**figure, "metric": "Number of enforcement actions / non-compliant inspections", "value": 0.03},
        {"location_id": here, "operational_catchment": "Taw and North Devon Streams", "metric": "Total number of farms", "value": 2552},
    ])
    insert(database, "ea_inspection_actions", [
        {**figure, "action": "Total", "value": 581},
        {**figure, "action": "Slurry stores", "value": 163},
        {**figure, "action": "Clean & dirty water separation", "value": 76},
        {"location_id": here, "operational_catchment": "Taw and North Devon Streams", "action": "Other", "value": 150},
    ])
    insert(database, "location_text", [{"location_id": here, "ea_inspections_period": "Oct 2020 to Aug 2026"}])
    folder = publish(database, tmp_path)
    page = (folder / "ea-inspections" / WEST_OKEMENT / "index.html").read_text()
    assert f'<a href="../../ea-inspections/{WEST_OKEMENT}/" aria-current="page">EA Inspections</a>' in page
    assert ("<p>This waterbody is part of the Torridge operational catchment. The regulatory data shown below is for\n"
            "      this operational catchment for the period Oct 2020 to Aug 2026.</p>") in page

    # Four tables, as on the Power BI: each figure by the words in its name, A to Z; the actions' Total last.
    tables = page.split('<div class="inspection-tables">')[1].split('<section class="panel white inspection-map">')[0]
    shown = [(title, re.findall(r'<tr><th scope="row">([^<]+)</th><td class="num">([^<]*)</td></tr>', body))
             for title, body in re.findall(r"<h2>([^<]+)</h2>(.*?)</section>", tables, flags=re.S)]
    assert shown == [
        ("Inspections", [("Average number of EA inspections per year", "56"), ("Total EA inspections (2020 to 2026)", "325"),
                         ("Total number of farms", "1,649")]),
        ("Compliance", [("Overall non-compliance rate", "0.7"), ("SSAFO slurry non-compliance", "0.24")]),
        ("Enforcement", [("Number of enforcement actions", "6"),
                         ("Number of enforcement actions / non-compliant inspections", "0.03")]),
        ("Enforcement actions", [("Clean &amp; dirty water separation", "76"), ("Slurry stores", "163"), ("Total", "581")]),
    ]
    assert "<tfoot>" in tables.split("Enforcement actions")[1]  # the Total, under the actions

    # The map of the operational catchment: its waterbodies, this one outlined; it can't be clicked.
    (inspection_map,) = re.findall(r'<div id="inspection-map"[^>]*>', page)
    assert 'data-focus="' in inspection_map and set(re.search(r'data-focus="([^"]+)"', inspection_map)[1].split(",")) == {
        WEST_OKEMENT, EAST_OKEMONT}
    assert f'data-outlined="{WEST_OKEMENT}"' in inspection_map and 'data-selected=""' in inspection_map
    assert "data-links" not in inspection_map
    assert 'aria-label="Map of the waterbodies in Torridge operational catchment, coloured by ecological status"' in inspection_map
    assert "<h2>Torridge operational catchment</h2>" in page
    assert page.count('id="map"') == 1  # the map down the left keeps its own

    page = (folder / "ea-inspections" / "index.html").read_text()  # before a catchment is chosen
    assert ("The regulatory data on this tab is for the operational catchment a waterbody is in, for the period "
            "Oct 2020 to Aug 2026.") in page
    assert '<tr><th scope="row">' not in page
    assert "data-focus" not in re.search(r'<div id="inspection-map"[^>]*>', page)[0]  # the whole location


def test_ea_inspections_says_when_there_are_no_figures(database, tmp_path):
    page = (publish(database, tmp_path) / "ea-inspections" / WEST_OKEMENT / "index.html").read_text()
    assert ("This waterbody is part of the Torridge operational catchment. There is no regulatory data for this\n"
            "      operational catchment yet.") in page
    for title in ["Inspections", "Compliance", "Enforcement", "Enforcement actions"]:
        assert f"<h2>{title}</h2>" in page


def test_sewerage_has_the_power_bis_three_sections(database, tmp_path):
    # Sewage treatment works: SWW's works in the waterbody, each with its limit now (AMP8's, else AMP7's).
    limits = {"amp7_limit": None, "amp8_limit": None, "amp9_limit": None}
    insert(database, "treatment_works", [
        {**limits, "catchment_id": WEST_OKEMENT, "works_number": 1, "works_name": "OKEHAMPTON_STW", "amp7_limit": 0.7, "amp8_limit": 0.25},
        {**limits, "catchment_id": WEST_OKEMENT, "works_number": 2, "works_name": "BELSTONE_STW", "amp7_limit": 2.0, "amp9_limit": 0.5},
        {**limits, "catchment_id": WEST_OKEMENT, "works_number": 3, "works_name": "ALSWEAR_STW"},  # no limit: listed, but no permit
        {**limits, "catchment_id": EAST_OKEMONT, "works_number": 4, "works_name": "ELSEWHERE_STW", "amp8_limit": 1.0},
    ])
    insert(database, "ea_facts", facts(*[("Phosphate", 2022, "Phosphate", v) for v in (0.05, 0.057, 0.06)]))
    insert(database, "phosphate_point_diffuse", [
        {"catchment_id": WEST_OKEMENT, "source": source, "year": year, "percent": percent}
        for year, continuous in ((2025, 40.0), (2030, 20.0)) for source, percent in (("Continuous", continuous), ("Diffuse", 100 - continuous))
    ])
    # Water UK's overflows: Y if any of the waterbody's is; Unknown or N isn't.
    insert(database, "sewerage_improvements", [
        {"catchment_id": WEST_OKEMENT, "unique_id": "SWW1", "site_name": "A", "bathing_water": "N", "shellfish_water": "Y",
         "ecological_priority": "Unknown"},
        {"catchment_id": WEST_OKEMENT, "unique_id": "SWW2", "site_name": "B", "bathing_water": "N", "shellfish_water": "N",
         "ecological_priority": "N"},
    ])
    insert(database, "datasets", [{"table_name": name, "info_text": f"About {name}."} for name in (
        "sww_treated_sewage", "sww_overflows", "private_sewage", "phosphate_from_stws")])
    numbers = figures.Figures(gather(database))
    works = numbers.treatment_works(WEST_OKEMENT)
    assert [(row["works_name"], row["limit"]) for row in works] == [
        ("ALSWEAR_STW", None), ("BELSTONE_STW", 2.0), ("OKEHAMPTON_STW", 0.25)]  # by name; AMP9 isn't used
    assert numbers.stw_phosphate(WEST_OKEMENT) == [(2025, pytest.approx(0.0228)), (2030, pytest.approx(0.0114))]
    assert numbers.priority_flags(WEST_OKEMENT) == [("Bathing water", "N"), ("Shellfish water", "Y"), ("Ecological priority", "N")]
    assert numbers.priority_flags(EAST_OKEMONT) == [("Bathing water", "N"), ("Shellfish water", "N"), ("Ecological priority", "N")]

    page = (publish(database, tmp_path) / "sewerage" / WEST_OKEMENT / "index.html").read_text()
    sewerage = page.split('<div class="grid sewerage">')[1]  # not the panels down the left
    sections = re.findall(r'<section class="panel (\w+) (\w+)">\s*<div class="head">\s*<h2>([^<]+)</h2>', sewerage)
    assert sections == [("clay", "stw", "Sewage Treatment Works (continuous discharge of treated sewage)"),
                        ("purple", "overflows", "Storm Overflows (intermittent discharges)"),
                        ("pink", "private", "Private Sewerage")]
    assert "<tr><td>ALSWEAR_STW</td></tr>" in page and "ELSEWHERE_STW" not in page
    assert '<tr><td>BELSTONE_STW</td><td class="num">2</td></tr>' in page
    assert '<tr><td>OKEHAMPTON_STW</td><td class="num">0.25</td></tr>' in page
    assert '<td>ALSWEAR_STW</td><td class="num">' not in page  # no limit, so not under Phosphate Permits
    assert "<strong>Estimated phosphate (mg/l) from STWs 2025:</strong> 0.023" in page
    assert "<strong>Estimated phosphate (mg/l) from STWs 2030:</strong> 0.011" in page
    assert "<dt>Shellfish water:</dt><dd>Y</dd>" in page and "<dt>Ecological priority:</dt><dd>N</dd>" in page
    # One tile in each section, in this order, each with its own "i"; and an "i" for the estimates.
    assert re.findall(r'<span class="risk-name">([^<]+)</span>', page) == ["SWW Treated Sewage", "SWW Overflows", "Private Sewage"]
    for name in ("sww_treated_sewage", "sww_overflows", "private_sewage", "phosphate_from_stws"):
        assert f'popovertarget="info-{name}"' in page and f"<p>About {name}.</p>" in page, name
    # Gone, as on the Power BI: the Source of Phosphate table and the Continuous Discharge paragraph.
    assert "Source of Phosphate" not in page and "Continuous Discharge" not in page


def test_the_catchment_dashboard_adds_up_the_location(database, tmp_path):
    # East Okement has a row, but no figure for its farms (or a class): it isn't counted.
    insert(database, "waterbody_figures", [{"catchment_id": WEST_OKEMENT, "number_of_farms": 68},
                                           {"catchment_id": EAST_OKEMONT, "number_of_farms": None}])
    insert(database, "habitat_land_use", [
        {"catchment_id": WEST_OKEMENT, "habitat": "Woodland", "area_m2": 5_000_000},
        {"catchment_id": EAST_OKEMONT, "habitat": "Woodland", "area_m2": 1_000_000},
        {"catchment_id": EAST_OKEMONT, "habitat": "Urban", "area_m2": 2_000_000},
    ])
    insert(database, "location_text", [{"location_id": location_id(database), "why_failing": "Most rivers are failing."}])
    numbers = figures.Figures(gather(database))
    areas = numbers.areas()
    assert [(a.kind, a.slug) for a in areas] == [("management", ""), ("operational", "torridge")]  # North Devon is the whole location
    ids = [WEST_OKEMENT, EAST_OKEMONT]
    assert numbers.class_counts(ids) == [("High", None), ("Good", None), ("Moderate", None), ("Poor", 1), ("Bad", None)]
    assert numbers.total("waterbody_figures", "number_of_farms", ids) == figures.Total(68, 1, 2)
    habitat, covered = numbers.habitat_totals(ids)
    assert [(row["habitat"], row["area_ha"], row["share"]) for row in habitat] == [("Urban", 200, 25.0), ("Woodland", 600, 75.0)]
    assert covered.known == 2  # each share is of all their habitat areas (800 ha), as on the original

    folder = publish(database, tmp_path)
    page = (folder / "catchment-dashboard" / "index.html").read_text()
    assert '<a href="../catchment-dashboard/" aria-current="page">North Devon</a>' in page
    assert '<a href="../catchment-dashboard/torridge/">Torridge</a>' in page
    assert "Number of Farms: 68 <small" in page and "(1 of 2 waterbodies)" in page
    assert "<p>Most rivers are failing.</p>" in page
    assert 'data-geojson="../catchments.geojson?v=' in page and "data-links" not in page  # its catchments can't be clicked
    page = (folder / "catchment-dashboard" / "torridge" / "index.html").read_text()
    assert '<a href="../../catchment-dashboard/torridge/" aria-current="page">Torridge</a>' in page
    assert f'data-focus="{WEST_OKEMENT},{EAST_OKEMONT}"' in page or f'data-focus="{EAST_OKEMONT},{WEST_OKEMENT}"' in page


def test_catchment_insights_shows_each_focus_areas_questions(database, tmp_path):
    folder = publish(database, tmp_path)  # North Devon's questions are in content/north-devon/
    page = (folder / "catchment-insights" / "index.html").read_text()
    assert page.count('role="tab"') == len(site.INSIGHT_AREAS)
    assert '<section class="focus-panel" role="tabpanel" id="funding-delivery"' in page
    assert "<h2>State of the catchment</h2>" in page and "<h3>Overall condition</h3>" in page
    assert "<summary>How many river water bodies are achieving Good Ecological Status?</summary>" in page
    assert "under development and is not fully populated" in page  # the note at the top, as on their pages
    assert "This section is under development." not in page  # every focus area has its questions
    assert (folder / "assets" / "tabs.js").is_file()


def test_catchment_insights_come_from_the_locations_file(database, tmp_path, monkeypatch):
    monkeypatch.setattr(site, "CONTENT", tmp_path / "content")
    page = (publish(database, tmp_path / "out") / "catchment-insights" / "index.html").read_text()
    assert page.count("This section is under development.") == len(site.INSIGHT_AREAS)  # no file for it

    (tmp_path / "content" / "north-devon").mkdir(parents=True)
    path = tmp_path / "content" / "north-devon" / "catchment-insights.yaml"
    path.write_text('Fish:\n  title: Fish\n  groups:\n    - heading: Barriers\n      questions:\n'
                    '        - question: "How many?"\n          answer: "**About 400**"\n        - question: "Where?"\n')
    page = (publish(database, tmp_path / "out") / "catchment-insights" / "index.html").read_text()
    assert '<summary>How many?</summary>\n      <div class="answer"><p><strong>About 400</strong></p></div>' in page
    assert '<summary>Where?</summary>\n      <div class="answer"></div>' in page  # no answer yet
    assert page.count("This section is under development.") == len(site.INSIGHT_AREAS) - 1

    path.write_text("Fishes:\n  title: Fish\n")  # not a focus area's name
    with pytest.raises(PublishProblem, match="focus areas that aren't on Catchment Insights: Fishes"):
        publish(database, tmp_path / "out")
    path.write_text("Fish:\n  groups:\n    - questions:\n        - answer: No question\n")
    with pytest.raises(PublishProblem, match="every question in Fish needs a 'question:' line"):
        publish(database, tmp_path / "out")


def test_intervention_management_shows_each_focus_area(database, tmp_path):
    here = location_id(database)
    insert(database, "location_text", [{
        "location_id": here, "critical_path": "**Starting Position (2025)**\n---\n**Step 1: Deliver**",
        "intervention_summary": "**What the analysis tells us**", "unit_costs_purpose": "**Purpose**",
        "community_action": "Walk your local river.",
    }])
    insert(database, "intervention_types", [
        {"location_id": here, "number": 1, "name": "Investment in STWs (phosphate reduction)", "button": "Sewage treatment works investment",
         "summary_group": "Priority interventions (not in order of priority)", "percent_available": 100, "percent_delivered": 0, "summary_lead": "SWW", "description": "Reduce phosphorus.",
         "lead_organisation": "South West Water", "progress": "- AMP8 is being delivered", "groups": "Highest Priority\nSecondary Priority",
         "funding_route": "AMP 8-10", "typical_cost": "- Small works: £1m\n- Medium works: £3m", "cost_notes": "**Note:** a broad average"},
    ])
    insert(database, "intervention_types", [  # a separate insert, as it leaves columns out
        {"location_id": here, "number": 2, "name": "Fish data", "summary_group": "Secondary interventions",
         "percent_available": 0, "percent_delivered": None},
    ])
    insert(database, "intervention_waterbodies", [
        {"catchment_id": WEST_OKEMENT, "intervention": 1, "group_number": 2, "size": "AMP9", "estimated_cost": 3_000_000,
         "funding_available": 3_000_000, "finished_delivery": "2030-2035", "lead": "SWW"},
    ])
    insert(database, "intervention_waterbodies", [{"catchment_id": EAST_OKEMONT, "intervention": 1, "group_number": 1, "estimated_cost": 3_000_000, "lead": "SWW"}])
    insert(database, "intervention_waterbodies", [
        {"catchment_id": WEST_OKEMENT, "intervention": 2, "group_number": 1, "note": "abandoned mine", "estimated_cost": 6_000,
         "funding_available": 0, "lead": "WRT"},
    ])
    numbers = figures.Figures(gather(database))
    # Each type's No. of RWBs is its waterbodies, and its cost theirs added up.
    assert [(t["summary_rwbs"], t["summary_cost"]) for t in numbers.intervention_types()] == [(2, 6_000_000), (1, 6_000)]
    priority, secondary = numbers.intervention_summary()
    assert (priority.name, priority.cost, priority.available, priority.to_find) == ("Priority interventions (not in order of priority)", 6_000_000, 6_000_000, 0)
    assert numbers.intervention_total().cost == 6_006_000 and numbers.intervention_total().to_find == 6_000
    assert [(heading, [row["catchment_id"] for row in rows]) for heading, rows in numbers.intervention_waterbodies(1)] == [
        ("Highest Priority", [EAST_OKEMONT]), ("Secondary Priority", [WEST_OKEMENT]),
    ]

    folder = publish(database, tmp_path)
    page = (folder / "intervention-management" / "index.html").read_text()
    assert "under development" not in page
    assert '<div class="focus-body"><p><strong>Starting Position (2025)</strong></p></div>' in page  # --- starts a new box
    assert '<div class="focus-body"><p><strong>Step 1: Deliver</strong></p></div>' in page
    # Unit Cost of Interventions: each type with a typical cost (so not Fish data), its words as on Interventions Detail.
    unit_costs = page[page.index('id="unit-cost-of-interventions"'):page.index('id="intervention-summary"')]
    assert "<h3>1. Investment in STWs (phosphate reduction)</h3>" in unit_costs and "<li>Medium works: £3m</li>" in unit_costs
    assert "<p><strong>Intervention:</strong> Reduce phosphorus.</p>" in unit_costs
    assert "<p><strong>Delivery lead:</strong> South West Water</p>" in unit_costs
    assert "<p><strong>Funding route:</strong> AMP 8-10</p>" in unit_costs and "a broad average" in unit_costs
    assert "Fish data" not in unit_costs
    assert '<tr class="part"><th scope="colgroup" colspan="6">Secondary interventions</th></tr>' in page
    assert "<td class=\"c\">£6m</td>" in page and "<td class=\"c\">£6,000</td>" in page
    assert "<td class=\"c\">Data to follow</td>" in page  # no % delivered yet
    assert "Total: c.£6.0m, of which c.£6.0m available, and c.£0.0m to be found" in page
    assert "Overall total: c.£6.0m, of which c.£6.0m available, and c.£0.0m to be found" in page
    assert '<button type="button" role="tab" id="tab-intervention-1" aria-controls="intervention-1">1. Sewage treatment works investment</button>' in page
    assert '<button type="button" role="tab" id="tab-intervention-2" aria-controls="intervention-2">2. Fish data</button>' in page  # no button text: its name
    assert '<h4 class="group">Highest Priority</h4>' in page
    assert f'<a href="../river-status/{WEST_OKEMENT}/">West Okement</a> – abandoned mine' in page
    assert "<p>Walk your local river.</p>" in page


def test_tables_about_a_whole_location_only_have_its_own_row(database):
    with database.begin() as conn:
        other = conn.scalar(sa.text("INSERT INTO locations (name, catchment_ids) VALUES ('Elsewhere', :ids) RETURNING id"),
                            {"ids": [EAST_OKEMONT]})
    insert(database, "location_text", [
        {"location_id": location_id_of(database, "North Devon"), "why_failing": "North Devon's text"},
        {"location_id": other, "why_failing": "Elsewhere's text"},
    ])
    with database.connect() as conn:
        found = {row.name: collect.collect(conn, SCHEMA, row) for row in collect.locations(conn, SCHEMA)}
    assert figures.Figures(found["North Devon"]).location_text()["why_failing"] == "North Devon's text"
    assert figures.Figures(found["Elsewhere"]).location_text()["why_failing"] == "Elsewhere's text"


def location_id_of(engine, name):
    with engine.connect() as conn:
        return conn.scalar(sa.text("SELECT id FROM locations WHERE name = :name"), {"name": name})


@pytest.mark.parametrize("text, html", [
    ("One line", "<p>One line</p>"),
    ("Two\nlines", "<p>Two<br>\nlines</p>"),
    ("A\n\nB", "<p>A</p>\n<p>B</p>"),
    ("Groups:\n• One – 27\n- Two\n* Three", "<p>Groups:</p>\n<ul>\n<li>One – 27</li>\n<li>Two</li>\n<li>Three</li>\n</ul>"),
    ("-27 degrees", "<p>-27 degrees</p>"),  # a dash with no space isn't a list
    ("- A\n  - inside A\n  - > 0.03 = High", "<ul>\n<li>A\n<ul>\n<li>inside A</li>\n<li>&gt; 0.03 = High</li>\n</ul>\n</li>\n</ul>"),
    ("**Bold** and [a link](https://example.org)", '<p><strong>Bold</strong> and <a href="https://example.org">a link</a></p>'),
    ("Email a@example.org or see https://example.org",
     '<p>Email <a href="mailto:a@example.org">a@example.org</a> or see <a href="https://example.org">https://example.org</a></p>'),
    ("> In a grey box", "<blockquote>\n<p>In a grey box</p>\n</blockquote>"),
    ("a < b <b>c</b>", "<p>a &lt; b &lt;b&gt;c&lt;/b&gt;</p>"),  # typed HTML is shown as typed
    ("[x](javascript:alert(1))", "<p>[x](javascript:alert(1))</p>"),  # a link that would run a script isn't made
    ("C:\\Data\\File_Name_2025.xlsx\n    indented\n---", "<p>C:\\Data\\File_Name_2025.xlsx<br>\nindented<br>\n---</p>"),  # no other Markdown
    ("2030. The plan\n1) Next", "<p>2030. The plan<br>\n1) Next</p>"),  # not a numbered list
    ("- 1. In a bullet", "<ul>\n<li>1. In a bullet</li>\n</ul>"),
    (None, ""),
])
def test_hand_written_text_becomes_paragraphs_and_lists(text, html):
    assert str(formatted(text)) == html


def test_hand_written_text_can_have_headings_and_sections_that_open_and_close():
    html = str(formatted("Intro\n\n## Understanding\n\nWhy\n\n### Left-hand panel\n\nOne\n\n#### Risk Levels\n\n"
                         "Two\n\n### River Status\n\n### EA Data\n\nThree\n\n## After\n\nEnd"))
    assert html == (
        "<p>Intro</p>\n<h2>Understanding</h2>\n<p>Why</p>\n"
        '<details class="section" open>\n<summary>Left-hand panel</summary>\n<div class="section-body">\n'
        "<p>One</p>\n<h4>Risk Levels</h4>\n<p>Two</p>\n</div>\n</details>\n"  # only the first section starts open
        '<details class="section">\n<summary>River Status</summary>\n<div class="section-body">\n</div>\n</details>\n'
        '<details class="section">\n<summary>EA Data</summary>\n<div class="section-body">\n<p>Three</p>\n</div>\n</details>\n'
        "<h2>After</h2>\n<p>End</p>"  # a ## heading ends the section before it
    )


def test_links_to_the_assets_change_when_the_files_do(database, tmp_path):
    """So browsers don't show an old stylesheet, script or map after a publish."""
    folder = publish(database, tmp_path)
    first = site.version(folder)
    assert f'href="../../assets/style.css?v={first}"' in (folder / "ea-data" / WEST_OKEMENT / "index.html").read_text()
    assert site.version(publish(database, tmp_path)) == first  # nothing changed: browsers can keep their copies
    with database.begin() as conn:
        conn.execute(sa.text("UPDATE locations SET catchment_ids = :ids"), {"ids": [WEST_OKEMENT]})
    assert site.version(publish(database, tmp_path)) != first  # the map changed


# --- The postcode search ------------------------------------------------------

def test_the_postcode_search_finds_the_catchment_each_postcode_is_in(database, tmp_path):
    folder = publish(database, tmp_path)  # no postcodes imported: no search
    page = (folder / "river-status" / WEST_OKEMENT / "index.html").read_text()
    assert "<h2>Click the map to select a river catchment</h2>" in page
    assert '<form class="postcode"' not in page and "Royal Mail" not in page
    assert not (folder / "postcodes").exists()

    insert(database, "postcodes", [
        {"postcode": "EX20 1AA", "catchment_id": WEST_OKEMENT, "latitude": 50.7, "longitude": -4.0},
        {"postcode": "EX20 1AB", "catchment_id": EAST_OKEMONT, "latitude": 50.7, "longitude": -3.9},
        {"postcode": "EX21 5AA", "catchment_id": WEST_OKEMENT, "latitude": 50.8, "longitude": -4.1},
    ])
    folder = publish(database, tmp_path)
    assert sorted(p.name for p in (folder / "postcodes").iterdir()) == ["EX20.json", "EX21.json"]  # a file per district
    assert json.loads((folder / "postcodes" / "EX20.json").read_text()) == {"1AA": WEST_OKEMENT, "1AB": EAST_OKEMONT}
    version = site.version(folder)
    for tab in site.TABS:
        page = (folder / tab / WEST_OKEMENT / "index.html").read_text()
        assert "<h2>Click the map to select a river catchment, or enter a postcode</h2>" in page
        assert 'aria-label="Postcode" placeholder="EX37 9AY"' in page  # an example, in grey
        assert f'data-postcodes="../../postcodes/" data-version="{version}" data-links="../../{tab}/"' in page  # stays on the tab
        assert f'data-selected="{WEST_OKEMENT}" data-selected-name="West Okement" data-location="North Devon"' in page
    page = (folder / "land-use" / "index.html").read_text()  # before a catchment is chosen
    assert 'data-postcodes="../postcodes/"' in page and 'data-selected="" data-selected-name=""' in page
    assert f'<script src="../assets/postcode.js?v={version}"></script>' in page
    assert "contains Royal Mail data © Royal Mail" in page  # the credit line Code-Point Open's licence asks for
    assert (folder / "assets" / "postcode.js").is_file()

    with database.begin() as conn:
        conn.execute(sa.text("UPDATE postcodes SET catchment_id = :id WHERE postcode = 'EX21 5AA'"), {"id": EAST_OKEMONT})
    assert site.version(publish(database, tmp_path)) != version  # browsers fetch the changed file again

    with database.begin() as conn:
        conn.execute(sa.text("UPDATE locations SET catchment_ids = :ids"), {"ids": [WEST_OKEMENT]})
    folder = publish(database, tmp_path)
    assert sorted(p.name for p in (folder / "postcodes").iterdir()) == ["EX20.json"]  # only the location's own catchments
    assert json.loads((folder / "postcodes" / "EX20.json").read_text()) == {"1AA": WEST_OKEMENT}


def test_the_catchments_can_be_chosen_by_name(database, tmp_path):
    folder = publish(database, tmp_path)
    page = (folder / "ea-data" / WEST_OKEMENT / "index.html").read_text()
    assert '<div class="catchment-list" data-links="../../ea-data/">' in page  # stays on the tab, as the map does
    assert page.index(f'<option value="{EAST_OKEMONT}" data-group="Torridge">East Okemont River</option>') < page.index(
        f'<option value="{WEST_OKEMENT}" data-group="Torridge" selected>West Okement</option>')  # A to Z, with this one chosen
    assert '<option value="" disabled>Or choose from the list</option>' in page
    assert 'class="list-order"' not in page  # all in one operational catchment: nothing to group by
    assert f'<script src="../../assets/catchment-list.js?v={site.version(folder)}"></script>' in page
    page = (folder / "river-status" / "index.html").read_text()  # before a catchment is chosen
    assert '<option value="" disabled selected>Or choose from the list</option>' in page

    with database.begin() as conn:
        conn.execute(sa.text("UPDATE catchments SET operational_catchment = 'Taw' WHERE id = :id"), {"id": EAST_OKEMONT})
    page = (publish(database, tmp_path) / "ea-data" / WEST_OKEMENT / "index.html").read_text()
    assert f'<option value="{EAST_OKEMONT}" data-group="Taw">' in page
    assert '<label><input type="radio" name="list-order" value="name" autocomplete="off" checked> A to Z</label>' in page
    assert '<label><input type="radio" name="list-order" value="area" autocomplete="off"> By area</label>' in page
    assert page.index('class="list-order"') < page.index('<select aria-label="Choose a river catchment by name"')  # the switch first
