---
name: experimental-plan-architect
description: "Generate, compare and revise checkable experimental plans from scientific materials and explicit resource contracts. Use for 实验方案, 实验设计, 方案优化, protocol design, DOE, 排期, 成本估算, parameter-domain validation and risk planning. Not for literature review, data modelling, paper writing, or replacing safety/ethics review."
---

# Experimental Plan Architect

把研究目标变成实验人员能排期、能执行、能被同行复核的方案。**不要输出教科书式目录**：每个概念必须落成一个可检验假设、一个可测量变量、一个有目的的对照、一个绑定设备/试剂/参数的步骤，以及一个明确的失败判据和止损点。

## 适用范围

- 输入：`/input/case.json`、`/input/task.md`，以及题目提供的论文、说明、表格、资源/价格/预约合同等真实材料。
- 输出：`/app/output/result.json`，以及 `plan.json`、`validation.json`、`comparison.csv`、`audit.json` 等可核验记录。
- 场景：源材料驱动的方案生成、候选方案比较、预算/采购/排期修订、参数有限域校验、风险和异常处理。
- 不适用：文献综述、统计分析建模、论文写作、替代安全/伦理审批。

## 核心原则

1. **事实来自材料**：先实际打开 `/input/case.json`、`task.md` 和题目给出的文件；PDF/图片用可用工具读取。不得根据领域标签补造数据。
2. **合同数字原样使用**：预算、单价、库存、预约窗口、设备容量、参数域、评分硬阈值一律来自案例；不要把示例值当事实。
3. **区分四类信息**：`observed_fact`（材料明确给出）、`derived`（由合同数字计算）、`design_assumption`（方案假设）、`needs_confirmation`（安全/伦理/设备可用/专家判断）。
4. **先验证再交付**：脚本计算的算术、参数域、对照覆盖、排期和硬阈值检查未通过时，不得在 `result.json` 中写 `complete`。
5. **保留修订轨迹**：每个改动写清 `from`、`to`、`reason`、`evidence`、`impact_on_scope`。
6. **不伪造平台分数**：只提交实际运行结果与本 Skill 审计结果；不要编造 benchmark 分数或白板。

## 工作流（必须按顺序执行）

### 0. 预检输入

```bash
python3 /skills/weekly-skill/scripts/plan_audit.py preflight \
  --case /input/case.json --task /input/task.md --work /app/work
```

- 若 `case.json` 不存在或 JSON 无效，仍要生成 `preflight.json`，说明缺失项，再尽量从 `task.md` 提取信息。
- 记录实际输入文件名、case_id、output_contract 字段、材料清单与版本信息。
- 不要假设材料路径；若 `/input` 下有附带文件，按需读取。中文路径同样支持。

### 1. 材料证据抽取（Agent 做科学判断）

对每份材料抽取证据条目，写入 `/app/work/evidence.json`，格式见 `references/output-contract.md`：

```json
{"evidence":[{"id":"E1","source":"paper.pdf","locator":"p.3, Table 1","quote":"...","claim":"...","status":"observed_fact"}]}
```

- PDF/表格/图片必须读取真实内容；`locator` 要能精确定位页码、表名、图号或章节。
- 文献、手册、合同、历史记录分别标注；未找到证据时写 `status":"needs_confirmation"`，不要补造。
- 若案例自带 evidence 列表，优先保留原 ID 并合并抽取结果。

### 2. 生成或修订方案

在 `/app/work/plan.json` 写一个结构化方案。最少字段：

```text
case_id, goal, hypothesis, variables[], steps[], controls[], parameters[],
resources{}, schedule[], risks[], sources[], confirmations[], assumptions[], changes[]
```

关键硬性写法：

- `hypothesis`：必须可被数据支持或反驳，不得只是复述目标。
- `variables[]`：每条有 `name`、`kind`、`operational_definition`、`unit`、`measurement`、`range`、`evidence_refs`。
- `controls[]`：每条有 `type`、`purpose`（排除哪类混杂）、`level_or_dose`、`evidence_refs`。不得只有空白对照。
- `steps[]`：每条绑定 `equipment_id`、`duration_h`、`cost`、`reagents[]`、`parameters{}`、`source_refs`。
- `parameters[]`：每条有 `name`、`value`、`unit`、`min`、`max` 或 `allowed`、`source`、`basis`。
- `schedule[]`：每条有 `task_id`、`resource_id`、`start_h`、`end_h`、可选 `depends_on`。
- `risks[]`：每条有 `failure_mode`、`criterion`、`action`、`stop_loss`、`alternative`、`evidence_refs`。
- `confirmations[]`：至少覆盖 `safety`、`ethics`、`equipment_availability`、`expert_review`。

若案例提供 `candidate_plans` / `plans` / `versions`，不要只写自己的方案：把每个候选方案也交给审计器，用同一套规则比较。若提供 `baseline` / `original_plans`，给出最少字段修改的修订版，并保留 baseline 值。

