"""Tools the agent can call. They read, suggest and dismiss. None of them can change data."""

import json
import re
from collections import Counter
from difflib import SequenceMatcher
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from ..engine.detect import Column, _numbers, base_text, category_counts
from ..engine.models import Finding, Problem
from ..engine.parsing import fold
from ..engine.repairs import RepairError
from ..engine.table import is_empty
from ..service import Service, Session, SessionError
from .privacy import PrivacyGate, mask


class ToolError(ValueError):
    """Reported back to the model so that it can correct the call."""


class _Args(BaseModel):
    model_config = ConfigDict(extra="forbid")


Reason = Field(min_length=3, max_length=400, description="One short sentence with the evidence")


class InspectColumn(_Args):
    """Show patterns, statistics and, when shared, the category values of one column."""

    column: int
    start: int = Field(0, ge=0, description="First category value to show, for long lists")


class RunCheck(_Args):
    """Count something in the file. missing_by_category: how many cells of `column` are empty for each
    value of `other_column`. outside_range: how many numbers of `column` are below `low` or above `high`."""

    check: Literal["missing_by_category", "outside_range"]
    column: int
    other_column: int | None = None
    low: float | None = None
    high: float | None = None


class TestKey(_Args):
    """Test whether the combination of these columns identifies each row."""

    columns: list[int] = Field(min_length=1, max_length=5)


class RecallPreferences(_Args):
    """Read repairs the user chose earlier for a column with the same name."""

    column: int


class Merge(_Args):
    """Only for values that are two names for exactly the same thing."""

    old: str
    meaning: str = Field(max_length=100, description="What the old value means, written before you choose new")
    new: str = Field(description="The value in this column that has exactly that meaning")
    relation: Literal["abbreviation", "translation", "typing_mistake", "exact_synonym", "related", "subtype"] = Field(
        description="related: similar or same group, but not the same thing. subtype: one is a kind of the other"
    )


class Unsure(_Args):
    """A value that has more than one plausible reading."""

    value: str
    could_mean: list[str] = Field(
        min_length=2, max_length=5, description="The different readings, for example a separate category or a variant"
    )
    reason: str = Reason


class ReviewCategories(_Args):
    """Give your decision about one category column. Required once for every column that has categories.
    Use empty lists when nothing is wrong. Merges and placeholders become repairs that the user decides on."""

    column: int
    merges: list[Merge] = Field(
        max_length=60,
        description="Values with the same meaning: replace each old value with new, the more frequent one",
    )
    placeholders: list[str] = Field(max_length=20, description="Values that only say that the answer is missing")
    unsure: list[Unsure] = Field(
        default=[], max_length=20, description="Values that may be wrong or repeated. The user will decide about them"
    )
    reason: str = Reason


class IsAProblem(_Args):
    """Decide that the cells of a finding with needs_judgement are WRONG or missing and must be reported.
    With where_column and where_values, only rows where that column has one of those values are reported, and
    all other cells of the finding are accepted as correct."""

    finding_id: str
    reason: str = Reason
    where_column: int | None = None
    where_values: list[str] | None = None


class NotAProblem(_Args):
    """Decide that the cells of a finding are CORRECT as they are. With where_column and where_values, this
    applies only to rows where that column has one of those values, and the rest of the finding stays."""

    finding_id: str
    reason: str = Reason
    where_column: int | None = None
    where_values: list[str] | None = None


class CannotDecide(_Args):
    """Leave a finding with needs_judgement open, because the file does not contain enough evidence.
    The user will see it with your reason. This is better than a guess."""

    finding_id: str
    reason: str = Reason


class ReportOutliers(_Args):
    """Report numbers that are impossible or implausible for this column, such as an age of 300."""

    column: int
    low: float | None = None
    high: float | None = None
    reason: str = Reason


class Finish(_Args):
    """End the review. Refused while a decision is still open."""

    summary: str = Field(min_length=3, max_length=800)


