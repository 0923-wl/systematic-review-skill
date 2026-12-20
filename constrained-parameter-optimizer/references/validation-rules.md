# Deterministic validation rules

The auditor (`optimizer.py audit`) performs only checkable validation. Scientific
judgement stays with the agent and must be located in real evidence.

1. **Six elements** — `hypothesis`, `variables`, `steps`, `controls`,
   `parameters`, `resources`, `risks` non-empty. Missing = issue.
2. **Controls** — all `required_controls` types present (aliases normalised:
   空白/blank, 阴性/negative, 阳性/positive, 剂量/dose, 基线/baseline). Each has
   `purpose`; blank-only triggers a warning; `level_or_dose` recommended.
3. **Domains** — parameter name matched exactly first, then case-insensitive
   underscore-insensitive fallback. With `allowed`, value must be in the set;
   else `min <= value <= max`. `source`/`basis` required.
4. **Arithmetic** — cost and duration recomputed from steps (Decimal). Declared
   vs recomputed mismatch = issue. Exceeding budget/time = issue. Non-numeric
   = issue (treated as 0 so audit continues).
5. **Search evidence** — evaluated points, feasible count, stop criterion and
   Pareto frontier must be recorded. A `complete` claim without a search record
   is not credible.
6. **Risks** — `failure_mode → criterion → action → stop_loss → alternative`;
   the last two are warnings if absent.
7. **Evidence** — at least one entry with `source`, `locator`, `claim`;
   `quote` required for `observed_fact`. Refs from variables/steps/controls/
   risks must resolve. Unconfirmed facts must not be labelled `observed_fact`.
8. **Confirmations** — safety, ethics, equipment availability, expert review
   explicit; `confirmed` needs evidence or an owner.
9. **Revisions** — if a baseline exists, `changes[]` with `field`, `from`, `to`,
   `reason`, ideally `impact_on_scope`. Never delete a needed control to pass
   the budget.
10. **Exception handling** — no feasible point ⇒ status `blocked` with
    constraint-violation counts; derivation failure ⇒ point excluded; unreadable
    material ⇒ `material_unreadable`; never fabricate.

## Status semantics

- `complete` — feasible point selected, audit has no issues, contract intact.
- `partial` — usable artefact exists but issues or unconfirmed items remain.
- `blocked` — hard constraints conflict under the given contract; no valid plan.
