"""Move a database to storing data, with the figures worked out when publishing (11 December 2026).

Until then the source files' tables held the figures worked out from them (ratings, pressures, the EA's scores
and thresholds, the ranking), and three tables held nothing else (EA Scores and Thresholds, Livestock Pressure and
Sewage Overflow Pressure). Now the tables hold the data as it came, and the dashboard's figures are worked out
when it's published, with the rules in the rules tables (catalyst.rules). This makes the change, all at once or
not at all:

1. Empties the tables of the source files whose tables change, so their new columns can be added.
2. Makes the database match schema.yaml (as `schema apply --allow-data-loss`): the tables and columns that held
   worked-out figures go, and the rules tables and EA Facts come.
3. Fills each empty rules table with the original's rules (catalyst.rules.STARTING_ROWS), recorded as an approved
   upload of an Excel file, as if it had been uploaded on the admin page, so it can be downloaded and changed.
4. Reads each of those source files' last approved file again, and records that as an approved upload. A source
   file with no approved upload (its table filled some other way) is left empty, to be uploaded on the admin page:
   the preview says which.
5. Names each catchment's waterbodies up and downstream (Catchments' neighbour_names, which River Information shows
   now the Waterbody Lookup's typed names aren't used), from the EA pages kept from its last import (RAW_FILES_DIR).
   A catchment with no page kept gets them at its next import.

    docker compose run --rm importer store-data          (shows what it will do, and asks)
    docker compose run --rm importer store-data --yes

Back the database up first (OPERATING.md). Then publish, to put the dashboards worked out the new way online.
"""

from __future__ import annotations

import os
from pathlib import Path

import sqlalchemy as sa

from catalyst import rules
from catalyst.db import Schema
from catalyst.db.sync import apply_in, plan_changes
from catalyst.importers import excel, inputs
from catalyst.importers.api import catchments
from catalyst.importers.api.common import ImportProblem

WHO = "store-data"  # uploaded_by for what this records
# The source files whose tables change, in the order they're read again (EA classification facts reads EA Measures,
# so it comes after the rules are filled), each with its tables as they were before, to empty (by their names then).
# SAGIS phosphate's tables don't change.
CHANGED = {
    "waterbody_lookup": ["waterbody_figures"],
    "apha_livestock": ["livestock", "livestock_pressure"],
    "esme": ["esme_risk_levels"],
    "habitat": ["habitat_land_use"],
    "water_company_plans": ["sewerage_improvements"],
    "ea_classification_facts": ["ea_scores", "ea_thresholds"],
}
OLD_TABLES = [*(table for tables in CHANGED.values() for table in tables), "sewage_overflow_pressure"]


def preview(engine: sa.Engine, schema: Schema) -> list[str]:
    """What run() would do, in words."""
    plan = plan_changes(engine, schema)
    lines = [f"Schema changes: {len(plan.changes)} ({len(plan.data_loss)} deleting data)."]
    lines += [f"  {change.summary}" for change in plan.changes]
    with engine.connect() as conn:
        last = _last_approved(conn)
        empty_rules = [name for name in rules.TABLES if not _rows(conn, name)]
        lines.append("Rules tables to fill with the original's rules: " + (", ".join(empty_rules) or "none (all have rows)"))
        for name, old in CHANGED.items():
            upload = last.get(name)
            if upload:
                lines.append(f"Read again: {inputs.INPUTS[name].title}: {upload.file_name} (upload {upload.id})")
                continue
            had = ", ".join(f"{table} ({n:,} rows)" for table in old if (n := _rows(conn, table)))
            lines.append(
                f"NOT read again: {inputs.INPUTS[name].title} has no approved upload. Its tables will be empty until its "
                f"file is uploaded on the admin page" + (f", so the rows in {had} now will be deleted." if had else ".")
            )
    return lines


