"""Difficulty rules for running and cycling.                               [Member 2 - YOUR DESIGN]

Suggested representation (change it if you prefer - keep it explainable):
  each rule has an id, the activity it applies to, a condition over working-memory facts,
  the fact(s) it asserts, a score contribution, a factor group, and explanation text.

Using a `group` lets the scorer cap contributions per factor (e.g. "climbing") so that
correlated features (elevation gain, max grade, steep share) are not counted twice.

Forward chaining is more than a lookup table when rules can fire on facts asserted by
OTHER rules, e.g. R10: IF climbing_level == "high" AND distance_level == "long" THEN
assert endurance_demand = "high". Aim for at least one such chained rule.
"""
from dataclasses import dataclass, field
from typing import Callable, Dict


@dataclass
class Rule:
    id: str
    activity: str                                  # "running", "cycling" or "any"
    condition: Callable[[Dict], bool]              # facts -> bool
    asserts: Dict = field(default_factory=dict)    # new facts added when the rule fires
    contribution: float = 0.0                      # score points added when it fires
    group: str = ""                                # factor group, for capping double counting
    explanation: str = ""


# TODO(member 2): thresholds from literature + local runner/cyclist input. Freeze them
# BEFORE collecting the human ratings you evaluate against (otherwise you are tuning on
# your test set).
THRESHOLDS = {
    "running": {},
    "cycling": {},
}

RULES = [
    # Rule(id="R1", activity="running", condition=lambda f: ..., asserts={...},
    #      contribution=..., group="distance", explanation="..."),
]


def rules_for(activity: str):
    return [r for r in RULES if r.activity in (activity, "any")]
