"""The admin page's diagram of every table, made from the master schema file."""

import pytest
from fastapi.testclient import TestClient

from catalyst.admin import diagram
from catalyst.admin.app import _templates
from catalyst.db import load_schema
from catalyst.db.schema import build_schema

from .test_admin import app, client, page_model  # noqa: F401  (the logged-in admin page)


NO_SECTIONS = """
sections: []
"""


def render(model: dict, **context) -> str:
    """The admin page for a model, without the database."""
    publishing = {"last": None, "waiting": 0, "tables": []}  # the Publish box, before any publish
    return _templates().env.get_template("home.html").render(
        {"model": model, "user": "tom", "message": None, "publishing": publishing, **context}
    )


def test_the_model_has_every_table_and_column():
    schema = load_schema()
    tables = {t["name"]: t for t in diagram.model(schema)["tables"]}
    # All but the admin page's own records (diagram.yaml's left_off), which no data comes into.
    assert set(tables) == set(schema.metadata.tables) - {"uploads", "publishes"}
    for table in schema.metadata.tables.values():
        if table.name not in tables:
            continue
        assert tables[table.name]["title"] == table.info["title"]
        assert [c["name"] for c in tables[table.name]["columns"]] == [c.name for c in table.columns]


def test_each_table_has_a_few_example_rows():
    # Rows 2 to 5 of each table's columns on the page, a value for each column (schema.yaml's examples).
    tables = {t["name"]: {c["name"]: c["examples"] for c in t["columns"]} for t in diagram.model(load_schema())["tables"]}
    for name, columns in tables.items():
        assert {len(examples) for examples in columns.values()} == {4}, name
    assert tables["catchments"]["upstream_ids"][0] == "(none)"
    assert tables["catchments"]["river_length_km"][0] == "21.13"  # as text, as the page shows it
    assert tables["livestock"]["number_note"][:2] == ["–", "–"]  # an empty cell


def test_the_rows_are_in_blocks_by_what_each_row_is_about():
    model = diagram.model(load_schema())
    sections = {s["title"]: s["tables"] for s in model["sections"]}
    # Every table on the page has a section (none in Other tables).
    assert list(sections) == ["Locations", "Catchments", "Common to all", "Rules"]
    assert [s["about"] for s in model["sections"]] == ["location", "catchment", "everything", "everything"]
    assert sections["Locations"] == ["locations", "intervention_types", "ea_inspection_figures", "ea_inspection_actions",
                                     "location_text"]
    assert sections["Locations"][0] == "locations"  # each block's list first, without a subgroup
    assert sections["Catchments"][0] == "catchments"
    assert sections["Common to all"] == ["datasets"]
    assert sections["Rules"] == ["rating_bands", "rating_values", "livestock_factors", "ea_measures", "ranking_points"]
    tables = {t["name"]: t for t in model["tables"]}
    # Each table's section is what its rows link to (checked by diagram.py, so the page wouldn't open otherwise).
    schema = load_schema()
    for title, about in [("Locations", "locations"), ("Catchments", "catchments")]:
        for name in sections[title]:
            targets = {fk.column.table.name for c in schema.metadata.tables[name].columns for fk in c.foreign_keys}
            assert name == about or targets == {about}, name
    catchments = next(s for s in model["sections"] if s["title"] == "Catchments")
    assert [g["title"] for g in catchments["subgroups"]] == [
        "Waterbodies and their classification", "Land and farming", "Sewage and phosphate", "Interventions", "Text we write"]
    assert ["catchments"] + [name for g in catchments["subgroups"] for name in g["tables"]] == sections["Catchments"]
    assert tables["livestock"]["section"] == "Catchments"
    assert tables["livestock"]["subgroup"] == "Land and farming"
    assert tables["catchments"]["subgroup"] is None
    locations = next(s for s in model["sections"] if s["title"] == "Locations")
    assert [g["title"] for g in locations["subgroups"]] == [
        "Interventions", "EA inspections of farms, by operational catchment", "Text we write"]
    assert tables["rating_bands"]["subgroup"] is None  # Rules has no subgroups
    assert [t["name"] for t in model["tables"]] == [name for names in sections.values() for name in names]


