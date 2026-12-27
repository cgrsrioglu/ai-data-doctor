"""Profiles columns and detects problems with deterministic rules."""

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import pandas as pd

from . import parsing as p
from .models import Finding, Problem
from .table import Table, is_empty

_ID_NAME = re.compile(
    r"(^|[\W_])(id|no|kod|kodu|code|key|sku|uuid|number|numarası|numarasi|barcode|barkod|ref|serial|seri)($|[\W_])",
    re.IGNORECASE,
)
_CONTACT = re.compile(r"mail|phone|telefon|gsm|iban|tckn|zip|postal|posta", re.IGNORECASE)
OPTIONAL_SHARE = 0.2
TYPE_SHARE = 0.65


@dataclass
class Column:
    """What the engine learned about one column. Reused unchanged when a repaired table is checked."""

    index: int
    name: str
    kind: str  # number, date, category, identifier, text, boolean, empty
    rows: int
    missing: int
    distinct: int
    optional: bool = False
    unique: bool = False
    key: bool = False
    date_style: p.DateStyle | None = None
    number_style: p.NumberStyle | None = None
    native_dates: bool = False
    stats: dict[str, Any] = field(default_factory=dict)
    patterns: list[tuple[str, int]] = field(default_factory=list)


def base_text(value: str) -> str:
    """Text as it would look after encoding and space repair, so one flaw does not hide or fake another."""
    return p.clean_spaces(p.fix_encoding(value) or value)


def _numbers(table: Table, column: int) -> dict[int, float]:
    """Numeric value per row, using the reading that fits the column."""
    counts, native, parsed, result = Counter(), 0, {}, {}
    groups = table.values(column)
    for (kind, value), rows in groups.items():
        if kind in ("int", "float") and value is not None:
            native += len(rows)
            result.update(dict.fromkeys(rows, float(value)))
        elif kind == "str" and value and (number := p.parse_number(base_text(value))):
            counts[number] += len(rows)
            parsed[value] = number
    style = p.number_style(counts, native)
    for value, number in parsed.items():
        reading = style.reading(number) or style.suggestion(number)
        if reading:
            result.update(dict.fromkeys(groups[("str", value)], float(reading.value)))
    return result


def profile_column(table: Table, index: int) -> Column:
    name, groups, total = table.columns[index], table.values(index), len(table.df)
    empty = [rows for (_, value), rows in groups.items() if value is None]
    missing = sum(map(len, empty))
    present: Counter = Counter()  # cleaned value -> count, without missing or strongly disguised nulls
    dates, numbers, patterns = Counter(), Counter(), Counter()
    native_dates = native_numbers = booleans = date_like = leading_zero = long_digits = 0
    for (kind, value), rows in groups.items():
        if value is None:
            continue
        count = len(rows)
        if isinstance(value, bool):
            booleans += count
            present[value] += count
        elif isinstance(value, (datetime, date)):
            native_dates += count
            present[value] += count
            patterns["(date)"] += count
        elif kind in ("int", "float"):
            native_numbers += count
            present[value] += count
            patterns["(number)"] += count
        else:
            text = str(value)
            patterns[p.pattern(text)] += count
            clean = base_text(text)
            if p.null_strength(clean) == "strong":
                continue
            present[clean] += count
            if parsed := p.parse_date(clean):
                dates[parsed] += count
            elif p.looks_like_date(clean):
                date_like += count
            if number := p.parse_number(clean):
                numbers[number] += count
                leading_zero += count * bool(re.match(r"^0\d+$", clean))
                long_digits += count * bool(re.match(r"^\d{9,}$", clean))
    filled = sum(present.values())
    column = Column(index, name, "empty", total, missing, len(present), patterns=patterns.most_common(12))
    column.optional = total > 0 and missing / total > OPTIONAL_SHARE
    if not filled:
        return column
    n_dates, n_numbers = sum(dates.values()) + native_dates, sum(numbers.values()) + native_numbers
    column.unique = len(present) == filled
    named_id = bool(_ID_NAME.search(name)) or name.lower().endswith("id")
    mostly_unique = len(present) / filled >= 0.95
    codes = leading_zero > 0.05 * filled or long_digits > 0.5 * filled or bool(_CONTACT.search(name))
    if booleans > TYPE_SHARE * filled:
        column.kind = "boolean"
    elif (n_dates + date_like) >= TYPE_SHARE * filled and n_dates > 0:
        column.kind = "date"
        column.native_dates = native_dates > sum(dates.values())
        column.date_style = p.date_style(dates)
    elif codes or (named_id and (mostly_unique or n_numbers > 0.5 * filled)):
        column.kind = "identifier"
    elif n_numbers >= TYPE_SHARE * filled:
        column.kind = "number"
        column.number_style = p.number_style(numbers, native_numbers)
    elif len(present) <= 80 and filled / len(present) >= 3 and _median_length(present) <= 40:
        column.kind = "category"
    else:
        column.kind = "text"
    column.key = (
        named_id and mostly_unique and filled >= 0.95 * total and column.kind in ("identifier", "number", "text")
    )
    if column.kind == "number":
        series = pd.Series(_numbers(table, index).values(), dtype=float)
        if len(series):
            q = series.quantile([0.05, 0.25, 0.5, 0.75, 0.95]).round(4).tolist()
            column.stats = {
                "min": float(series.min()),
                "max": float(series.max()),
                "mean": round(float(series.mean()), 4),
            }
            column.stats |= dict(zip(("p5", "p25", "median", "p75", "p95"), q, strict=True))
    return column


