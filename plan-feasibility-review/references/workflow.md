# 工作流与触发

## 何时触发本 Skill

用户/评测 Agent 遇到"审查一份实验方案能不能开工""设备/材料/时间/样本/伦理是否到位""比较几个候选方案哪个可行""给出有条件可行的结论"时使用。不用于写方案、文献综述、数据建模或替代正式安全/伦理审批。

## 一次完整审查

```
preflight → all(=review+verdict+result+verify) → 用真实材料补证据 → 复核 → 交付
```

1. **preflight**：读 case/task，列材料、契约、候选数、检查类别；记缺失。
2. **all**：确定性骨架跑完，先落一份合法 result.json。
3. **补证据**：Agent 实际打开 PDF/手册/采购记录/审批表，按页/章节定位，更新 evidence.json 与检查项 evidence_quote/criterion_source；核对四态、时间分解、风险路径、伦理路径。
4. **复核**：读 verdict.json 的 plan_comparison，确认选中方案；重跑 result + verify-output。
5. **交付**：确认 output-check.json ok=true。

## 审查对象选择

`--plan` > `/app/work/plan.json` > 第一个候选方案。要审查别的候选：把该候选完整 dict 写入 plan.json 再跑。脚本对 `candidate_plans` 全部做同规则审查并比较排序，比较口径固定、可复跑。

## 版本与可追溯

- 脚本 `VERSION` 写入每个产物；
- 每条检查项带 `locator` 与 `criterion_source`；
- `result.routing` 汇总决策、确认项、冲突、不确定性；
- 同一 `case.json` + 同一 `plan` 必得同一 `review`（确定性）。

## 预算

遵守 900 秒 / 64 请求 / 16384 tokens。优先保证第 2 步合法 result 落盘，再增量改进。部分结果必须写明限制，不得冒充完整审查。