def test_the_model_says_how_each_table_is_filled():
    tables = {t["name"]: t for t in diagram.model(load_schema())["tables"]}
    assert tables["catchments"]["fill"] == "api"
    assert tables["catchments"]["source"] == "EA Catchment Data Explorer"
    assert tables["catchments"]["url"] == "https://environment.data.gov.uk/catchment-planning/"
    assert all(t["url"].startswith("https://") for t in tables.values() if t["fill"] == "api")  # each has a web page
    # Tables downloaded by the same command share one box on the page.
    assert tables["ea_classifications"]["command"] == tables["ea_rnags"]["command"] != tables["catchments"]["command"]
    assert tables["catchments"]["command"] == "docker compose run --rm importer catchments imports/catchments.json"
    assert tables["ea_facts"]["fill"] == "input" and tables["location_text"]["fill"] == "excel"
    assert tables["rating_bands"]["fill"] == "excel"  # the rules are typed in too
    assert tables["locations"]["fill"] == "command"
    assert all(t["fill"] in {"api", "input", "excel"} for t in tables.values() if t["kind"] == "data")
    # Tables filled from the same source file share one box on the page, too.
    assert tables["phosphate_sources"]["fill"] == tables["phosphate_point_diffuse"]["fill"] == "input"
    assert tables["phosphate_sources"]["input"] == tables["phosphate_point_diffuse"]["input"] == "sagis_phosphate"
    assert tables["locations"]["summary"].startswith("One row per dashboard location (e.g. North Devon): ")
    assert tables["habitat_land_use"]["one_row_per"] == ["Catchment ID", "Habitat"]


def test_locations_and_catchments_are_the_main_tables():
    """Each is the table its block's other rows are about, so it's drawn first in its block, and darker."""
    tables = {t["name"]: t for t in diagram.model(load_schema())["tables"]}
    assert {name for name, t in tables.items() if t["main"]} == {"locations", "catchments"}
    assert all("number" not in t and "holds" not in t for t in tables.values())  # no numbers, no "As it came"


def test_each_table_says_what_goes_where():
    schema = load_schema()
    model = diagram.model(schema)
    tables = {t["name"]: t for t in model["tables"]}
    # A source file's: a row for each of its steps, from the file's columns into the table's, and how.
    livestock = tables["livestock"]["mapping"]
    assert (livestock["kind"], livestock["file"], livestock["sheet"]) == ("input", "APHA Livestock Data Feb 2026.xlsx", "Appendix 1 EIR2026_00630")
    assert [row["to"] for row in livestock["rows"]] == [["catchment_id"], ["livestock"], ["number", "number_note"], ["density"]]
    assert livestock["rows"][0]["from"] == ["Catchment Name"] and "Pig Density Per SqKm" in livestock["rows"][3]["from"]
    assert "worked out when publishing" in livestock["rows"][-1]["how"]
    assert tables["phosphate_point_diffuse"]["mapping"]["sheet"] == "Phosphate Point vs Diffuse"  # its own sheet
    sources = {i["name"]: i for i in model["inputs"]}
    assert sources["waterbody_lookup"]["tables"] == ["waterbody_figures"]
    assert sources["apha_livestock"]["headings"][0] == "Catchment Name" and sources["apha_livestock"]["sheet"] == "Appendix 1 EIR2026_00630"
    # A download's: what's downloaded, then each of its columns into the table's (as it is, unless it says how).
    rnags = tables["ea_rnags"]["mapping"]
    assert rnags["kind"] == "api" and rnags["about"].startswith("The EA's reasons for not achieving good (CSV)")
    assert rnags["rows"][0] == {"from": ["ID"], "to": ["id"], "how": "As a number."}
    assert {"from": ["Swmi"], "to": ["source_type"], "how": ""} in rnags["rows"]
    assert "#N/A" in tables["storm_overflows"]["mapping"]["rows"][-2]["how"]  # not cut off as a YAML comment
    for t in tables.values():
        if t["fill"] == "api":  # every column but an automatic one, in the table's order
            table = schema.metadata.tables[t["name"]]
            columns = [c.name for c in table.columns if c.identity is None and c.server_default is None]
            into = list(dict.fromkeys(name for row in t["mapping"]["rows"] for name in row["to"]))
            assert into == columns, t["name"]
            assert all(row["from"] for row in t["mapping"]["rows"]), t["name"]
    # An Excel table's file is in its own layout, so each column goes straight in. One no data comes into: none.
    assert tables["location_text"]["mapping"]["rows"] == []
    assert tables["location_text"]["mapping"]["about"].startswith("The file is laid out like the table")
    assert tables["locations"]["mapping"] is None
    for t in tables.values():  # every table data comes into has one
        assert (t["mapping"] is not None) == (t["fill"] in {"api", "input", "excel"}), t["name"]


