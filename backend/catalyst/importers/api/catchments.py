"""Import catchments from the EA's Catchment Data Explorer.

Everything in the catchments table comes from here, so it never mixes EA data
with anything entered by hand:

- the waterbody's shapefile (API): its details, catchment boundary and river line;
- the waterbody's web page: its river length and upstream/downstream waterbodies,
  which the API doesn't provide;
Its area isn't kept: it's worked out from the boundary where it's needed
(`area_ha`), and matches the EA's own figure.
"""

from __future__ import annotations

import io
import json
import re
import zipfile
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Callable

import shapefile
import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import insert

from catalyst.db import Schema

from .common import ImportProblem, run_folder
from .ea_api import EAClient, EAError

BNG = 27700  # British National Grid, used by the EA's shapefiles
WGS84 = 4326  # latitude/longitude, used by web maps
ID_RE = re.compile(r"^GB[0-9A-Z]{6,20}$")
LIST_EXAMPLE = '{"management_catchments": [3062], "catchments": ["GB108050008080"]}'

# Shapefile field -> catchments column
DETAIL_FIELDS = {
    "WB_NAME": "name",
    "WB_CAT": "waterbody_type",
    "RBD_ID": "river_basin_district_id",
    "RBD_NAME": "river_basin_district",
    "MANCAT_ID": "management_catchment_id",
    "MNCAT_NAME": "management_catchment",
    "OPCAT_ID": "operational_catchment_id",
    "OPCAT_NAME": "operational_catchment",
    "hydromorph": "hydromorphological_designation",
}
ID_COLUMNS = {"river_basin_district_id", "management_catchment_id", "operational_catchment_id"}


@dataclass
class Catchment:
    id: str
    details: dict  # catchments column -> value, from the shapefile
    river_length_km: float
    boundary: dict  # GeoJSON geometry, in British National Grid
    river_line: dict  # GeoJSON geometry, in British National Grid
    upstream: list[tuple[str, str]]  # (waterbody ID, name)
    downstream: list[tuple[str, str]]
    raw_files: dict[str, bytes]  # exactly as downloaded, kept for the record

    @property
    def name(self) -> str:
        return self.details["name"]


@dataclass
class CatchmentList:
    """What to import: single catchments, and management catchments (all their rivers)."""
    ids: list[str]
    management_catchments: list[int]


def read_catchment_list(path: Path) -> CatchmentList:
    """Read the JSON file listing which catchments to import."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ImportProblem(f"{path} doesn't exist") from None
    except json.JSONDecodeError as e:
        raise ImportProblem(f"{path} is not valid JSON: {e}") from None
    if (
        not isinstance(data, dict)
        or not set(data) <= {"description", "catchments", "management_catchments"}
        or not all(isinstance(data.get(key, []), list) for key in ("catchments", "management_catchments"))
        or not (data.get("catchments") or data.get("management_catchments"))
    ):
        raise ImportProblem(f"{path} should look like {LIST_EXAMPLE} (either list can be left out)")
    ids = data.get("catchments", [])
    bad = [str(i) for i in ids if not isinstance(i, str) or not ID_RE.match(i)]
    if bad:
        raise ImportProblem(f"{path}: these aren't catchment IDs: {', '.join(bad)}")
    management = data.get("management_catchments", [])
    bad = [str(i) for i in management if not isinstance(i, int) or isinstance(i, bool) or i <= 0]
    if bad:
        raise ImportProblem(f"{path}: these aren't management catchment IDs (numbers, e.g. 3062): {', '.join(bad)}")
    repeated = sorted({str(i) for i in ids + management if (ids + management).count(i) > 1})
    if repeated:
        raise ImportProblem(f"{path}: listed more than once: {', '.join(repeated)}")
    return CatchmentList(ids, management)


def rivers_in(management_catchment_id: int, client: EAClient) -> list[tuple[str, str]]:
    """The (ID, name) of every river waterbody in a management catchment. Only rivers
    can be imported for now: lakes and others are left out."""
    data = client.management_catchment(management_catchment_id)
    rivers = {}
    for feature in data.get("features", []):
        properties = feature.get("properties", {})
        kind = (properties.get("water-body-type") or {}).get("string")
        if kind == "River" and ID_RE.match(properties.get("id") or ""):
            rivers[properties["id"]] = properties.get("name") or ""
    if not rivers:
        raise ImportProblem(f"the EA lists no river waterbodies in management catchment {management_catchment_id}")
    return sorted(rivers.items(), key=lambda item: item[1])


def fetch(
    ids: list[str],
    client: EAClient,
    progress: Callable[[Catchment], None] = lambda c: None,
) -> tuple[list[Catchment], list[str]]:
    """Download and check every catchment. Returns (catchments, problems)."""
    found, problems = [], []
    for waterbody_id in ids:
        try:
            catchment = fetch_one(waterbody_id, client)
        except (EAError, ImportProblem) as e:
            problems.append(f"{waterbody_id}: {e}")
            continue
        found.append(catchment)
        progress(catchment)
    return found, problems


def fetch_one(waterbody_id: str, client: EAClient) -> Catchment:
    shapefile_zip = client.waterbody_shapefile(waterbody_id)
    page = client.waterbody_page(waterbody_id)
    details, boundary, river_line = read_shapefile(waterbody_id, shapefile_zip)
    length_km, upstream, downstream = read_page(waterbody_id, page)
    return Catchment(
        id=waterbody_id,
        details=details,
        river_length_km=length_km,
        boundary=boundary,
        river_line=river_line,
        upstream=upstream,
        downstream=downstream,
        raw_files={"shapefile.zip": shapefile_zip, "page.html": page.encode("utf-8")},
    )


# --- The shapefile ---------------------------------------------------------

def read_shapefile(waterbody_id: str, data: bytes) -> tuple[dict, dict, dict]:
    """Return (details, boundary, river line) from the EA's shapefile .zip."""
    archive = zipfile.ZipFile(io.BytesIO(data))
    layers = [_read_layer(archive, name[:-4], waterbody_id) for name in archive.namelist() if name.endswith(".shp")]
    polygons = [layer for layer in layers if layer["type"] == shapefile.POLYGON]
    lines = [layer for layer in layers if layer["type"] == shapefile.POLYLINE]
    if len(polygons) != 1 or len(lines) != 1:
        raise ImportProblem(
            "the EA's shapefile doesn't have exactly one catchment boundary and one river line. "
            "Only river waterbodies can be imported for now."
        )
    record = polygons[0]["record"]
    missing = [f for f in DETAIL_FIELDS if record.get(f) in (None, "")]
    if missing:
        raise ImportProblem(f"the EA's shapefile is missing {', '.join(missing)}")
    details = {
        column: int(record[field]) if column in ID_COLUMNS else str(record[field]).strip()
        for field, column in DETAIL_FIELDS.items()
    }
    return details, polygons[0]["geometry"], lines[0]["geometry"]


