"""Turns findings into repair proposals."""

import hashlib
import json
from typing import Any

from .detect import Column
from .models import Change, Finding, Option, Problem, Proposal, Risk, Source
from .repairs import CATALOGUE, RepairError, preview, risk_of
from .table import Table


def fingerprint(
    file_hash: str, sheet: str, operation: str, column: int | None, params: dict, changes: list[Change]
) -> str:
    """Identifies one exact repair. If the file, parameters or any affected cell differs, so does this."""
    ordered = sorted(changes, key=lambda c: (c.row, -1 if c.column is None else c.column))
    body = [file_hash, sheet, operation, column, params, [c.model_dump() for c in ordered]]
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def _choices(finding: Finding, column: Column | None) -> tuple[str, list[tuple[str, dict[str, Any], bool]]] | None:
    """Operation and (label, parameters, suggested) choices for a finding. None means flag only."""
    evidence = finding.evidence
    match finding.problem:
        case Problem.WHITESPACE:
            return "trim_whitespace", [("Remove extra spaces", {}, True)]
        case Problem.ENCODING if evidence.get("reversible"):
            return "repair_encoding", [("Restore letters", {}, True)]
        case Problem.DUPLICATE_ROW:
            return "remove_duplicate_rows", [("Remove repeated rows", {}, True)]
        case Problem.DISGUISED_NULL:
            return "nulls_to_empty", [("Make these cells empty", {"tokens": evidence["tokens"]}, True)]
        case Problem.CATEGORY if evidence.get("mapping"):
            return "merge_categories", [("Use the most common spelling", {"mapping": evidence["mapping"]}, True)]
        case Problem.DATE_FORMAT if evidence.get("reading") != "two_digit":
            style = column.date_style
            target = {
                "order": style.order or "YMD",
                "sep": style.sep if style.order else "-",
                "padded": style.padded,
            }
            if evidence["reading"] == "clear":
                return "standardize_dates", [(f"Write as {style.label}", target, True)]
            return "standardize_dates", [
                ("Read as day/month", target | {"read_as": "DMY"}, False),
                ("Read as month/day", target | {"read_as": "MDY"}, False),
            ]
        case Problem.NUMBER_FORMAT:
            style = column.number_style
            target = {"decimal": style.decimal or ".", "grouped": style.grouped}
            if evidence["reading"] == "clear":
                return "standardize_numbers", [(f"Write like {style.label}", target, True)]
            thousands = style.places is not None and style.places != 3
            return "standardize_numbers", [
                ("Read as thousands", target | {"read_as": "thousands"}, thousands),
                ("Read as a decimal", target | {"read_as": "decimal"}, False),
            ]
    return None


def make_proposal(
    table: Table,
    columns: list[Column],
    file_hash: str,
    finding: Finding,
    proposal_id: str,
    operation: str,
    column: int | None,
    choices: list[tuple[str, dict[str, Any], bool]],
    reason: str,
    source: Source,
) -> Proposal | None:
    options = []
    for label, params, suggested in choices:
        changes = preview(table, columns, operation, column, params)
        if changes:
            mark = fingerprint(file_hash, table.name, operation, column, params, changes)
            options.append(Option(label=label, params=params, changes=changes, fingerprint=mark, suggested=suggested))
    if not options:
        return None
    risks = {risk_of(operation, o.params, columns[column] if column is not None else None, table) for o in options}
    risk = max(risks, key=[Risk.SAFE, Risk.RISKY, Risk.AMBIGUOUS].index)
    return Proposal(
        id=proposal_id,
        finding_id=finding.id,
        sheet=table.name,
        operation=operation,
        column=column,
        risk=risk,
        reason=reason,
        options=options,
        source=source,
    )


def propose_for(
    table: Table, columns: list[Column], file_hash: str, finding: Finding, proposal_id: str
) -> Proposal | None:
    column = columns[finding.column] if finding.column is not None else None
    chosen = _choices(finding, column)
    if chosen is None:
        return None
    operation, choices = chosen
    index = None if operation == "remove_duplicate_rows" else finding.column
    try:
        reason = CATALOGUE[operation][2] + "."
        return make_proposal(
            table, columns, file_hash, finding, proposal_id, operation, index, choices, reason, finding.source
        )
    except RepairError:
        return None
