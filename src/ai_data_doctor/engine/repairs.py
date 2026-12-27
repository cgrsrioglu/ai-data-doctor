"""The fixed catalogue of repairs.

Each repair is a pure function that returns the cells it would change. Nothing here writes data:
`ai_data_doctor.guard` is the only code that applies changes, and only with an approval.
"""

from collections.abc import Callable
from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from . import parsing as p
from .detect import Column, _row_key, base_text
from .models import Change, Risk
from .table import Table, is_empty


class RepairError(ValueError):
    """The requested repair is not valid for this data."""


class _Params(BaseModel):
    model_config = ConfigDict(extra="forbid")


class NoParams(_Params):
    pass


class DateParams(_Params):
    order: Literal["YMD", "DMY", "MDY"] = Field(description="Target order of year, month and day")
    sep: Literal["-", ".", "/"] = "-"
    padded: bool = True
    read_as: Literal["DMY", "MDY"] | None = Field(None, description="How to read dates whose day and month are unclear")


class NumberParams(_Params):
    decimal: Literal[".", ","] = Field(description="Target decimal separator")
    grouped: bool = False
    read_as: Literal["thousands", "decimal"] | None = Field(None, description="How to read values such as 1.234")


class NullParams(_Params):
    tokens: list[str] = Field(min_length=1, max_length=20)


class MergeParams(_Params):
    mapping: dict[str, str] = Field(min_length=1, max_length=200)


def _text_changes(table: Table, column: Column, convert: Callable[[str], Any]) -> list[Change]:
    changes = []
    for (kind, value), rows in table.values(column.index).items():
        if kind != "str" or not value:
            continue
        after = convert(value)
        if (type(after), after) != (str, value):
            changes += [
                Change(row=r, column=column.index, before=value, after=after)
                for r in rows
                if (r, column.index) not in table.locked
            ]
    return changes


def trim_whitespace(table: Table, column: Column, params: NoParams) -> list[Change]:
    return _text_changes(table, column, lambda v: p.clean_spaces(v) or v)


def repair_encoding(table: Table, column: Column, params: NoParams) -> list[Change]:
    return _text_changes(table, column, lambda v: p.fix_encoding(v) or v)


def standardize_dates(table: Table, column: Column, params: DateParams) -> list[Change]:
    if column.kind != "date":
        raise RepairError(f'"{column.name}" is not a date column.')
    style = column.date_style or p.DateStyle("YMD", "-", True)

    def convert(value: str) -> Any:
        parsed = p.parse_date(base_text(value))
        if parsed is None or (not column.native_dates and style.conforms(parsed)):
            return value
        known = style.order_for(parsed)
        # Clear and unclear dates are separate repairs, because they carry different risks.
        if (known is None) != (params.read_as is not None):
            return value
        day = parsed.resolve(known or params.read_as)
        if column.native_dates:
            return datetime(day.year, day.month, day.day) if not parsed.time else value
        return p.format_date(day, params.order, params.sep, params.padded, parsed.time)

    return _text_changes(table, column, convert)


def standardize_numbers(table: Table, column: Column, params: NumberParams) -> list[Change]:
    if column.kind != "number":
        raise RepairError(f'"{column.name}" is not a number column.')
    style = column.number_style

    def convert(value: str) -> Any:
        parsed = p.parse_number(base_text(value))
        if parsed is None or style.conforms(parsed):
            return value
        reading = style.reading(parsed)
        if (reading is None) != (params.read_as is not None):
            return value
        if reading is None:
            reading = next(r for r in parsed.readings if r.grouped == (params.read_as == "thousands"))
        if style.native:
            return int(reading.value) if reading.places == 0 else float(reading.value)
        return p.format_number(reading.value, reading.places, params.decimal, params.grouped)

    return _text_changes(table, column, convert)


def nulls_to_empty(table: Table, column: Column, params: NullParams) -> list[Change]:
    tokens = {p.clean_spaces(t) for t in params.tokens}
    changes = _text_changes(table, column, lambda v: "" if p.clean_spaces(v) in tokens else v)
    filled = len(table.df) - column.missing
    if len(changes) > 0.5 * filled:
        raise RepairError("This would empty more than half of the column.")
    return changes


