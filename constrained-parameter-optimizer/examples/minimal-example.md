# Minimal call example (illustrative only)

This is an interface demonstration. All numbers below are **synthetic placeholders**
invented only to show the call shape. They are **not** a formal case answer,
whiteboard result, real quote, or approved protocol. At evaluation time read the
real `/input/case.json` as-is — do not assume these field names or values.

Always inspect the real contract first:

```bash
python3 /skills/weekly-skill/scripts/optimizer.py inspect --case /input/case.json
```

## Input (`case.json`, abbreviated)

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

## Call

```bash
python3 /skills/weekly-skill/scripts/optimizer.py run \
  --case /input/case.json --work /app/work --output /app/output
```

## Illustrative output (`result.json`, excerpt)

```json
{
  "case_id": "demo-001",
  "status": "complete",
  "selected_point": {"parameters": {"temperature": 80, "n": 3},
                     "metrics": {"cost": 700.0}},
  "search": {"evaluated_points": 12, "feasible_points": 12,
             "stop_criterion": "all finite-domain points evaluated"},
  "plan": {"hypothesis": "...", "variables": [], "controls": [], "risks": []},
  "validation": {"valid": true, "issues": []},
  "uncertainty": []
}
```

The full plan is enriched by the agent from the real source files before the
final `audit` + `finalize`. See `case.example.json` for a complete input.
