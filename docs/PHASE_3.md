# Phase 3 — Expert system

Phase 3 takes a route that A* has already found and answers: **how hard is this route to
run, and why?** It returns a score from 1.0 to 5.0, a category (Easy / Moderate / Hard /
Very Hard) and an explanation that names the rules behind the rating.

Rule thresholds and their rationale are in [KNOWLEDGE_BASE.md](KNOWLEDGE_BASE.md).
This document explains how the code fits together.

## The pipeline

```mermaid
flowchart LR
    A["A* path<br/>(list of node IDs)"] --> B["route_analyzer.py<br/>analyze_route()"]
    B -->|RouteFeatures| C["inference_engine.py<br/>forward_chain()"]
    K["knowledge_base.py<br/>rules_for()"] -->|rules| C
    C -->|fired rules| D["difficulty_scorer.py<br/>score_route()"]
    K -->|distance_score, GROUP_CAPS| D
    D --> R["DifficultyResult<br/>score, category, explanation"]
    B -->|RouteFeatures| E["baseline_rating.py<br/>distance_only_rating()"]
    K -->|distance tiers| E
    E --> R2["DifficultyResult<br/>(baseline)"]
```

In words:

1. **`route_analyzer`** turns a path into four numbers (`RouteFeatures`).
2. **`knowledge_base`** holds the rules: which feature values matter and how many points
   each adds.
3. **`inference_engine`** starts from the four numbers as facts and fires every rule that
   applies, including rules that depend on other rules' conclusions.
4. **`difficulty_scorer`** adds up the fired rules' points into a score, a category and an
   explanation.
5. **`baseline_rating`** rates the same features using distance only. Comparing the two
   ratings shows what the elevation knowledge adds.

`difficulty_scorer.rate(features)` runs steps 3–4 in one call.

## How the files depend on each other

```
config.py ──────────────► route_analyzer.py ◄── graph_builder.py (Phase 2)
                                │
                          RouteFeatures
                                ▼
knowledge_base.py ─────► inference_engine.py      (engine is rule-agnostic:
     │                          │                  it imports nothing from the KB)
     │                    fired rules
     ▼                          ▼
     └─────────────────► difficulty_scorer.py
     │                          │  DifficultyResult, categorize, finalize_score
     ▼                          ▼
     └─────────────────► baseline_rating.py
```

- `RouteFeatures` is the only thing the expert system knows about a route. It never sees
  the graph, so it can be tested on hand-written features.
- The engine knows nothing about running. It works with any list of `Rule` objects, which
  is why its tests use throwaway rules.
- The baseline and the expert system start from the same `distance_score()`, so on a
  route with no hills they agree exactly, and any difference is the hill knowledge.

---

## `src/route_analyzer.py` — route → features (#11)

| Name | What it does |
|---|---|
| `RouteFeatures` | Dataclass with `activity`, `distance_km`, `elevation_gain_m`, `max_sustained_grade`, `steep_share`. The interface between routing and the expert system. |
| `RouteFeatures.as_facts()` | Returns the features as a dict, which becomes the engine's starting working memory. |
| `analyze_route(G, path, activity, cost_fn)` | **Main entry point.** Looks up the edges the path used, builds the elevation profile and computes all four features. `cost_fn` picks which parallel edge was used on each hop; pass the routing cost function so the analyzer sees the same edges A* did. |
| `elevation_profile(edges)` | Builds two cumulative lists: distance travelled and elevation, starting at `(0, 0)`. |
| `max_sustained_grade(distances, elevations, window_m)` | Slides a 200 m window along the profile and returns the steepest average climb. Routes shorter than the window use their overall grade; downhill-only routes return 0. |
| `_elevation_at(...)` | Interpolates the elevation at any distance along the route, so windows can start mid-edge. |
| `_edge_length`, `_edge_climb` | Small helpers: an edge's length, and its signed climb (`length × grade`). |

**Why only check certain windows?** Elevation changes linearly within each edge, so the
steepest window always starts or ends exactly at an edge boundary. Checking only those
positions gives the exact answer without scanning every metre.

**Why a 200 m window?** A single 20 m wall at 30% would otherwise dominate. Averaged over
200 m it counts as a 3% climb, which matches how a runner experiences it and smooths DEM
noise.

---

## `src/knowledge_base.py` — the rules (#12)

| Name | What it does |
|---|---|
| `THRESHOLDS` | Tier bounds for each feature, e.g. distance `moderate: 3.0, long: 6.0, very_long: 10.0`. The one place to tune the rules. |
| `DISTANCE_SCALE`, `distance_score(km)` | Score from distance alone, anchored at race distances: 0 km → 1.0, 5K → 2.0, 10K → 3.0, half marathon (21.1 km) → 4.0, marathon (42.2 km) → 5.0, interpolated in between. Both the expert system and the baseline start from it. |
| `GROUP_CAPS` | Maximum rule points per factor group: `climbing` 1.0, `endurance` 0.25. |
| `Rule` | Dataclass: `id`, `activity`, `condition` (facts → bool), `asserts` (facts it adds), `contribution` (points), `group`, `explanation`. |
| `_band(feature, low, high)` | Builds a condition that is true when `low ≤ facts[feature] < high`. Every tiered rule uses it, so the tiers can never overlap. |
| `build_rules(thresholds)` | Creates the 11 rules from a thresholds dict, so experiments can try different thresholds without editing the rules. |
| `RULES` | The live rule list, built from `THRESHOLDS["running"]`. |
| `rules_for(activity)` | Returns the rules that apply to an activity, in order. |

