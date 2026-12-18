"""How each panel on the dashboards is worked out from the tables, beside a screenshot of it: the two columns on the
right of the admin page's diagram (Tom, 18 December 2026: "it shows the calculations exactly how you get from the
data tables to the screenshots").

Each panel here (a `View`) has a box in the "How it's worked out" column, in the row of the first table it's worked
out from, with its calculation in a few short lines and a line from each table it uses; and its screenshot in the
"On the dashboard" column: its dashboard page with the panel picked out. Clicking the box shows the calculation step
by step with the real numbers of the waterbody in the screenshot, worked out from the tables as they are now by the
publish step's own code (catalyst.publish.figures), so they're what the dashboard shows after the next publish.

The tables a panel is worked out from are the ones diagram.yaml's `dashboard` list gives it, in that order. The
screenshots are taken by screenshots/take.mjs (see its README), which reads this list from the admin page.

For now there's one, Land Use Data's Habitat and Land Usage: an example for Tom to agree before the rest are done.
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import sqlalchemy as sa
import yaml

from catalyst import rules as rules_tables
from catalyst.db import Schema
from catalyst.publish import collect
from catalyst.publish.figures import HABITAT, HABITAT_COVERAGE, Figures
from catalyst.publish.site import _number as dashboard_number  # the dashboard's own way of showing a number

from .diagram import DIAGRAM_FILE

SCREENSHOTS = Path(__file__).with_name("screenshots")
SCREENSHOTS_FILE = SCREENSHOTS / "screenshots.json"  # what take.mjs took, and when
# The waterbody in every screenshot, and so in every calculation: it has something in every panel.
WATERBODY = "GB108050014340"  # Lower Little River Dart


class NotFound(Exception):
    pass


@dataclass(frozen=True)
class View:
    id: str  # its address on the admin page (#worked-<id>) and its screenshot's name (<id>.webp)
    page: str  # the dashboard page, as diagram.yaml's `dashboard` list names it
    panel: str  # the panel's heading on that page, as the list names it
    path: str  # the page's address in a published location, with {catchment} for the waterbody's ID
    selector: str  # the panel on the page (a CSS selector), picked out on the screenshot
    formulas: tuple[str, ...]  # the calculation in a few short lines, for its box on the diagram
    work_out: Callable[[collect.Location, Figures, dict[str, Any]], dict[str, Any]]  # with one waterbody's numbers


# --- Land Use Data: Habitat and Land Usage ---------------------------------------------------------------

def _habitat(location: collect.Location, figures: Figures, catchment: dict[str, Any]) -> dict[str, Any]:
    rows = figures.habitat(catchment)  # what the dashboard shows, worked out by its own code
    every_row = location.dataset(HABITAT).rows if location.dataset(HABITAT) else {}
    total_ha = math.fsum(row["area_ha"] for row in rows)
    rules = location.rules
    band_rows = [
        [applies_to_name, band["level"], band["comparison"], band["value"]]
        for (rule, applies_to), bands in rules.bands.items() if rule == rules_tables.key(HABITAT_COVERAGE)
        for applies_to_name in [_shown_name(rows, applies_to)] for band in bands
    ]
    every_band = sum(len(bands) for bands in rules.bands.values())

    working = []
    for row in rows:
        bands = _bands(rules, row["habitat"])
        reached = _reached(bands, row["share"])
        working.append([
            row["habitat"], row["area_m2"], row["area_ha"], row["share"],
            " · ".join(_band_words(band) for band in bands) or "None",
            row["relative_coverage"] if reached is None else f"{row['relative_coverage']}: {_reached_words(row['share'], reached)}",
        ])
    total = dashboard_number(total_ha, 2)
    return {
        "inputs": [
            _input(HABITAT, "Habitat & Land Use", f"{catchment['name']}'s rows", ["Habitat", "Area m2"],
                   [[row["habitat"], row["area_m2"]] for row in rows], _count(every_row)),
            _input("rating_bands", "Rating Bands", f"the {HABITAT_COVERAGE} rule's rows", ["Applies to", "Level", "Comparison", "Value"],
                   band_rows, every_band),
        ],
        "steps": [
            {"name": "Area (ha)", "text": "Each habitat's area in m² ÷ 10,000."},
            {"name": "Added up", "text": f"The {len(rows)} habitats' areas added up: {total} ha."},
            {"name": "% of Catchment", "text": f"Each habitat's area (ha) ÷ {total} ha × 100: its share of the habitats "
                                               "mapped, not of the waterbody's own area, so they add up to 100%."},
            {"name": "Relative Coverage", "text": f"The level of the highest band in Rating Bands' {HABITAT_COVERAGE} "
                                                  "for that habitat that its % reaches, or its \"otherwise\" level if it reaches none."},
            {"name": "Rounded", "text": "On the page, the area is to the nearest hectare and the % to 1 decimal place."},
        ],
        "working": {
            "columns": ["Habitat", "Area (m²)", "Area (ha)", "% of Catchment", f"Its bands ({HABITAT_COVERAGE})", "Relative Coverage"],
            "rows": [[r[0], dashboard_number(r[1], 0), dashboard_number(r[2], 2), dashboard_number(r[3], 2), r[4], r[5]]
                     for r in working],
        },
        "dashboard": {
            "columns": ["Habitat Type", "Area (ha)", "% of Catchment", "Relative Coverage"],
            "rows": [[row["habitat"], dashboard_number(row["area_ha"], 0),
                      "" if row["share"] is None else dashboard_number(row["share"], 1) + "%",
                      row["relative_coverage"] or ""] for row in rows],
        },
    }


def _bands(rules: rules_tables.Rules, applies_to: str) -> list[dict[str, Any]]:
    """The bands Rating Bands' rule has for it (or for All), highest first, as rules.band reads them."""
    return (rules.bands.get((rules_tables.key(HABITAT_COVERAGE), rules_tables.key(applies_to)))
            or rules.bands.get((rules_tables.key(HABITAT_COVERAGE), rules_tables.key(rules_tables.ALL))) or [])


