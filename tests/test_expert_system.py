"""Inference engine, knowledge base and scorer.

Engine tests use throwaway rules, so they do not depend on the real knowledge base."""
import pytest

from src.difficulty_scorer import categorize, finalize_score, rate, score_route
from src.inference_engine import forward_chain
from src.baseline_rating import distance_only_rating
from src.knowledge_base import RULES, Rule, rules_for
from src.route_analyzer import RouteFeatures

DUMMY_RULES = [
    Rule("T1", "any", lambda f: f["elevation_gain_m"] > 100, {"climbing": "high"}, 1.0, "climb"),
    Rule("T2", "any", lambda f: f["distance_km"] > 10, {"length": "long"}, 1.0, "distance"),
    # T3 can only fire after T1 and T2 have asserted their facts -> tests chaining
    Rule("T3", "any", lambda f: f["climbing"] == "high" and f["length"] == "long",
         {"endurance": "high"}, 0.5, "endurance"),
]


def route(km=1.0, gain=0.0, grade=0.0, share=0.0):
    return RouteFeatures("running", km, gain, grade, share)


def fired_ids(features):
    return [r.id for r in forward_chain(features.as_facts(), rules_for("running"))[1]]


# --- inference engine -------------------------------------------------------------

def test_chaining_reaches_fixed_point():
    facts, fired = forward_chain({"elevation_gain_m": 300, "distance_km": 12}, DUMMY_RULES)
    assert [r.id for r in fired] == ["T1", "T2", "T3"]
    assert facts["endurance"] == "high"


def test_missing_fact_does_not_crash():
    facts, fired = forward_chain({"elevation_gain_m": 300, "distance_km": 3}, DUMMY_RULES)
    assert [r.id for r in fired] == ["T1"]
    assert "endurance" not in facts


def test_chained_rule_listed_first_still_fires_after_its_premises():
    reordered = [DUMMY_RULES[2], DUMMY_RULES[0], DUMMY_RULES[1]]
    _, fired = forward_chain({"elevation_gain_m": 300, "distance_km": 12}, reordered)
    assert [r.id for r in fired] == ["T1", "T2", "T3"]


def test_trace_records_rules_fired_per_cycle():
    trace = []
    forward_chain({"elevation_gain_m": 300, "distance_km": 12}, DUMMY_RULES, trace)
    assert [[r.id for r in cycle] for cycle in trace] == [["T1", "T2"], ["T3"]]


def test_engine_does_not_modify_input_facts():
    facts = {"elevation_gain_m": 300, "distance_km": 12}
    forward_chain(facts, DUMMY_RULES)
    assert facts == {"elevation_gain_m": 300, "distance_km": 12}


def test_engine_is_deterministic():
    facts = {"elevation_gain_m": 300, "distance_km": 12}
    runs = [[r.id for r in forward_chain(facts, DUMMY_RULES)[1]] for _ in range(5)]
    assert all(run == runs[0] for run in runs)


# --- knowledge base ---------------------------------------------------------------

def test_rule_ids_are_unique():
    ids = [r.id for r in RULES]
    assert len(ids) == len(set(ids))


@pytest.mark.parametrize("km,expected", [(4.9, []), (5.0, ["R1a"]), (10.0, ["R1b"]),
                                         (21.1, ["R1c"]), (42.2, ["R1c"])])
def test_distance_tiers_are_exclusive(km, expected):
    assert fired_ids(route(km=km)) == expected


def test_easy_flat_route_fires_nothing():
    assert fired_ids(route(km=1.0, gain=5, grade=0.01, share=0.0)) == []


def test_severe_climb_chains_r5():
    ids = fired_ids(route(km=2.0, gain=120, grade=0.10, share=0.30))
    assert ids == ["R2b", "R3b", "R4b", "R5"]


def test_long_hilly_route_chains_r6():
    ids = fired_ids(route(km=12.0, gain=50, grade=0.03, share=0.0))
    assert ids == ["R1b", "R2a", "R6"]


# --- scorer -----------------------------------------------------------------------

@pytest.mark.parametrize("score,cat", [(1.0, "Easy"), (1.9, "Easy"), (2.0, "Moderate"),
                                       (3.5, "Hard"), (4.0, "Very Hard"), (5.0, "Very Hard")])
def test_categories(score, cat):
    assert categorize(score) == cat


@pytest.mark.parametrize("bad", [0.9, 5.1])
def test_categorize_rejects_out_of_range(bad):
    with pytest.raises(ValueError):
        categorize(bad)


@pytest.mark.parametrize("raw,final", [(1.96, 1.9), (2.3, 2.3), (0.0, 1.0), (7.5, 5.0)])
def test_finalize_truncates_and_clamps(raw, final):
    assert finalize_score(raw) == final


@pytest.mark.parametrize("km", [0.5, 1.0, 2.9, 3.0, 4.5, 8.0, 12.0, 20.0])
def test_flat_route_matches_distance_only_baseline(km):
    expert, baseline = rate(route(km=km)), distance_only_rating(route(km=km))
    assert (expert.score, expert.category) == (baseline.score, baseline.category)


@pytest.mark.parametrize("km", [0.5, 2.0, 2.9, 5.0, 8.0, 12.0])
@pytest.mark.parametrize("gain,grade,share", [(0, 0, 0), (40, 0.05, 0.02),
                                              (120, 0.10, 0.30), (500, 0.15, 0.6)])
def test_expert_never_rates_below_baseline(km, gain, grade, share):
    f = route(km=km, gain=gain, grade=grade, share=share)
    assert rate(f).score >= distance_only_rating(f).score


def test_explanation_shows_distance_base():
    result = score_route(route(km=1.0), [])
    assert (result.score, result.category) == (1.2, "Easy")
    assert "Distance base: 1.20" in result.explanation


def test_climbing_group_is_capped():
    # Distance base 1.4 + climbing points 0.5 + 0.5 + 0.25 + 0.25 = 1.5, capped to 1.0.
    result = rate(route(km=2.0, gain=120, grade=0.10, share=0.30))
    assert result.score == 2.4
    assert result.category == "Moderate"
    assert "capped: climbing limit 1" in result.explanation


def test_hardest_possible_route_scores_exactly_five():
    result = rate(route(km=20.0, gain=500, grade=0.15, share=0.6))
    assert (result.score, result.category) == (5.0, "Very Hard")
    assert "capped at the scale maximum" in result.explanation


@pytest.mark.parametrize("features,score,category", [
    (route(km=1.0, gain=9), 1.2, "Easy"),                          # typical campus route
    (route(km=4.0, gain=40, grade=0.05), 2.3, "Moderate"),         # 1.8 + R2a + R3a
    (route(km=12.0, gain=50, grade=0.03), 3.6, "Hard"),            # 3.18 + R2a + R6
])
def test_sample_routes(features, score, category):
    result = rate(features)
    assert (result.score, result.category) == (score, category)


def test_explanation_references_every_fired_rule():
    result = rate(route(km=12.0, gain=50, grade=0.03))
    for rule_id in result.fired_rule_ids:
        assert f"{rule_id}:" in result.explanation
