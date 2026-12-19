# Constrained Parameter Optimizer v1.1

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
4. searches by exhaustive or staged strategy with **real per-round records** and
   an explicit stop criterion,
5. ranks by declared objectives, keeps a minimal-change alternative and a Pareto
   frontier, compares all versioned candidate plans, and emits a same-caliber
   internal `comparison_evidence`,
6. writes a `/app/output/result.json` that preserves every `output_contract` field plus
   `provenance`, `field_mapping` and honest status (`complete`/`partial`/
   `blocked`/`material_unreadable`).

The agent grounds the plan in the real source files. The engine **never** writes
`/app/work/plan.json` and never claims `complete` without an Agent-supplied grounded plan
that passes `audit`.

## Files

```
SKILL.md                       workflow entry (valid YAML frontmatter)
scripts/optimizer.py           deterministic engine (stdlib only)
references/output-contract.md  result.json / plan.json schema
references/search-strategy.md  D1-D4 methods, real rounds, reproducibility
references/validation-rules.md what the script checks vs agent/QA checks
references/evidence-and-safety.md evidence status + safety boundary
examples/case.example.json     complete illustrative input
examples/minimal-example.md    authoritative sequence + illustrative plan/output
tests/test_optimizer.py        18 regression tests
SUBMISSION.md                  好任务 / 好作品 / 好效果
GITHUB_URL.txt                 public link
```

## Install / run

The platform installs the Skill at `/skills/weekly-skill`. Standard library only,
Python 3. There is one authoritative sequence (see SKILL.md section 5):

```bash
python3 /skills/weekly-skill/scripts/optimizer.py inspect   --case /input/case.json
python3 /skills/weekly-skill/scripts/optimizer.py preflight --case /input/case.json --work /app/work
# Agent reads the real material and writes /app/work/plan.json here
python3 /skills/weekly-skill/scripts/optimizer.py optimize --case /input/case.json --work /app/work
python3 /skills/weekly-skill/scripts/optimizer.py audit    --case /input/case.json --work /app/work
python3 /skills/weekly-skill/scripts/optimizer.py finalize --case /input/case.json --work /app/work --output /app/output
python3 /skills/weekly-skill/scripts/optimizer.py verify   --case /input/case.json --result /app/output/result.json
```

All 7 subcommands are: **`inspect`, `verify`, `preflight`, `optimize`, `audit`,
`finalize`, `run`**. `run` is a convenience chain (`preflight → optimize → audit → finalize`);
without an Agent-supplied `/app/work/plan.json` it writes `/app/work/grounding_required.json` and a
`status:"partial"` skeleton (`grounding_pending: true`), never a fabricated plan
or `complete`.

The helper only reads fields that actually exist in the real case.json and never
invents a value for a field it cannot read. `inspect` uses `contract_fields()`
so bare lists, `fields`, `schema.properties`, etc. are all recognised; an empty
contract is an explicit error, never a false-success. The agent is responsible
for grounding every field in the real input material; if the helper is
unavailable, follow SKILL.md manually.

## Verify locally

```bash
python3 tests/test_optimizer.py     # expect 18/18 passed
```

## Design rationale

See `SUBMISSION.md` for the full analysis: the three judging criteria, the five
breakthrough directions, the five scoring dimensions, and the same-caliber
internal-comparison design used for verifiable evidence.