TOOLS: dict[str, type[_Args]] = {
    "inspect_column": InspectColumn,
    "run_check": RunCheck,
    "test_key": TestKey,
    "recall_preferences": RecallPreferences,
    "review_categories": ReviewCategories,
    "is_a_problem": IsAProblem,
    "not_a_problem": NotAProblem,
    "cannot_decide": CannotDecide,
    "report_outliers": ReportOutliers,
    "finish": Finish,
}


def _simplify(schema: Any, definitions: dict) -> Any:
    """Plain JSON schema without references, titles, defaults or null unions, which some providers reject."""
    if isinstance(schema, list):
        return [_simplify(item, definitions) for item in schema]
    if not isinstance(schema, dict):
        return schema
    if "$ref" in schema:
        schema = definitions[schema["$ref"].rsplit("/", 1)[1]]
    if "anyOf" in schema:
        kept = next(s for s in schema["anyOf"] if s.get("type") != "null")
        schema = kept | {k: v for k, v in schema.items() if k == "description"}
    if "properties" in schema:
        schema = schema | {"properties": {k: _simplify(v, definitions) for k, v in schema["properties"].items()}}
    skip = ("title", "default", "additionalProperties") if "properties" in schema else ("title", "default")
    return {k: v if k == "properties" else _simplify(v, definitions) for k, v in schema.items() if k not in skip}


def tool_schemas() -> list[dict]:
    schemas = []
    for name, model in TOOLS.items():
        full = model.model_json_schema()
        schema = _simplify(full, full.pop("$defs", {}))
        text = " ".join(schema.pop("description", "").split())
        schemas.append({"type": "function", "function": {"name": name, "description": text, "parameters": schema}})
    return schemas


