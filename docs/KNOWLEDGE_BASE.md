# Expert-system knowledge base

> **Status: provisional.** The thresholds below are engineering defaults chosen for
> recreational running and checked against the Mintal network. Before collecting human
> ratings (#22), confirm them with the literature and local runners, record the sources
> in the table, and then freeze them.

Code: `src/route_analyzer.py` (features), `src/knowledge_base.py` (rules),
`src/inference_engine.py` (forward chaining), `src/difficulty_scorer.py` (score and
explanation), `src/baseline_rating.py` (distance-only baseline).

## Route features

| Feature | Definition | Setting |
|---|---|---|
| `distance_km` | Total horizontal length of the route | n/a |
| `elevation_gain_m` | Sum of `length × grade` over uphill edges | n/a |
| `max_sustained_grade` | Largest net climb over any `SUSTAIN_WINDOW_M` stretch ÷ window length (routes shorter than the window use their overall grade; never below 0) | `SUSTAIN_WINDOW_M = 200 m` |
| `steep_share` | Fraction of route length on edges with `grade ≥ STEEP_GRADE` | `STEEP_GRADE = 0.08` |

- Climb uses the preprocessed, clipped `grade`, the same value the routing cost penalizes.
  Clipping keeps DEM noise on short edges from inflating the gain.
- 200 m spans several 30 m SRTM cells, so one noisy cell cannot produce a "sustained" climb.
- 8% is about the 95th percentile of Mintal edge grades, i.e. clearly steeper than normal
  local streets.

## Rules

Each rule's tiers are non-overlapping, so for each feature at most one tier fires.

| Rule | Condition | Asserts | Points | Group |
|---|---|---|---|---|
| R1a | 5 ≤ distance < 10 km | `distance_level = moderate` | 0 (see Scoring) | distance |
| R1b | 10 ≤ distance < 21.1 km | `distance_level = long` | 0 (see Scoring) | distance |
| R1c | distance ≥ 21.1 km | `distance_level = very_long` | 0 (see Scoring) | distance |
| R2a | 30 ≤ gain < 75 m | `gain_level = moderate` | +0.25 | climbing |
| R2b | gain ≥ 75 m | `gain_level = high` | +0.5 | climbing |
| R3a | 4% ≤ sustained grade < 8% | `grade_level = moderate` | +0.25 | climbing |
| R3b | sustained grade ≥ 8% | `grade_level = steep` | +0.5 | climbing |
| R4a | 5% ≤ steep share < 15% | `steep_level = some` | +0.125 | climbing |
| R4b | steep share ≥ 15% | `steep_level = much` | +0.25 | climbing |
| R5 | `gain_level = high` and `grade_level = steep` | `climb_level = severe` | +0.25 | climbing |
| R6 | `distance_level ∈ {long, very_long}` and `gain_level ∈ {moderate, high}` | `endurance_demand = high` | +0.25 | endurance |

R5 and R6 are **chained**: they match only facts asserted by other rules.

Rationale (sources to be added):

- **Distance**: tier bounds are standard race distances (5K, 10K, half marathon), and the
  scale tops out at a full marathon (42.2 km), so every distance a runner might plan,
  from a campus loop to a marathon, gets a distinct score.
- **Gain / grade / steep share**: these are correlated measures of one factor (hills), so
  they share the `climbing` group, capped at 1.0 point.
- **R6**: climbing is harder late in a long run.

## Scoring

`score = distance_score(km) + Σ rule points`, with each group capped (`climbing` 1.0,
`endurance` 0.25) and the total clamped to 5.0.

`distance_score` maps distance linearly between race-distance anchors: 0 km → 1.0,
5 km → 2.0, 10 km → 3.0, half marathon 21.1 km → 4.0 and marathon 42.2 km → 5.0
(`DISTANCE_SCALE` in `knowledge_base.py`). It is
the same scale the distance-only baseline uses, so a route on which no hill rule fires gets
exactly the baseline's rating, and hill rules can only raise it. The R1 rules add no points
of their own; they classify the distance so that R6 can reason about it.

Hill points can add at most 1.25 (climbing 1.0 + endurance 0.25), so hills move a route by
up to about one category: enough to matter, without letting a short hill outrank a long run.
For example, a flat 8 km run is 2.6 Moderate, a steep 2 km hill is 2.4 Moderate (baseline
1.4 Easy) and a hilly 12 km run is 4.4 Very Hard (baseline 3.1 Hard).

The score is truncated to one decimal, then categorized: 1.0–1.9 Easy, 2.0–2.9 Moderate, 3.0–3.9 Hard, 4.0–5.0 Very Hard.
The explanation lists every fired rule in firing order, with the points it actually added
and a note when a cap reduced them.

## Distance-only baseline

`distance_score(km)` alone, with elevation ignored. Because the expert system starts
from the same score, the difference between the two ratings is exactly the hill knowledge.

## Behaviour on Mintal (Lipadas River to the coast, 650 landmark pairs)

Routes run 0.2–13.1 km (median 2.3 km). With `distance_only`, the expert system rates
431 Easy / 169 Moderate / 46 Hard / 4 Very Hard. The hardest real route is
Coastal Road Bago Aplaya → Lipadas River: 13.1 km and 381 m of climb, 4.2 Very Hard,
where the distance-only baseline gives 3.2 Hard. Inside the campus–Mintal core,
Dunkin Donuts → Sports Complex (6.2 km, 168 m) rates 3.1 Hard. Direction matters: going
uphill to the campus rates up to a category higher than coming back down
(Oblation → Sports Complex 2.2 Moderate, the reverse 1.3 Easy). The expert system is never
below the baseline. The reverse of the coast route (3.7 Hard) shows direction at
scale: the same 13.1 km is Very Hard uphill and Hard downhill.
