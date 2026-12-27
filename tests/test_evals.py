"""The scorer is tested too, because a wrong scorer would make every published number wrong."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

from evals.generate import Case, Defect, generate
from evals.score import Counts, metrics, score_detection, score_repair, verdict
from evals.specs import DEVELOPMENT, FINAL, FIRST_FINAL, SECOND_FINAL, Col, Spec

SPEC = Spec("t", "en", "csv", 3, 1, (Col("id", "key"), Col("city", "category")))
ROWS = [["1", "Rome"], ["2", "rome"], ["3", ""], ["1", "Rome"]]


def case() -> Case:
    defects = [
        Defect(1, 1, "category_variant", "spelling", "Rome"),
        Defect(2, 1, "missing_value", "empty"),
        Defect(3, -1, "duplicate_row", "copy", "removed"),
    ]
    return Case(SPEC, b"", "t.csv", ROWS, defects)


def final(**changes):
    return {i: list(r) for i, r in enumerate(ROWS)} | {int(k[1:]): v for k, v in changes.items()}


def test_perfect_result():
    c = score_detection(case(), {(1, 1, "category_variant"), (2, 1, "missing_value"), (3, -1, "duplicate_row")})
    fixed = final(r1=["2", "Rome"])
    del fixed[3]
    c.add(score_repair(case(), fixed, {(1, 1), (3, None)}, {(1, 1), (3, None)}))
    c.originals_kept, c.operations, c.operations_logged = 1, 2, 2
    assert all(verdict(metrics(c)).values())
    assert (c.correct_repairs, c.repairs_of_defects, c.missed_repairs, c.false_repair_proposals) == (2, 2, 0, 0)


def test_doing_nothing_does_not_pass():
    c = score_detection(case(), set())
    c.add(score_repair(case(), final(), set(), set()))
    values = metrics(c)
    assert values["recall"] == 0
    assert (
        values["precision"] is values["repair_rate"] is values["preservation"] is values["unapproved_changes"] is None
    )
    assert not any(
        verdict(values)[k] for k in ("recall", "precision", "repair_rate", "preservation", "unapproved_changes")
    )
    assert c.missed_repairs == 2


def test_empty_counts_never_pass():
    assert not any(verdict(metrics(Counts())).values())


def test_guessing_a_missing_value_is_wrong():
    c = score_repair(case(), final(r2=["3", "Rome"]), {(2, 1)}, {(2, 1)})
    assert (c.repairs_of_defects, c.correct_repairs) == (1, 0)


def test_harm_and_unapproved_changes_are_counted():
    c = score_repair(case(), final(r0=["1", "Paris"]), set(), {(0, 1)})
    assert (c.healthy - c.healthy_kept, c.unapproved, c.false_repair_proposals) == (1, 1, 1)
    gone = final()
    del gone[0]
    c = score_repair(case(), gone, set(), set())
    assert (c.healthy - c.healthy_kept, c.unapproved) == (2, 1)


def test_place_and_type_must_both_match():
    c = score_detection(case(), {(1, 1, "whitespace"), (0, 1, "category_variant")})
    assert (c.found, c.findings) == (0, 2)


@pytest.mark.parametrize("spec", [*DEVELOPMENT, *FIRST_FINAL, *SECOND_FINAL, *FINAL], ids=lambda s: s.name)
def test_generated_answers_are_sound(spec):
    first, second = generate(spec), generate(spec)
    assert first.rows == second.rows
    places = [(d.row, d.column) for d in first.defects]
    assert len(places) == len(set(places))
    assert bool(first.defects) == spec.damaged


def test_final_set_is_large_and_separate():
    cases = [generate(s) for s in FINAL]
    assert (len(cases), sum(s.damaged for s in FINAL)) == (10, 8)
    assert sum(len(c.defects) for c in cases) >= 200
    development = {c.name for s in (*DEVELOPMENT, *FIRST_FINAL, *SECOND_FINAL) for c in s.columns}
    assert not development & {c.name for s in FINAL for c in s.columns}


def test_command_works_in_a_console_without_unicode(tmp_path):
    env = os.environ | {"PYTHONUTF8": "0", "PYTHONIOENCODING": "cp1252"}
    command = [sys.executable, "-m", "evals.run", "--mode", "rules", "--only", "dev_products_en"]
    done = subprocess.run(command, capture_output=True, env=env, cwd=Path(__file__).parent.parent)  # noqa: S603
    assert "≥ 85.0%" in done.stdout.decode("utf-8"), done.stderr.decode(errors="replace")
