"""Distance-only difficulty rating: the expert system's baseline.

It answers "how hard would this route look if we ignored hills?" It uses total distance
only (no elevation gain, sustained grade or steep share) and the knowledge base's
distance_score(), the same distance scale the expert system starts from. So the expert
system equals this baseline on a route with no hill rules, and any difference between
the two comes from elevation knowledge alone.
"""
from src.difficulty_scorer import DifficultyResult, categorize, finalize_score
from src.knowledge_base import distance_score


def distance_only_rating(features) -> DifficultyResult:
    """Rate a route from its distance alone."""
    score = finalize_score(distance_score(features.distance_km))
    category = categorize(score)

    return DifficultyResult(
        score=score,
        category=category,
        fired_rule_ids=[],
        explanation=(f"{category} ({score:.1f}/5) - distance-only baseline: "
                     f"{features.distance_km:.2f} km, elevation ignored."),
    )
