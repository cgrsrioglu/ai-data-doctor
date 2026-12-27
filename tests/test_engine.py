import io
from datetime import datetime

import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.chart import BarChart, Reference

from ai_data_doctor.engine.models import Problem, Risk
from ai_data_doctor.engine.repairs import RepairError, preview
from ai_data_doctor.engine.table import FileError, read_file

from .conftest import make_csv, orders


def found(session, problem):
    return {c for f in session.findings if f.active and f.problem == problem for c in f.cells}


def approve_all(service, session):
    for proposal in list(session.proposals):
        option = next((o for o in proposal.options if o.suggested), None)
        if proposal.status == "pending" and option:
            service.decide(session, proposal.id, option.fingerprint)


def test_clean_file_has_no_findings_and_full_score(session):
    result = session(orders())
    assert result.findings == []
    assert result.score_before["score"] == 100


def test_every_problem_is_found_in_its_cell(session):
    data = orders(
        r2="S002; İzmir;102,50;03.04.2026",
        r3="S003;istanbul;103,50;04.04.2026",
        r4="S004;Ä°zmir;104,50;2026-04-05",
        r5="S005;;1,105.50;06.04.2026",
        r6="S006;İstanbul;N/A;31.02.2026",
        r7="S007;Ankara;abc;08/04/2026",
        r8="S001;İzmir;999999,00;09.04.2026",
        r9="S000;İstanbul;100,50;01.04.2026",
    )
    result = session(data)
    assert found(result, Problem.WHITESPACE) == {(2, 1)}
    assert found(result, Problem.CATEGORY) == {(3, 1)}
    assert found(result, Problem.ENCODING) == {(4, 1)}
    assert (4, 3) in found(result, Problem.DATE_FORMAT)
    assert found(result, Problem.MISSING) == {(5, 1)}
    assert found(result, Problem.NUMBER_FORMAT) == {(5, 2)}
    assert found(result, Problem.DISGUISED_NULL) == {(6, 2)}
    assert found(result, Problem.INVALID_DATE) == {(6, 3)}
    assert found(result, Problem.TYPE_MISMATCH) == {(7, 2)}
    assert found(result, Problem.DUPLICATE_KEY) == {(8, -1)}
    assert (8, 2) in found(result, Problem.OUTLIER)
    assert found(result, Problem.DUPLICATE_ROW) == {(9, -1)}


def test_unclear_date_is_never_given_a_suggestion(session):
    result = session(orders(r7="S007;Ankara;107,50;08/04/2026"))
    proposal = next(p for p in result.proposals if p.operation == "standardize_dates")
    assert proposal.risk == Risk.AMBIGUOUS
    assert {o.changes[0].after for o in proposal.options} == {"08.04.2026", "04.08.2026"}
    assert not any(o.suggested for o in proposal.options)


def test_valid_none_answers_are_not_treated_as_missing(session):
    rows = [f"A{i:03d};{['None', 'Vegan', 'Halal'][i % 3]}" for i in range(60)]
    result = session(make_csv(rows, "id;diet"))
    assert found(result, Problem.DISGUISED_NULL) == set()
    assert any(f.hint and f.problem == Problem.DISGUISED_NULL for f in result.findings)


def test_leading_zeros_survive(service, session):
    rows = [f"{i:05d}; Ankara" if i == 3 else f"{i:05d};Ankara" for i in range(40)]
    result = session(make_csv(rows, "code;city"))
    approve_all(service, result)
    data, check = service.export(result)
    assert check["passed"]
    assert b"00003;Ankara" in data


@pytest.mark.parametrize("encoding", ["utf-8", "utf-8-sig", "cp1254", "utf-16"])
def test_encoding_is_kept(service, session, encoding):
    data = orders(r2="S002; İzmir;102,50;03.04.2026").decode().encode(encoding)
    result = session(data)
    approve_all(service, result)
    repaired, check = service.export(result)
    assert check["passed"]
    assert repaired.decode(encoding) == data.decode(encoding).replace("; İzmir", ";İzmir")


def test_unchanged_export_is_identical(service, session):
    data = orders(r2="S002; İzmir;102,50;03.04.2026").replace(b"\n", b"\r\n")
    assert service.export(session(data))[0] == data