def run(engine: sa.Engine, schema: Schema) -> list[str]:
    """Make the change, in one transaction. Returns what was done, in words. Raises an UploadError for a file that can't
    be read the new way, with nothing changed."""
    from catalyst.admin import examples, uploads  # the admin page's records of uploads
    from catalyst.publish.run import lock

    done = []
    with engine.begin() as conn:
        lock(conn)  # no publish or approval meanwhile
        last = _last_approved(conn)
        existing = set(sa.inspect(conn).get_table_names())
        for name in OLD_TABLES:
            if name in existing:
                conn.execute(sa.text(f'DELETE FROM "{name}"'))
        plan = apply_in(conn, schema, allow_data_loss=True)
        done.append(f"Made {len(plan.changes)} schema change(s).")
        tables = schema.metadata.tables

        for name in rules.TABLES:
            table = tables[name]
            if _rows(conn, name):
                done.append(f"{name} already has rows: left as it is.")
                continue
            data = excel.write_table(table, rules.STARTING_ROWS[name])
            rows = excel.read_upload(table, data)
            comparison = excel.compare(conn, table, rows)
            excel.replace(conn, table, comparison)
            title = table.info.get("title") or name
            upload_id = uploads.create(conn, schema, name, f"{title} (the original's).xlsx", data, WHO, len(rows),
                                       {name: comparison}, examples=examples.for_excel(table, rows))
            uploads.approve(conn, schema, upload_id, {name: comparison})
            done.append(f"{name}: filled with the original's {len(rows)} rule(s) (upload {upload_id}).")

        for name in CHANGED:
            source, upload = inputs.INPUTS[name], last.get(name)
            if upload is None:
                done.append(f"{source.title}: no approved upload, so its tables are empty.")
                continue
            data = uploads.file(conn, schema, upload.id)
            result = source.run(conn, schema, data, upload.file_name)
            comparisons = {table: excel.compare(conn, tables[table], rows) for table, rows in result.tables.items()}
            for table, comparison in comparisons.items():
                excel.replace(conn, tables[table], comparison)
            upload_id = uploads.create(conn, schema, name, upload.file_name, data, WHO, result.rows_read, comparisons,
                                       source_file=True, examples=examples.for_input(conn, schema, source, result))
            uploads.approve(conn, schema, upload_id, comparisons, source_file=True)
            counts = ", ".join(f"{table} {len(c.added):,}" for table, c in comparisons.items())
            done.append(f"{source.title}: read {upload.file_name} (upload {upload.id}) again, as upload {upload_id}: {counts} row(s).")
            done += [f"  note: {note}" for note in result.notes]

        named = _name_neighbours(conn, schema, Path(os.environ.get("RAW_FILES_DIR", "imports/raw")) / "catchments")
        done.append(f"Named the waterbodies up and downstream of {named} catchment(s), from their EA pages.")
    return done


def _name_neighbours(conn: sa.Connection, schema: Schema, folder: Path) -> int:
    """Fill each catchment's neighbour_names that's empty, from its latest page in the catchments importer's runs."""
    table = schema.metadata.tables["catchments"]
    named = 0
    for catchment_id in conn.scalars(sa.select(table.c.id).where(table.c.neighbour_names.is_(None))):
        pages = sorted(folder.glob(f"*/{catchment_id}/page.html"))  # the runs' folders are named by date and time
        if not pages:
            continue
        try:
            _, upstream, downstream = catchments.read_page(catchment_id, pages[-1].read_text(encoding="utf-8"))
        except ImportProblem:
            continue
        conn.execute(table.update().where(table.c.id == catchment_id)
                     .values(neighbour_names=catchments.neighbour_names(upstream, downstream)))
        named += 1
    return named


def _last_approved(conn: sa.Connection) -> dict[str, sa.Row]:
    """Each source file's last approved upload (read without the schema, which may not match the database yet)."""
    rows = conn.execute(sa.text(
        "SELECT DISTINCT ON (uploaded_to) id, uploaded_to, file_name FROM uploads "
        "WHERE status = 'approved' ORDER BY uploaded_to, approved_at DESC"
    ))
    return {row.uploaded_to: row for row in rows}


def _rows(conn: sa.Connection, table: str) -> int | None:
    """How many rows the table has, or None if it isn't there yet."""
    if table not in set(sa.inspect(conn).get_table_names()):
        return None
    return conn.scalar(sa.text(f'SELECT count(*) FROM "{table}"'))
