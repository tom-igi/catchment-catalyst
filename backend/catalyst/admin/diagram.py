"""The facts behind the admin page's diagram of every table.

`model` gathers them: every table and column from schema.yaml (each table's
`title`, `description` and `filled_by`, each column's `description` and
`example`), plus the sections (the blocks the diagram's rows are grouped in),
where each downloaded table comes from (with its web page and command), what
goes where on the way in (its mapping: which of the file's or download's
columns goes into which of the table's, with a downloaded table's example),
where each table is shown on the dashboards and the extra links from
diagram.yaml, and each source file (catalyst.importers.inputs) with the tables it
fills and the columns it reads. The admin page adds the row counts and the
uploads, and templates/home.html draws the diagram from them. (A source file's
or Excel table's example is made from its last approved file: examples.py.)

The tables in `left_off` (the admin page's own records) aren't on the page.

It's made each time the page is opened, so it always matches the schema.yaml
the admin page is running. When you add a table filled by an importer, add it
under `filled` in diagram.yaml, or the page can't say where it comes from.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import sqlalchemy as sa
import yaml
from geoalchemy2 import Geometry
from sqlalchemy.dialects import postgresql

from catalyst.db.schema import CATCHMENT_REFERENCE, LOCATION_REFERENCE, Schema, load_schema
from catalyst.importers import inputs

DIAGRAM_FILE = Path(__file__).with_name("diagram.yaml")
FILLS = {"api", "input", "excel", "command", "admin"}
MAP_SHAPES = {
    "POINT": "Map point", "MULTIPOINT": "Map points",
    "LINESTRING": "Map line", "MULTILINESTRING": "Map line",
    "POLYGON": "Map area", "MULTIPOLYGON": "Map area",
}
DEFAULTS = {"now()": "the current time", "true": "Yes", "false": "No"}
WORDS = {"id": "ID", "ea": "EA", "url": "URL", "ha": "(ha)", "km": "(km)", "ids": "IDs"}
PLURALS = {"Text": "text", "Whole number": "whole numbers", "Number": "numbers", "Date": "dates",
           "Date and time": "dates and times", "Yes / No": "yes / no values", "ID code": "ID codes"}
SENTENCE_END = re.compile(r"(?<!e\.g)(?<!i\.e)\.\s")  # not the dot in "e.g. " or "i.e. "
# What one row of a table can be about (a section's `about` in diagram.yaml), and the table such a row links to:
# a location's rows link to Locations, a catchment's to Catchments, and the rest are about everything.
ABOUT = {"location": LOCATION_REFERENCE, "catchment": CATCHMENT_REFERENCE, "everything": None}


@dataclass
class Section:
    """A block of the diagram's rows: what each of its tables' rows is about, and its tables, its own first, then its
    subgroups' (each a title and its tables)."""
    title: str
    description: str
    tables: list[sa.Table]
    subgroups: list[tuple[str, list[str]]] = field(default_factory=list)
    about: str | None = None

    def subgroup(self, name: str) -> str | None:
        return next((title for title, names in self.subgroups if name in names), None)


def model(schema: Schema | None = None, counts: dict[str, int] | None = None,
          diagram_file: Path = DIAGRAM_FILE) -> dict:
    """Every table, its columns, how it's filled and what it links to. `counts` is each table's number of rows, if known."""
    schema = schema or load_schema()
    config = yaml.safe_load(Path(diagram_file).read_text(encoding="utf-8"))
    filled = config.get("filled") or {}
    tables = schema.metadata.tables
    unknown = [name for name in filled if name not in tables]
    if unknown:
        raise ValueError(f"The `filled` list in diagram.yaml has {', '.join(unknown)}, which isn't in schema.yaml")
    problems = inputs.check(schema)
    if problems:
        raise ValueError(" ".join(problems))

    left_off = _left_off(schema, config.get("left_off") or [])
    sections = _sections(schema, config, left_off)
    shown = _dashboard(schema, config.get("dashboard") or {})
    return {
        "sections": [
            {"title": s.title, "description": s.description, "about": s.about, "tables": [t.name for t in s.tables],
             "subgroups": [{"title": title, "tables": names} for title, names in s.subgroups]}
            for s in sections
        ],
        "tables": [
            {**_table(t, schema, s.title, filled.get(t.name) or {}, shown.get(t.name, []), (counts or {}).get(t.name)),
             "subgroup": s.subgroup(t.name), "main": _is_main(t), "mapping": _mapping(t, filled.get(t.name) or {})}
            for s in sections for t in s.tables
        ],
        "links": [l for l in _links(schema, config.get("links") or []) if not {l["from"], l["to"]} & left_off],
        "inputs": [_input(source) for source in inputs.INPUTS.values() if source.name in schema.input_tables.values()],
    }


