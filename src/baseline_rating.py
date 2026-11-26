"""Distance-only difficulty rating: the expert system's baseline.

It answers "how hard would this route look if we ignored hills?" It uses total distance
only (no elevation gain, sustained grade or steep share) and the same distance tiers as
the knowledge base, so any rating difference comes from elevation knowledge alone.

Distance maps linearly onto the 1-5 scale between the tier bounds below, so its output
(DifficultyResult) is directly comparable with the expert system's rating.
"""
import numpy as np

from src.difficulty_scorer import DifficultyResult, categorize, finalize_score
from src.knowledge_base import THRESHOLDS

_TIERS = THRESHOLDS["running"]["distance_km"]
MAX_DISTANCE_KM = 15.0  # distance at which the baseline reaches 5.0

# (distance km, score) anchor points: each tier bound starts the next category.
DISTANCE_SCALE = [
    (0.0, 1.0),                      # Easy from 0 km
    (_TIERS["moderate"], 2.0),       # Moderate from 3 km
    (_TIERS["long"], 3.0),           # Hard from 6 km
    (_TIERS["very_long"], 4.0),      # Very Hard from 10 km
    (MAX_DISTANCE_KM, 5.0),
]


def distance_only_rating(features) -> DifficultyResult:
    """Rate a route from its distance alone."""
    km, scores = zip(*DISTANCE_SCALE)
    score = finalize_score(float(np.interp(features.distance_km, km, scores)))  # clamps ends
    category = categorize(score)

    return DifficultyResult(
        score=score,
        category=category,
        fired_rule_ids=[],
        explanation=(f"{category} ({score:.1f}/5) - distance-only baseline: "
                     f"{features.distance_km:.2f} km, elevation ignored."),
    )
