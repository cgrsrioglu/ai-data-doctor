"""Independent check of a repaired file: reads it back from bytes and compares it with the original."""

from typing import Any

from .models import Operation
from .table import Dataset, Table, is_empty, read_file


def _same(a: Any, b: Any) -> bool:
    if is_empty(a) and is_empty(b):
        return True
    numeric = all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (a, b))
    return a == b and (numeric or type(a) is type(b))


def differences(original: Table, repaired: Table) -> list[dict]:
    """Every changed cell and removed row. Row ids of `repaired` must refer to the original rows."""
    out = []
    kept = set(repaired.df.index)
    for row in original.df.index:
        if row not in kept:
            out.append({"row": row, "column": None, "before": None, "after": None})
    before = original.df.loc[repaired.df.index]
    for column in original.df.columns:
        for row, a, b in zip(repaired.df.index, before[column], repaired.df[column], strict=True):
            if not _same(a, b):
                out.append({"row": row, "column": column, "before": a, "after": b})
    return out


def verify(name: str, dataset: Dataset, data: bytes, tables: dict[str, Table], operations: list[Operation]) -> dict:
    """Check that the written file holds the expected data and that every change was approved."""
    problems: list[str] = []
    unapproved = changed = removed = 0
    again = read_file(name, data)
    for sheet, original in dataset.tables.items():
        written, expected = again.tables[sheet], tables[sheet]
        if len(written.df) != len(expected.df):
            problems.append(f'Sheet "{sheet}" was written with a different number of rows.')
            continue
        # Give the written rows their original ids, then compare with the original, not with our own copy.
        written.df.index = expected.df.index
        if any(
            not _same(a, b)
            for c in expected.df.columns
            for r, a, b in zip(expected.df.index, expected.df[c], written.df[c], strict=True)
            if (r, c) not in original.locked
        ):
            problems.append(f'Sheet "{sheet}" was not written as expected.')
        approved = {(c.row, c.column) for o in operations if o.active and o.sheet == sheet for c in o.changes}
        for item in differences(original, written):
            if (item["row"], item["column"]) in original.locked:
                continue  # Stored formula results are recalculated by Excel; the user accepted this risk.
            changed += item["column"] is not None
            removed += item["column"] is None
            unapproved += (item["row"], item["column"]) not in approved
    if unapproved:
        problems.append(f"{unapproved} change(s) do not belong to an approved repair.")
    return {
        "passed": not problems,
        "problems": problems,
        "changed_cells": changed,
        "removed_rows": removed,
        "unapproved_changes": unapproved,
    }
