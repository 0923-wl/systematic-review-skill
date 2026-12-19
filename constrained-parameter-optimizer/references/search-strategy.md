# Search strategy and cost-response trade-off

This is the intellectual core of the Skill and maps directly to breakthrough
directions D1–D4.

## D1 — Key parameters and feasible domain

Sources, in priority order: `parameter_domains` → `domains` → `parameter_space`
→ `params`. Each parameter is normalised to `{unit, allowed, min, max, step, source}`.
The feasible domain is the Cartesian product of finite candidate values. Its
exact size is recorded; if it exceeds `MAX_ENUMERATION` the engine switches to
staged search and says so. Every point carries per-constraint satisfaction, so
an infeasible recommendation is impossible to hide.

互斥/步进/材料耐温/安全阈值 are encoded as constraints; a point that violates
any one of them is never selected. The `constraint_summary` reports which
constraint fails most often across the grid — this is the diagnostic for
"target conflicts with material limit".

## D2 — Response metrics and proxy model

`derived` entries are `{name, expr}` formulas. They are evaluated with a
restricted AST evaluator (numbers, names, `+ - * / // %`, unary signs, and
`ceil floor abs min max int round sqrt`). Arbitrary Python, attribute access and
unknown functions are rejected. Dependencies between derived metrics are
resolved by repeated passes. A formula that cannot be evaluated marks the point
invalid (`derived_evaluation_failed:<name>`) rather than guessing a value.

The response 口径 (unit/formula/method) is written into the plan's `variables`
and `quality_gates`. Organizer price/booking numbers are scenario inputs; the
plan never presents them as measured future responses or real vendor quotes.

## D3 — Search strategy

- **exhaustive** when `grid_size <= MAX_ENUMERATION`: enumerate all points,
  evaluate, filter by constraints, rank by objectives.
- **staged** otherwise: evaluate a coarse prefix, keep the best feasible point,
  then refine each axis around that point. Recorded as round 1 with the sample
  size; the stop criterion is "no improvement after staged refinement".

Ranking is lexicographic on the declared `objectives` (each with `min`/`max`
direction from `objective_directions`). A second point, `best_minimal_change`,
is chosen by fewest changed fields versus the baseline — this preserves the
"minimal revision of the original plan" requirement without sacrificing
feasibility. A Pareto frontier over the objective vectors is emitted for
independent verification. The chosen point, initial points, evaluated count,
feasible count and stop criterion are all in `search`.

## D4 — Cost and time trade-off

Cost and duration are recomputed from steps/resources (Decimal arithmetic),
compared with declared values and against `max_cost`/`budget` and
`max_time_h`/`deadline_h`. Signed margins appear in `hard_threshold_report`;
the Pareto frontier makes the response↔cost↔time trade-off explicit so a reviewer
can see how much response is given up to save cost/time. When objectives include
both cost and response, the frontier is the evidence for the chosen compromise.

## Reproducibility

Same `case.json` + same Skill version → same `optimization.json` (deterministic
enumeration order, no randomness). A third party can rerun `optimizer.py run`
and compare `result.json` byte-for-byte apart from enrichment.
