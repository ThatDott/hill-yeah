"""Human validation of the difficulty ratings (issues #22 and #23).

    python -m src.human_validation materials          # #22: images, form text, answer key
    python -m src.human_validation analyze [CSV]      # #23: agreement + confusion matrices

`materials` rates the 12 routes in ROUTES and writes:
  validation/routes/R01_map.png, R01_profile.png, ...   images for the Google Form
  validation/FORM.md                                    form text, in question order
  results/human_validation/answer_key.csv               system ratings (never shown to raters)
Route ids are shuffled with config.RANDOM_SEED, so their order says nothing about
difficulty. The images show no system rating.

`analyze` reads the Google Forms CSV export (default validation/responses.csv). It takes
every column whose title contains a route id (R01..R12) and compares each rater's answer
with the expert system and the distance-only baseline: exact agreement, within-one-
category agreement, a confusion matrix and over/under-estimation counts. It does this for
every individual rating and for the raters' consensus (median) per route.
"""
import argparse
import csv
import json
import random
import re
import statistics
import sys

import matplotlib

matplotlib.use("Agg")  # files only, no display needed
import matplotlib.pyplot as plt  # noqa: E402

import config  # noqa: E402
from src.route_analyzer import elevation_profile  # noqa: E402

CATEGORIES = ["Easy", "Moderate", "Hard", "Very Hard"]
VALIDATION_DIR = config.ROOT / "validation"
KEY_PATH = config.RESULTS_DIR / "human_validation" / "answer_key.csv"
RESPONSES_PATH = VALIDATION_DIR / "responses.csv"
HILL_SETTING = "distance_only"  # raters see the shortest-distance route
PROFILE_YLIM = (0, 360)         # one elevation scale for every profile, so they compare fairly
ATTRIBUTION = "Road data © OpenStreetMap contributors (ODbL)"
LON_SCALE = 0.9924  # cos(7.07 deg): metres per degree of longitude / per degree of latitude

# (start, destination), chosen to cover all four categories, routes where the expert
# system and the baseline disagree, equal distances with different climbs (Lipadas River ->
# EBL Dormitory vs Dunkin Donuts -> Sports Complex) and one road in both directions.
ROUTES = [
    ("university_library", "basak_intersection"),
    ("aquatics_center", "captain_ball"),
    ("lipadas_river", "ebl_dormitory"),
    ("kenkho_gym", "ebl_dormitory"),
    ("basak_intersection", "sports_complex"),
    ("dunkin_donuts", "sports_complex"),
    ("upmin_entrance", "lipadas_river"),
    ("lipadas_river", "napolcom"),
    ("hill_avoid_start", "rehab_center"),
    ("coastal_road_bago_aplaya", "oblation"),
    ("lipadas_river", "coastal_road_bago_aplaya"),
    ("coastal_road_bago_aplaya", "lipadas_river"),
]


def route_ids():
    """{(start, dest): "R01", ...} in a seeded random order."""
    order = list(ROUTES)
    random.Random(config.RANDOM_SEED).shuffle(order)
    return {pair: f"R{i:02d}" for i, pair in enumerate(order, start=1)}


# ---- #22: materials ----------------------------------------------------------------

def _profile(G, route, edges):
    """Absolute elevation (m) against distance (km) along the route."""
    distances, rises = elevation_profile(edges)
    base = float(G.nodes[route.path[0]]["elevation"])
    return [d / 1000 for d in distances], [base + r for r in rises]