def _median_length(values: Counter) -> int:
    lengths = sorted(len(str(v)) for v in values)
    return lengths[len(lengths) // 2]


def profile(table: Table) -> list[Column]:
    columns = [profile_column(table, i) for i in range(len(table.columns))]
    if sum(c.key for c in columns) > 1:
        # The leftmost key-like column identifies the row; others may refer to other tables.
        first = next(c for c in columns if c.key)
        for column in columns:
            column.key = column is first
    return columns


def category_counts(table: Table, index: int) -> Counter:
    counts: Counter = Counter()
    for (kind, value), rows in table.values(index).items():
        if kind == "str" and value and p.null_strength(value) != "strong":
            counts[base_text(value)] += len(rows)
    return counts


def outlier_limits(values: list[float]) -> tuple[float, float] | None:
    """Wide limits on the normal and, for positive data, the logarithmic scale. Both must agree."""
    if len(values) < 20:
        return None

    def fence(series: pd.Series, k: float) -> tuple[float, float]:
        q1, q3 = series.quantile(0.25), series.quantile(0.75)
        return q1 - k * (q3 - q1), q3 + k * (q3 - q1)

    series = pd.Series(values, dtype=float)
    low, high = fence(series, 3.5)
    if low == high:
        return None
    positive = series[series > 0]
    if len(positive) >= 0.9 * len(series):
        log_low, log_high = fence(positive.map(math.log), 2.5)
        high = max(high, math.exp(min(log_high, 700)))
        # Negative values among otherwise positive data are unusual by themselves.
        low = min(max(low, 0), math.exp(log_low)) if (series < 0).mean() < 0.05 else low
    return low, high


class _Findings:
    def __init__(self, table: Table):
        self.table, self.items = table, []

    def add(
        self,
        problem: Problem,
        column: int | None,
        rows: list[int],
        text: str,
        hint: bool = False,
        **evidence: Any,
    ):
        if not rows:
            return
        cells = [(r, -1 if column is None else column) for r in sorted(rows)]
        key_column = evidence.pop("key_column", None)
        self.items.append(
            Finding(
                id=f"{'h' if hint else 'f'}{len(self.items) + 1}",
                sheet=self.table.name,
                problem=problem,
                column=column if key_column is None else key_column,
                cells=cells,
                explanation=text,
                evidence={"count": len(rows)} | evidence,
                hint=hint,
            )
        )


def _plural(count: int, word: str, many: str | None = None) -> str:
    return f"{count:,} {word if count == 1 else many or word + 's'}"


def detect(table: Table, columns: list[Column]) -> list[Finding]:
    out = _Findings(table)
    full_duplicates = _detect_duplicates(table, columns, out)
    for column in columns:
        _detect_column(table, column, out, full_duplicates)
    return out.items


def _row_key(row: tuple) -> tuple:
    return tuple(None if is_empty(v) else (type(v).__name__, v) for v in row)


def _detect_duplicates(table: Table, columns: list[Column], out: _Findings) -> set[int]:
    seen: dict[tuple, int] = {}
    repeats: dict[int, int] = {}
    for row_id, row in zip(table.df.index, table.df.itertuples(index=False, name=None), strict=True):
        key = _row_key(row)
        if any(key):
            first = seen.setdefault(key, row_id)
            if first != row_id:
                repeats[row_id] = first
    share = len(repeats) / max(len(table.df), 1)
    # Without a key, repeated rows can be legitimate events, so they need judgement.
    has_key = any(c.key for c in columns) or any(c.unique for c in columns)
    examples = [[a + table.first_row, b + table.first_row] for b, a in list(repeats.items())[:5]]
    out.add(
        Problem.DUPLICATE_ROW,
        None,
        list(repeats),
        f"{_plural(len(repeats), 'exact copy', 'exact copies')} of earlier rows.",
        hint=not has_key and share < 0.5 and len(table.columns) < 4,
        same_as=examples,
    )
    for column in columns:
        if not column.key:
            continue
        first_row: dict[Any, int] = {}
        clashes = []
        for row_id, value in zip(table.df.index, table.df[column.index], strict=True):
            if is_empty(value) or row_id in repeats:
                continue
            key = base_text(value) if isinstance(value, str) else value
            if first_row.setdefault(key, row_id) != row_id:
                clashes.append(row_id)
        out.add(
            Problem.DUPLICATE_KEY,
            None,
            clashes,
            f'"{column.name}" should identify each row, but {_plural(len(clashes), "row")} reused an earlier value. '
            "The app cannot know which row is correct.",
            key_column=column.index,
        )
    return set(repeats)


def _detect_column(table: Table, column: Column, out: _Findings, skip: set[int]) -> None:
    index, name = column.index, column.name
    if column.kind == "empty":
        return
    found: dict[tuple, list[int]] = {}
    fold_counts = category_counts(table, index) if column.kind == "category" else Counter()
    canonical = _canonical(fold_counts)
    for (kind, value), all_rows in table.values(index).items():
        rows = [r for r in all_rows if r not in skip]
        if not rows:
            continue
        if value is None:
            found.setdefault(("missing",), []).extend(rows)
            continue
        if kind != "str":
            if column.kind == "date" and not isinstance(value, (datetime, date)):
                found.setdefault(("type",), []).extend(rows)
            continue
        strength = p.null_strength(value)
        if strength == "strong" or (strength == "weak" and column.kind in ("number", "date", "identifier")):
            found.setdefault(("null", value), []).extend(rows)
            continue
        if strength == "weak":
            found.setdefault(("weak_null", value), []).extend(rows)
        fixed = p.fix_encoding(value)
        if fixed or "\ufffd" in value:
            found.setdefault(("encoding", bool(fixed)), []).extend(rows)
        if p.clean_spaces(fixed or value) != (fixed or value):
            found.setdefault(("space",), []).extend(rows)
        text = base_text(value)
        if column.kind == "date":
            _check_date(column, text, rows, found)
        elif column.kind == "number":
            _check_number(column, text, rows, found)
        elif column.kind == "category" and canonical.get(p.fold(text), text) != text:
            found.setdefault(("category",), []).extend(rows)

    def rows_of(*prefix: Any) -> list[int]:
        return [r for key, rows in found.items() if key[: len(prefix)] == prefix for r in rows]

    missing = rows_of("missing")
    share = f"{len(missing) / max(len(table.df), 1):.0%}"
    if column.optional:
        out.add(
            Problem.MISSING,
            index,
            missing,
            f'"{name}" is empty in {share} of rows. It may be an optional column.',
            True,
        )
    else:
        text = f'"{name}" has {_plural(len(missing), "empty cell")}. The app does not invent missing values.'
        out.add(Problem.MISSING, index, missing, text, share=share)
    tokens = sorted({key[1] for key in found if key[0] == "null"})
    out.add(
        Problem.DISGUISED_NULL,
        index,
        rows_of("null"),
        f'"{name}" uses placeholder text such as "{tokens[0].strip()}" where a value is missing.' if tokens else "",
        tokens=tokens,
    )
    for key in [k for k in found if k[0] == "weak_null"]:
        text = f'"{key[1]}" in "{name}" may mean that the value is missing, or it may be a real answer.'
        out.add(Problem.DISGUISED_NULL, index, found[key], text, True, tokens=[key[1]])
    text = f'"{name}" has {_plural(len(rows_of("encoding", True)), "cell")} with letters damaged by a wrong encoding.'
    out.add(Problem.ENCODING, index, rows_of("encoding", True), text, reversible=True)
    text = f'"{name}" contains letters that were lost and cannot be recovered.'
    out.add(Problem.ENCODING, index, rows_of("encoding", False), text, reversible=False)
    text = f'"{name}" has {_plural(len(rows_of("space")), "cell")} with extra or invisible spaces.'
    out.add(Problem.WHITESPACE, index, rows_of("space"), text)
    if column.kind == "date":
        style = column.date_style.label if not column.native_dates else "real Excel dates"
        text = f'Most of "{name}" uses {style}. These cells use another date format.'
        for level in ("clear", "ambiguous", "two_digit"):
            extra = {
                "clear": "",
                "ambiguous": " Day and month cannot be told apart.",
                "two_digit": " The year has only two digits.",
            }[level]
            out.add(
                Problem.DATE_FORMAT,
                index,
                rows_of("date", level),
                text + extra,
                main_format=style,
                reading=level,
            )
        text = f'"{name}" has {_plural(len(rows_of("bad_date")), "cell")} with a date that does not exist.'
        out.add(Problem.INVALID_DATE, index, rows_of("bad_date"), text)
    if column.kind == "number":
        style = column.number_style.label
        text = f'Most of "{name}" is written like {style}. These cells use another number format.'
        out.add(Problem.NUMBER_FORMAT, index, rows_of("number", "clear"), text, main_format=style, reading="clear")
        text += " They can be read in two ways."
        out.add(
            Problem.NUMBER_FORMAT,
            index,
            rows_of("number", "ambiguous"),
            text,
            main_format=style,
            reading="ambiguous",
        )
        _detect_outliers(table, column, out, skip)
    text = f'"{name}" has {_plural(len(rows_of("type")), "cell")} without a real {column.kind}.'
    out.add(Problem.TYPE_MISMATCH, index, rows_of("type"), text, expected=column.kind)
    out.add(
        Problem.CATEGORY,
        index,
        rows_of("category"),
        f'"{name}" contains different spellings of the same category.',
        mapping={v: canonical[p.fold(v)] for v in fold_counts if canonical[p.fold(v)] != v},
    )


def _canonical(counts: Counter) -> dict[str, str]:
    """Most frequent spelling for each comparison key."""
    best: dict[str, str] = {}
    for value, _ in sorted(counts.items(), key=lambda item: (-item[1], item[0])):
        best.setdefault(p.fold(value), value)
    return best


def _check_date(column: Column, text: str, rows: list[int], found: dict) -> None:
    value = p.parse_date(text)
    if value is None:
        two_digit = re.match(r"^\d{1,2}([./-])\d{1,2}\1\d{2}$", text)
        key = ("date", "two_digit") if two_digit else ("bad_date",) if p.looks_like_date(text) else ("type",)
    elif not column.native_dates and column.date_style.conforms(value):
        return
    else:
        key = ("date", "clear" if column.date_style.order_for(value) else "ambiguous")
    found.setdefault(key, []).extend(rows)


def _check_number(column: Column, text: str, rows: list[int], found: dict) -> None:
    value, style = p.parse_number(text), column.number_style
    if value is None:
        found.setdefault(("type",), []).extend(rows)
    elif not style.conforms(value):
        clear = style.reading(value) is not None
        found.setdefault(("number", "clear" if clear else "ambiguous"), []).extend(rows)


def _detect_outliers(table: Table, column: Column, out: _Findings, skip: set[int]) -> None:
    numbers = {row: value for row, value in _numbers(table, column.index).items() if row not in skip}
    limits = column.stats.get("outlier_limits") or outlier_limits(list(numbers.values()))
    if not limits:
        return
    column.stats["outlier_limits"] = limits
    low, high = limits
    rows = [row for row, value in numbers.items() if value < low or value > high]
    text = f'"{column.name}" has {_plural(len(rows), "value")} far outside the usual range. This may still be correct.'
    out.add(
        Problem.OUTLIER,
        column.index,
        rows,
        text,
        usual_range=[round(low, 2), round(high, 2)],
        median=column.stats.get("median"),
        extremes=sorted((numbers[r] for r in rows), key=lambda v: -abs(v))[:5],
    )


def as_decimal(value: Any) -> Decimal:
    return Decimal(str(value))
