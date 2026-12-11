"""The admin page: logging in, each table's download, the uploads from before the workbooks, and publishing.

The page itself (the diagram of every table) is tested in test_diagram.py, and the workbooks' uploads in
test_workbook_upload.py.
"""

import io
import json
import re

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from catalyst.admin import passwords
from catalyst.admin.app import create_app
from catalyst.admin.settings import Settings, SettingsError
from catalyst.db import load_schema
from catalyst.db.sync import apply_changes

from .test_excel import EAST, WEST, add_catchments

PASSWORD = "a long test password"
MODEL_TAG = re.compile(r'<script id="model" type="application/json">(.*?)</script>', re.S)


@pytest.fixture
def app(engine, tmp_path):
    apply_changes(engine, load_schema())
    add_catchments(engine, WEST, EAST)
    app = create_app(Settings(
        database_url=engine.url.render_as_string(hide_password=False),
        users={"tom": passwords.hash_password(PASSWORD)},
        secret_key="test secret",
        published_dir=tmp_path / "published",
    ))
    yield app
    app.state.engine.dispose()


@pytest.fixture
def client(app):
    """Logged in as tom."""
    client = TestClient(app)
    assert client.post("/admin/login", data={"name": "Tom", "password": PASSWORD}).url.path == "/admin"
    return client


def approve(client, upload_id):
    page = client.get(f"/admin/uploads/{upload_id}").text
    check = re.search(r'name="check" value="(\w+)"', page).group(1)
    return client.post(f"/admin/uploads/{upload_id}/approve", data={"check": check})


def approve_anyway(client, upload_id):
    return client.post(f"/admin/uploads/{upload_id}/approve", data={"check": "anything"})


def page_model(page: str) -> dict:
    """What the admin page's diagram is drawn from."""
    return json.loads(MODEL_TAG.search(page).group(1))


def uploads_table(app) -> list[tuple]:
    with app.state.engine.connect() as conn:
        return [tuple(r) for r in conn.execute(sa.text(
            "SELECT id, uploaded_to, uploaded_by, status, rows_added, rows_changed, rows_removed FROM uploads ORDER BY id"
        ))]


# --- Logging in ----------------------------------------------------------------

def test_every_page_needs_a_login(app):
    client = TestClient(app)
    for path in ["/admin", "/admin/tables/datasets", "/admin/tables/catchments/download", "/admin/uploads/1",
                 "/admin/workbooks/catchment_data/download", "/admin/screenshots", "/admin/screenshots/1-river-status.webp"]:
        response = client.get(path, follow_redirects=False)
        assert (response.status_code, response.headers["location"]) == (303, "/admin/login")
    for path in ["/admin/workbooks/catchment_data/upload", "/admin/uploads/1/approve", "/admin/publish"]:
        assert client.post(path, follow_redirects=False).headers["location"] == "/admin/login"


def test_a_wrong_password_is_refused(app):
    client = TestClient(app)
    for name, password in [("tom", "wrong"), ("nobody", PASSWORD)]:
        response = client.post("/admin/login", data={"name": name, "password": password})
        assert response.status_code == 401
        assert "That name and password don&#39;t match." in response.text
    assert client.get("/admin", follow_redirects=False).status_code == 303


def test_too_many_wrong_passwords_have_to_wait(app):
    clock = [1000.0]
    app.state.attempts = passwords.Attempts(clock=lambda: clock[0])
    client = TestClient(app)

    def log_in(name, password):
        return client.post("/admin/login", data={"name": name, "password": password}, follow_redirects=False)

    for _ in range(passwords.Attempts.MAX):
        assert log_in("tom", "wrong").status_code == 401
    response = log_in("tom", PASSWORD)  # even the right password, so a guesser can't tell
    assert response.status_code == 429
    assert "Too many wrong passwords. Try again in 15 minutes." in response.text
    assert log_in("alex", "wrong").status_code == 429  # from the same address

    clock[0] += 14 * 60 + 1
    assert "Try again in 1 minute." in log_in("tom", PASSWORD).text
    clock[0] += 60
    assert log_in("tom", PASSWORD).status_code == 303  # the first wrong one is 15 minutes old

    # A name being guessed at from many addresses has to wait too, and a right password clears it.
    attempts = passwords.Attempts(clock=lambda: clock[0])
    for n in range(passwords.Attempts.MAX):
        attempts.wrong("Tom ", f"10.0.0.{n}")
    assert attempts.wait_minutes("tom", "10.0.0.99") == 15
    assert attempts.wait_minutes("alex", "10.0.0.99") == 0
    attempts.right("tom", "10.0.0.99")
    assert attempts.wait_minutes("tom", "10.0.0.99") == 0


