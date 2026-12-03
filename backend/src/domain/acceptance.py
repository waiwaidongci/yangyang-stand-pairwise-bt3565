"""修后验收：用修前修后都比过且期间没修的同一组参照架拟合优先度，降幅达到验收线才准归还。"""

import numpy as np
from scipy.optimize import minimize
from scipy.special import expit

from src.domain.contract import Parameters
from src.domain.numeric import number

MIN_REFERENCES = 3
MIN_ROUND_TICKETS = 4
REDUCTION_LINE = 0.25
SHRINKAGE = Parameters().shrinkage

RULE = {
    "metric": "repair_priority_reduction",
    "operator": ">=",
    "threshold": REDUCTION_LINE,
    "min_reference_stands": MIN_REFERENCES,
    "min_round_tickets": MIN_ROUND_TICKETS,
    "shrinkage": SHRINKAGE,
    "success_action": "return_stand_to_section",
    "fallback_action": "keep_stand_for_repair",
}


def fit_group(tickets, group, stand_id, shrinkage):
    """Bradley–Terry fit of one repaired stand against a fixed reference group."""
    index = {stand: offset for offset, stand in enumerate(group)}
    left = np.full(len(tickets), index[stand_id])
    right = np.asarray([index[ticket["reference_stand"]] for ticket in tickets])
    observed = np.asarray([ticket["stand_first"] for ticket in tickets], dtype=float)

    def objective(scores):
        margin = scores[left] - scores[right]
        cost = np.sum(np.logaddexp(0.0, margin) - observed * margin)
        residual = expit(margin) - observed
        gradient = shrinkage * scores
        np.add.at(gradient, left, residual)
        np.add.at(gradient, right, -residual)
        return cost + 0.5 * shrinkage * np.sum(scores ** 2), gradient

    fit_result = minimize(objective, np.zeros(len(group)), jac=True, method="L-BFGS-B")
    if not fit_result.success:
        raise ValueError("The reference group fit could not reach a stable optimum.")
    centered = fit_result.x - fit_result.x.mean()
    return centered[index[stand_id]]


def assess(tickets, repairs, stand_id, shrinkage=SHRINKAGE):
    """Fit pre/post repair priority on the same clean reference group and grade the drop."""
    pre = [ticket for ticket in tickets if ticket["phase"] == "pre"]
    post = [ticket for ticket in tickets if ticket["phase"] == "post"]
    base = {"reference_stands": [], "excluded_stands": [], "pre_probability": None,
            "post_probability": None, "reduction": None, "passed": False}
    if not pre or not post:
        return {**base, "reason": "need_both_rounds"}
    pre_end = max(ticket["compared_at"] for ticket in pre)
    post_start = min(ticket["compared_at"] for ticket in post)
    if pre_end > post_start:
        return {**base, "reason": "rounds_overlap"}
    pre_refs = {ticket["reference_stand"] for ticket in pre}
    post_refs = {ticket["reference_stand"] for ticket in post}
    common = (pre_refs & post_refs) - {stand_id}
    tainted = {row["stand_id"] for row in repairs if pre_end <= row["repaired_at"] <= post_start}
    excluded = (
        [{"stand": stand, "reason": "repaired_between_rounds"} for stand in sorted(common & tainted)]
        + [{"stand": stand, "reason": "missing_round"} for stand in sorted((pre_refs ^ post_refs) - {stand_id})]
    )
    eligible = sorted(common - tainted)
    if len(eligible) < MIN_REFERENCES:
        return {**base, "reference_stands": eligible, "excluded_stands": excluded,
                "reason": "insufficient_references"}
    pre_rows = [ticket for ticket in pre if ticket["reference_stand"] in eligible]
    post_rows = [ticket for ticket in post if ticket["reference_stand"] in eligible]
    if len(pre_rows) < MIN_ROUND_TICKETS or len(post_rows) < MIN_ROUND_TICKETS:
        return {**base, "reference_stands": eligible, "excluded_stands": excluded,
                "reason": "insufficient_tickets"}
    group = [stand_id, *eligible]
    pre_probability = number(expit(fit_group(pre_rows, group, stand_id, shrinkage)))
    post_probability = number(expit(fit_group(post_rows, group, stand_id, shrinkage)))
    reduction = number(pre_probability - post_probability)
    return {
        "reference_stands": eligible, "excluded_stands": excluded,
        "pre_probability": pre_probability, "post_probability": post_probability,
        "reduction": reduction, "passed": reduction >= REDUCTION_LINE, "reason": None,
    }
