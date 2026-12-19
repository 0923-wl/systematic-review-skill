---
name: constrained-parameter-optimizer
description: "Turn a research goal plus device/material constraints into a runnable, checkable parameter-optimization plan. Use for experimental parameter optimization, 实验参数优化, 约束优化, DOE, 可行域, response/cost trade-off, candidate comparison, grid/staged search and risk/contingency planning. Reads the real case.json (finite domains, derived expressions, constraints, resource/price/booking contracts) and writes a reproducible result.json. Not for literature review, paper writing, or replacing safety/ethics review."
---

# Constrained Parameter Optimizer v1.0

**Goal:** produce a parameter recommendation that is (1) inside the real feasible
domain, (2) backed by an explicit response metric and a cost/time口径, (3) chosen
by a search strategy with a stated stop criterion, and (4) reproducible by a
third party. Not a paragraph of advice — a plan someone could take to the bench.

This Skill is built for the *bounded parameter optimization* task. Its core is a
deterministic engine: it reads `/input/case.json`, enumerates the finite
parameter domains, evaluates derived metrics with a safe arithmetic evaluator,
checks every hard constraint, ranks candidates by the declared objectives, and
writes a valid `/app/output/result.json` **before** any scientific enrichment.
The agent then grounds the plan in the real source material and re-audits.

## Inputs / outputs

- Input: `/input/case.json`, `/input/task.md`, plus any provided paper, manual,
  table, booking or price contract. **Read the actual files**; never assume
  content from a label. Resource/price/booking values are organizer scenario
  inputs, not real quotes or approved protocols.
- Work: `/app/work/` — `preflight.json`, `optimization.json`, `search_log.json`,
  `plan.json`, `audit.json`.
- Output: `/app/output/` — `result.json` (required), plus `validation.json`,
  `audit.json`, `optimization.json`, `plan.json`, `feasible_domain.json`,
  `pareto_frontier.json`, `candidate_comparison.json`, `comparison.csv`,
  `output-check.json`.

## Hard execution order (do not skip)

Scripts are installed at `/skills/weekly-skill/scripts/`, standard library only,
absolute paths. Do the deterministic part first so a valid result always exists.

### 1. Preflight — parse the real contract

```bash
python3 /skills/weekly-skill/scripts/optimizer.py preflight \
  --case /input/case.json --work /app/work
```

Read `preflight.json`: confirm `case_id`, `output_contract_fields`, parameter
domains, derived expressions, constraints, objectives, candidate plans and the
booking/price contract. Record missing items honestly.

### 2. One-shot deterministic optimize + audit + finalize

```bash
python3 /skills/weekly-skill/scripts/optimizer.py run \
  --case /input/case.json --work /app/work --output /app/output
```

This produces a valid `result.json` immediately. It:

- **D1 Key parameters & feasible domain** — builds the Cartesian product of
  the finite domains (`allowed`/`min`/`max`/`step`), reports its exact size,
  and marks every point's constraint satisfaction. No out-of-domain guess.
- **D2 Response metrics & proxy model** — evaluates `derived` formulas
  (`cost = setup_cost + n*unit_cost`, etc.) with a safe AST evaluator; attaches
  the metric口径 (unit, formula string) and flags any derivation failure.
- **D3 Search strategy** — exhaustive enumeration when the domain is small,
  staged coarse→refine otherwise. Records initial points, points evaluated,
  feasible count, the exact stop criterion, and a Pareto frontier. Ranking is
  lexicographic on the declared objectives, with a minimal-change-from-baseline
  alternative point.
- **D4 Cost/time trade-off** — recomputes cost and duration from resources and
  declares signed margins against the budget/time limits; the Pareto frontier
  shows how much response must be sacrificed to save cost/time.
- **D5 Risk & exception handling** — if no feasible point exists, status is
  `blocked` with a constraint-violation frequency report (which constraint, how
  often), never a fabricated "optimal" value. Conflicts, missing domains and
  derivation failures are surfaced in `routing` / `uncertainty`.

### 3. Ground the plan in real material (agent's scientific job)

Open the actual `/input` paper/manual/table/image. Locate evidence by page,
section, table or figure number. Then edit `/app/work/plan.json` — only the
fields that need scientific judgment:

