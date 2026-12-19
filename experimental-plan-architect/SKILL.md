---
name: experimental-plan-architect
description: "Generate, compare, revise and audit checkable experimental plans from real scientific materials and explicit resource contracts. Use for 实验方案, 实验设计, 方案优化, protocol design, DOE, 排期, 成本估算, parameter-domain validation, candidate comparison and risk/contingency planning. Not for literature review, data modelling, paper writing, or replacing safety/ethics review."
---

# Experimental Plan Architect v2.0

把研究目标变成实验人员能排期、能执行、能被同行复核的方案。**每次运行都必须先产生一个确定性的、带来源的初稿，再用真实材料补足科学内容，最后用同一审计器复核。**

本 Skill 的核心增益不是“写一段漂亮的方案”，而是三件可验证的事：

1. 从 `case.json` 的资源/价格/预约/参数域合同直接生成步骤、成本和时长，避免空泛流程；
2. 用同一个确定性审计器比较所有候选方案，并在有限域内做最少字段修订；
3. 在 `/app/output/result.json` 中同时保留平台要求的原字段、完整方案、证据定位、不确定性、冲突和变更记录。

## 输入与输出

- 输入：`/input/case.json`、`/input/task.md`，以及题目给出的论文、手册、表格、预约与价格合同。
- 中间文件：`/app/work/`，包括 `preflight.json`、`bootstrap.json`、`plan.json`、`evidence.json`、`revisions.json`。
- 最终交付：`/app/output/`，至少包括 `result.json`、`plan.json`、`validation.json`、`audit.json`、`comparison.csv`、`output-check.json`。

## 硬性执行顺序（不要跳过）

所有命令使用绝对路径。脚本随 Skill 安装在 `/skills/weekly-skill/scripts/`，只用 Python 标准库。

### 1. 预检输入

```bash
python3 /skills/weekly-skill/scripts/plan_audit.py preflight \
  --case /input/case.json --task /input/task.md --work /app/work
```

核对 `preflight.json` 中的 `case_id`、`output_contract`、资源合同、参数域、对照要求和约束。材料缺失要如实记录，不要用示例值冒充事实。

### 2. 立刻生成可审计初稿

```bash
python3 /skills/weekly-skill/scripts/plan_bootstrap.py \
  --case /input/case.json --work /app/work
```

该命令会从真实 `case.json` 生成 `/app/work/plan.json` 和 `/app/work/evidence.json`，包括：

- 从资源合同派生步骤、设备/型号、单价、时长、试剂/耗材、预约窗口和容量；
- 从参数有限域派生带单位、上下界、允许值和来源的参数；
- 从目标派生假设、变量；从案例要求派生对照及每个对照排除的混杂；
- 质量门、判读标准、风险判据、止损点、替代路径和四类确认项；
- 步骤级成本/时长求和，以及预算、时间等硬阈值的 signed margin。

**先保存初稿，再继续科学润色。** 即使后续模型请求失败，也要保证第 3 步已产生合法 `result.json`。

### 3. 先跑一次审计，得到早期 result.json

```bash
python3 /skills/weekly-skill/scripts/plan_audit.py audit \
  --case /input/case.json --plan /app/work/plan.json \
  --work /app/work --output /app/output
```

退出码：`0` 表示所选方案无 issue，`2` 表示存在 issue 但产物已生成，`1` 表示输入/运行错误。**不要因为退出码 2 就不交付**；按 issue 修订后重跑。

### 4. 用真实材料补足科学内容

Agent 必须实际打开 `/input` 下的论文、手册、表格或图片，按页码/章节/表名/图号定位证据，然后只修改 `/app/work/plan.json` 中需要科学判断的部分：

- `hypothesis`：可检验，不得复述目标；
- `variables[]`：操作定义、测量方式、单位、取值范围、自变量/因变量/混杂因素；
- `controls[]`：类型、水平/剂量、排除哪类混杂、证据引用；不得只有空白对照；
- `steps[]`：绑定设备 ID/型号、试剂规格、参数、时长、成本、来源；
- `parameters[]`：值落在案例有限域内，写清单位、允许区间、来源和越界处置；
- `risks[]`：失败模式、判据、处置、止损点、替代路径；补齐案例特有风险；
- `confirmations[]`：安全、伦理、设备可用性、专家复核，并标明影响的步骤；
- `quality_gates` 与 `judgment_criteria`：主要终点、接受标准、缺失规则、独立重复；
- `sources` / `evidence`：补 `source`、`locator`、`quote`、`claim` 和不确定性；
- `changes[]`：只记录真实修改，写 `from`、`to`、`reason`、`evidence`、`impact_on_scope`。

