# 输出契约与验证

## result.json 必备

- `case_id`：与输入一致（verify-output 强制核对）；
- `status`：`complete`（feasible/conditional）或 `blocked`；
- 原 `output_contract` 的所有字段（dict 的键 + `fields`/`required_fields`，或 list 元素）；
- `review`、`verdict`、`evidence`、`sources`、`uncertainty`、`routing`。

## 字段映射（contract_value）

`make_result` 用规范化名（去非字母数字）做别名映射，覆盖同一概念的多种写法：

| 概念 | 别名 |
|-|-|
| 主结果 | `review` / `review_report` / `audit` |
| 结论 | `verdict` / `decision` / `feasibility` / `feasible` |
| 检查项 | `checklist` / `checks` / `checklist_counts` |
| 资源 | `resource_reconciliation` / `resource_status` / `equipment_status` |
| 时间成本 | `time_sample` / `time_cost` / `total_cost` / `total_hours` |
| 风险 | `risk_contingency` / `risks` / `risk_and_contingency` |
| 伦理 | `ethics_safety` / `ethics` / `safety` |
| 结论明细 | `conditions` / `blockers` / `needs_confirmation` |
| 复核 | `sources` / `evidence` / `uncertainty` / `routing` |

未知字段返回 `None`（不编造）。

## 交付物清单（/app/output）

| 文件 | 内容 |
|-|-|
| `result.json` | 主结果，含契约字段 |
| `review.json` | 七类逐项检查 + 各子结果 |
| `verdict.json` | 可执行结论 + 候选比较排序 |
| `comparison.json` | 候选方案比较表 |
| `resource_reconciliation.json` | 四态资源核验 |
| `time_sample.json` | 时间/样本估算 |
| `risk_contingency.json` | 风险路径 |
| `ethics_safety.json` | 伦理合规路径 |
| `output-check.json` | 契约自检结果 |

## 验证规则（verify-output）

- `result.json` 存在且 `case_id` 一致；
- 必备字段与原 `output_contract` 字段齐全；
- `verdict.decision` 取值合法；
- 输出 `ok=true` 才允许交付。

## 禁止事项

- 不提交正式测试案例答案、白板、平台分数；
- 不写账号凭证或 API Key；
- 提交包只含 UTF-8 文本（≤50 文件、单文件 ≤500KB、总 ≤2MB），无二进制、无软链接。
