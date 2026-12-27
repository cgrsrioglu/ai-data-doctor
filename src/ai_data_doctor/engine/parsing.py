"""Pure functions that read dates, numbers and damaged text. No function here guesses silently."""

import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

# --- text ---------------------------------------------------------------

_INVISIBLE = dict.fromkeys(map(ord, "\u200b\u200c\u200d\ufeff"), None)
_SPACES = re.compile(r"[ \t\u00a0\u2007\u202f]+")
_MOJIBAKE = re.compile(
    "[ÃÄÅâÂ][\u0080-\u00bf\u0152\u0153\u0160\u0161\u0178\u017d\u017e\u0192\u02c6\u02dc\u2013-\u203a\u20ac\u2122]"
)
_SWAPPED = re.compile("[ÝýÞþÐð]")


def clean_spaces(text: str) -> str:
    return _SPACES.sub(" ", text.translate(_INVISIBLE)).strip()


def fix_encoding(text: str) -> str | None:
    """Return the repaired text, or None when the text is not reversibly damaged."""
    if _MOJIBAKE.search(text):
        for codec in ("cp1252", "latin-1"):
            try:
                fixed = text.encode(codec).decode("utf-8")
            except UnicodeError:
                continue
            if fixed != text:
                return fixed
    if _SWAPPED.search(text):
        try:
            return text.encode("latin-1").decode("cp1254")
        except UnicodeError:
            return None
    return None


_FOLD = str.maketrans("ıİşŞğĞüÜöÖçÇâÂîÎûÛ", "iissgguuooccaaiiuu")


def fold(text: str) -> str:
    """Comparison key that ignores case, Turkish letters, spaces and punctuation."""
    plain = unicodedata.normalize("NFKD", text.translate(_FOLD).lower())
    return re.sub(r"[\W_]+", "", "".join(c for c in plain if not unicodedata.combining(c)))


def pattern(text: str) -> str:
    """Anonymised shape of a value: digits become 9, letter runs become A or a."""
    out = re.sub(r"\d", "9", text)
    out = re.sub(r"[^\W\d_]+", lambda m: ("A" if m[0][0].isupper() else "a") + ("+" if len(m[0]) > 1 else ""), out)
    return out if len(out) <= 40 else out[:37] + "..."


STRONG_NULLS = {"n/a", "#n/a", "null", "nan", "?", "-", "--", "nil", "(null)", "(blank)"}
WEAK_NULLS = {"none", "na", "yok", "unknown", "bilinmiyor", "belirtilmemiş", "boş", "tbd", "missing", "not available"}


def null_strength(text: str) -> str | None:
    key = clean_spaces(text).replace("İ", "i").replace("I", "ı" if "ş" in text.lower() else "i").lower()
    if not key or key in STRONG_NULLS:
        return "strong"
    return "weak" if key in WEAK_NULLS else None


# --- dates --------------------------------------------------------------

_NUMERIC_DATE = re.compile(r"^(\d{1,4})([./-])(\d{1,2})\2(\d{1,4})(?:[ T](\d{1,2}:\d{2}(?::\d{2})?))?$")
_DATE_LIKE = re.compile(r"^\d{1,4}[./-]\d{1,2}[./-]\d{1,4}")
_MONTHS = {
    name: number
    for number, names in enumerate(
        [
            "january jan ocak oca",
            "february feb şubat şub subat",
            "march mar mart",
            "april apr nisan nis",
            "may mayıs mayis",
            "june jun haziran haz",
            "july jul temmuz tem",
            "august aug ağustos ağu agustos",
            "september sep eylül eyl eylul",
            "october oct ekim eki",
            "november nov kasım kas kasim",
            "december dec aralık ara aralik",
        ],
        1,
    )
    for name in names.split()
}
_DAY_FIRST_NAMED = re.compile(r"^(\d{1,2})[ -]([^\W\d_]+)\.?[ -](\d{4})$")
_MONTH_FIRST_NAMED = re.compile(r"^([^\W\d_]+)\.? (\d{1,2}),? (\d{4})$")


@dataclass(frozen=True)
class DateValue:
    """A date-like text. `order` is None when day and month cannot be told apart."""

    first: int
    second: int
    year: int
    order: str | None  # YMD, DMY, MDY, NAMED or None
    sep: str
    padded: bool | None
    time: str = ""

    def resolve(self, order: str | None = None) -> date | None:
        chosen = self.order or order
        if chosen == "DMY":
            return date(self.year, self.second, self.first)
        if chosen in ("MDY", "YMD", "NAMED"):
            return date(self.year, self.first, self.second)
        return None


