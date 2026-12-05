# A* optimality validation (issue #10)

**Result:** A* returned the optimal cost on every one of the 2,346 tested
(graph, pair, hill weight) cases. Its cost matched our UCS and NetworkX Dijkstra
within float tolerance, and the largest cost difference observed was 0.0. A* with
the straight-line heuristic expanded 36–76 % fewer nodes than uniform-cost search.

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
| Graphs | Toy network (12 nodes, 26 edges): every ordered node pair (132), including 40 unreachable ones<br>Mintal running (6,307 nodes, 16,588 edges; Lipadas River to the Bago Aplaya coast): every ordered pair of the 26 landmarks (650) |
| Equality | `math.isclose(rel_tol=1e-9, abs_tol=1e-6)`. Two unreachable results (`inf`) count as equal. |
| Expanded nodes | Nodes popped whose outgoing edges were relaxed; the target and dead ends are not counted. All four algorithms count the same way. |
| Runtime | Each search is repeated 5 times and the median wall-clock time is kept. Numbers are from a laptop and are only comparable within one run. |

## Results

Mean expanded nodes are over reachable pairs. Runtimes are medians in milliseconds.

| Graph | Penalty | Pairs | Costs equal | A* exp | UCS exp | Dijkstra exp | A* reduction | A* ms | UCS ms | Dijkstra ms |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| toy | distance_only | 132 | 132 | 2.8 | 4.9 | 4.9 | 38.3 % | 0.030 | 0.032 | 0.025 |
| toy | low | 132 | 132 | 2.8 | 4.9 | 4.9 | 39.6 % | 0.033 | 0.032 | 0.025 |
| toy | high | 132 | 132 | 3.0 | 4.9 | 4.9 | 36.1 % | 0.029 | 0.030 | 0.022 |
| mintal_running | distance_only | 650 | 650 | 256.1 | 1124.9 | 1124.9 | 76.2 % | 1.122 | 4.254 | 3.013 |
| mintal_running | low | 650 | 650 | 269.8 | 1134.6 | 1134.6 | 75.4 % | 1.260 | 4.703 | 3.350 |
| mintal_running | high | 650 | 650 | 318.9 | 1170.9 | 1170.9 | 72.7 % | 1.580 | 5.069 | 3.427 |

On every row, A* with h = 0 expanded exactly as many nodes as `ucs` and Dijkstra,
which confirms that the expansion counters agree. The UCS column therefore stands for
all three.

Named demo pairs (from `results/optimality_validation.csv`):

| Graph | Pair | w | Optimal cost | A* exp | UCS exp |
|---|---|---:|---:|---:|---:|
| mintal_running | hilly_demo (Dunkin Donuts → Sports Complex) | 0 / 1 / 5 | 6155.1 / 6320.6 / 6974.1 | 654 / 685 / 808 | 2521 / 2556 / 2699 |
| mintal_running | flat_test (Minute Burger → UPub) | 0 / 1 / 5 | 1127.7 / 1134.7 / 1162.7 | 40 / 40 / 44 | 214 / 214 / 212 |
| mintal_running | coast_to_hills (Bago Aplaya coast → Lipadas River) | 0 / 1 / 5 | 13057.1 / 13438.1 / 14955.8 | 1553 / 1922 / 3020 | 5607 / 5630 / 5738 |

## Observations and discrepancies

- **No cost discrepancies** were found, so none needed investigating.
- **Different paths with equal cost:** on the toy graph at w = 0, 2 of 132 pairs got a
  different but equally cheap path from different algorithms (a tie in distance). This
  is expected; optimality is a claim about cost, not about the path. Every Mintal pair
  returned the same path from all four algorithms.
- **A*'s advantage shrinks as w grows** (Mintal running: 76 % → 73 %; on `coast_to_hills`, 72 % → 47 %). The heuristic
  is pure straight-line distance, so it ignores the climbing term. The gap between h
  and the true cost therefore widens with w, and A* explores more. Issue #27 (a
  climbing-cost lower bound) targets this.
- **Runtime:** on Mintal, A* is about 3.5× faster than our UCS and about 2.5× faster
  than NetworkX Dijkstra. On the 12-node toy graph all three take tens of microseconds and timer
  noise dominates. Dijkstra expands as many nodes as UCS but is quicker per node
  because NetworkX's loop is better optimised.

## Saved results for Phase 5

- `results/optimality_validation.csv`: one row per graph × pair × penalty, with the
  cost, expanded count and median runtime for each algorithm, `costs_equal`,
  `paths_equal`, `max_abs_cost_diff` and the A* expansion reduction.
- `results/optimality_summary.json`: the aggregate table above plus run metadata
  (date, `config.RANDOM_SEED`, NetworkX version, graph sizes, tolerance).
