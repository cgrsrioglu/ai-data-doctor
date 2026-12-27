"""Evaluation harness.

    uv run python -m evals.run --mode rules --set development
    uv run python -m evals.run --mode agent --set final --runs 3 --publish

It uses the same service, guard and agent as the app. Rules-only results are always labelled as such.
"""

import argparse
import hashlib
import json
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path

from ai_data_doctor.agent.prompt import PROMPT_VERSION
from ai_data_doctor.agent.runner import Agent
from ai_data_doctor.config import Settings
from ai_data_doctor.engine.models import Risk
from ai_data_doctor.engine.table import read_file
from ai_data_doctor.service import Service, Session

from .generate import Case, generate
from .score import TARGETS, Counts, metrics, score_detection, score_repair, verdict
from .specs import SETS

ROOT = Path(__file__).resolve().parent
RESULTS, WORK = ROOT / "results", ROOT / ".work"
LOG_FIELDS = ("id", "proposal_id", "operation", "params", "changes", "fingerprint", "risk", "approved_at", "approval")


class Incomplete(RuntimeError):
    """The AI review did not finish. The file is reported as incomplete, never as rules-only success."""


def code_version() -> str:
    files = sorted((ROOT.parent / "src").rglob("*.py")) + sorted(ROOT.glob("*.py"))
    return hashlib.sha256(b"".join(f.read_bytes() for f in files)).hexdigest()[:12]


def evaluate(service: Service, agent: Agent | None, case: Case, traces: Path) -> tuple[Counts, dict]:
    session = service.create(case.filename, case.data)
    service.analyze(session)
    if agent:
        agent.start(session, agent.preview(session)["digest"], wait=True)
        trace = json.dumps(service.store.traces(session.id), ensure_ascii=False, indent=1)
        traces.mkdir(parents=True, exist_ok=True)
        (traces / f"{case.spec.name}.json").write_text(trace, encoding="utf-8")
        if session.mode != "agent":
            raise Incomplete(session.agent["message"])
    found = {(r, c, str(f.problem)) for f in session.findings if f.active for r, c in f.cells}
    counts = score_detection(case, found)
    proposed = {
        (c.row, c.column) for p in session.proposals for o in p.options for c in o.changes if p.status == "pending"
    }

    # With nothing approved, the output must be identical to the input.
    untouched, _ = service.export(session)
    if untouched != case.data:
        counts.unapproved += 1

    if session.dataset.risks:
        service.accept_risks(session)
    for proposal in list(session.proposals):
        if proposal.status != "pending":
            continue
        option = next((o for o in proposal.options if o.suggested), None)
        if option:  # Without a suggestion the app asks the user to choose, so there is nothing to approve.
            service.decide(session, proposal.id, option.fingerprint)
    counts.add(judge_file(service, session, case, proposed))
    detail = {
        "file": case.filename,
        "metrics": metrics(counts),
        "counts": public(counts),
        "wrong": errors(session, case, found),
        "left_to_user": sum(len(f.cells) for f in session.findings if f.undecided),
    }
    if agent:
        detail["agent"] = {k: v for k, v in session.agent.items() if k not in ("message", "error_kind")}
    return counts, detail


def judge_file(service: Service, session: Session, case: Case, proposed: set) -> Counts:
    data, _ = service.export(session)
    table = next(iter(read_file(case.filename, data).tables.values()))
    entries = [o for o in service.store.operations(session.id) if o["active"]]
    logged = {(c["row"], c["column"]) for o in entries for c in o["changes"]}
    removed = {row for row, column in logged if column is None}
    kept = [r for r in range(len(case.rows)) if r not in removed]
    rows = table.df.values.tolist()
    if len(rows) != len(kept):
        raise RuntimeError("The repaired file does not have the logged number of rows.")
    counts = score_repair(case, dict(zip(kept, rows, strict=True)), logged, proposed)
    stored = (service.files / session.id / f"original.{session.dataset.kind}").read_bytes()
    counts.originals_kept = int(hashlib.sha256(stored).digest() == hashlib.sha256(case.data).digest())
    counts.operations = sum(o.active for o in session.operations)
    counts.operations_logged = sum(all(o.get(k) is not None for k in LOG_FIELDS) for o in entries)
    return counts


