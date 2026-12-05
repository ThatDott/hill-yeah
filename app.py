"""Hill Yeah command-line app: pick two landmarks and a hill setting, get a rated route.

    python app.py                         # interactive, toy network (no internet needed)
    python app.py --area demo --start demo_campus_gate --dest demo_5k_turnaround \\
                  --hill low              # mock demo network: each hill setting differs
    python app.py --area mintal           # interactive, processed Mintal graph
    python app.py --area mintal --start mintal_public_market \\
                  --dest mintal_national_high_school --hill high
    python app.py --map --open            # also save an HTML map and serve it on localhost

Any choice not given as a flag is asked for interactively. Exit codes: 0 success,
1 no route, missing dataset or map not saved, 2 invalid input.
"""
import argparse
import sys

import config
from src import data_loader, landmarks
from src.preprocessing import prepare_graph
from src.route_service import NoRouteError, RouteRequest, RouteServiceError, run_route_service

AREAS = ("toy", "demo", "mintal")
PATH_PREVIEW = 4  # nodes shown at each end of a long path


class DatasetMissing(Exception):
    """The requested dataset has not been built locally."""


class Cancelled(Exception):
    """The user ended input (Ctrl-C / Ctrl-D) at a prompt."""


def load_dataset(area):
    """Return (graph, landmark data, landmarks of this area)."""
    if area == "toy":
        G, _ = prepare_graph(data_loader.load_toy_graph())
        data = landmarks.toy_landmarks(G)
    elif area == "demo":
        # Mock network with its own landmarks, built by src/demo_network.py.
        G, _ = prepare_graph(data_loader.load_toy_graph(config.DEMO_GRAPH))
        data = landmarks.load_landmarks(config.DEMO_GRAPH)
    else:
        try:
            G = data_loader.load_processed(area, "running")
        except FileNotFoundError as exc:
            raise DatasetMissing(
                f"The processed {area} graph is not built yet ({exc}).\n"
                f"Build it with: python -m src.data_loader {area} running"
            ) from None
        data = landmarks.load_landmarks()
    return G, data, landmarks.landmarks_for(area, data)


def _ask(prompt, input_fn):
    try:
        return input_fn(prompt).strip()
    except (EOFError, KeyboardInterrupt):
        raise Cancelled from None


def choose_landmark(label, options, input_fn, out, exclude=None):
    """Numbered landmark menu; accepts a number or an id, re-prompts on bad input."""
    print(f"\n{label}:", file=out)
    for i, lm in enumerate(options, start=1):
        print(f"  {i:>2}. {lm['name']}  [{lm['id']}]", file=out)
    by_id = {lm["id"]: lm for lm in options}
    while True:
        answer = _ask(f"{label} (1-{len(options)} or id): ", input_fn)
        if answer.isdigit() and 1 <= int(answer) <= len(options):
            choice = options[int(answer) - 1]
        elif answer in by_id:
            choice = by_id[answer]
        else:
            print(f"  Invalid choice {answer!r}. Enter a number from 1 to {len(options)} "
                  f"or a landmark id.", file=out)
            continue
        if exclude is not None and choice["id"] == exclude:
            print("  The destination must differ from the start. Pick another landmark.",
                  file=out)
            continue
        return choice["id"]


def choose_hill(input_fn, out):
    """Menu of the three fixed hill-penalty settings."""
    names = list(config.HILL_WEIGHTS)
    print("\nHill penalty setting:", file=out)
    for i, name in enumerate(names, start=1):
        print(f"  {i}. {name:<14} (w = {config.HILL_WEIGHTS[name]:g})", file=out)
    while True:
        answer = _ask(f"Hill setting (1-{len(names)} or name): ", input_fn)
        if answer.isdigit() and 1 <= int(answer) <= len(names):
            return names[int(answer) - 1]
        if answer in names:
            return answer
        print(f"  Invalid choice {answer!r}. Enter 1-{len(names)} or one of: "
              f"{', '.join(names)}.", file=out)


def validate_flags(args, options):
    """Return an error message for invalid --start/--dest values, or None."""
    ids = [lm["id"] for lm in options]
    for flag, value in (("--start", args.start), ("--dest", args.dest)):
        if value is not None and value not in ids:
            return f"Invalid {flag} {value!r}. Valid landmark ids:\n  " + "\n  ".join(ids)
    if args.start is not None and args.start == args.dest:
        return "--start and --dest must be different landmarks."
    return None


def format_path(path, full):
    if full or len(path) <= 2 * PATH_PREVIEW + 1:
        return " -> ".join(map(str, path))
    head = " -> ".join(map(str, path[:PATH_PREVIEW]))
    tail = " -> ".join(map(str, path[-PATH_PREVIEW:]))
    return f"{head} -> ... {len(path) - 2 * PATH_PREVIEW} more ... -> {tail}"


