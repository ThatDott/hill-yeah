"""System test cases (issue #19): normal, edge and failure cases on the real Mintal map.

    python -m src.evaluation cases     # runs them and writes results/test_cases.csv

Each case is one route request with a written expectation and a check that decides
pass or fail. tests/test_system_cases.py runs the same checks, and the #20/#21
comparisons in src/evaluation.py reuse the routes.
"""
import math
from dataclasses import dataclass, field
from typing import Callable, Optional

from src import landmarks
from src.preprocessing import prepare_graph
from src.route_service import RouteRequest, run_route_service

CATEGORY_RANK = {"Easy": 0, "Moderate": 1, "Hard": 2, "Very Hard": 3}


@dataclass
class Outcome:
    """What one case produced: a RouteResult, or the error it raised."""
    result: object = None
    error: Optional[Exception] = None
    notes: dict = field(default_factory=dict)

    @property
    def ok(self):
        return self.error is None

    @property
    def aware(self):
        return self.result.elevation_aware

    @property
    def shortest(self):
        return self.result.shortest_distance

    @property
    def extra_distance_pct(self):
        """(elevation-aware - shortest) / shortest x 100, the #21 formula."""
        short = self.shortest.features.distance_km
        return 0.0 if short == 0 else 100 * (self.aware.features.distance_km - short) / short

    def raised(self, name, text=""):
        return type(self.error).__name__ == name and text in str(self.error)


@dataclass(frozen=True)
class Case:
    id: str
    kind: str                     # "normal", "edge" or "failure"
    title: str
    start: str
    dest: str
    hill: str
    expected: str
    check: Callable[[Outcome], bool]
    setup: Optional[Callable] = None   # (G, data) -> (G, data, notes) for altered inputs


# ---- setups that alter the inputs ------------------------------------------------