def _input(source: inputs.Input) -> dict:
    """A source file: where it comes from and what's read from it (what goes where is on each table)."""
    return {
        "name": source.name,
        "title": source.title,
        "provider": source.provider,
        "url": source.url,
        "file": source.file,
        "sheet": source.sheet,
        "headings": list(source.headings),
        "more_sheets": [{"sheet": name, "headings": list(headings)} for name, headings in source.more_sheets.items()],
        "tables": source.tables,
    }


EXCEL_MAPPING = ("The file is laid out like the table, so each column goes straight into the column with the same "
                 "name. The upload is only checked for its column names, each value's type, and rows that are there twice.")


def _mapping(table: sa.Table, filled: dict) -> dict | None:
    """What goes where on the way into a table: which of the file's (or download's) columns go into which of the
    table's (`rows`, each `from` → `to`, and `how` where it's changed on the way), with a downloaded table's
    example. An Excel table's file is in its own layout, so it has no rows. None for a table no data comes into
    (e.g. Locations)."""
    fill = table.info.get("filled_by")
    if fill == "input":
        source = inputs.INPUTS[table.info["input"]]
        return {
            "kind": "input", "about": None, "file": source.file, "sheet": source.table_sheet(table.name),
            "rows": [
                {"from": list(step.inputs), "to": list(step.columns), "how": step.text}
                for step in source.table_steps(table.name)
            ],
        }
    if fill == "api":
        return {
            "kind": "api", "about": _plain(filled.get("input")) or None, "file": None, "sheet": None,
            "rows": _api_rows(table, filled.get("mapping")),
            "example": _api_example(table, filled.get("example")),
        }
    if fill == "excel":
        return {"kind": "excel", "about": EXCEL_MAPPING, "file": None, "sheet": None, "rows": []}
    return None


def _api_rows(table: sa.Table, mapping) -> list[dict]:
    """A downloaded table's mapping from diagram.yaml: each `heading: column`, or `from`, `to` and `how`."""
    problem = f"The `filled` list in diagram.yaml gives {table.name} a mapping"
    if mapping is None:
        return []
    if not isinstance(mapping, list):
        raise ValueError(f"{problem} that isn't a list (each `heading: column`, or `from`, `to` and `how`)")
    rows = []
    for entry in mapping:
        if isinstance(entry, dict) and "to" in entry and set(entry) <= {"from", "to", "how"}:
            row = {"from": _names(entry.get("from")), "to": _names(entry["to"]), "how": entry.get("how") or ""}
        elif isinstance(entry, dict) and len(entry) == 1:
            (heading, column), = entry.items()
            row = {"from": _names(heading), "to": _names(column), "how": ""}
        else:
            raise ValueError(f"{problem} with {entry}, which isn't `heading: column`, or `from`, `to` and `how`")
        if not row["to"] or not isinstance(row["how"], str):
            raise ValueError(f"{problem} with {entry}, which needs a column to go `to`, and `how` as a sentence")
        if unknown := [name for name in row["to"] if name not in table.columns]:
            raise ValueError(f"{problem} into {', '.join(unknown)}, which isn't one of its columns in schema.yaml")
        rows.append(row)
    return rows


def _names(value) -> list[str]:
    """A heading or column, or a list of them, as a list of names."""
    if value is None:
        return []
    return [str(v) for v in value] if isinstance(value, list) else [str(value)]


def _api_example(table: sa.Table, example) -> dict | None:
    """A downloaded table's example from diagram.yaml: a few rows of the download (`in`), and the same rows in the
    table (`out`), each as {columns, rows}, as a source file's are (examples.py). The mapping shows the first row's
    values."""
    if example is None:
        return None
    problem = f"The `filled` list in diagram.yaml gives {table.name} an example"
    if not isinstance(example, dict) or set(example) - {"about", "in", "out"}:
        raise ValueError(f"{problem} that isn't `about`, `in` and `out`")
    shown = {}
    for side in ("in", "out"):
        rows = example.get(side)
        if not isinstance(rows, list) or not rows or not all(isinstance(row, dict) for row in rows):
            raise ValueError(f"{problem} without `{side}`: a list of rows, each a column's name and its value")
        columns = list(dict.fromkeys(name for row in rows for name in row))
        if side == "out" and (unknown := [name for name in columns if name not in table.columns]):
            raise ValueError(f"{problem} with {', '.join(unknown)}, which isn't one of its columns in schema.yaml")
        shown[side] = {"columns": columns, "rows": [[row.get(name) for name in columns] for row in rows]}
    return {"about": str(example.get("about") or ""), **shown}