def test_each_downloaded_table_has_a_real_example():
    """Copied from a download into diagram.yaml: rows coming in, and the same rows going out. The mapping shows the
    first row's values, so each of its columns is in them."""
    tables = {t["name"]: t for t in diagram.model(load_schema())["tables"]}
    for t in tables.values():
        if t["fill"] == "api":
            mapping = t["mapping"]
            example = mapping["example"]
            assert example["about"] and example["in"]["rows"] and example["out"]["rows"], t["name"]
            for row in mapping["rows"]:
                assert set(row["from"]) <= set(example["in"]["columns"]), (t["name"], row)
                assert set(row["to"]) <= set(example["out"]["columns"]), (t["name"], row)
    overflows = tables["storm_overflows"]["mapping"]
    assert overflows["example"]["in"]["rows"][0][-2] == "319:14:24"  # a time, not read as a number
    assert overflows["example"]["out"]["rows"][0][-2:] == [319.24, 84]


def test_the_model_says_where_each_data_table_is_on_the_dashboards():
    tables = {t["name"]: t for t in diagram.model(load_schema())["tables"]}
    for t in tables.values():
        if t["kind"] == "data":  # every one is somewhere, so a new table needs adding to diagram.yaml
            assert t["dashboard"] and all(place["panels"] for place in t["dashboard"]), t["name"]
    assert tables["datasets"]["dashboard"] == [{"page": "Every dashboard page", "panels": ['"i" info buttons']}]
    assert {"page": "Land Use Data", "panels": ["River Information"]} in tables["catchments"]["dashboard"]  # its area and rivers
    # A panel's name can be on more than one page, from different tables: the page tells them apart.
    assert {"page": "River Status", "panels": ["Why is the river failing?", "What is happening now?", "Intervention hypothesis"]} \
        in tables["river_status_text"]["dashboard"]
    assert "Intervention hypothesis" in {panel for place in tables["location_text"]["dashboard"] if place["page"] == "Catchment Dashboard"
                                         for panel in place["panels"]}
    # A panel with data from several tables is listed for each, in the dashboards' order.
    for name in ["ea_classifications", "ea_facts", "ea_measures"]:
        assert {"page": "EA Data", "panels": ["Environment Agency Scoring"]} in tables[name]["dashboard"]
    # The Risk Levels tiles: each table they're worked out from, on the pages it's on.
    assert [place["page"] for place in tables["esme_indicators"]["dashboard"]] == ["River Status", "Land Use Data"]
    assert "Risk Levels" in tables["rating_bands"]["dashboard"][1]["panels"]  # a rule, where it's used


