# Phase 5: Testing and evaluation (#19–#23)

Everything runs on the real Mintal map (Lipadas River to the Bago Aplaya coast, 27
landmarks) and is reproducible from the committed data:

```bash
python -m src.evaluation cases                 # #19, #20, #21 -> results/*.csv
python -m pytest -q tests/test_system_cases.py # #19 as automated tests
python -m src.human_validation materials       # #22 -> validation/, answer key
python -m src.human_validation analyze         # #23, once validation/responses.csv exists
```

| File | What it does |
|---|---|
| `src/test_cases.py` | The 15 system test cases: inputs, written expectation, pass/fail check |
| `src/evaluation.py` (`cases`) | Runs them and writes the #19–#21 tables |
| `tests/test_system_cases.py` | The same cases as pytest tests |
| `src/human_validation.py` | #22 materials (images, form text, answer key) and #23 analysis |
| `validation/RATING_GUIDE.md` | Rating guide for the runners |
| `validation/FORM.md` | Generated Google Form text, question by question |
| `validation/routes/` | Map and elevation-profile image for each survey route |

## #19 System test cases

Each case is one route request through `run_route_service`, the same call the CLI makes.
E3 and F1 alter a copy of the graph; the shared graph is never changed (tested). Results:
`results/test_cases.csv`.

| ID | Kind | Case | Input | Expected | Actual | Result |
|---|---|---|---|---|---|---|
| N1 | normal | Flat route | Minute Burger → UPub, distance_only | Easy, < 10 m climb, max grade < 2% | 0.94 km, 8 m, 1.2%, 1.1 Easy | Pass |
| N2 | normal | Hilly route | Dunkin Donuts → Sports Complex, distance_only | Moderate, expert above baseline | 4.93 km, 156 m, 2.8 Moderate (baseline 1.9 Easy) | Pass |
| N3 | normal | Long climb | Coast → Lipadas River, distance_only | Very Hard; baseline Hard | 13.31 km, 381 m, 4.2 Very Hard (baseline 3.2 Hard) | Pass |
| N4 | normal | Same route reversed | Lipadas River → Coast, distance_only | Below Very Hard, < 100 m climb | 13.31 km, 59 m, 3.7 Hard | Pass |
| N5 | normal | Hill setting distance_only | Hill-avoid start → Rehab Center | Same path as shortest route | Same path: 6.05 km, 149 m, 3.2 Hard | Pass |
| N6 | normal | Hill setting low | same | No more climb than shortest | Same path as shortest (149 m) | Pass |
| N7 | normal | Hill setting high | same | Different path, less climb, ≤ 5% extra, lower rating | 6.11 km (+0.9%), 128 m, 5.0% max, 2.9 Moderate | Pass |
| N8 | normal | Same distance as N2, flat | Lipadas River → EBL Dormitory, distance_only | Same baseline as N2 (1.9), but Easy | 4.96 km, 7 m, 1.9 Easy (baseline 1.9) | Pass |
| E1 | edge | Start = destination | Oblation → Oblation | One-node route, 0 km, Easy | 0 km, 1.0 Easy | Pass |
| E2 | edge | Very short route | CSM → CARIM | < 0.3 km, Easy | 0.19 km, 1.0 Easy | Pass |
| E3 | edge | Missing elevation | N2 with one route node's elevation deleted | Filled from neighbours, still Moderate | 1 value filled; 155 m, 2.8 Moderate | Pass |
| E4 | edge | High setting on a flat route | Minute Burger → UPub, high | No detour, Easy | Same path as shortest, 1.1 Easy | Pass |
| F1 | failure | Unreachable destination | N2 with every road into Sports Complex removed | `NoRouteError` | `NoRouteError` | Pass |
| F2 | failure | Unknown landmark | Dunkin Donuts → `city_hall` | `InvalidRequestError` | `InvalidRequestError: unknown landmark 'city_hall'` | Pass |
| F3 | failure | Unknown hill setting | hill = `extreme` | `InvalidRequestError` | `InvalidRequestError: unknown hill setting 'extreme'` | Pass |

Notes:

- **E1:** the route service returns a 0 km route, but the CLI rejects the same start and
  destination before routing (`tests/test_app.py`).
- **N6:** on this route the `low` setting (w = 1) does not change the path. Only `high`
  (w = 5) makes the detour worth it.
- The toy-network tests (`tests/test_route_service.py`, `tests/test_app.py`) cover the
  same behaviours on hand-checkable data.

## #20 A* vs Dijkstra and UCS on the test cases

Same cost function, each search repeated 5 times with the median time kept. Results:
`results/case_algorithms.csv`. The full check over every landmark pair is in
[VALIDATION.md](VALIDATION.md).

| Case | w | Optimal cost | A* = UCS = Dijkstra | A* expanded | UCS / Dijkstra expanded | Fewer expansions |
|---|---:|---:|---|---:|---:|---:|
| N1 | 0 | 938.6 | yes | 69 | 237 | 70.9% |
| N2 | 0 | 4928.2 | yes | 643 | 3943 | 83.7% |
| N3 | 0 | 13312.0 | yes | 2007 | 6697 | 70.0% |
| N4 | 0 | 13312.0 | yes | 1806 | 6967 | 74.1% |
| N5 | 0 | 6053.7 | yes | 969 | 4654 | 79.2% |
| N6 | 1 | 6202.7 | yes | 1033 | 4718 | 78.1% |
| N7 | 5 | 6748.0 | yes | 1429 | 4934 | 71.0% |
| N8 | 0 | 4960.4 | yes | 110 | 401 | 72.6% |
| E2 | 5 | 204.8 | yes | 3 | 6 | 50.0% |
| E3 | 5 | 5705.7 | yes | 1162 | 4355 | 73.3% |
| E4 | 5 | 978.6 | yes | 70 | 237 | 70.5% |

All 11 routable cases give the same optimal cost from every algorithm. A* expands 50–84%
fewer nodes, and on the longer routes it is about 2–4× faster than UCS (times are in the
CSV and vary between machines). E1 has no search, and F1–F3 raise errors before or during
the search.

## #21 Elevation-aware vs shortest-distance routes

Every unaltered test-case route at all three hill settings. Results: `results/route_quality.csv`.

**Extra distance % = (elevation-aware distance − shortest distance) / shortest distance × 100**

| Route | Setting | Distance (km) | Extra % | Climb (m) | Max sustained grade | Rating |
|---|---|---|---:|---|---|---|
| Hill-avoid start → Rehab Center | distance_only / low | 6.05 | 0.00 | 149 | 8.2% | 3.2 Hard |
| | **high** | **6.05 → 6.11** | **0.90** | **149 → 128** | **8.2% → 5.0%** | **3.2 Hard → 2.9 Moderate** |
| Coast → Lipadas River | high | 13.31 → 13.32 | 0.07 | 381 → 378 | 6.2% → 6.2% | 4.2 Very Hard (no change) |
| Lipadas River → Coast | high | 13.31 → 13.32 | 0.07 | 59 → 56 | 2.7% → 2.7% | 3.7 Hard (no change) |
| Lipadas River → EBL Dormitory | high | 4.96 → 4.96 | 0.02 | 7 → 6 | 1.6% → 1.6% | 1.9 Easy (no change) |
| Minute Burger → UPub, Dunkin Donuts → Sports Complex, CSM → CARIM | every setting | — | 0.00 | no change | no change | no change |

Every other row has the same path as the shortest-distance route (extra 0%).

**Interpretation:**

- **The extra distance is worth it where there is a real alternative.** On the hill-avoid
  route, 0.9% more distance (60 m) saves 21 m of climb (14%), lowers the steepest
  sustained stretch from 8.2% to 5.0%, and drops the rating a category. That trade is
  clearly in the runner's favour.
- **Most routes have no alternative.** On 3 of the 7 routes, `high` picks the same path,
  and on 3 more it saves only 1–3 m of climb. Climbing between two points at different
  heights cannot be avoided, so the setting can only remove extra ups and downs, and the
  roads between Mintal and the campus offer few parallel options. Between any two of the
  team's 26 Google Earth landmarks, `high` saves at most 15 m of climb.
