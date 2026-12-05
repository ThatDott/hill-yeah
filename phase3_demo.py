"""Phase 3 progress demo: the expert system rating routes and explaining why.

    python phase3_demo.py              # toy network (no internet needed)
    python phase3_demo.py mintal       # processed Mintal graph, if you have built it

Shows:
  1. A* routes at each hill setting, rated by the expert system next to the
     distance-only baseline, with the full explanation for one route
  2. Forward chaining cycle by cycle: chained rules fire only after their premises
  3. Illustrative routes covering every category (Mintal itself is mostly flat),
     including a flat and a hilly half marathon
  4. Every rule with the points it adds, the distance base scale and the group caps
"""
import sys

import config
from src import data_loader
from src.astar import astar, straight_line_heuristic
from src.baseline_rating import distance_only_rating
from src.cost_function import make_cost_fn
from src.difficulty_scorer import rate
from src.inference_engine import forward_chain
from src.knowledge_base import DISTANCE_SCALE, GROUP_CAPS, rules_for
from src.landmarks import route_pair
from src.preprocessing import prepare_graph
from src.route_analyzer import RouteFeatures, analyze_route

# Hand-made feature sets that reach the categories a flat study area cannot.
ILLUSTRATIVE_ROUTES = [
    ("Flat 1 km loop", RouteFeatures("running", 1.0, 9, 0.02, 0.0)),
    ("Rolling 4 km", RouteFeatures("running", 4.0, 40, 0.05, 0.02)),
    ("Long gradual 12 km", RouteFeatures("running", 12.0, 50, 0.03, 0.0)),
    ("Short steep 2 km hill", RouteFeatures("running", 2.0, 120, 0.10, 0.30)),
    ("Mountain 12 km", RouteFeatures("running", 12.0, 200, 0.12, 0.25)),
    # Same long distance, with and without hills: only the hill rules separate them.
    ("Flat half marathon", RouteFeatures("running", 21.1, 0, 0.0, 0.0)),
    ("Hilly half marathon", RouteFeatures("running", 21.1, 600, 0.10, 0.20)),
]


def heading(title):
    print(f"\n=== {title} " + "=" * (70 - len(title)))


def short(result):
    """Compact rating, e.g. '3.0 Hard'."""
    return f"{result.score:.1f} {result.category}"


def load_graph(area):
    """Return (graph, start, goal) for the toy network or a processed study area."""
    if area == "toy":
        G, _ = prepare_graph(data_loader.load_toy_graph())
        return G, "F1", "N"  # a higher hill weight detours around the climb here
    G = data_loader.load_processed(area, "running")
    return (G, *route_pair("hilly_demo", G, area, "running"))


def rate_real_routes(G, start, goal):
    """Part 1: route at each hill setting, then rate with both systems."""
    heading("1. A* routes rated by the expert system")
    print(f"{'setting':<14}{'km':>6}{'gain m':>8}{'max grade':>11}{'steep':>7}"
          f"{'expert':>16}{'baseline':>16}")

    last = None
    for name, w in config.HILL_WEIGHTS.items():
        cost_fn = make_cost_fn(w)
        path = astar(G, start, goal, cost_fn, straight_line_heuristic).path
        f = analyze_route(G, path, "running", cost_fn)
        last = rate(f)
        print(f"{name:<14}{f.distance_km:>6.2f}{f.elevation_gain_m:>8.0f}"
              f"{f.max_sustained_grade:>11.1%}{f.steep_share:>7.0%}"
              f"{short(last):>16}{short(distance_only_rating(f)):>16}")

def show_chaining(features):
    """Part 2: print each inference cycle and the facts it asserted."""
    heading("2. Forward chaining, cycle by cycle")
    trace = []
    forward_chain(features.as_facts(), rules_for("running"), trace)

    for number, fired in enumerate(trace, start=1):
        for rule in fired:
            print(f"cycle {number}: {rule.id:<4} {rule.explanation}")
            print(f"{'':13}asserts {rule.asserts}")
    print(f"cycle {len(trace) + 1}: nothing new fires -> stop")


def rate_illustrative_routes():
    """Part 3: expert system vs baseline across every category."""
    heading("3. Illustrative routes: expert system vs distance-only baseline")
    print(f"{'route':<24}{'expert':>15}{'baseline':>15}   fired rules")
    for name, f in ILLUSTRATIVE_ROUTES:
        result = rate(f)
        print(f"{name:<24}{short(result):>15}{short(distance_only_rating(f)):>15}"
              f"   {', '.join(result.fired_rule_ids) or '-'}")


def list_rules():
    """Part 4: every rule and the points it adds, plus the distance scale and group caps."""
    heading("4. Rules and their points")
    print(f"{'rule':<6}{'points':<9}{'group':<11}condition")
    for rule in rules_for("running"):
        # Distance rules add no points: distance is scored by the distance base below.
        points = f"+{rule.contribution:g}" if rule.contribution else "base"
        print(f"{rule.id:<6}{points:<9}{rule.group:<11}{rule.explanation}")

    scale = ", ".join(f"{km:g} km = {score:g}" for km, score in DISTANCE_SCALE)
    caps = ", ".join(f"{group} {cap:g}" for group, cap in GROUP_CAPS.items())
    print(f"\nDistance base: {scale}")
    print(f"Group caps:    {caps}")


def main():
    area = sys.argv[1] if len(sys.argv) > 1 else "toy"
    G, start, goal = load_graph(area)
    print(f"Graph: {area}  nodes={G.number_of_nodes()} edges={G.number_of_edges()}  "
          f"route {start} -> {goal}")

    rate_real_routes(G, start, goal)
    show_chaining(dict(ILLUSTRATIVE_ROUTES)["Long gradual 12 km"])  # R6 chains in cycle 2
    rate_illustrative_routes()
    list_rules()


if __name__ == "__main__":
    main()
