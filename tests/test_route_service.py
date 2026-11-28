import json
import math

import pytest

from src.astar import astar, straight_line_heuristic
from src.baseline import shortest_distance_route
from src.cost_function import make_cost_fn
from src.route_service import (
    InvalidRequestError,
    NoRouteError,
    RouteRequest,
    RouteResult,
    RouteServiceError,
    run_route_service,
)


def run(toy, toy_landmarks, start="lm_S", goal="lm_G", setting="high", activity="running"):
    return run_route_service(toy, RouteRequest(start, goal, setting, activity), toy_landmarks)


def test_one_call_gives_complete_result(toy, toy_landmarks):
    result = run(toy, toy_landmarks)
    assert isinstance(result, RouteResult)
    assert (result.start_node, result.goal_node) == ("S", "G")
    assert result.w == 5.0
    for route in (result.elevation_aware, result.shortest_distance):
        assert route.path[0] == "S" and route.path[-1] == "G"
        assert route.features.distance_km > 0
        assert route.expert.explanation
        assert route.baseline.fired_rule_ids == []
        assert 1.0 <= route.expert.score <= 5.0
        assert 1.0 <= route.baseline.score <= 5.0


def test_routes_match_the_underlying_algorithms(toy, toy_landmarks):
    result = run(toy, toy_landmarks)
    direct = astar(toy, "S", "G", make_cost_fn(5.0), straight_line_heuristic)
    assert result.elevation_aware.path == direct.path
    assert result.elevation_aware.cost == pytest.approx(direct.cost)
    shortest = shortest_distance_route(toy, "S", "G")
    assert result.shortest_distance.path == shortest.path
    assert result.shortest_distance.cost == pytest.approx(shortest.cost)


def test_high_weight_avoids_hill_and_distance_only_matches_shortest(toy, toy_landmarks):
    detour = run(toy, toy_landmarks, setting=50.0)
    assert "H1" not in detour.elevation_aware.path
    assert detour.elevation_aware.features.distance_km >= detour.shortest_distance.features.distance_km

    flat = run(toy, toy_landmarks, setting="distance_only")
    assert flat.elevation_aware.features.distance_km == pytest.approx(
        flat.shortest_distance.features.distance_km
    )


@pytest.mark.parametrize("setting, w", [("low", 1.0), ("distance_only", 0.0), (2, 2.0), (2.5, 2.5)])
def test_hill_setting_by_name_or_number(toy, toy_landmarks, setting, w):
    assert run(toy, toy_landmarks, setting=setting).w == w


@pytest.mark.parametrize(
    "kwargs, match",
    [
        ({"start": "nowhere"}, "unknown landmark"),
        ({"goal": "nowhere"}, "unknown landmark"),
        ({"setting": "extreme"}, "unknown hill setting"),
        ({"setting": -1}, "finite and >= 0"),
        ({"setting": math.inf}, "finite and >= 0"),
        ({"setting": math.nan}, "finite and >= 0"),
        ({"setting": None}, "name or a number"),
        ({"activity": "cycling"}, "unsupported activity"),
    ],
)
def test_invalid_requests(toy, toy_landmarks, kwargs, match):
    with pytest.raises(InvalidRequestError, match=match):
        run(toy, toy_landmarks, **kwargs)


def test_landmark_far_from_network_is_rejected(toy, toy_landmarks):
    toy_landmarks["landmarks"].append(
        {"id": "far", "name": "Far away", "area": "toy", "lat": 7.2, "lon": 125.6}
    )
    with pytest.raises(InvalidRequestError, match="nearest road"):
        run(toy, toy_landmarks, goal="far")


def test_unreachable_destination(toy, toy_landmarks):
    with pytest.raises(NoRouteError, match="lm_X"):
        run(toy, toy_landmarks, goal="lm_X")


def test_errors_share_one_base_class():
    assert issubclass(InvalidRequestError, RouteServiceError)
    assert issubclass(NoRouteError, RouteServiceError)


def test_start_equals_destination(toy, toy_landmarks):
    result = run(toy, toy_landmarks, goal="lm_S")
    for route in (result.elevation_aware, result.shortest_distance):
        assert route.path == ["S"]
        assert route.features.distance_km == 0
        assert route.expert.category == "Easy"


def test_result_is_json_serialisable(toy, toy_landmarks):
    data = run(toy, toy_landmarks).as_dict()
    text = json.dumps(data)
    assert "elevation_aware" in text and "shortest_distance" in text
    assert data["request"]["hill_setting"] == "high"