def _valid(year: int, month: int, day: int) -> bool:
    try:
        date(year, month, day)
    except ValueError:
        return False
    return True


def looks_like_date(text: str) -> bool:
    return bool(_DATE_LIKE.match(text))


def parse_date(text: str) -> DateValue | None:
    text = clean_spaces(text)
    if match := _NUMERIC_DATE.match(text):
        a, sep, b, c, time = match.groups()
        padded = False if (len(b) == 1 or 1 in (len(a), len(c))) else (True if "0" in (a[0], b[0], c[0]) else None)
        if len(a) == 4 and len(c) <= 2:
            if _valid(int(a), int(b), int(c)):
                return DateValue(int(b), int(c), int(a), "YMD", sep, padded, time or "")
            return None
        if len(a) > 2 or len(c) != 4:
            return None
        one, two, year = int(a), int(b), int(c)
        day_first, month_first = _valid(year, two, one), _valid(year, one, two) and sep != "."
        if not (day_first or month_first):
            return None
        if day_first and month_first:
            order = "DMY" if one == two else None
        else:
            order = "DMY" if day_first else "MDY"
        return DateValue(one, two, year, order, sep, padded, time or "")
    if match := _DAY_FIRST_NAMED.match(text):
        day, name, year = match.groups()
    elif match := _MONTH_FIRST_NAMED.match(text):
        name, day, year = match.groups()
    else:
        return None
    month = _MONTHS.get(name.replace("İ", "i").replace("I", "ı").lower()) or _MONTHS.get(name.lower())
    if month and _valid(int(year), month, int(day)):
        return DateValue(month, int(day), int(year), "NAMED", " ", None)
    return None


@dataclass(frozen=True)
class DateStyle:
    """The main date format of a column. `orders` holds proven day/month order per separator."""

    order: str | None
    sep: str
    padded: bool
    orders: tuple[tuple[str, str], ...] = ()

    @property
    def label(self) -> str:
        parts = {"YMD": "YYYY MM DD", "DMY": "DD MM YYYY", "MDY": "MM DD YYYY"}.get(self.order or "")
        return parts.replace(" ", self.sep) if parts else "mixed day/month order"

    def order_for(self, value: DateValue) -> str | None:
        return value.order or dict(self.orders).get(value.sep)

    def conforms(self, value: DateValue) -> bool:
        if value.sep != self.sep or value.order == "NAMED":
            return False
        if value.padded is not None and value.padded != self.padded:
            return False
        if self.order is None:
            return value.order != "YMD"
        return self.order_for(value) in (self.order, None) or (value.first == value.second and self.order != "YMD")


def date_style(values: Counter) -> DateStyle | None:
    """Find the dominant format from {DateValue: count}."""
    if not values:
        return None
    orders = {}
    for sep in "/-.":
        seen = {v.order for v in values if v.sep == sep and v.order in ("DMY", "MDY") and v.first != v.second}
        if len(seen) == 1:
            orders[sep] = seen.pop()
    groups: Counter = Counter()
    for value, count in values.items():
        if value.order != "NAMED":
            group = "YMD" if value.order == "YMD" else "DM"
            groups[(group, value.sep)] += count
    if not groups:
        return DateStyle("YMD", "-", True, tuple(orders.items()))
    (group, sep), _ = groups.most_common(1)[0]
    pads = Counter()
    for value, count in values.items():
        if value.sep == sep and value.padded is not None:
            pads[value.padded] += count
    order = "YMD" if group == "YMD" else orders.get(sep)
    return DateStyle(order, sep, pads[True] >= pads[False], tuple(orders.items()))


def format_date(value: date, order: str, sep: str, padded: bool, time: str = "") -> str:
    day, month = (f"{value.day:02d}", f"{value.month:02d}") if padded else (str(value.day), str(value.month))
    parts = {"YMD": (f"{value.year:04d}", month, day), "DMY": (day, month, f"{value.year:04d}")}
    text = sep.join(parts.get(order, (month, day, f"{value.year:04d}")))
    return f"{text} {time}" if time else text


# --- numbers ------------------------------------------------------------