def draw_map(G, route, edges, path):
    """Route over the surrounding road network, with start (green) and finish (red)."""
    from src.map_visualizer import edge_coords, route_coords

    coords = route_coords(G, route.path, edges)
    lats, lons = [c[0] for c in coords], [c[1] for c in coords]
    pad = 0.004  # about 450 m of context around the route
    south, north, west, east = min(lats) - pad, max(lats) + pad, min(lons) - pad, max(lons) + pad

    aspect = (north - south) / ((east - west) * LON_SCALE)  # height / width on the ground
    fig, ax = plt.subplots(figsize=(8, max(3.5, min(8, 8 * aspect))))
    for u, v, edge in G.edges(data=True):
        if all(south <= G.nodes[n]["y"] <= north and west <= G.nodes[n]["x"] <= east for n in (u, v)):
            pts = edge_coords(G, u, v, edge)
            ax.plot([p[1] for p in pts], [p[0] for p in pts], color="#d1d5db", lw=0.8, zorder=1)
    ax.plot(lons, lats, color="#2563eb", lw=3, zorder=2)
    ax.scatter([lons[0]], [lats[0]], s=120, color="#16a34a", edgecolor="white", zorder=3, label="Start")
    ax.scatter([lons[-1]], [lats[-1]], s=120, color="#dc2626", edgecolor="white", zorder=3, label="Finish")
    ax.set_xlim(west, east)
    ax.set_ylim(south, north)
    ax.set_aspect(1 / LON_SCALE)  # keeps east-west distances true to scale
    # 1 km scale bar, bottom right
    km_lon = 1000 / (111_320 * LON_SCALE)
    x1 = east - (east - west) * 0.03
    y = south + (north - south) * 0.04
    ax.plot([x1 - km_lon, x1], [y, y], color="black", lw=3)
    ax.text(x1 - km_lon / 2, y + (north - south) * 0.015, "1 km", ha="center", fontsize=9)
    ax.set_xticks([])
    ax.set_yticks([])
    ax.legend(loc="upper right")
    ax.text(0.01, 0.01, ATTRIBUTION, transform=ax.transAxes, fontsize=7, color="#6b7280")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def draw_profile(G, route, edges, path, title):
    km, elevation = _profile(G, route, edges)
    fig, ax = plt.subplots(figsize=(8, 3))
    ax.fill_between(km, elevation, PROFILE_YLIM[0], color="#93c5fd")
    ax.plot(km, elevation, color="#1d4ed8", lw=1.5)
    ax.set_xlim(0, max(km[-1], 0.1))
    ax.set_ylim(*PROFILE_YLIM)
    ax.set_xlabel("Distance (km)")
    ax.set_ylabel("Elevation (m)")
    ax.set_title(title)
    ax.grid(alpha=0.3)
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def build_materials(G, data):
    """Rate every route, draw its images and write the form text and answer key."""
    from src.map_visualizer import route_edges
    from src.route_service import RouteRequest, run_route_service

    names = {lm["id"]: lm["name"] for lm in data["landmarks"]}
    image_dir = VALIDATION_DIR / "routes"
    image_dir.mkdir(parents=True, exist_ok=True)
    key = []
    for (start, dest), rid in sorted(route_ids().items(), key=lambda item: item[1]):
        result = run_route_service(G, RouteRequest(start, dest, HILL_SETTING), data)
        route = result.shortest_distance
        edges = route_edges(G, result, route)
        f = route.features
        caption = (f"{rid}: {names[start]} to {names[dest]}, "
                   f"{f.distance_km:.1f} km, {f.elevation_gain_m:.0f} m total climb")
        draw_map(G, route, edges, image_dir / f"{rid}_map.png")
        draw_profile(G, route, edges, image_dir / f"{rid}_profile.png", caption)
        key.append({
            "route_id": rid, "start": start, "dest": dest,
            "start_name": names[start], "dest_name": names[dest],
            "distance_km": round(f.distance_km, 2), "elevation_gain_m": round(f.elevation_gain_m, 1),
            "max_sustained_grade": round(f.max_sustained_grade, 4), "steep_share": round(f.steep_share, 4),
            "expert_score": route.expert.score, "expert_category": route.expert.category,
            "baseline_score": route.baseline.score, "baseline_category": route.baseline.category,
            "caption": caption,
        })
    KEY_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(KEY_PATH, "w", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(key[0]))
        writer.writeheader()
        writer.writerows(key)
    write_form(key)
    return key


