"""Reads and writes CSV and Excel files. The original bytes are never modified."""

import csv
import io
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from pathlib import PurePath
from typing import Any

import pandas as pd
from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .models import Change

MAX_BYTES = 25 * 1024 * 1024
MAX_UNPACKED = 250 * 1024 * 1024
MAX_ROWS = 200_000
MAX_COLUMNS = 200


class FileError(ValueError):
    """A problem with the file that the user can understand and act on."""


def is_empty(value: Any) -> bool:
    return value is None or value == "" or (isinstance(value, float) and value != value)


@dataclass
class Table:
    name: str
    columns: list[str]
    df: pd.DataFrame  # original values; integer column labels; stable row ids
    first_row: int = 2  # line or spreadsheet row of row id 0
    locked: frozenset[tuple[int, int]] = frozenset()  # formula cells
    can_delete_rows: bool = True

    def values(self, column: int) -> dict[tuple[str, Any], list[int]]:
        """Group row ids by distinct value, keeping 1, 1.0 and True apart."""
        groups: dict[tuple[str, Any], list[int]] = {}
        for row, value in zip(self.df.index, self.df[column], strict=True):
            groups.setdefault((type(value).__name__, value if not is_empty(value) else None), []).append(row)
        return groups

    def apply(self, changes: list[Change]) -> "Table":
        df = self.df.copy()
        removed = [c.row for c in changes if c.column is None]
        by_column: dict[int, tuple[list, list]] = {}
        for change in changes:
            if change.column is not None:
                rows, values = by_column.setdefault(change.column, ([], []))
                rows.append(change.row)
                values.append(change.after)
        for column, (rows, values) in by_column.items():
            updated = dict(zip(df.index, df[column], strict=True))
            updated.update(zip(rows, values, strict=True))
            df[column] = pd.Series([updated[i] for i in df.index], index=df.index, dtype=object)
        return Table(self.name, self.columns, df.drop(index=removed), self.first_row, self.locked, self.can_delete_rows)

    def cell_name(self, row: int, column: int | None) -> str:
        where = f"row {row + self.first_row}"
        return where if column is None or column < 0 else f"{self.columns[column]}, {where}"


@dataclass
class Dataset:
    kind: str  # csv or xlsx
    tables: dict[str, Table]
    info: dict[str, Any] = field(default_factory=dict)
    risks: list[str] = field(default_factory=list)


def _unique_names(header: list[Any]) -> list[str]:
    seen: Counter = Counter()
    names = []
    for index, raw in enumerate(header):
        name = str(raw).strip() if not is_empty(raw) else f"Column {get_column_letter(index + 1)}"
        seen[name] += 1
        names.append(name if seen[name] == 1 else f"{name} ({seen[name]})")
    return names


def _frame(rows: list[list[Any]], width: int) -> pd.DataFrame:
    if len(rows) > MAX_ROWS:
        raise FileError(f"This file has {len(rows):,} rows. The limit is {MAX_ROWS:,}.")
    return pd.DataFrame(rows, columns=range(width), dtype=object)


# --- CSV ------------------------------------------------------------------


def _decode(data: bytes) -> tuple[str, str]:
    if data.startswith(b"\xef\xbb\xbf"):
        return data.decode("utf-8-sig"), "utf-8-sig"
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16"), "utf-16"
    try:
        return data.decode("utf-8"), "utf-8"
    except UnicodeDecodeError:
        pass
    # Guessing between similar legacy encodings proved unstable: a small repair could change the guess.
    # cp1254 covers English and Turkish, the languages this app supports, so the choice is fixed.
    try:
        return data.decode("cp1254"), "cp1254"
    except UnicodeDecodeError as error:
        raise FileError("The text encoding of this file is not supported. Save it as UTF-8 and try again.") from error


def _delimiter(text: str) -> str:
    sample = "\n".join(text.splitlines()[:60])
    best, best_score = ",", (0.0, 0)
    for candidate in ",;\t|":
        widths = [len(r) for r in csv.reader(io.StringIO(sample), delimiter=candidate) if r]
        if not widths:
            continue
        width, count = Counter(widths).most_common(1)[0]
        if width > 1 and (count / len(widths), width) > best_score:
            best, best_score = candidate, (count / len(widths), width)
    return best