def test_the_model_has_every_link():
    model = diagram.model(load_schema())
    links = {(l["from"], l["column"], l["to"], l["kind"]) for l in model["links"]}
    data_tables = [t["name"] for t in model["tables"] if t["kind"] == "data"]
    by_catchment = [t["name"] for t in model["tables"] if t["kind"] == "data" and any(c["name"] == "catchment_id" for c in t["columns"])]
    by_location = {"location_text", "intervention_types", "ea_inspection_figures", "ea_inspection_actions"}  # about a whole location
    assert set(data_tables) - set(by_catchment) == by_location
    assert {(name, "catchment_id", "catchments", "id") for name in by_catchment} <= links
    assert {(name, "location_id", "locations", "id") for name in by_location} <= links
    assert ("locations", "catchment_ids", "catchments", "list") in links
    assert {("datasets", "table_name", name, "name") for name in data_tables} <= links
    assert not {name for link in links for name in (link[0], link[2])} & {"uploads", "publishes"}  # left off the page


def test_a_mistake_in_diagram_yaml_is_reported(tmp_path):
    settings = tmp_path / "diagram.yaml"
    settings.write_text(NO_SECTIONS.replace("sections: []", "sections: [{title: X, about: catchment, description: Y, tables: [nope]}]"))
    with pytest.raises(ValueError, match="lists nope, which isn't a table on the page"):
        diagram.model(load_schema(), diagram_file=settings)
    settings.write_text(NO_SECTIONS.replace("sections: []", "sections: [{title: X, about: catchment, description: Y, tables: [livestock]}, "
                                                            "{title: Z, about: catchment, description: Y, tables: [livestock]}]"))
    with pytest.raises(ValueError, match="lists livestock in more than one section"):
        diagram.model(load_schema(), diagram_file=settings)
    settings.write_text(NO_SECTIONS.replace("sections: []", "sections: [{title: X, about: catchment, description: Y, subgroups: ["
                                                            "{title: A, tables: [livestock]}, {title: B, tables: [livestock]}]}]"))
    with pytest.raises(ValueError, match="lists livestock in more than one section"):
        diagram.model(load_schema(), diagram_file=settings)
    settings.write_text(NO_SECTIONS.replace("sections: []", "sections: [{title: X, description: Y, tables: [livestock]}]"))
    with pytest.raises(ValueError, match="should say what the section X's rows are about: about: location, catchment, everything"):
        diagram.model(load_schema(), diagram_file=settings)
    for about, name, problem in [
        ("location", "livestock", "puts livestock in X, but each of its rows is about a catchment, not a location"),
        ("catchment", "location_text", "puts location_text in X, but each of its rows is about a location, not a catchment"),
        ("everything", "catchments", "puts catchments in X, but each of its rows is about a catchment, not everything"),
        ("catchment", "rating_bands", "puts rating_bands in X, but each of its rows is about everything, not a catchment"),
    ]:
        settings.write_text(NO_SECTIONS.replace("sections: []", f"sections: [{{title: X, about: {about}, description: Y, "
                                                                f"subgroups: [{{title: A, tables: [{name}]}}]}}]"))
        with pytest.raises(ValueError, match=problem):
            diagram.model(load_schema(), diagram_file=settings)
    settings.write_text(NO_SECTIONS + "filled: {nope: {how: admin}}\n")
    with pytest.raises(ValueError, match="has nope, which isn't in schema.yaml"):
        diagram.model(load_schema(), diagram_file=settings)
    settings.write_text(NO_SECTIONS + "filled: {catchments: {source: EA, url: 'javascript:alert(1)'}}\n")
    with pytest.raises(ValueError, match="should start with https://"):
        diagram.model(load_schema(), diagram_file=settings)
    for mapping, problem in [
        ("{WB_ID: id}", "gives catchments a mapping that isn't a list"),
        ("[{WB_ID: nope}]", "gives catchments a mapping into nope, which isn't one of its columns"),
        ("[{from: WB_ID, to: id, eg: x}]", "isn't `heading: column`, or `from`, `to` and `how`"),
        ("[{from: WB_ID, to: []}]", "needs a column to go `to`"),
    ]:
        settings.write_text(NO_SECTIONS + f"filled: {{catchments: {{mapping: {mapping}}}}}\n")
        with pytest.raises(ValueError, match=problem):
            diagram.model(load_schema(), diagram_file=settings)
    settings.write_text(NO_SECTIONS + "filled: {catchments: {example: {in: [{WB_ID: X}], out: [{nope: X}]}}}\n")
    with pytest.raises(ValueError, match="gives catchments an example with nope, which isn't one of its columns"):
        diagram.model(load_schema(), diagram_file=settings)
    settings.write_text(NO_SECTIONS + "filled: {catchments: {example: {in: [{WB_ID: X}]}}}\n")
    with pytest.raises(ValueError, match="gives catchments an example without `out`"):
        diagram.model(load_schema(), diagram_file=settings)
    for left_off, problem in [("[nope]", "should list tables in schema.yaml"), ("[livestock]", "has livestock, a data table")]:
        settings.write_text(NO_SECTIONS + f"left_off: {left_off}\n")
        with pytest.raises(ValueError, match=problem):
            diagram.model(load_schema(), diagram_file=settings)
    settings.write_text(NO_SECTIONS + "dashboard: {River Status: {Risk Levels: [esme_indicators, nope]}}\n")
    with pytest.raises(ValueError, match="gives River Status's Risk Levels panel the table nope, which isn't in schema.yaml"):
        diagram.model(load_schema(), diagram_file=settings)
    settings.write_text(NO_SECTIONS + "dashboard: {River Status: [Risk Levels]}\n")
    with pytest.raises(ValueError, match="should list each page, then each panel on it"):
        diagram.model(load_schema(), diagram_file=settings)
    settings.write_text(NO_SECTIONS + "links: [{from: locations.nope, to: catchments}]\n")
    with pytest.raises(ValueError, match="has locations.nope, which isn't in schema.yaml"):
        diagram.model(load_schema(), diagram_file=settings)