def drop_one_elevation(G, data):
    """Delete the elevation of a node in the middle of the hilly_demo route, then rerun
    the preprocessing step that fills missing elevations from neighbours."""
    route = run_route_service(G, RouteRequest("dunkin_donuts", "sports_complex", "high"), data)
    node = route.elevation_aware.path[len(route.elevation_aware.path) // 2]
    H = G.copy()
    H.nodes[node]["elevation"] = math.nan
    H, report = prepare_graph(H)
    return H, data, {"node": node, "filled_elevations": report["filled_elevations"]}


def cut_off_destination(G, data):
    """Remove every road into the Sports Complex node, so nothing can reach it."""
    goal = landmarks.route_pair("hilly_demo", G, "mintal", "running")[1]
    H = G.copy()
    H.remove_edges_from(list(H.in_edges(goal, keys=True)))
    return H, data, {"removed_into": goal}


# ---- the cases -------------------------------------------------------------------

def _rank(rated):
    return CATEGORY_RANK[rated.expert.category]


CASES = [
    Case("N1", "normal", "Flat route", "minute_burger", "upub", "distance_only",
         "Easy; under 10 m of climb and a max sustained grade under 2%",
         lambda o: o.ok and o.aware.expert.category == "Easy"
         and o.aware.features.elevation_gain_m < 10 and o.aware.features.max_sustained_grade < 0.02),
    Case("N2", "normal", "Hilly route", "dunkin_donuts", "sports_complex", "distance_only",
         "Moderate; the hill rules rate it above the distance-only baseline",
         lambda o: o.ok and o.aware.expert.category == "Moderate"
         and o.aware.expert.score > o.aware.baseline.score),
    Case("N3", "normal", "Long climb from the coast", "coastal_road_bago_aplaya", "lipadas_river",
         "distance_only", "Very Hard; the baseline (distance only) says Hard",
         lambda o: o.ok and o.aware.expert.category == "Very Hard"
         and o.aware.baseline.category == "Hard"),
    Case("N4", "normal", "Same route reversed (downhill)", "lipadas_river", "coastal_road_bago_aplaya",
         "distance_only", "Below Very Hard: the same distance, but under 100 m of climb",
         lambda o: o.ok and _rank(o.aware) < CATEGORY_RANK["Very Hard"]
         and o.aware.features.elevation_gain_m < 100),
    Case("N5", "normal", "Hill setting distance_only", "hill_avoid_start", "rehab_center",
         "distance_only", "Same path as the shortest-distance route",
         lambda o: o.ok and o.aware.path == o.shortest.path),
    Case("N6", "normal", "Hill setting low", "hill_avoid_start", "rehab_center", "low",
         "No more climb than the shortest-distance route",
         lambda o: o.ok and o.aware.features.elevation_gain_m <= o.shortest.features.elevation_gain_m),
    Case("N7", "normal", "Hill setting high (elevation-aware vs shortest)", "hill_avoid_start",
         "rehab_center", "high",
         "A different path with less climb, at most 5% extra distance, and a lower rating",
         lambda o: o.ok and o.aware.path != o.shortest.path
         and o.aware.features.elevation_gain_m < o.shortest.features.elevation_gain_m
         and o.extra_distance_pct <= 5 and o.aware.expert.score < o.shortest.expert.score),
    Case("N8", "normal", "Same distance as N2, almost no climb", "lipadas_river", "ebl_dormitory",
         "distance_only",
         "Within 0.1 km of N2's 4.93 km; same baseline as N2 (1.9) but Easy instead of Moderate",
         lambda o: o.ok and abs(o.aware.features.distance_km - 4.93) < 0.1
         and o.aware.baseline.score == 1.9 and o.aware.expert.category == "Easy"),
    Case("E1", "edge", "Start equals destination", "oblation", "oblation", "high",
         "A one-node route of 0 km rated Easy (the CLI rejects this input before routing)",
         lambda o: o.ok and len(o.aware.path) == 1 and o.aware.features.distance_km == 0
         and o.aware.expert.category == "Easy"),
    Case("E2", "edge", "Very short route", "csm", "carim", "high",
         "Under 0.3 km and Easy",
         lambda o: o.ok and o.aware.features.distance_km < 0.3 and o.aware.expert.category == "Easy"),
    Case("E3", "edge", "Missing elevation value", "dunkin_donuts", "sports_complex", "high",
         "The missing value is filled from neighbours and the route is still rated Moderate",
         lambda o: o.ok and o.notes.get("filled_elevations") == 1
         and o.aware.expert.category == "Moderate",
         setup=drop_one_elevation),
    Case("E4", "edge", "High hill setting on a flat route", "minute_burger", "upub", "high",
         "No detour: the same path as the shortest-distance route, rated Easy",
         lambda o: o.ok and o.aware.path == o.shortest.path and o.aware.expert.category == "Easy"),
    Case("F1", "failure", "Unreachable destination", "dunkin_donuts", "sports_complex", "high",
         "NoRouteError (roads into the destination removed)",
         lambda o: o.raised("NoRouteError"),
         setup=cut_off_destination),
    Case("F2", "failure", "Unknown landmark", "dunkin_donuts", "city_hall", "high",
         "InvalidRequestError naming the unknown landmark",
         lambda o: o.raised("InvalidRequestError", "unknown landmark 'city_hall'")),
    Case("F3", "failure", "Unknown hill setting", "dunkin_donuts", "sports_complex", "extreme",
         "InvalidRequestError listing the valid settings",
         lambda o: o.raised("InvalidRequestError", "unknown hill setting 'extreme'")),
]


def run_case(G, data, case):
    """Run one case on (a possibly altered copy of) the graph; return (graph used, Outcome)."""
    notes = {}
    if case.setup:
        G, data, notes = case.setup(G, data)
    try:
        result = run_route_service(G, RouteRequest(case.start, case.dest, case.hill), data)
        return G, Outcome(result=result, notes=notes)
    except Exception as exc:  # failure cases expect specific errors; check() decides
        return G, Outcome(error=exc, notes=notes)


def case_row(case, outcome):
    """One results-table row: inputs, expectation, what happened, pass/fail."""
    row = {"id": case.id, "kind": case.kind, "title": case.title, "start": case.start,
           "dest": case.dest, "hill": case.hill, "expected": case.expected}
    if outcome.ok:
        a, s = outcome.aware, outcome.shortest
        row.update({
            "actual": (f"{a.features.distance_km:.2f} km, {a.features.elevation_gain_m:.0f} m climb, "
                       f"max grade {a.features.max_sustained_grade:.1%}, expert {a.expert.score} "
                       f"{a.expert.category}, baseline {a.baseline.score} {a.baseline.category}"),
            "shortest": (f"{s.features.distance_km:.2f} km, {s.features.elevation_gain_m:.0f} m, "
                         f"{s.expert.score} {s.expert.category}"),
            "extra_distance_pct": round(outcome.extra_distance_pct, 2),
        })
    else:
        row.update({"actual": f"{type(outcome.error).__name__}: {outcome.error}",
                    "shortest": "", "extra_distance_pct": ""})
    row["notes"] = "; ".join(f"{k}={v}" for k, v in outcome.notes.items())
    row["passed"] = bool(case.check(outcome))
    return row
