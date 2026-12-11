"""The admin page's web pages.

    /admin                            a box for each workbook (download, upload, any upload
                                      waiting, earlier versions), then every table, as a
                                      diagram (see diagram.py), from the workbooks' sheets.
                                      Click a table to see its columns and download it
    /admin#<table>                    the diagram with a table's details open
    /admin#from-<table>               ...or with where its data comes from open (its blue sheet,
                                      the typed-in sheets, or its download)
    /admin#workbook-<name>            ...or at a workbook's box
    /admin/tables/<table>/download    any table as an Excel file
    /admin/workbooks/<name>/download  a workbook: the master, with its downloaded data filled in again
    /admin/workbooks/<name>/upload    upload a workbook (see catalyst.importers.workbook)
    /admin/uploads/<id>               preview what an upload will change; approve or cancel (or, for
                                      one from before the workbooks, what it did)
    /admin/uploads/<id>/refilled      an uploaded workbook with today's downloaded data, when it was out of date
    /admin/uploads/<id>/put-back      an earlier approved workbook, to upload again and go back to it
    /admin/publish                    publish the dashboards (the Publish button at the top of /admin)
    /admin/ai-input?catchment=<ID>    a waterbody's data, and its neighbours' up and downstream, as a text file
                                      for an AI to write its River Status Text from (see ai_input.py)
    /admin/screenshots                numbered screenshots of the dashboards: each part's table, by its
                                      number in the diagram (taken by screenshots/take.mjs)

Every page needs a login. Every table can be downloaded. Every table that isn't
downloaded by an importer (`filled_by: workbook` in schema.yaml) is filled by
uploading one of the two workbooks (see catalyst.importers.workbook). (Until
3 December 2026, each source file and each typed-in table was uploaded on its
own: those uploads are kept, as history.) An approved upload is only on the
public dashboards once someone presses Publish, which runs the publish step
(see catalyst.publish), so several uploads can be approved, then published at once.
"""

from __future__ import annotations

import datetime
import json
import re
from pathlib import Path
from typing import Annotated, Any
from urllib.parse import quote
from zoneinfo import ZoneInfo

import sqlalchemy as sa
from fastapi import APIRouter, Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from geoalchemy2 import Geometry
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.sessions import SessionMiddleware

from catalyst import publish
from catalyst.db import load_schema
from catalyst.importers import excel
from catalyst.importers.workbook import download as workbook_download
from catalyst.importers.workbook import first as workbook_first
from catalyst.importers.workbook import upload as workbook_upload
from catalyst.importers.workbook.layout import INPUT_TITLES, WORKBOOKS, Layout, sheet_name

from . import ai_input, diagram, passwords, uploads
from .settings import Settings

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
MEDIA_TYPES = {".xlsx": XLSX, ".xls": "application/vnd.ms-excel", ".csv": "text/csv"}  # (source files were .xls and .csv)
MAX_WORKBOOK_MB = 50  # the EA classification facts workbook is about 20 MB, and grows with each year's facts
ROWS_SHOWN = 200  # per section of the preview
PROBLEMS_SHOWN = 50
EARLIER_VERSIONS = 10  # approved workbooks listed in its box, to go back to
LOGIN_HOURS = 12
UK = ZoneInfo("Europe/London")
SCREENSHOTS_DIR = Path(__file__).with_name("screenshots")  # the numbered screenshots, and screenshots.json
SCREENSHOT_NAME = re.compile(r"[\w-]+\.webp")

