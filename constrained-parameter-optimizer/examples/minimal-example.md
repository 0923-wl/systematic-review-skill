# Minimal call example (illustrative only)

This is an interface demonstration. All numbers below are **synthetic placeholders**
invented only to show the call shape. They are **not** a formal case answer,
whiteboard result, real quote, or approved protocol. At evaluation time read the
real `/input/case.json` as-is — do not assume these field names or values.

Always inspect the real contract first:

```bash
python3 /skills/weekly-skill/scripts/optimizer.py inspect --case /input/case.json
```

## Input (`/input/case.json`, abbreviated)

```json
{
  "case_id": "demo-001",
  "goal": "Choose annealing temperature and sample count within budget",
  "constraints": {"max_cost": 5000, "max_time_h": 80},
  "resources": {"furnace": {"cost": 400, "duration_h": 4}},
  "parameter_domains": {"temperature": {"unit":"C","min":80,"max":150},
                        "n": {"min":3,"max":5}},
  "domains": {"temperature": {"allowed":[80,100,120,150]}, "n": {"allowed":[3,4,5]}},
  "constants": {"budget":5000,"max_temp":150,"unit_cost":100,"setup_cost":400},
  "derived": [{"name":"cost","expr":"setup_cost + n*unit_cost"}],
  "constraints_list": [
    {"lhs":"temperature","op":"<=","rhs":"max_temp"},
    {"lhs":"cost","op":"<=","rhs":"budget"}
  ],
  "objectives": ["cost"],
  "output_contract": {"fields":["case_id","status","plan","validation","uncertainty"]}
}
```

## Call — the one authoritative sequence

`run` is a convenience wrapper. It never writes `/app/work/plan.json` by itself; without an
Agent-supplied plan it stops at a `partial` skeleton plus `/app/work/grounding_required.json`.
For a real case follow the full sequence:

```bash
python3 /skills/weekly-skill/scripts/optimizer.py inspect   --case /input/case.json
python3 /skills/weekly-skill/scripts/optimizer.py preflight --case /input/case.json --work /app/work
# Agent reads the real PDFs/manuals, then writes /app/work/plan.json (non-empty, source-located)
python3 /skills/weekly-skill/scripts/optimizer.py optimize  --case /input/case.json --work /app/work
python3 /skills/weekly-skill/scripts/optimizer.py audit     --case /input/case.json --work /app/work
python3 /skills/weekly-skill/scripts/optimizer.py finalize  --case /input/case.json --work /app/work --output /app/output
python3 /skills/weekly-skill/scripts/optimizer.py verify    --case /input/case.json --result /app/output/result.json
```

## Illustrative plan skeleton (`/app/work/plan.json`, excerpt)

Non-empty, with source locators, so it demonstrates a grounded plan rather than
an empty shell. Values are still synthetic placeholders.

```json
{
  "case_id": "demo-001",
  "hypothesis": "Within the finite domain, the cost formula setup_cost + n*unit_cost makes n=3 the lowest-cost feasible setting under budget",
  "variables": [
    {"name":"temperature","kind":"independent","operational_definition":"furnace setpoint in C",
     "unit":"C","measurement":"furnace controller readout","range":"80..150",
     "evidence_refs":["E1"]},
    {"name":"n","kind":"independent","operational_definition":"sample count",
     "unit":"count","measurement":"lab batch sheet","range":"3..5","evidence_refs":["E1"]}
  ],
  "response_metrics": [
    {"name":"cost","unit":"budget units","definition":"setup_cost + n*unit_cost",
     "measurement":"recomputed from case.json resource contract",
     "acceptable_variation":"0 (deterministic arithmetic)",
     "proxy_method":"empirical rule from organizer scenario contract",
     "uncertainty":"price is a scenario input, not a measured quote",
     "source_refs":["E1"]}
  ],
  "parameters": [
    {"name":"temperature","value":80,"unit":"C","source":"E1 furnace manual p.2",
     "allowed_interval":[80,100,120,150],"out_of_range_action":"reject and report blocked"},
    {"name":"n","value":3,"unit":"count","source":"E1 batch sheet Table 1",
     "allowed_interval":[3,4,5],"out_of_range_action":"clamp to nearest allowed then flag"}
  ],
  "steps": [
    {"name":"anneal","equipment_id":"furnace","reagent":"n/a",
     "duration_h":4,"cost":400,"source_refs":["E1"]}
  ],
  "controls": [
    {"type":"baseline","purpose":"reference without annealing","level_or_dose":"0 h"}
  ],
  "judgment_criteria": {
    "response_metric_definition":"cost = setup_cost + n*unit_cost",
    "acceptable_variation":"0 (deterministic)","success_rule":"cost <= 5000",
    "verification_method":"recompute from case.json and compare to budget with signed margin"
  },
  "constraints_material": [
    {"name":"temperature","min":80,"max":150,"source":"furnace_manual.pdf","locator":"p.2 Table 1"}
  ],
  "risks": [
    {"failure_mode":"cost exceeds budget","criterion":"signed margin < 0",
     "action":"reduce n or stop","stop_loss":"halt","alternative":"revise resource contract"}
  ],
  "confirmations": {
    "safety":{"status":"needs_confirmation"},
    "ethics":{"status":"needs_confirmation"},
    "equipment_availability":{"status":"needs_confirmation"},
    "expert_review":{"status":"needs_confirmation"}
  },
  "evidence": [
    {"id":"E1","source":"furnace_manual.pdf","locator":"p.2 Table 1",
     "quote":"max continuous temperature 150 C","claim":"temperature <= 150 C",
     "status":"observed_fact"}
  ],
  "sources": [{"id":"E1","source":"furnace_manual.pdf","locator":"p.2 Table 1"}],
  "assumptions": [],
  "changes": []
}
```

## Illustrative output (`/app/output/result.json`, excerpt)

```json
{
  "case_id": "demo-001",
  "status": "complete",
  "grounding_pending": false,
  "selected_point": {"parameters": {"temperature": 80, "n": 3},
                     "metrics": {"cost": 700.0}},
  "search": {"strategy": "exhaustive", "evaluated_points": 12, "feasible_points": 12,
             "rounds": [{"round": 1, "phase": "exhaustive", "evaluated": 12,
                         "added_points": ["..."]}],
             "stop_criterion": "all finite-domain points evaluated"},
  "comparison_evidence": {"scope": "same case, same caliber; internal comparison only",
                          "claim_boundary": "not a platform whiteboard; not a claim about the base Agent"},
  "provenance": {"case_id": "demo-001", "engine_version": "1.1.0"},
  "field_mapping": {"entries": {"plan": {"source": "agent-supplied plan"}}},
  "plan": {
    "hypothesis": "Within the finite domain, n=3 is the lowest-cost feasible setting under budget",
    "variables": [{"name":"n","kind":"independent","measurement":"lab batch sheet",
                   "range":"3..5","evidence_refs":["E1"]}],
    "controls": [{"type":"baseline","purpose":"reference without annealing","level_or_dose":"0 h"}],
    "risks": [{"failure_mode":"cost exceeds budget","criterion":"signed margin < 0",
               "action":"reduce n or stop","stop_loss":"halt","alternative":"revise contract"}],
    "evidence": [{"id":"E1","source":"furnace_manual.pdf","locator":"p.2 Table 1",
                  "claim":"temperature <= 150 C","status":"observed_fact"}]
  },
  "validation": {"valid": true, "issues": []},
  "uncertainty": []
}
```

The `plan` excerpt above is abbreviated only for this document; the real
`/app/output/result.json` carries the full Agent-written plan. `examples/case.example.json` is a
complete illustrative input.
