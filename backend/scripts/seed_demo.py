"""Create the three local accounts and deterministic observations once."""
import json
from uuid import NAMESPACE_URL, uuid5

from src.config import settings
from src.database import pool
from src.domain.contract import SAMPLE_FILE, SLUG
from src.domain.fixture import (
    DEMO_REPAIR_STAND,
    DEMO_REPAIRED_AT,
    acceptance_ticket_rows,
    sample_rows,
)
from src.enums import Role
from src.models import datasets, users
from src.schemas.datasets import DatasetInput
from src.security import password_digest
from src.services.datasets import prepare


def seed_acceptance(conn):
    repair_id = uuid5(NAMESPACE_URL, f"https://{SLUG}/repair/{DEMO_REPAIR_STAND}")
    case_id = uuid5(NAMESPACE_URL, f"https://{SLUG}/case/{DEMO_REPAIR_STAND}")
    conn.execute(
        "INSERT INTO repair_events(id,stand_id,repaired_at,note) VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
        (repair_id, DEMO_REPAIR_STAND, DEMO_REPAIRED_AT, "demo: 横杆断裂已更换"),
    )
    conn.execute(
        "INSERT INTO acceptance_cases(id,stand_id,repair_id) VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
        (case_id, DEMO_REPAIR_STAND, repair_id),
    )
    for row in acceptance_ticket_rows(SLUG, case_id):
        conn.execute(
            "INSERT INTO comparison_tickets(id,case_id,phase,reference_stand,stand_first,voter,compared_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
            row,
        )


def seed():
    if len(settings.demo_password) < 12:
        raise RuntimeError("Set DEMO_PASSWORD before seeding.")
    rows, checksum = prepare(DatasetInput(name=SAMPLE_FILE, rows=sample_rows()))
    with pool.connection() as conn:
        for role in Role:
            if users.by_username(conn, role.value) is None:
                users.insert(conn, role.value, role.value, password_digest(settings.demo_password))
        datasets.insert(conn, SAMPLE_FILE, checksum, rows, None)
        seed_acceptance(conn)
        return conn.execute(
            "SELECT (SELECT count(*) FROM users) AS users, (SELECT count(*) FROM datasets) AS datasets, "
            "(SELECT count(*) FROM acceptance_cases) AS acceptance_cases"
        ).fetchone()


if __name__ == "__main__":
    pool.open(wait=True)
    try:
        print(json.dumps(seed()))
    finally:
        pool.close()
