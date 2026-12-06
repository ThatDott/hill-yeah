# A* optimality validation (issue #10)

**Result:** A* returned the optimal cost on every one of the 2,502 tested
(graph, pair, hill weight) cases. Its cost matched our UCS and NetworkX Dijkstra
within float tolerance, and the largest cost difference observed was 0.0. A* with
the straight-line heuristic expanded 36–80 % fewer nodes than uniform-cost search.

Reproduce with:

```bash
python -m src.evaluation optimality            # writes results/optimality_*.{csv,json}
python -m pytest -q tests/test_optimality.py   # the same checks on the named pairs
                                               # plus a fixed sample of 100 Mintal pairs
```

## Method

| | |
|---|---|
| Cost function | `make_cost_fn(w)`: `C = length · (1 + w · max(grade, 0))`. The same function object is passed to every algorithm. |
| Penalty settings | `config.HILL_WEIGHTS`: `distance_only` w = 0, `low` w = 1, `high` w = 5 |
| Algorithms | `astar`: custom A* with the straight-line (haversine) heuristic<br>`astar_h0`: custom A* with h = 0, i.e. uniform-cost search<br>`ucs`: our separate UCS, `baseline.ucs_route`<br>`dijkstra`: NetworkX `single_source_dijkstra`, `baseline.dijkstra_route` (oracle) |
| Graphs | Toy network (12 nodes, 26 edges): every ordered node pair (132), including 40 unreachable ones<br>Mintal running (7,310 nodes, 19,324 edges; Lipadas River to the Bago Aplaya coast): every ordered pair of the 27 landmarks (702) |
| Equality | `math.isclose(rel_tol=1e-9, abs_tol=1e-6)`. Two unreachable results (`inf`) count as equal. |
| Expanded nodes | Nodes popped whose outgoing edges were relaxed; the target and dead ends are not counted. All four algorithms count the same way. |
| Runtime | Each search is repeated 5 times and the median wall-clock time is kept. Numbers are from a laptop and are only comparable within one run. |

## Results

Mean expanded nodes are over reachable pairs. Runtimes are medians in milliseconds.

| Graph | Penalty | Pairs | Costs equal | A* exp | UCS exp | Dijkstra exp | A* reduction | A* ms | UCS ms | Dijkstra ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| toy | distance_only | 132 | 132 | 2.8 | 4.9 | 4.9 | 38.3 % | 0.032 | 0.033 | 0.026 |
| toy | low | 132 | 132 | 2.8 | 4.9 | 4.9 | 39.6 % | 0.038 | 0.036 | 0.027 |
| toy | high | 132 | 132 | 3.0 | 4.9 | 4.9 | 36.1 % | 0.030 | 0.031 | 0.023 |
| mintal_running | distance_only | 702 | 702 | 325.9 | 1528.4 | 1528.4 | 79.5 % | 1.135 | 5.893 | 3.771 |
| mintal_running | low | 702 | 702 | 347.3 | 1542.3 | 1542.3 | 78.6 % | 1.176 | 5.632 | 3.648 |
| mintal_running | high | 702 | 702 | 426.9 | 1594.0 | 1594.0 | 75.6 % | 1.449 | 5.639 | 3.709 |

On every row, A* with h = 0 expanded exactly as many nodes as `ucs` and Dijkstra,
which confirms that the expansion counters agree. The UCS column therefore stands for
all three.

Named demo pairs (from `results/optimality_validation.csv`):

| Graph | Pair | w | Optimal cost | A* exp | UCS exp |
|---|---|---:|---:|---:|---:|
| mintal_running | hilly_demo (Dunkin Donuts → Sports Complex) | 0 / 1 / 5 | 4928.2 / 5084.1 / 5707.4 | 643 / 783 / 1162 | 3943 / 4053 / 4357 |
| mintal_running | flat_test (Minute Burger → UPub) | 0 / 1 / 5 | 938.6 / 946.6 / 978.6 | 69 / 70 / 70 | 237 / 235 / 237 |
| mintal_running | coast_to_hills (Bago Aplaya coast → Lipadas River) | 0 / 1 / 5 | 13312.0 / 13693.0 / 15210.7 | 2007 / 2438 / 3541 | 6697 / 6719 / 6815 |
| mintal_running | hill_avoid_demo (Road point south of Rehab Center → Rehab Center) | 0 / 1 / 5 | 6053.7 / 6202.7 / 6748.0 | 969 / 1033 / 1429 | 4654 / 4718 / 4934 |

## Observations and discrepancies

- **No cost discrepancies** were found, so none needed investigating.
- **Different paths with equal cost:** on the toy graph at w = 0, 2 of 132 pairs got a
  different but equally cheap path from different algorithms (a tie in distance). This
  is expected; optimality is a claim about cost, not about the path. Every Mintal pair
  returned the same path from all four algorithms.
- **A*'s advantage shrinks as w grows** (Mintal running: 80 % → 76 %; on `coast_to_hills`, 70 % → 48 %). The heuristic
  is pure straight-line distance, so it ignores the climbing term. The gap between h
  and the true cost therefore widens with w, and A* explores more. Issue #27 (a
  climbing-cost lower bound) targets this.
- **Runtime:** on Mintal, A* is about 4–5× faster than our UCS and about 3× faster
  than NetworkX Dijkstra. On the 12-node toy graph all three take tens of microseconds and timer
  noise dominates. Dijkstra expands as many nodes as UCS but is quicker per node
  because NetworkX's loop is better optimised.

## Saved results for Phase 5

- `results/optimality_validation.csv`: one row per graph × pair × penalty, with the
  cost, expanded count and median runtime for each algorithm, `costs_equal`,
  `paths_equal`, `max_abs_cost_diff` and the A* expansion reduction.
- `results/optimality_summary.json`: the aggregate table above plus run metadata
  (date, `config.RANDOM_SEED`, NetworkX version, graph sizes, tolerance).
