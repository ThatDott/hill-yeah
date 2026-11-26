"""Running-difficulty rules: thresholds, rules, score contributions and group caps.

Each rule has an id, the activity it applies to, a condition over working-memory facts,
the facts it asserts, a score contribution, a factor group and explanation text.
Rationale and sources for every number: docs/KNOWLEDGE_BASE.md.

Avoiding double counting:
  * the tiers of one feature use non-overlapping ranges, so at most one fires;
  * correlated features (gain, sustained grade, steep share) share the "climbing" group,
    and the scorer caps each group's total at GROUP_CAPS.

Chained rules R5 and R6 fire only on facts asserted by other rules, which is what makes
this forward chaining rather than a lookup table.

Freeze THRESHOLDS before collecting human ratings, so the rules are not tuned on the test set.
"""
from dataclasses import dataclass, field
from typing import Callable, Dict

BASE_SCORE = 1.0  # score of a route on which no rule fires

# Maximum points per factor group. 1.0 + 1.5 + 2.0 + 0.5 = 5.0, the top of the scale.
GROUP_CAPS = {"distance": 1.5, "climbing": 2.0, "endurance": 0.5}

# Lower bounds of each tier. A tier runs up to the next tier's bound.
THRESHOLDS = {
    "running": {
        "distance_km": {"moderate": 3.0, "long": 6.0, "very_long": 10.0},
        "elevation_gain_m": {"moderate": 30.0, "high": 75.0},
        "max_sustained_grade": {"moderate": 0.04, "steep": 0.08},
        "steep_share": {"some": 0.05, "much": 0.15},
    },
}


@dataclass
class Rule:
    id: str
    activity: str                                  # "running" or "any"
    condition: Callable[[Dict], bool]              # facts -> bool
    asserts: Dict = field(default_factory=dict)    # new facts added when the rule fires
    contribution: float = 0.0                      # score points added when it fires
    group: str = ""                                # factor group, for capping double counting
    explanation: str = ""


def _band(feature: str, low: float, high: float = None) -> Callable[[Dict], bool]:
    """Condition that holds when low <= facts[feature] < high (no upper bound if high is None)."""
    def condition(facts):
        value = facts[feature]
        return value >= low and (high is None or value < high)
    return condition


def build_rules(t: Dict) -> list:
    """Build the running rules from a thresholds dict shaped like THRESHOLDS["running"]."""
    dist, gain = t["distance_km"], t["elevation_gain_m"]
    grade, share = t["max_sustained_grade"], t["steep_share"]

    return [
        # R1: distance tiers
        Rule("R1a", "running", _band("distance_km", dist["moderate"], dist["long"]),
             {"distance_level": "moderate"}, 0.5, "distance",
             f"Moderate distance ({dist['moderate']:g}-{dist['long']:g} km)"),
        Rule("R1b", "running", _band("distance_km", dist["long"], dist["very_long"]),
             {"distance_level": "long"}, 1.0, "distance",
             f"Long distance ({dist['long']:g}-{dist['very_long']:g} km)"),
        Rule("R1c", "running", _band("distance_km", dist["very_long"]),
             {"distance_level": "very_long"}, 1.5, "distance",
             f"Very long distance (>= {dist['very_long']:g} km)"),

        # R2: total climbing
        Rule("R2a", "running", _band("elevation_gain_m", gain["moderate"], gain["high"]),
             {"gain_level": "moderate"}, 0.5, "climbing",
             f"Moderate elevation gain ({gain['moderate']:g}-{gain['high']:g} m)"),
        Rule("R2b", "running", _band("elevation_gain_m", gain["high"]),
             {"gain_level": "high"}, 1.0, "climbing",
             f"High elevation gain (>= {gain['high']:g} m)"),

        # R3: steepest sustained climb
        Rule("R3a", "running", _band("max_sustained_grade", grade["moderate"], grade["steep"]),
             {"grade_level": "moderate"}, 0.5, "climbing",
             f"Moderate sustained climb ({grade['moderate']:.0%}-{grade['steep']:.0%} grade)"),
        Rule("R3b", "running", _band("max_sustained_grade", grade["steep"]),
             {"grade_level": "steep"}, 1.0, "climbing",
             f"Steep sustained climb (>= {grade['steep']:.0%} grade)"),

        # R4: how much of the route is steep
        Rule("R4a", "running", _band("steep_share", share["some"], share["much"]),
             {"steep_level": "some"}, 0.25, "climbing",
             f"Some steep sections ({share['some']:.0%}-{share['much']:.0%} of the route)"),
        Rule("R4b", "running", _band("steep_share", share["much"]),
             {"steep_level": "much"}, 0.5, "climbing",
             f"Many steep sections (>= {share['much']:.0%} of the route)"),

        # R5 (chained on R2b + R3b): a big climb that is also steep is a severe climb
        Rule("R5", "running",
             lambda f: f["gain_level"] == "high" and f["grade_level"] == "steep",
             {"climb_level": "severe"}, 0.5, "climbing",
             "Severe climbing: high total gain on a steep sustained grade"),

        # R6 (chained on R1 + R2): climbing late in a long run adds fatigue
        Rule("R6", "running",
             lambda f: f["distance_level"] in ("long", "very_long")
             and f["gain_level"] in ("moderate", "high"),
             {"endurance_demand": "high"}, 0.5, "endurance",
             "High endurance demand: a long route that also climbs"),
    ]


RULES = build_rules(THRESHOLDS["running"])


def rules_for(activity: str) -> list:
    """Rules that apply to the given activity, in knowledge-base order."""
    return [r for r in RULES if r.activity in (activity, "any")]
