"""Nov 18 progress checkpoint: baseline running + core technique on a small case.

    python checkpoint_demo.py              # toy network (no internet needed)
    python checkpoint_demo.py mintal       # processed Mintal graph, if you have built it

Shows: preprocessing report, distance-only baseline route, then for several hill weights w
the A* route vs the library Dijkstra oracle (same cost function) and A* vs UCS expansions.
"""
import sys
import time

from src import data_loader
from src.preprocessing import prepare_graph
from src.baseline import shortest_distance_route, dijkstra_route
from src.graph_builder import path_length_m, path_edges
from src.landmarks import route_pair

W_VALUES = [0, 2, 5, 10]


def climb_m(G, path):
    return sum(max(0.0, e["rise"]) for e in path_edges(G, path, lambda e: e["length"]))


def main():
    area = sys.argv[1] if len(sys.argv) > 1 else "toy"
    if area == "toy":
        G, report = prepare_graph(data_loader.load_toy_graph())
        start, goal = "S", "G"
    else:
        G = data_loader.load_processed(area, "running")
        report = "(preprocessed when built)"
        start, goal = route_pair("hilly_demo", G, area, "running")
    print(f"Graph: {area}  nodes={G.number_of_nodes()} edges={G.number_of_edges()}")
    print("Preprocessing:", report)

    base = shortest_distance_route(G, start, goal)
    path, length = base.path, base.cost
    print(f"\n[Baseline] shortest distance {start}->{goal}: {length:.0f} m, "
          f"climb {climb_m(G, path):.0f} m, path={path if len(path) < 15 else str(len(path)) + ' nodes'}")

    try:
        from src.cost_function import make_cost_fn
        from src.astar import astar, zero_heuristic, straight_line_heuristic
        astar(G, start, goal, make_cost_fn(1.0), straight_line_heuristic)
    except NotImplementedError as e:
        print(f"\n[A*] not implemented yet: {e}")
        return

    print(f"\n{'w':>4} {'A* cost':>9} {'Dijkstra':>9} {'match':>5} {'A* exp':>6} {'UCS exp':>7} "
          f"{'length m':>8} {'climb m':>7}")
    for w in W_VALUES:
        cost_fn = make_cost_fn(w)
        t = time.perf_counter()
        a = astar(G, start, goal, cost_fn, straight_line_heuristic)
        a.runtime_s = time.perf_counter() - t
        u = astar(G, start, goal, cost_fn, zero_heuristic)
        oracle = dijkstra_route(G, start, goal, cost_fn).cost
        match = abs(a.cost - oracle) < 1e-6
        print(f"{w:>4} {a.cost:>9.1f} {oracle:>9.1f} {str(match):>5} {a.expanded:>6} {u.expanded:>7} "
              f"{path_length_m(G, a.path):>8.0f} {climb_m(G, a.path):>7.0f}")


if __name__ == "__main__":
    main()
