# Evidence and safety boundaries

## Ground truth

The actual `/input/case.json`, `/input/task.md` and provided files are the factual basis.
Do not reconstruct content from a wrong domain label or from memory. Open the
real PDF/manual/table/image, locate the evidence (page, section, table, figure,
field) and quote it.

## Evidence item

```json
{"id":"E1","source":"furnace_manual.pdf","locator":"p.4 §2.1 Table 1",
 "quote":"Max continuous temperature 150 C","claim":"T must be <=150 C",
 "status":"observed_fact"}
```

Status must be one of:

- `observed_fact` — directly read from a real file with a locator and quote.
- `derived` — arithmetic produced by the engine from the case contract; the
  formula is the quote (e.g. `setup_cost + n*unit_cost`).
- `design_assumption` — an agent design choice, explicitly labelled.
- `needs_confirmation` — not verified; must not be written as executable fact.

## Safety / ethics / authority

- Resource prices, booking windows and capacities are **organizer scenario
  inputs** for planning, not real vendor quotes. Say so in the plan.
- A planning scenario is not an approved protocol, a safety sign-off or a
  measured future response. Safety, ethics, equipment availability and expert
  review are `needs_confirmation` unless a real owner/evidence is present.
- If the target conflicts with a material limit (e.g. target temperature above
  material tolerance), report `blocked` or `partial` with the exact bound; do
  not silently clamp and claim success.

## What must never appear

Platform scores, whiteboard answers, formal test answers, credentials, API
keys, private local paths, or binary office/pdf files in the text submission.
