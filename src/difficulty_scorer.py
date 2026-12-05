"""Score (1.0-5.0), category and explanation from fired rules.

Categories (from the proposal): 1.0-1.9 Easy, 2.0-2.9 Moderate, 3.0-3.9 Hard, 4.0-5.0 Very Hard
Scores are truncated to one decimal before categorizing, matching those ranges: 1.96 is
shown as 1.9 and rated Easy. Truncating (not rounding) never lifts a score over a boundary.
"""
import math
from dataclasses import dataclass, field
from typing import List

from src.inference_engine import forward_chain
from src.knowledge_base import GROUP_CAPS, distance_score, rules_for

MIN_SCORE, MAX_SCORE = 1.0, 5.0

# (lower bound, category), checked from the top down.
CATEGORY_BOUNDS = [(4.0, "Very Hard"), (3.0, "Hard"), (2.0, "Moderate"), (MIN_SCORE, "Easy")]


@dataclass
class DifficultyResult:
    score: float
    category: str
    fired_rule_ids: List[str] = field(default_factory=list)
    explanation: str = ""


def categorize(score: float) -> str:
    """Map a score in [1.0, 5.0] to its category. Raises ValueError outside that range."""
    if not MIN_SCORE <= score <= MAX_SCORE:
        raise ValueError(f"score must be within {MIN_SCORE}-{MAX_SCORE}, got {score!r}")
    return next(name for bound, name in CATEGORY_BOUNDS if score >= bound)


def finalize_score(raw: float) -> float:
    """Clamp to the scale and truncate to one decimal."""
    clamped = min(max(raw, MIN_SCORE), MAX_SCORE)
    # The tiny epsilon keeps float error (e.g. 2.2999999) from dropping a whole tenth.
    return math.floor(clamped * 10 + 1e-9) / 10


def describe_features(features) -> str:
    """One-line summary of a route's features, used at the top of every explanation."""
    return (f"{features.distance_km:.2f} km, {features.elevation_gain_m:.0f} m gain, "
            f"max sustained grade {features.max_sustained_grade:.1%}, "
            f"{features.steep_share:.0%} steep")


def score_route(features, fired_rules) -> DifficultyResult:
    """Distance score plus each fired rule's points, capped per factor group.

    Starting from the distance-only baseline's score means a route on which no hill rule
    fires is rated exactly like the baseline, and hill rules can only raise the rating.
    """
    base = distance_score(features.distance_km)
    lines = [f"- Distance base: {base:.2f} for {features.distance_km:.2f} km "
             "(same scale as the distance-only baseline)"]
    used = {}  # points already counted per group
    total = base

    for rule in fired_rules:
        # Only add what is left under the group's cap, so one factor is not counted twice.
        cap = GROUP_CAPS.get(rule.group, float("inf"))
        points = max(min(rule.contribution, cap - used.get(rule.group, 0.0)), 0.0)
        used[rule.group] = used.get(rule.group, 0.0) + points
        total += points

        # Classification-only rules (e.g. distance tiers) carry no points to show.
        line = f"- {rule.id}: {rule.explanation}"
        if rule.contribution:
            line += f" (+{points:g})"
        if points < rule.contribution:
            line += f" [capped: {rule.group} limit {cap:g}]"
        lines.append(line)

    if total > MAX_SCORE:
        lines.append(f"- Total {total:.2f} capped at the scale maximum {MAX_SCORE:g}")

    score = finalize_score(total)
    category = categorize(score)
    header = f"{category} ({score:.1f}/5) - {describe_features(features)}."

    return DifficultyResult(
        score=score,
        category=category,
        fired_rule_ids=[r.id for r in fired_rules],
        explanation="\n".join([header, *lines]),
    )


def rate(features) -> DifficultyResult:
    """Full expert-system rating: forward-chain the KB over the features, then score."""
    _, fired = forward_chain(features.as_facts(), rules_for(features.activity))
    return score_route(features, fired)