def test_text_from_the_schema_cant_break_the_page(tmp_path):
    sections = tmp_path / "diagram.yaml"
    sections.write_text(NO_SECTIONS)
    title = "Fish & </script><b>chips</b>"
    schema = build_schema({"tables": {"things": {
        "title": title,
        "columns": {"id": {"type": "integer", "primary_key": True, "example": "<b>1</b>"}},
    }}})
    page = render(diagram.model(schema, diagram_file=sections), message="<i>Done</i>")
    assert "</script><b>" not in page and "<i>Done</i>" not in page
    model = page_model(page)
    assert model["tables"][0]["title"] == title  # the page shows it as text
    assert model["sections"][0]["title"] == "Other tables"  # a table without a section still appears


# --- In the admin page -----------------------------------------------------------

def test_the_admin_page_is_the_diagram(app, client):
    response = TestClient(app).get("/admin", follow_redirects=False)
    assert (response.status_code, response.headers["location"]) == (303, "/admin/login")

    page = client.get("/admin")
    assert page.status_code == 200
    assert page.headers["content-type"].startswith("text/html")
    assert '<meta name="robots" content="noindex, nofollow">' in page.text
    assert "<h1>Your data</h1>" in page.text and "Logged in as <strong>tom</strong>" in page.text
    rows = {t["name"]: t["rows"] for t in page_model(page.text)["tables"]}
    assert set(rows) == set(app.state.schema.metadata.tables) - {"uploads", "publishes"}
    assert rows["catchments"] == 2
    # Few words: no numbered screenshots page (Tom, 11 December 2026; each panel's screenshot is beside how it's
    # worked out since 18 December 2026: test_worked.py), and no Power BI (the page's own words, or the model's).
    assert client.get("/admin/screenshots").status_code == 404 and "/admin/screenshots\"" not in page.text
    assert "split-title" not in page.text and "power bi" not in page.text.lower()