def _reached(bands: list[dict[str, Any]], figure: float | None) -> dict[str, Any] | None:
    """The band a figure reaches, as rules.band finds it (it gives only the band's level)."""
    if figure is None:
        return None
    for band in bands:
        if band["comparison"] == "otherwise":
            return band
        if figure > band["value"] or (band["comparison"] == "at or above" and figure == band["value"]):
            return band
    return None


def _band_words(band: dict[str, Any]) -> str:
    if band["comparison"] == "otherwise":
        return f"{band['level']} otherwise"
    return f"{band['level']} {band['comparison']} {dashboard_number(band['value'])}"


def _reached_words(figure: float, band: dict[str, Any]) -> str:
    if band["comparison"] == "otherwise":
        return f"{dashboard_number(figure, 2)} reaches no other band"
    return f"{dashboard_number(figure, 2)} is {band['comparison']} {dashboard_number(band['value'])}"


def _shown_name(rows: list[dict[str, Any]], applies_to: str) -> str:
    """A habitat's name as the data has it (Rating Bands' rules are kept without case)."""
    return next((row["habitat"] for row in rows if rules_tables.key(row["habitat"]) == applies_to), applies_to.capitalize())


# --- The list ----------------------------------------------------------------------------------------------

VIEWS: tuple[View, ...] = (
    View(
        id="land-use-habitat",
        page="Land Use Data",
        panel="Habitat and Land Usage",
        path="land-use/{catchment}/",
        selector="section.habitat",
        formulas=(
            "Area (ha) = area in m² ÷ 10,000",
            "% of Catchment = area ÷ all its habitats' areas × 100",
            f"Relative Coverage: the % against Rating Bands' {HABITAT_COVERAGE}",
        ),
        work_out=_habitat,
    ),
)


