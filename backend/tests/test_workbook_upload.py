"""Uploading the Catchment data workbook on the admin page: its checks, preview and approval
(ONE-WORKBOOK-PLAN.md, step 4); and downloading it (step 5).

The database is filled the old way (workbook_first.fill), and fixtures/workbook/first.xlsx is the first workbook
made from the same files and saved in Excel: so uploading it changes no table. fixtures/workbook/downloaded.xlsx
is that, approved, downloaded again and saved in Excel.
"""

import io
import re
import threading
import zipfile

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from catalyst.admin import passwords
from catalyst.admin.app import create_app
from catalyst.admin.settings import Settings
from catalyst.importers.workbook import download as download_module
from catalyst.importers.workbook import xlsx
from catalyst.importers.workbook.write import DOWNLOADED_AS_OF, MADE_FROM_UPLOAD, WORKED_OUT_AS_OF
from catalyst.publish import run as publish_run

from . import workbook_first
from .test_admin import PASSWORD, approve, approve_anyway, page_model, publish_box, uploads_table
from .test_workbook import FIXTURES
from .workbook_first import ABBEY, BADGWORTHY

FIRST = (FIXTURES / "first.xlsx").read_bytes()
DOWNLOADED = (FIXTURES / "downloaded.xlsx").read_bytes()
NAME = "Catchment data.xlsx"
FILLED_THE_OLD_WAY = 6  # the uploads workbook_first.fill records, one per source file


@pytest.fixture
def app(engine, tmp_path):
    workbook_first.fill(engine)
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
    client = TestClient(app)
    assert client.post("/admin/login", data={"name": "Tom", "password": PASSWORD}).url.path == "/admin"
    return client


def upload(client, data, name=NAME):
    return client.post("/admin/workbooks/catchment_data/upload", files={"file": (name, data)}, follow_redirects=False)


def tables_now(app) -> dict[str, list[tuple]]:
    """Every table the workbook fills, as it is now."""
    from catalyst.importers.workbook.layout import CATCHMENT_DATA_BOOK

    with app.state.engine.connect() as conn:
        return {t: sorted(map(tuple, conn.execute(sa.text(f"SELECT * FROM {t}"))), key=repr)
                for t in CATCHMENT_DATA_BOOK.tables(workbook_first.SCHEMA)}


def edited(data: bytes, part: str, old: str, new: str) -> bytes:
    """The workbook with one piece of text in one of its files (e.g. a formula, in a sheet's XML) replaced."""
    out = io.BytesIO()
    with zipfile.ZipFile(io.BytesIO(data)) as source, zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            content = source.read(item.filename)
            if item.filename == part:
                text = content.decode("utf-8")
                assert text.count(old) == 1, (part, old)
                content = text.replace(old, new).encode("utf-8")
            target.writestr(item, content)
    return out.getvalue()


def as_master(data: bytes, upload_id: int) -> bytes:
    """The workbook as if it had been downloaded after upload `upload_id` was approved (and saved in Excel)."""
    return xlsx.refill(data, cells={MADE_FROM_UPLOAD: upload_id})


def typed_change(data: bytes, why_failing: str) -> bytes:
    """The workbook with a change typed into 11 River Status Text: Abbey River's why_failing."""
    book = xlsx.read(data)
    rows = book.values(book.table("RiverStatusText").sheet)
    columns, row = rows[0], list(rows[1])
    row[columns.index("why_failing")] = why_failing
    return xlsx.refill(data, tables={"RiverStatusText": (columns, [row])})


def why_failing(app) -> str:
    """Abbey River's row in 11 River Status Text: what it says in why_failing."""
    with app.state.engine.connect() as conn:
        return conn.scalar(sa.text("SELECT why_failing FROM river_status_text WHERE catchment_id = :id"), {"id": ABBEY})


def check_value(client, upload_id: int) -> str:
    """The preview's check: what it showed, so the approval can tell if the tables have changed since."""
    return re.search(r'name="check" value="(\w+)"', client.get(f"/admin/uploads/{upload_id}").text).group(1)