def test_logging_out(client):
    client.post("/admin/logout")
    assert client.get("/admin", follow_redirects=False).headers["location"] == "/admin/login"


def test_users_setting():
    users = passwords.parse_users(f" tom:{passwords.hash_password('one')} , Alex:{passwords.hash_password('two')}")
    assert list(users) == ["tom", "alex"]
    assert passwords.log_in(users, "ALEX ", "two") == "alex"
    assert passwords.log_in(users, "alex", "one") is None
    for bad, message in [
        ("", "doesn't list anyone"),
        ("tom:secret", "entry 1 should look like name:scrypt"),
        (f"tom:{users['tom']},tom:{users['tom']}", "lists tom more than once"),
    ]:
        with pytest.raises(ValueError, match=message):
            passwords.parse_users(bad)


def test_settings_must_be_set(monkeypatch):
    for name in ["DATABASE_URL", "ADMIN_USERS", "ADMIN_SECRET_KEY"]:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgresql://x")
    with pytest.raises(SettingsError, match="Not set: ADMIN_USERS, ADMIN_SECRET_KEY"):
        Settings.from_environment()


# --- Each table's download ---------------------------------------------------------

def test_every_table_can_be_downloaded(app, client):
    tables = {t["name"]: t for t in page_model(client.get("/admin").text)["tables"]}
    for name in app.state.schema.metadata.tables:
        if name in tables:  # (Uploads and Publishes aren't on the page, but can be downloaded too)
            assert tables[name]["download"]["url"] == f"/admin/tables/{name}/download"
        response = client.get(f"/admin/tables/{name}/download")
        assert response.status_code == 200, name
        assert response.headers["content-disposition"].startswith(f'attachment; filename="{name}_')
    assert tables["catchments"]["download"]["left_out"] == ["boundary", "river_line"]  # map shapes
    assert tables["catchments"]["download"]["left_out_why"] == "map shapes"
    uploads_sheet = load_workbook(io.BytesIO(client.get("/admin/tables/uploads/download").content)).active
    assert "file" not in [c.value for c in uploads_sheet[1]]  # the files themselves: each from its upload
    assert tables["ea_scores"]["download"]["left_out"] == [] and tables["ea_scores"]["download"]["left_out_why"] is None

    sheet = load_workbook(io.BytesIO(client.get("/admin/tables/catchments/download").content)).active
    assert [c.value for c in sheet["A"]] == ["id", "GB108050008080", "GB108050008100"]
    assert client.get("/admin/tables/nope/download").status_code == 404


def test_old_addresses_go_to_the_admin_page(client):
    response = client.get("/admin/tables/intervention_waterbodies", follow_redirects=False)
    assert response.headers["location"] == "/admin#intervention_waterbodies"  # with its details open
    assert client.get("/admin/tables/nope", follow_redirects=False).status_code == 404
    assert client.get("/admin/data-map", follow_redirects=False).headers["location"] == "/admin"


# --- Uploads from before the workbooks --------------------------------------------------

