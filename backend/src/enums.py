from enum import StrEnum


class Role(StrEnum):
    ANALYST = "analyst"
    REVIEWER = "reviewer"
    READER = "reader"


class RunState(StrEnum):
    QUEUED = "queued"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"


class Verdict(StrEnum):
    APPROVE = "approve"
    REJECT = "reject"


class CaseState(StrEnum):
    ASSESSING = "assessing"
    RETURNABLE = "returnable"
    RETURNED = "returned"
    PAUSED = "paused"
    RECALLED = "recalled"
    REACCEPTANCE = "reacceptance"


class Phase(StrEnum):
    PRE = "pre"
    POST = "post"


class EvalKind(StrEnum):
    INITIAL = "initial"
    RECALC = "recalc"
    REVOKE = "revoke"
    REACCEPTANCE = "reacceptance"