def box(page: str, name: str = "catchment_data") -> str:
    """A workbook's box on the admin page."""
    return re.search(rf'<section class="book" id="workbook-{name}".*?</section>', page, re.S).group(0)


def test_the_first_workbook_changes_nothing_and_approving_makes_it_the_master(app, client):
    before = tables_now(app)
    response = upload(client, FIRST)
    upload_id = FILLED_THE_OLD_WAY + 1
    assert response.headers["location"] == f"/admin/uploads/{upload_id}"
    page = client.get(f"/admin/uploads/{upload_id}").text
    assert "It doesn't change any table. Approving it makes it the Catchment data workbook that's downloaded." in page
    assert "<td>14 Livestock</td>" in page  # each sheet, with its counts
    assert re.search(r"<td>APHA livestock</td>\s*<td class=\"num\">3</td>\s*<td class=\"num\">2</td>", page)  # one not ours
    assert "This is the first Catchment data workbook uploaded" in page
    assert ">Approve</button>" in page

    response = approve(client, upload_id)
    assert response.url.fragment == "workbook-catchment_data"
    assert f"Done. {NAME} is now the Catchment data workbook that&#39;s downloaded" in response.text
    assert "0 rows added, 0 changed, 0 deleted" in response.text
    assert "It will be on the public dashboard once you publish." in response.text
    assert uploads_table(app)[-1] == (upload_id, "catchment_data", "tom", "approved", 0, 0, 0)
    assert tables_now(app) == before


def test_a_change_typed_in_is_shown_then_approved(app, client):
    upload(client, FIRST)
    approve(client, FILLED_THE_OLD_WAY + 1)
    # Typed into 11 River Status Text in Excel: the master, downloaded, with a row changed.
    changed = typed_change(as_master(FIRST, FILLED_THE_OLD_WAY + 1), "Phosphate from the sewage works.")

    response = upload(client, changed)
    upload_id = FILLED_THE_OLD_WAY + 2
    page = client.get(response.headers["location"]).text
    assert '<a href="#sheet-river_status_text">11 River Status Text</a>' in page
    assert '<h2 class="part" id="sheet-river_status_text">11 River Status Text</h2>' in page
    assert "None. Every formula is as it is in the last approved workbook" in page
    assert "Approve and update the tables" in page
    response = approve(client, upload_id)
    assert "0 rows added, 1 changed, 0 deleted" in response.text
    assert why_failing(app) == "Phosphate from the sewage works."
    # The table's details say which upload last changed it.
    tables = {t["name"]: t for t in page_model(client.get("/admin").text)["tables"]}
    assert tables["river_status_text"]["changed_by"]["id"] == upload_id


def test_the_preview_shows_changed_formulas_and_headings(app, client):
    upload(client, FIRST)
    approve(client, FILLED_THE_OLD_WAY + 1)
    book = xlsx.read(FIRST)
    data = as_master(FIRST, FILLED_THE_OLD_WAY + 1)
    data = edited(data, book.sheets["APHA working"], '&gt;80, "High"', '&gt;90, "High"')
    data = edited(data, book.table("APHA").part, 'name="Catchment_x000a_SqKm"', 'name="Catchment_x000a_Area"')

    page = client.get(upload(client, data).headers["location"]).text
    assert "<td>APHA working</td><td>Beef rating</td>" in page
    assert '<code class="old">=IFS(B2#&gt;80, &#34;High&#34;' in page
    assert '<code class="new">=IFS(B2#&gt;90, &#34;High&#34;' in page
    assert '<div class="red">Catchment\nSqKm is now Catchment\nArea</div>' in page
    assert "A heading has changed." in page
    assert re.search(r"<td>APHA livestock</td>\s*<td class=\"num\">3 <span class=\"muted\">\(3\)</span>", page)


def test_a_workbook_not_worked_out_in_excel_is_refused(app, client):
    response = upload(client, workbook_first.make(app.state.engine))
    assert response.status_code == 422
    assert "hasn&#39;t been opened and saved in Excel since it was downloaded" in response.text
    assert uploads_table(app)[FILLED_THE_OLD_WAY:] == []