@pytest.mark.parametrize(
    ("name", "data", "message"),
    [
        ("a.csv", b"", "empty"),
        ("a.csv", b"  \n ", "empty"),
        ("a.csv", b"a,b\n", "no data rows"),
        ("a.csv", b"a,b\n1,2,3\n", "3 values"),
        ("a.csv", b'a,b\n"1,2\n', "damaged"),
        ("a.csv", b"\x00\x01\x02,b\n1,2", "text CSV"),
        ("a.xls", b"abc", "supported"),
        ("a.xlsx", b"not a zip", "valid .xlsx"),
        ("a.xlsx", b"PK\x05\x06" + b"\0" * 18, "could not be opened"),
    ],
)
def test_bad_files_give_a_clear_message(name, data, message):
    with pytest.raises(FileError, match=message):
        read_file(name, data)


@pytest.mark.parametrize(
    "data", [b"a\n1", b"a,a\n1,2", b"a,b\n1,\n,", b'a,b\n"x\ny",2', b"a;b\n;;".replace(b";;", b";")]
)
def test_small_files_work(service, session, data):
    result = session(data)
    assert service.export(result)[1]["passed"]


def test_repair_parameters_are_validated(session):
    result = session(orders())
    table, columns = result.tables["data"], result.columns["data"]
    for operation, column, params in [
        ("run_python", 1, {}),
        ("merge_categories", 1, {"mapping": {"Ankara": "Paris"}}),
        ("merge_categories", 1, {"mapping": {"Ankara": "İzmir", "İzmir": "Ankara"}}),
        ("standardize_dates", 1, {"order": "YMD"}),
        ("standardize_dates", 3, {"order": "YMD", "code": "x"}),
        ("trim_whitespace", 99, {}),
        ("trim_whitespace", None, {}),
    ]:
        with pytest.raises(RepairError):
            preview(table, columns, operation, column, params)


# --- Excel ------------------------------------------------------------------


def workbook(formula=False, chart=False) -> bytes:
    book = Workbook()
    sheet = book.active
    sheet.title = "Stock"
    sheet.append(["code", "price", "added", "shop"])
    for i in range(40):
        sheet.append([f"{i:04d}", 10.5 + i, datetime(2026, 1, i % 28 + 1), ["Kadıköy", "Bornova"][i % 2]])
    sheet["B5"], sheet["C6"], sheet["D7"] = "1.234,50", "2026-02-03", " Kadıköy"
    if formula:
        sheet["F1"], sheet["F2"] = "total", "=SUM(B2:B4)"
    if chart:
        bars = BarChart()
        bars.add_data(Reference(sheet, min_col=2, min_row=1, max_row=5))
        sheet.add_chart(bars, "H2")
    book.create_sheet("Notes")["A1"] = "Do not touch"
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_excel_types_and_other_sheets_are_kept(service, session):
    result = session(workbook(), "stock.xlsx")
    assert result.dataset.risks == []
    approve_all(service, result)
    data, check = service.export(result)
    assert check["passed"], check
    book = load_workbook(io.BytesIO(data))
    sheet = book["Stock"]
    assert (sheet["A2"].value, sheet["B5"].value, sheet["C6"].value) == ("0000", 1234.5, datetime(2026, 2, 3))
    assert sheet["D7"].value == "Kadıköy"
    assert book["Notes"]["A1"].value == "Do not touch"


@pytest.mark.parametrize(("options", "label"), [({"formula": True}, "Formulas"), ({"chart": True}, "Charts")])
def test_content_at_risk_blocks_repair_until_accepted(service, session, options, label):
    result = session(workbook(**options), "stock.xlsx")
    assert any(label in r for r in result.dataset.risks)
    proposal = next(p for p in result.proposals if p.operation == "trim_whitespace")
    with pytest.raises(PermissionError, match="Accept"):
        service.decide(result, proposal.id, proposal.options[0].fingerprint)
    service.accept_risks(result)
    service.decide(result, proposal.id, proposal.options[0].fingerprint)
    assert service.export(result)[1]["passed"]


def test_formulas_are_never_overwritten(service, session):
    result = session(workbook(formula=True), "stock.xlsx")
    service.accept_risks(result)
    approve_all(service, result)
    sheet = load_workbook(io.BytesIO(service.export(result)[0]))["Stock"]
    assert sheet["F2"].value == "=SUM(B2:B4)"
    assert not any(p.operation == "remove_duplicate_rows" for p in result.proposals)


def test_text_that_looks_like_a_formula_stays_text(service, session):
    book = Workbook()
    book.active.append(["code", "note"])
    for i in range(30):
        book.active.append([f"A{i}", "fine"])
    book.active["B5"] = " =1+1"
    out = io.BytesIO()
    book.save(out)
    result = session(out.getvalue(), "a.xlsx")
    approve_all(service, result)
    cell = load_workbook(io.BytesIO(service.export(result)[0])).active["B5"]
    assert (cell.value, cell.data_type) == ("=1+1", "s")
