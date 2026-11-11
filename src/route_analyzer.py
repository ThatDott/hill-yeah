"""Turn a route (node path) into the features the expert system reasons over.   [Shared]

RouteFeatures is THE interface between the two halves of the project. Agree on it first:
Member 2 can then build and test the expert system on hand-written RouteFeatures while
Member 1 is still finishing A*.
"""
from dataclasses import dataclass, asdict


@dataclass
class RouteFeatures:
    activity: str               # "running" or "cycling"
    distance_km: float
    elevation_gain_m: float     # sum of positive rises along the route
    max_sustained_grade: float  # steepest average grade over any window of SUSTAIN_WINDOW_M
    steep_share: float          # fraction (0-1) of route length with grade >= STEEP_GRADE

    def as_facts(self) -> dict:
        """Initial working memory for the inference engine."""
        return asdict(self)


# TODO(both): pick and justify these two definitions (cite sources in the report).
SUSTAIN_WINDOW_M = None  # e.g. a few hundred metres; must be longer than DEM noise scale
STEEP_GRADE = None       # e.g. a grade where most recreational runners/cyclists slow markedly


def analyze_route(G, path, activity: str, cost_fn=None) -> RouteFeatures:
    """TODO(both): compute the four features from the edges along `path`.

    Hints: use graph_builder.path_edges(G, path, weight_fn) to get the edge dicts actually
    used; zero-length route (source == target) must not divide by zero.
    """
    raise NotImplementedError("analyze_route: write this yourselves")
