"""Engine tests use throwaway rules so Member 2 can test the engine before the real KB exists.
Red until src/inference_engine.py and src/difficulty_scorer.py are implemented."""
import pytest

from src.difficulty_scorer import categorize
from src.inference_engine import forward_chain
from src.knowledge_base import Rule

DUMMY_RULES = [
    Rule("T1", "any", lambda f: f["elevation_gain_m"] > 100, {"climbing": "high"}, 1.0, "climb"),
    Rule("T2", "any", lambda f: f["distance_km"] > 10, {"length": "long"}, 1.0, "distance"),
    # T3 can only fire after T1 and T2 have asserted their facts -> tests chaining
    Rule("T3", "any", lambda f: f["climbing"] == "high" and f["length"] == "long",
         {"endurance": "high"}, 0.5, "endurance"),
]


def test_chaining_reaches_fixed_point():
    facts, fired = forward_chain({"elevation_gain_m": 300, "distance_km": 12}, DUMMY_RULES)
    assert [r.id for r in fired] == ["T1", "T2", "T3"]
    assert facts["endurance"] == "high"


def test_missing_fact_does_not_crash():
    facts, fired = forward_chain({"elevation_gain_m": 300, "distance_km": 3}, DUMMY_RULES)
    assert [r.id for r in fired] == ["T1"]
    assert "endurance" not in facts


@pytest.mark.parametrize("score,cat", [(1.0, "Easy"), (1.9, "Easy"), (2.0, "Moderate"),
                                       (3.5, "Hard"), (4.0, "Very Hard"), (5.0, "Very Hard")])
def test_categories(score, cat):
    assert categorize(score) == cat
