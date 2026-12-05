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
| R1a | 3 ≤ distance < 6 km | `distance_level = moderate` | 0 (see Scoring) | distance |
| R1b | 6 ≤ distance < 10 km | `distance_level = long` | 0 (see Scoring) | distance |
| R1c | distance ≥ 10 km | `distance_level = very_long` | 0 (see Scoring) | distance |
| R2a | 30 ≤ gain < 75 m | `gain_level = moderate` | +0.5 | climbing |
| R2b | gain ≥ 75 m | `gain_level = high` | +1.0 | climbing |
| R3a | 4% ≤ sustained grade < 8% | `grade_level = moderate` | +0.5 | climbing |
| R3b | sustained grade ≥ 8% | `grade_level = steep` | +1.0 | climbing |
| R4a | 5% ≤ steep share < 15% | `steep_level = some` | +0.25 | climbing |
| R4b | steep share ≥ 15% | `steep_level = much` | +0.5 | climbing |
| R5 | `gain_level = high` and `grade_level = steep` | `climb_level = severe` | +0.5 | climbing |
| R6 | `distance_level ∈ {long, very_long}` and `gain_level ∈ {moderate, high}` | `endurance_demand = high` | +0.5 | endurance |

R5 and R6 are **chained**: they match only facts asserted by other rules.

Rationale (sources to be added):

- **Distance**: tier bounds sit near common recreational distances (beginner runs of a few
  km, 5K, 10K).
- **Gain / grade / steep share**: these are correlated measures of one factor (hills), so
  they share the `climbing` group, capped at 2.0 points.
- **R6**: climbing is harder late in a long run.

## Scoring

`score = distance_score(km) + Σ rule points`, with each group capped (`climbing` 2.0,
`endurance` 0.5) and the total clamped to 5.0.

`distance_score` maps distance linearly between the anchors 0 km → 1.0, 3 km → 2.0,
6 km → 3.0, 10 km → 4.0 and 15 km → 5.0 (`DISTANCE_SCALE` in `knowledge_base.py`). It is
the same scale the distance-only baseline uses, so a route on which no hill rule fires gets
exactly the baseline's rating, and hill rules can only raise it. The R1 rules add no points
of their own; they classify the distance so that R6 can reason about it.

The score is truncated to one decimal, then categorized: 1.0–1.9 Easy, 2.0–2.9 Moderate, 3.0–3.9 Hard, 4.0–5.0 Very Hard.
The explanation lists every fired rule in firing order, with the points it actually added
and a note when a cap reduced them.

## Distance-only baseline

`distance_score(km)` alone, with elevation ignored. Because the expert system starts
from the same score, the difference between the two ratings is exactly the hill knowledge.

## Behaviour on Mintal (w = 5, 110 landmark pairs)

Routes are short (median 1.0 km, max 3.6 km) and gentle (median gain 9 m, max sustained
grade ≤ 4.6%). The expert system rates 87 Easy / 17 Moderate / 6 Hard; the baseline rates
100 Easy / 10 Moderate. The expert system is never below the baseline, and the two agree
on the category for 91 of the 110 routes.
