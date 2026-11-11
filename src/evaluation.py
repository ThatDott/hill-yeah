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
"""
