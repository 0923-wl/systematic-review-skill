---
name: constrained-parameter-optimizer
description: "实验参数约束优化建议 Skill。当任务要求基于真实科研材料、设备/材料约束、有限参数域和预算，产出可执行、可核验的参数方案时使用。适用于实验参数优化、约束优化、可行域、响应指标、搜索策略、成本与时间权衡、候选方案比较、风险与异常处理。读取 /input/case.json 的真实输入，产出 /app/output/result.json。不适用于文献综述、论文写作，也不替代安全与伦理审批。"
---

# 实验参数约束优化建议 Skill

## 1. 用途与边界

题目交付物不是一段解释，而是**一份可以拿去开机的方案**：哪些是关键参数、每个
参数建议取什么值、允许在什么区间浮动、对应的响应指标怎么测、按什么策略搜索、
需要多少时间和成本。本 Skill 把"研究问题 + 设备材料约束 + 真实材料"变成这样的方案。

**适用**：有明确有限参数域、可判定约束、可核对材料的参数优化任务。
**不适用**：文献综述、论文写作、替代安全/伦理审批、无真实输入支撑的臆测。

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
2. **result.json 必须逐个保留 `case.json` 里 `output_contract` 声明的原始字段**，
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

### 步骤 0 — 读真实输入，先看契约再动手

先通读 `/input/case.json` 全文和 `/input/task.md`，**列出实际出现的顶层字段**，
尤其是 `output_contract` 里声明的输出字段（这就是 result.json 的字段来源）。
不要假设字段名。可用辅助命令列出真实结构：

```bash
python3 /skills/weekly-skill/scripts/optimizer.py inspect --case /input/case.json
```

再打开 `/input` 下的真实材料：论文用 PDF 文本工具按页读，表格/图片据实读取，
记录每个结论的 `source`（文件名）与 `locator`（页码/节/表号/图号）。

### 步骤 0.5 — 先落盘一份确定性的可核验基线

> 本 Skill 的核心增益：把题目修订明示的"有限参数域、真实算术、必需验证、
> 3 个版本化候选方案"交给确定性脚本算清楚，而不是靠模型凭空估计。
> 脚本只做**从真实 `case.json` 合同可判定的部分**，不替你写科学结论。

```bash
python3 /skills/weekly-skill/scripts/optimizer.py optimize \
  --case /input/case.json --work /app/work
```

`optimization.json` 会给出：有限域穷举的可行点、按声明目标的排序、帕累托前沿、
3 个候选方案在**同一口径**下的可行性比较、按约束违反频次的冲突诊断、明确的停止判据。
这些都是从真实合同算出的、可被第三方复跑核对的证据。

**重要**：若随后调用 `run`（preflight→optimize→audit→finalize 一步到位），脚本在
`plan.json` 不存在时会生成一份**带来源的初稿脚手架**；其中 `hypothesis`、
`variables[].measurement`、`controls[].purpose` 等判断字段留空并标 `needs_confirmation`，
此时 `status=partial`。**脚手架不是成果**——你必须按步骤 1–4 用真实材料充实后再复核，
绝不能把留空的初稿当成可执行方案交付。

### 步骤 1 — 把研究目标转成可检验的问题与变量

写 `hypothesis`（可检验，不是复述目标）与 `variables[]`：每个变量给
操作性定义、单位、测量方法、范围、类型（独立/响应/混杂）和证据定位 `evidence_refs`。

### 步骤 2 — 形成可行域与实验方案（题目四步之 1、2）

- 从设备手册、材料规格、安全阈值、历史记录中抽出每个参数的**上下限、步进、互斥关系**，
  形成可判定的可行域；越界值不得作为建议值。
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
- **搜索策略**：在网格、序贯设计、贝叶斯优化、分阶段筛选中选合适方案，说明初始点怎么选、
  每轮补哪些点、如何用上一轮结果调整、**何时停止、停在哪一步**；记录
  **候选产生过程、每轮评估结果、取舍理由、停止判据**（题目可核验性评分点）。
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
  → 给出紧界与降级/转人工；数据缺失、设备报错、指标矛盾、权限不足 → 分别说明并降级。

### 步骤 5 — 写 result.json（契约优先）

充实完 `/app/work/plan.json` 的科学内容后，用确定性脚本组装并复核：

```bash
python3 /skills/weekly-skill/scripts/optimizer.py audit \
  --case /input/case.json --work /app/work
python3 /skills/weekly-skill/scripts/optimizer.py finalize \
  --case /input/case.json --work /app/work --output /app/output
python3 /skills/weekly-skill/scripts/optimizer.py verify \
  --case /input/case.json --result /app/output/result.json
```

- `finalize` 会**逐个保留** `output_contract` 的原始字段（不改名、不删），补 `case_id`，
  并把步骤 0.5 的确定性证据结构化写入：`selected_point`、`feasible_domain`、
  `pareto_frontier`、`candidate_comparison`（3 候选同口径比较）、`search`（含停止判据）、
  `hard_threshold_report`（成本/时长算术与 signed margin）、`conflicts`、`counts`。
  这些字段名是**交付内容的组织方式**，真实契约字段一律以 `/input/case.json` 为准。
- `audit` 的 issue 决定 `status`：所选方案无 issue 才是 `complete`；脚手架未充实、
  越界、超预算或无可行解分别是 `partial` / `blocked`，**不要伪造最优值**。
