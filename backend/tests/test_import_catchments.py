"""The catchments importer.

Uses real EA downloads saved in tests/fixtures/ea (EA data, Open Government
Licence), so the tests don't depend on the EA's servers being up.
"""

import http.client
import io
import json
import zipfile
from pathlib import Path

import pytest
import sqlalchemy as sa

from catalyst.db import load_schema
from catalyst.db.sync import apply_changes
from catalyst.importers.api import catchments
from catalyst.importers.api.catchments import ImportProblem
from catalyst.importers.api.ea_api import EAError

FIXTURES = Path(__file__).parent / "fixtures" / "ea"
WEST_OKEMENT, EAST_OKEMONT = "GB108050008080", "GB108050008100"


class FakeEA:
    """Stands in for the EA, answering from the saved downloads.

    `answer_with` makes it answer for one catchment with another's files.
    """

    def __init__(self, answer_with: dict[str, str] | None = None):
        self.answer_with = answer_with or {}

    def waterbody_shapefile(self, waterbody_id):
        path = FIXTURES / f"{self.answer_with.get(waterbody_id, waterbody_id)}.zip"
        if not path.exists():
            raise EAError("the EA returned error 500, after 3 tries")
        return path.read_bytes()

    def waterbody_page(self, waterbody_id):
        return (FIXTURES / f"{self.answer_with.get(waterbody_id, waterbody_id)}.html").read_text()

    def management_catchment(self, management_catchment_id):
        # The North Devon list, cut down to the two test catchments and one lake
        return json.loads((FIXTURES / f"management-catchment-{management_catchment_id}.geojson").read_text())

    def management_catchment_file(self, management_catchment_id, name):
        # The North Devon files, cut down to the two test catchments and Langham Lake
        return (FIXTURES / f"management-catchment-{management_catchment_id}-{name}").read_bytes()


def test_reads_details_and_shapes_from_the_shapefile():
    details, boundary, river_line = catchments.read_shapefile(
        WEST_OKEMENT, (FIXTURES / f"{WEST_OKEMENT}.zip").read_bytes()
    )
    assert details == {
        "name": "West Okement",
        "waterbody_type": "River",
        "river_basin_district_id": 8,
        "river_basin_district": "South West",
        "management_catchment_id": 3062,
        "management_catchment": "North Devon",
        "operational_catchment_id": 3468,
        "operational_catchment": "Torridge",
        "hydromorphological_designation": "not designated artificial or heavily modified",
    }
    assert boundary["type"] == "Polygon"
    assert river_line["type"] == "MultiLineString"


def test_reads_length_and_connections_from_the_web_page():
    length, upstream, downstream = catchments.read_page(
        WEST_OKEMENT, (FIXTURES / f"{WEST_OKEMENT}.html").read_text()
    )
    assert length == 21.13
    assert upstream == []
    assert downstream == [("GB108050008110", "Middle River Okement")]


def test_a_changed_web_page_is_reported_rather_than_guessed():
    page = (FIXTURES / f"{WEST_OKEMENT}.html").read_text()
    with pytest.raises(ImportProblem, match="no 'Length'"):
        catchments.read_page(WEST_OKEMENT, page.replace(">Length<", ">River length<"))
    with pytest.raises(ImportProblem, match="no upstream/downstream"):
        catchments.read_page(WEST_OKEMENT, page.replace('id="upstream-water-bodies"', 'id="upstream"'))


def test_downloads_for_the_wrong_catchment_are_rejected():
    found, problems = catchments.fetch([EAST_OKEMONT], FakeEA(answer_with={EAST_OKEMONT: WEST_OKEMENT}))
    assert found == []
    assert "is for GB108050008080, not GB108050008100" in problems[0]


def test_every_problem_is_reported_together():
    found, problems = catchments.fetch([WEST_OKEMENT, "GB999999999999", EAST_OKEMONT], FakeEA())
    assert [c.id for c in found] == [WEST_OKEMENT, EAST_OKEMONT]
    assert problems == ["GB999999999999: the EA returned error 500, after 3 tries"]


@pytest.mark.parametrize("content, expected", [
    ('{"catchments": ["GB108050008080"]}', (["GB108050008080"], [])),
    ('{"description": "Test", "catchments": ["GB108050008080"]}', (["GB108050008080"], [])),
    ('{"management_catchments": [3062]}', ([], [3062])),
    ('{"management_catchments": [3062], "catchments": ["GB108050008080"]}', (["GB108050008080"], [3062])),
])
def test_the_catchment_list_can_name_catchments_and_management_catchments(tmp_path, content, expected):
    path = tmp_path / "catchments.json"
    path.write_text(content)
    listed = catchments.read_catchment_list(path)
    assert (listed.ids, listed.management_catchments) == expected


