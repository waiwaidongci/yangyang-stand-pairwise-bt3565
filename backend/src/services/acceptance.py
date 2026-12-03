from src.database import pool
from src.domain import acceptance
from src.enums import CaseState, EvalKind, Phase
from src.errors import Problem
from src.models import acceptance as store
from src.models import audit

TICKETABLE_STATES = (CaseState.ASSESSING, CaseState.REACCEPTANCE, CaseState.RECALLED, CaseState.PAUSED)


def record_repair(data, actor_id):
    with pool.connection() as conn:
        event, created = store.insert_repair(conn, data.stand_id, data.repaired_at, data.note, actor_id)
        paused = store.pause_for_repair(conn, data.stand_id, data.repaired_at) if created else []
        for case in paused:
            audit.record(conn, actor_id, "acceptance.paused", case["id"], {
                "stand_id": data.stand_id, "repaired_at": data.repaired_at.isoformat(),
                "resume_state": case["resume_state"],
            })
        if created:
            audit.record(conn, actor_id, "repair.recorded", event["id"], {
                "stand_id": data.stand_id, "repaired_at": data.repaired_at.isoformat(),
                "paused_case_ids": [str(case["id"]) for case in paused],
            })
    return {**event, "paused_case_ids": [case["id"] for case in paused]}


def list_repairs(stand_id, limit, offset):
    with pool.connection() as conn:
        return store.list_repairs(conn, stand_id, limit, offset)


def open_case(data, actor_id):
    with pool.connection() as conn:
        repair = store.retrieve_repair(conn, data.repair_id)
        if repair is None:
            raise Problem(404, "repair_missing", "Repair event was not found.")
        case = store.insert_case(conn, repair["stand_id"], repair["id"], actor_id)
        audit.record(conn, actor_id, "acceptance.opened", case["id"], {"stand_id": repair["stand_id"]})
    return case


def list_cases(state, stand_id, limit, offset):
    with pool.connection() as conn:
        return store.list_cases(conn, state.value if state else None, stand_id, limit, offset)


def case_detail(case_id):
    with pool.connection() as conn:
        case = store.retrieve_case(conn, case_id)
    if case is None:
        raise Problem(404, "case_missing", "Acceptance case was not found.")
    return case


def record_tickets(case_id, data, actor_id):
    with pool.connection() as conn:
        case = store.retrieve_case(conn, case_id, lock=True)
        if case is None:
            raise Problem(404, "case_missing", "Acceptance case was not found.")
        if CaseState(case["state"]) not in TICKETABLE_STATES:
            raise Problem(409, "tickets_closed", "Tickets cannot be added once the case has passed acceptance.")
        repair = store.retrieve_repair(conn, case["repair_id"])
        inserted, duplicates = [], 0
        for ticket in data.tickets:
            check_ticket(case, repair, ticket)
            row = store.insert_ticket(conn, case_id, ticket)
            if row is None:
                duplicates += 1
            else:
                inserted.append(row)
        if inserted:
            audit.record(conn, actor_id, "acceptance.tickets_recorded", case_id,
                         {"count": len(inserted), "duplicates": duplicates})
    return {"case_id": case_id, "recorded": len(inserted), "duplicates": duplicates, "tickets": inserted}


def check_ticket(case, repair, ticket):
    if ticket.reference_stand == case["stand_id"]:
        raise Problem(422, "invalid_ticket", "The repaired stand cannot be its own reference.")
    if ticket.phase == Phase.PRE and ticket.compared_at >= repair["repaired_at"]:
        raise Problem(422, "invalid_ticket", "Pre-repair tickets must be compared before the repair time.")
    if ticket.phase == Phase.POST and ticket.compared_at <= repair["repaired_at"]:
        raise Problem(422, "invalid_ticket", "Post-repair tickets must be compared after the repair time.")


def assess_case(conn, case):
    rows = store.tickets_for_case(conn, case["id"])
    stands = sorted({row["reference_stand"] for row in rows})
    repairs = store.repairs_for_stands(conn, stands) if stands else []
    return acceptance.assess(rows, repairs, case["stand_id"])