def add_upload(app, uploaded_to: str, status: str = "approved", changes: dict | None = None,
               file_name: str = "plans.xlsx") -> int:
    """An upload as they were before the workbooks (3 December 2026): to one table, or of a source file (its changes
    say which tables it filled). Or an approved workbook's, for the Publish box."""
    uploads = app.state.schema.metadata.tables["uploads"]
    with app.state.engine.begin() as conn:
        return conn.execute(uploads.insert().values(
            uploaded_to=uploaded_to, file_name=file_name, file=b"the file", uploaded_by="tom", status=status,
            rows_in_file=2, rows_added=2, rows_changed=0, rows_removed=0, changes=changes,
            approved_at=sa.func.clock_timestamp() if status == "approved" else None,
        ).returning(uploads.c.id)).scalar_one()


def test_an_upload_from_before_the_workbooks_can_be_looked_back_at(app, client):
    table = add_upload(app, "intervention_waterbodies", file_name="October plans.xlsx")
    page = client.get(f"/admin/uploads/{table}").text
    assert "<h1>Upload 1</h1>" in page and '<a href="/admin">← Your data</a>' in page
    assert "uploaded to Intervention Waterbodies on its own, before the workbooks, by tom" in page
    assert "It filled" not in page  # just the table it was uploaded to
    assert "2 added, 0 changed, 0 deleted." in " ".join(page.split())
    file = client.get(f"/admin/uploads/{table}/file")
    assert (file.content, file.headers["content-disposition"]) == (b"the file", "attachment; filename*=utf-8''October%20plans.xlsx")

    source = add_upload(app, "apha_livestock", changes={"livestock": [10, 0, 0], "livestock_pressure": [2, 0, 0]},
                        file_name="APHA Livestock Data Feb 2026.xlsx")
    page = client.get(f"/admin/uploads/{source}").text
    assert "uploaded to APHA livestock data on its own, before the workbooks," in page
    assert "It filled Livestock and Livestock Pressure." in page
    # Only a workbook's upload can be put back.
    assert client.get(f"/admin/uploads/{source}/put-back").status_code == 404
    # One to a table that's since gone (e.g. Farms, before 19 November 2026) isn't shown.
    assert client.get(f"/admin/uploads/{add_upload(app, 'farms')}").status_code == 404


def test_an_upload_from_before_the_workbooks_cant_be_approved_now(app, client):
    waiting = add_upload(app, "intervention_waterbodies", status="preview")
    page = client.get(f"/admin/uploads/{waiting}").text
    assert "<h1>Check the changes</h1>" in page and "It was uploaded on its own, before the workbooks:" in page
    assert "Only a workbook can be approved now, so cancel this one." in page
    assert 'name="check"' not in page and "Cancel this upload" in page
    assert "Only a workbook can be approved now" in approve_anyway(client, waiting).text
    assert uploads_table(app)[0][3] == "preview"

    page = client.post(f"/admin/uploads/{waiting}/cancel")
    assert page.history[-1].headers["location"] == "/admin"
    assert "Cancelled plans.xlsx. Nothing has been changed." in page.text
    assert "already been cancelled" in approve_anyway(client, waiting).text
    assert uploads_table(app)[0][3] == "cancelled"


def test_the_old_uploads_and_their_examples_are_gone(app, client):
    files = {"file": ("plans.xlsx", b"x")}
    for path in ["/admin/tables/datasets/upload", "/admin/inputs/apha_livestock/upload"]:
        assert client.post(path, files=files).status_code == 404
    assert client.get("/admin/tables/livestock_pressure/example").status_code == 404
    assert uploads_table(app) == []
    tables = page_model(client.get("/admin").text)["tables"]
    assert not [t["name"] for t in tables if {"update", "input", "transform", "transformation"} & set(t)]


# --- Publishing ------------------------------------------------------------------

def publish_box(page: str) -> str:
    """The Publish box at the top of the admin page, as plain text."""
    box = re.search(r'<section class="publish[^"]*".*?</section>', page, re.S).group(0)
    return " ".join(re.sub(r"<[^>]+>", " ", box).split())


def add_location(app):
    with app.state.engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO locations (name, catchment_ids) VALUES ('North Devon', :ids)"), {"ids": [WEST, EAST]})


def published_by(app) -> list:
    with app.state.engine.connect() as conn:
        return list(conn.scalars(sa.text("SELECT published_by FROM publishes ORDER BY id")))