def model(schema: Schema, diagram_file: Path = DIAGRAM_FILE, screenshots_file: Path = SCREENSHOTS_FILE) -> list[dict[str, Any]]:
    """Each panel for the admin page: where it is, the tables it's worked out from (from diagram.yaml's `dashboard`
    list), its formulas, and its screenshot if one's been taken."""
    dashboard = yaml.safe_load(Path(diagram_file).read_text(encoding="utf-8")).get("dashboard") or {}
    shots = _screenshots(screenshots_file)
    views = []
    for view in VIEWS:
        tables = (dashboard.get(view.page) or {}).get(view.panel)
        if not tables:
            raise ValueError(f"catalyst/admin/worked.py has {view.page}'s {view.panel}, which diagram.yaml's "
                             "`dashboard` list doesn't have, so it can't say which tables it's worked out from")
        tables = tables if isinstance(tables, list) else [tables]
        if unknown := [name for name in tables if name not in schema.metadata.tables]:
            raise ValueError(f"diagram.yaml gives {view.page}'s {view.panel} the table {', '.join(unknown)}, which isn't in schema.yaml")
        shot = shots.get(view.id)
        views.append({
            "id": view.id, "page": view.page, "panel": view.panel, "tables": tables, "formulas": list(view.formulas),
            "path": view.path.format(catchment=WATERBODY), "selector": view.selector,
            "worked_url": f"/admin/worked/{view.id}",
            "screenshot": {
                "url": f"/admin/screenshots/{shot['file']}", "width": shot.get("width"), "height": shot.get("height"),
                "taken": shots.get("_taken"), "waterbody": shots.get("_waterbody"),
            } if shot else None,
        })
    return views


def _screenshots(screenshots_file: Path) -> dict[str, Any]:
    """What take.mjs took: each view's screenshot by its id, and `_taken` and `_waterbody` for all of them."""
    try:
        taken = json.loads(Path(screenshots_file).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):
        return {}
    shots = {shot["id"]: shot for shot in taken.get("shots") or [] if (SCREENSHOTS / str(shot.get("file"))).is_file()}
    return {**shots, "_taken": taken.get("taken"), "_waterbody": (taken.get("waterbody") or {}).get("name")}


def screenshot(name: str) -> Path:
    """A screenshot's file, by its name in screenshots.json. Raises NotFound for anything else."""
    shots = _screenshots(SCREENSHOTS_FILE)
    if not any(isinstance(shot, dict) and shot.get("file") == name for shot in shots.values()):
        raise NotFound(name)
    return SCREENSHOTS / name


def work_out(conn: sa.Connection, schema: Schema, view_id: str, catchment_id: str = WATERBODY) -> dict[str, Any]:
    """A panel's calculation with a waterbody's real numbers, by the publish step's own code, from the whole location
    it's in (as publishing does: some figures, such as the ranking, depend on the other waterbodies). Raises NotFound
    for a panel or waterbody that isn't there."""
    view = next((v for v in VIEWS if v.id == view_id), None)
    if view is None:
        raise NotFound(view_id)
    row = next((r for r in collect.locations(conn, schema) if catchment_id in (r.catchment_ids or [])), None)
    if row is None:
        raise NotFound(catchment_id)
    location = collect.collect(conn, schema, row)
    catchment = next(c for c in location.catchments if c["id"] == catchment_id)
    return {"waterbody": {"id": catchment_id, "name": catchment["name"]}, "location": location.name,
            "page": view.page, "panel": view.panel, **view.work_out(location, Figures(location), catchment)}


def _input(table: str, title: str, which: str, columns: list[str], rows: list[list[Any]], total: int) -> dict[str, Any]:
    return {"table": table, "title": title, "which": which, "columns": columns, "rows": rows, "total": total}


def _count(rows_by_catchment: dict[Any, list]) -> int:
    return sum(len(rows) for rows in rows_by_catchment.values())