def test_a_workbook_downloaded_before_another_was_approved_is_refused(app, client):
    upload(client, FIRST)
    approve(client, FILLED_THE_OLD_WAY + 1)
    response = upload(client, FIRST, name="An older copy.xlsx")
    assert response.status_code == 422
    assert (f"Another Catchment data workbook has been approved since this one was downloaded: upload "
            f"{FILLED_THE_OLD_WAY + 1} ({NAME}, by tom") in response.text


def test_a_workbook_with_a_sheet_missing_is_refused(app, client):
    data = edited(FIRST, "xl/workbook.xml", 'name="11 River Status Text"', 'name="River Status Text"')
    response = upload(client, data)
    assert response.status_code == 422
    found = box(response.text)  # the problems are in the workbook's box on the admin page
    assert f"{NAME} can't be used" in found
    assert "The sheet 11 River Status Text is missing (or has been renamed)." in found
    assert "The sheet" not in box(response.text, "ea_facts")
    assert upload(client, b"not a workbook").status_code == 422
    assert "t be used" not in box(client.get("/admin").text)  # and only there, as nothing was kept


def test_out_of_date_downloaded_data_can_be_filled_in_again(app, client):
    with app.state.engine.begin() as conn:  # an import has changed a catchment since the workbook was downloaded
        conn.execute(sa.text("UPDATE catchments SET river_basin_district = 'South West' WHERE id = :id"), {"id": ABBEY})
    response = upload(client, FIRST)
    upload_id = FILLED_THE_OLD_WAY + 1
    assert response.headers["location"] == f"/admin/uploads/{upload_id}"
    assert uploads_table(app)[-1][3] == "out of date"
    page = client.get(f"/admin/uploads/{upload_id}").text
    assert "Catchments has changed since this workbook was downloaded" in page
    assert f'href="/admin/uploads/{upload_id}/refilled">Get this file with today\'s downloaded data' in page
    assert "can&#39;t be approved" in approve_anyway(client, upload_id).text
    found = box(client.get("/admin").text)  # the workbook's box says so too, while it's the last uploaded
    assert f"{NAME} needs today's downloaded data" in found
    assert f'href="/admin/uploads/{upload_id}/refilled">Get this file with today\'s downloaded data' in found

    refilled = client.get(f"/admin/uploads/{upload_id}/refilled")
    assert refilled.headers["content-disposition"] == "attachment; filename*=utf-8''Catchment%20data.xlsx"
    book = xlsx.read(refilled.content)
    catchments = book.values(book.table("Catchments").sheet)
    district = catchments[0].index("river_basin_district")
    assert [r[district] for r in catchments[1:] if r[0] == ABBEY] == ["South West"]
    with app.state.engine.connect() as conn:
        prints = download_module.fingerprints(conn, workbook_first.SCHEMA, ["catchments"])
    assert book.constant("downloaded_catchments") == prints["downloaded_catchments"]
    assert book.cell(DOWNLOADED_AS_OF).value != book.cell(WORKED_OUT_AS_OF).value  # so Excel must work it out
    assert book.cell(MADE_FROM_UPLOAD).value == xlsx.read(FIRST).cell(MADE_FROM_UPLOAD).value
    assert "hasn&#39;t been opened and saved in Excel" in upload(client, refilled.content).text


def test_deleting_rows_is_warned_about(app, client):
    with app.state.engine.begin() as conn:  # rows in the tables that aren't on the workbook's sheets
        conn.execute(sa.text("INSERT INTO river_status_text (catchment_id, why_failing) VALUES (:id, 'Not on the sheet')"),
                     {"id": BADGWORTHY})
        conn.execute(sa.text("INSERT INTO datasets (table_name, info_text) VALUES ('livestock', 'Nor this')"))
    page = client.get(upload(client, FIRST).headers["location"]).text
    assert "1 row will be deleted," in page  # from 11 River Status Text, whose other row is on its sheet
    assert "This deletes every row that's in Datasets now" in page  # 12 Datasets' sheet has none


