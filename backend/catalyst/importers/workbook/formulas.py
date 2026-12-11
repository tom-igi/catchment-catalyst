"""Formulas as Excel shows them, and as an Excel file holds them.

Excel shows  =FILTER(APHA[Catchment ID], APHA[Catchment ID]<>"")  and  =B2# + C2#.
Its file holds the same formulas written a little differently:

- the newer functions are marked: _xlfn._xlws.FILTER, _xlfn.XLOOKUP, _xlfn.LET
- a range that spills (B2#) is _xlfn.ANCHORARRAY(B2), with any spaces before it inside the brackets:
  , B2# is ,_xlfn.ANCHORARRAY( B2). (Excel shows the spaces in the wrong places otherwise.)
- the names LET gives are marked: LET(matched, ...) is _xlfn.LET(_xlpm.matched, ...)
- this row of an Excel table, [@Name], is [[#This Row],Name]

`in_file` turns the first into the second, for writing a workbook (XlsxWriter does only some of this), and
`shown` turns it back, for reading one: so a formula can be compared, or shown on the admin page, as
Excel shows it.
"""

from __future__ import annotations

import re
from collections.abc import Iterator

# The functions Excel marks in its files, from XlsxWriter's own list: 2 for _xlfn._xlws., otherwise _xlfn.
from xlsxwriter.worksheet import FUTURE_FUNCTIONS

CELL = re.compile(r"\$?[A-Z]{1,3}\$?\d+")
MARKS = ("_xlfn._xlws.", "_xlfn.", "_xlpm.")
THIS_ROW = "[#This Row],"


def in_file(formula: str) -> str:
    """The formula as an Excel file holds it, from the formula as Excel shows it. Starts with =."""
    tokens = list(_tokens(formula.removeprefix("=")))
    names = _let_names(tokens)
    out: list[str] = []
    for i, (kind, text) in enumerate(tokens):
        after = tokens[i + 1][1] if i + 1 < len(tokens) else ""
        if kind == "name" and after == "(" and text.upper() in FUTURE_FUNCTIONS:
            text = ("_xlfn._xlws." if FUTURE_FUNCTIONS[text.upper()] == 2 else "_xlfn.") + text
        elif kind == "name" and text.casefold() in names and after[:1] not in ("(", "[", "!"):
            text = "_xlpm." + text
        elif kind == "name" and after == "#" and CELL.fullmatch(text):
            sheet = ""  # the sheet it's on, if it says: 'Sheet name'! or Sheet!
            if out and out[-1].endswith("!"):
                sheet = out.pop()
                if sheet == "!" and out:
                    sheet = out.pop() + sheet
            space = ""  # any spaces before it go inside the brackets, as Excel puts them
            while out and out[-1] and not out[-1].strip():
                space = out.pop() + space
            text = f"_xlfn.ANCHORARRAY({space}{sheet}{text})"
            tokens[i + 1] = ("other", "")  # the #
        elif kind == "ref" and text.startswith("[@"):
            text = "[" + THIS_ROW + text[2:]
        out.append(text)
    return "=" + "".join(out)


def shown(formula: str) -> str:
    """The formula as Excel shows it, from the formula as an Excel file holds it. Starts with =."""
    tokens = list(_tokens(formula.removeprefix("=")))
    out: list[str] = []
    i = 0
    while i < len(tokens):
        kind, text = tokens[i]
        if kind == "name" and text == "_xlfn.ANCHORARRAY" and i + 1 < len(tokens) and tokens[i + 1][1] == "(":
            end = _closing(tokens, i + 1)
            out.append(shown("".join(t for _, t in tokens[i + 2:end])).removeprefix("=") + "#")
            i = end + 1
            continue
        if kind == "name":
            for mark in MARKS:
                if text.startswith(mark):
                    text = text[len(mark):]
                    break
        elif kind == "ref":
            text = text.replace(THIS_ROW, "@")
        out.append(text)
        i += 1
    return "=" + "".join(out)


def _tokens(formula: str) -> Iterator[tuple[str, str]]:
    """The formula in pieces, each (kind, text). The kinds are: string ("text"), sheet ('Sheet name'!),
    ref (an Excel table's [Column], with any brackets inside it), name (a function, cell, table or other
    name), or other (one character: an operator, bracket, comma or space)."""
    i, n = 0, len(formula)
    while i < n:
        ch = formula[i]
        if ch in "\"'":
            j = i + 1
            while j < n:
                if formula[j] == ch:
                    if j + 1 < n and formula[j + 1] == ch:  # "" or '' is the quote itself
                        j += 2
                        continue
                    break
                j += 1
            j += 1
            if ch == "'" and j < n and formula[j] == "!":
                yield "sheet", formula[i:j + 1]
                i = j + 1
            else:
                yield ("string" if ch == '"' else "other"), formula[i:j]
                i = j
        elif ch == "[":
            depth, j = 0, i
            while j < n:
                if formula[j] == "'" and j + 1 < n:  # ' marks the next character as itself, e.g. '[
                    j += 2
                    continue
                depth += {"[": 1, "]": -1}.get(formula[j], 0)
                j += 1
                if depth == 0:
                    break
            yield "ref", formula[i:j]
            i = j
        elif ch.isalpha() or ch in "_\\$":
            j = i + 1
            while j < n and (formula[j].isalnum() or formula[j] in "_.$"):
                j += 1
            yield "name", formula[i:j]
            i = j
        else:
            yield "other", ch
            i += 1


def _closing(tokens: list[tuple[str, str]], start: int) -> int:
    """Where the bracket at tokens[start] closes."""
    depth = 0
    for i in range(start, len(tokens)):
        depth += {"(": 1, ")": -1}.get(tokens[i][1], 0) if tokens[i][0] == "other" else 0
        if depth == 0:
            return i
    return len(tokens) - 1


def _let_names(tokens: list[tuple[str, str]]) -> set[str]:
    """The names every LET in the formula gives (its 1st, 3rd, 5th ... argument, but not its last)."""
    names = set()
    for i, (kind, text) in enumerate(tokens):
        if kind != "name" or text.upper() not in ("LET", "_XLFN.LET") or i + 1 >= len(tokens) or tokens[i + 1][1] != "(":
            continue
        end = _closing(tokens, i + 1)
        arguments: list[list[tuple[str, str]]] = [[]]
        depth = 0
        for token in tokens[i + 2:end]:
            if token[0] == "other" and token[1] in "({":
                depth += 1
            elif token[0] == "other" and token[1] in ")}":
                depth -= 1
            elif token == ("other", ",") and depth == 0:
                arguments.append([])
                continue
            arguments[-1].append(token)
        for argument in arguments[:-1:2]:
            named = [text for kind, text in argument if kind != "other" or text.strip()]
            if len(named) == 1:
                names.add(named[0].removeprefix("_xlpm.").casefold())
    return names