### 3. 运行确定性审计

```bash
python3 /skills/weekly-skill/scripts/plan_audit.py audit \
  --case /input/case.json --plan /app/work/plan.json \
  --work /app/work --output /app/output
```

脚本会自动读取 `/app/work/evidence.json`、`/input/task.md` 中的材料引用，并输出：

- `/app/output/audit.json`：逐项检查、算术重算、硬阈值、证据覆盖、风险与确认项。
- `/app/output/validation.json`：生成方案与每个候选方案的 valid/issues/warnings/score。
- `/app/output/comparison.csv`：候选方案比较表。
- `/app/output/plan.json`：规范化后的方案。
- `/app/output/result.json`：最终状态、case_id、计数、来源、不确定性、变更记录和原 output_contract 字段。

命令退出码：`0` 表示无 issue；`2` 表示存在 issue（审计产物仍会生成，必须按 issue 修订）；`1` 表示输入/运行错误。

### 4. 修订循环（最多 3 轮，受 900s/64 请求预算约束）

1. 按 `audit.json` 中 `issues` 的 `check`、`path`、`detail` 定位问题。
2. 只改导致失败的最少字段；参数只能落在案例给定有限域内。
3. 每轮追加 `changes[]` 和 `revision_history`，不要覆盖历史。
4. 重跑审计。若仍失败，`status` 写 `partial`，并在 `result.json.routing.uncertainty` 明确列出未解决问题。
5. 如果预算/依赖不可满足，输出 `status":"blocked"`，指出冲突的硬约束；不要假装可执行。

### 5. 交付前自查

```bash
python3 /skills/weekly-skill/scripts/plan_audit.py verify-output \
  --output /app/output --case /input/case.json
```

确认：

- `result.json` 含 `case_id`，且保留原 `output_contract` 的所有字段。
- `audit.json` 中 `summary.issues == 0` 才能把 `status` 写成 `complete`。
- 所有输出均为 UTF-8 文本或题目允许的运行时产物；不提交二进制报告冒充文本交付。
- 若存在无法确认的安全/伦理/设备状态，保留在 `routing.needs_confirmation`。

## 审计器检查项

| 类别 | 检查 |
|-|-|
| 六要素 | hypothesis / variables / steps / controls / parameters / resources / risks 非空且有结构 |
| 变量 | 操作定义、单位、测量方式、范围、证据引用 |
| 对照 | 案例要求的对照类型全覆盖；每个对照写明排除的混杂；仅空白对照给出警告 |
| 参数 | value 在 min/max/allowed 有限域内；单位与依据不为空；来源可定位 |
| 算术 | 从步骤逐项重算 `total_cost` 与 `total_duration_h`；声明值与重算值必须一致 |
| 约束 | 预算、时间窗、样本量、预约窗口、设备容量、依赖、截止时间 |
| 风险 | failure_mode → criterion → action → stop_loss → alternative 完整 |
| 证据 | source/locator/quote 非空；未确认信息不得写成事实 |
| 修订 | baseline 与 revised 的字段差异、原因、影响范围、证据完整 |
| 输出契约 | 原 `output_contract` 字段保留；`case_id` 存在；状态与 issue 一致 |

## 异常处理

| 情况 | 处理 |
|-|-|
| `case.json` 缺资源合同 | 用占位步骤但给出 `resource_contract_missing` warning；不得声称可排期 |
| 参数无定义域 | 记 `domain_missing` warning；不得把模型推断值写成案例事实 |
| 候选方案缺字段 | 仍审计并排名，但标为 invalid，原因写清 |
| 成本/时长非数值 | 按 0 参与重算并记 `cost_type` / `duration_type` issue |
| 预算与时间窗冲突 | 在 `routing.conflicts` 写冲突约束；状态 `partial` 或 `blocked` |
| 依赖不可用 | 写 `blocked_by`，给出替代路径或需确认项 |
| PDF/OCR 不可读 | 写 `material_unreadable`；不得猜内容 |

## 交付物说明

- `plan.json`：规范化方案、候选评估、资源/参数合同、显式假设。
- `validation.json`：生成方案与候选方案的逐项校验与排名。
- `comparison.csv`：候选方案、有效性、问题数、成本、时长、改动数。
- `audit.json`：人类可读的逐项审计轨迹。
- `result.json`：平台要求的主结果，含 `case_id`、状态、计数、来源、不确定性、变更记录。
- `GITHUB_URL.txt` 与 `SUBMISSION.md`：提交元信息，不是案例答案。

## 边界声明

本 Skill 验证的是**方案结构、声明模型的算术、证据定位和显式排期**，不证明科学假设为真，不自动判断单位是否具有相同物理意义，不预测未测量结果，也不替代安全、伦理或专家审批。条件性最优结论只在案例给定参数域、目标优先级和合同假设下成立。

详细字段与规则见 `references/output-contract.md`、`references/validation-rules.md`、`references/workflow.md`、`references/evidence-and-safety.md`。