def test_publishing_puts_what_is_approved_on_the_dashboard(app, client, tmp_path):
    add_location(app)
    box = publish_box(client.get("/admin").text)
    assert "Approved uploads go on it when you publish. No publish recorded yet." in box

    page = client.post("/admin/publish")
    assert page.history[-1].headers["location"] == "/admin"
    assert "Published North Devon. The public dashboard now shows everything approved so far." in page.text
    assert (tmp_path / "published" / "north-devon" / "index.html").is_file()
    assert published_by(app) == ["tom"]
    assert re.fullmatch(r"Public dashboard Everything approved is on it\. Last published \d+ \w+ \d{4}, \d\d:\d\d, by tom\. Publish",
                        publish_box(page.text))
    assert '<section class="publish"' in page.text  # not marked as waiting

    # An approved upload is in the box, until the next publish (approving one: test_workbook_upload.py).
    add_upload(app, "catchment_data")
    add_upload(app, "catchment_data")
    page = client.get("/admin").text
    assert "2 uploads approved since the last publish, so not on it yet: the Catchment data workbook." in publish_box(page)
    assert '<section class="publish is-waiting"' in page
    add_upload(app, "ea_facts")
    assert ("so not on it yet: the Catchment data workbook and the EA classification facts workbook."
            in publish_box(client.get("/admin").text))

    client.post("/admin/publish")
    assert "Everything approved is on it." in publish_box(client.get("/admin").text)
    assert published_by(app) == ["tom", "tom"]


def test_the_publish_commands_publishes_are_shown_too(app, client):
    with app.state.engine.begin() as conn:
        conn.execute(sa.text("INSERT INTO publishes (published_by) VALUES (NULL)"))
    assert ", with the publish command." in publish_box(client.get("/admin").text)


def test_a_problem_publishing_is_shown_and_nothing_changes(app, client, tmp_path):
    page = client.post("/admin/publish")  # no locations yet
    assert "Nothing has been published. There are no locations to publish yet." in page.text
    assert published_by(app) == []
    assert not (tmp_path / "published").exists()

    add_location(app)
    app.state.settings.published_dir = tmp_path / "scores.xlsx"  # a file, not a folder
    app.state.settings.published_dir.write_text("")
    page = client.post("/admin/publish")
    assert "The dashboard&#39;s pages couldn&#39;t all be written" in page.text
    assert published_by(app) == []


# --- Input for AI ------------------------------------------------------------------

# Hole Water flows into Bray (Mole to Hole Water), as do Nadrid Water and Ash Brook (not imported). Bray flows into
# Mole (Taw to Bray), then the Taw, then the estuary (not imported).
BRAY, HOLE, NADRID, ASH, MOLE, TAW, ESTUARY = (
    "GB108050019910", "GB108050019930", "GB108050013950", "GB108050099999", "GB108050014380", "GB108050014220",
    "GB540805015500",
)