def evaluate(case_id, actor_id):
    with pool.connection() as conn:
        case = store.retrieve_case(conn, case_id, lock=True)
        if case is None:
            raise Problem(404, "case_missing", "Acceptance case was not found.")
        if case["state"] == CaseState.ASSESSING:
            kind = EvalKind.INITIAL
        elif case["state"] == CaseState.REACCEPTANCE:
            kind = EvalKind.REACCEPTANCE
        else:
            raise Problem(409, "evaluation_not_open", "Only an assessing or reacceptance case can be evaluated.")
        result = assess_case(conn, case)
        evaluation = store.insert_evaluation(conn, case_id, kind.value, result, actor_id)
        state = CaseState.RETURNABLE if result["passed"] else CaseState(case["state"])
        store.save_assessment(conn, case_id, state.value, result, mark_recalled=False)
        audit.record(conn, actor_id, "acceptance.evaluated", case_id,
                     {"kind": kind.value, "passed": result["passed"], "reduction": result["reduction"]})
        return {"case_id": case_id, "state": state, "evaluation": evaluation}


def return_case(case_id, data, actor_id):
    with pool.connection() as conn:
        case = store.retrieve_case(conn, case_id, lock=True)
        if case is None:
            raise Problem(404, "case_missing", "Acceptance case was not found.")
        if case["state"] != CaseState.RETURNABLE:
            raise Problem(409, "return_not_permitted",
                          "Return requires a passed acceptance that is not paused or recalled.")
        updated = store.mark_returned(conn, case_id, data.section, data.signed_by)
        audit.record(conn, actor_id, "acceptance.returned", case_id,
                     {"section": data.section, "signed_by": data.signed_by})
    return updated


def recalculate(case_id, actor_id):
    with pool.connection() as conn:
        case = store.retrieve_case(conn, case_id, lock=True)
        if case is None:
            raise Problem(404, "case_missing", "Acceptance case was not found.")
        if case["state"] != CaseState.PAUSED:
            raise Problem(409, "case_not_paused", "Only a paused case can be recalculated.")
        result = assess_case(conn, case)
        evaluation = store.insert_evaluation(conn, case_id, EvalKind.RECALC.value, result, actor_id)
        if result["passed"]:
            state = CaseState(case["resume_state"])
            action = "acceptance.resumed"
        elif case["resume_state"] == CaseState.RETURNED:
            state = CaseState.RECALLED
            action = "acceptance.recalled"
        else:
            state = CaseState.ASSESSING
            action = "acceptance.reopened"
        store.save_assessment(conn, case_id, state.value, result, mark_recalled=state == CaseState.RECALLED)
        audit.record(conn, actor_id, action, case_id,
                     {"reduction": result["reduction"], "reason": result["reason"],
                      "resume_state": case["resume_state"]})
        return {"case_id": case_id, "state": state, "evaluation": evaluation}


def handback(case_id, actor_id):
    with pool.connection() as conn:
        case = store.retrieve_case(conn, case_id, lock=True)
        if case is None:
            raise Problem(404, "case_missing", "Acceptance case was not found.")
        if case["state"] != CaseState.RECALLED:
            raise Problem(409, "handback_not_applicable",
                          "The case is not recalled; the first confirmed action prevails.")
        updated = store.mark_handed_back(conn, case_id)
        audit.record(conn, actor_id, "acceptance.handed_back", case_id, {})
    return updated


def revoke(case_id, actor_id):
    with pool.connection() as conn:
        case = store.retrieve_case(conn, case_id, lock=True)
        if case is None:
            raise Problem(404, "case_missing", "Acceptance case was not found.")
        if case["state"] != CaseState.RECALLED:
            raise Problem(409, "revoke_not_applicable",
                          "The case is not recalled; the first confirmed action prevails.")
        supplementary = store.count_tickets_since(conn, case_id, case["recalled_at"])
        if supplementary == 0:
            raise Problem(409, "supplementary_tickets_missing",
                          "Record supplementary qualified tickets before revoking the recall.")
        result = assess_case(conn, case)
        if not result["passed"]:
            detail = result["reason"] or (
                f"reduction {result['reduction']} is below the acceptance line {acceptance.REDUCTION_LINE}")
            raise Problem(409, "reduction_below_line", f"Recalculation does not reach the acceptance line: {detail}.")
        evaluation = store.insert_evaluation(conn, case_id, EvalKind.REVOKE.value, result, actor_id)
        store.save_assessment(conn, case_id, CaseState.RETURNED.value, result, mark_recalled=False)
        audit.record(conn, actor_id, "acceptance.recall_revoked", case_id,
                     {"reduction": result["reduction"], "supplementary_tickets": supplementary})
        return {"case_id": case_id, "state": CaseState.RETURNED, "evaluation": evaluation}


def evaluation_history(case_id, limit, offset):
    with pool.connection() as conn:
        case = store.retrieve_case(conn, case_id)
        if case is None:
            raise Problem(404, "case_missing", "Acceptance case was not found.")
        return store.evaluations_for_case(conn, case_id, limit, offset)