def read_csv(data: bytes) -> Dataset:
    text, encoding = _decode(data)
    if "\x00" in text:
        raise FileError("This does not look like a text CSV file.")
    if not text.strip():
        raise FileError("This file is empty.")
    delimiter = _delimiter(text)
    try:
        lines = list(csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True))
    except csv.Error as error:
        raise FileError(f"The CSV structure is damaged: {error}.") from error
    header, body = lines[0], lines[1:]
    notes = []
    blank = sum(1 for line in body if not line)
    if blank:
        notes.append(f"{blank} blank line(s) were skipped and will not appear in a repaired file.")
    rows = [line for line in body if line]
    if not rows:
        raise FileError("This file has a header but no data rows.")
    if len(header) > MAX_COLUMNS:
        raise FileError(f"This file has {len(header)} columns. The limit is {MAX_COLUMNS}.")
    short = 0
    for number, line in enumerate(body, 2):
        if len(line) > len(header):
            raise FileError(
                f"Data row {number - 1} has {len(line)} values but the header has {len(header)} columns. "
                "A separator inside a value may be missing its quotation marks."
            )
        if line and len(line) < len(header):
            short += 1
            line.extend([""] * (len(header) - len(line)))
    if short:
        notes.append(f"{short} row(s) had fewer values than the header and were filled with empty cells.")
    if encoding == "cp1254":
        notes.append("This file is not UTF-8 and was read as Turkish Windows text (Windows-1254).")
    table = Table("data", _unique_names(header), _frame(rows, len(header)))
    info = {
        "encoding": encoding,
        "delimiter": delimiter,
        "newline": "\r\n" if "\r\n" in text else "\n",
        "final_newline": text.endswith(("\n", "\r")),
        "header": header,
        "notes": notes,
    }
    return Dataset("csv", {"data": table}, info)


def write_csv(dataset: Dataset, tables: dict[str, Table]) -> bytes:
    info = dataset.info
    out = io.StringIO(newline="")
    writer = csv.writer(out, delimiter=info["delimiter"], lineterminator=info["newline"])
    writer.writerow(info["header"])
    writer.writerows(tables["data"].df.itertuples(index=False, name=None))
    text = out.getvalue()
    if not info["final_newline"]:
        text = text.removesuffix(info["newline"])
    try:
        return text.encode(info["encoding"])
    except UnicodeEncodeError:
        # A repaired letter may not exist in the old encoding.
        return text.encode("utf-8-sig")


# --- Excel ----------------------------------------------------------------

_PART_RISKS = {
    "xl/drawings/": "Shapes, images or charts",
    "xl/charts/": "Charts",
    "xl/media/": "Images",
    "xl/pivotTables/": "Pivot tables",
    "xl/tables/": "Excel tables",
    "xl/externalLinks/": "Links to other workbooks",
    "xl/comments": "Comments",
    "xl/slicers/": "Slicers",
    "xl/vbaProject.bin": "Macros",
    "xl/activeX/": "Form controls",
}
_XML_RISKS = {
    b"<conditionalFormatting": "Conditional formatting",
    b"<dataValidation": "Data validation rules",
    b"<extLst": "Newer Excel features, such as sparklines",
}


def _open_workbook(data: bytes, **options: Any):
    try:
        return load_workbook(io.BytesIO(data), **options)
    except Exception as error:  # openpyxl raises many types for damaged files
        raise FileError("This Excel file could not be opened. It may be damaged or password protected.") from error


def _scan_risks(data: bytes) -> list[str]:
    found: set[str] = set()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED:
            raise FileError("This workbook is too large when unpacked.")
        for name in archive.namelist():
            found.update(label for prefix, label in _PART_RISKS.items() if name.startswith(prefix))
            if name.startswith("xl/worksheets/") and name.endswith(".xml"):
                xml = archive.read(name)
                found.update(label for mark, label in _XML_RISKS.items() if mark in xml)
                if b"<f>" in xml or b"<f " in xml:
                    found.add("Formulas: stored results stay empty until the file is recalculated in Excel")
    return sorted(found)


