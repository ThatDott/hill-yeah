"""Glue: request -> A* route -> features -> expert system -> result.         [Shared, after Nov 18]

Planned flow:
    plan_route(G, start, goal, activity, w)
        cost_fn  = make_cost_fn(w)
        result   = astar(G, start, goal, cost_fn, straight_line_heuristic)
        features = analyze_route(G, result.path, activity)
        facts, fired = forward_chain(features.as_facts(), rules_for(activity))
        rating   = score_route(features, fired)
        return route + features + rating

Idea for two-way integration (rubric criterion 3 rewards "each part feeds the other"):
    plan_for_target(G, start, goal, activity, target_category)
        run A* for several w values, rate each route with the expert system, and return the
        route whose rating matches the requested difficulty - or explain that none does
        (e.g. "Hard" requested in a flat area).
"""


def plan_route(G, start, goal, activity: str, w: float):
    raise NotImplementedError
