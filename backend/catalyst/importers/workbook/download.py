"""Downloading a workbook: the master (the last approved upload), with its grey sheets filled in again from
the database (ONE-WORKBOOK-PLAN.md, step 5).

Each download also says what downloaded data it was filled in with: a fingerprint of each grey table (a
name the workbook gives, downloaded_<table>, standing for e.g. "3f9a0c1d2e4b5a6c"). When it's uploaded,
the server works the fingerprints out again: if a table its formulas use has changed since (an importer has
run), its green sheets may be out of date (see upload.py).
"""

from __future__ import annotations

import datetime
import hashlib
import json
from typing import Any

import sqlalchemy as sa

from catalyst.db import Schema
from catalyst.importers.excel import cell_value, downloadable_columns
from catalyst.importers.excel.workbook import UK

from . import xlsx
from .layout import Layout, table_name
from .write import DOWNLOADED_AS_OF, MADE_FROM_UPLOAD, Column

FINGERPRINT = "downloaded_{table}"  # the name of a grey table's fingerprint in the workbook
# Left out of the fingerprint: when an importer last ran. No formula uses it, and running an import again with
# the same data shouldn't make every workbook out of date.
NOT_FINGERPRINTED = {"imported_at"}


def database_table(conn: sa.Connection, schema: Schema, name: str) -> tuple[list[Column], list[list[Any]]]:
    """A database table's columns (but map shapes) and rows, in order of its key."""
    table = schema.metadata.tables[name]
    columns = downloadable_columns(table)
    rows = conn.execute(sa.select(*columns).order_by(*table.primary_key.columns)).all()
    return [
        Column(c.name, note=c.comment,
               number_format="@" if isinstance(c.type, sa.String) else "yyyy-mm-dd hh:mm" if isinstance(c.type, sa.DateTime) else None)
        for c in columns
    ], [list(row) for row in rows]


def fingerprint(columns: list[Column], rows: list[list[Any]]) -> str:
    """Identifies a grey table's columns and rows as the workbook has them (but see NOT_FINGERPRINTED)."""
    kept = [i for i, c in enumerate(columns) if c.name not in NOT_FINGERPRINTED]
    digest = hashlib.sha256(json.dumps([columns[i].name for i in kept]).encode())
    for row in rows:
        digest.update(json.dumps([cell_value(row[i]) for i in kept], default=str).encode() + b"\n")
    return digest.hexdigest()[:16]


def fingerprints(conn: sa.Connection, schema: Schema, tables: list[str]) -> dict[str, str]:
    """Each grey table's fingerprint now, by its name in the workbook (downloaded_<table>)."""
    return {FINGERPRINT.format(table=t): fingerprint(*database_table(conn, schema, t)) for t in tables}


def now() -> str:
    """The time, as the About sheet's Downloaded data as of says it."""
    return datetime.datetime.now(UK).strftime("%Y-%m-%d %H:%M:%S")


def refilled(conn: sa.Connection, schema: Schema, layout: Layout, data: bytes,
             made_from_upload: int | str | None = None) -> bytes:
    """A workbook (the master, or an upload) with its grey sheets filled in again from the database, its About
    sheet's Downloaded data as of set (and Made from upload, if given), and the downloaded data's fingerprints."""
    tables, prints = {}, {}
    for table in layout.downloaded(schema):
        columns, rows = database_table(conn, schema, table)
        tables[table_name(schema, table)] = ([c.name for c in columns], [[cell_value(v) for v in row] for row in rows])
        prints[FINGERPRINT.format(table=table)] = fingerprint(columns, rows)
    cells: dict[str, Any] = {DOWNLOADED_AS_OF: now()}
    if made_from_upload is not None:
        cells[MADE_FROM_UPLOAD] = made_from_upload
    return xlsx.refill(data, tables=tables, cells=cells, constants=prints)
