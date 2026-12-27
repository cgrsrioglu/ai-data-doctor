"""Shared data types."""

from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class Problem(StrEnum):
    MISSING = "missing_value"
    DISGUISED_NULL = "disguised_null"
    DUPLICATE_ROW = "duplicate_row"
    DUPLICATE_KEY = "duplicate_key"
    DATE_FORMAT = "date_format"
    INVALID_DATE = "invalid_date"
    NUMBER_FORMAT = "number_format"
    TYPE_MISMATCH = "type_mismatch"
    ENCODING = "encoding"
    WHITESPACE = "whitespace"
    CATEGORY = "category_variant"
    OUTLIER = "outlier"


ROW_PROBLEMS = {Problem.DUPLICATE_ROW, Problem.DUPLICATE_KEY}


class Risk(StrEnum):
    SAFE = "safe"
    RISKY = "risky"
    AMBIGUOUS = "ambiguous"


class Source(StrEnum):
    RULE = "rule"
    AGENT = "agent"
    MEMORY = "memory"


class Change(BaseModel):
    """One changed cell. `column` is None when the whole row is removed."""

    row: int
    column: int | None
    before: Any = None
    after: Any = None


class Finding(BaseModel):
    id: str
    sheet: str
    problem: Problem
    column: int | None = None
    # Cells as (row, column). Row problems use column -1.
    cells: list[tuple[int, int]]
    explanation: str
    evidence: dict[str, Any] = Field(default_factory=dict)
    source: Source = Source.RULE
    # A hint needs judgement. It is shown separately and never counted as a finding.
    hint: bool = False
    dismissed_reason: str | None = None
    undecided: bool = False  # The AI looked at this hint and left the decision to the user.

    @property
    def active(self) -> bool:
        return not self.hint and self.dismissed_reason is None


class Option(BaseModel):
    """One way to carry out a proposal, with the exact cells it would change."""

    label: str
    params: dict[str, Any]
    changes: list[Change]
    fingerprint: str
    suggested: bool = True


class Proposal(BaseModel):
    id: str
    finding_id: str
    sheet: str
    operation: str
    column: int | None = None
    risk: Risk
    reason: str
    options: list[Option]
    source: Source = Source.RULE
    status: str = "pending"  # pending, approved, rejected, withdrawn


class Operation(BaseModel):
    id: str
    proposal_id: str
    sheet: str
    operation: str
    column: int | None = None
    params: dict[str, Any]
    changes: list[Change]
    fingerprint: str
    risk: Risk
    approved_at: str
    approval: str  # individual or group
    active: bool = True
    undone_at: str | None = None
