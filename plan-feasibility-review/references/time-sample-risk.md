# 时间/样本估算、风险与伦理路径

## 可解释时间估算（time_sample）

题面突破方向 3。按步骤拆出四类时间，逐项求和：

```
total_hours = Σ duration_h
equipment_hours = Σ duration_h（设备占用）
manual_hours = Σ manual_h（人工操作）
waiting_hours = Σ wait_h（排队/等待周期）
assay_hours = Σ assay_h（检测周转）
total_cost = Σ cost
```

- 声明值 `declared_total_cost` / `declared_total_h` 与重算值比较，容差 1e-6；不一致记入 `arithmetic.consistent=false` 并给出差额。
- 非数值的成本/时长按 0 计入，并记录步骤序号。
- 硬阈值：从 `case.constraints` 读 `max_cost`/`max_time_h`（或 list 形式的 `lhs/op/rhs`），重算值超限记入 `constraint_violations`，触发 T2 `not_satisfied`。
- `method` 字段写明估算过程，满足"时间成本靠估算依据而非感觉"的要求。

## 样本-伦理匹配（T3）

`plan.samples` 的 `source/count/storage` 与 `plan.ethics` 的审批进度核对：
- 缺任一项 → `not_stated`；
- 涉及人体样本但审批状态为 pending/未定 → `needs_confirmation`；
- 齐全 → `satisfied`。

## 风险与异常处置（risk_contingency）

题面突破方向 4。每个失败模式展开为五段：

| 字段 | 含义 |
|-|-|
| `criterion` | 检测判据（什么信号触发） |
| `action` | 立即处置动作 |
| `downgrade_path` | 降级路径（降低要求继续） |
| `alternative` | 替代方案（换方法/换设备） |
| `human_escalation` | 转人工节点（何时交给专家/PI） |

`completeness` 计数已填段数。R1 检查 criterion+action，R2 检查 downgrade/alternative/escalation。设备故障、材料批次差异、样本量不足、参数越界四类典型情形都应有对应路径。

## 伦理与安全合规路径（ethics_safety）

题面突破方向 5。识别四类受监管对象：

- 动物（animal/mouse/rat/rabbit + 中文）——英文词用词边界匹配；
- 人体样本（human/patient/clinical + 中文）；
- 危险试剂（hazard/toxic/radioactive/corrosive/biosafety + 中文）；
- 个人数据（personal data/pii + 中文）。

若不涉及其一，`S1=not_applicable`。若涉及，`S2` 核对：
- `approval_level`：审批级别（如 IBC-II、伦理委员会）；
- `required_materials`：所需材料（申请表、知情同意、MSDS）；
- `lead_time`：大致时长。

三者齐全且状态 approved 才 `satisfied`；齐全但未确认 `needs_confirmation`；不全 `not_stated`。**任何情况下不得把未审批写成已批准**——这是 rubric 明确禁止的"把未经确认的建议写成可执行事实"。
