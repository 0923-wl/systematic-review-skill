---
name: constrained-parameter-optimizer
description: "实验参数约束优化建议 Skill。当任务要求基于真实科研材料、设备/材料约束、有限参数域和预算，生成、比较、优化或解释实验方案并说明依据时使用。适用于实验参数优化、约束优化、可行域、响应指标、搜索策略、成本与时间权衡、版本化候选方案的同口径比较与取舍、风险与异常处理。读取 /input/case.json 的真实输入，产出 /app/output/result.json 中的结构化参数方案（含证据定位、运行状态与不确定性）。不适用于文献综述、论文写作，也不替代安全与伦理审批。"
---

# 实验参数约束优化建议 Skill

## 1. 用途与边界

题目交付物不是一段解释，而是**一份可以拿去开机的方案**：哪些是关键参数、每个
参数建议取什么值、允许在什么区间浮动、对应的响应指标怎么测、按什么策略搜索、
需要多少时间和成本。本 Skill 把"研究问题 + 设备材料约束 + 真实材料"变成这样的方案。

**适用**：有明确有限参数域、可判定约束、可核对材料的参数优化任务。
**不适用**：文献综述、论文写作、替代安全/伦理审批、无真实输入支撑的臆测；
不把组织方情景输入当作真实报价、已批准安全审批或已实测的响应。

## 2. 三件判断标准（题目："判断本课题是否做对，看三件事"）

贯穿全程，任何一步都要能回答：

1. **建议参数是否落在真实可行域内**（设备量程、材料耐温、安全阈值、预算）——越界值不提。
2. **每一条权衡是否有明确的响应指标与成本口径支撑**——不只盯一个响应，成本/时间/通量同列。
3. **整条建议链路能否被他人按记录复跑并核对**——候选产生、每轮评估、取舍理由、停止判据都落盘。

## 3. 运行环境（Harbor Runtime Contract）

评测器把本 Skill 安装到 `/skills/weekly-skill`，用官方 DeepSeek Harness 在 3 个固定
案例上运行（每个案例分别交给基础 Agent 与加载本 Skill 的 Agent，题目白板由平台生成）：

- **真实输入**：`/input/case.json` 与 `/input/task.md`，以及 `/input` 下按题目提供的
  真实材料（论文 PDF、设备手册、表格、图片、预约/价格合同等）。
- **工作区**：`/app/work`；**最终产物**：`/app/output/result.json`（必须）。
- **预算**：64 次模型请求、900 秒、每次响应 16384 tokens（含推理）。
- 材料按题目实际提供；PDF 解析拿到的是**真实 PDF**，没有预抽取答案层——必须读真实文件。

## 4. 七条硬规则（违反即失分）

1. **真实文件是唯一事实依据**。只读 `/input` 下真实存在的文件；按页/节/表/图定位证据。
   不根据领域标签、题名或常识补造数据；材料缺失就写"材料缺失"，不猜。
2. **result.json 必须逐个保留 `/input/case.json` 里 `output_contract` 声明的原始字段**，
   字段名、层级、类型一律不改、不删、不重命名；再补 `case_id`。真实契约以
   `/input/case.json` 为准，本文件里的字段清单只是"内容组织方式"，不是契约。
3. **三大块输出必须齐全**（题目"Skill 运行后的输出要求"原文）：
   - **实验方案**：假设、变量、对照、步骤、参数、资源、**判读标准**；
   - **依据与风险**：文献/设备/历史记录依据，风险和异常处置；
   - **确认项**：安全、伦理、设备可用性、专家确认项。
   完成标准：实验人员可据此执行，或明确知道缺什么。
4. **诚实标注**：把事实、计算结果、设计假设、待确认项分开；不把未确认的建议写成可执行事实。
5. **不编造**：不写平台分数、白板结果、正式案例答案、账号凭证或 API Key；
   资源价格/预约窗口是组织方情景输入，不是真实报价或已批准方案。
6. **先落盘、再完善**：尽早保存诚实的部分结果，再增量改进；失败、材料不可读、无可行解
   要分别说明，并保留 `partial` / `blocked` 状态，绝不伪造"最优值"。
7. **透明可复核**：候选怎么产生、每轮评估了什么、为什么选这个点、何时停止——逐项写明，
   使他人能独立复跑同一套建议、失败后能定位是数据/约束/模型哪一环的问题。

## 5. 执行流程