_SYMBOL = r"(?:[₺$€£%]|TL|TRY|USD|EUR|GBP)"
_NUMBER = re.compile(rf"^({_SYMBOL})?\s*([+-]?)([\d.,]*\d)\s*({_SYMBOL})?$", re.IGNORECASE)
_GROUPED = {
    ".": re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$"),
    ",": re.compile(r"^\d{1,3}(?:\.\d{3})+(?:,\d+)?$"),
}
_PLAIN = {".": re.compile(r"^\d+\.\d+$"), ",": re.compile(r"^\d+,\d+$")}


@dataclass(frozen=True)
class NumberReading:
    value: Decimal
    decimal: str | None  # decimal separator this reading assumes; None for a plain integer
    places: int
    grouped: bool


@dataclass(frozen=True)
class NumberValue:
    readings: tuple[NumberReading, ...]
    symbol: str = ""

    @property
    def ambiguous(self) -> bool:
        return len(self.readings) > 1


def parse_number(text: str) -> NumberValue | None:
    match = _NUMBER.match(clean_spaces(text))
    if not match:
        return None
    before, sign, body, after = match.groups()
    symbol = before or after or ""
    minus = "-" if sign == "-" else ""
    if body.isdigit():
        return NumberValue((NumberReading(Decimal(minus + body), None, 0, False),), symbol)
    readings = []
    for decimal, thousands in ((".", ","), (",", ".")):
        for grouped, rule in ((True, _GROUPED[decimal]), (False, _PLAIN[decimal])):
            if rule.match(body):
                plain = body.replace(thousands, "").replace(decimal, ".")
                places = len(body.rsplit(decimal, 1)[1]) if decimal in body else 0
                readings.append(NumberReading(Decimal(minus + plain), decimal, places, grouped))
    return NumberValue(tuple(readings), symbol) if readings else None


@dataclass(frozen=True)
class NumberStyle:
    decimal: str | None  # None: the column gives no evidence of a decimal separator
    grouped: bool
    places: int | None  # most common number of decimal places
    symbol: str = ""
    native: bool = False

    @property
    def label(self) -> str:
        if self.native:
            return "real numbers"
        return format_number(Decimal("1234.56"), 2, self.decimal or ".", self.grouped)

    def reading(self, value: NumberValue) -> NumberReading | None:
        """The reading that fits this column's own separator, if there is one."""
        if not value.ambiguous:
            return value.readings[0]
        fits = [r for r in value.readings if r.decimal == self.decimal and r.grouped <= self.grouped]
        return fits[0] if fits else None

    def suggestion(self, value: NumberValue) -> NumberReading | None:
        """Best supported reading of an ambiguous value, using the usual decimal places."""
        grouped = next((r for r in value.readings if r.grouped), None)
        return grouped if grouped and self.places is not None and self.places != 3 else None

    def conforms(self, value: NumberValue) -> bool:
        reading = self.reading(value)
        if reading is None or self.native or value.symbol.lower() != self.symbol.lower():
            return False
        if reading.decimal is None:
            return not (self.grouped and abs(reading.value) >= 1000)
        if self.decimal and reading.decimal != self.decimal:
            return False
        return abs(reading.value) < 1000 or reading.grouped == self.grouped


def number_style(values: Counter, native: int = 0) -> NumberStyle:
    decimals, places, symbols, grouping = Counter(), Counter(), Counter(), Counter()
    for value, count in values.items():
        symbols[value.symbol] += count
        if value.ambiguous:
            continue
        reading = value.readings[0]
        places[reading.places] += count
        if reading.decimal:
            decimals[reading.decimal] += count
        if abs(reading.value) >= 1000:
            grouping[reading.grouped] += count
    return NumberStyle(
        decimal=decimals.most_common(1)[0][0] if decimals else None,
        # A few odd values must not define the style of the whole column.
        grouped=grouping[True] > max(grouping[False], 2),
        places=places.most_common(1)[0][0] if places else None,
        symbol=symbols.most_common(1)[0][0] if symbols else "",
        native=native > sum(values.values()),
    )


def format_number(value: Decimal, places: int, decimal: str, grouped: bool) -> str:
    text = f"{value:,.{places}f}" if grouped else f"{value:.{places}f}"
    return text if decimal == "." else text.translate(str.maketrans(",.", ".,"))