def _read_layer(archive: zipfile.ZipFile, base: str, waterbody_id: str) -> dict:
    files = set(archive.namelist())
    prj = archive.read(f"{base}.prj").decode("latin-1") if f"{base}.prj" in files else ""
    if "British_National_Grid" not in prj and "British National Grid" not in prj:
        raise ImportProblem(f"the EA's shapefile {base} isn't in British National Grid")
    # The .cst file says how the text is encoded.
    encoding = archive.read(f"{base}.cst").decode("ascii").strip() if f"{base}.cst" in files else "latin-1"
    reader = shapefile.Reader(
        shp=io.BytesIO(archive.read(f"{base}.shp")),
        shx=io.BytesIO(archive.read(f"{base}.shx")),
        dbf=io.BytesIO(archive.read(f"{base}.dbf")),
        encoding=encoding,
    )
    rows = reader.shapeRecords()
    if len(rows) != 1:
        raise ImportProblem(f"the EA's shapefile {base} has {len(rows)} rows, expected 1")
    record = rows[0].record.as_dict()
    if record.get("WB_ID") != waterbody_id:
        raise ImportProblem(f"the EA's shapefile is for {record.get('WB_ID')}, not {waterbody_id}")
    return {"type": reader.shapeType, "record": record, "geometry": rows[0].shape.__geo_interface__}


# --- The web page ----------------------------------------------------------

def read_page(waterbody_id: str, html: str) -> tuple[float, list[tuple[str, str]], list[tuple[str, str]]]:
    """Return (river length in km, upstream, downstream) from the waterbody's web page."""
    reader = _PageReader()
    reader.feed(html)
    changed = "The EA may have changed the page, so the importer needs updating."
    if reader.attributes.get("Water Body ID") != [waterbody_id]:
        raise ImportProblem(f"the EA's waterbody page doesn't show the ID {waterbody_id}. {changed}")
    lengths = reader.attributes.get("Length")
    if not lengths:
        raise ImportProblem(f"the EA's waterbody page has no 'Length'. {changed}")
    match = re.fullmatch(r"([\d.,]+)\s*(km|m)", lengths[0])
    if not match:
        raise ImportProblem(f"the EA's waterbody page has a length of '{lengths[0]}', which isn't in km or m")
    length = float(match.group(1).replace(",", ""))
    if match.group(2) == "m":
        length /= 1000
    if reader.sections != {"upstream", "downstream"}:
        raise ImportProblem(f"the EA's waterbody page has no upstream/downstream lists. {changed}")
    return length, _unique(reader.links["upstream"]), _unique(reader.links["downstream"])


