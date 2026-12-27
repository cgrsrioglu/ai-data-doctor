"""Coordinates one user session. The web app and the evaluation harness both use this class."""

import hashlib
import re
import secrets
import shutil
import stat
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .engine.detect import Column, base_text, detect, profile
from .engine.models import Finding, Operation, Problem, Proposal, Source
from .engine.propose import fingerprint, make_proposal, propose_for
from .engine.repairs import CATALOGUE, RepairError, preview
from .engine.score import score
from .engine.table import Dataset, Table, is_empty, read_file, write_file
from .engine.verify import differences, verify
from .guard import Approval, ApprovalError, apply_repair
from .store.db import Store, now


class SessionError(ValueError):
    """The request does not fit the current state of the session."""


@dataclass
class Session:
    id: str
    name: str
    file_hash: str
    dataset: Dataset
    created: str
    sheets: list[str] = field(default_factory=list)
    columns: dict[str, list[Column]] = field(default_factory=dict)
    findings: list[Finding] = field(default_factory=list)
    proposals: list[Proposal] = field(default_factory=list)
    operations: list[Operation] = field(default_factory=list)
    tables: dict[str, Table] = field(default_factory=dict)  # working copy
    # Which kind of analysis produced the results: none, rules, agent or rules_fallback.
    mode: str = "none"
    accepted_risks: bool = False
    agent: dict[str, Any] = field(default_factory=lambda: {"status": "idle"})
    score_before: dict | None = None
    score_after: dict | None = None
    next_id: int = 1
    lock: Any = field(default_factory=threading.RLock)

    def new_id(self, prefix: str) -> str:
        self.next_id += 1
        return f"{prefix}{self.next_id - 1}"

    def finding(self, finding_id: str) -> Finding:
        return next((f for f in self.findings if f.id == finding_id), None) or _missing("finding")

    def proposal(self, proposal_id: str) -> Proposal:
        return next((p for p in self.proposals if p.id == proposal_id), None) or _missing("repair")


def _missing(what: str) -> Any:
    raise SessionError(f"This {what} does not exist.")


