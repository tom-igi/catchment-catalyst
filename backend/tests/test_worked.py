"""How each dashboard panel is worked out, and its screenshot: the two columns on the right of the admin page
(catalyst/admin/worked.py)."""

import json
import re

import pytest
from fastapi.testclient import TestClient

from catalyst.admin import worked
from catalyst.publish import site

from .test_admin import app, client  # noqa: F401 (fixtures)
from .test_import_catchments import WEST_OKEMENT
from .test_publish import SCHEMA, database, gather, insert  # noqa: F401 (database is a fixture)

HABITAT = "land-use-habitat"


def test_habitat_is_worked_out_as_the_dashboard_shows_it(database, tmp_path):
    insert(database, "habitat_land_use", [{"catchment_id": WEST_OKEMENT, "habitat": "Woodland", "area_m2": 1_500_000},
                                          {"catchment_id": WEST_OKEMENT, "habitat": "Farmland", "area_m2": 8_500_000}])
    with database.connect() as conn:
        w = worked.work_out(conn, SCHEMA, HABITAT, WEST_OKEMENT)
    assert (w["waterbody"]["id"], w["page"], w["panel"]) == (WEST_OKEMENT, "Land Use Data", "Habitat and Land Usage")
    # What it's worked out from: the waterbody's rows, and the rule's bands.
    habitat, bands = w["inputs"]
    assert (habitat["table"], habitat["rows"], habitat["total"]) == ("habitat_land_use", [["Farmland", 8_500_000], ["Woodland", 1_500_000]], 2)
    assert bands["table"] == "rating_bands" and ["Woodland", "Medium", "at or above", 10] in bands["rows"]
    # Each step, with its numbers.
    assert "1,000.00 ha" in next(s["text"] for s in w["steps"] if s["name"] == "Added up")
    assert w["working"]["rows"][0] == ["Farmland", "8,500,000", "850.00", "85.00", "High at or above 60 · Medium at or above 40 · Low otherwise",
                                       "High: 85.00 is at or above 60"]
    assert w["working"]["rows"][1][-1] == "Medium: 15.00 is at or above 10"
    # And what the page shows: exactly what's published.
    assert w["dashboard"]["rows"] == [["Farmland", "850", "85.0%", "High"], ["Woodland", "150", "15.0%", "Medium"]]
    site.write_location(gather(database), tmp_path)
    page = (tmp_path / "north-devon" / "land-use" / WEST_OKEMENT / "index.html").read_text()
    panel = page[page.index('class="panel green habitat"'):]
    cells = [re.findall(r"<td[^>]*>([^<]*)</td>", row) for row in re.findall(r"<tr>(.*?)</tr>", panel[:panel.index("</section>")], re.S)]
    assert [row for row in cells if row] == w["dashboard"]["rows"]


def test_a_panel_or_waterbody_that_isnt_there(database):
    with database.connect() as conn:
        with pytest.raises(worked.NotFound):
            worked.work_out(conn, SCHEMA, "nope", WEST_OKEMENT)
        with pytest.raises(worked.NotFound):
            worked.work_out(conn, SCHEMA, HABITAT, "GB000000000000")  # not in a location


def test_each_panels_tables_are_diagram_yamls(tmp_path):
    (view,) = worked.model(SCHEMA, screenshots_file=tmp_path / "none.json")
    assert view["tables"] == ["habitat_land_use", "rating_bands"]  # the first is the row it's beside
    assert view["path"] == f"land-use/{worked.WATERBODY}/" and view["worked_url"] == f"/admin/worked/{HABITAT}"
    assert view["screenshot"] is None  # none taken
    shots = tmp_path / "screenshots.json"
    shots.write_text(json.dumps({"taken": "2026-12-18", "shots": [{"id": HABITAT, "file": "missing.webp"}]}))
    assert worked.model(SCHEMA, screenshots_file=shots)[0]["screenshot"] is None  # listed, but not there

    diagram = tmp_path / "diagram.yaml"
    diagram.write_text("dashboard: {Land Use Data: {Risk Levels: livestock}}\n")
    with pytest.raises(ValueError, match="Habitat and Land Usage, which diagram.yaml's `dashboard` list doesn't have"):
        worked.model(SCHEMA, diagram_file=diagram)


def test_the_screenshots_are_on_the_admin_page(app, client):  # noqa: F811 (fixtures)
    model = json.loads(re.search(r'<script id="model" type="application/json">(.*?)</script>', client.get("/admin").text, re.S).group(1))
    (view,) = model["views"]
    assert view["id"] == HABITAT and view["formulas"]
    if view["screenshot"]:  # once take.mjs has been run
        response = client.get(view["screenshot"]["url"])
        assert (response.status_code, response.headers["content-type"]) == (200, "image/webp")
        assert TestClient(app).get(view["screenshot"]["url"], follow_redirects=False).headers["location"] == "/admin/login"
    # Only the screenshots, not the folder's other files.
    for name in ["take.mjs", "screenshots.json", "README.md", "..%2Fdiagram.yaml"]:
        assert client.get(f"/admin/screenshots/{name}").status_code == 404
    # The test catchments aren't the screenshot's waterbody.
    assert client.get(f"/admin/worked/{HABITAT}").status_code == 404
    assert client.get("/admin/worked/nope").status_code == 404