- `hypothesis` — testable, not a restatement of the goal.
- `variables[]` — operational definition, unit, measurement method, range,
  kind (independent/dependent/confounder), `evidence_refs`.
- `parameters[]` — value chosen **from the feasible point** in
  `optimization.json`; unit, allowed interval, source, out-of-range action.
- `steps[]` — bind equipment ID/model, reagent spec, duration, cost, source.
- `controls[]` — full coverage of `required_controls`, each with purpose and
  level/dose; not a bare blank control.
- `risks[]` — failure_mode → criterion → action → stop_loss → alternative.
- `confirmations` — safety, ethics, equipment availability, expert review.
- `evidence`/`sources` — id, source, locator, quote/derived, claim, status.
- `changes[]` — if a baseline was revised: field, from, to, reason,
  impact_on_scope. Keep the minimal revision; do not delete needed controls to
  pass the budget.

Mark facts / calculations / design assumptions / to-be-confirmed separately.
Never write an organizer price as a real quote or an unconfirmed value as fact.

### 4. Re-audit and re-finalize

```bash
python3 /skills/weekly-skill/scripts/optimizer.py audit \
  --case /input/case.json --work /app/work

python3 /skills/weekly-skill/scripts/optimizer.py finalize \
  --case /input/case.json --work /app/work --output /app/output
```

At most 3 revision rounds within 900 s / 64 requests / 16384 tokens per
response. If issues remain, keep status `partial`/`blocked` and explain in
`routing.uncertainty` and `conflicts`. Do not fabricate platform scores,
whiteboard results or formal answers.

## result.json contract

`finalize` preserves **every** original `output_contract` field by name and adds
common aliases: `case_id`, `status`, `valid`, `plan`/`experiment_plan`,
`selected_point`, `optimization`, `search`, `feasible_domain`, `pareto_frontier`,
`candidate_comparison`, `conflicts`, `validation`/`audit`, `evidence`/`sources`,
`uncertainty`, `changes`, `routing`, `quality_gates`, `judgment_criteria`,
`hard_threshold_report`, `total_cost`, `total_duration_h`, `counts`.

Status semantics: `complete` only when the selected point is feasible, audit
has no issues and the contract is intact; `blocked` when no feasible point
exists; `partial` otherwise.

## Auditor checks

| Category | Check |
|-|-|
| Six elements | hypothesis / variables / steps / controls / parameters / resources / risks non-empty |
| Controls | required control types covered; each has purpose; blank-only warning |
| Domains | selected value in `allowed` or `[min,max]`; unit and source present |
| Arithmetic | cost & duration recomputed from steps; declared vs recomputed; budget/time limits |
| Search | evaluated points, feasible count, stop criterion, Pareto frontier recorded |
| Evidence | source / locator / claim present; refs resolvable; status honest |
| Confirmations | safety / ethics / equipment / expert review explicit |
| Revisions | baseline→revised field diffs, reason, impact scope |
| Contract | all original `output_contract` fields preserved; `case_id` present |

## Exception table

| Case | Handling |
|-|-|
| No feasible point | status `blocked`; report conflicting constraints + exact violation counts; do not invent a value |
| Constraint conflict (e.g. target T > material limit) | list both constraints and the tightest achievable bound; degrade or escalate |
| Missing parameter domain | warning; do not promote model-inferred value to fact |
| Derived expression fails | flag `derived_evaluation_failed:<name>`; exclude that point |
| Non-numeric cost/duration | treat as 0 in audit, record issue; do not silently skip |
| Resource/price contract missing | keep placeholder step + warning; do not claim schedulability |
| PDF/OCR unreadable | `material_unreadable`; do not guess content |
| Candidate plan missing fields | still compare, mark infeasible, state reason |

## Self-check before delivery

1. `output-check.json` has `ok=true`; `result.json.case_id` is correct.
2. Every original `output_contract` field is present.
3. Selected parameter values are inside the finite domain.
4. Cost/duration are recomputed and within limits, or a `blocked` conflict is explained.
5. Evidence is located in real files; assumptions are marked, not asserted.
6. No formal answers, whiteboards, platform scores, credentials or binary reports.

Details: `references/output-contract.md`, `references/search-strategy.md`,
`references/validation-rules.md`, `references/evidence-and-safety.md`.
