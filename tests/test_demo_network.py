"""Mock demo network: data in sync with its generator, and each hill setting picks its route."""
import json

import pytest

import app
import config
from src import demo_network
from src.route_service import RouteRequest, run_route_service

EXPECTED_ROUTE = {"distance_only": "steep", "low": "rolling", "high": "flat"}


@pytest.fixture(scope="module")
def demo():
    G, data, _ = app.load_dataset("demo")
    return G, data


def route_for(G, data, start, dest, hill):
    return run_route_service(G, RouteRequest(start, dest, hill), landmarks_data=data)


def test_committed_json_matches_generator():
    with open(config.DEMO_GRAPH) as f:
        assert json.load(f) == json.loads(json.dumps(demo_network.build()))


def test_edges_never_shorter_than_straight_line():
    # build() raises if any edge is shorter than its straight line (A* must stay exact).
    demo_network.build()


@pytest.mark.parametrize("pair", ["campus_loop", "5k_turnaround", "10k_turnaround",
                                  "half_marathon"])
@pytest.mark.parametrize("hill", list(EXPECTED_ROUTE))
@pytest.mark.parametrize("reverse", [False, True])
def test_each_hill_setting_picks_its_route(demo, pair, hill, reverse):
    G, data = demo
    start, dest = data["pairs"][pair][::-1] if reverse else data["pairs"][pair]
    path = route_for(G, data, start, dest, hill).elevation_aware.path
    assert all(EXPECTED_ROUTE[hill] in str(n) for n in path[1:-1])


@pytest.mark.parametrize("pair", ["campus_loop", "5k_turnaround", "10k_turnaround",
                                  "half_marathon"])
def test_stronger_hill_setting_climbs_less_and_rates_easier(demo, pair):
    G, data = demo
    start, dest = data["pairs"][pair]
    routes = [route_for(G, data, start, dest, h).elevation_aware for h in EXPECTED_ROUTE]
    gains = [r.features.elevation_gain_m for r in routes]
    scores = [r.expert.score for r in routes]
    assert gains == sorted(gains, reverse=True) and len(set(gains)) == 3
    assert scores == sorted(scores, reverse=True) and scores[0] > scores[-1]


def test_ratings_cover_every_category(demo):
    G, data = demo
    categories = {
        route_for(G, data, start, dest, hill).elevation_aware.expert.category
        for start, dest in data["pairs"].values() for hill in EXPECTED_ROUTE
    }
    assert categories == {"Easy", "Moderate", "Hard", "Very Hard"}


def test_app_runs_on_demo_area():
    import io
    out = io.StringIO()
    code = app.main(["--area", "demo", "--start", "demo_campus_gate",
                     "--dest", "demo_10k_turnaround", "--hill", "low"], out=out)
    assert code == 0
    assert "10K Turnaround" in out.getvalue()
