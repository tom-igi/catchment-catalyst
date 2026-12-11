"""The once-only move to storing data, with the figures worked out when publishing (catalyst.importers.store_data)."""

import shutil

import sqlalchemy as sa

from catalyst import rules
from catalyst.admin import uploads
from catalyst.db import load_schema
from catalyst.db.sync import apply_changes, plan_changes
from catalyst.importers import excel, inputs, store_data

from .test_import_catchments import EAST_OKEMONT, FIXTURES, WEST_OKEMENT
from .test_inputs import ABBEY_ROW, apha_file

SCHEMA = load_schema()


def old_database(engine):
    """A database as it was before: Livestock with its density ratings, Livestock Pressure, and an approved APHA
    upload of a file with West Okement's row, its tables filled the old way."""
    apply_changes(engine, SCHEMA)
    data = apha_file(("West Okement",) + ABBEY_ROW[1:])
    with engine.begin() as conn:
        for catchment_id, name in [(WEST_OKEMENT, "West Okement"), (EAST_OKEMONT, "East Okemont River")]:
            conn.execute(sa.text("INSERT INTO catchments (id, name, waterbody_type) VALUES (:id, :name, 'River')"),
                         {"id": catchment_id, "name": name})
        conn.execute(sa.text("ALTER TABLE livestock ADD COLUMN density_rating text"))
        conn.execute(sa.text("CREATE TABLE livestock_pressure (catchment_id text PRIMARY KEY, pressure text)"))
        conn.execute(sa.text(f"INSERT INTO livestock_pressure VALUES ('{WEST_OKEMENT}', 'Medium')"))
        conn.execute(sa.text(f"INSERT INTO livestock VALUES ('{WEST_OKEMENT}', 'Pigs', 1, NULL, 2, 'Low')"))
        upload_id = uploads.create(conn, SCHEMA, "apha_livestock", "APHA.xlsx", data, "tom", 1, {})
        uploads.approve(conn, SCHEMA, upload_id, {}, source_file=True)
        conn.execute(sa.text("INSERT INTO habitat_land_use VALUES (:id, 'Woodland', 5)"), {"id": WEST_OKEMENT})
    return engine


def rows(engine, sql):
    with engine.connect() as conn:
        return [tuple(r) for r in conn.execute(sa.text(sql))]


def test_the_preview_says_what_will_happen(engine):
    lines = store_data.preview(old_database(engine), SCHEMA)
    assert any("drop table livestock_pressure" in line for line in lines)
    assert "Rules tables to fill with the original's rules: " + ", ".join(rules.TABLES) in lines
    assert "Read again: APHA livestock data: APHA.xlsx (upload 1)" in lines
    # A source file with no approved upload: its rows are deleted, so it's said, with how many.
    assert ("NOT read again: Natural England habitats has no approved upload. Its tables will be empty until its file is "
            "uploaded on the admin page, so the rows in habitat_land_use (1 rows) now will be deleted.") in lines


def test_the_move_empties_and_refills_the_tables_and_fills_the_rules(engine, tmp_path, monkeypatch):
    old_database(engine)
    # The catchments importer's kept pages, for the names of the waterbodies up and downstream.
    (tmp_path / "catchments" / "2026-10-29_143808" / WEST_OKEMENT).mkdir(parents=True)
    shutil.copy(FIXTURES / f"{WEST_OKEMENT}.html", tmp_path / "catchments" / "2026-10-29_143808" / WEST_OKEMENT / "page.html")
    monkeypatch.setenv("RAW_FILES_DIR", str(tmp_path))
    done = store_data.run(engine, SCHEMA)

    assert not plan_changes(engine, SCHEMA).changes  # the database matches schema.yaml
    assert rows(engine, "SELECT to_regclass('livestock_pressure') IS NULL") == [(True,)]
    # Read again from its last approved file, the new way.
    assert rows(engine, "SELECT livestock, number FROM livestock ORDER BY 1") == [
        ("Beef cattle", 635), ("Dairy cattle", 1245), ("Pigs", 248), ("Poultry", 15422), ("Sheep", 974)]
    assert rows(engine, "SELECT count(*) FROM habitat_land_use") == [(0,)]  # no approved upload: empty
    # Each rules table, filled and recorded as an approved upload, so it can be downloaded and changed.
    with engine.connect() as conn:
        loaded = rules.load(conn, SCHEMA)
        recorded = conn.execute(sa.text(
            "SELECT uploaded_to, file_name, uploaded_by, status FROM uploads WHERE id > 1 ORDER BY id")).all()
        rating_bands = uploads.file(conn, SCHEMA, 2)
    assert loaded.band("Livestock", None, 12_000) == "Medium"
    assert [tuple(r) for r in recorded] == [
        ("rating_bands", "Rating Bands (the original's).xlsx", "store-data", "approved"),
        ("rating_values", "Rating Values (the original's).xlsx", "store-data", "approved"),
        ("livestock_factors", "Livestock Factors (the original's).xlsx", "store-data", "approved"),
        ("ea_measures", "EA Measures (the original's).xlsx", "store-data", "approved"),
        ("ranking_points", "Ranking Points (the original's).xlsx", "store-data", "approved"),
        ("apha_livestock", "APHA.xlsx", "store-data", "approved"),
    ]
    assert len(excel.read_upload(SCHEMA.metadata.tables["rating_bands"], rating_bands)) == len(rules.STARTING_ROWS["rating_bands"])
    assert rows(engine, f"SELECT neighbour_names FROM catchments WHERE id = '{WEST_OKEMENT}'") == [({"GB108050008110": "Middle River Okement"},)]
    assert rows(engine, f"SELECT neighbour_names FROM catchments WHERE id = '{EAST_OKEMONT}'") == [(None,)]  # no page kept
    assert "Named the waterbodies up and downstream of 1 catchment(s), from their EA pages." in done

    # Run again, it changes no rules, and reads the files again to the same rows.
    done = store_data.run(engine, SCHEMA)
    assert "rating_bands already has rows: left as it is." in done
    assert rows(engine, "SELECT count(*) FROM livestock") == [(5,)]


def test_every_input_whose_tables_change_is_read_again():
    assert set(store_data.CHANGED) <= set(inputs.INPUTS)
    assert list(store_data.CHANGED)[-1] == "ea_classification_facts"  # after the rules it reads
    assert not set(store_data.OLD_TABLES) - {"waterbody_figures", "livestock", "habitat_land_use", "sewerage_improvements"} \
        & set(SCHEMA.metadata.tables)  # the rest are gone