### 唯一推荐执行序列（命令面）

脚本共 7 个命令：`inspect`、`verify`、`preflight`、`optimize`、`audit`、`finalize`、`run`
（完整说明见第 8 节）。权威执行序列只有一条：

```
inspect → 步骤 0.5 早落盘 → preflight → 【Agent 读真实材料并写 /app/work/plan.json】
        → optimize → audit → finalize → verify
```

- `/app/work/plan.json` **必须由 Agent 依据真实材料写入**，不是脚本产物。
- **闸门**：在 `/app/work/plan.json` 由 Agent 提供之前，禁止 `finalize` 判 `complete`；`run`
  在检测到没有 `/app/work/plan.json` 时只写 `/app/work/grounding_required.json` 与 `status:"partial"`
  的骨架，`plan` 保持空、不编造假设/变量/对照/测量/证据。这条闸门复用既有边界：
  §1「无真实输入支撑的臆测不适用」、§4 规则 6「partial/blocked 如实说明、绝不伪造
  最优值」、题目 L75「材料缺失、无法判断、运行失败分别说明」，不新造规则。
- `complete` 仅允许同时满足：`/app/work/plan.json` 由 Agent 提供、`optimize` 找到可行点、
  `audit` 无 issue、契约字段齐全。否则如实写 `partial` / `blocked`。
- `verify` 的 `ok` 只表示"契约字段齐全且状态诚实"，**不等于**内容完整或判 `complete`；
  看 `/app/output/result.json` 的 `status` 与 `grounding_pending`。

### 步骤 0 — 读真实输入，先看契约再动手

先通读 `/input/case.json` 全文和 `/input/task.md`，**列出实际出现的顶层字段**，
尤其是 `output_contract` 里声明的输出字段（这就是 result.json 的字段来源）。
不要假设字段名。可用辅助命令列出真实结构：

```bash
python3 /skills/weekly-skill/scripts/optimizer.py inspect --case /input/case.json
```

再打开 `/input` 下的真实材料：论文用 PDF 文本工具按页读，表格/图片据实读取，
记录每个结论的 `source`（文件名）与 `locator`（页码/节/表号/图号）。

### 步骤 0.5 — 早落盘（先保存诚实骨架，再逐步完善）

读完 `/input/case.json` 后**立刻**写 `/app/output/result.json` 最小骨架，不要等三大块写完：

- `case_id`：逐字复制；
- `status`: `"partial"`；
- `output_contract` 声明的每个字段都先建键，暂填 `null`；
- `grounding_pending`: `true`；
- `uncertainty`: `["材料读取中，字段待真实材料填充"]`；`changes`: `[]`。

此后**每完成一步就覆盖一次**该文件，把已确认的内容从骨架换进来。任何中断
（超时、截断、材料不可读）都保留已落盘的版本——不因未完成而丢弃已有产物，也
不把未确认的内容写成 `complete`。这就是 §4 规则 6「先落盘、再完善」的落点。

### 步骤 1 — 把研究目标转成可检验的问题与变量

写 `hypothesis`（可检验，不是复述目标）与 `variables[]`：每个变量给
操作性定义、单位、测量方法、范围、类型（独立/响应/混杂）和证据定位 `evidence_refs`。

### 步骤 2 — 形成可行域与实验方案（题目四步之 1、2）

- 从设备手册、材料规格、安全阈值、历史记录中抽出每个参数的**上下限、步进、互斥关系**，
  形成可判定的可行域；越界值不得作为建议值。
- **材料约束回灌**：把从 PDF/手册逐页读到的上下限写入 `/app/work/plan.json` 的
  `constraints_material[]`，每项含 `name` / `min` / `max` / `source` / `locator`。
  `audit` 会用这些材料边界逐项复核 `selected_point` 的取值；越界即记 issue 并
  阻止 `complete`（对应判断标准 #1「建议参数是否落在真实可行域内」）。材料边界
  与 `/input/case.json` 的 `constraints` 不同源时，两者都要保留，不得静默取其一。
- `parameters[]`：建议值、单位、**可行区间**（允许区间）、来源、越界处置
  （题目评分点："关键参数、建议值、可行区间、响应指标口径与验证方式"）。
- `steps[]`：绑定设备编号/型号、试剂规格、时长、成本，并标来源。
- `controls[]`：**对照组**（题目明文要求）——覆盖案例要求的对照类型，每种写清目的与
  水平/剂量，不能只写空白对照。