def write_form(key):
    lines = [
        "# Google Form text: Hill Yeah route difficulty survey",
        "",
        "Generated by `python -m src.human_validation materials`. Create the form in this order.",
        "Images are in `validation/routes/`. Do not add anything from",
        "`results/human_validation/answer_key.csv`: raters must not see the system's ratings.",
        "",
        "## Form title",
        "",
        "Hill Yeah: How hard is this running route?",
        "",
        "## Form description",
        "",
        "We are testing a route planner that rates running routes in Mintal, Davao City. "
        "For each route you will see a map and an elevation profile. Rate how hard the route "
        "would be to run for a typical recreational runner, using the rating guide below. "
        "There are no right answers. Please rate on your own, without discussing with others. "
        "It takes about 10 minutes.",
        "",
        "(Paste the text of `validation/RATING_GUIDE.md` here, or add it as a section.)",
        "",
        "## Section 1: About you",
        "",
        "1. **Name or initials** (short answer, required)",
        "2. **How long have you been running regularly?** (multiple choice: under 1 year, "
        "1-3 years, 3-5 years, over 5 years)",
        "3. **About how many km do you run in a typical week?** (multiple choice: under 10, "
        "10-25, 25-50, over 50)",
        "4. **Longest race or run you have completed** (multiple choice: under 5 km, 5 km, "
        "10 km, half marathon, marathon or longer)",
        "",
        "## Section 2: Rate the routes",
        "",
        "Add one question per route, in this order. Each question: multiple choice, required, "
        "options exactly `Easy`, `Moderate`, `Hard`, `Very Hard`. Keep the route id in the "
        "question title so the analysis can match answers to routes.",
        "",
    ]
    for row in key:
        rid = row["route_id"]
        lines += [
            f"### {rid}",
            "",
            f"- Question title: **{rid}: How hard is this route?**",
            f"- Description: {row['start_name']} to {row['dest_name']}. "
            f"{row['distance_km']:.1f} km, {row['elevation_gain_m']:.0f} m of total climb.",
            f"- Images: `validation/routes/{rid}_map.png`, `validation/routes/{rid}_profile.png`",
            "",
        ]
    lines += [
        "## After the form closes",
        "",
        "In Google Forms: Responses > Download responses (.csv). Save it as",
        "`validation/responses.csv` and run `python -m src.human_validation analyze`.",
        "",
    ]
    (VALIDATION_DIR / "FORM.md").write_text("\n".join(lines))


# ---- #23: agreement analysis -------------------------------------------------------

def load_key(path=KEY_PATH):
    with open(path, newline="") as fh:
        return {row["route_id"]: row for row in csv.DictReader(fh)}


def load_responses(path, route_ids_):
    """[(rater, route_id, category)] from a Google Forms CSV export."""
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    if not rows:
        raise ValueError(f"{path} has no responses")
    columns = {}
    for column in rows[0]:
        match = re.search(r"\bR\d{2}\b", column)
        if match and match.group() in route_ids_:
            columns[column] = match.group()
    if not columns:
        raise ValueError(f"no route-id columns (R01..R12) found in {path}")
    name_column = next((c for c in rows[0] if "name" in c.lower()), None)
    ratings = []
    for i, row in enumerate(rows, start=1):
        rater = (row.get(name_column) or "").strip() if name_column else ""
        for column, rid in columns.items():
            answer = row[column].strip()
            if not answer:
                continue  # skipped question
            if answer not in CATEGORIES:
                raise ValueError(f"rater {i}, {rid}: {answer!r} is not one of {CATEGORIES}")
            ratings.append((rater or f"rater {i}", rid, answer))
    return ratings


def consensus(ratings):
    """[("consensus", route_id, category)]: the median category per route (lower median on ties)."""
    by_route = {}
    for _, rid, answer in ratings:
        by_route.setdefault(rid, []).append(CATEGORIES.index(answer))
    return [("consensus", rid, CATEGORIES[statistics.median_low(v)]) for rid, v in sorted(by_route.items())]