def add_river(app):
    rows = [
        (BRAY, "Bray (Mole to Hole Water)", [NADRID, HOLE, ASH], [MOLE]),
        (HOLE, "Hole Water", [], [BRAY]),
        (NADRID, "Nadrid Water", [], [BRAY]),
        (MOLE, "Mole (Taw to Bray)", [BRAY], [TAW]),
        (TAW, "Taw (River Mole to Estuary)", [MOLE], [ESTUARY]),
    ]
    with app.state.engine.begin() as conn:
        for catchment_id, name, up, down in rows:
            conn.execute(sa.text(
                "INSERT INTO catchments (id, name, waterbody_type, upstream_ids, downstream_ids, area_ha)"
                " VALUES (:id, :name, 'River', :up, :down, 4212.6)"
            ), {"id": catchment_id, "name": name, "up": up, "down": down})
        location = conn.scalar(sa.text("INSERT INTO locations (name, catchment_ids) VALUES ('North Devon', :ids) RETURNING id"),
                               {"ids": [r[0] for r in rows]})
        for catchment_id, why in ((BRAY, "Bray fails on **phosphate**.\n### Not a section of the file"), (HOLE, "Hole Water's own text")):
            conn.execute(sa.text(
                "INSERT INTO river_status_text (catchment_id, why_failing, hypothesis_confidence) VALUES (:id, :why, 'High')"
            ), {"id": catchment_id, "why": why})
        conn.execute(sa.text(
            "INSERT INTO ea_classifications (catchment_id, item, year, cycle, level, status, certainty) VALUES"
            " (:id, 'Ecological', 2019, 2, 'Ecological, chemical or quantitative status', 'Good', 'Uncertain'),"
            " (:id, 'Ecological', 2019, 3, 'Ecological, chemical or quantitative status', 'Moderate', 'Very Certain'),"
            " (:id, 'Phosphate', 2019, 3, 'Element', 'Poor', 'Quite Certain'),"
            " (:id, 'Fish', 2013, 2, 'Element', 'High', 'No Information')"
        ), {"id": BRAY})
        conn.execute(sa.text("INSERT INTO waterbody_figures (catchment_id, ranking) VALUES (:id, 68)"), {"id": BRAY})
        conn.execute(sa.text("INSERT INTO postcodes (postcode, catchment_id) VALUES ('EX36 3AA', :id)"), {"id": BRAY})
        conn.execute(sa.text(
            "INSERT INTO storm_overflows (catchment_id, year, site_name, latitude, spill_hours) VALUES"
            " (:id, 2025, 'BRAY STW', 50.987654, 12.3456)"
        ), {"id": HOLE})
        conn.execute(sa.text(
            "INSERT INTO intervention_types (location_id, number, name, summary_group) VALUES (:loc, 3, 'Farm advice', 'Priority')"
        ), {"loc": location})
        conn.execute(sa.text(
            "INSERT INTO intervention_waterbodies (catchment_id, intervention, group_number, size) VALUES (:id, 3, 1, 'c.6 farms | more')"
        ), {"id": BRAY})


def ai_input(client, catchment_id) -> str:
    response = client.get("/admin/ai-input", params={"catchment": catchment_id})
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/plain; charset=utf-8"
    return response.text


def section(text: str, heading: str) -> str:
    """The part of the file under a ## heading, up to the next one."""
    return text.split(f"\n## {heading}", 1)[1].split("\n## ", 1)[0]


