"""The uploads table, and the uploaded files.

Every file that gets as far as a preview gets a row in the uploads table, with
the file kept exactly as it was uploaded (its `file` column), so it's in the
database's backups. (Until 20 November 2026 they were kept in imports/raw/.)
The file is only read when it's needed: the lists here leave it out.

An upload is a workbook (catalyst.importers.workbook), which fills many tables:
its changes are a Comparison per table, `comparisons`, by table name. Until
3 December 2026 an Excel file for one table (1 to 1) or a source file could be
uploaded on its own too: their uploads are still here, as history.
"""

from __future__ import annotations

import datetime

import sqlalchemy as sa

from catalyst.db import Schema
from catalyst.importers.excel import Comparison

PREVIEW, APPROVED, CANCELLED = "preview", "approved", "cancelled"
OUT_OF_DATE = "out of date"  # a workbook refused because its downloaded data has changed since it was downloaded


def create(
    conn: sa.Connection,
    schema: Schema,
    uploaded_to: str,
    file_name: str,
    data: bytes,
    user: str,
    rows_in_file: int,
    comparisons: dict[str, Comparison],
    status: str = PREVIEW,
) -> int:
    """Record the upload, with its file, and its changes to each table. Returns the upload's ID.

    `uploaded_to` is the workbook's name (e.g. catchment_data).
    """
    uploads = _table(schema)
    return conn.execute(
        uploads.insert()
        .values(
            uploaded_to=uploaded_to, file_name=file_name, file=data, uploaded_by=user, rows_in_file=rows_in_file, status=status,
            **_counts(comparisons),
        )
        .returning(uploads.c.id)
    ).scalar_one()


def get(conn: sa.Connection, schema: Schema, upload_id: int, *, for_update: bool = False) -> sa.Row | None:
    query = _select(schema).where(_table(schema).c.id == upload_id)
    return conn.execute(query.with_for_update() if for_update else query).one_or_none()


def file(conn: sa.Connection, schema: Schema, upload_id: int) -> bytes:
    """The upload's file, as it was uploaded."""
    uploads = _table(schema)
    return bytes(conn.execute(sa.select(uploads.c.file).where(uploads.c.id == upload_id)).scalar_one())


def recent(conn: sa.Connection, schema: Schema, uploaded_to: str, limit: int | None = 10) -> list[sa.Row]:
    """The uploads of a workbook (or, before the workbooks, a table or source file), newest first (`limit` of them;
    None: all)."""
    uploads = _table(schema)
    return conn.execute(
        _select(schema).where(uploads.c.uploaded_to == uploaded_to).order_by(uploads.c.id.desc()).limit(limit)
    ).all()


def last_approved(conn: sa.Connection, schema: Schema) -> dict[str, sa.Row]:
    """The most recent approved upload for each workbook (or table, or source file, before the workbooks)."""
    uploads = _table(schema)
    rows = conn.execute(
        _select(schema).where(uploads.c.status == APPROVED)
        .order_by(uploads.c.uploaded_to, uploads.c.approved_at.desc())
        .distinct(uploads.c.uploaded_to)
    )
    return {row.uploaded_to: row for row in rows}


def size(conn: sa.Connection, schema: Schema, upload_id: int) -> int:
    """The upload's file's size, in bytes."""
    uploads = _table(schema)
    return conn.scalar(sa.select(sa.func.octet_length(uploads.c.file)).where(uploads.c.id == upload_id)) or 0


def last_changed(conn: sa.Connection, schema: Schema) -> dict[str, sa.Row]:
    """The last approved upload that added, changed or deleted rows in each table, by table name. A workbook's or a
    source file's say which of its tables changed (`changes`); an Excel table's is its own table's."""
    uploads = _table(schema)
    found = {}
    for row in conn.execute(_select(schema).where(uploads.c.status == APPROVED).order_by(uploads.c.approved_at, uploads.c.id)):
        if row.changes:
            changed = [name for name, counts in row.changes.items() if any(counts)]
        else:
            changed = [row.uploaded_to] if row.rows_added or row.rows_changed or row.rows_removed else []
        found.update(dict.fromkeys(changed, row))
    return found


def approved_since(conn: sa.Connection, schema: Schema, since: datetime.datetime) -> list[sa.Row]:
    """The uploads approved after a time (e.g. the last publish), oldest first."""
    uploads = _table(schema)
    return conn.execute(
        _select(schema).where(uploads.c.status == APPROVED, uploads.c.approved_at > since)
        .order_by(uploads.c.approved_at, uploads.c.id)
    ).all()


def approve(conn: sa.Connection, schema: Schema, upload_id: int, comparisons: dict[str, Comparison]) -> None:
    """Record the approval. The caller holds the publish lock (catalyst.publish.run.lock), so the time is now,
    not when the transaction started, and so it's in the right order with the publishes' times."""
    uploads = _table(schema)
    conn.execute(
        uploads.update().where(uploads.c.id == upload_id)
        .values(status=APPROVED, approved_at=sa.func.clock_timestamp(), **_counts(comparisons))
    )


def cancel(conn: sa.Connection, schema: Schema, upload_id: int) -> None:
    uploads = _table(schema)
    conn.execute(uploads.update().where(uploads.c.id == upload_id).values(status=CANCELLED))


def _counts(comparisons: dict[str, Comparison]) -> dict:
    """The rows added, changed and deleted, in all, and in each table."""
    each = {name: [len(c.added), len(c.changed), len(c.removed)] for name, c in comparisons.items()}
    return {
        "rows_added": sum(n[0] for n in each.values()),
        "rows_changed": sum(n[1] for n in each.values()),
        "rows_removed": sum(n[2] for n in each.values()),
        "changes": each,
    }


def _table(schema: Schema) -> sa.Table:
    return schema.metadata.tables["uploads"]


def _select(schema: Schema) -> sa.Select:
    """The uploads' rows without their files, which are only read when needed (see `file`)."""
    uploads = _table(schema)
    return sa.select(*(c for c in uploads.columns if c.name != "file"))