@pytest.mark.parametrize("content, message", [
    ('{"catchment": ["GB108050008080"]}', "should look like"),
    ('{"catchments": []}', "should look like"),
    ('{"management_catchments": 3062}', "should look like"),
    ('{"catchments": ["West Okement"]}', "aren't catchment IDs: West Okement"),
    ('{"management_catchments": ["North Devon"]}', "aren't management catchment IDs .*: North Devon"),
    ('{"catchments": ["GB108050008080", "GB108050008080"]}', "more than once: GB108050008080"),
    ('{"catchments": ["GB108050008080",]}', "not valid JSON"),
])
def test_the_catchment_list_is_checked(tmp_path, content, message):
    path = tmp_path / "catchments.json"
    path.write_text(content)
    with pytest.raises(ImportProblem, match=message):
        catchments.read_catchment_list(path)


def test_a_management_catchment_means_its_rivers():
    assert catchments.rivers_in(3062, FakeEA()) == [
        (EAST_OKEMONT, "East Okemont River"),  # listed once, though the EA has its outline and its river line
        (WEST_OKEMENT, "West Okement"),
    ]  # and not the lake


def test_import_fills_the_tables_and_can_be_repeated(engine):
    schema = load_schema()
    apply_changes(engine, schema)
    found, problems = catchments.fetch([WEST_OKEMENT, EAST_OKEMONT], FakeEA())
    assert problems == []

    for _ in range(2):  # importing again updates rather than duplicating
        with engine.begin() as conn:
            catchments.save(conn, schema, found)

    table = schema.metadata.tables["catchments"]
    with engine.connect() as conn:
        rows = conn.execute(sa.select(
            table.c.id, table.c.name, sa.cast(sa.func.round(sa.cast(catchments.area_ha(table.c.boundary), sa.Numeric), 2), sa.Float),
            table.c.river_length_km, sa.func.ST_SRID(table.c.boundary), sa.func.GeometryType(table.c.boundary),
            sa.func.ST_IsValid(table.c.boundary), table.c.upstream_ids, table.c.downstream_ids, table.c.neighbour_names,
        ).order_by(table.c.id)).all()
    downstream = {"GB108050008110": "Middle River Okement"}
    assert [tuple(r) for r in rows] == [
        (WEST_OKEMENT, "West Okement", 3174.75, 21.13, 4326, "MULTIPOLYGON", True, [], ["GB108050008110"], downstream),
        (EAST_OKEMONT, "East Okemont River", 2061.61, 10.232, 4326, "MULTIPOLYGON", True, [], ["GB108050008110"], downstream),
    ]  # its area is worked out from its boundary when it's needed, and matches the EA's


def test_downloads_are_kept_as_they_were(tmp_path):
    found, _ = catchments.fetch([WEST_OKEMENT], FakeEA())
    run_dir = catchments.save_raw_files(found, tmp_path)
    kept = run_dir / WEST_OKEMENT / "shapefile.zip"
    assert kept.read_bytes() == (FIXTURES / f"{WEST_OKEMENT}.zip").read_bytes()


class _Response:
    """A download that stops part-way the first time, then arrives whole."""
    def __init__(self, data):
        self.data = data

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def read(self):
        if isinstance(self.data, BaseException):
            raise self.data
        return self.data


@pytest.mark.parametrize("dropped", [ConnectionResetError(104, "Connection reset by peer"), http.client.IncompleteRead(b"PK")])
def test_a_download_that_stops_part_way_is_tried_again(monkeypatch, dropped):
    from catalyst.importers.api import ea_api
    whole = io.BytesIO()
    with zipfile.ZipFile(whole, "w") as files:
        files.writestr("x.txt", "x")
    answers = [dropped, whole.getvalue()]
    monkeypatch.setattr(ea_api.urllib.request, "urlopen", lambda request, timeout: _Response(answers.pop(0)))
    assert ea_api.EAClient(pause=0).storm_overflows(2025) == whole.getvalue()

    answers = [dropped, dropped]
    with pytest.raises(EAError, match="the download from the EA stopped part-way .*after 2 tries"):
        ea_api.EAClient(pause=0, retries=2).storm_overflows(2025)
