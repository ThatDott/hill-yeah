"""Experiments for the report.                                              [Both - after Nov 18]

Planned tables (each run with config.RANDOM_SEED so the README can reproduce them):
  1. Optimality: A* cost == UCS cost == NetworkX Dijkstra cost, same cost function
  2. Efficiency: nodes expanded and runtime, A* vs UCS (A* with zero heuristic), per w
  3. Route quality: distance, elevation gain, max sustained grade, extra distance %
     vs the shortest-distance baseline
  4. Rating quality: system vs distance-only baseline vs human ratings (confusion matrix,
     agreement)

Each test case should record: id, category (normal/edge/failure), area, start, goal,
activity, w, expected behaviour, observed behaviour, pass/fail.

Tables 1 and 2 are produced by the optimality validation below:

    python -m src.evaluation optimality              # toy + Mintal running
    python -m src.evaluation optimality --no-mintal  # toy only (no osmnx needed)

It writes results/optimality_validation.csv (one row per graph, pair and w) and
results/optimality_summary.json, and exits with status 1 if any cost differs.

Phase 5 (issues #19-#21) runs on the system test cases in src/test_cases.py:

    python -m src.evaluation cases

It writes results/test_cases.csv (#19: expected vs actual, pass/fail),
results/case_algorithms.csv (#20: A* vs UCS vs Dijkstra on each routable case) and
results/route_quality.csv (#21: elevation-aware vs shortest route at every hill
setting), and exits with status 1 if a case fails or a cost differs.
"""
import argparse
import csv
import datetime
import itertools
import json
import math
import statistics
import sys

import networkx as nx

import config
from src import baseline, landmarks
from src.astar import astar, straight_line_heuristic, zero_heuristic
from src.cost_function import make_cost_fn

ALGORITHMS = {
    "astar": lambda G, s, t, c: astar(G, s, t, c, straight_line_heuristic),
    "astar_h0": lambda G, s, t, c: astar(G, s, t, c, zero_heuristic),
    "ucs": baseline.ucs_route,
    "dijkstra": baseline.dijkstra_route,
}

# Costs are sums of the same edge costs in possibly different orders, so they may differ
# by float rounding only.
COST_REL_TOL = 1e-9
COST_ABS_TOL = 1e-6

CSV_FILE = "optimality_validation.csv"
SUMMARY_FILE = "optimality_summary.json"
CASES_FILE = "test_cases.csv"
CASE_ALGORITHMS_FILE = "case_algorithms.csv"
ROUTE_QUALITY_FILE = "route_quality.csv"


def costs_equal(a: float, b: float) -> bool:
    """Equal within float rounding; two unreachable results (inf) are equal."""
    if math.isinf(a) or math.isinf(b):
        return a == b
    return math.isclose(a, b, rel_tol=COST_REL_TOL, abs_tol=COST_ABS_TOL)


def all_pairs(G):
    """Every ordered pair of distinct nodes (for small graphs such as the toy network)."""
    return [(s, t, None) for s, t in itertools.permutations(G.nodes, 2)]


def landmark_pairs(G, area="mintal", activity="running"):
    """Every ordered pair of distinct landmark nodes, as (source, target, label).

    The label is the named pair from landmarks.json (e.g. `hilly_demo`) or None.
    Landmarks that snap to the same node are counted once.
    """
    resolved = landmarks.resolve_landmarks(G, area, activity, warn_on_drift=False)
    nodes = list(dict.fromkeys(item["node_id"] for item in resolved))
    named = {}
    for name in landmarks.load_landmarks().get("pairs", {}):
        named[landmarks.route_pair(name, G, area, activity)] = name
    return [(s, t, named.get((s, t))) for s, t in itertools.permutations(nodes, 2)]


def _timed(search, G, s, t, cost_fn, repeats):
    """Run a search `repeats` times; return its result with the median runtime."""
    runs = [search(G, s, t, cost_fn) for _ in range(max(1, repeats))]
    result = runs[0]
    result.runtime_s = statistics.median(r.runtime_s for r in runs)
    return result