- `judgment_criteria`（**判读标准**，题目明文要求）：响应指标怎么算、可接受波动、
  成功/失败判据、**验证方式**（题目评分点："响应指标口径与验证方式"）。
- `resources[]`：机时、耗材、样品数、通量，及其价格/预约来源。

### 步骤 3 — 响应指标、搜索策略与成本权衡（题目四步之 2、3）

- **响应指标**：明确口径、单位、测量方法、可接受波动；说明预测来自历史数据拟合、
  代理模型还是经验规则，并披露不确定度。
- **搜索策略**：网格、序贯设计、贝叶斯优化、分阶段筛选都是可讨论的策略；脚本
  **只实现** `exhaustive`（全枚举）与 `staged`（粗采样 + 逐轴细化）两种确定性策略，
  序贯/贝叶斯仅作**人工策略说明**，脚本不实现——不得声称用了未实现的方法。
  说明初始点怎么选、每轮补哪些点、如何用上一轮结果调整、**何时停止、停在哪一步**；
  记录 **候选产生过程、每轮评估结果、取舍理由、停止判据**（题目可核验性评分点）。
  脚本落盘的 `search.rounds[]` 是**真实轮次**：`exhaustive` 为 1 轮；`staged` 为
  粗采样第 1 轮 + 每轴细化各 1 轮，每轮记 `evaluated` / `cumulative_feasible` /
  `added_points`（本轮补的点），不要照抄旧的固定 `round:1`。
- **成本与时间**：把机时、耗材、样品数、通量纳入目标；按步骤重算成本/时长，
  与预算/时限核对并给出 signed margin；说明成本受限时牺牲多少响应指标是可接受的。
- 若案例存在 3 个候选方案，逐点在**同一口径**下比较可行性与目标，写出取舍理由。

### 步骤 4 — 依据、风险、确认项与异常处理（题目四步之 3、4）

- `evidence[]` / `sources[]`：每条给 `id`、`source`、`locator`（**来源定位**）、`claim`、`status`。
  `status` 取 `observed_fact`（真实文件已定位）/ `derived`（由合同算术推出）/
  `design_assumption`（设计假设，已标注）/ `needs_confirmation`（待确认，不得断言）。
- `risks[]`：失败模式 → 判据 → 处置 → 止损 → 备选。
- `confirmations`：安全、伦理、设备可用性、专家复核，逐项写明状态。
- `changes[]`：若修订了基线，记录字段、从/到、理由、影响范围；不要为过预算而删必要对照。
- **异常**：无可行解 → `blocked` 并列出冲突约束与违反频次；约束冲突（如目标温度超过材料耐温）
  → 给出紧界与降级/转人工。其余异常各用**结构化字段**说明，并与 `status` / `uncertainty` 联动：

  | 异常 | 结构化字段（写入 plan.json 或 result.json 的 `exceptions[]`） | 状态联动 |
  |-|-|-|
  | 数据缺失 / 材料不可读 | `material_unreadable`: `{materials:[], locator_attempted:[], impact:[]}` | `status: partial`（或 `blocked` 若关键约束缺失），`uncertainty` 点名缺失材料 |
  | 设备报错 | `equipment_error`: `{equipment_id, error, retry_count, fallback}` | `status: partial`，不写该设备为已确认可用 |
  | 指标互相矛盾 | `metric_conflict`: `{metrics:[], conflict, resolution, needs_expert:true}` | `status: partial`，禁止挑一个指标冒充最优 |
  | 权限不足 | `permission_limited`: `{resource, required, have, impact}` | `status: partial`，`confirmations` 对应项标 `needs_confirmation` |

  脚本识别 `material_unreadable` 为诚实状态之一；无论哪类异常，都不得伪造最优值或
  把未确认建议写成可执行事实。

### 步骤 5 — 写 result.json（契约优先）

`/app/output/result.json` 的构造顺序：

1. 从 `/input/case.json` 的 `output_contract` 读取**原始字段名**，逐个建键（真实案例为准）；
2. 用下面第 6 节的三大块骨架填充这些字段；案例未给出的字段按占位符写 `null`，
   **必须在 `uncertainty` 或 `changes` 中写出该字段名或其含义**（例如
   `"plan 为 null：材料不可读，待补充"`）——`verify` 只把"null 且无任何说明"
   判失败，有说明的诚实占位不判失败；无论哪种情况都**不要编造值**；
