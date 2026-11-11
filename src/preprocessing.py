"""Clean elevations and compute per-edge rise and grade.

After prepare_graph(G), every directed edge u->v has:
    rise   = elevation[v] - elevation[u]   (metres, negative = downhill)
    grade  = rise / length, clipped to +/- config.GRADE_CLIP
and every node has a numeric 'elevation' plus 'elevation_filled' (True if it was missing).
"""
import config


def find_missing_elevations(G):
    """Return nodes whose elevation is missing or not a number."""
    missing = []
    for n, data in G.nodes(data=True):
        e = data.get("elevation")
        try:
            e = float(e)
            if e != e:  # NaN
                missing.append(n)
        except (TypeError, ValueError):
            missing.append(n)
    return missing


def fill_missing_elevations(G, max_passes: int = 5):
    """Fill missing elevations with the mean of neighbours that have one.

    TODO(member 1): this is a placeholder policy. Decide and justify yours in the report
    (e.g. neighbour mean, interpolation along the edge, or drop the node).
    """
    missing = set(find_missing_elevations(G))
    for n in G.nodes:
        G.nodes[n]["elevation_filled"] = n in missing
    for _ in range(max_passes):
        if not missing:
            break
        still = set()
        for n in missing:
            nbrs = set(G.predecessors(n)) | set(G.successors(n))
            vals = [float(G.nodes[m]["elevation"]) for m in nbrs if m not in missing]
            if vals:
                G.nodes[n]["elevation"] = sum(vals) / len(vals)
            else:
                still.add(n)
        missing = still
    return sorted(missing, key=str)  # nodes that could not be filled


def add_rise_and_grade(G, clip=config.GRADE_CLIP):
    """Compute rise and (clipped) grade for every directed edge."""
    clipped = 0
    for u, v, k, data in G.edges(keys=True, data=True):
        rise = float(G.nodes[v]["elevation"]) - float(G.nodes[u]["elevation"])
        length = float(data["length"])
        grade = rise / length if length > 0 else 0.0
        if abs(grade) > clip:
            clipped += 1
            grade = max(-clip, min(clip, grade))
        data["rise"] = rise
        data["grade"] = grade
    return clipped


def prepare_graph(G):
    """Run the whole preprocessing step. Returns (G, report dict)."""
    n_missing = len(find_missing_elevations(G))
    unfilled = fill_missing_elevations(G)
    if unfilled:
        G.remove_nodes_from(unfilled)
    n_clipped = add_rise_and_grade(G)
    report = {
        "missing_elevations": n_missing,
        "unfillable_removed": len(unfilled),
        "grades_clipped": n_clipped,
    }
    return G, report
