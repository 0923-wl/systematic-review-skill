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

The response 口径 is written into `response_metrics[]`:
`name / unit / definition / measurement / acceptable_variation / proxy_method /
uncertainty / source_refs`. `judgment_criteria` attaches its rules to a concrete
metric name. Organizer price/booking numbers are scenario inputs; the plan never
presents them as measured future responses or real vendor quotes.

## D3 — Search strategy

The engine implements exactly two deterministic strategies:

- **exhaustive** when `grid_size <= MAX_ENUMERATION`: enumerate all points,
  evaluate, filter by constraints, rank by objectives. One evaluation round.
- **staged** otherwise: evaluate a coarse prefix, keep the best feasible point,
  then refine each axis around that point. The stop criterion is "no
  improvement after staged refinement".

Sequential design and Bayesian optimisation are **human strategy notes only**
in the plan — the engine does NOT implement them. Never claim a method the
engine did not run.

`search.rounds[]` records **real rounds**, not a fixed `round: 1`: exhaustive
emits one round; staged emits coarse round 1 plus one refine round per axis.
Each round carries `phase`, `axis`, `evaluated`, `cumulative_evaluated`,
`cumulative_feasible` and `added_points` (the points supplemented in that
round). Counts are logged at evaluation time, before final de-duplication.

Ranking is lexicographic on the declared `objectives` (each with `min`/`max`
direction from `objective_directions`). A second point, `best_minimal_change`,
is chosen by fewest changed fields versus the baseline — this preserves the
"minimal revision of the original plan" requirement without sacrificing
feasibility; when no baseline exists it is `null` instead of crashing.
A Pareto frontier over the objective vectors is emitted for independent
verification. The chosen point, initial points, evaluated count, feasible
count and stop criterion are all in `search`.

## D4 — Cost and time trade-off

Cost and duration are recomputed from steps/resources (Decimal arithmetic).
Both flat totals (`cost`, `duration_h`) and per-unit forms (`unit_cost * count`,
`unit_h * count`) are supported. Non-numeric declared values are reported as
warnings, never silently treated as a confident zero. Booking windows are
checked for invalid ranges, overlap and over-capacity; these are audit issues.
Thresholds `max_cost`/`budget` and `max_time_h`/`deadline_h` produce
`signed_margins` in `hard_threshold_report` (non-negative = within threshold).
The Pareto frontier makes the response↔cost↔time trade-off explicit so a reviewer
can see how much response is given up to save cost/time. When objectives include
both cost and response, the frontier is the evidence for the chosen compromise.

`comparison_evidence` adds a same-case / same-caliber baseline-vs-optimised
comparison (feasibility, metric deltas, objective vectors, source locators). It
is internal evidence derived from the organizer-provided candidate plans — NOT
a platform whiteboard and NOT a claim about the base Agent.

## Reproducibility

Same `/input/case.json` + same Skill version → same `/app/output/optimization.json` (deterministic
enumeration order, no randomness). A third party can rerun `/skills/weekly-skill/scripts/optimizer.py run`
and compare `/app/output/result.json` byte-for-byte apart from enrichment.