def read_xlsx(data: bytes) -> Dataset:
    if not zipfile.is_zipfile(io.BytesIO(data)):
        raise FileError("This is not a valid .xlsx file. Older .xls files are not supported.")
    risks = _scan_risks(data)
    book, cached = _open_workbook(data), _open_workbook(data, data_only=True)
    tables, skipped = {}, []
    for sheet in book.worksheets:
        values = cached[sheet.title]
        grid = [list(row) for row in sheet.iter_rows()]
        start = next((i for i, row in enumerate(grid) if any(not is_empty(c.value) for c in row)), None)
        if start is None or start + 1 >= len(grid):
            skipped.append(sheet.title)
            continue
        used = [any(not is_empty(row[c].value) for row in grid[start:]) for c in range(len(grid[start]))]
        width = max(i for i, u in enumerate(used) if u) + 1
        if width > MAX_COLUMNS:
            raise FileError(f'Sheet "{sheet.title}" has {width} columns. The limit is {MAX_COLUMNS}.')
        last = max(i for i, row in enumerate(grid) if any(not is_empty(c.value) for c in row))
        if last == start:
            skipped.append(sheet.title)
            continue
        rows, locked = [], set()
        for r, row in enumerate(grid[start + 1 : last + 1]):
            line = []
            for c, cell in enumerate(row[:width]):
                if cell.data_type == "f":
                    locked.add((r, c))
                    line.append(values.cell(cell.row, cell.column).value)
                else:
                    line.append(cell.value)
            rows.append(line)
        tables[sheet.title] = Table(
            sheet.title,
            _unique_names([cell.value for cell in grid[start][:width]]),
            _frame(rows, width),
            first_row=start + 2,
            locked=frozenset(locked),
            can_delete_rows=not risks and not sheet.merged_cells.ranges and len(book.worksheets) >= 1,
        )
    if not tables:
        raise FileError("No sheet in this workbook contains a header and data rows.")
    notes = [f'Sheet "{name}" has no data rows and was skipped.' for name in skipped]
    return Dataset("xlsx", tables, {"notes": notes}, risks)


def write_xlsx(original: bytes, dataset: Dataset, tables: dict[str, Table]) -> bytes:
    """Edit only the changed cells in a copy of the original workbook."""
    book = _open_workbook(original)
    for name, table in tables.items():
        before, sheet = dataset.tables[name], book[name]
        for column in before.df.columns:
            old = dict(zip(before.df.index, before.df[column], strict=True))
            for row, value in zip(table.df.index, table.df[column], strict=True):
                previous = old[row]
                if (type(previous), previous) != (type(value), value) and not (is_empty(previous) and is_empty(value)):
                    if (row, column) in before.locked:
                        raise RuntimeError("A formula cell must never be changed")
                    cell = sheet.cell(row + before.first_row, column + 1)
                    cell.value = None if value == "" else value
                    if isinstance(value, str) and value.startswith("="):
                        cell.data_type = "s"  # Text must never turn into a formula.
        for row in sorted(set(before.df.index) - set(table.df.index), reverse=True):
            sheet.delete_rows(row + before.first_row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


# --- entry points ---------------------------------------------------------


def read_file(name: str, data: bytes) -> Dataset:
    if not data:
        raise FileError("This file is empty.")
    if len(data) > MAX_BYTES:
        raise FileError(f"This file is larger than {MAX_BYTES // 1024 // 1024} MB.")
    suffix = PurePath(name).suffix.lower()
    if suffix == ".csv":
        return read_csv(data)
    if suffix == ".xlsx":
        return read_xlsx(data)
    raise FileError("Only .csv and .xlsx files are supported.")


def write_file(original: bytes, dataset: Dataset, tables: dict[str, Table]) -> bytes:
    if all(tables[name] is dataset.tables[name] for name in tables):
        return original
    return write_csv(dataset, tables) if dataset.kind == "csv" else write_xlsx(original, dataset, tables)