class _PageReader(HTMLParser):
    """Picks out the Attributes list and the upstream/downstream links."""

    SECTIONS = {"upstream-water-bodies": "upstream", "downstream-water-bodies": "downstream"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.attributes: dict[str, list[str]] = {}  # label -> values (a label can appear twice)
        self.links: dict[str, list[tuple[str, str]]] = {"upstream": [], "downstream": []}
        self.sections: set[str] = set()
        self._in_attributes = False
        self._span = None  # "label" or "value" while inside an attribute span
        self._label = None
        self._section = None  # "upstream" or "downstream" while inside that list
        self._link_id = None
        self._text = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = (attrs.get("class") or "").split()
        if tag == "ul" and "attribute-grid" in classes:
            self._in_attributes = True
        elif tag == "span" and self._in_attributes:
            self._span = "label" if "font-weight-bold" in classes else "value" if "text-monospace" in classes else None
            self._text = ""
        elif tag == "h2":
            self._section = self.SECTIONS.get(attrs.get("id"))
            if self._section:
                self.sections.add(self._section)
        elif tag == "footer":
            self._section = None
        elif tag == "a" and self._section:
            match = re.search(r"/WaterBody/(GB\w+)$", attrs.get("href") or "")
            self._link_id = match.group(1) if match else None
            self._text = ""

    def handle_endtag(self, tag):
        if tag == "ul":
            self._in_attributes = False
        elif tag == "span" and self._span:
            text = " ".join(self._text.split())
            if self._span == "label":
                self._label = text
            elif self._label:
                self.attributes.setdefault(self._label, []).append(text)
                self._label = None
            self._span = None
        elif tag == "a" and self._link_id:
            self.links[self._section].append((self._link_id, " ".join(self._text.split())))
            self._link_id = None

    def handle_data(self, data):
        if self._span or self._link_id:
            self._text += data


def _unique(links: list[tuple[str, str]]) -> list[tuple[str, str]]:
    return list(dict.fromkeys(links))


# --- Saving ----------------------------------------------------------------

def neighbour_names(upstream: list[tuple[str, str]], downstream: list[tuple[str, str]]) -> dict[str, str]:
    """The waterbodies up and downstream's names, by ID, as the EA's page gives them."""
    return {waterbody_id: name for waterbody_id, name in [*upstream, *downstream] if name}


def area_ha(boundary: sa.ColumnElement) -> sa.ColumnElement:
    """A catchment's area in hectares, from its boundary (stored as latitude/longitude): in square metres on the
    British National Grid, as the EA works it out."""
    return sa.func.ST_Area(sa.func.ST_Transform(boundary, BNG)) / 10_000


def imported_ids(conn: sa.Connection, schema: Schema) -> set[str]:
    """Every catchment in the catchments table."""
    return set(conn.scalars(sa.select(schema.metadata.tables["catchments"].c.id)))


def existing_ids(conn: sa.Connection, schema: Schema, ids: list[str]) -> set[str]:
    table = schema.metadata.tables["catchments"]
    return set(conn.scalars(sa.select(table.c.id).where(table.c.id.in_(ids))))


def save(conn: sa.Connection, schema: Schema, catchments: list[Catchment]) -> None:
    """Add the catchments, or update them if they're already there."""
    table = schema.metadata.tables["catchments"]
    for c in catchments:
        boundary = sa.func.ST_SetSRID(sa.func.ST_GeomFromGeoJSON(json.dumps(c.boundary)), BNG)
        river_line = sa.func.ST_SetSRID(sa.func.ST_GeomFromGeoJSON(json.dumps(c.river_line)), BNG)
        values = {
            "id": c.id,
            **c.details,
            "river_length_km": c.river_length_km,
            "boundary": sa.func.ST_Multi(sa.func.ST_Transform(boundary, WGS84)),
            "river_line": sa.func.ST_Multi(sa.func.ST_Transform(river_line, WGS84)),
            "upstream_ids": [waterbody_id for waterbody_id, _ in c.upstream],
            "downstream_ids": [waterbody_id for waterbody_id, _ in c.downstream],
            "neighbour_names": neighbour_names(c.upstream, c.downstream),
            "imported_at": sa.func.now(),
        }
        statement = insert(table).values(values)
        conn.execute(statement.on_conflict_do_update(
            index_elements=[table.c.id],
            set_={column: statement.excluded[column] for column in values if column != "id"},
        ))


def save_raw_files(catchments: list[Catchment], raw_dir: Path) -> Path:
    """Keep exactly what was downloaded, in a folder for this import run."""
    run_dir = run_folder(raw_dir, "catchments")
    for c in catchments:
        folder = run_dir / c.id
        folder.mkdir(parents=True, exist_ok=True)
        for name, data in c.raw_files.items():
            (folder / name).write_bytes(data)
    return run_dir