- `verify` 只核对"契约字段在不在、值空不空、三大块齐不齐、rubric 关键词是否出现"，
  **不替你编值**、也不因真实字段名不同而误判失败。案例未给出的字段写 `null` 并在
  `uncertainty` / `changes` 说明原因。

若脚本不可用，按第 6 节骨架手工构造 result.json，不得因脚本失败而中断交付。

### 步骤 6 — 自检后交付

按第 7 节清单逐项确认后再交付。

## 6. 交付物三大块骨架（内容组织方式，非契约）

> 这是把题目"Skill 运行后的输出要求"转成**可填写的内容骨架**。字段名一律以真实
> `case.json` 的 `output_contract` 为准；若案例字段名不同，用案例的名字承载相同内容。

**① 实验方案**（假设、变量、对照、步骤、参数、资源、判读标准）
- `hypothesis`：可检验陈述。
- `variables[]`：`name` / `kind`(独立|响应|混杂) / `operational_definition` / `unit` /
  `measurement` / `range` / `evidence_refs`。
- `parameters[]`：`name` / `suggested_value` / `unit` / `allowed_interval` / `source` /
  `out_of_range_action`（越界处置）。
- `steps[]`：`name` / `equipment_id`(型号) / `reagent`(规格) / `duration_h` / `cost` / `source_refs`。
- `controls[]`（**对照组**）：`type` / `purpose` / `level_or_dose`。
- `resources[]`：机时 / 耗材 / 样品数 / 通量 / 价格与预约来源。
- `judgment_criteria`（**判读标准**）：`response_metric_definition` / `acceptable_variation` /
  `success_rule` / `verification_method`（**验证方式**）。

**② 依据与风险**
- `evidence[]` / `sources[]`：`id` / `source` / `locator` / `claim` / `status`。
- `risks[]`：`failure_mode` / `criterion` / `action` / `stop_loss` / `alternative`。
- `search`（可核验记录）：`initial_points` / `evaluated_points` / `per_round` /
  `tradeoff_reasons`（取舍理由）/ `stop_criterion`（停止判据）。
- 确定性证据（由步骤 0.5 算出、`finalize` 写入，不要凭空填）：`selected_point` /
  `feasible_domain` / `pareto_frontier` / `candidate_comparison`（3 候选同口径比较）/
  `hard_threshold_report`（成本/时长重算与 signed margin）/ `conflicts`（冲突诊断）。
  每条都来自真实合同的有限域与目标，附停止判据，供第三方独立复跑核对。

**③ 确认项**
- `confirmations`：`safety` / `ethics` / `equipment_availability` / `expert_review`
  （逐项状态，未经确认不写成可执行事实）。
- `uncertainty[]`、`changes[]`：不确定性与变更记录。

## 7. 交付前自检清单（逐项打勾）

1. `result.json` 保留原始 `output_contract` **全部**字段 + `case_id`；`verify` 通过。
2. 三大块齐全：实验方案（含**对照组**、**判读标准**）、依据与风险、确认项。
3. 每个建议值落在真实可行域；响应指标口径与成本/单位口径自洽；建议含**验证方式**。
4. 候选产生、每轮评估、取舍理由、停止判据可独立复核（题目三件事之三）。
5. 每条依据有真实文件与定位；事实/计算/假设/待确认分开，未写成事实。
6. 无分数、白板、正式答案、凭证；`partial`/`blocked` 如实说明。
7. 无可行解或约束冲突时给出冲突诊断与降级/转人工，不伪造最优值。

## 8. 辅助脚本命令表

`/skills/weekly-skill/scripts/optimizer.py`（纯标准库）执行上面的确定性步骤，
**不替代**对真实材料的判断。全部命令用绝对路径：

- `inspect --case`：列出案例真实字段与 `output_contract` 声明的字段（步骤 0）。
- `optimize --case --work`：有限域枚举、约束校验、候选同口径比较、帕累托与停止判据（步骤 0.5）。
- `audit --case --work`：按真实材料充实后的 plan 重算算术、检查六要素/对照/参数域/确认项，
  产出 issue/warning 清单（步骤 5）。
- `finalize --case --work --output`：保留原契约字段，组装 result.json 与全部可核验证据（步骤 5）。
- `verify --case --result`：交付前核对契约字段齐全、三大块与 rubric 关键词（步骤 5）。
- `run`：一次串起 preflight→optimize→audit→finalize；无 plan 时只生成**留空判断字段的脚手架**
  且 `status=partial`，必须充实后再复核。
- `preflight` / `audit` 的细分用法见 `--help`。

脚本只处理从真实 `case.json` 合同可判定的部分；解析不了的字段由 Agent 直接读
`/input/case.json` 与真实材料补齐。脚本失败或不可用时，按本文件流程手工完成，
不得因此中断交付，也不得用脚本的占位值冒充科学结论。

## 9. 参考文件

`references/output-contract.md`（契约与字段来源）、`references/search-strategy.md`（搜索策略）、
`references/validation-rules.md`（自检规则）、`references/evidence-and-safety.md`（证据与安全）。
示例见 `examples/`：其中的数值均为**合成占位符**，仅示意接口，冒充正式案例结果属违规。
