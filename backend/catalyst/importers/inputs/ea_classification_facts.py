"""The EA's classification facts: EA Facts.

The EA's classification facts for every waterbody (North Devon WB
Classification Facts Data.xlsx, "Classification Data" sheet): a row per fact
per monitoring site per year, such as a site's fish EQR, its phosphate
reading, or the waterbody's Good/Moderate boundary for phosphate. The original
Power BI dashboard read it as the "EA Classification Data" query, for its EA
Data page.

The facts are kept as the EA sends them, but only those a measure in EA
Measures uses: its values (e.g. the Fish EQRs), and the boundaries its
thresholds are read from (e.g. "Good/Moderate Boundary - mg/l" for
Phosphate). The rest (mostly single chemicals) isn't shown anywhere. Each
measure's values, thresholds and statuses, and the ranking, are worked out
from them when the dashboards are published (catalyst.publish.figures).

So EA Measures must be filled before this file is uploaded, and if a measure
is added that reads other facts, this file uploaded again.
"""

from __future__ import annotations

from typing import Any

from catalyst import rules as rules_tables
from catalyst.importers.excel import FileRow

from .common import Input, SourceRow, Step

SHEET = "Classification Data"
ID, YEAR, ITEM, FACT, CODE, SET_TYPE, VALUE, SITE, FACT_SET = (
    "WATERBODY_ID", "CAL_YEAR", "CLASS_ITEM_NAME", "FACT_NAME", "FACT_CODE", "SET_TYPE_NAME", "FACTVALUE", "SITE_ID",
    "FACT_SET_UID",
)
TABLE = "ea_facts"


def _number(value: Any) -> float | None:
    """A fact's value as a number, or None (the original's FACT_VALUE_NUM: VALUE(), or blank if it isn't one)."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number and abs(number) != float("inf") else None


def _whole(value: Any) -> int | None:
    number = _number(value)
    return int(number) if number is not None and number.is_integer() else None


def _text(value: Any) -> str | None:
    """Text as it is; a whole number (e.g. a SITE_ID read as a number) without its .0."""
    if value is None:
        return None
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def work_out(rows: list[SourceRow], problems: list[str], notes: list[str], rules: rules_tables.Rules) -> dict[str, list[FileRow]]:
    if not rules.measures:
        problems.append("EA Measures is empty, so none of the facts would be kept. Fill it on the admin page first.")
        return {}
    facts, copies, not_numbers = [], {}, 0
    for row in rows:
        cells = row.cells
        fact = {"class_item": cells.get(ITEM), "fact_name": cells.get(FACT), "fact_code": cells.get(CODE),
                "set_type": cells.get(SET_TYPE)}
        if not any(rules_tables.picks(m, fact) or rules_tables.boundary_level(m, fact) for m in rules.measures):
            continue
        value = _number(cells.get(VALUE))
        if value is None:
            not_numbers += 1
            continue
        year, fact_set = _whole(cells.get(YEAR)), _whole(cells.get(FACT_SET))
        site, code = _text(cells.get(SITE)), _text(cells.get(CODE))
        wrong = [f"{YEAR} {cells.get(YEAR)!r} isn't a year" if year is None else None,
                 f"{FACT_SET} {cells.get(FACT_SET)!r} isn't a whole number" if fact_set is None else None,
                 f"{SITE} is empty" if site is None else None, f"{CODE} is empty" if code is None else None]
        if any(wrong):
            problems.append(f"{row.where}: {'; '.join(w for w in wrong if w)}.")
            continue
        key = (row.catchment_id, str(fact["class_item"]), year, site, fact_set, code)
        copies[key] = copies.get(key, 0) + 1
        facts.append(FileRow(row.line, {
            "catchment_id": row.catchment_id, "class_item": key[1], "year": year, "site_id": site, "fact_set": fact_set,
            "fact_code": code, "copy": copies[key], "fact_name": _text(fact["fact_name"]),
            "set_type": _text(fact["set_type"]), "value": value,
        }))
    if not_numbers:
        notes.append(f"{not_numbers:,} of the facts a measure uses aren't numbers (e.g. blank), so they're left out, as "
                     "they were on the original.")
    twice = sum(1 for n in copies.values() if n > 1)
    if twice:
        notes.append(f"{twice:,} of the facts are in the file twice (differing only in their explanation). Both are "
                     "kept, as both counted on the original.")
    return {TABLE: facts}


EA_CLASSIFICATION_FACTS = Input(
    name="ea_classification_facts",
    title="EA classification facts",
    provider="The EA, who send the classification facts for each waterbody on request",
    file="North Devon WB Classification Facts Data.xlsx",
    sheet=SHEET,
    headings=(ID, YEAR, ITEM, FACT, CODE, SET_TYPE, VALUE, SITE, FACT_SET),
    waterbody_heading=ID,
    by_id=True,
    one_row_each=False,
    query="EA Classification Data",
    match="Relationship EA Classification Data[WATERBODY_NAME] to Waterbody Lookup[water_body_name]",
    steps={TABLE: (
        Step(
            ("class_item", "year", "site_id", "fact_set", "fact_code", "fact_name", "set_type"),
            (ITEM, YEAR, SITE, FACT_SET, CODE, FACT, SET_TYPE),
            "As they are, for the facts a measure in EA Measures uses: its values (e.g. the Fish EQRs), and the "
            "boundaries its thresholds are read from (e.g. Good/Moderate Boundary - mg/l for Phosphate). The rest "
            "(mostly single chemicals) is left out.",
            "EA Classification Data, as filtered by the DAX measures FishValue2016 … and AmmoniaHigh …",
        ),
        Step(
            ("copy",), (),
            "1, or 2 for the second of two facts the file has twice (they differ only in their explanation, "
            "FACT_INFO_TEXT). Both count, as they did on the original.",
            "EA Classification Data (both rows)",
        ),
        Step(
            ("value",), (VALUE,),
            "As a number. A fact that isn't one (e.g. blank) is left out, as the original's didn't count.",
            "EA Classification Data[FACT_VALUE_NUM] (VALUE(FACTVALUE))",
        ),
    )},
    work_out=work_out,
    uses_rules=True,
)
