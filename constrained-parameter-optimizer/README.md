# Constrained Parameter Optimizer v1.0

A Skill for the **实验参数的约束优化 (Constrained Optimization of Experimental
Parameters)** challenge. It turns a research goal plus device/material/resource
constraints into a runnable, checkable parameter recommendation.

## What it does

Given `/input/case.json` (finite parameter domains, derived expressions, hard
constraints, objectives, resource/price/booking contracts, candidate plans), the
engine deterministically:

1. builds the feasible domain (Cartesian product of finite domains),
2. evaluates response/cost/time metrics with a safe arithmetic evaluator,
3. checks every hard constraint and diagnoses conflicts,
4. searches by exhaustive or staged strategy with an explicit stop criterion,
5. ranks by declared objectives, keeps a minimal-change alternative and a Pareto
   frontier, compares all candidate plans,
6. writes a complete `result.json` that preserves every `output_contract` field.

The agent then grounds the plan in the real source files and re-audits.

## Files

```
SKILL.md                       workflow entry (valid YAML frontmatter)
scripts/optimizer.py           deterministic engine (stdlib only)
references/output-contract.md  result.json / plan.json schema
references/search-strategy.md  D1-D4 methods, reproducibility
references/validation-rules.md deterministic audit checks
references/evidence-and-safety.md evidence status + safety boundary
examples/case.example.json     complete illustrative input
examples/minimal-example.md    one call + illustrative output
tests/test_optimizer.py        10 regression tests
SUBMISSION.md                  好任务 / 好作品 / 好效果
GITHUB_URL.txt                 public作品链接
```

## Install / run

The platform installs the Skill at `/skills/weekly-skill`. Standard library only,
Python 3. At runtime:

```bash
python3 /skills/weekly-skill/scripts/optimizer.py run \
  --case /input/case.json --work /app/work --output /app/output
```

The recommended flow (see SKILL.md steps 0–5) is `inspect` → `optimize` → ground
`plan.json` in real material → `audit` → `finalize` → `verify`. `run` chains
preflight→optimize→audit→finalize; with no plan.json it writes only a source-derived
scaffold with judgment fields left empty and `status=partial` — never a finished plan.

All commands: `inspect` (report real case.json fields), `optimize`
(`--strategy exhaustive|staged`), `audit` (recompute arithmetic, check six elements),
`finalize` (assemble result.json preserving every original output_contract field),
`verify` (delivery check), `preflight`, `run`.

The helper only reads fields that actually exist in the real case.json and never
invents a scientific value. The agent is responsible for grounding every judgment
field in the real input material; if the helper is unavailable, follow SKILL.md manually.

## Verify locally

```bash
python3 tests/test_optimizer.py     # expect 10/10 passed
```

## Design rationale

See `SUBMISSION.md` for the full analysis of the prior task's strengths and
weaknesses, how this new work differs, and how each of the 5 breakthrough
directions and 5 scoring dimensions is covered.
