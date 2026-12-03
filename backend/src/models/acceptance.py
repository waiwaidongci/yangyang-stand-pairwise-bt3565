from uuid import uuid4

from psycopg.types.json import Jsonb

REPAIR_SUMMARY = "id, stand_id, repaired_at, note, created_at"
CASE_SUMMARY = ("id, stand_id, repair_id, state, resume_state, reduction, reference_stands, "
                "tainted_stands, evaluated_at, returned_section, returned_at, signed_by, "
                "recalled_at, created_at, updated_at")
TICKET_SUMMARY = "id, case_id, phase, reference_stand, stand_first, voter, compared_at, created_at"
EVALUATION_SUMMARY = ("id, case_id, kind, reference_stands, excluded_stands, pre_probability, "
                      "post_probability, reduction, passed, reason, created_at")


def insert_repair(conn, stand_id, repaired_at, note, actor_id):
    created = conn.execute(
        f"INSERT INTO repair_events(id,stand_id,repaired_at,note,recorded_by) VALUES (%s,%s,%s,%s,%s) "
        f"ON CONFLICT ON CONSTRAINT repair_events_stand_time_key DO NOTHING RETURNING {REPAIR_SUMMARY}",
        (uuid4(), stand_id, repaired_at, note, actor_id),
    ).fetchone()
    if created:
        return created, True
    existing = conn.execute(
        f"SELECT {REPAIR_SUMMARY} FROM repair_events WHERE stand_id=%s AND repaired_at=%s",
        (stand_id, repaired_at),
    ).fetchone()
    return existing, False


def retrieve_repair(conn, repair_id):
    return conn.execute(f"SELECT {REPAIR_SUMMARY} FROM repair_events WHERE id=%s", (repair_id,)).fetchone()


def repairs_for_stands(conn, stand_ids):
    return conn.execute(
        f"SELECT {REPAIR_SUMMARY} FROM repair_events WHERE stand_id = ANY(%s) ORDER BY repaired_at, id",
        (stand_ids,),
    ).fetchall()


def list_repairs(conn, stand_id, limit, offset):
    if stand_id is None:
        query = f"SELECT {REPAIR_SUMMARY} FROM repair_events"
        args = ()
    else:
        query = f"SELECT {REPAIR_SUMMARY} FROM repair_events WHERE stand_id=%s"
        args = (stand_id,)
    return conn.execute(query + " ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s", (*args, limit, offset)).fetchall()


def insert_case(conn, stand_id, repair_id, actor_id):
    return conn.execute(
        f"INSERT INTO acceptance_cases(id,stand_id,repair_id,created_by) VALUES (%s,%s,%s,%s) RETURNING {CASE_SUMMARY}",
        (uuid4(), stand_id, repair_id, actor_id),
    ).fetchone()


def retrieve_case(conn, case_id, lock=False):
    statement = f"SELECT {CASE_SUMMARY} FROM acceptance_cases WHERE id=%s"
    if lock:
        statement += " FOR UPDATE"
    return conn.execute(statement, (case_id,)).fetchone()


def list_cases(conn, state, stand_id, limit, offset):
    clauses, args = [], []
    if state is not None:
        clauses.append("state=%s")
        args.append(state)
    if stand_id is not None:
        clauses.append("stand_id=%s")
        args.append(stand_id)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    return conn.execute(
        f"SELECT {CASE_SUMMARY} FROM acceptance_cases{where} ORDER BY created_at DESC, id DESC LIMIT %s OFFSET %s",
        (*args, limit, offset),
    ).fetchall()