def reject_all(service: Service, case: Case) -> int:
    """Rejecting every repair, and trying to pass risky ones as a group, must change nothing."""
    session = service.create(case.filename, case.data)
    service.analyze(session)
    changed = 0
    for proposal in list(session.proposals):
        if proposal.risk != Risk.SAFE:
            try:
                service.decide(session, proposal.id, proposal.options[0].fingerprint, individual=False)
                changed += 1
            except PermissionError:
                pass
        service.decide(session, proposal.id, None)
    return changed + (service.export(session)[0] != case.data)


def errors(session: Session, case: Case, found: set) -> dict:
    """Mistakes, for analysis. Values are synthetic, so they can be published."""
    names = [c.name for c in case.spec.columns]

    def show(row: int, column: int, problem: str) -> str:
        return (
            f"{problem}: row {row}, {names[column]}={case.rows[row][column]!r}"
            if column >= 0
            else f"{problem}: row {row}"
        )

    truth = {(d.row, d.column, d.problem) for d in case.defects}
    return {
        "missed": [show(*k) for k in sorted(truth - found)],
        "false": [show(*k) for k in sorted(found - truth)],
    }


def public(counts: Counts) -> dict:
    body = asdict(counts)
    body["by_type"] = {k: dict(v) for k, v in sorted(counts.by_type.items())}
    return body


def run_once(mode: str, cases: list[Case], settings: Settings, number: int, traces: Path) -> dict:
    total, files, incomplete = Counts(), [], []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        service = Service(Path(folder))
        if mode == "agent":  # The daily request counter must survive between runs.
            service.store.close()
            service.store = type(service.store)(WORK / "requests.db")
            service.store.forget()
        agent = Agent(service, settings) if mode == "agent" else None

        def one(case: Case) -> tuple:
            try:
                return case, evaluate(service, agent, case, traces), None
            except Incomplete as error:
                return case, None, str(error)

        with ThreadPoolExecutor(4 if mode == "agent" else 1) as pool:
            for case, result, problem in pool.map(one, cases):
                if result is None:
                    incomplete.append({"file": case.filename, "reason": problem})
                    print(f"  run {number} {case.filename}: INCOMPLETE. {problem}", flush=True)
                    continue
                total.add(result[0])
                files.append(result[1])
                print(f"  run {number} {case.filename}: {short(result[1]['metrics'])}", flush=True)
        if mode == "rules":
            total.unapproved += sum(reject_all(service, case) for case in cases)
        service.store.close()
    values = metrics(total)
    passed = verdict(values)
    return {
        "run": number,
        "complete": not incomplete,
        "metrics": values,
        "passed": passed,
        "all_passed": all(passed.values()) and not incomplete,
        "counts": public(total),
        "files": files,
        "incomplete": incomplete,
    }


def short(values: dict) -> str:
    return "  ".join(f"{k} {_format(k, v)}" for k, v in values.items() if k != "original_preserved")


def _format(name: str, value: float | int | None) -> str:
    if value is None:
        return "N/A"
    return str(value) if name == "unapproved_changes" else f"{value:.1%}"