def compare_pair(G, source, target, w, repeats=5, graph="", penalty="", label=None) -> dict:
    """Run every algorithm on one pair at hill weight w and return one result row."""
    cost_fn = make_cost_fn(w)
    results = {name: _timed(fn, G, source, target, cost_fn, repeats) for name, fn in ALGORITHMS.items()}
    oracle = results["dijkstra"].cost
    row = {
        "graph": graph,
        "penalty": penalty,
        "w": w,
        "source": source,
        "target": target,
        "label": label or "",
        "reachable": not math.isinf(oracle),
    }
    for name, res in results.items():
        row[f"cost_{name}"] = res.cost
        row[f"expanded_{name}"] = res.expanded
        row[f"runtime_s_{name}"] = res.runtime_s
    finite = [r.cost for r in results.values() if not math.isinf(r.cost)]
    row["max_abs_cost_diff"] = (
        max(finite) - min(finite) if len(finite) == len(results) else (0.0 if not finite else math.inf)
    )
    row["costs_equal"] = all(costs_equal(r.cost, oracle) for r in results.values())
    row["paths_equal"] = len({tuple(r.path) if r.path else None for r in results.values()}) == 1
    ucs_exp = results["astar_h0"].expanded
    row["astar_expansion_reduction_pct"] = (
        100.0 * (ucs_exp - results["astar"].expanded) / ucs_exp if ucs_exp else 0.0
    )
    return row


def run_optimality_validation(graphs, weights=None, repeats=5) -> list:
    """graphs: {name: (G, pairs)} with pairs from all_pairs() or landmark_pairs()."""
    weights = config.HILL_WEIGHTS if weights is None else weights
    rows = []
    for graph_name, (G, pairs) in graphs.items():
        for penalty, w in weights.items():
            for s, t, label in pairs:
                rows.append(compare_pair(G, s, t, w, repeats, graph_name, penalty, label))
    return rows


def summarize(rows, graph_info=None) -> dict:
    """Per graph x penalty: pairs tested, discrepancies, expansions and runtimes."""
    groups = {}
    for row in rows:
        groups.setdefault((row["graph"], row["penalty"]), []).append(row)
    table = []
    for (graph, penalty), group in groups.items():
        reachable = [r for r in group if r["reachable"]]
        entry = {
            "graph": graph,
            "penalty": penalty,
            "w": group[0]["w"],
            "pairs": len(group),
            "reachable_pairs": len(reachable),
            "costs_equal": sum(r["costs_equal"] for r in group),
            "paths_equal": sum(r["paths_equal"] for r in group),
            "max_abs_cost_diff": max(
                (r["max_abs_cost_diff"] for r in reachable), default=0.0
            ),
            "discrepancies": [
                {k: r[k] for k in ("source", "target", "label")}
                | {f"cost_{n}": r[f"cost_{n}"] for n in ALGORITHMS}
                for r in group
                if not r["costs_equal"]
            ],
        }
        for name in ALGORITHMS:
            exp = [r[f"expanded_{name}"] for r in reachable]
            rt = [r[f"runtime_s_{name}"] for r in reachable]
            entry[f"mean_expanded_{name}"] = statistics.mean(exp) if exp else 0.0
            entry[f"median_runtime_ms_{name}"] = 1000 * statistics.median(rt) if rt else 0.0
        reductions = [r["astar_expansion_reduction_pct"] for r in reachable]
        entry["mean_astar_expansion_reduction_pct"] = (
            statistics.mean(reductions) if reductions else 0.0
        )
        table.append(entry)
    return {
        "generated_on": datetime.date.today().isoformat(),
        "random_seed": config.RANDOM_SEED,
        "networkx_version": nx.__version__,
        "hill_weights": config.HILL_WEIGHTS,
        "cost_tolerance": {"rel": COST_REL_TOL, "abs": COST_ABS_TOL},
        "graphs": graph_info or {},
        "total_rows": len(rows),
        "total_discrepancies": sum(not r["costs_equal"] for r in rows),
        "results": table,
    }


