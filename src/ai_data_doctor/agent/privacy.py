"""Privacy gate: the only place where file information is prepared for the LLM."""

import hashlib
import json
import re
from typing import Any

from ..engine.detect import Column, category_counts
from ..engine.models import Finding, Problem
from ..engine.parsing import pattern
from ..service import Session

MAX_CATEGORIES = 40  # values per column in the first message
MAX_LENGTH = 40  # characters per value or name
MAX_RESULT = 6_000  # characters per tool result

_EMAIL = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+")
_LONG_NUMBER = re.compile(r"\+?\d[\d\s().-]{5,}\d")
_IBAN = re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9 ]{10,}\b")


def mask(value: Any) -> str:
    """Hide values that look personal and shorten the rest."""
    text = str(value)
    text = _EMAIL.sub("[email]", text)
    text = _IBAN.sub("[account]", text)
    text = _LONG_NUMBER.sub(lambda m: pattern(m[0]), text)
    return text if len(text) <= MAX_LENGTH else text[: MAX_LENGTH - 3] + "..."


class PrivacyGate:
    def __init__(self, session: Session, sheet: str, withheld: set[int] | None = None):
        self.session, self.sheet = session, sheet
        self.withheld = withheld or set()
        self.table = session.dataset.tables[sheet]
        self.columns = session.columns[sheet]

    def shares_values(self, column: Column) -> bool:
        """Only category columns share values, and only when the user has not withheld them."""
        return column.kind == "category" and column.index not in self.withheld

    def categories(self, column: Column, start: int = 0) -> dict:
        if not self.shares_values(column):
            return {"error": "Values of this column are not shared. Use its patterns and statistics."}
        ranked = category_counts(self.table, column.index).most_common()
        shown = ranked[start : start + MAX_CATEGORIES]
        return {"values": [[mask(v), n] for v, n in shown], "not_shown": max(len(ranked) - start - len(shown), 0)}

    def describe_column(self, column: Column) -> dict:
        info: dict[str, Any] = {
            "column": column.index,
            "name": mask(column.name),
            "type": column.kind,
            "missing": column.missing,
            "distinct": column.distinct,
        }
        if column.key:
            info["key_candidate"] = True
        if column.optional:
            info["often_empty"] = True
        if column.date_style:
            info["main_format"] = "Excel date" if column.native_dates else column.date_style.label
        if column.number_style:
            info["main_format"] = column.number_style.label
            info["statistics"] = {k: v for k, v in column.stats.items() if k != "outlier_limits"}
        if self.shares_values(column):
            info["categories"] = self.categories(column)
        else:
            info["patterns"] = [[p, n] for p, n in column.patterns[:6]]
        return info

    def describe_finding(self, finding: Finding) -> dict:
        info: dict[str, Any] = {"id": finding.id, "problem": finding.problem, "cells": len(finding.cells)}
        if finding.column is not None:
            info["column"] = finding.column
        evidence = finding.evidence
        filled = len(self.table.df) - (self.columns[finding.column].missing if finding.column is not None else 0)
        if finding.hint and finding.problem == Problem.DISGUISED_NULL:
            info["share_of_filled_cells"] = f"{len(finding.cells) / max(filled, 1):.0%}"
        if finding.hint:
            info["needs_judgement"] = True
        for key in ("share", "usual_range", "median", "main_format", "reading", "tokens"):
            if key in evidence:
                info[key] = evidence[key]
        if finding.problem == Problem.OUTLIER:
            info["extreme_values"] = evidence.get("extremes")
        if finding.problem == Problem.CATEGORY and finding.column not in self.withheld:
            pairs = list(evidence.get("mapping", {}).items())[:MAX_CATEGORIES]
            info["merges"] = [[mask(a), mask(b)] for a, b in pairs]
        return info

    def first_message(self) -> str:
        findings = [f for f in self.session.findings if f.sheet == self.sheet and f.dismissed_reason is None]
        body = {
            "rows": len(self.table.df),
            "columns": [self.describe_column(c) for c in self.columns],
            "findings": [self.describe_finding(f) for f in findings],
        }
        return wrap(body)

    def result(self, value: Any) -> str:
        text = encode(value)
        return text if len(text) <= MAX_RESULT else encode({"error": "The result is too long. Ask for less."})


def encode(value: Any) -> str:
    """JSON in which file content cannot close the surrounding data block."""
    text = json.dumps(value, ensure_ascii=False, separators=(",", ":"), default=str)
    return text.replace("<", "\\u003c").replace(">", "\\u003e")


def wrap(value: Any) -> str:
    return f"<file_data>\n{encode(value)}\n</file_data>"


def digest(messages: list[str]) -> str:
    return hashlib.sha256("\n".join(messages).encode()).hexdigest()