def merge_categories(table: Table, column: Column, params: MergeParams) -> list[Change]:
    present = {base_text(v) for (kind, v) in table.values(column.index) if kind == "str" and v}
    unknown = [v for pair in params.mapping.items() for v in pair if v not in present]
    if unknown:
        raise RepairError(f"These values do not exist in the column: {unknown[:5]}")
    if set(params.mapping) & set(params.mapping.values()):
        raise RepairError("A value cannot be both replaced and used as a replacement.")
    return _text_changes(table, column, lambda v: params.mapping.get(base_text(v), v))


def remove_duplicate_rows(table: Table, column: None, params: NoParams) -> list[Change]:
    if not table.can_delete_rows:
        raise RepairError("Rows cannot be removed safely from this workbook.")
    seen: set[tuple] = set()
    changes = []
    for row_id, row in zip(table.df.index, table.df.itertuples(index=False, name=None), strict=True):
        key = _row_key(row)
        if any(key) and key in seen:
            changes.append(Change(row=row_id, column=None, before=[_plain(v) for v in row]))
        seen.add(key)
    return changes


def _plain(value: Any) -> Any:
    return "" if is_empty(value) else value if isinstance(value, (str, int, float, bool)) else str(value)


CATALOGUE: dict[str, tuple[Callable, type[_Params], str]] = {
    "trim_whitespace": (trim_whitespace, NoParams, "Remove extra and invisible spaces"),
    "repair_encoding": (repair_encoding, NoParams, "Restore letters damaged by a wrong encoding"),
    "standardize_dates": (standardize_dates, DateParams, "Write dates in one format"),
    "standardize_numbers": (standardize_numbers, NumberParams, "Write numbers in one format"),
    "nulls_to_empty": (nulls_to_empty, NullParams, "Replace placeholder text with empty cells"),
    "merge_categories": (merge_categories, MergeParams, "Use one spelling per category"),
    "remove_duplicate_rows": (
        remove_duplicate_rows,
        NoParams,
        "Remove rows that repeat an earlier row exactly",
    ),
}


def preview(table: Table, columns: list[Column], operation: str, column: int | None, params: dict) -> list[Change]:
    """Calculate a repair without applying it."""
    if operation not in CATALOGUE:
        raise RepairError(f"Unknown operation: {operation}")
    function, model, _ = CATALOGUE[operation]
    if (column is None) != (operation == "remove_duplicate_rows"):
        raise RepairError("This operation needs a column." if column is None else "This operation applies to rows.")
    if column is not None and not 0 <= column < len(columns):
        raise RepairError("Unknown column.")
    try:
        parsed = model.model_validate(params)
    except ValidationError as error:
        detail = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in error.errors())
        raise RepairError(f"Invalid parameters. {detail}") from error
    return function(table, columns[column] if column is not None else None, parsed)


def risk_of(operation: str, params: dict, column: Column | None, table: Table) -> Risk:
    """Risk is decided here, by code. The agent cannot lower it."""
    if params.get("read_as"):
        return Risk.AMBIGUOUS
    if operation in ("trim_whitespace", "repair_encoding"):
        return Risk.SAFE
    if operation == "standardize_dates":
        # Evidence from other rows settled the order, which is weaker than an unambiguous date.
        for kind, value in table.values(column.index):
            if kind == "str" and value and (d := p.parse_date(base_text(value))) and d.order is None:
                if column.date_style and column.date_style.order_for(d) and not column.date_style.conforms(d):
                    return Risk.RISKY
        return Risk.SAFE
    if operation == "standardize_numbers":
        for kind, value in table.values(column.index):
            if kind == "str" and value and (n := p.parse_number(base_text(value))):
                if n.symbol.lower() != (column.number_style.symbol if column.number_style else "").lower():
                    return Risk.RISKY  # Removing a currency or percent sign can change the meaning.
        return Risk.SAFE
    return Risk.RISKY


def decimal_or_none(value: str) -> Decimal | None:
    parsed = p.parse_number(value)
    return parsed.readings[0].value if parsed and not parsed.ambiguous else None
