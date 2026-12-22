# 硬约束台账、样本核算与证据分类（v3 高分方法）

这三项把"审查是否落到原文、是否与硬阈值一致、是否可独立复核"从文字判断变成可核对的结构。

## 1. 逐条硬约束台账（hard_constraint_ledger）

对 `case.constraints` 的每一条，输出一行：

| 字段 | 含义 |
|-|-|
| `name` / `metric` | 约束名与要核对的度量（total_cost/total_hours/independent_n 等） |
| `computed_value` | 从步骤与样本**原始量重算**的值，不抄方案的声明值 |
| `limit` / `op` / `unit` | 阈值、比较符、单位 |
| `signed_margin` | 通过方向的余量：`<=` 为 limit−value，`>=` 为 value−limit；负值=越界 |
| `decision` | pass / fail / unknown；unknown 不冒充通过 |
| `source` / `locator` | 约束来源与实际核对路径 |

**判定规则**：
- 硬可行性优先于科学合理性——`fail` 的硬阈值直接构成阻塞（`decide_verdict` 将其计入 blockers）；
- 零 margin 遇严格不等号按 fail 处理，用返回的 `decision` 而非自行推断；
- 值无法从原始量确定时记 `unknown`，写明缺哪个材料，不写"通过"；
- 单位先统一再比较；换算不改变物理量。

`constraints` 既支持 dict（`max_cost`/`budget`/`max_time_h`/`deadline_h`/`min_samples`/`max_samples`），也支持 list of `{lhs, op, rhs, unit, source}`。

## 2. 样本核算（sample_accounting）

- `independent_n` = 处理组数 × 每组独立单元数 + 对照单元数；声明样本数存在时两者必须一致，否则标注不一致。
- `technical_readings`（技术读数/重复测量）与 `independent_n` 分开；`total_readings = independent_n × technical_readings`。
- **技术重复不得当作独立 n**——这是把"样本量看着够"误判为"统计功效够"的常见错误。
- 样本来源、保存条件、伦理审批进度三者匹配性由 T3 检查项判定；样本不足或审批未完成是阻塞/待确认。

## 3. 确认项绑定（confirmation_bindings）

每个安全/伦理/设备可用性/专家确认项输出：
- `status`：approved / confirmed / needs_confirmation / not_applicable；
- `affected_steps`：通过关键词匹配到的步骤序号；
- `clearance_condition`：解除该确认所需的具体材料或动作；
- `executable`：仅 approved/confirmed/not_applicable 为真。

未确认的项不得写成可执行事实；设备"需采购"是货期条件，"不具备"是要么外协要么阻塞。

## 4. 证据台账（evidence_ledger）与失败见证（infeasibility_witness）

每条判断的证据按 `kind` 分类：
- `source_fact`：方案/材料原文逐字摘录；
- `assumption`：场景假设（如模拟价格、预约窗口）——不是真实报价或已批复；
- `calculation`：从原始量重算的数值；
- `confirmation`：伦理/安全/审批等确认状态。

每条附 `extraction_uncertainty`（是否逐字、是否需 OCR/推断）。这样"依据与风险可复核"可被独立验证。

当结论为 `blocked/infeasible` 时，`infeasibility_witness` 给出**具体失败点**（重算值、失败约束、失败检查项），并声明：这是给定输入与硬阈值下的见证，不等于科学上绝对不可行；修复失败约束后可重新审查。这既满足"结论可执行"，又避免把算术不可行夸大成科学定论。

## 5. 与既有检查项的关系

| 能力 | 落点 | 影响的检查项 |
|-|-|-|
| 硬约束台账 | `hard_constraint_ledger` | T2（超阈值 → not_satisfied），并直接计入 verdict |
| 样本核算 | `sample_accounting` | T3（样本-伦理匹配） |
| 确认项绑定 | `confirmation_bindings` | E3、S2 |
| 证据台账 | `evidence_ledger` | 全部检查项的可核验性 |
| 失败见证 | `infeasibility_witness` | verdict（阻塞时） |