**The rules at a glance:**

| Feature rules (read the four features) | Chained rules (read other rules' conclusions) |
|---|---|
| R1a–c distance → `distance_level` | **R5**: `gain_level = high` and `grade_level = steep` → `climb_level = severe` |
| R2a–b elevation gain → `gain_level` | **R6**: long `distance_level` and some `gain_level` → `endurance_demand = high` |
| R3a–b sustained grade → `grade_level` | |
| R4a–b steep share → `steep_level` | |

**How double counting is avoided:**
- **Within a feature:** the tiers don't overlap, so a 12 km route fires R1b only, never
  R1a as well.
- **Across features:** elevation gain, sustained grade and steep share all measure
  "hills", so they share the `climbing` group and the scorer stops adding hill points at 1.0.

---

## `src/inference_engine.py` — forward chaining (#13)

| Name | What it does |
|---|---|
| `forward_chain(facts, rules)` | **Main entry point.** Runs the rules to a fixed point and returns `(final_facts, fired_rules)`. |
| `_matches(rule, facts)` | Checks one rule's condition. A missing fact (`KeyError`) means "not yet", not an error. |

Each pass through the loop is one **cycle** with two phases:

1. **Match:** collect every rule that hasn't fired yet and whose condition holds now.
2. **Act:** fire them in rule-list order, adding their `asserts` to the facts.

It stops when a cycle matches nothing. Each rule fires at most once, so the loop always
ends. Chained rules work naturally: R6 can't match in cycle 1 because `distance_level`
doesn't exist yet (its condition raises `KeyError`). After R1b asserts it, R6 matches in
cycle 2.

---

## `src/difficulty_scorer.py` — score and explanation (#14)

| Name | What it does |
|---|---|
| `DifficultyResult` | Dataclass: `score`, `category`, `fired_rule_ids`, `explanation`. Used by both the expert system and the baseline. |
| `rate(features)` | **Main entry point.** Runs `forward_chain` with the running rules, then `score_route`. |
| `score_route(features, fired_rules)` | Starts at `distance_score(km)`, adds each rule's points without letting its group exceed its cap, then builds the score, category and explanation. |
| `finalize_score(raw)` | Clamps to 1.0–5.0 and truncates to one decimal. |
| `categorize(score)` | 1.0–1.9 Easy, 2.0–2.9 Moderate, 3.0–3.9 Hard, 4.0–5.0 Very Hard. Raises `ValueError` outside 1–5. |
| `describe_features(features)` | The one-line feature summary at the top of each explanation. |

**Why truncate instead of round?** With rounding, a score of 1.96 would show as 2.0 and
jump to Moderate. Truncating keeps a score in the category its value actually falls in.

---

## `src/baseline_rating.py` — distance-only baseline (#15)

| Name | What it does |
|---|---|
| `distance_only_rating(features)` | Takes the knowledge base's `distance_score()` alone, then categorizes it. Gain, grade and steep share are ignored. |

---

## Worked examples

**A long, gently climbing route:** 12 km, 50 m gain, 3% max sustained grade, 0% steep.

| Cycle | Fires | Asserts |
|---|---|---|
| 1 | R1b (10 ≤ 12 < 21.1 km), R2a (30 ≤ 50 < 75 m) | `distance_level = long`, `gain_level = moderate` |
| 2 | R6 (long + moderate gain) | `endurance_demand = high` |
| 3 | nothing → stop | |

```
Hard (3.6/5) - 12.00 km, 50 m gain, max sustained grade 3.0%, 0% steep.
- Distance base: 3.18 for 12.00 km (same scale as the distance-only baseline)
- R1b: Long distance (10-21.1 km)
- R2a: Moderate elevation gain (30-75 m) (+0.25)
- R6: High endurance demand: a long route that also climbs (+0.25)
```

The baseline gives `Hard (3.1/5)` from distance alone; the climb adds 0.5 on top.

**A short, very steep route:** 2 km, 120 m gain, 10% sustained grade, 30% steep.

```
Moderate (2.4/5) - 2.00 km, 120 m gain, max sustained grade 10.0%, 30% steep.
- Distance base: 1.40 for 2.00 km (same scale as the distance-only baseline)
- R2b: High elevation gain (>= 75 m) (+0.5)
- R3b: Steep sustained climb (>= 8% grade) (+0.5)
- R4b: Many steep sections (>= 15% of the route) (+0) [capped: climbing limit 1]
- R5: Severe climbing: high total gain on a steep sustained grade (+0) [capped: climbing limit 1]
```

R2b and R3b already use the full 1.0 climbing cap, so R4b and R5 still fire and appear in
the explanation but add nothing. The baseline sees only 2 km and rates it **Easy (1.4)**;
the expert system lifts it a full category to **Moderate**, which is exactly the kind of
gap it exists to catch.

## Tests

| File | Covers |
|---|---|
| `tests/test_route_analyzer.py` | Hand-made routes with known answers: zero-length, flat, uphill-only gain, window placement, short spikes, steep-share boundary, parallel-edge choice, toy-graph routes |
| `tests/test_expert_system.py` | Engine (chaining, missing facts, order, no mutation, determinism), knowledge-base tiers and chained rules, scorer (categories, truncation, caps, sample scores, explanations) |
| `tests/test_baseline_rating.py` | Every category boundary, scale ends, elevation ignored |

Run them with `python -m pytest -q tests/test_route_analyzer.py tests/test_expert_system.py tests/test_baseline_rating.py`.
