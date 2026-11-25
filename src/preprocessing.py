"""Clean elevations and compute per-edge distance, rise, and grade.

After prepare_graph(G), every directed edge u->v has:
    distance_m = horizontal edge length (metres)
    rise       = elevation[v] - elevation[u]   (metres, negative = downhill)
    grade_raw  = rise / distance_m
    grade      = grade_raw clipped to +/- config.GRADE_CLIP
and every remaining node has a finite numeric 'elevation', 'elevation_filled', and
'elevation_source'.
"""
import math

import config
from src.geo import node_distance_m


def _finite_float(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def find_missing_elevations(G):
    """Return nodes whose elevation is missing or not a finite number."""
    return [n for n, data in G.nodes(data=True) if _finite_float(data.get("elevation")) is None]


def fill_missing_elevations(G, max_passes: int = 5):
    """Fill missing elevations with the mean of already-valid neighbours."""
    missing = set(find_missing_elevations(G))
    for n, data in G.nodes(data=True):
        filled = n in missing
        data["elevation_filled"] = filled
        data["elevation_source"] = (
            "interpolated" if filled else data.get("elevation_source", "provided")
        )
        if filled:
            data["elevation"] = None

    for _ in range(max_passes):
        if not missing:
            break
        still_missing = set()
        for n in sorted(missing, key=str):
            neighbours = sorted(
                set(G.predecessors(n)) | set(G.successors(n)), key=str
            )
            values = [
                float(G.nodes[m]["elevation"])
                for m in neighbours
                if m not in missing and _finite_float(G.nodes[m]["elevation"]) is not None
            ]
            if values:
                G.nodes[n]["elevation"] = sum(values) / len(values)
                G.nodes[n]["elevation_source"] = "interpolated"
            else:
                still_missing.add(n)
        missing = still_missing
    return sorted(missing, key=str)


def add_rise_and_grade(G, clip=config.GRADE_CLIP, report=None):
    """Compute horizontal distance, rise, and directed grade for every edge."""
    clipped = 0
    anomalies = []
    fallbacks = 0
    for u, v, k, data in G.edges(keys=True, data=True):
        raw_length = _finite_float(data.get("length"))
        used_fallback = raw_length is None or raw_length <= 0
        if used_fallback:
            distance = node_distance_m(G, u, v)
            fallbacks += 1
        else:
            distance = raw_length
        data["length"] = distance
        data["distance_m"] = distance

        rise = float(G.nodes[v]["elevation"]) - float(G.nodes[u]["elevation"])
        reasons = []
        if distance > 0:
            grade_raw = rise / distance
            if not math.isfinite(grade_raw):
                grade_raw = math.copysign(config.GRADE_ANOMALY_LIMIT * 10, rise or 1.0)
                reasons.append("nonfinite_grade")
        else:
            grade_raw = 0.0
            reasons.append("nonpositive_distance")
        if used_fallback:
            reasons.append("length_fallback")

        grade = max(-clip, min(clip, grade_raw))
        is_clipped = grade != grade_raw
        if is_clipped:
            clipped += 1
        if abs(grade_raw) > config.GRADE_ANOMALY_LIMIT:
            reasons.append("steep_grade")
        if distance < config.MIN_RELIABLE_EDGE_M:
            reasons.append("short_edge")

        data["rise"] = rise
        data["grade_raw"] = grade_raw
        data["grade"] = grade
        data["grade_clipped"] = is_clipped
        if reasons:
            anomalies.append(
                {
                    "u": u,
                    "v": v,
                    "key": k,
                    "distance_m": distance,
                    "rise": rise,
                    "grade_raw": grade_raw,
                    "grade": grade,
                    "reasons": sorted(set(reasons)),
                }
            )

    if report is not None:
        report["distances_fallback"] = fallbacks
        report["grade_anomalies"] = anomalies
    return clipped


def prepare_graph(G, area=None, activity=None):
    """Run the whole preprocessing step. Returns (G, report dict)."""
    nodes_before = G.number_of_nodes()
    edges_before = G.number_of_edges()
    report = {
        "schema_version": config.PROCESSED_CACHE_SCHEMA,
        "area": area,
        "activity": activity,
        "nodes_before": nodes_before,
        "edges_before": edges_before,
    }

    n_missing = len(find_missing_elevations(G))
    unfilled = fill_missing_elevations(G)
    if unfilled:
        G.remove_nodes_from(unfilled)

    n_clipped = add_rise_and_grade(G, report=report)
    report.update(
        {
            "nodes_after": G.number_of_nodes(),
            "edges_after": G.number_of_edges(),
            "missing_elevations": n_missing,
            "filled_elevations": n_missing - len(unfilled),
            "unfillable_nodes": unfilled,
            "unfillable_removed": len(unfilled),
            "grades_clipped": n_clipped,
        }
    )
    return G, report