3. 补 `case_id`（逐字复制）、`status`（`complete`/`partial`/`blocked`/
   `material_unreadable`）、`sources`、`uncertainty`、`changes` 与三大块内容。

### 契约映射（确保三大块落在契约字段里）

在 `/app/output/result.json` 内写 `field_mapping`：每个 `output_contract` 字段 ← 第 6 节骨架中
承载它的内容键（例如 `plan` ← 实验方案，`validation` ← audit 摘要）。脚本会给出
预映射草稿，Agent 必须按真实案例复核、补齐，并在 `changes[]` 记录"字段 ← 内容"
的映射决定。避免三大块内容只散落在附加键、而契约字段为空——评分按契约字段取值。

可用辅助命令核对契约字段是否齐全且已填（它只查"字段在不在、值空不空"、
null 是否有说明，不替你编值）：

```bash
python3 /skills/weekly-skill/scripts/optimizer.py verify --case /input/case.json --result /app/output/result.json
```

### 步骤 6 — 自检后交付

按第 7 节清单逐项确认后再交付。

## 6. 交付物三大块骨架（内容组织方式，非契约）

> 这是把题目"Skill 运行后的输出要求"转成**可填写的内容骨架**。字段名一律以真实
> `/input/case.json` 的 `output_contract` 为准；若案例字段名不同，用案例的名字承载相同内容。
> 用 `field_mapping`（见步骤 5）把每个契约字段指到下面承载它的骨架键，确保三大块
> 内容真的落在契约字段里。

**① 实验方案**（假设、变量、对照、步骤、参数、资源、判读标准）
- `hypothesis`：可检验陈述（`verify` 会 warning 提示"与 goal 逐字相同"）。
- `variables[]`：`name` / `kind`(独立|响应|混杂) / `operational_definition` / `unit` /
  `measurement` / `range` / `evidence_refs`。
- `response_metrics[]`（**响应指标口径，逐指标可核验**）：`name` / `unit` /
  `definition`（口径）/ `measurement`（测量方法）/ `acceptable_variation`（可接受波动）/
  `proxy_method`（历史拟合|代理模型|经验规则，或"无"）/ `uncertainty`（预测不确定度）/
  `source_refs`。`judgment_criteria` 的判据要挂到具体 metric 的 `name`。
- `parameters[]`：`name` / `suggested_value` / `unit` / `allowed_interval` / `source` /
  `out_of_range_action`（越界处置）。
- `steps[]`：`name` / `equipment_id`(型号) / `reagent`(规格) / `duration_h` / `cost` / `source_refs`。
- `controls[]`（**对照组**）：`type` / `purpose` / `level_or_dose`。
- `resources[]`：机时 / 耗材 / 样品数 / 通量 / 价格与预约来源。
- `judgment_criteria`（**判读标准**）：`response_metric_definition` / `acceptable_variation` /
  `success_rule` / `verification_method`（**验证方式**）。

**② 依据与风险**（含脚本已产出的确定性证据 —— 这些是增益/创新的可核验落点）
- `evidence[]` / `sources[]`：`id` / `source` / `locator` / `claim` / `status`
  （`observed_fact` / `derived` / `design_assumption` / `needs_confirmation`）。
- `risks[]`：`failure_mode` / `criterion` / `action` / `stop_loss` / `alternative`。
- `search`（可核验记录）：`initial_points` / `evaluated_points` / `rounds[]`（真实轮次，
  含 `added_points`）/ `tradeoff_reasons`（取舍理由）/ `stop_criterion`（停止判据）。
- `selected_point`：最终可行点与逐点约束判定（越界点不会出现在这里）。
- `feasible_domain`：参数轴、有限取值、可行域规模。
- `pareto_frontier`：可行目标向量上的非支配点（成本↔响应↔时间取舍的可核验证据）。
- `candidate_comparison`：组织方给定的版本化候选方案，同口径逐点评估
  （可行性 / 指标 / 目标向量 / 失败约束）。
- `best_minimal_change`：相对基线改动最少的可行点（无基线时如实为 null，不崩溃）。
- `hard_threshold_report`：`arithmetic`（Decimal 重算）+ `signed_margins`（带符号余量，
  非负表示在硬阈值内）；说明成本受限时牺牲多少响应指标是可接受的。
