# Output contract

## Paths

- Work: `/app/work`; final output: `/app/output`; primary result: `/app/output/result.json`.
- Skill install path: `/skills/weekly-skill`; engine: `/skills/weekly-skill/scripts/optimizer.py`.

## result.json

`finalize` preserves **every** first-level field declared in the case's
`output_contract.fields` (never delete or rename), then adds:

- `case_id` — copied verbatim from `/input/case.json`.
- `status` — `complete` / `partial` / `blocked`.
- `valid` — audit passed with no issues.
- `plan` and `experiment_plan` — the full structured plan.
- `selected_point`, `selected_plan` — the chosen feasible parameter point.
- `optimization`, `search`, `feasible_domain`, `pareto_frontier` — the search record.
- `candidate_comparison`, `conflicts`, `hard_threshold_report`.
- `validation`, `audit` — deterministic checks.
- `evidence`, `sources`, `uncertainty`, `changes`, `routing`.
- `quality_gates`, `judgment_criteria`, `total_cost`, `total_duration_h`, `counts`.

If `output_contract.fields` lists a field not produced by the engine, it is
still emitted (value `null`) so the key is never missing. Never fabricate its value.

## plan.json minimal structure

```json
{
  "case_id": "...",
  "hypothesis": "testable statement",
  "variables": [{"name":"T","kind":"independent","operational_definition":"...",
                 "unit":"C","measurement":"...","range":"80-150","evidence_refs":["E1"]}],
  "parameters": [{"name":"T","value":120,"unit":"C","min":80,"max":150,
                  "source":"finite domain","basis":"furnace manual"}],
  "steps": [{"name":"anneal","equipment_id":"tube_furnace","duration_h":4,
             "cost":400,"source_refs":["E2"]}],
  "controls": [{"type":"positive","purpose":"exclude false negative","level_or_dose":"..."}],
  "resources": {},
  "risks": [{"failure_mode":"...","criterion":"...","action":"...",
             "stop_loss":"...","alternative":"..."}],
  "evidence": [{"id":"E1","source":"paper.pdf","locator":"p.3 Table 1",
                "quote":"...","claim":"...","status":"observed_fact"}],
  "confirmations": {"safety":{"status":"needs_confirmation"},
                    "ethics":{"status":"not_applicable"},
                    "equipment_availability":{"status":"needs_confirmation"},
                    "expert_review":{"status":"needs_confirmation"}},
  "assumptions": [], "changes": []
}
```

## Evidence status values

`observed_fact` (real file, located) · `derived` (arithmetic from case contract) ·
`design_assumption` (agent choice, labelled) · `needs_confirmation` (do not assert).

## Never submit

No formal case answers, whiteboard, platform scores, credentials, API keys,
private paths, or binary office/pdf documents in the text submission package.