def compare(ratings, key, system):
    """Agreement of one system (expert or baseline) with human ratings."""
    matrix = [[0] * len(CATEGORIES) for _ in CATEGORIES]  # rows: human, columns: system
    exact = within_one = over = under = 0
    for _, rid, human in ratings:
        h, s = CATEGORIES.index(human), CATEGORIES.index(key[rid][f"{system}_category"])
        matrix[h][s] += 1
        exact += h == s
        within_one += abs(h - s) <= 1
        over += s > h
        under += s < h
    n = len(ratings)
    per_category = {
        cat: {"human_count": sum(matrix[i]), "system_over": sum(matrix[i][i + 1:]),
              "system_under": sum(matrix[i][:i])}
        for i, cat in enumerate(CATEGORIES)
    }
    return {
        "n": n,
        "exact_pct": round(100 * exact / n, 1) if n else None,
        "within_one_pct": round(100 * within_one / n, 1) if n else None,
        "overestimates": over, "underestimates": under,
        "confusion_matrix": matrix, "per_human_category": per_category,
    }


def analyze(ratings, key):
    groups = {"all_ratings": ratings, "consensus": consensus(ratings)}
    return {
        "raters": sorted({r for r, _, _ in ratings}),
        "routes_rated": len({rid for _, rid, _ in ratings}),
        "categories": CATEGORIES,
        "matrix_layout": "rows = human category, columns = system category",
        **{group: {system: compare(rows, key, system) for system in ("expert", "baseline")}
           for group, rows in groups.items()},
    }


def plot_matrices(report, path):
    fig, axes = plt.subplots(1, 2, figsize=(10, 4.5))
    for ax, system in zip(axes, ("expert", "baseline")):
        r = report["all_ratings"][system]
        ax.imshow(r["confusion_matrix"], cmap="Blues")
        for i, row in enumerate(r["confusion_matrix"]):
            for j, value in enumerate(row):
                ax.text(j, i, value, ha="center", va="center",
                        color="white" if value > max(map(max, r["confusion_matrix"])) / 2 else "black")
        ax.set_xticks(range(4), CATEGORIES)
        ax.set_yticks(range(4), CATEGORIES)
        ax.set_xlabel(f"{system.title()} rating")
        ax.set_ylabel("Human rating")
        ax.set_title(f"{system.title()}: {r['exact_pct']}% exact, {r['within_one_pct']}% within one")
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def print_report(report):
    print(f"Raters: {', '.join(report['raters'])}  routes rated: {report['routes_rated']}")
    for group in ("all_ratings", "consensus"):
        print(f"\n{group.replace('_', ' ')}:")
        print(f"  {'system':<10}{'n':>4}{'exact %':>9}{'within 1 %':>12}{'over':>6}{'under':>7}")
        for system in ("expert", "baseline"):
            r = report[group][system]
            print(f"  {system:<10}{r['n']:>4}{r['exact_pct']:>9}{r['within_one_pct']:>12}"
                  f"{r['overestimates']:>6}{r['underestimates']:>7}")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("materials", help="#22: route images, form text and answer key")
    an = sub.add_parser("analyze", help="#23: agreement with human ratings")
    an.add_argument("responses", nargs="?", default=RESPONSES_PATH, help="Google Forms CSV export")
    args = parser.parse_args(argv)

    if args.command == "materials":
        from src import data_loader, landmarks

        key = build_materials(data_loader.load_processed("mintal", "running"), landmarks.load_landmarks())
        for row in key:
            print(f"{row['route_id']}  {row['caption']}")
        print(f"\nImages and FORM.md in {VALIDATION_DIR}; answer key in {KEY_PATH}")
        return 0

    key = load_key()
    report = analyze(load_responses(args.responses, set(key)), key)
    out = config.RESULTS_DIR / "human_validation"
    (out / "agreement.json").write_text(json.dumps(report, indent=2) + "\n")
    plot_matrices(report, out / "confusion_matrices.png")
    print_report(report)
    print(f"\nSaved {out / 'agreement.json'} and {out / 'confusion_matrices.png'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
