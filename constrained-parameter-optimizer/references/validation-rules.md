# Deterministic validation rules — what the script checks vs what humans check

`/skills/weekly-skill/scripts/optimizer.py audit` performs only deterministic, checkable validation. Scientific
judgement stays with the agent and is confirmed by QA against located real evidence.
This file describes the **actual** implementation so no reader is led to believe a
semantic check is automatic.

## A. Checks the script actually performs (hard issues block `complete`)

1. **Six elements** — `hypothesis`, `variables`, `steps`, `controls`,
   `parameters`, `risks` non-empty; `resources` from plan or case. Missing = issue.
2. **Required controls** — every `required_controls` value appears among the
   plan's control `type`/`kind` values (exact, case-insensitive match).
3. **Confirmations** — `safety`, `ethics`, `equipment_availability`, `expert_review`
   keys are present. Whether a confirmation is *justified* is not script-checkable.
4. **Hard limits** — cost/duration recomputed with Decimal (flat totals and
   `unit_cost * count` / `unit_h * count`), compared with `max_cost`/`budget` and
   `max_time_h`/`deadline_h`; `signed_margins` recorded. Non-numeric values are
   warnings, not confident zeros.
5. **Parameter domains** — each plan parameter with a matching domain has its
   value checked against `allowed` or `min / max`.
6. **Material constraints** — every `constraints_material[]` bound is re-checked
   against `selected_point`; an out-of-range selection is an issue and blocks
   `complete`.
7. **Booking sanity** — invalid window, overlap and sub-1 capacity are issues.
8. **Search evidence** — `/app/output/optimization.json` carries `evaluated_points`,
   `feasible_points`, per-round records with `added_points`, `stop_criterion`,
   `pareto_frontier`, `candidate_comparison`, `selected_point`.

## B. Warnings only (never hard-block; semantic judgement is QA's)

- `hypothesis` is verbatim the `goal` (a restatement is not a falsifiable claim).
- `evidence[].quote` is a placeholder string such as `derived` / `case contract`.
- `risks` missing or a risk entry lacking one of
  `failure_mode / criterion / action / stop_loss / alternative`.
- Non-numeric declared cost or duration.
- `evidence` missing or an entry lacking `source` / `locator` / `claim`.

The engine does **not** normalise control aliases (空白/blank, 阴性/negative…),
does **not** do case-insensitive/underscore-insensitive domain fallback, does
**not** compare a declared cost with the recomputed one, and does **not** verify
that evidence refs resolve. These remain agent responsibilities and QA checks.
Do not describe them as automated.

## C. Exception routing (declared, not auto-decided)

Status values: `complete` / `partial` / `blocked` / `material_unreadable`.
- No feasible point ⇒ `blocked` with per-constraint violation counts.
- Derivation failure ⇒ point excluded (`derived_evaluation_failed:<name>`), never filled with 0.
- Unreadable material / data gap ⇒ `material_unreadable` or `partial` with the
  specific material named in `uncertainty`.
- Equipment error, conflicting metrics, insufficient permission ⇒ structured
  `exceptions[]` entries in the plan plus `partial` status.

## D. `verify` (result-level, after finalize)

`verify` checks presence and honesty only:
- every declared `output_contract` field is present;
- a field that is `null` **and named/explained** in `uncertainty` or `changes`
  is an honest placeholder and does not fail; an **unexplained** null does;
- `status` is one of the honest values; a partial/blocked artefact states its
  limits instead of pretending to have finished content blocks;
- `rubric_hints_advisory` reports task-required content items with a **structured**
  check (an empty `{}`/`[]` is not a hit); it never changes `ok`.

`verify ok` means "contract intact and status honest" — it does not assert
`complete`, content rigour, or a relative gain.
