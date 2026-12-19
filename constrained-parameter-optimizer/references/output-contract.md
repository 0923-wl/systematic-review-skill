# Output contract — the real one comes from case.json

## Golden rule

The authoritative field list for `/app/output/result.json` is the `output_contract` block
inside the **real** `/input/case.json`. Read it with:

```bash
python3 /skills/weekly-skill/scripts/optimizer.py inspect --case /input/case.json
```

Copy every declared field name verbatim (name, level, type), add `case_id`, and
fill each field from the real material. Never invent a field name, never rename,
never delete. Any field list in this directory is only an illustration of a
possible shape — it is NOT the contract of the case you are solving.

## Paths

- Real input: `/input/case.json`, `/input/task.md`, plus the real materials under `/input`.
- Work: `/app/work`; final output: `/app/output`; primary result: `/app/output/result.json`.
- Skill install path: `/skills/weekly-skill`; helper: `/skills/weekly-skill/scripts/optimizer.py`.

## result.json — what must be true

1. Every field declared in the real `output_contract` is present, unchanged.
2. `case_id` is copied verbatim from the case.
3. `status` is one of `complete` / `partial` / `blocked`, and honest.
4. The three required content blocks are present (the task statement's exact wording):
   - **实验方案** — 假设、变量、对照、步骤、参数、资源、判读标准；
   - **依据与风险** — 文献/设备/历史记录依据，风险和异常处置；
   - **确认项** — 安全、伦理、设备可用性、专家确认项。
5. `sources` / `evidence` carry a real file + locator; `uncertainty` and `changes`
   are present; facts, calculations, design assumptions and to-be-confirmed items
   are separated.

A field the real case declares but the material cannot support is written as a
`null` placeholder **and explained in `uncertainty`/`changes`** — never filled
with a guessed number. Verify with:

```bash
python3 /skills/weekly-skill/scripts/optimizer.py verify --case /input/case.json --result /app/output/result.json
```

`verify` only checks presence and honesty; it never fabricates a value.

## Optional helper fields (only if the real case has such fields)

When the case genuinely provides finite domains / constraints / objectives, the
helper can attach extra evidence such as `selected_point`, `search`,
`feasible_domain`, `pareto_frontier`, `candidate_comparison`, `validation`/`audit`,
`conflicts`, `total_cost`, `total_duration_h`, `counts`. These are additive
evidence, never a substitute for the declared contract fields, and must be
derived from the real case — not invented.

## Evidence status values

`observed_fact` (real file, located) · `derived` (arithmetic from case contract) ·
`design_assumption` (agent choice, labelled) · `needs_confirmation` (do not assert).

## Never submit

No formal case answers, whiteboard, platform scores, credentials, API keys,
private paths, or binary office/pdf documents in the text submission package.
Numbers in `examples/` are synthetic placeholders, not real data.