def _left_off(schema: Schema, names) -> set[str]:
    """The tables diagram.yaml's `left_off` leaves off the page."""
    if not isinstance(names, list) or (unknown := [name for name in names if name not in schema.metadata.tables]):
        raise ValueError(f"The `left_off` list in diagram.yaml should list tables in schema.yaml, not {names}")
    if data := [name for name in names if name in schema.data_tables]:
        raise ValueError(f"The `left_off` list in diagram.yaml has {', '.join(data)}, a data table, which is always on the page")
    return set(names)


def _sections(schema: Schema, config: dict, left_off: set[str] = frozenset()) -> list[Section]:
    """The sections from diagram.yaml, with every table in exactly one, except those left off. A table that isn't
    in one goes in a last section, Other tables."""
    tables = schema.metadata.tables
    on_page = [name for name in tables if name not in left_off]
    sections, placed = [], set()
    for entry in config.get("sections") or []:
        title, about = entry["title"], entry.get("about")
        if about not in ABOUT:
            raise ValueError(f"catalyst/admin/diagram.yaml should say what the section {title}'s rows are about: "
                             f"about: {', '.join(ABOUT)}")
        subgroups = [(group["title"], list(group["tables"])) for group in entry.get("subgroups") or []]
        names = list(entry.get("tables") or []) + [name for _, group in subgroups for name in group]
        unknown = [name for name in names if name not in on_page]
        if unknown:
            raise ValueError(f"catalyst/admin/diagram.yaml lists {', '.join(unknown)}, which isn't a table on the page")
        if twice := [name for i, name in enumerate(names) if name in placed or name in names[:i]]:
            raise ValueError(f"catalyst/admin/diagram.yaml lists {', '.join(twice)} in more than one section")
        for name in names:
            if (actual := _about(tables[name])) != about:
                raise ValueError(f"catalyst/admin/diagram.yaml puts {name} in {title}, but each of its rows is about "
                                 f"{_about_words(actual)}, not {_about_words(about)}")
        sections.append(Section(title, entry["description"], [tables[name] for name in names], subgroups, about))
        placed.update(names)
    others = [tables[name] for name in on_page if name not in placed]
    if others:
        sections.append(Section("Other tables", "Tables not yet given a section in catalyst/admin/diagram.yaml.", others))
    return [s for s in sections if s.tables]


def _about(table: sa.Table) -> str:
    """What one row of the table is about (see ABOUT): what it links to, or what it is (Locations, Catchments)."""
    for about, reference in ABOUT.items():
        if reference and (table.name == reference.split(".")[0] or any(
                fk.target_fullname == reference for column in table.columns for fk in column.foreign_keys)):
            return about
    return "everything"


def _is_main(table: sa.Table) -> bool:
    """Whether it's the table a block's other rows are about: Locations or Catchments (drawn first, and darker)."""
    return any(reference and table.name == reference.split(".")[0] for reference in ABOUT.values())


def _about_words(about: str) -> str:
    return about if about == "everything" else "a " + about


def _dashboard(schema: Schema, pages) -> dict[str, list[dict]]:
    """Where each table is shown on the dashboards: table name -> [{page, panels}], in the dashboards' order."""
    if not isinstance(pages, dict) or not all(isinstance(panels, dict) for panels in pages.values()):
        raise ValueError("The `dashboard` list in diagram.yaml should list each page, then each panel on it and its table(s)")
    shown: dict[str, dict[str, list[str]]] = {}  # table name -> page -> its panels
    for page, panels in pages.items():
        for panel, names in panels.items():
            for name in names if isinstance(names, list) else [names]:
                if name not in schema.metadata.tables:
                    raise ValueError(
                        f"The `dashboard` list in diagram.yaml gives {page}'s {panel} panel the table {name}, "
                        "which isn't in schema.yaml"
                    )
                shown.setdefault(name, {}).setdefault(str(page), []).append(str(panel))
    return {name: [{"page": page, "panels": panels} for page, panels in by_page.items()] for name, by_page in shown.items()}


def _table(table: sa.Table, schema: Schema, section: str, filled: dict, dashboard: list[dict], rows: int | None) -> dict:
    fill = table.info.get("filled_by") or filled.get("how") or "command"
    if fill not in FILLS:
        raise ValueError(f"{table.name}: how it's filled must be one of {', '.join(sorted(FILLS))}, not {fill}")
    url = filled.get("url")
    if url is not None and not str(url).startswith("https://"):
        raise ValueError(f"The `filled` list in diagram.yaml gives {table.name} the web page {url}, which should start with https://")
    key = list(table.primary_key.columns)
    return {
        "name": table.name,
        "title": _title(table),
        "description": _plain(table.comment),
        "summary": _first_sentence(_plain(table.comment)),
        "kind": "data" if table.name in schema.data_tables else "core",
        "section": section,
        "fill": fill,  # api, input, excel, command or admin
        "input": table.info.get("input"),  # for `filled_by: input`, the source file it's worked out from
        "source": filled.get("source"),
        "url": url,  # the source's web page
        "command": f"docker compose run --rm {filled['command']}" if filled.get("command") else None,
        "note": filled.get("note"),
        "dashboard": dashboard,  # where it's shown on the dashboards: [{page, panels}]
        "rows": rows,
        "one_row_per": [_label(c) for c in key] if len(key) > 1 else None,
        "columns": [_column(c, len(key)) for c in table.columns],
    }