def _json_safe(value):
    if isinstance(value, float) and math.isinf(value):
        return "inf"
    if isinstance(value, dict):
        return {k: _json_safe(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_json_safe(v) for v in value]
    return value


def save_results(rows, summary, out_dir=None):
    """Write the per-row CSV and the summary JSON; return their paths."""
    out_dir = config.RESULTS_DIR if out_dir is None else out_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path, json_path = out_dir / CSV_FILE, out_dir / SUMMARY_FILE
    write_csv(rows, csv_path)
    with open(json_path, "w") as f:
        json.dump(_json_safe(summary), f, indent=2)
        f.write("\n")
    return csv_path, json_path


def load_graphs(include_mintal=True):
    """The validation graphs: the toy network (all pairs) and Mintal (landmark pairs)."""
    from src import data_loader
    from src.preprocessing import prepare_graph

    toy, _ = prepare_graph(data_loader.load_toy_graph())
    graphs = {"toy": (toy, all_pairs(toy))}
    if include_mintal:
        for activity in config.NETWORK_TYPE:
            G = data_loader.load_processed("mintal", activity)
            graphs[f"mintal_{activity}"] = (G, landmark_pairs(G, "mintal", activity))
    return graphs


def print_summary(summary):
    print(f"{'graph':<16} {'penalty':<14} {'pairs':>5} {'equal':>5} "
          f"{'A* exp':>8} {'A*h0 exp':>8} {'UCS exp':>8} {'Dij exp':>8} {'reduc%':>6} "
          f"{'A* ms':>7} {'UCS ms':>7} {'Dij ms':>7}")
    for e in summary["results"]:
        print(f"{e['graph']:<16} {e['penalty']:<14} {e['pairs']:>5} {e['costs_equal']:>5} "
              f"{e['mean_expanded_astar']:>8.1f} {e['mean_expanded_astar_h0']:>8.1f} "
              f"{e['mean_expanded_ucs']:>8.1f} {e['mean_expanded_dijkstra']:>8.1f} "
              f"{e['mean_astar_expansion_reduction_pct']:>6.1f} "
              f"{e['median_runtime_ms_astar']:>7.3f} {e['median_runtime_ms_ucs']:>7.3f} "
              f"{e['median_runtime_ms_dijkstra']:>7.3f}")
    print(f"\nRows: {summary['total_rows']}  discrepancies: {summary['total_discrepancies']}")


def write_csv(rows, path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    return path


def route_quality_row(case, result):
    """#21: one elevation-aware route against the shortest-distance route."""
    a, s = result.elevation_aware, result.shortest_distance
    fa, fs = a.features, s.features
    extra = 0.0 if fs.distance_km == 0 else 100 * (fa.distance_km - fs.distance_km) / fs.distance_km
    return {
        "case": case.id, "route": f"{case.start} -> {case.dest}",
        "hill": result.request.hill_setting, "w": result.w,
        "same_path": a.path == s.path,
        "shortest_km": round(fs.distance_km, 4), "aware_km": round(fa.distance_km, 4),
        "extra_distance_pct": round(extra, 2),
        "shortest_gain_m": round(fs.elevation_gain_m, 1), "aware_gain_m": round(fa.elevation_gain_m, 1),
        "gain_saved_m": round(fs.elevation_gain_m - fa.elevation_gain_m, 1),
        "shortest_max_grade": round(fs.max_sustained_grade, 4),
        "aware_max_grade": round(fa.max_sustained_grade, 4),
        "shortest_rating": f"{s.expert.score} {s.expert.category}",
        "aware_rating": f"{a.expert.score} {a.expert.category}",
    }


def run_cases(G, data, repeats=5):
    """Run every system test case; return (#19 rows, #20 rows, #21 rows)."""
    from src.route_service import RouteRequest, run_route_service
    from src.test_cases import CASES, case_row, run_case

    case_rows, algorithm_rows, quality_rows, seen = [], [], [], set()
    for case in CASES:
        used, outcome = run_case(G, data, case)
        case_rows.append(case_row(case, outcome))
        if not outcome.ok or outcome.result.start_node == outcome.result.goal_node:
            continue
        r = outcome.result
        algorithm_rows.append(compare_pair(used, r.start_node, r.goal_node, r.w, repeats,
                                           "mintal_running", case.hill, case.id))
        # #21 covers each unaltered route once, at all three hill settings.
        if case.setup is None and (case.start, case.dest) not in seen:
            seen.add((case.start, case.dest))
            for setting in config.HILL_WEIGHTS:
                result = run_route_service(G, RouteRequest(case.start, case.dest, setting), data)
                quality_rows.append(route_quality_row(case, result))
    return case_rows, algorithm_rows, quality_rows


def print_cases(case_rows, algorithm_rows, quality_rows):
    print(f"{'id':<4}{'result':<7}{'title':<48}actual")
    for r in case_rows:
        print(f"{r['id']:<4}{'PASS' if r['passed'] else 'FAIL':<7}{r['title']:<48}{r['actual']}")
    print(f"\n{'case':<5}{'w':>4}{'cost':>11}{'equal':>7}{'A* exp':>8}{'UCS exp':>9}"
          f"{'Dij exp':>9}{'reduc%':>8}{'A* ms':>8}{'UCS ms':>8}{'Dij ms':>8}")
    for r in algorithm_rows:
        print(f"{r['label']:<5}{r['w']:>4g}{r['cost_astar']:>11.1f}{str(r['costs_equal']):>7}"
              f"{r['expanded_astar']:>8}{r['expanded_ucs']:>9}{r['expanded_dijkstra']:>9}"
              f"{r['astar_expansion_reduction_pct']:>8.1f}{1000 * r['runtime_s_astar']:>8.2f}"
              f"{1000 * r['runtime_s_ucs']:>8.2f}{1000 * r['runtime_s_dijkstra']:>8.2f}")
    print(f"\n{'route':<48}{'hill':<14}{'km':>13}{'extra%':>8}{'climb m':>12}{'max grade':>15}  rating")
    for r in quality_rows:
        print(f"{r['route']:<48}{r['hill']:<14}{r['shortest_km']:>6.2f}>{r['aware_km']:<6.2f}"
              f"{r['extra_distance_pct']:>8.2f}{r['shortest_gain_m']:>6.0f}>{r['aware_gain_m']:<5.0f}"
              f"{r['shortest_max_grade']:>8.1%}>{r['aware_max_grade']:<6.1%}  "
              f"{r['shortest_rating']} > {r['aware_rating']}")


def main_cases(repeats):
    from src import data_loader

    G = data_loader.load_processed("mintal", "running")
    case_rows, algorithm_rows, quality_rows = run_cases(G, landmarks.load_landmarks(), repeats)
    paths = [write_csv(rows, config.RESULTS_DIR / name) for rows, name in (
        (case_rows, CASES_FILE), (algorithm_rows, CASE_ALGORITHMS_FILE),
        (quality_rows, ROUTE_QUALITY_FILE))]
    print_cases(case_rows, algorithm_rows, quality_rows)
    print("\nSaved " + ", ".join(str(p) for p in paths))
    failed = [r["id"] for r in case_rows if not r["passed"]]
    unequal = [r["label"] for r in algorithm_rows if not r["costs_equal"]]
    if failed or unequal:
        print(f"Failed cases: {failed}  cost discrepancies: {unequal}")
    return 1 if failed or unequal else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    opt = sub.add_parser("optimality", help="validate A* against UCS and Dijkstra")
    opt.add_argument("--repeats", type=int, default=5, help="timing repeats (median kept)")
    opt.add_argument("--no-mintal", action="store_true", help="toy network only")
    cases = sub.add_parser("cases", help="Phase 5 system test cases and route comparisons")
    cases.add_argument("--repeats", type=int, default=5, help="timing repeats (median kept)")
    args = parser.parse_args(argv)
    if args.command == "cases":
        return main_cases(args.repeats)

    graphs = load_graphs(include_mintal=not args.no_mintal)
    info = {name: {"nodes": G.number_of_nodes(), "edges": G.number_of_edges(), "pairs": len(p)}
            for name, (G, p) in graphs.items()}
    rows = run_optimality_validation(graphs, repeats=args.repeats)
    summary = summarize(rows, info)
    csv_path, json_path = save_results(rows, summary)
    print_summary(summary)
    print(f"Saved {csv_path} and {json_path}")
    return 1 if summary["total_discrepancies"] else 0


if __name__ == "__main__":
    sys.exit(main())