def render(result, names, full_path, out):
    route = result.elevation_aware
    f = route.features
    req = result.request
    p = lambda *a: print(*a, file=out)  # noqa: E731

    p(f"\n=== Route: {names[req.start]} -> {names[req.destination]} ===")
    p(f"Hill setting: {req.hill_setting} (w = {result.w:g})")
    p(f"Nodes: {len(route.path)}")
    p(f"Path:  {format_path(route.path, full_path)}")

    p("\nRoute features")
    p(f"  Total distance:        {f.distance_km:.2f} km")
    p(f"  Elevation gain:        {f.elevation_gain_m:.0f} m")
    p(f"  Max sustained grade:   {f.max_sustained_grade:.1%}")
    p(f"  Steep-segment share:   {f.steep_share:.0%}")

    p("\nExpert-system difficulty")
    p(f"  Score:    {route.expert.score:.1f}")
    p(f"  Category: {route.expert.category}")
    p(f"  Rules fired: {', '.join(route.expert.fired_rule_ids) or 'none'}")
    p("  Explanation:")
    for line in route.expert.explanation.splitlines():
        p(f"    {line}")

    p("\nDistance-only baseline")
    p(f"  Score:    {route.baseline.score:.1f}")
    p(f"  Category: {route.baseline.category}")
    if route.baseline.category != route.expert.category:
        p(f"  Note: the baseline says {route.baseline.category}, but the expert system "
          f"rates it {route.expert.category} once climbing is considered.")

    s = result.shortest_distance
    p(f"\nFor comparison, the shortest-distance route: {s.features.distance_km:.2f} km, "
      f"{s.features.elevation_gain_m:.0f} m gain, rated {s.expert.category} "
      f"({s.expert.score:.1f}).")


def build_parser():
    parser = argparse.ArgumentParser(description="Elevation-aware route planner with "
                                                 "difficulty rating.")
    parser.add_argument("--area", choices=AREAS, default="toy", help="dataset (default: toy)")
    parser.add_argument("--start", help="start landmark id")
    parser.add_argument("--dest", help="destination landmark id")
    parser.add_argument("--hill", choices=list(config.HILL_WEIGHTS), help="hill penalty setting")
    parser.add_argument("--full-path", action="store_true", help="print every node of the path")
    parser.add_argument("--map", nargs="?", const="", metavar="PATH",
                        help="save an interactive HTML map (default: "
                             "outputs/maps/<start>_to_<dest>_<hill>.html)")
    parser.add_argument("--open", action="store_true",
                        help="serve the saved map on localhost and open it in a browser "
                             "(implies --map; Ctrl-C to stop)")
    return parser


def write_map(G, result, names, path_arg, open_browser, out):
    """Save the route map; return the exit code (0 saved, 1 could not save)."""
    from src import map_visualizer  # folium is only imported when a map is requested

    path = map_visualizer.default_map_path(result) if not path_arg else path_arg
    try:
        saved = map_visualizer.save_map(map_visualizer.build_map(G, result, names), path)
    except OSError as exc:
        print(f"\nCould not save the map to {path}: {exc}", file=out)
        return 1
    print(f"\nMap saved to {saved}", file=out)
    if open_browser:
        # Served over http, not file://, so OSM tiles get the Referer their policy requires.
        try:
            map_visualizer.serve_map(saved, out=out)
        except OSError as exc:
            print(f"Could not start the map server: {exc}", file=out)
            return 1
    else:
        print(f"View it with: python -m src.map_visualizer serve {saved}", file=out)
    return 0


def main(argv=None, input_fn=input, out=sys.stdout):
    args = build_parser().parse_args(argv)
    try:
        G, data, options = load_dataset(args.area)
    except DatasetMissing as exc:
        print(exc, file=out)
        return 1

    error = validate_flags(args, options)
    if error:
        print(error, file=out)
        return 2

    print(f"Hill Yeah - {args.area} network ({G.number_of_nodes()} nodes)", file=out)
    try:
        start = args.start or choose_landmark("Start", options, input_fn, out)
        dest = args.dest or choose_landmark("Destination", options, input_fn, out,
                                            exclude=start)
        hill = args.hill or choose_hill(input_fn, out)
    except Cancelled:
        print("\nCancelled.", file=out)
        return 1

    names = {lm["id"]: lm["name"] for lm in options}
    try:
        result = run_route_service(G, RouteRequest(start, dest, hill), data)
    except NoRouteError:
        print(f"\nNo route between {names[start]} and {names[dest]} on this network.",
              file=out)
        return 1
    except RouteServiceError as exc:
        print(f"\nCannot plan this route: {exc}", file=out)
        return 2

    render(result, names, args.full_path, out)
    if args.map is not None or args.open:
        return write_map(G, result, names, args.map, args.open, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