router = APIRouter(prefix="/admin")


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_environment()
    app = FastAPI(title="Catchment Catalyst admin", docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.schema = load_schema()
    app.state.engine = sa.create_engine(settings.database_url, pool_pre_ping=True)
    app.state.templates = _templates()
    app.state.screenshots_dir = SCREENSHOTS_DIR
    app.state.attempts = passwords.Attempts()  # wrong passwords, so someone can't keep guessing
    app.add_middleware(
        SessionMiddleware,
        secret_key=settings.secret_key,
        session_cookie="catalyst_admin",
        max_age=LOGIN_HOURS * 3600,
        path="/admin",
        same_site="strict",  # the browser never sends it with requests from other sites
        https_only=settings.https_only,
    )
    app.include_router(router)
    app.add_exception_handler(LoginNeeded, lambda request, exc: RedirectResponse("/admin/login", 303))
    app.add_exception_handler(StarletteHTTPException, _error_page)
    app.add_exception_handler(sa.exc.DBAPIError, _database_error_page)

    @app.get("/", include_in_schema=False)
    def root():
        return RedirectResponse("/admin", 303)

    return app


# --- Logging in ----------------------------------------------------------------

class LoginNeeded(Exception):
    pass


def logged_in_user(request: Request) -> str:
    user = request.session.get("user")
    if user not in request.app.state.settings.users:  # also logs out anyone removed from ADMIN_USERS
        raise LoginNeeded
    return user


User = Annotated[str, Depends(logged_in_user)]


@router.get("/login")
def login_page(request: Request):
    if request.session.get("user") in request.app.state.settings.users:
        return RedirectResponse("/admin", 303)
    return _render(request, "login.html")


@router.post("/login")
def log_in(request: Request, name: Annotated[str, Form()] = "", password: Annotated[str, Form()] = ""):
    attempts: passwords.Attempts = request.app.state.attempts
    address = request.client.host if request.client else ""
    wait = attempts.wait_minutes(name, address)
    if wait:
        return _render(request, "login.html", name=name, status_code=429, error=(
            f"Too many wrong passwords. Try again in {wait} minute{'' if wait == 1 else 's'}."
        ))
    user = passwords.log_in(request.app.state.settings.users, name, password)
    if user is None:
        attempts.wrong(name, address)
        return _render(request, "login.html", name=name, error="That name and password don't match.", status_code=401)
    attempts.right(name, address)
    request.session.clear()
    request.session["user"] = user
    return RedirectResponse("/admin", 303)


@router.post("/logout")
def log_out(request: Request):
    request.session.clear()
    request.session["message"] = "You've logged out."
    return RedirectResponse("/admin/login", 303)


# --- The diagram of every table ---------------------------------------------------

@router.get("")
def home(request: Request, user: User):
    return _render_home(request)


@router.get("/data-map", include_in_schema=False)
def old_data_map():  # where the diagram used to be
    return RedirectResponse("/admin", 303)


def _render_home(request: Request, status_code: int = 200, workbook_problems: dict | None = None):
    """The workbooks' boxes and the diagram. `workbook_problems` are a workbook upload's, shown in its box."""
    state = request.app.state
    schema = state.schema
    try:
        with state.engine.connect() as conn:
            counts = {t.name: _count(conn, t) for t in schema.metadata.tables.values()}
    except sa.exc.DBAPIError:  # e.g. a table that isn't made yet: show the page without row counts
        counts = None
    try:
        model = diagram.model(schema, counts)
    except ValueError as e:  # e.g. diagram.yaml names a table that's been renamed
        raise HTTPException(500, f"The page couldn't be made: {e}") from e
    with state.engine.connect() as conn:
        last = uploads.last_approved(conn, schema)
        changed = uploads.last_changed(conn, schema)
        for t in model["tables"]:
            t["download"] = _download_details(schema.metadata.tables[t["name"]])
            if t["name"] in changed:
                t["changed_by"] = {"id": changed[t["name"]].id, "when": _day(changed[t["name"]].approved_at),
                                   "url": f"/admin/uploads/{changed[t['name']].id}"}
        books = [_workbook_box(conn, state, layout, last, workbook_problems) for layout in WORKBOOKS.values()]
        publishing = _publish_details(conn, schema)
        ai_choices = ai_input.choices(conn, schema)
    return _render(request, "home.html", model=model, workbooks=books, publishing=publishing,
                   ai_choices=ai_choices, status_code=status_code)


def _workbook_box(conn: sa.Connection, state, layout: Layout, last: dict[str, sa.Row], problems: dict | None) -> dict:
    """What a workbook's box says: its sheets, the master (the last approved), any upload waiting to be checked
    or whose downloaded data was out of date, the problems with one just uploaded, and the earlier versions."""
    schema = state.schema
    made = uploads.recent(conn, schema, layout.name, limit=None)  # newest first, approved or not (without their files)
    approved = sorted((u for u in made if u.status == uploads.APPROVED), key=lambda u: (u.approved_at, u.id), reverse=True)
    master = approved[0] if approved else None
    latest = made[0] if made else None
    return {
        "name": layout.name,
        "title": layout.title,
        "summary": layout.summary,
        "colours": layout.colours(schema),
        "download_url": f"/admin/workbooks/{layout.name}/download",
        "upload_url": f"/admin/workbooks/{layout.name}/upload",
        "master": {
            "id": master.id, "file": master.file_name, "who": master.uploaded_by, "when": _when(master.approved_at),
            "url": f"/admin/uploads/{master.id}", "file_url": f"/admin/uploads/{master.id}/file",
            "size": _megabytes(uploads.size(conn, schema, master.id)),
        } if master else None,
        # Before any is approved, the download is made from each input's last approved file, from before the
        # workbooks: one never uploaded here stops it (as Water UK's plans here).
        "missing": [] if master else list(dict.fromkeys(_input_title(i.input) for i in layout.inputs if i.input not in last)),
        "waiting": [
            {"id": u.id, "file": u.file_name, "who": u.uploaded_by, "when": _when(u.uploaded_at),
             "url": f"/admin/uploads/{u.id}", "changes": _changed_sheets(schema, u.changes)}
            for u in made if u.status == uploads.PREVIEW
        ],
        "out_of_date": {
            "id": latest.id, "file": latest.file_name, "who": latest.uploaded_by, "when": _when(latest.uploaded_at),
            "url": f"/admin/uploads/{latest.id}", "refilled_url": f"/admin/uploads/{latest.id}/refilled",
        } if latest is not None and latest.status == uploads.OUT_OF_DATE else None,
        "problems": problems if problems and problems["workbook"] == layout.name else None,
        "earlier": [
            {"id": u.id, "file": u.file_name, "who": u.uploaded_by, "when": _day(u.approved_at),
             "url": f"/admin/uploads/{u.id}", "file_url": f"/admin/uploads/{u.id}/file",
             "changed": (u.rows_added or 0) + (u.rows_changed or 0) + (u.rows_removed or 0),
             "put_back_url": f"/admin/uploads/{u.id}/put-back" if u is not master else None}
            for u in approved[:EARLIER_VERSIONS]
        ],
        "more_earlier": max(len(approved) - EARLIER_VERSIONS, 0),
    }


def _changed_sheets(schema, changes: dict | None) -> list[str]:
    """The sheets whose tables an upload changes, with how many rows, e.g. 8 EA Scores (24 rows)."""
    return [f"{sheet_name(schema, name)} ({_rows(sum(counts))})" for name, counts in (changes or {}).items()
            if any(counts) and name in schema.metadata.tables]


def _input_title(name: str) -> str:
    return INPUT_TITLES.get(name, name)


def _megabytes(size: int) -> str:
    """e.g. 20 MB, or 4.2 MB."""
    mb = size / 1024 / 1024
    return f"{mb:.0f} MB" if mb >= 10 else f"{max(mb, 0.1):.1f} MB"


# --- Input for AI (at the bottom of /admin) ----------------------------------------------

@router.get("/ai-input")
def ai_input_download(request: Request, user: User, catchment: str = ""):
    """A waterbody's data, and its neighbours' up and downstream, as a text file to give an AI."""
    if not catchment:
        raise HTTPException(400, "Choose a waterbody first.")
    with request.app.state.engine.connect() as conn:
        try:
            file = ai_input.write(conn, request.app.state.schema, catchment, datetime.datetime.now(UK))
        except ai_input.NotFound:
            raise HTTPException(404, "There's no waterbody with that ID.") from None
    return Response(
        file.text.encode("utf-8"),
        media_type="text/plain; charset=utf-8",
        headers={"Content-Disposition": _attachment(file.name)},
    )


# --- The numbered screenshots of the dashboards --------------------------------------

@router.get("/screenshots")
def screenshots_page(request: Request, user: User):
    """Each screenshot, with the number of each part's table on it (as on that table's box on the diagram)."""
    try:
        model = diagram.model(request.app.state.schema)
    except ValueError as e:
        raise HTTPException(500, f"The page couldn't be made: {e}") from e
    return _render(request, "screenshots.html", **_screenshots(request.app.state.screenshots_dir, model))


@router.get("/screenshots/{name}")
def screenshot(request: Request, name: str, user: User):
    path = request.app.state.screenshots_dir / name
    if not SCREENSHOT_NAME.fullmatch(name) or not path.is_file():
        raise HTTPException(404, "There's no screenshot with that name.")
    return FileResponse(path, media_type="image/webp")


def _screenshots(folder: Path, model: dict) -> dict:
    """screenshots.json (written by screenshots/take.mjs), and any number on them that isn't its table's number any
    more (diagram.yaml changed since they were taken)."""
    try:
        taken = json.loads((folder / "screenshots.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {"shots": [], "out_of_date": []}
    numbers = {t["name"]: t["number"] for t in model["tables"]}
    out_of_date = {n["number"] for shot in taken["shots"] for n in shot["numbers"] if numbers.get(n["table"]) != n["number"]}
    shots = [{**shot, "id": shot["file"].rsplit(".", 1)[0]} for shot in taken["shots"]]
    return {"shots": shots, "out_of_date": sorted(out_of_date)}


def _publish_details(conn: sa.Connection, schema) -> dict:
    """What the Publish box says: when the dashboards were last published, and what's been approved since."""
    last = publish.last_publish(conn, schema)
    if last is None:  # not since publishes were first recorded, so what's been approved since is unknown
        return {"last": None, "waiting": 0, "tables": []}
    waiting = uploads.approved_since(conn, schema, last.published_at)
    names = dict.fromkeys(u.uploaded_to for u in waiting)  # each once, in the order approved
    return {
        "last": {"when": _when(last.published_at), "who": last.published_by},
        "waiting": len(waiting),
        "tables": [_uploaded_to_title(schema, n) for n in names],
    }


def _download_details(table: sa.Table) -> dict:
    """What a table's details need for its download."""
    included = excel.downloadable_columns(table)
    return {
        "url": f"/admin/tables/{table.name}/download",
        "left_out": [c.name for c in table.columns if c not in included],  # map shapes and files
        "left_out_why": _left_out_why([c for c in table.columns if c not in included]),
    }


def _left_out_why(columns: list[sa.Column]) -> str | None:
    """Why columns are left out of a table's download, in words."""
    why = []
    if any(isinstance(c.type, Geometry) for c in columns):
        why.append("map shapes")
    if any(isinstance(c.type, sa.LargeBinary) for c in columns):
        why.append("the files themselves (each can be downloaded from its upload)")
    return "; ".join(why) or None


# --- Tables ----------------------------------------------------------------------

def any_table(request: Request, table_name: str, user: User) -> sa.Table:
    tables = request.app.state.schema.metadata.tables
    if table_name not in tables:
        raise HTTPException(404, "There's no table by that name.")
    return tables[table_name]


AnyTable = Annotated[sa.Table, Depends(any_table)]


@router.get("/tables/{table_name}")
def table_page(table: AnyTable):  # each Excel table's own page, before the diagram had its details
    return RedirectResponse(f"/admin#{table.name}", 303)


@router.get("/tables/{table_name}/download")
def download(request: Request, table: AnyTable):
    columns = excel.downloadable_columns(table)  # only these are read: map shapes can be large
    with request.app.state.engine.connect() as conn:
        rows = conn.execute(sa.select(*columns).order_by(*table.primary_key.columns)).mappings().all()
    name = f"{table.name}_{datetime.datetime.now(UK):%Y-%m-%d}.xlsx"
    return Response(
        excel.write_table(table, rows),
        media_type=XLSX,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def _upload_panel(uploaded_to: str) -> str:
    """The admin page, at the workbook's box (or at the top, for an upload from before the workbooks)."""
    return f"/admin#workbook-{uploaded_to}" if uploaded_to in WORKBOOKS else "/admin"


# --- Workbooks -------------------------------------------------------------------

def workbook_layout(request: Request, name: str, user: User) -> Layout:
    if name not in WORKBOOKS:
        raise HTTPException(404, "There's no workbook by that name.")
    return WORKBOOKS[name]


WorkbookLayout = Annotated[Layout, Depends(workbook_layout)]


@router.get("/workbooks/{name}/download")
def download_workbook(request: Request, user: User, layout: WorkbookLayout):
    """The master (the last approved upload of the workbook), with its grey sheets filled in again from today's
    data. Before any is approved, the first workbook, made from the inputs' last approved files."""
    state = request.app.state
    with state.engine.connect() as conn:
        master = workbook_upload.last_approved(conn, layout)
        if master is not None:
            data = workbook_download.refilled(conn, state.schema, layout, uploads.file(conn, state.schema, master.id),
                                              made_from_upload=master.id)
        else:
            try:
                data = workbook_first.make(conn, state.schema, layout=layout)
            except workbook_first.MissingInput as e:
                raise HTTPException(409, f"The first {layout.title} workbook can't be made here, because "
                                         f"{_input_title(e.sheet.input)} was never uploaded here. Upload a "
                                         f"{layout.title} workbook instead.")
    return Response(data, media_type=XLSX, headers={"Content-Disposition": _attachment(f"{layout.title}.xlsx")})


@router.post("/workbooks/{name}/upload")
def upload_workbook(request: Request, user: User, layout: WorkbookLayout, file: Annotated[UploadFile | None, File()] = None):
    """Check a workbook and keep it for its preview, even if it changes no table: approving it makes it the master.
    One whose downloaded data is out of date is kept too, so it can be given back with today's."""
    state = request.app.state
    if file is None or not file.filename:
        return _workbook_problems(request, layout, None, ["Choose a file to upload."])
    data = file.file.read(MAX_WORKBOOK_MB * 1024 * 1024 + 1)
    if len(data) > MAX_WORKBOOK_MB * 1024 * 1024:
        return _workbook_problems(request, layout, file.filename,
                                  [f"The file is bigger than {MAX_WORKBOOK_MB} MB, which is too big to upload here."])
    try:
        with state.engine.begin() as conn:
            try:
                found = workbook_upload.changes(conn, state.schema, layout, data, summary=False)
            except workbook_upload.OutOfDate:
                upload_id = uploads.create(conn, state.schema, layout.name, file.filename, data, user, 0, {},
                                           status=uploads.OUT_OF_DATE)
                return RedirectResponse(f"/admin/uploads/{upload_id}", 303)
            upload_id = uploads.create(conn, state.schema, layout.name, file.filename, data, user, found.rows_in_file,
                                       found.comparisons)
    except excel.UploadError as e:
        return _workbook_problems(request, layout, file.filename, e.problems)
    return RedirectResponse(f"/admin/uploads/{upload_id}", 303)


def _workbook_problems(request: Request, layout: Layout, file_name: str | None, problems: list[str]):
    """The admin page again, with the file's problems in the workbook's box. Nothing has been kept."""
    return _render_home(request, status_code=422, workbook_problems={
        "workbook": layout.name,
        "file": file_name,
        "items": problems[:PROBLEMS_SHOWN],
        "more": max(len(problems) - PROBLEMS_SHOWN, 0),
    })


@router.get("/uploads/{upload_id}/refilled")
def refilled_upload(request: Request, user: User, upload_id: int):
    """An uploaded workbook with its downloaded data filled in again from today's: to open, save and upload again."""
    state = request.app.state
    with state.engine.connect() as conn:
        upload = _get_upload(conn, state, upload_id)
        if upload.uploaded_to not in WORKBOOKS:
            raise HTTPException(404, f"Upload {upload_id} isn't a workbook.")
        data = workbook_download.refilled(conn, state.schema, WORKBOOKS[upload.uploaded_to],
                                          uploads.file(conn, state.schema, upload_id))
    return Response(data, media_type=XLSX, headers={"Content-Disposition": _attachment(upload.file_name)})


@router.get("/uploads/{upload_id}/put-back")
def put_back(request: Request, user: User, upload_id: int):
    """An earlier approved workbook, to go back to: as it was approved, but with today's downloaded data, and marked
    as made from the master (the latest approved), so it can be opened and saved in Excel, then uploaded like a
    download. Its preview then shows what going back changes."""
    state = request.app.state
    with state.engine.connect() as conn:
        upload = _get_upload(conn, state, upload_id)
        if upload.uploaded_to not in WORKBOOKS or upload.status != uploads.APPROVED:
            raise HTTPException(404, f"Upload {upload_id} isn't an approved workbook.")
        layout = WORKBOOKS[upload.uploaded_to]
        master = workbook_upload.last_approved(conn, layout)
        data = workbook_download.refilled(conn, state.schema, layout, uploads.file(conn, state.schema, upload_id),
                                          made_from_upload=master.id)
    name = f"{layout.title} (upload {upload_id}).xlsx"
    return Response(data, media_type=XLSX, headers={"Content-Disposition": _attachment(name)})


# --- Uploads ---------------------------------------------------------------------

@router.get("/uploads/{upload_id}")
def preview(request: Request, user: User, upload_id: int):
    state = request.app.state
    with state.engine.connect() as conn:
        upload = _get_upload(conn, state, upload_id)
        workbook = WORKBOOKS.get(upload.uploaded_to)
        changes, problems, out_of_date = None, None, False
        if upload.status == uploads.PREVIEW and workbook is None:
            problems = [OLD_UPLOAD]
        elif upload.status in (uploads.PREVIEW, uploads.OUT_OF_DATE):
            try:
                changes = workbook_upload.changes(conn, state.schema, workbook, uploads.file(conn, state.schema, upload.id))
            except excel.UploadError as e:  # e.g. a catchment it links to has since gone
                problems, out_of_date = e.problems, isinstance(e, workbook_upload.OutOfDate)
    tables = state.schema.metadata.tables
    parts = [
        {"table": tables[name], "comparison": comparison, "key": excel.key_columns(tables[name]),
         "sheet": sheet_name(state.schema, name)}
        for name, comparison in (changes.comparisons.items() if changes else [])
    ]
    return _render(
        request, "preview.html", upload=upload, changes=changes, parts=parts, problems=problems, out_of_date=out_of_date,
        uploaded_to=_uploaded_to_title(state.schema, upload.uploaded_to), back=_upload_panel(upload.uploaded_to),
        workbook=workbook, filled=_filled_titles(state.schema, upload), rows_shown=ROWS_SHOWN,
    )


# An upload from before the workbooks, still waiting (none were left when they went, 3 December 2026).
OLD_UPLOAD = "Only a workbook can be approved now, so cancel this one. Its tables are filled by a workbook."


@router.post("/uploads/{upload_id}/approve")
def approve(request: Request, user: User, upload_id: int, check: Annotated[str, Form()] = ""):
    state = request.app.state
    here = RedirectResponse(f"/admin/uploads/{upload_id}", 303)
    try:
        with state.engine.begin() as conn:
            # Not while a publish is reading the tables, and no publish until this is saved, so the Publish box's
            # "Everything approved is on it" is right (see catalyst.publish.run.lock).
            publish.run.lock(conn)
            upload = _get_upload(conn, state, upload_id, for_update=True)
            if upload.status == uploads.OUT_OF_DATE:
                request.session["message"] = "This workbook can't be approved, because its downloaded data is out of date."
                return here
            if upload.status != uploads.PREVIEW:
                request.session["message"] = f"This upload has already been {upload.status}."
                return here
            workbook = WORKBOOKS.get(upload.uploaded_to)
            if workbook is None:
                request.session["message"] = OLD_UPLOAD
                return here
            for name in sorted(workbook.tables(state.schema)):  # always in the same order
                excel.lock(conn, state.schema.metadata.tables[name])
            changes = workbook_upload.changes(conn, state.schema, workbook, uploads.file(conn, state.schema, upload.id),
                                              summary=False)
            if changes.fingerprint != check:
                request.session["message"] = (
                    f"{'The table has' if len(changes.comparisons) == 1 else 'The tables have'} changed since this "
                    "preview was shown, perhaps because someone else uploaded a file. Nothing has been changed yet: "
                    "check the changes below again."
                )
                return here
            for name, comparison in changes.comparisons.items():
                excel.replace(conn, state.schema.metadata.tables[name], comparison)
            uploads.approve(conn, state.schema, upload_id, changes.comparisons)
    except excel.UploadError:
        request.session["message"] = "This file can no longer be used, so nothing has been changed. The problems are below."
        return here
    except sa.exc.DBAPIError as e:
        request.session["message"] = f"The database refused the changes, so nothing has been changed. It said: {e.orig}"
        return here
    comparisons = changes.comparisons.values()
    request.session["message"] = (
        f"Done. {upload.file_name} is now the {workbook.title} workbook that's downloaded, and "
        f"its tables match it: {sum(len(c.added) for c in comparisons)} rows added, "
        f"{sum(len(c.changed) for c in comparisons)} changed, {sum(len(c.removed) for c in comparisons)} deleted. "
        "It will be on the public dashboard once you publish."
    )
    return RedirectResponse(_upload_panel(upload.uploaded_to), 303)


@router.post("/uploads/{upload_id}/cancel")
def cancel(request: Request, user: User, upload_id: int):
    state = request.app.state
    with state.engine.begin() as conn:
        upload = _get_upload(conn, state, upload_id, for_update=True)
        if upload.status != uploads.PREVIEW:
            request.session["message"] = f"This upload has already been {upload.status}."
            return RedirectResponse(f"/admin/uploads/{upload_id}", 303)
        uploads.cancel(conn, state.schema, upload_id)
    request.session["message"] = f"Cancelled {upload.file_name}. Nothing has been changed."
    return RedirectResponse(_upload_panel(upload.uploaded_to), 303)


@router.get("/uploads/{upload_id}/file")
def upload_file(request: Request, user: User, upload_id: int):
    state = request.app.state
    with state.engine.connect() as conn:
        upload = _get_upload(conn, state, upload_id)
        data = uploads.file(conn, state.schema, upload_id)
    suffix = Path(upload.file_name).suffix.lower()
    return Response(data, media_type=MEDIA_TYPES.get(suffix, XLSX), headers={"Content-Disposition": _attachment(upload.file_name)})


def _attachment(file_name: str) -> str:
    """A download under the name it was uploaded with, written as FileResponse does."""
    quoted = quote(file_name)
    return f"attachment; filename*=utf-8''{quoted}" if quoted != file_name else f'attachment; filename="{file_name}"'


# --- What an upload fills ------------------------------------------------------------

def _filled(schema, upload: sa.Row) -> list[str]:
    """The tables an upload fills: its workbook's; or, from before the workbooks, its source file's (as its changes
    say) or its own table."""
    if upload.uploaded_to in WORKBOOKS:
        return WORKBOOKS[upload.uploaded_to].tables(schema)
    return list(upload.changes) if upload.changes else [upload.uploaded_to]


def _filled_titles(schema, upload: sa.Row) -> list[str]:
    tables = schema.metadata.tables
    return [_title(tables[name]) for name in _filled(schema, upload) if name in tables]


def _uploaded_to_title(schema, name: str) -> str:
    """What an upload was for, by name: a workbook's title, or from before the workbooks, a source file's or a
    table's."""
    if name in WORKBOOKS:
        return f"the {WORKBOOKS[name].title} workbook"
    if name in INPUT_TITLES:
        return INPUT_TITLES[name]
    tables = schema.metadata.tables
    return _title(tables[name]) if name in tables else name


# --- Publishing -------------------------------------------------------------------

@router.post("/publish")
def publish_dashboards(request: Request, user: User):
    """Write every location's dashboard again from the database, as the publish command does."""
    state = request.app.state
    try:
        published = publish.publish_all(state.engine, state.schema, state.settings.published_dir, published_by=user)
    except publish.PublishProblem as e:
        request.session["message"] = f"Nothing has been published. {e}"
    except sa.exc.DBAPIError as e:
        request.session["message"] = f"Nothing has been published, because the database gave an error. It said: {e.orig}"
    except OSError as e:  # e.g. the folder for the pages can't be written to
        request.session["message"] = (
            f"The dashboard's pages couldn't all be written, so it may not show the latest data. The error was: {e}"
        )
    else:
        names = _and([l.name for l in published])
        request.session["message"] = f"Published {names}. The public dashboard now shows everything approved so far."
    return RedirectResponse("/admin", 303)


def _get_upload(conn: sa.Connection, state, upload_id: int, for_update: bool = False) -> sa.Row:
    """An upload that can be shown: a workbook's, or from before the workbooks, a source file's or a table's (if the
    table's still there)."""
    upload = uploads.get(conn, state.schema, upload_id, for_update=for_update)
    if upload is None or (
        upload.uploaded_to not in WORKBOOKS
        and upload.uploaded_to not in INPUT_TITLES
        and upload.uploaded_to not in state.schema.metadata.tables
    ):
        raise HTTPException(404, f"There's no upload {upload_id}.")
    return upload


def _count(conn: sa.Connection, table: sa.Table) -> int:
    return conn.scalar(sa.select(sa.func.count()).select_from(table))


# --- Pages -----------------------------------------------------------------------

def _render(request: Request, template: str, status_code: int = 200, **context):
    context.setdefault("user", request.session.get("user"))
    context["message"] = request.session.pop("message", None)
    return request.app.state.templates.TemplateResponse(request, template, context, status_code=status_code)


def _error_page(request: Request, exc: StarletteHTTPException):
    return _render(request, "error.html", error=exc.detail, status_code=exc.status_code)


def _database_error_page(request: Request, exc: sa.exc.DBAPIError):
    error = f"The database gave an error: {exc.orig}. If a table is missing, run `schema apply` first."
    return _render(request, "error.html", error=error, status_code=500)


def _templates() -> Jinja2Templates:
    templates = Jinja2Templates(directory=Path(__file__).with_name("templates"))
    templates.env.globals.update(title=_title)
    templates.env.filters.update(cell=_cell, when=_when, rows=_rows, and_list=_and)
    return templates


def _title(table: sa.Table) -> str:
    return table.info.get("title") or table.name.replace("_", " ").capitalize()


def _cell(value: Any) -> str:
    """A value as shown in the preview."""
    if value is None:
        return "(empty)"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def _when(value: datetime.datetime | None) -> str:
    if value is None:
        return ""
    local = value.astimezone(UK)
    return f"{local.day} {local:%b %Y, %H:%M}"


def _day(value: datetime.datetime | None) -> str:
    """e.g. 2 Dec 2026."""
    return "" if value is None else f"{value.astimezone(UK).day} {value.astimezone(UK):%b %Y}"


def _rows(number: int) -> str:
    return f"{number:,} row{'' if number == 1 else 's'}"


def _and(words: list[str]) -> str:
    """['A', 'B', 'C'] -> 'A, B and C'."""
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"
