from collections import Counter
from decimal import Decimal

import pytest

from ai_data_doctor.engine import parsing as p


@pytest.mark.parametrize(
    ("text", "order"),
    [
        ("2026-04-03", "YMD"),
        ("03.04.2026", None),
        ("25/04/2026", "DMY"),
        ("04/25/2026", "MDY"),
        ("03/04/2026", None),
        ("04/04/2026", "DMY"),
        ("3 Nisan 2026", "NAMED"),
        ("April 3, 2026", "NAMED"),
    ],
)
def test_date_order(text, order):
    parsed = p.parse_date(text)
    # Dots are used for day-first dates only.
    assert parsed.order == ("DMY" if "." in text else order)


@pytest.mark.parametrize("text", ["31.02.2026", "2026-13-01", "00/00/2026", "abc", "1.234,56", "12.5"])
def test_not_a_date(text):
    assert p.parse_date(text) is None


def test_column_evidence_resolves_day_and_month():
    style = p.date_style(Counter(p.parse_date(t) for t in ["2026-01-02"] * 9 + ["25/04/2026", "03/04/2026"]))
    assert style.order_for(p.parse_date("03/04/2026")) == "DMY"
    alone = p.date_style(Counter(p.parse_date(t) for t in ["2026-01-02"] * 9 + ["03/04/2026"]))
    assert alone.order_for(p.parse_date("03/04/2026")) is None


@pytest.mark.parametrize(
    ("text", "value"),
    [
        ("1.234,56", "1234.56"),
        ("1,234.56", "1234.56"),
        ("-12,5", "-12.5"),
        ("1.234.567", "1234567"),
        ("₺ 12,50", "12.50"),
    ],
)
def test_clear_numbers(text, value):
    parsed = p.parse_number(text)
    assert not parsed.ambiguous
    assert parsed.readings[0].value == Decimal(value)


@pytest.mark.parametrize("text", ["1.234", "1,234"])
def test_unclear_numbers_keep_both_readings(text):
    assert {r.value for r in p.parse_number(text).readings} == {Decimal("1234"), Decimal("1.234")}


@pytest.mark.parametrize("text", ["12a", "1.2.3", "1,23,456.7", "", "--5", "10.04.2026"])
def test_not_a_number(text):
    assert p.parse_number(text) is None


@pytest.mark.parametrize("original", ["İstanbul", "Iğdır", "Çankaya şubesi", "Gümüşhane", "Café", "Öğle"])
def test_encoding_round_trip(original):
    damaged = original.encode("utf-8").decode("cp1252", errors="replace")
    if "\ufffd" not in damaged:
        assert p.fix_encoding(damaged) == original
    assert p.fix_encoding(original) is None


def test_swapped_turkish_letters():
    assert p.fix_encoding("Ýstanbul") == "İstanbul"
    assert p.fix_encoding("Iðdýr") == "Iğdır"


def test_fold_ignores_turkish_case_and_accents():
    assert len({p.fold(v) for v in ("İstanbul", "ISTANBUL", "istanbul", "Istanbul ")}) == 1
    assert p.fold("Décor") == p.fold("decor")
    assert p.fold("Karabük") != p.fold("Karaman")


def test_pattern_hides_content():
    assert p.pattern("Ali 05321234567") == "A+ 99999999999"