- `validation`：audit 摘要（issues / warnings / checks / valid）。
- `provenance`：`case_id`、脚本版本、执行命令、输入文件清单与哈希。
- `comparison_evidence`（**同口径内部对照**）：同一案例、同一测量口径下，
  **基线方案 vs 优化方案**的可行性 / 指标 / 成本 / 取舍差值，以及来源定位
  （`/app/output/optimization.json` 的 `candidate_comparison` 与 `selected_point`）。这是"增益
  可验证性"与"创新证据"的**合法落点**——同口径内部对照，不是平台白板，**不得据此
  宣称相对基础 Agent 的增益**（平台对照由组织方生成）。

**③ 确认项**
- `confirmations`：`safety` / `ethics` / `equipment_availability` / `expert_review`
  （逐项状态，未经确认不写成可执行事实）。
- `uncertainty[]`、`changes[]`：不确定性与变更记录；`changes` 同时记录契约映射决定。
- `exceptions[]`：步骤 4 表中的 `material_unreadable` / `equipment_error` /
  `metric_conflict` / `permission_limited` 结构化状态，与 `status` / `uncertainty` 联动。

## 7. 交付前自检清单（逐项打勾）

1. 步骤 0.5 的骨架**已早落盘**，此后每步覆盖；中断也保留已落盘版本。
2. `/app/output/result.json` 保留原始 `output_contract` **全部**字段 + `case_id`；`verify` 通过；
   `field_mapping` 已把三大块指到契约字段；`status`/`grounding_pending` 诚实。
3. 三大块齐全：实验方案（含**对照组**、**判读标准**、`response_metrics[]`）、
   依据与风险、确认项；`complete` 时 `/app/work/plan.json` 确由 Agent 提供且 audit 无 issue。
4. 每个建议值落在真实可行域（含 `constraints_material[]` 的材料边界）；
   响应指标口径与成本/单位口径自洽；建议含**验证方式**与 signed margin。
5. 候选产生、真实轮次评估、取舍理由、停止判据、同口径 `comparison_evidence`、
   `provenance` 可独立复核（题目三件事之三）。
6. 每条依据有真实文件与定位；事实/计算/假设/待确认分开，未写成事实。
7. 无分数、白板、正式答案、凭证；`partial`/`blocked`/`material_unreadable` 如实说明；
   `comparison_evidence` 未被写成相对基础 Agent 的增益结论。
8. 无可行解或约束冲突时给出冲突诊断与降级/转人工，不伪造最优值、不自动编 plan。

## 8. 可选辅助脚本

`/skills/weekly-skill/scripts/optimizer.py`（纯标准库）提供帮助命令，**不替代**对真实材料的判断。
共 7 个子命令，全部列在此处（唯一推荐序列见第 5 节）：

| 命令 | 用途 |
|-|-|
| `inspect --case` | 列出案例真实字段与 `output_contract` 声明的字段（先跑这个）。 |
| `preflight --case --work` | 归一化案例、记录契约字段与告警；字段清单为空时显式 `status:"error"`。 |
| `optimize --case --work [--strategy exhaustive\|staged]` | 有限域枚举、约束校验、成本算术、Pareto、候选比较、真实轮次；无解返回非 0。 |
| `audit --case --work` | 对 Agent 写的 `/app/work/plan.json` 做确定性复核（含材料边界、预约窗、占位串告警）。 |
| `finalize --case --work --output` | 装配 `/app/output/result.json`；**仅在 Agent 提供 plan 且 audit 通过时才可能判 `complete`**。 |
| `verify --case --result` | 核对契约字段齐全、null 是否有说明、状态诚实；advisory 提示三大块内容，**不改 ok**。 |
| `run --case --work --output` | `preflight → optimize → audit → finalize` 串联；无 plan 时只写 `/app/work/grounding_required.json` + `partial` 骨架，**不编造 plan、不判 complete**。 |

脚本解析不了的字段，一律由 Agent 直接读 `/input/case.json` 与真实材料补齐。
脚本失败或不可用时，按本文件的流程手工完成，不得因此中断交付。

## 9. 参考文件

`references/output-contract.md`（契约与字段来源）、`references/search-strategy.md`（搜索策略）、
`references/validation-rules.md`（自检规则）、`references/evidence-and-safety.md`（证据与安全）。
示例见 `examples/`：其中的数值均为**合成占位符**，仅示意接口，冒充正式案例结果属违规。