class ToolBox:
    def __init__(self, service: Service, session: Session, gate: PrivacyGate):
        self.service, self.session, self.gate = service, session, gate
        self.table, self.columns = gate.table, gate.columns
        self.finished: str | None = None
        self.reviewed: set[int] = set()
        self.asked: set[str] = set()

    def call(self, name: str, raw: str) -> tuple[dict, str, bool]:
        """Run one tool call. Returns the arguments, the text for the model and whether it worked."""
        args: dict = {}
        try:
            if name not in TOOLS:
                raise ToolError(f"Unknown tool. Available: {', '.join(TOOLS)}")
            try:
                args = json.loads(raw or "{}")
                parsed = TOOLS[name].model_validate(args)
            except (ValidationError, ValueError) as error:
                raise ToolError(f"Invalid arguments: {str(error)[:500]}") from error
            return args, self.gate.result(getattr(self, name)(parsed)), True
        except (ToolError, RepairError, SessionError) as error:
            return args if isinstance(args, dict) else {}, self.gate.result({"error": mask_error(str(error))}), False

    # --- helpers ---------------------------------------------------------------

    def _column(self, index: int) -> Column:
        if not 0 <= index < len(self.columns):
            raise ToolError(f"Column must be between 0 and {len(self.columns) - 1}.")
        return self.columns[index]

    def _shared(self, index: int) -> Column:
        column = self._column(index)
        if not self.gate.shares_values(column):
            raise ToolError("Values of this column are not shared, so it cannot be used here.")
        return column

    def _real_values(self, column: Column) -> dict[str, str]:
        """Map the masked text the model saw back to the value in the file."""
        shown: dict[str, str] = {}
        for kind, value in self.table.values(column.index):
            if kind == "str" and value:
                text = base_text(value)
                shown[text] = text
                shown.setdefault(mask(text), text)
        return shown

    def _finding(self, finding_id: str) -> Finding:
        finding = next((f for f in self.session.findings if f.id == finding_id), None)
        if finding is None:
            raise ToolError("This finding does not exist or is already settled by your other decisions.")
        if finding.sheet != self.gate.sheet:
            raise ToolError("This finding belongs to another sheet.")
        if finding.dismissed_reason is not None:
            raise ToolError("This finding is already dismissed.")
        return finding

    # --- reading ---------------------------------------------------------------

    def inspect_column(self, args: InspectColumn) -> dict:
        column = self._column(args.column)
        info = self.gate.describe_column(column)
        if self.gate.shares_values(column):
            info["categories"] = self.gate.categories(column, args.start)
        info["patterns"] = [[p, n] for p, n in column.patterns]
        return info

    def run_check(self, args: RunCheck) -> dict:
        column = self._column(args.column)
        if args.check == "outside_range":
            return {"count": len(self._outside(column, args.low, args.high))}
        if args.other_column is None:
            raise ToolError("missing_by_category needs other_column.")
        other = self._shared(args.other_column)
        empty, total = Counter(), Counter()
        for value, group in zip(self.table.df[column.index], self.table.df[other.index], strict=True):
            name = "(empty)" if is_empty(group) else mask(base_text(str(group)))
            total[name] += 1
            empty[name] += is_empty(value)
        rows = [{"value": n, "rows": c, "empty": empty[n]} for n, c in total.most_common(30)]
        return {"empty_cells": sum(empty.values()), "by_value": rows}

    def _outside(self, column: Column, low: float | None, high: float | None) -> list[int]:
        if column.kind != "number":
            raise ToolError("This check needs a number column.")
        if low is None and high is None:
            raise ToolError("Give low, high or both.")
        numbers = _numbers(self.table, column.index)
        return [r for r, v in numbers.items() if (low is not None and v < low) or (high is not None and v > high)]

    def test_key(self, args: TestKey) -> dict:
        indexes = [self._column(i).index for i in args.columns]
        rows = [tuple(map(str, r)) for r in self.table.df[indexes].itertuples(index=False, name=None)]
        repeated = len(rows) - len(set(rows))
        return {"rows": len(rows), "repeated": repeated, "identifies_each_row": repeated == 0}

    def recall_preferences(self, args: RecallPreferences) -> dict:
        column = self._column(args.column)
        if not self.gate.shares_values(column):
            return {"preferences": []}
        memories = self.service.store.memories(column.name)[:10]
        return {"preferences": [{"operation": m["kind"], "choice": _masked(m["body"])} for m in memories]}

    # --- suggesting ------------------------------------------------------------

    def review_categories(self, args: ReviewCategories) -> dict:
        column = self._shared(args.column)
        real, counts = self._real_values(column), category_counts(self.table, column.index)
        wanted = [v for m in args.merges for v in (m.old, m.new)] + args.placeholders + [u.value for u in args.unsure]
        if unknown := [v for v in wanted if v not in real]:
            raise ToolError(f"These values do not exist in the column: {unknown[:5]}")
        # Values that the rules already merge or empty are not needed again, so they are skipped, not refused.
        handled: dict[str, str] = {}
        emptied: set[str] = set()
        for proposal in self.session.proposals:
            if proposal.sheet == self.gate.sheet and proposal.column == column.index:
                handled |= proposal.options[0].params.get("mapping", {})
                emptied |= {base_text(t) for t in proposal.options[0].params.get("tokens", [])}
        mapping = {}
        for merge in args.merges:
            old, new = real[merge.old], handled.get(real[merge.new], real[merge.new])
            if old in handled or old == new:
                continue
            if problem := _merge_problem(merge, counts[old], counts[new]):
                raise ToolError(f'"{merge.old}" cannot be merged into "{merge.new}": {problem}')
            mapping[old] = new
        out: dict[str, Any] = {"reviewed": column.index}
        for operation, params, name in (
            ("merge_categories", {"mapping": mapping}, "merged"),
            (
                "nulls_to_empty",
                {"tokens": [real[t] for t in args.placeholders if real[t] not in emptied]},
                "placeholders",
            ),
        ):
            if next(iter(params.values())):
                finding, proposal = self.service.add_agent_repair(
                    self.session, self.gate.sheet, operation, column.index, params, args.reason
                )
                out[name] = {"finding_id": finding.id, "cells": len(finding.cells), "risk": proposal.risk}
        for item in args.unsure:
            value = real[item.value]
            if value not in handled and value not in mapping and value not in emptied:
                self.service.add_question(self.session, self.gate.sheet, column.index, value, _question(item))
                out.setdefault("left_to_user", []).append(item.value)
        # The placeholder list also settles the open questions about these words, so the agent cannot answer
        # the same question twice in two different ways.
        named = {real[v] for v in args.placeholders} | {real[u.value] for u in args.unsure}
        for finding in [f for f in self.session.findings if self._is_word_question(f, column.index)]:
            if not {base_text(t) for t in finding.evidence["tokens"]} & named:
                self.service.dismiss(self.session, finding.id, args.reason)
                out.setdefault("accepted_as_real_answers", []).append(finding.id)
        self.reviewed.add(column.index)
        return out

    def _is_word_question(self, finding: Finding, column: int) -> bool:
        return (
            finding.hint
            and finding.sheet == self.gate.sheet
            and finding.column == column
            and finding.problem == Problem.DISGUISED_NULL
            and not finding.dismissed_reason
        )

    def cannot_decide(self, args: CannotDecide) -> dict:
        finding = self._finding(args.finding_id)
        if not finding.hint:
            raise ToolError("The rules are certain about this finding. Nothing is needed.")
        self.service.leave_open(self.session, finding, args.reason)
        return {"left_to_user": finding.id}

    def _matching(self, finding: Finding, args: IsAProblem | NotAProblem) -> set[int] | None:
        """Rows of the finding that meet the condition, or None when there is no condition."""
        if (args.where_column is None) != (not args.where_values):
            raise ToolError("Give both where_column and where_values, or neither.")
        if args.where_column is None:
            return None
        other = self._shared(args.where_column)
        real = self._real_values(other)
        wanted = {real.get(v, v) for v in args.where_values}
        groups = self.table.df[other.index]
        rows = {r for r, _ in finding.cells if not is_empty(groups[r]) and base_text(str(groups[r])) in wanted}
        if not rows:
            raise ToolError("No cell of this finding matches that condition.")
        return rows

    def _explained_gaps(self, finding: Finding) -> dict[int, list[str]]:
        """Categories whose rows are almost always empty in this column, which suggests a reason."""
        out: dict[int, list[str]] = {}
        gaps = {r for r, _ in finding.cells}
        for other in self.columns:
            if other.index == finding.column or not self.gate.shares_values(other):
                continue
            total, empty = Counter(), Counter()
            for row, value in self.table.df[other.index].items():
                if not is_empty(value):
                    total[base_text(str(value))] += 1
                    empty[base_text(str(value))] += row in gaps
            names = [v for v, n in total.items() if n >= 5 and empty[v] >= 0.9 * n]
            if names and sum(empty[v] for v in names) >= 0.5 * len(gaps):
                out[other.index] = [mask(v) for v in names]
        return out

    def is_a_problem(self, args: IsAProblem) -> dict:
        finding = self._finding(args.finding_id)
        if not finding.hint:
            raise ToolError("This is already reported as a problem. Nothing more is needed.")
        column = self.columns[finding.column]
        if self._is_word_question(finding, column.index) and self.gate.shares_values(column):
            raise ToolError(
                "Decide about this word with review_categories. List it under placeholders only if it says that the "
                "answer is missing. Leave it out if it is a real answer."
            )
        rows = self._matching(finding, args)
        if rows is None and finding.problem == Problem.MISSING:
            # The decision must agree with what the data shows.
            if explained := self._explained_gaps(finding):
                raise ToolError(
                    f"Most of these cells are empty for a reason. Column and values that explain them: {explained}. "
                    "Report only the other rows by giving where_column and where_values, or call not_a_problem."
                )
            if len(finding.cells) > 0.5 * len(self.table.df):
                raise ToolError("Most rows are empty here, so the column looks optional. Call not_a_problem.")
        if rows is not None and finding.problem == Problem.MISSING:
            groups, column = self.table.df[args.where_column], self.table.df[finding.column]
            chosen = {base_text(str(groups[r])) for r in rows}
            same = [r for r, v in groups.items() if not is_empty(v) and base_text(str(v)) in chosen]
            if sum(is_empty(column[r]) for r in same) > 0.5 * len(same):
                raise ToolError(
                    "Most rows with these values are empty too, so the condition does not show that a value is "
                    "required. Choose other values, or call not_a_problem if the column is optional."
                )
        rest = {r for r, _ in finding.cells} - rows if rows is not None else set()
        if rest:
            self.service.dismiss_part(self.session, finding, rest, args.reason)
        self.service.confirm_hint(self.session, finding, args.reason)
        return {"reported_cells": len(finding.cells), "accepted_as_correct": len(rest)}

    def not_a_problem(self, args: NotAProblem) -> dict:
        finding = self._finding(args.finding_id)
        rows = self._matching(finding, args)
        if rows is None and finding.problem == Problem.MISSING:
            # Real gaps must not disappear together with the gaps that have a reason.
            for index, names in self._explained_gaps(finding).items():
                groups = self.table.df[index]
                rest = sum(mask(base_text(str(groups[r]))) not in names for r, _ in finding.cells)
                if rest:
                    raise ToolError(
                        f"Column {index} with the values {names} explains only part of these empty cells. "
                        f"{rest} others remain. Give where_column and where_values to decide about each part."
                    )
        if rows is None:
            self.service.dismiss(self.session, finding.id, args.reason)
            return {"accepted_as_correct": finding.id, "cells": len(finding.cells)}
        part = self.service.dismiss_part(self.session, finding, rows, args.reason)
        return {"accepted_cells": len(part.cells), "remaining_cells": len(finding.cells) if finding is not part else 0}

    def report_outliers(self, args: ReportOutliers) -> dict:
        column = self._column(args.column)
        rows = self._outside(column, args.low, args.high)
        if len(rows) > 0.05 * len(self.table.df):
            raise ToolError("This would report more than 5% of the rows, so these values are not unusual.")
        finding = self.service.add_agent_finding(
            self.session, self.gate.sheet, Problem.OUTLIER, column.index, rows, args.reason
        )
        return {"finding_id": finding.id, "cells": len(finding.cells)}

    def finish(self, args: Finish) -> dict:
        open_findings = [
            f.id
            for f in self.session.findings
            if f.sheet == self.gate.sheet and f.hint and not f.dismissed_reason and not f.undecided
        ]
        open_columns = [c.index for c in self.columns if self.gate.shares_values(c) and c.index not in self.reviewed]
        if open_findings or open_columns:
            raise ToolError(
                "Not finished. Decide with is_a_problem, not_a_problem or cannot_decide: "
                f"{open_findings or 'none left'}. Call review_categories for columns: {open_columns or 'none left'}."
            )
        # Asked once for each finding: the agent may still decide that the gaps are real.
        for finding in self.session.findings:
            if finding.sheet != self.gate.sheet or finding.problem != Problem.MISSING or finding.id in self.asked:
                continue
            if not finding.dismissed_reason and (explained := self._explained_gaps(finding)):
                self.asked.add(finding.id)
                raise ToolError(
                    f"Not finished. Most empty cells of {finding.id} belong to rows with these values (by column): "
                    f"{explained}. If that is a good reason for them to be empty, call not_a_problem with "
                    "where_column and where_values. If the values should be there, call finish again."
                )
        self.finished = args.summary
        return {"status": "done"}


def _question(item: Unsure) -> str:
    return f"{item.reason} Possible meanings: {'; '.join(item.could_mean)}."


def _merge_problem(merge: Merge, old: int, new: int) -> str | None:
    """Similar meaning is not enough for a merge. The claim must also fit the values and their counts."""
    if merge.relation in ("related", "subtype"):
        return "similar things are not the same thing. Leave the value, or list it under unsure."
    if re.findall(r"\d+", merge.old) != re.findall(r"\d+", merge.new):
        return "their numbers differ."
    if merge.relation == "typing_mistake" and SequenceMatcher(None, fold(merge.old), fold(merge.new)).ratio() < 0.75:
        return "the spelling is too different for a typing mistake."
    if old > max(2, 0.25 * new):
        return (
            f"it is used {old} times and the other {new} times, so it looks like a separate category. "
            "Leave it, or list it under unsure."
        )
    return None


def _masked(value: Any) -> Any:
    if isinstance(value, dict):
        return {mask(k): _masked(v) for k, v in value.items()}
    return [_masked(v) for v in value] if isinstance(value, list) else mask(value)


def mask_error(text: str) -> str:
    return text if len(text) <= 600 else text[:600]
