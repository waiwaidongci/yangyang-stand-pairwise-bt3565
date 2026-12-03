from datetime import datetime
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from src.enums import CaseState, EvalKind, Phase

STAND = r"^[A-Za-z0-9._-]+$"


class RepairEventInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    stand_id: str = Field(min_length=1, max_length=32, pattern=STAND)
    repaired_at: AwareDatetime
    note: str | None = Field(default=None, min_length=1, max_length=300)


class RepairEventItem(BaseModel):
    id: UUID
    stand_id: str
    repaired_at: datetime
    note: str | None
    created_at: datetime


class RepairEventResult(RepairEventItem):
    paused_case_ids: list[UUID]


class CaseInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    repair_id: UUID


class CaseItem(BaseModel):
    id: UUID
    stand_id: str
    repair_id: UUID
    state: CaseState
    resume_state: CaseState | None
    reduction: float | None
    reference_stands: list[str]
    tainted_stands: list[str]
    evaluated_at: datetime | None
    returned_section: str | None
    returned_at: datetime | None
    signed_by: str | None
    recalled_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TicketInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    phase: Phase
    reference_stand: str = Field(min_length=1, max_length=32, pattern=STAND)
    stand_first: int = Field(ge=0, le=1)
    voter: str = Field(min_length=1, max_length=48, pattern=STAND)
    compared_at: AwareDatetime


class TicketBatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    tickets: list[TicketInput] = Field(min_length=1, max_length=200)


class TicketItem(BaseModel):
    id: UUID
    case_id: UUID
    phase: Phase
    reference_stand: str
    stand_first: int
    voter: str
    compared_at: datetime
    created_at: datetime


class TicketBatchResult(BaseModel):
    case_id: UUID
    recorded: int
    duplicates: int
    tickets: list[TicketItem]


class ReturnInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    section: str = Field(min_length=1, max_length=32, pattern=STAND)
    signed_by: str = Field(min_length=1, max_length=48, pattern=STAND)


class ExcludedStand(BaseModel):
    stand: str
    reason: str


class EvaluationItem(BaseModel):
    id: int
    case_id: UUID
    kind: EvalKind
    reference_stands: list[str]
    excluded_stands: list[ExcludedStand]
    pre_probability: float | None
    post_probability: float | None
    reduction: float | None
    passed: bool
    reason: str | None
    created_at: datetime


class EvaluationResult(BaseModel):
    case_id: UUID
    state: CaseState
    evaluation: EvaluationItem