def test_a_preview_that_is_out_of_date_is_not_approved(app, client):
    upload_id = FILLED_THE_OLD_WAY + 1
    upload(client, FIRST)
    check = check_value(client, upload_id)
    with app.state.engine.begin() as conn:  # someone else changes one of its tables meanwhile
        conn.execute(sa.text("UPDATE river_status_text SET why_failing = 'Changed meanwhile' WHERE catchment_id = :id"),
                     {"id": ABBEY})
    page = client.post(f"/admin/uploads/{upload_id}/approve", data={"check": check})
    assert page.url.path == f"/admin/uploads/{upload_id}"
    assert "The tables have changed since this preview was shown" in page.text
    assert why_failing(app) == "Changed meanwhile" and uploads_table(app)[-1][3] == "preview"

    assert "0 rows added, 1 changed, 0 deleted" in approve(client, upload_id).text  # with the up-to-date preview
    assert why_failing(app) != "Changed meanwhile"


def test_cancelling(app, client):
    upload_id = FILLED_THE_OLD_WAY + 1
    upload(client, FIRST)
    page = client.post(f"/admin/uploads/{upload_id}/cancel")
    assert page.history[-1].headers["location"] == "/admin#workbook-catchment_data"
    assert f"Cancelled {NAME}. Nothing has been changed." in page.text
    assert "Waiting to be checked" not in box(page.text)
    assert "already been cancelled" in approve_anyway(client, upload_id).text
    assert uploads_table(app)[-1][3] == "cancelled"


def test_an_approval_waits_for_a_publish_and_is_timed_after_it(app, client):
    upload_id = FILLED_THE_OLD_WAY + 1
    upload(client, typed_change(FIRST, "Phosphate from the sewage works."))
    check = check_value(client, upload_id)
    done = threading.Event()

    def approving():
        client.post(f"/admin/uploads/{upload_id}/approve", data={"check": check})
        done.set()

    with app.state.engine.connect() as publishing:  # a publish is reading the tables
        publishing.execute(sa.select(sa.func.pg_advisory_xact_lock(publish_run.LOCK)))
        publishing.execute(workbook_first.SCHEMA.metadata.tables["publishes"].insert()
                           .values(published_at=sa.func.clock_timestamp()))
        thread = threading.Thread(target=approving)
        thread.start()
        assert not done.wait(1)  # the approval waits for it
        assert why_failing(app) != "Phosphate from the sewage works."
        publishing.commit()
    assert done.wait(30)
    thread.join()
    assert why_failing(app) == "Phosphate from the sewage works."
    assert ("1 upload approved since the last publish, so not on it yet: the Catchment data workbook."
            in publish_box(client.get("/admin").text))


# --- Downloading -------------------------------------------------------------------------------------------

def download(client):
    return client.get("/admin/workbooks/catchment_data/download")


def test_the_download_is_the_master_with_todays_downloaded_data(app, client):
    upload(client, FIRST)
    approve(client, FILLED_THE_OLD_WAY + 1)
    with app.state.engine.begin() as conn:  # an import has changed a catchment since it was approved
        conn.execute(sa.text("UPDATE catchments SET river_basin_district = 'South West' WHERE id = :id"), {"id": ABBEY})
    response = download(client)
    assert response.headers["content-disposition"] == "attachment; filename*=utf-8''Catchment%20data.xlsx"
    book = xlsx.read(response.content)
    assert book.cell(MADE_FROM_UPLOAD).value == FILLED_THE_OLD_WAY + 1
    assert book.cell(DOWNLOADED_AS_OF).value > xlsx.read(FIRST).cell(DOWNLOADED_AS_OF).value
    catchments = book.values(book.table("Catchments").sheet)
    district = catchments[0].index("river_basin_district")
    assert [r[district] for r in catchments[1:] if r[0] == ABBEY] == ["South West"]
    with app.state.engine.connect() as conn:
        prints = download_module.fingerprints(conn, workbook_first.SCHEMA, ["catchments"])
    assert book.constant("downloaded_catchments") == prints["downloaded_catchments"]
    # Everything else is the master's: e.g. what was typed in, and the formulas.
    master = xlsx.read(FIRST)
    assert book.values("11 River Status Text") == master.values("11 River Status Text")
    assert book.table("APHA").formulas == master.table("APHA").formulas
    assert "hasn&#39;t been opened and saved in Excel" in upload(client, response.content).text


