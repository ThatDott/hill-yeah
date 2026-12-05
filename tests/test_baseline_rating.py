"""Distance-only baseline rating."""
import pytest

from src.baseline_rating import distance_only_rating
from src.route_analyzer import RouteFeatures


def rating(km, gain=0.0, grade=0.0, share=0.0):
    return distance_only_rating(RouteFeatures("running", km, gain, grade, share))


@pytest.mark.parametrize("km,category", [
    (0.0, "Easy"), (4.99, "Easy"),            # below a 5K
    (5.0, "Moderate"), (9.99, "Moderate"),    # 5K up to 10K
    (10.0, "Hard"), (21.0, "Hard"),           # 10K up to a half marathon
    (21.1, "Very Hard"), (50.0, "Very Hard"), # half marathon and beyond
])
def test_category_boundaries(km, category):
    assert rating(km).category == category


def test_score_stays_on_scale():
    assert rating(0.0).score == 1.0
    assert rating(42.2).score == 5.0   # a full marathon reaches the top of the scale
    assert rating(100.0).score == 5.0


def test_elevation_is_ignored():
    flat, hilly = rating(4.0), rating(4.0, gain=300, grade=0.2, share=0.8)
    assert (flat.score, flat.category) == (hilly.score, hilly.category)


def test_explanation_mentions_distance():
    assert "4.00 km" in rating(4.0).explanation