class Service:
    def __init__(self, data_dir: Path):
        self.root = data_dir
        self.files = data_dir / "sessions"
        self.files.mkdir(parents=True, exist_ok=True)
        self.store = Store(data_dir / "app.db")
        self._open: dict[str, Session] = {}
        self._lock = threading.Lock()

    # --- files and sessions -------------------------------------------------

    def create(self, name: str, data: bytes) -> Session:
        dataset = read_file(name, data)
        session_id = secrets.token_hex(8)
        folder = self.files / session_id
        folder.mkdir()
        path = folder / f"original.{dataset.kind}"
        path.write_bytes(data)
        path.chmod(stat.S_IREAD)
        safe_name = re.sub(r"[\x00-\x1f\\/:*?\"<>|]", "_", name)[-120:]
        session = Session(session_id, safe_name, hashlib.sha256(data).hexdigest(), dataset, now())
        self._remember_open(session)
        self.save(session)
        return session

    def original(self, session: Session) -> bytes:
        """Read the original and prove that it is still unchanged."""
        data = (self.files / session.id / f"original.{session.dataset.kind}").read_bytes()
        if hashlib.sha256(data).hexdigest() != session.file_hash:
            raise SessionError("The stored original file was changed outside the app. Upload it again.")
        return data

    def get(self, session_id: str) -> Session:
        with self._lock:
            if session_id in self._open:
                return self._open[session_id]
        state = self.store.load_session(session_id) if re.fullmatch(r"[0-9a-f]{16}", session_id) else None
        if state is None:
            raise KeyError(session_id)
        data = (self.files / session_id / f"original.{state['kind']}").read_bytes()
        session = Session(
            session_id,
            state["name"],
            state["file_hash"],
            read_file(f"file.{state['kind']}", data),
            state["created"],
        )
        for key in ("sheets", "mode", "accepted_risks", "agent", "next_id", "score_before", "score_after"):
            setattr(session, key, state[key])
        if session.agent.get("status") == "running":
            session.agent = {"status": "failed", "message": "The app was closed during the AI review."}
            session.mode = "rules_fallback"
        session.findings = [Finding.model_validate(f) for f in state["findings"]]
        session.proposals = [Proposal.model_validate(p) for p in state["proposals"]]
        session.operations = [Operation.model_validate(o) for o in self.store.operations(session_id)]
        session.columns = {s: profile(session.dataset.tables[s]) for s in session.sheets}
        for sheet in session.sheets:
            detect(session.dataset.tables[sheet], session.columns[sheet])  # restores fixed outlier limits
        self._rebuild(session)
        self._remember_open(session)
        return session

    def _remember_open(self, session: Session) -> None:
        with self._lock:
            self._open[session.id] = session
            idle = [k for k, s in self._open.items() if s.agent["status"] != "running" and k != session.id]
            for key in idle[: max(0, len(self._open) - 8)]:
                del self._open[key]

    def save(self, session: Session) -> None:
        state = {k: getattr(session, k) for k in ("name", "file_hash", "created", "sheets", "mode", "accepted_risks")}
        state |= {k: getattr(session, k) for k in ("agent", "next_id", "score_before", "score_after")}
        state["kind"] = session.dataset.kind
        state["findings"] = [f.model_dump(mode="json") for f in session.findings]
        state["proposals"] = [p.model_dump(mode="json") for p in session.proposals]
        self.store.save_session(session.id, session.name, state)

    def delete(self, session_id: str) -> None:
        session = self.get(session_id)
        if session.agent["status"] == "running":
            raise SessionError("Wait for the AI review to finish or cancel it first.")
        with self._lock:
            self._open.pop(session_id, None)
        self.store.delete_session(session_id)
        folder = self.files / session_id
        for path in folder.glob("*"):
            path.chmod(stat.S_IWRITE | stat.S_IREAD)
        shutil.rmtree(folder)

    # --- analysis -------------------------------------------------------------

    def analyze(self, session: Session, sheets: list[str] | None = None) -> None:
        """Run the rules. This is always the first step and never uses an LLM."""
        with session.lock:
            if session.operations or session.agent["status"] == "running":
                raise SessionError("This file has already been analysed. Upload it again to start over.")
            chosen = sheets or list(session.dataset.tables)
            if unknown := set(chosen) - set(session.dataset.tables):
                raise SessionError(f"Unknown sheet: {', '.join(sorted(unknown))}")
            session.sheets = chosen
            session.tables = {s: session.dataset.tables[s] for s in chosen}
            session.columns = {s: profile(session.tables[s]) for s in chosen}
            session.findings, session.proposals = [], []
            for sheet in chosen:
                table, columns = session.tables[sheet], session.columns[sheet]
                for finding in detect(table, columns):
                    finding.id = session.new_id("h" if finding.hint else "f")
                    session.findings.append(finding)
                    if not finding.hint:
                        self._propose(session, finding)
                self._add_memory_suggestions(session, sheet)
            session.mode = "rules"
            session.score_before = score([(session.tables[s], session.columns[s]) for s in chosen])
            session.score_after = session.score_before
            self.save(session)

    def _propose(self, session: Session, finding: Finding) -> None:
        table, columns = session.tables[finding.sheet], session.columns[finding.sheet]
        proposal = propose_for(table, columns, session.file_hash, finding, session.new_id("p"))
        if proposal:
            session.proposals.append(proposal)

    def _add_memory_suggestions(self, session: Session, sheet: str) -> None:
        """Reuse earlier decisions as suggestions. They still need approval."""
        for column in session.columns[sheet]:
            for memory in self.store.memories(column.name):
                try:
                    self.add_agent_repair(
                        session, sheet, memory["kind"], column.index, memory["body"],
                        "You chose this repair for a column with the same name before.", Source.MEMORY,
                    )  # fmt: skip
                except (RepairError, SessionError):
                    continue  # The remembered values do not occur in this file.

    # --- used by the agent: these can suggest and dismiss, never change data ----

    def add_agent_finding(
        self, session: Session, sheet: str, problem: Problem, column: int, rows: list[int], reason: str
    ) -> Finding:
        with session.lock:
            known = {
                c for f in session.findings if f.active and f.sheet == sheet and f.problem == problem for c in f.cells
            }
            cells = [(r, column) for r in sorted(rows) if (r, column) not in known]
            if not cells:
                raise SessionError("These cells are already covered by an existing finding.")
            finding = Finding(
                id=session.new_id("f"), sheet=sheet, problem=problem, column=column, cells=cells,
                explanation=reason, evidence={"count": len(cells)}, source=Source.AGENT,
            )  # fmt: skip
            session.findings.append(finding)
            return finding

    def add_agent_repair(
        self, session: Session, sheet: str, operation: str, column: int | None, params: dict, reason: str,
        source: Source = Source.AGENT,
    ) -> tuple[Finding, Proposal]:  # fmt: skip
        problems = {
            "nulls_to_empty": Problem.DISGUISED_NULL,
            "merge_categories": Problem.CATEGORY,
            "standardize_dates": Problem.DATE_FORMAT,
            "standardize_numbers": Problem.NUMBER_FORMAT,
        }
        with session.lock:
            if operation not in problems:
                raise RepairError("The app already proposes this repair automatically when it is needed.")
            table, columns = session.tables[sheet], session.columns[sheet]
            changes = preview(table, columns, operation, column, params)
            if not changes:
                raise RepairError("This repair would not change any cell.")
            taken = {
                (c.row, c.column)
                for p in session.proposals
                if p.sheet == sheet and p.operation == operation and p.status == "pending"
                for c in p.options[0].changes
            }
            if taken & {(c.row, c.column) for c in changes}:
                raise RepairError(
                    "Another pending repair already covers some of these cells. Dismiss it or leave them out."
                )
            finding = Finding(
                id=session.new_id("f"), sheet=sheet, problem=problems[operation], column=column,
                cells=[(c.row, c.column) for c in changes], explanation=reason,
                evidence={"count": len(changes)} | params, source=source,
            )  # fmt: skip
            label = CATALOGUE[operation][2]
            proposal = make_proposal(
                table, columns, session.file_hash, finding, session.new_id("p"), operation, column,
                [(label, params, True)], reason, source,
            )  # fmt: skip
            covered = set(finding.cells)
            session.findings = [
                f
                for f in session.findings
                if not (f.hint and f.sheet == sheet and f.problem == finding.problem and covered.issuperset(f.cells))
            ]
            session.findings.append(finding)
            session.proposals.append(proposal)
            return finding, proposal

    def dismiss(self, session: Session, finding_id: str, reason: str) -> Finding:
        with session.lock:
            finding = session.finding(finding_id)
            finding.dismissed_reason = reason
            for proposal in session.proposals:
                if proposal.finding_id == finding_id and proposal.status == "pending":
                    proposal.status = "withdrawn"
            return finding

    def dismiss_part(self, session: Session, finding: Finding, rows: set[int], reason: str) -> Finding:
        """Dismiss the cells in some rows and keep the rest of the finding."""
        with session.lock:
            if all(r in rows for r, _ in finding.cells):
                return self.dismiss(session, finding.id, reason)
            if any(p.finding_id == finding.id and p.status == "pending" for p in session.proposals):
                raise SessionError("Only findings without a proposed repair can be dismissed in part.")
            part = finding.model_copy(deep=True)
            part.id = session.new_id("f")
            part.cells = [c for c in finding.cells if c[0] in rows]
            part.dismissed_reason, part.source = reason, Source.AGENT
            finding.cells = [c for c in finding.cells if c[0] not in rows]
            for item in (part, finding):
                item.evidence = item.evidence | {"count": len(item.cells)}
            session.findings.append(part)
            return part

    def confirm_hint(self, session: Session, finding: Finding, reason: str) -> None:
        with session.lock:
            finding.hint, finding.explanation, finding.source = False, reason, Source.AGENT
            self._propose(session, finding)

    def leave_open(self, session: Session, finding: Finding, reason: str) -> None:
        with session.lock:
            finding.explanation, finding.source, finding.undecided = reason, Source.AGENT, True

    def add_question(self, session: Session, sheet: str, column: int, value: str, reason: str) -> None:
        """A value the AI is not sure about. It is shown to the user and never becomes a repair."""
        with session.lock:
            cells = [
                (r, column)
                for r, v in session.tables[sheet].df[column].items()
                if not is_empty(v) and base_text(str(v)) == value
            ]
            session.findings.append(
                Finding(
                    id=session.new_id("h"), sheet=sheet, problem=Problem.CATEGORY, column=column, cells=cells,
                    explanation=reason, evidence={"count": len(cells)}, source=Source.AGENT, hint=True, undecided=True,
                )
            )  # fmt: skip

    # --- decisions --------------------------------------------------------------

    def accept_risks(self, session: Session) -> None:
        with session.lock:
            session.accepted_risks = True
            self.store.add_trace(session.id, {"kind": "decision", "text": "User accepted the listed Excel risks."})
            self.save(session)

    def decide(
        self,
        session: Session,
        proposal_id: str,
        mark: str | None,
        individual: bool = True,
        remember: bool = False,
    ) -> Operation | None:
        """Approve a repair by its fingerprint, or reject it when `mark` is None."""
        with session.lock:
            if session.agent["status"] == "running":
                raise SessionError("Wait for the AI review to finish before deciding.")
            proposal = session.proposal(proposal_id)
            if mark is None:
                if proposal.status != "pending":
                    raise SessionError("This repair has already been decided.")
                proposal.status = "rejected"
                self.save(session)
                return None
            allowed = session.accepted_risks or not session.dataset.risks
            table, option = apply_repair(
                session.tables[proposal.sheet], session.columns[proposal.sheet], session.file_hash,
                proposal, Approval(proposal_id, mark, individual), allowed,
            )  # fmt: skip
            number = len(session.operations) + 1
            operation = Operation(
                id=f"o{number}", proposal_id=proposal.id, sheet=proposal.sheet, operation=proposal.operation,
                column=proposal.column, params=option.params, changes=option.changes, fingerprint=option.fingerprint,
                risk=proposal.risk, approved_at=now(), approval="individual" if individual else "group",
            )  # fmt: skip
            # The log entry is written before the working copy changes, so no change can go unrecorded.
            self.store.save_operation(session.id, operation.model_dump(mode="json"))
            session.operations.append(operation)
            session.tables[proposal.sheet] = table
            proposal.status = "approved"
            if remember and proposal.operation in ("merge_categories", "nulls_to_empty"):
                name = session.columns[proposal.sheet][proposal.column].name
                self.store.remember(proposal.operation, name, option.params)
            self._after_change(session)
            return operation

    def undo(self, session: Session, operation_id: str) -> list[str]:
        """Undo one repair by rebuilding from the original. Returns repairs that need approval again."""
        with session.lock:
            operation = next((o for o in session.operations if o.id == operation_id and o.active), None)
            if operation is None:
                raise SessionError("This repair is not active.")
            self._deactivate(session, operation)
            reopened = self._rebuild(session)
            self._after_change(session)
            return reopened

    def _deactivate(self, session: Session, operation: Operation) -> None:
        operation.active, operation.undone_at = False, now()
        self.store.save_operation(session.id, operation.model_dump(mode="json"))
        session.proposal(operation.proposal_id).status = "pending"

    def _rebuild(self, session: Session) -> list[str]:
        """Original file plus active operations. An operation whose effect would differ is withdrawn."""
        session.tables = {s: session.dataset.tables[s] for s in session.sheets}
        reopened = []
        for op in session.operations:
            if not op.active:
                continue
            table = session.tables[op.sheet]
            changes = preview(table, session.columns[op.sheet], op.operation, op.column, op.params)
            if fingerprint(session.file_hash, op.sheet, op.operation, op.column, op.params, changes) != op.fingerprint:
                self._deactivate(session, op)
                reopened.append(op.proposal_id)
                continue
            session.tables[op.sheet] = table.apply(changes)
        return reopened

    def _after_change(self, session: Session) -> None:
        """Refresh pending proposals so that the user always sees what would happen now."""
        for proposal in session.proposals:
            if proposal.status != "pending":
                continue
            table, columns = session.tables[proposal.sheet], session.columns[proposal.sheet]
            choices = [(o.label, o.params, o.suggested) for o in proposal.options]
            try:
                fresh = make_proposal(
                    table, columns, session.file_hash, session.finding(proposal.finding_id), proposal.id,
                    proposal.operation, proposal.column, choices, proposal.reason, proposal.source,
                )  # fmt: skip
            except RepairError:
                fresh = None
            if fresh:
                proposal.options = fresh.options
            else:
                proposal.status = "withdrawn"
        session.score_after = score([(session.tables[s], session.columns[s]) for s in session.sheets])
        self.save(session)

    # --- results ------------------------------------------------------------------

    def export(self, session: Session) -> tuple[bytes, dict]:
        """Write the repaired file and check it by reading it back."""
        with session.lock:
            original = self.original(session)
            tables = session.dataset.tables | session.tables
            data = write_file(original, session.dataset, tables)
            result = verify(f"file.{session.dataset.kind}", session.dataset, data, tables, session.operations)
            result["original_unchanged"] = hashlib.sha256(self.original(session)).hexdigest() == session.file_hash
            return data, result

    def comparison(self, session: Session, limit: int = 200) -> list[dict]:
        out = []
        for sheet in session.sheets:
            original = session.dataset.tables[sheet]
            for item in differences(original, session.tables[sheet]):
                if len(out) == limit:
                    return out
                column = item["column"]
                out.append(
                    {
                        "sheet": sheet,
                        "row": item["row"] + original.first_row,
                        "column": original.columns[column] if column is not None else None,
                        "before": _shown(item["before"]),
                        "after": _shown(item["after"]),
                    }
                )
        return out


def _shown(value: Any) -> str:
    return "" if is_empty(value) else str(value)


__all__ = ["ApprovalError", "Service", "Session", "SessionError"]