def test_a_download_saved_in_excel_uploads_with_no_changes(app, client):
    upload(client, FIRST)
    approve(client, FILLED_THE_OLD_WAY + 1)
    response = upload(client, DOWNLOADED)
    upload_id = FILLED_THE_OLD_WAY + 2
    assert response.headers["location"] == f"/admin/uploads/{upload_id}"
    page = client.get(response.headers["location"]).text
    assert "It doesn't change any table." in page
    assert f"None. Every formula is as it is in the last approved workbook (upload {FILLED_THE_OLD_WAY + 1})." in page
    assert re.search(r"<td>APHA livestock</td>\s*<td class=\"num\">3 <span class=\"muted\">\(3\)</span>", page)
    approve(client, upload_id)
    assert uploads_table(app)[-1][3] == "approved"
    # The one approved before it can't be uploaded now.
    assert "Another Catchment data workbook has been approved" in upload(client, DOWNLOADED).text


def test_before_any_workbook_is_approved_the_download_is_the_first(app, client):
    book = xlsx.read(download(client).content)
    assert book.cell(MADE_FROM_UPLOAD).value == "None yet: this is the first"
    assert book.cell(WORKED_OUT_AS_OF).value in ("", None)
    with app.state.engine.begin() as conn:  # e.g. on a server where Water UK's plans were never uploaded
        conn.execute(sa.text("DELETE FROM uploads WHERE uploaded_to = 'water_company_plans'"))
    response = download(client)
    assert response.status_code == 409
    assert "Water UK storm overflow plans was never uploaded here. Upload a Catchment data workbook instead." in response.text
    # Its box says so, rather than offering the download.
    found = box(client.get("/admin").text)
    assert "None approved yet." in found and '<span class="btn disabled" aria-disabled="true">Download</span>' in found
    assert "Water UK storm overflow plans never was. Upload a Catchment data workbook instead." in found


# --- The EA classification facts workbook ------------------------------------------------------------------

def test_the_ea_workbook_uploads_approves_and_downloads(app, client):
    workbook_first.fill_ea(app.state.engine)  # (upload 7)
    first = client.get("/admin/workbooks/ea_facts/download")  # none approved yet: the first, made from the facts
    assert first.headers["content-disposition"] == "attachment; filename*=utf-8''EA%20classification%20facts.xlsx"
    assert xlsx.read(first.content).cell(MADE_FROM_UPLOAD).value == "None yet: this is the first"

    response = client.post("/admin/workbooks/ea_facts/upload", files={"file": ("EA.xlsx", (FIXTURES / "ea.xlsx").read_bytes())},
                           follow_redirects=False)
    assert response.headers["location"] == "/admin/uploads/8"
    page = client.get("/admin/uploads/8").text
    assert '<a href="#sheet-ea_scores">8 EA Scores</a>' in page and "<td>9 EA Thresholds</td>" in page
    assert re.search(r"<td>EA classification facts</td>\s*<td class=\"num\">34</td>\s*<td class=\"num\">33</td>", page)
    assert "uploaded to the EA classification facts workbook" in page
    response = approve(client, 8)
    assert "is now the EA classification facts workbook that&#39;s downloaded" in response.text
    assert "0 rows added, 1 changed, 0 deleted" in response.text  # the value Excel rounds up (see test_workbook.py)
    assert xlsx.read(client.get("/admin/workbooks/ea_facts/download").content).cell(MADE_FROM_UPLOAD).value == 8
    # The Catchment data workbook is another: it has no master yet.
    assert xlsx.read(download(client).content).cell(MADE_FROM_UPLOAD).value == "None yet: this is the first"