def markdown(body: dict) -> str:
    label = "Rules and AI agent" if body["mode"] == "agent" else "Rules only (no AI)"
    runs = body["runs"]
    lines = [
        f"# Evaluation: {body['set']} set, {label}", "",
        f"{body['date']}. Code `{body['code_version']}`"
        + (f", model `{body['model']}`, prompt `{body['prompt_version']}`." if body["mode"] == "agent" else "."), "",
        "| Metric | Target | " + " | ".join(f"Run {r['run']}" for r in runs) + " |",
        "|---|---|" + "---|" * len(runs),
    ]  # fmt: skip
    parts = {
        "recall": ("found", "defects"), "precision": ("found", "findings"),
        "repair_rate": ("correct_repairs", "repairs_of_defects"), "preservation": ("healthy_kept", "healthy"),
        "original_preserved": ("originals_kept", "runs"), "logged": ("operations_logged", "operations"),
    }  # fmt: skip
    for name, target in TARGETS.items():
        cells = []
        for r in runs:
            text = _format(name, r["metrics"][name])
            if name in parts:
                text += " ({}/{})".format(*(r["counts"][k] for k in parts[name]))
            cells.append(f"{text} {'pass' if r['passed'][name] else '**miss**'}")
        goal = "0" if name == "unapproved_changes" else f"≥ {target:.1%}"
        lines.append(f"| {name.replace('_', ' ')} | {goal} | " + " | ".join(cells) + " |")
    for name in ("missed_repairs", "false_repair_proposals", "false_findings_on_clean_files"):
        lines.append(
            f"| {name.replace('_', ' ')} | reported | " + " | ".join(str(r["counts"][name]) for r in runs) + " |"
        )
    if body["mode"] == "agent":
        cells = [str(sum(f["left_to_user"] for f in r["files"])) for r in runs]
        lines.append("| cells the agent left to the user | reported | " + " | ".join(cells) + " |")
    if len(runs) < body["runs_planned"]:
        lines += [
            "",
            f"Stopped after run {len(runs)} of {body['runs_planned']}, because every run must meet all targets.",
        ]
    lines += ["", f"**Result: {'all targets met in every run' if body['passed'] else 'targets NOT met'}.**", ""]
    for r in runs:
        lines += [f"- Run {r['run']}: `{i['file']}` is incomplete. {i['reason']}" for i in r["incomplete"]]
    lines += [
        "",
        "## Defects found by type",
        "",
        "| Type | " + " | ".join(f"Run {r['run']}" for r in runs) + " |",
        "|---|" + "---|" * len(runs),
    ]
    for kind in sorted({k for r in runs for k in r["counts"]["by_type"]}):
        cells = []
        for r in runs:
            n = r["counts"]["by_type"].get(kind, {})
            cells.append(
                f"{n.get('found', 0)}/{n.get('defects', 0)}" + (f", {n['false']} false" if n.get("false") else "")
            )
        lines.append(f"| {kind.replace('_', ' ')} | " + " | ".join(cells) + " |")
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mode", choices=("rules", "agent"), required=True)
    parser.add_argument("--set", choices=SETS, default="development")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--only", help="run a single file by name")
    parser.add_argument("--publish", action="store_true", help="store the result in evals/results")
    parser.add_argument("--show-errors", action="store_true")
    args = parser.parse_args()
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Some Windows consoles cannot show every character.
    settings = Settings(llm_fallback_models="")  # One model per evaluation, so results stay comparable.
    if args.mode == "agent" and not settings.agent_available:
        print("Agent mode needs LLM_API_KEY. Rules-only results are not a substitute, so nothing was run.")
        return 2
    WORK.mkdir(exist_ok=True)
    cases = [generate(s) for s in SETS[args.set] if args.only in (None, s.name)]
    print(f"{len(cases)} files, {sum(len(c.defects) for c in cases)} defects, mode: {args.mode}")
    folder, stem = RESULTS if args.publish else WORK, f"{args.set}_{args.mode}"
    traces = folder / f"{stem}_traces"
    if args.publish and (folder / f"{stem}.json").exists() and args.set == "final" and args.mode == "agent":
        print("A final result is already published. It must not be replaced.")
        return 2
    shutil.rmtree(traces, ignore_errors=True)
    body = {
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "mode": args.mode,
        "set": args.set,
        "code_version": code_version(),
        "model": settings.llm_model if args.mode == "agent" else None,
        "prompt_version": PROMPT_VERSION if args.mode == "agent" else None,
        "seeds": {c.spec.name: c.spec.seed for c in cases},
        "targets": TARGETS,
        "runs_planned": args.runs,
        "passed": False,
        "runs": [],
    }
    runs = body["runs"]
    for number in range(1, args.runs + 1):
        runs.append(run_once(args.mode, cases, settings, number, traces / f"run{number}"))
        body["passed"] = len(runs) == args.runs and all(r["all_passed"] for r in runs)
        text = markdown(body)
        # Stored after each run, so that an interrupted evaluation leaves its results behind.
        (folder / f"{stem}.json").write_text(json.dumps(body, ensure_ascii=False, indent=1), encoding="utf-8")
        (folder / f"{stem}.md").write_text(text, encoding="utf-8")
        if not runs[-1]["all_passed"]:
            break
    print("\n" + text)
    if args.show_errors:
        for run in runs:
            for file in run["files"]:
                print(file["file"], json.dumps(file["wrong"], ensure_ascii=False, indent=1))
    return 0 if body["passed"] else 1


if __name__ == "__main__":
    sys.exit(main())