def _column(column: sa.Column, key_size: int) -> dict:
    links_to = [fk.column.table.name for fk in column.foreign_keys]
    default = None
    if column.server_default is not None and column.identity is None:
        text = getattr(column.server_default.arg, "text", str(column.server_default.arg))
        default = DEFAULTS.get(text, text)
    return {
        "name": column.name,
        "label": _label(column),
        "type": _type_label(column.type),
        "meaning": _plain(column.comment) or ("The catchment this row belongs to" if _is_catchment_id(column) and links_to else ""),
        "examples": [_example(v) for v in _examples(column)],
        "key": bool(column.primary_key),
        "unique_id": bool(column.primary_key and key_size == 1),
        "required": not column.nullable and column.identity is None,
        "automatic": column.identity is not None,
        "no_duplicates": bool(column.unique),
        "default": default,
        "links_to": links_to[0] if links_to else None,
        "catchment_id": _is_catchment_id(column),
    }


def _links(schema: Schema, extra: list[dict]) -> list[dict]:
    """Every link between tables: `id` (checked by the database), `list` (a list of IDs) or `name` (a table's name)."""
    tables = schema.metadata.tables
    links = [
        {"from": t.name, "column": c.name, "to": fk.column.table.name, "kind": "id", "required": not c.nullable}
        for t in tables.values() for c in t.columns for fk in c.foreign_keys
    ]
    groups = {"data tables": list(schema.data_tables), "excel tables": list(schema.excel_tables)}
    for entry in extra:
        table_name, _, column_name = entry["from"].partition(".")
        if table_name not in tables or column_name not in tables[table_name].columns:
            raise ValueError(f"The `links` list in diagram.yaml has {entry['from']}, which isn't in schema.yaml")
        column = tables[table_name].columns[column_name]
        for target in groups.get(entry["to"], [entry["to"]]):
            if target not in tables:
                raise ValueError(f"The `links` list in diagram.yaml links to {target}, which isn't in schema.yaml")
            kind = "list" if isinstance(column.type, sa.ARRAY) else "name"
            links.append({"from": table_name, "column": column_name, "to": target, "kind": kind, "required": not column.nullable})
    return links


def _is_catchment_id(column: sa.Column) -> bool:
    return f"{column.table.name}.{column.name}" == CATCHMENT_REFERENCE or any(
        fk.target_fullname == CATCHMENT_REFERENCE for fk in column.foreign_keys
    )


def _type_label(t) -> str:
    if isinstance(t, sa.ARRAY):
        item = _type_label(t.item_type)
        return f"List of {PLURALS.get(item, item.lower())}"
    if isinstance(t, Geometry):
        return MAP_SHAPES.get(t.geometry_type.upper(), "Map shape")
    if isinstance(t, sa.Boolean):
        return "Yes / No"
    if isinstance(t, sa.Integer):
        return "Whole number"
    if isinstance(t, sa.Numeric):
        return "Number"
    if isinstance(t, sa.DateTime):
        return "Date and time"
    if isinstance(t, sa.Date):
        return "Date"
    if isinstance(t, postgresql.JSONB):
        return "Settings"
    if isinstance(t, sa.LargeBinary):
        return "File"
    return "Text"


def _label(column: sa.Column) -> str:
    if _is_catchment_id(column):
        return "Catchment ID"
    words = [WORDS.get(w, w) for w in column.name.split("_")]
    label = " ".join(words)
    return label[0].upper() + label[1:]


def _title(table: sa.Table) -> str:
    return table.info.get("title") or table.name.replace("_", " ").capitalize()


def _examples(column: sa.Column) -> list:
    """A column's example values from schema.yaml, one for each example row (a single value is one row)."""
    value = column.info.get("example")
    return value if isinstance(value, list) else [] if value is None else [value]


def _example(value) -> str:
    if value is None:
        return "–"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    return str(value)


def _plain(text: str | None) -> str:
    """Text from schema.yaml without its `code` marks, which the page shows as plain text."""
    return (text or "").replace("`", "")


def _first_sentence(text: str) -> str:
    parts = SENTENCE_END.split(text, maxsplit=1)
    return parts[0] + "." if len(parts) > 1 else text
