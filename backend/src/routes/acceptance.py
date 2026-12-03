from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query

from src.cache import write_allowed
from src.enums import CaseState, Role
from src.errors import Problem
from src.schemas.acceptance import (
    CaseInput,
    CaseItem,
    EvaluationItem,
    EvaluationResult,
    RepairEventInput,
    RepairEventItem,
    RepairEventResult,
    ReturnInput,
    TicketBatchInput,
    TicketBatchResult,
)
from src.security import current_user, require
from src.services import acceptance

router = APIRouter(tags=["Repair acceptance"])


def throttle(user):
    if not write_allowed(f"acceptance:{user['id']}", 30):
        raise Problem(429, "acceptance_limited", "Acceptance write quota reached.")


@router.post("/repair-events", response_model=RepairEventResult, status_code=201)
def record_repair(data: RepairEventInput, user=Depends(require(Role.ANALYST))):
    throttle(user)
    return acceptance.record_repair(data, user["id"])


@router.get("/repair-events", response_model=list[RepairEventItem])
def list_repairs(
    stand_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return acceptance.list_repairs(stand_id, limit, offset)


@router.post("/acceptance-cases", response_model=CaseItem, status_code=201)
def open_case(data: CaseInput, user=Depends(require(Role.ANALYST))):
    throttle(user)
    return acceptance.open_case(data, user["id"])


@router.get("/acceptance-cases", response_model=list[CaseItem])
def list_cases(
    state: CaseState | None = None,
    stand_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return acceptance.list_cases(state, stand_id, limit, offset)


@router.get("/acceptance-cases/{case_id}", response_model=CaseItem)
def case_detail(case_id: UUID, _user=Depends(current_user)):
    return acceptance.case_detail(case_id)


@router.post("/acceptance-cases/{case_id}/tickets", response_model=TicketBatchResult, status_code=201)
def record_tickets(case_id: UUID, data: TicketBatchInput, user=Depends(require(Role.ANALYST))):
    throttle(user)
    return acceptance.record_tickets(case_id, data, user["id"])


@router.post("/acceptance-cases/{case_id}/evaluate", response_model=EvaluationResult)
def evaluate(case_id: UUID, user=Depends(require(Role.ANALYST))):
    throttle(user)
    return acceptance.evaluate(case_id, user["id"])


@router.post("/acceptance-cases/{case_id}/return", response_model=CaseItem)
def return_case(case_id: UUID, data: ReturnInput, user=Depends(require(Role.ANALYST))):
    throttle(user)
    return acceptance.return_case(case_id, data, user["id"])


@router.post("/acceptance-cases/{case_id}/recalculate", response_model=EvaluationResult)
def recalculate(case_id: UUID, user=Depends(require(Role.ANALYST))):
    throttle(user)
    return acceptance.recalculate(case_id, user["id"])


@router.post("/acceptance-cases/{case_id}/handback", response_model=CaseItem)
def handback(case_id: UUID, user=Depends(require(Role.ANALYST))):
    throttle(user)
    return acceptance.handback(case_id, user["id"])


@router.post("/acceptance-cases/{case_id}/revoke", response_model=EvaluationResult)
def revoke(case_id: UUID, user=Depends(require(Role.ANALYST))):
    throttle(user)
    return acceptance.revoke(case_id, user["id"])


@router.get("/acceptance-cases/{case_id}/evaluations", response_model=list[EvaluationItem])
def evaluation_history(
    case_id: UUID,
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
    offset: Annotated[int, Query(ge=0)] = 0,
    _user=Depends(current_user),
):
    return acceptance.evaluation_history(case_id, limit, offset)