# --- The workbooks' boxes on the admin page ----------------------------------------------------------------

def test_a_workbooks_box_says_whats_waiting_and_what_was_approved(app, client):
    found = box(client.get("/admin").text)
    assert "None approved yet." in found and 'href="/admin/workbooks/catchment_data/download">Download</a>' in found
    assert 'action="/admin/workbooks/catchment_data/upload"' in found
    assert '<li class="tab tab-blue">7 blue</li>' in found and '<li class="tab tab-grey">8 grey</li>' in found
    assert "Earlier versions" not in found

    first = FILLED_THE_OLD_WAY + 1
    upload(client, FIRST)
    found = box(client.get("/admin").text)
    assert "Waiting to be checked" in found and "It doesn't change any table." in found
    assert f'href="/admin/uploads/{first}">Check the changes' in found
    approve(client, first)
    found = box(client.get("/admin").text)
    assert f'Last approved: <a href="/admin/uploads/{first}"><strong>upload {first}</strong></a>, {NAME}, by tom' in found
    assert "Waiting to be checked" not in found
    assert "Earlier versions (1)" in found and "The one you download" in found and "Put it back" not in found

    upload(client, typed_change(as_master(FIRST, first), "Phosphate from the sewage works."), name="Changed.xlsx")
    found = box(client.get("/admin").text)
    assert "Changed.xlsx, uploaded by tom" in found and "It changes 11 River Status Text (1 row)." in found
    assert "Waiting" not in box(client.get("/admin").text, "ea_facts")  # each workbook's in its own box
    approve(client, first + 1)
    found = box(client.get("/admin").text)
    assert f"<strong>upload {first + 1}</strong></a>, Changed.xlsx" in found
    assert "Earlier versions (2)" in found
    assert re.search(rf'<td><a href="/admin/uploads/{first + 1}">{first + 1}</a></td>.*?<td>1 row</td>\s*'
                     r'<td><span class="muted">The one you download', found, re.S)
    assert re.search(rf'<td><a href="/admin/uploads/{first}">{first}</a></td>.*?<td>none</td>\s*'
                     rf'<td><a href="/admin/uploads/{first}/put-back">Put it back</a>', found, re.S)


def test_an_earlier_workbook_can_be_put_back(app, client):
    first = FILLED_THE_OLD_WAY + 1
    upload(client, FIRST)
    approve(client, first)
    upload(client, typed_change(as_master(FIRST, first), "Phosphate from the sewage works."))
    approve(client, first + 1)

    response = client.get(f"/admin/uploads/{first}/put-back")
    assert response.headers["content-disposition"] == "attachment; filename*=utf-8''Catchment%20data%20%28upload%207%29.xlsx"
    book = xlsx.read(response.content)
    assert book.cell(MADE_FROM_UPLOAD).value == first + 1  # so it isn't refused as superseded
    assert book.values("11 River Status Text") == xlsx.read(FIRST).values("11 River Status Text")  # as it was
    assert book.cell(DOWNLOADED_AS_OF).value != book.cell(WORKED_OUT_AS_OF).value  # so Excel must work it out
    assert "hasn&#39;t been opened and saved in Excel" in upload(client, response.content).text

    # Saved in Excel, its preview shows what going back changes.
    page = client.get(upload(client, as_master(FIRST, first + 1)).headers["location"]).text
    assert '<a href="#sheet-river_status_text">11 River Status Text</a>' in page
    assert "0 rows added, 1 changed, 0 deleted" in approve(client, first + 2).text
    assert why_failing(app) != "Phosphate from the sewage works."
    # Only an approved workbook can be put back.
    assert client.get("/admin/uploads/1/put-back").status_code == 404  # a source file's upload
    upload(client, typed_change(as_master(FIRST, first + 2), "Not approved yet."))  # waiting to be checked
    assert uploads_table(app)[-1][:4] == (first + 3, "catchment_data", "tom", "preview")
    assert client.get(f"/admin/uploads/{first + 3}/put-back").status_code == 404

