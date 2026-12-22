# 工作流与触发

## 何时触发本 Skill

用户/评测 Agent 遇到"审查一份实验方案能不能开工""设备/材料/时间/样本/伦理是否到位""比较几个候选方案哪个可行""给出有条件可行的结论"时使用。不用于写方案、文献综述、数据建模或替代正式安全/伦理审批。

## 一次完整审查

```
preflight → all(=review+verdict+result+verify) → 用真实材料补证据 → 复核 → 交付
```

1. **preflight**：读 case/task，列材料、契约、候选数、检查类别；记缺失。
2. **all**：确定性骨架跑完，先落一份合法 result.json。
3. **补证据**：脚本已在 `review` 阶段自动为每项绑定逐字 `evidence_quote`（从 case/plan 原文提取）与 `evidence_locator`；Agent 再实际打开 PDF/手册/采购记录/审批表，按页/章节补充更细的证据，核对四态、时间分解、风险路径、伦理路径。缺失字段保持 quote 为空、`verifiable=false`，不得补写不存在的内容。
   - 额外核对 v3 三个台账：`hard_constraint_ledger.json` 的 signed_margin（负值是硬阻塞、unknown 需补材料）、`sample_accounting.json` 的独立重复 vs 技术读数、`confirmation_bindings.json` 的解除条件。证据分类见 `evidence_ledger.json`（见 [hard-constraints-and-ledger.md](hard-constraints-and-ledger.md)）。
4. **复核**：读 verdict.json 的 `plan_comparison` 与 `recommended_plan/rejection_reasons`，确认选中方案；阻塞时读 `infeasibility_witness`（具体失败点+失败约束）；重跑 result + verify-output。
5. **交付**：确认 output-check.json ok=true，且 `evidence_coverage` 显示足够比例的检查项可复核。

## 审查对象选择

`--plan` > `/app/work/plan.json` > 第一个候选方案。要审查别的候选：把该候选完整 dict 写入 plan.json 再跑。脚本对 `candidate_plans` 全部做同规则审查并比较排序，比较口径固定、可复跑。

## 版本与可追溯

- 脚本 `VERSION` 写入每个产物；
- 每条检查项带 `locator`、`criterion_source`、`evidence_quote`、`evidence_locator`、`verifiable`；
- 硬阈值逐条带 `computed_value/limit/unit/signed_margin/decision/source`（hard_constraint_ledger），样本分独立重复与技术读数，确认项绑定步骤与解除条件；
- `result.evidence_ledger` 按 source_fact/assumption/calculation/confirmation 分类证据并标注提取不确定性；`result.infeasibility_witness` 在阻塞时给具体失败点；
- `result.changes` 逐条记录确定性核对动作，`result.evidence_coverage` 报告证据覆盖率；
- 顶层 `decision/feasibility/recommended_plan/rejection_reasons` 与 `verdict` 一致，`result.routing` 汇总决策、确认项、冲突、不确定性；
- 同一 `case.json` + 同一 `plan` 必得同一 `review`（确定性）。

## 预算

遵守 900 秒 / 64 请求 / 16384 tokens。优先保证第 2 步合法 result 落盘，再增量改进。部分结果必须写明限制，不得冒充完整审查。
