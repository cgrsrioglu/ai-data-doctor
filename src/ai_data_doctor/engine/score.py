"""Data Quality Score: a documented, deterministic formula. The LLM has no influence on it."""

from .detect import Column, detect
from .models import Problem
from .table import Table, is_empty

WEIGHTS = {"validity": 30, "completeness": 25, "consistency": 25, "uniqueness": 20}
DIMENSION = {
    Problem.INVALID_DATE: "validity",
    Problem.TYPE_MISMATCH: "validity",
    Problem.ENCODING: "validity",
    Problem.MISSING: "completeness",
    Problem.DISGUISED_NULL: "completeness",
    Problem.WHITESPACE: "consistency",
    Problem.CATEGORY: "consistency",
    Problem.DATE_FORMAT: "consistency",
    Problem.NUMBER_FORMAT: "consistency",
    Problem.DUPLICATE_ROW: "uniqueness",
    Problem.DUPLICATE_KEY: "uniqueness",
}


def score(tables: list[tuple[Table, list[Column]]]) -> dict:
    """Score = 100 x sum(weight x passed / applicable) / sum(weight), over dimensions that apply."""
    applicable = dict.fromkeys(WEIGHTS, 0)
    failed = dict.fromkeys(WEIGHTS, 0)
    outliers = 0
    for table, columns in tables:
        rows = len(table.df)
        filled = sum(sum(not is_empty(v) for v in table.df[c.index]) for c in columns if c.kind != "empty")
        applicable["validity"] += filled
        applicable["consistency"] += filled
        applicable["completeness"] += rows * sum(1 for c in columns if not c.optional and c.kind != "empty")
        applicable["uniqueness"] += rows
        bad: dict[str, set] = {name: set() for name in WEIGHTS}
        for finding in detect(table, columns):
            if finding.hint:
                continue
            if finding.problem == Problem.OUTLIER:
                outliers += len(finding.cells)
                continue
            if finding.problem == Problem.DISGUISED_NULL and columns[finding.column].optional:
                continue
            row_level = finding.problem in (Problem.DUPLICATE_ROW, Problem.DUPLICATE_KEY)
            bad[DIMENSION[finding.problem]].update((r, -1 if row_level else c) for r, c in finding.cells)
        for name, cells in bad.items():
            failed[name] += len(cells)
    parts = {}
    for name, weight in WEIGHTS.items():
        total = applicable[name]
        parts[name] = {
            "weight": weight,
            "applicable": total,
            "failed": failed[name],
            "score": round(100 * (total - failed[name]) / total, 2) if total else None,
        }
    used = [(p["weight"], (p["applicable"] - p["failed"]) / p["applicable"]) for p in parts.values() if p["applicable"]]
    total = round(100 * sum(w * s for w, s in used) / sum(w for w, _ in used), 1) if used else None
    return {"score": total, "dimensions": parts, "outliers": outliers}
