"""Approval guard: the only code that applies repairs.

This is a hook that runs before every change. It refuses to continue unless the user approved this
exact repair, identified by a fingerprint of the file, the parameters and every affected cell.
"""

from dataclasses import dataclass

from .engine.models import Option, Proposal, Risk
from .engine.propose import fingerprint
from .engine.repairs import preview
from .engine.table import Table


class ApprovalError(PermissionError):
    """The repair is not covered by a valid approval."""


@dataclass(frozen=True)
class Approval:
    """A user decision. Created only from an explicit request made through the interface."""

    proposal_id: str
    fingerprint: str
    individual: bool


def check(proposal: Proposal, approval: Approval | None) -> Option:
    if approval is None:
        raise ApprovalError("This repair has not been approved.")
    if approval.proposal_id != proposal.id:
        raise ApprovalError("This approval belongs to another repair.")
    if proposal.status != "pending":
        raise ApprovalError("This repair has already been decided.")
    if proposal.risk != Risk.SAFE and not approval.individual:
        raise ApprovalError("Risky and ambiguous repairs must be approved one by one.")
    option = next((o for o in proposal.options if o.fingerprint == approval.fingerprint), None)
    if option is None:
        raise ApprovalError("This repair changed after it was shown. Please review it again.")
    return option


def apply_repair(
    table: Table,
    columns: list,
    file_hash: str,
    proposal: Proposal,
    approval: Approval | None,
    accepted_risks: bool,
) -> tuple[Table, Option]:
    """Check the approval, recalculate the repair and apply it to a copy."""
    if not accepted_risks:
        raise ApprovalError("This workbook contains content that may be lost. Accept the listed risks first.")
    option = check(proposal, approval)
    changes = preview(table, columns, proposal.operation, proposal.column, option.params)
    current = fingerprint(file_hash, table.name, proposal.operation, proposal.column, option.params, changes)
    if current != option.fingerprint:
        raise ApprovalError("The data changed after this repair was shown. Please review it again.")
    if any((c.row, c.column) in table.locked for c in changes):
        raise ApprovalError("Formula cells cannot be changed.")
    return table.apply(changes), option