- **`low` (w = 1) changes none of these routes.** A detour must cost less than 1 m of extra
  distance per metre of climb avoided, which is rare. `high` (w = 5) accepts up to 5 m.
- **Less climb is not always an easier rating.** The cost function minimises total climb,
  but the rating also looks at the steepest sustained stretch. An exploratory search
  (500 random road points to every landmark) found routes where `high` lowered the total
  climb but used a steeper road, so the rating went up (e.g. 68 → 40 m of climb, but max
  grade 3.1% → 4.2%, Moderate → Hard). The test cases avoid this, but it is a limitation
  of the cost function worth discussing in the report.

## #22 Human rating materials

`python -m src.human_validation materials` writes everything for the Google Form. Route ids
are shuffled with `config.RANDOM_SEED`, so R01–R12 say nothing about difficulty, and the
images show no system rating. The interactive HTML maps are **not** used, because their
summary panel shows the ratings.

| Route | Start → finish | Distance | Climb | Why it is in the set |
|---|---|---:|---:|---|
| R01 | UPMin Entrance → Lipadas River | 5.15 km | 184 m | Moderate on both systems, large climb |
| R02 | Basak Intersection → Sports Complex | 3.12 km | 123 m | Systems disagree (Moderate vs Easy) |
| R03 | Kenkho Gym → EBL Dormitory | 2.30 km | 63 m | Systems disagree, short |
| R04 | University Library → Basak Intersection | 1.76 km | 4 m | Short and flat |
| R05 | Road point south of Rehab Center → Rehab Center | 6.05 km | 149 m | Systems disagree (Hard vs Moderate) |
| R06 | Lipadas River → EBL Dormitory | 4.96 km | 7 m | Same distance as R12, flat |
| R07 | Lipadas River → NAPOLCOM | 7.33 km | 13 m | Long and flat (downhill) |
| R08 | Aquatics Center → Captain Ball | 2.99 km | 1 m | Medium and flat |
| R09 | Lipadas River → Coast | 13.31 km | 59 m | R10 in reverse (downhill) |
| R10 | Coast → Lipadas River | 13.31 km | 381 m | Longest climb, Very Hard |
| R11 | Coast → Oblation | 9.08 km | 199 m | Systems disagree, long |
| R12 | Dunkin Donuts → Sports Complex | 4.93 km | 156 m | Same distance as R06, hilly |

The system ratings for these routes are in `results/human_validation/answer_key.csv`. **Do
not share that file with raters.** The expert system and the baseline give different
categories on 6 of the 12 routes (R02, R03, R05, R10, R11, R12), so the survey can show
which one runners agree with.

Steps:

1. Create a Google Form following `validation/FORM.md`. Upload the two images per route
   from `validation/routes/`, and paste `validation/RATING_GUIDE.md` into the form
   description.
2. Keep each question title starting with the route id (`R01: How hard is this route?`).
   The analysis matches answers by that id.
3. Send it to 2–3 experienced runners and ask them not to discuss it before submitting.
4. When done: Responses > Download responses (.csv), saved as `validation/responses.csv`.

## #23 Rating agreement

`python -m src.human_validation analyze` reads `validation/responses.csv` and compares
every human rating with both systems. It writes `results/human_validation/agreement.json`
and `results/human_validation/confusion_matrices.png`, and prints:

- **Exact agreement:** % of ratings where the system gave the same category as the human.
- **Within one category:** % where it was the same or one category off.
- **Confusion matrix** (rows = human, columns = system), one per system.
- **Over/under-estimation:** how often the system rated harder or easier than the human,
  overall and per human category.

Each statistic is computed twice: over every individual rating (raters × routes) and over
the consensus per route (the median category of the raters, rounding down on ties). With
only 2–3 raters, the per-rating numbers use all the data, and the consensus shows
agreement with the group's view. The comparison is fair because both systems are scored
on the same routes, against the same ratings, with the same metrics.

Status: waiting for the responses. The analysis code is tested on made-up data in
`tests/test_human_validation.py`.