def test_input_for_ai_has_the_waterbody_and_its_neighbours(app, client):
    add_river(app)
    response = client.get("/admin/ai-input", params={"catchment": BRAY})
    assert re.fullmatch(r"attachment; filename\*=utf-8''AI%20input%20-%20Bray%20%28Mole%20to%20Hole%20Water%29%20-%20\d{4}-\d\d-\d\d\.txt",
                        response.headers["content-disposition"])
    text = ai_input(client, BRAY)
    assert text.startswith("# Input for AI: Bray (Mole to Hole Water)\n")
    assert "one waterbody in North Devon: **Bray (Mole to Hole Water)** (the Environment Agency's ID GB108050019910)" in text
    assert "3 waterbodies that flow straight into it (upstream) and 1 waterbody it flows straight into (downstream)" in text

    # The waterbodies: the chosen one, upstream by name (one not imported), downstream, then further downstream by name.
    assert section(text, "The waterbodies in this file").split("\n\n")[1].splitlines()[2:] == [
        f"| Bray (Mole to Hole Water) | {BRAY} | The waterbody the text is for |",
        f"| {ASH} | {ASH} | Upstream: flows straight into Bray (Mole to Hole Water). It isn't in Catchment Catalyst, so there's no data for it here |",
        f"| Hole Water | {HOLE} | Upstream: flows straight into Bray (Mole to Hole Water) |",
        f"| Nadrid Water | {NADRID} | Upstream: flows straight into Bray (Mole to Hole Water) |",
        f"| Mole (Taw to Bray) | {MOLE} | Downstream: Bray (Mole to Hole Water) flows straight into it |",
    ]
    assert (f"After Mole (Taw to Bray), the river goes on to (names only, not in this file): "
            f"Taw (River Mole to Estuary) → {ESTUARY} (not in Catchment Catalyst).") in text
    assert [line for line in text.splitlines() if line.startswith("## ")] == [
        "## About this file", "## The waterbodies in this file", "## What the text is for", "## What the tables hold",
        "## 1. Bray (Mole to Hole Water): the waterbody the text is for",
        f"## 2. {ASH}: upstream, flows straight into Bray (Mole to Hole Water)",
        "## 3. Hole Water: upstream, flows straight into Bray (Mole to Hole Water)",
        "## 4. Nadrid Water: upstream, flows straight into Bray (Mole to Hole Water)",
        "## 5. Mole (Taw to Bray): downstream, Bray (Mole to Hole Water) flows straight into it",
    ]

    # Its current text, fenced so its marks are its own; not the neighbours'.
    assert "```text\nBray fails on **phosphate**.\n### Not a section of the file\n```" in section(text, "What the text is for")
    assert "**Intervention hypothesis (confidence: High)**\n\n```text\n(empty)\n```" in text
    assert "Hole Water's own text" not in text
    assert "### River Status Text" not in text and "### Postcodes" not in text and "EX36" not in text

    chosen = section(text, "1. Bray")
    assert "- Ecological status: Moderate (2019)\n- Failing elements (2019): Phosphate\n" in chosen
    assert "- Ranking: 68 of 5 rivers" in chosen
    assert "- Area (ha): 4212.6" in chosen
    # EA Classifications as a grid: the latest cycle's status each year, broadest level first.
    assert (
        "| Item | Level | 2013 | 2019 | Certainty (latest) |\n|---|---|---|---|---|\n"
        "| Ecological | Ecological, chemical or quantitative status |  | Moderate | Very Certain |\n"
        "| Fish | Element | High |  | No Information |\n"
        "| Phosphate | Element |  | Poor | Quite Certain |"
    ) in chosen
    # An intervention has its type's name; a | in a cell can't split it.
    assert "| 3 (Farm advice) | 1 |  | c.6 farms \\| more |" in chosen
    assert "### Storm Overflows\n\nNone." in chosen

    # A neighbour's rows: coordinates left out, numbers rounded.
    hole = section(text, "3. Hole Water")
    assert "| Year | Company | Site name |" in hole and "| 2025 |  | BRAY STW |" in hole and "12.35 |" in hole
    assert "Latitude" not in text and "50.98" not in text
    assert section(text, f"2. {ASH}").strip().endswith(f"{ASH} isn't in Catchment Catalyst, so there's no data for it here.")


def test_input_for_ai_is_chosen_at_the_bottom_of_the_admin_page(app, client):
    add_river(app)
    page = client.get("/admin").text
    box = page.split('<section class="ai-input"', 1)[1].split("</section>", 1)[0]
    assert '<form method="get" action="/admin/ai-input">' in box
    assert (f'<option value="{BRAY}" data-includes="Upstream: {ASH} (no data), Hole Water, Nadrid Water. '
            f'Downstream: Mole (Taw to Bray).">Bray (Mole to Hole Water)</option>') in box
    assert f'<option value="{HOLE}" data-includes="Upstream: none. Downstream: Bray (Mole to Hole Water).">Hole Water</option>' in box


def test_input_for_ai_needs_a_waterbody_that_exists(app, client):
    assert client.get("/admin/ai-input").status_code == 400
    assert client.get("/admin/ai-input", params={"catchment": "GB000"}).status_code == 404
    assert TestClient(app).get(f"/admin/ai-input?catchment={WEST}", follow_redirects=False).headers["location"] == "/admin/login"
    # A waterbody that's in no location, with no neighbours or data.
    text = ai_input(client, WEST)
    assert "one waterbody: **GB108050008080**" in text and "There's no text for it yet." in text
    assert "no waterbodies that flow straight into it (upstream) and no waterbodies it flows straight into" in text
    assert "- Ecological status: none\n- Failing elements: no classification from the EA" in text
    assert "the river goes on to" not in text
