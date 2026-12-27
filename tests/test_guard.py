import pytest

from ai_data_doctor.guard import Approval, ApprovalError, apply_repair
from ai_data_doctor.service import SessionError

from .conftest import orders

DAMAGED = orders(
    r2="S002; İzmir;102,50;03.04.2026", r3="S003;istanbul;103,50;04.04.2026", r4="S004;İzmir ;N/A;05.04.2026"
)


@pytest.fixture
def damaged(session):
    return session(DAMAGED)


def get(session, operation):
    return next(p for p in session.proposals if p.operation == operation)


def test_nothing_changes_without_approval(service, damaged):
    proposal = get(damaged, "trim_whitespace")
    table, columns = damaged.tables["data"], damaged.columns["data"]
    with pytest.raises(ApprovalError):
        apply_repair(table, columns, damaged.file_hash, proposal, None, True)
    assert service.export(damaged)[0] == DAMAGED


def test_wrong_or_foreign_approval_is_refused(service, damaged):
    space, null = get(damaged, "trim_whitespace"), get(damaged, "nulls_to_empty")
    with pytest.raises(ApprovalError, match="changed after"):
        service.decide(damaged, space.id, null.options[0].fingerprint)
    table, columns = damaged.tables["data"], damaged.columns["data"]
    with pytest.raises(ApprovalError, match="another repair"):
        approval = Approval(null.id, space.options[0].fingerprint, True)
        apply_repair(table, columns, damaged.file_hash, space, approval, True)


def test_tampered_parameters_are_refused(service, damaged):
    proposal = get(damaged, "nulls_to_empty")
    mark = proposal.options[0].fingerprint
    proposal.options[0].params = {"tokens": ["N/A", "102,50"]}
    with pytest.raises(ApprovalError, match="data changed"):
        service.decide(damaged, proposal.id, mark)
    assert service.export(damaged)[0] == DAMAGED


def test_risky_repairs_cannot_be_approved_as_a_group(service, damaged):
    proposal = get(damaged, "nulls_to_empty")
    with pytest.raises(ApprovalError, match="one by one"):
        service.decide(damaged, proposal.id, proposal.options[0].fingerprint, individual=False)


def test_a_repair_is_applied_once(service, damaged):
    proposal = get(damaged, "trim_whitespace")
    mark = proposal.options[0].fingerprint
    service.decide(damaged, proposal.id, mark)
    with pytest.raises(ApprovalError, match="already"):
        service.decide(damaged, proposal.id, mark)


def test_undo_restores_the_original_bytes(service, damaged):
    for operation in ("trim_whitespace", "nulls_to_empty", "merge_categories"):
        proposal = get(damaged, operation)
        service.decide(damaged, proposal.id, proposal.options[0].fingerprint)
    assert service.export(damaged)[1]["changed_cells"] == 4
    for operation in list(damaged.operations):
        service.undo(damaged, operation.id)
        assert service.export(damaged)[1]["passed"]
    assert [v for v in damaged.tables["data"].df.values.tolist()] == damaged.dataset.tables["data"].df.values.tolist()
    with pytest.raises(SessionError):
        service.undo(damaged, "o1")


def test_dependent_repair_needs_approval_again_after_undo(service, session):
    # " istanbul" is first trimmed and then merged, so the merge depends on the trimming.
    result = session(orders(r3="S003; istanbul;103,50;04.04.2026", r6="S006;istanbul;106,50;07.04.2026"))
    for operation in ("trim_whitespace", "merge_categories"):
        proposal = get(result, operation)
        service.decide(result, proposal.id, proposal.options[0].fingerprint)
    reopened = service.undo(result, "o1")
    assert reopened == [get(result, "merge_categories").id]
    assert service.export(result)[1] | {"original_unchanged": True} == {
        "passed": True, "problems": [], "changed_cells": 0, "removed_rows": 0, "unapproved_changes": 0,
        "original_unchanged": True,
    }  # fmt: skip


def test_session_survives_a_restart(service, damaged):
    proposal = get(damaged, "trim_whitespace")
    service.decide(damaged, proposal.id, proposal.options[0].fingerprint)
    before = service.export(damaged)
    service._open.clear()
    again = service.get(damaged.id)
    assert again is not damaged
    assert service.export(again) == before
    assert again.score_after == damaged.score_after


def test_changed_original_is_detected(service, damaged):
    path = service.files / damaged.id / "original.csv"
    path.chmod(0o600)
    path.write_bytes(DAMAGED + b"\nx;y;1;2")
    with pytest.raises(SessionError, match="changed outside"):
        service.export(damaged)


def test_deleting_a_session_removes_its_files(service, damaged):
    service.delete(damaged.id)
    assert not (service.files / damaged.id).exists()
    with pytest.raises(KeyError):
        service.get(damaged.id)


def test_score_rises_only_through_real_repairs(service, damaged):
    start = damaged.score_after["score"]
    trim, null = get(damaged, "trim_whitespace"), get(damaged, "nulls_to_empty")
    service.decide(damaged, trim.id, trim.options[0].fingerprint)
    better = damaged.score_after["score"]
    assert better > start
    # An honest empty cell is still a missing value, so the score must not rise.
    service.decide(damaged, null.id, null.options[0].fingerprint)
    assert damaged.score_after["score"] == better


def test_memory_is_only_a_suggestion(service, damaged):
    proposal = get(damaged, "merge_categories")
    service.decide(damaged, proposal.id, proposal.options[0].fingerprint, remember=True)
    assert service.store.memories("city")
    second = service.create("next.csv", DAMAGED)
    service.analyze(second)
    assert all(p.status == "pending" for p in second.proposals)
    assert service.export(second)[0] == DAMAGED