事实、计算结果、设计假设、待确认项必须分别标注。资源合同中的价格/预约是组织方情景输入，不得写成真实报价或已获安全审批。

### 5. 对候选方案做同规则比较

若 `case.json` 提供 `candidate_plans` / `plans` / `versions`，审计器会自动审计每个候选。不要重写候选值，也不要把白板当答案。比较表包含有效性、issue 数、成本、时长、对照数和参数数；排序先有效性、再 issue/warning、再局部审计分数。

若案例提供公式、有限域、硬约束和目标优先级，运行有限域穷举修订：

```bash
python3 /skills/weekly-skill/scripts/plan_audit.py revise \
  --case /input/case.json --work /app/work
```

`revisions.json` 给出每个基线的可行点、最少变化字段和变化原因。选择可行点时必须保留科学必需的对照，不得为了通过预算而删对照。没有可行点时输出 `blocked`，并列出冲突约束与精确上限。

### 6. 最终审计与交付校验

```bash
python3 /skills/weekly-skill/scripts/plan_audit.py audit \
  --case /input/case.json --plan /app/work/plan.json \
  --work /app/work --output /app/output

python3 /skills/weekly-skill/scripts/plan_audit.py verify-output \
  --output /app/output --case /input/case.json
```

最多 3 轮修订，遵守 900 秒 / 64 请求 / 16384 tokens 预算。若仍有未解决问题，状态写 `partial` 或 `blocked`，并在 `result.json.routing.uncertainty` 与 `conflicts` 明确说明。

## result.json 必须可用

`make_result` 会保留原 `output_contract` 的全部字段，并额外提供常见别名：

- 主结果：`case_id`、`status`、`valid`、`selected_plan`、`experiment_plan`、`plan`；
- 方案内容：`hypothesis`、`variables`、`controls`、`steps`、`parameters`、`resources`、`schedule`、`risks`；
- 复核信息：`evidence`、`sources`、`validation`、`audit`、`comparison`、`hard_threshold_report`；
- 判断与边界：`quality_gates`、`judgment_criteria`、`confirmations`、`uncertainty`、`routing`；
- 变化记录：`changes`、`revision_history`；
- 算术：`total_cost`、`total_duration_h`、`counts`、`selected_evaluation`。

`status=complete` 只在**所选方案**无 issue 且有效时允许；生成初稿有 issue 但选中了有效候选时，状态应为 `complete`，并在 `selected_evaluation` 中说明。不要编造平台分数、白板结果或正式案例答案。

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
| 输出契约 | 原 `output_contract` 字段保留；`case_id` 存在；状态与所选方案审计一致 |

## 异常处理

| 情况 | 处理 |
|-|-|
| `case.json` 缺资源合同 | 保留占位步骤和 `resource_contract_missing` warning；不得声称可排期 |
| 参数无定义域 | 记 `domain_missing` warning；不得把模型推断值写成案例事实 |
| 候选方案缺字段 | 仍审计并排名，但标为 invalid，原因写清 |
| 成本/时长非数值 | 按 0 参与重算并记 `cost_type` / `duration_type` issue |
| 预算与时间窗冲突 | 在 `routing.conflicts` 写冲突约束；状态 `partial` 或 `blocked` |
| 依赖不可用 | 写 `blocked_by`，给出替代路径或需确认项 |
| PDF/OCR 不可读 | 写 `material_unreadable`；不得猜内容 |
| 有限域修订成功但科学上不可接受 | 保留该候选，说明原因；不得静默采纳 |

## Self-check

交付前确认：

1. `output-check.json` 中 `ok=true`；
2. `result.json` 有正确 `case_id` 且保留原 `output_contract` 字段；
3. `selected_evaluation.counts.issues == 0` 时状态才是 `complete`；
4. 每个步骤能对应资源合同，每个参数能在有限域中定位，每个对照有用途；
5. 每个关键假设都有证据或显式 `needs_confirmation`；
6. 没有提交正式案例答案、白板、平台分数或二进制报告。

详细规则见 `references/output-contract.md`、`references/validation-rules.md`、`references/workflow.md`、`references/evidence-and-safety.md`。
