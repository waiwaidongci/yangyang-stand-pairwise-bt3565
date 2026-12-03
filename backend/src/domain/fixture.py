"""Fixed synthetic pair choices and the current music-stand rehearsal schedule."""

from datetime import datetime, timedelta, timezone
from uuid import NAMESPACE_URL, uuid5

import numpy as np
from scipy.special import expit

DEMO_REPAIR_STAND = "stand-07"
DEMO_REPAIRED_AT = datetime(2026, 11, 20, 18, 0, tzinfo=timezone.utc)
DEMO_REFERENCES = ("stand-01", "stand-02", "stand-03", "stand-09")
DEMO_VOTERS = ("vol-a", "vol-b", "vol-c")
DEMO_ROUND_BASES = {
    "pre": datetime(2026, 11, 18, 19, 0, tzinfo=timezone.utc),
    "post": datetime(2026, 11, 22, 19, 0, tzinfo=timezone.utc),
}


def sample_rows():
    rng = np.random.default_rng(3021)
    strengths = (-3.5, -2.9, -1.7, -1.25, -0.9, -0.5, 0.05, 0.7, 1.1, 1.9, 2.15, 3.55)
    sections = ("alto", "soprano", "tenor", "bass")
    profiles = tuple((f"stand-{i + 1:02d}", sections[i % 4], float(12 + 13 * (i % 5))) for i in range(12))
    core_pairs = [(i, j) for i in range(11) for j in range(i + 1, 11)]
    pairs = core_pairs * 3
    pairs.extend(core_pairs[:9])
    pairs.extend(((0, 11), (7, 11)) * 3)
    rng.shuffle(pairs)
    rows = []
    for index, pair in enumerate(pairs):
        left, right = pair
        if rng.random() < .5:
            left, right = right, left
        left_stand, left_section, left_hours = profiles[left]
        right_stand, right_section, right_hours = profiles[right]
        rows.append({
            "id": f"vote-{index + 1:03d}",
            "left_stand": left_stand, "left_section": left_section, "left_rehearsal_hours": left_hours,
            "right_stand": right_stand, "right_section": right_section, "right_rehearsal_hours": right_hours,
            "left_first": int(rng.random() < expit(strengths[left] - strengths[right])),
        })
    return rows


def acceptance_ticket_rows(slug, case_id):
    """Deterministic pre/post repair comparison tickets for the demo acceptance case."""
    rows = []
    for i, reference in enumerate(DEMO_REFERENCES):
        for j, voter in enumerate(DEMO_VOTERS):
            for phase, base in DEMO_ROUND_BASES.items():
                if phase == "pre":
                    stand_first = 0 if (i + j) % 4 == 3 else 1
                else:
                    stand_first = 1 if (i + j) % 4 == 0 and (i, j) != (0, 0) else 0
                rows.append((
                    uuid5(NAMESPACE_URL, f"https://{slug}/ticket/{phase}/{reference}/{voter}"),
                    case_id, phase, reference, stand_first, voter,
                    base + timedelta(minutes=5 * (i * len(DEMO_VOTERS) + j)),
                ))
    return rows
