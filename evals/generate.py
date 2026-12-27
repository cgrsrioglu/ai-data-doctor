"""Creates clean data and damages it. Every injected defect is recorded, so the answers are known."""

import csv
import io
import random
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from openpyxl import Workbook

from .specs import Col, Spec

FLAG_ONLY = object()  # No repair can be known to be correct. Any repair is a guess.


@dataclass
class Defect:
    row: int  # row in the damaged file
    column: int  # -1 for row problems
    problem: str
    kind: str  # subtype, for the report
    expected: Any = FLAG_ONLY


@dataclass
class Case:
    spec: Spec
    data: bytes
    filename: str
    rows: list[list[Any]]  # damaged values
    defects: list[Defect] = field(default_factory=list)


def _money(rng: random.Random, col: Col) -> float:
    # Skewed like real prices. A few values near the top are correct and act as traps.
    return round(col.low + (col.high - col.low) * rng.betavariate(1.6, 4.5), 2)


class Generator:
    def __init__(self, spec: Spec):
        self.spec, self.rng = spec, random.Random(spec.seed)
        self.native = spec.format == "xlsx"
        self.names = [c.name for c in spec.columns]

    # --- clean data ---------------------------------------------------------

    def show_date(self, value: datetime) -> Any:
        return value if self.native else value.strftime(self.spec.date_format)

    def show_money(self, value: float) -> Any:
        return value if self.native else f"{value:.2f}".replace(".", self.spec.decimal)

    def clean(self) -> list[list[Any]]:
        rows, start = [], datetime(2024, 1, 3)
        for i in range(self.spec.rows):
            record: dict[str, Any] = {}
            opened = start + timedelta(days=self.rng.randrange(700))
            for col in self.spec.columns:
                rng = self.rng
                match col.kind:
                    case "key":
                        value = f"{col.prefix}{1000 + i}"
                    case "category" | "text":
                        weights = col.weights or [1] * len(col.values)
                        value = rng.choices(col.values, weights)[0]
                        if col.kind == "text":
                            value = f"{value} {rng.randrange(100, 999)}"
                    case "money":
                        value = self.show_money(_money(rng, col))
                    case "count":
                        number = rng.randint(int(col.low), int(col.high))
                        value = number if self.native else str(number)
                    case "date":
                        value = self.show_date(opened)
                    case "optional":
                        value = rng.choice(col.values) if rng.random() < 0.35 else ""
                    case "closing":
                        is_open = record[col.depends] in col.open_values
                        value = "" if is_open else self.show_date(opened + timedelta(days=rng.randrange(1, 25)))
                    case _:
                        raise ValueError(col.kind)
                record[col.name] = value
            rows.append(list(record.values()))
        return rows

    # --- damage -------------------------------------------------------------

    def build(self) -> Case:
        rows = self.clean()
        defects: list[Defect] = []
        if self.spec.damaged:
            self.free = {(r, c) for r in range(5, len(rows)) for c in range(len(self.names))}
            for problem in (
                self.category, self.encoding, self.whitespace, self.disguised, self.dates, self.numbers,
                self.outliers, self.mismatch, self.missing, self.repeated_keys,
            ):  # fmt: skip
                problem(rows, defects)
            rows, defects = self.repeated_rows(rows, defects)
        suffix = self.spec.format
        data = self.to_xlsx(rows) if self.native else self.to_csv(rows)
        return Case(self.spec, data, f"{self.spec.name}.{suffix}", rows, defects)

    def pick(self, rows: list, column: int, count: int, test=lambda v: True) -> list[int]:
        """Rows whose cell is still undamaged, filled and suitable. Each cell gets at most one defect."""
        options = [
            r for r in range(len(rows)) if (r, column) in self.free and rows[r][column] != "" and test(rows[r][column])
        ]
        chosen = self.rng.sample(options, min(count, len(options)))
        self.free -= {(r, column) for r in chosen}
        return chosen

    def of_kind(self, *kinds: str) -> list[tuple[int, Col]]:
        return [(i, c) for i, c in enumerate(self.spec.columns) if c.kind in kinds]

    def put(self, rows, defects, r, c, value, problem, kind, expected=FLAG_ONLY) -> None:
        rows[r][c] = value
        defects.append(Defect(r, c, problem, kind, expected))

    def category(self, rows, defects) -> None:
        for c, col in self.of_kind("category"):
            for variant, canonical in col.synonyms.items():
                for r in self.pick(rows, c, self.rng.randint(1, 3), lambda v, k=canonical: v == k):
                    self.put(rows, defects, r, c, variant, "category_variant", "meaning", canonical)
            if not col.spelling:
                continue
            for change in (_lower, _upper, _plain):
                for r in self.pick(rows, c, 1, lambda v, f=change: f(v) != v):
                    self.put(rows, defects, r, c, change(rows[r][c]), "category_variant", "spelling", rows[r][c])

    def encoding(self, rows, defects) -> None:
        def damage(value: str) -> str:
            return value.encode("utf-8").decode("cp1252", errors="strict")

        def works(value: Any) -> bool:
            try:
                return isinstance(value, str) and damage(value) != value
            except UnicodeDecodeError:
                return False

        for c, col in self.of_kind("category", "text"):
            if col.kind == "text" or col.spelling:
                for r in self.pick(rows, c, 2, works):
                    self.put(rows, defects, r, c, damage(rows[r][c]), "encoding", "mojibake", rows[r][c])

    def whitespace(self, rows, defects) -> None:
        shapes = [lambda v: f" {v}", lambda v: f"{v}  ", lambda v: f"\u00a0{v}", lambda v: v.replace(" ", "  ")]
        for c, _ in self.of_kind("category", "text", "key"):
            for r in self.pick(rows, c, 2):
                shape = self.rng.choice(shapes[:3] + (shapes[3:] if " " in rows[r][c] else []))
                self.put(rows, defects, r, c, shape(rows[r][c]), "whitespace", "spaces", rows[r][c])

    def disguised(self, rows, defects) -> None:
        tokens = ["N/A", "-", "null", "?"] + (["bilinmiyor"] if self.spec.language == "tr" else ["unknown"])
        for c, _ in self.of_kind("category", "money", "date", "text"):
            for r in self.pick(rows, c, 1):
                self.put(rows, defects, r, c, self.rng.choice(tokens), "disguised_null", "placeholder", "")

    def dates(self, rows, defects) -> None:
        other = [
            f for f in ("%Y-%m-%d", "%d.%m.%Y", "%Y/%m/%d", "%d %B %Y") if f != self.spec.date_format or self.native
        ]
        for c, _ in self.of_kind("date", "closing"):
            for r in self.pick(rows, c, 3):
                clean = rows[r][c]
                day = clean if self.native else datetime.strptime(clean, self.spec.date_format)
                self.put(rows, defects, r, c, day.strftime(self.rng.choice(other)), "date_format", "clear", clean)
            if self.native or "/" not in self.spec.date_format:
                # Day and month cannot be told apart and no other row gives evidence.
                def unclear(v: Any) -> bool:
                    d = v if self.native else datetime.strptime(v, self.spec.date_format)
                    return d.day <= 12 and d.day != d.month

                for r in self.pick(rows, c, 1, unclear):
                    day = rows[r][c] if self.native else datetime.strptime(rows[r][c], self.spec.date_format)
                    self.put(rows, defects, r, c, day.strftime("%d/%m/%Y"), "date_format", "ambiguous")
            for r in self.pick(rows, c, 1):
                bad = {"%d.%m.%Y": "31.02.2025", "%m/%d/%Y": "02/30/2025", "%d/%m/%Y": "30/02/2025"}
                value = bad.get(self.spec.date_format, "2025-02-30") if not self.native else "2025-02-30"
                self.put(rows, defects, r, c, value, "invalid_date", "impossible")

    def numbers(self, rows, defects) -> None:
        for c, _ in self.of_kind("money"):

            def value(v: Any) -> float:
                return v if self.native else float(v.replace(",", "."))

            def text(v: float, decimal: str) -> str:
                shown = f"{v:,.2f}"
                return shown if decimal == "." else shown.translate(str.maketrans(",.", ".,"))

            wrong = "," if self.spec.decimal == "." else "."
            for r in self.pick(rows, c, 3):
                self.put(rows, defects, r, c, text(value(rows[r][c]), wrong), "number_format", "separator", rows[r][c])
            for r in self.pick(rows, c, 1, lambda v: value(v) >= 1000):
                self.put(
                    rows,
                    defects,
                    r,
                    c,
                    text(value(rows[r][c]), self.spec.decimal),
                    "number_format",
                    "grouping",
                    rows[r][c],
                )

    def outliers(self, rows, defects) -> None:
        for c, col in self.of_kind("money", "count"):
            for factor in (1000, -1) if col.kind == "money" else (500,):
                for r in self.pick(rows, c, 1, lambda v: v not in (0, "0")):
                    number = rows[r][c] if self.native else float(rows[r][c].replace(",", "."))
                    number = round(number * factor, 2)
                    if col.kind == "count":
                        number = int(max(number, factor))
                        shown = number if self.native else str(number)
                    else:
                        shown = self.show_money(number)
                    self.put(rows, defects, r, c, shown, "outlier", "negative" if factor < 0 else "too_large")

    def mismatch(self, rows, defects) -> None:
        words = ["ücretsiz", "sonra"] if self.spec.language == "tr" else ["free", "ask later"]
        for c, _ in self.of_kind("money", "count"):
            for r in self.pick(rows, c, 1):
                self.put(rows, defects, r, c, self.rng.choice(words), "type_mismatch", "text_in_number")

    def missing(self, rows, defects) -> None:
        for c, _ in self.of_kind("category", "money", "date", "closing"):
            for r in self.pick(rows, c, 2):
                self.put(rows, defects, r, c, "", "missing_value", "empty")

    def repeated_keys(self, rows, defects) -> None:
        c = next(i for i, col in enumerate(self.spec.columns) if col.kind == "key")
        for r in self.pick(rows, c, 2):
            source = self.rng.choice([k for k in range(4)])
            rows[r][c] = rows[source][c]
            defects.append(Defect(r, -1, "duplicate_key", "reused"))

    def repeated_rows(self, rows, defects) -> tuple[list, list]:
        damaged = {d.row for d in defects}
        for source in self.rng.sample([r for r in range(5, len(rows)) if r not in damaged], 3):
            at = self.rng.randint(source + 1, len(rows))
            rows = rows[:at] + [list(rows[source])] + rows[at:]
            for d in defects:
                d.row += d.row >= at
            defects.append(Defect(at, -1, "duplicate_row", "copy", "removed"))
        return rows, defects

    # --- files --------------------------------------------------------------

    def to_csv(self, rows) -> bytes:
        out = io.StringIO(newline="")
        writer = csv.writer(out, delimiter=self.spec.delimiter, lineterminator="\n")
        writer.writerows([self.names, *rows])
        text = out.getvalue()
        try:
            return text.encode(self.spec.encoding)
        except UnicodeEncodeError:
            return text.encode("utf-8")  # Damaged letters may not exist in the legacy encoding.

    def to_xlsx(self, rows) -> bytes:
        book = Workbook()
        book.active.title = "Data"
        for row in [self.names, *rows]:
            book.active.append([None if v == "" else v for v in row])
        out = io.BytesIO()
        book.save(out)
        return out.getvalue()


def _lower(value: str) -> str:
    return value.replace("İ", "i").replace("I", "ı" if re.search("[ğşıİ]", value) else "i").lower()


def _upper(value: str) -> str:
    return value.replace("i", "İ").upper() if re.search("[çğıöşüİ]", value) else value.upper()


def _plain(value: str) -> str:
    return value.translate(str.maketrans("ıİşŞğĞüÜöÖçÇé", "iIsSgGuUoOcCe"))


def generate(spec: Spec) -> Case:
    return Generator(spec).build()