def pause_for_repair(conn, stand_id, repaired_at):
    """Pause passed cases whose used reference group was repaired between the two rounds."""
    return conn.execute(
        """WITH windows AS (
            SELECT case_id,
                   max(compared_at) FILTER (WHERE phase='pre') AS pre_end,
                   min(compared_at) FILTER (WHERE phase='post') AS post_start
            FROM comparison_tickets GROUP BY case_id
        ), affected AS (
            SELECT c.id, c.state FROM acceptance_cases c
            JOIN windows w ON w.case_id = c.id
            WHERE c.state IN ('returnable','returned')
              AND c.reference_stands ? %s
              AND %s::timestamptz BETWEEN w.pre_end AND w.post_start
        )
        UPDATE acceptance_cases c
        SET state='paused', resume_state=a.state,
            tainted_stands=(SELECT jsonb_agg(DISTINCT value ORDER BY value)
                            FROM jsonb_array_elements_text(c.tainted_stands || jsonb_build_array(%s)) AS t(value)),
            updated_at=now()
        FROM affected a WHERE c.id=a.id
        RETURNING c.id, c.resume_state""",
        (stand_id, repaired_at, stand_id),
    ).fetchall()


def save_assessment(conn, case_id, state, result, mark_recalled):
    tainted = [item["stand"] for item in result["excluded_stands"] if item["reason"] == "repaired_between_rounds"]
    return conn.execute(
        f"""UPDATE acceptance_cases
        SET state=%s, reduction=%s, reference_stands=%s, tainted_stands=%s,
            evaluated_at=now(), resume_state=NULL,
            recalled_at=CASE WHEN %s THEN now() ELSE NULL END, updated_at=now()
        WHERE id=%s RETURNING {CASE_SUMMARY}""",
        (state, result["reduction"], Jsonb(result["reference_stands"]), Jsonb(tainted),
         mark_recalled, case_id),
    ).fetchone()


def mark_returned(conn, case_id, section, signed_by):
    return conn.execute(
        f"""UPDATE acceptance_cases
        SET state='returned', returned_section=%s, returned_at=now(), signed_by=%s, updated_at=now()
        WHERE id=%s AND state='returnable' RETURNING {CASE_SUMMARY}""",
        (section, signed_by, case_id),
    ).fetchone()


def mark_handed_back(conn, case_id):
    return conn.execute(
        f"""UPDATE acceptance_cases
        SET state='reacceptance', recalled_at=NULL, updated_at=now()
        WHERE id=%s AND state='recalled' RETURNING {CASE_SUMMARY}""",
        (case_id,),
    ).fetchone()


def insert_ticket(conn, case_id, ticket):
    return conn.execute(
        f"""INSERT INTO comparison_tickets(id,case_id,phase,reference_stand,stand_first,voter,compared_at)
        VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT ON CONSTRAINT tickets_natural_key DO NOTHING
        RETURNING {TICKET_SUMMARY}""",
        (uuid4(), case_id, ticket.phase.value, ticket.reference_stand, ticket.stand_first,
         ticket.voter, ticket.compared_at),
    ).fetchone()


def tickets_for_case(conn, case_id):
    return conn.execute(
        f"SELECT {TICKET_SUMMARY} FROM comparison_tickets WHERE case_id=%s ORDER BY compared_at, id",
        (case_id,),
    ).fetchall()


def count_tickets_since(conn, case_id, since):
    return conn.execute(
        "SELECT count(*) AS count FROM comparison_tickets WHERE case_id=%s AND created_at > %s",
        (case_id, since),
    ).fetchone()["count"]


def insert_evaluation(conn, case_id, kind, result, actor_id):
    return conn.execute(
        f"""INSERT INTO acceptance_evaluations(case_id,kind,reference_stands,excluded_stands,
            pre_probability,post_probability,reduction,passed,reason,created_by)
        VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING {EVALUATION_SUMMARY}""",
        (case_id, kind, Jsonb(result["reference_stands"]), Jsonb(result["excluded_stands"]),
         result["pre_probability"], result["post_probability"], result["reduction"],
         result["passed"], result["reason"], actor_id),
    ).fetchone()


def evaluations_for_case(conn, case_id, limit, offset):
    return conn.execute(
        f"SELECT {EVALUATION_SUMMARY} FROM acceptance_evaluations WHERE case_id=%s ORDER BY id DESC LIMIT %s OFFSET %s",
        (case_id, limit, offset),
    ).fetchall()
