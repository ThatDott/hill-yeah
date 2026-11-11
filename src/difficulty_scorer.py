"""Score (1.0-5.0), category and explanation from fired rules.            [Member 2 - YOUR CODE]

Categories (from the proposal): 1.0-1.9 Easy, 2.0-2.9 Moderate, 3.0-3.9 Hard, 4.0-5.0 Very Hard
"""
from dataclasses import dataclass, field
from typing import List


@dataclass
class DifficultyResult:
    score: float
    category: str
    fired_rule_ids: List[str] = field(default_factory=list)
    explanation: str = ""


def categorize(score: float) -> str:
    """TODO(member 2): map a score to its category (watch the boundaries, e.g. 1.95)."""
    raise NotImplementedError


def score_route(features, fired_rules) -> DifficultyResult:
    """TODO(member 2): base score + contributions (capped per group), clamp to [1, 5],
    categorize, and build the explanation from the fired rules in order."""
    raise NotImplementedError


def distance_only_rating(features) -> DifficultyResult:
    """The expert system's BASELINE: rate by distance alone (no elevation knowledge).

    TODO(member 2): define it now so it is fixed before evaluation.
    """
    raise NotImplementedError
