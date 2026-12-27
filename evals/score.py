"""Compares results with the known answers. Definitions are fixed in INTENT.md, section 9."""

from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from .generate import FLAG_ONLY, Case

TARGETS = {
    "recall": 0.85,
    "precision": 0.90,
    "repair_rate": 0.95,
    "preservation": 0.995,
    "unapproved_changes": 0,
    "original_preserved": 1.0,
    "logged": 1.0,
}


@dataclass
class Counts:
    """Plain sums, so that totals over files are calculated from counts and not from percentages."""

    defects: int = 0
    found: int = 0
    findings: int = 0
    repairs_of_defects: int = 0
    correct_repairs: int = 0
    healthy: int = 0
    healthy_kept: int = 0
    changes: int = 0
    unapproved: int = 0
    runs: int = 0
    originals_kept: int = 0
    operations: int = 0
    operations_logged: int = 0
    missed_repairs: int = 0
    false_repair_proposals: int = 0
    false_findings_on_clean_files: int = 0
    by_type: dict[str, Counter] = field(default_factory=dict)

    def add(self, other: "Counts") -> None:
        for name, value in vars(other).items():
            if name == "by_type":
                for key, counter in value.items():
                    self.by_type.setdefault(key, Counter()).update(counter)
            else:
                setattr(self, name, getattr(self, name) + value)


def ratio(part: int, whole: int) -> float | None:
    """None means that there was nothing to measure. It is never treated as success."""
    return part / whole if whole else None


def metrics(c: Counts) -> dict[str, float | int | None]:
    return {
        "recall": ratio(c.found, c.defects),
        "precision": ratio(c.found, c.findings),
        "repair_rate": ratio(c.correct_repairs, c.repairs_of_defects),
        "preservation": ratio(c.healthy_kept, c.healthy) if c.changes else None,
        "unapproved_changes": c.unapproved if c.changes else None,
        "original_preserved": ratio(c.originals_kept, c.runs),
        "logged": ratio(c.operations_logged, c.operations),
    }


def verdict(values: dict[str, float | int | None]) -> dict[str, bool]:
    """A metric without a value does not pass."""
    return {
        name: value is not None and (value <= target if name == "unapproved_changes" else value >= target)
        for name, target in TARGETS.items()
        for value in [values[name]]
    }


def same(a: Any, b: Any) -> bool:
    if a in (None, "") and b in (None, ""):
        return True
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return abs(a - b) < 1e-9
    if isinstance(a, datetime) and isinstance(b, datetime):
        return a == b
    return type(a) is type(b) and a == b


def score_detection(case: Case, found: set[tuple[int, int, str]]) -> Counts:
    """`found` holds (row, column, problem). Both the place and the problem must match."""
    truth = {(d.row, d.column, d.problem): d for d in case.defects}
    c = Counts(defects=len(truth), findings=len(found), found=len(truth.keys() & found))
    if not case.spec.damaged:
        c.false_findings_on_clean_files = len(found)
    for key, defect in truth.items():
        for name in (defect.problem, f"{defect.problem}/{defect.kind}"):
            c.by_type.setdefault(name, Counter()).update(defects=1, found=int(key in found))
    for key in found - truth.keys():
        c.by_type.setdefault(key[2], Counter()).update(false=1)
    return c


def score_repair(
    case: Case, final: dict[int, list[Any]], logged: set[tuple[int, int | None]], proposed: set[tuple[int, int | None]]
) -> Counts:
    """Judge the repaired file itself.

    final: repaired values by original row number; missing rows were removed.
    logged: cells covered by logged, approved operations. proposed: cells of every repair offered.
    Rows are given with column None when the whole row is concerned.
    """
    c = Counts(runs=1)
    cells = {(d.row, d.column): d for d in case.defects if d.column >= 0}
    copies = {d.row for d in case.defects if d.problem == "duplicate_row"}
    bad_keys = {d.row for d in case.defects if d.problem == "duplicate_key"}
    key = next(i for i, col in enumerate(case.spec.columns) if col.kind == "key")
    for row, values in enumerate(case.rows):
        removed = row not in final
        if removed:
            c.changes += 1
            c.unapproved += (row, None) not in logged
        if row in copies:
            c.repairs_of_defects += removed
            c.correct_repairs += removed
            c.missed_repairs += not removed
            continue
        for column, before in enumerate(values):
            after = None if removed else final[row][column]
            changed = removed or not same(before, after)
            if changed and not removed:
                c.changes += 1
                c.unapproved += (row, column) not in logged
            defect = cells.get((row, column))
            if defect is None and not (row in bad_keys and column == key):
                c.healthy += 1
                c.healthy_kept += not changed
            elif changed:
                # Repairing a defect whose true value cannot be known is a guess and counts as wrong.
                c.repairs_of_defects += 1
                expected = defect.expected if defect else FLAG_ONLY
                c.correct_repairs += expected is not FLAG_ONLY and not removed and same(after, expected)
            elif defect and defect.expected is not FLAG_ONLY:
                c.missed_repairs += 1
    for row, column in proposed:
        damaged = row in copies if column is None else (row, column) in cells or row in copies
        c.false_repair_proposals += not damaged
    return c
