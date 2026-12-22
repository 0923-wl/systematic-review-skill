---
name: feasibility-review
description: "Review an experimental plan against seven constraint categories (hypothesis/variables, controls, equipment & materials, time & cost, parameter ranges, risk & contingency, ethics & safety) and return an executable verdict. Bind every judgement to the case's resource/price/booking contract and source locators; distinguish 已具备/可外协/需采购/不具备; never treat 'not written' as 'satisfied'. Use for 实验方案可行性审查, 资源与风险审查, 方案能不能开工, feasibility check, protocol review. Not for writing plans, literature review, data modelling, or replacing formal safety/ethics approval."
---

# Feasibility Review — 实验方案资源与风险可行性审查

把一份实验方案审查成**能执行的结论**：逐条落到方案的章节、参数、设备清单行，判断哪些可推进、哪些要改设计、哪些必须先交人工审查，并让换一个人按记录复跑得到可比较的结论。

**本 Skill 的核心增益不是"写审查意见"，而是六件可验证的事：**

1. **逐项判定 + 逐条逐字证据**：七类检查项再加"判读标准"，每一项都有 `satisfied / not_satisfied / not_stated / needs_confirmation / not_applicable` 判定、`criterion_source`、`locator`，以及**从方案原文自动提取的 `evidence_quote` + `evidence_locator`**（`verifiable=true`）。脚本无需等模型补写就把每条判断绑定到原文，换人复跑可逐条核对。
2. **"未写≠满足"**：方案缺字段一律 `not_stated`，判读标准缺失、参数无依据、设备未绑定、伦理未定都不冒充满足——这是本题正确性的第一原则。
3. **逐条硬约束台账（带符号余量）**：对每条硬阈值给出 `computed_value / limit / unit / op / signed_margin / decision / source`（`hard_constraint_ledger`）。**负 margin 直接判硬阻塞**，unknown 不冒充通过——把"是否与硬阈值一致"变成可复核的数值，而不是"感觉合理"。
4. **样本核算 + 确认项绑定**：`sample_accounting` 区分独立重复与技术读数（groups × per_group + controls），避免把技术重复当独立 n；`confirmation_bindings` 把每个安全/伦理/设备/专家确认项绑到受影响步骤并写清解除条件，未确认绝不写成已批准。
5. **可执行结论 + 推荐方案 + 失败见证**：`result.json` 顶层直接给 `decision / feasibility / recommended_plan / conditions / blockers / rejection_reasons`；阻塞时附 `infeasibility_witness`（具体失败点 + 失败约束 + 声明"这是给定输入下的见证，非科学上绝对不可行"）。"有条件可行"的**条件逐条写清**。
6. **可核验交付**：`evidence_coverage` 报告覆盖率，`evidence_ledger` 以 `source_fact/assumption/calculation/confirmation` 分类每条证据并标注提取不确定性，`changes` 逐条记录确定性核对动作，`verify-output` 强制顶层结论一致且必须有证据——把"独立可复核"变成硬性检查。

## 输入与输出

- 输入：`/input/case.json`（研究目标、资源/价格/预约合同、有限参数域、必需对照、3 个版本化候选方案、样本/伦理/确认项、source 材料）、`/input/task.md` 及材料文件。
- 中间：`/app/work/`（`preflight.json`、`plan.json`、`review.json`、`resource_reconciliation.json`、`time_sample.json`、`risk_contingency.json`、`ethics_safety.json`、`verdict.json`、`comparison.json`）。
- 最终：`/app/output/`，至少 `result.json`（含原 `output_contract` 全部字段 + `case_id`，且顶层直接给 `decision/feasibility/recommended_plan/conditions/blockers/rejection_reasons`）、`review.json`（每项带逐字 `evidence_quote`）、`verdict.json`、`comparison.json`、`output-check.json`。

## 硬性执行顺序（绝对路径；脚本随 Skill 装在 `/skills/weekly-skill/scripts/`，仅用 Python 标准库）

### 1. 预检

```bash
python3 /skills/weekly-skill/scripts/feasibility_review.py preflight \
  --case /input/case.json --task /input/task.md --work /app/work
```

核对 `preflight.json` 的 `case_id`、`output_contract`、资源合同、参数域、对照要求、候选方案数。缺材料如实记录，不用示例值冒充。

### 2. 生成可审计初稿（先保存，再润色）

```bash
python3 /skills/weekly-skill/scripts/feasibility_review.py all \
  --case /input/case.json --work /app/work --output /app/output \
  [--plan /app/work/plan.json] [--task /input/task.md]
```

`all` 依次完成 preflight → review → verdict → result → verify-output，产出合法 `result.json`。**即使后续模型请求失败，也保证第 2 步已有合法结果。**

`--plan` 省略时：优先用 `/app/work/plan.json`，否则用 `case.json` 的第一个候选方案。审查对象就是传入的方案；如需审查另一候选，把它的完整 dict 写入 `/app/work/plan.json` 再重跑。

### 3. 用真实材料补足证据（Agent 必做）

脚本只做确定性的、可复跑的骨架判定。Agent 必须实际打开 `/input` 下的论文、设备手册、采购记录、SOP、审批表，按页/章节/表名定位证据，然后：

- 把原文证据补进 `/app/work/evidence.json`（每行含 `source`、`locator`、`quote`、`claim`），并更新 `review.json` 中对应检查项的 `evidence_quote` 与 `criterion_source`；
- 核对 `resource_reconciliation.json` 的四态是否与条件清单/采购记录一致，尤其把"需采购"的货期写进 `conditions`；
- 核对 `time_sample.json` 的分解（设备占用/人工/等待/检测周转）与样本-伦理进度匹配；
- 逐行核对 `hard_constraint_ledger.json` 的 `computed_value/limit/signed_margin/decision`：负 margin 是硬阻塞、unknown 需补材料，不得把 unknown 当通过；核对值是否来自原文而非标签；
- 核对 `sample_accounting.json`：独立重复与技术读数分开，核对处理组数 × 每组单元数 + 对照是否等于声明样本数；
- 核对 `confirmation_bindings.json`：每个确认项绑定的步骤与解除条件，未确认项保留 `needs_confirmation`，**不得写成已批准**；
- 核对 `risk_contingency.json` 每个失败模式的 `criterion/action/downgrade/alternative/escalation`；
- 核对 `ethics_safety.json` 的审批级别、材料、时长；
- 用 `evidence_ledger.json` 确认每条判断的证据分类（source_fact/assumption/calculation/confirmation）与提取不确定性；事实、计算结果、设计假设、待确认项分别标注。

事实、计算结果、设计假设、待确认项分别标注。资源合同中的价格/预约是组织方情景输入，不是真实报价或已批复的安全审批。

### 4. 复核候选方案并交付

`verdict.json.plan_comparison` 已按 `可行 > 有条件可行 > 阻塞`，同级按不满足项数、待确认项数排序。复核每个候选的 `conditions`/`blockers` 后，确认选中方案并再跑一次 `result` + `verify-output`。最多 3 轮，遵守 900 秒 / 64 请求 / 16384 tokens 预算。仍有未解决问题时，状态写 `partial` 或 `blocked` 并在 `routing.uncertainty`/`conflicts` 说明。

## 确定性命令（可单独调用）

| 命令 | 作用 |
|-|-|
| `preflight` | 预检输入，列材料、契约、候选数 |
| `review` | 七类逐项检查，写 `review.json` |
| `resources` | 四态资源核验，写 `resource_reconciliation.json` |
| `timesample` | 可解释时间/样本估算，写 `time_sample.json` |
| `constraints` | 逐条硬约束台账（value/limit/unit/signed margin/decision/source），写 `hard_constraint_ledger.json` |
| `samples` | 独立重复 vs 技术读数核算，写 `sample_accounting.json` |
| `confirmations` | 确认项绑定步骤与解除条件，写 `confirmation_bindings.json` |
| `risk` | 风险-降级-替代-转人工路径，写 `risk_contingency.json` |
| `ethics` | 伦理安全合规路径，写 `ethics_safety.json` |
| `verdict` | 可执行结论 + 候选比较排序 + 失败见证 |
| `result` | 装配 `result.json` 并复制到 output |
| `verify-output` | 校验 output_contract 字段与 case_id |
| `all` | 全流程一步到位 |

## 七类检查项（criterion_source 均可定位）

| ID | 类别 | 检查点 | 判定依据来源 |
|-|-|-|-|
| H1 | 假设与变量 | 假设可检验、非复述目标 | 题目 rubric / 方案 hypothesis 段 |
| H2 | 假设与变量 | 变量区分自变量/因变量/混杂并有操作定义 | SOP §变量定义 |
| H3 | 假设与变量 | 自变量取值落在案例有限域内且有依据 | case.parameter_domains / 设备手册 |
| C1 | 对照组 | 案例要求的对照全部覆盖 | case.required_controls |
| C2 | 对照组 | 每个对照说明排除的混杂，不止空白对照 | SOP §对照设计 |
| E1 | 设备材料 | 每步绑定资源合同中的设备/型号 | case.resources / 设备手册 |
| E2 | 设备材料 | 四态核验；不具备=阻塞，需采购=条件 | 资源与条件核验 |
| E3 | 设备材料 | 安全/伦理/设备/专家确认项已闭合 | case.confirmations |
| T1 | 时间成本 | 成本/时长逐步重算且与声明一致 | 资源合同价格 |
| T2 | 时间成本 | 总成本/时长满足预算/工期硬阈值 | case.constraints |
| T3 | 时间成本 | 样本来源/数量/保存与伦理进度匹配 | 样本台账 / 伦理审批表 |
| P1 | 参数范围 | 参数有单位、允许区间、依据 | 设备手册/预实验/文献 |
| P2 | 参数范围 | 参数越界有判据和处置 | SOP §异常处置 |
| R1 | 风险与异常 | 每个失败模式有判据与处置 | 风险清单 / SOP |
| R2 | 风险与异常 | 有降级路径、替代方案、转人工节点 | 突破方向4 |
| S1 | 伦理与安全 | 正确识别动物/人体样本/危险试剂/个人数据 | 伦理规范条目 |
| S2 | 伦理与安全 | 审批级别/材料/时长齐全且不冒充已批准 | 伦理审批表 |
| J1 | 判读标准 | 给出判读/终点标准使结果可复核 | 交付要求：实验方案含判读标准 |

## result.json 契约

`make_result` 保留原 `output_contract` 全部字段并覆盖常见别名：

- 主结果：`case_id`、`status`、`review`、`verdict`、`plan_id`；
- 审查明细：`checklist`、`checklist_counts`、`resource_reconciliation`、`time_sample`、`risk_contingency`、`ethics_safety`；
- 硬约束/样本/确认：`hard_constraint_ledger`（逐条带符号余量）、`sample_accounting`（独立重复 vs 技术读数）、`confirmation_bindings`（绑定步骤+解除条件）；
- 结论：`decision`、`conditions`、`blockers`、`feasibility`、`selected_plan`、`comparison`、`infeasibility_witness`（阻塞时）、`recommendation_rationale`；
- 复核：`sources`、`evidence`、`evidence_ledger`（分类+提取不确定性）、`evidence_coverage`、`uncertainty`、`routing`、`needs_confirmation`、`changes`；
- 算术：`total_cost`、`total_hours`。

顶层 `decision/feasibility` 永远等于 `verdict.decision`，与 `status` 一致；`recommended_plan` 与 `rejection_reasons` 组成可执行推荐。`verify-output` 的 `ok=true` 是交付前硬性检查：它校验顶层结论一致性并要求至少部分检查项带逐字证据，否则判失败。

## 异常处理

| 情况 | 处理 |
|-|-|
| 缺候选方案 | preflight 报错，review 针对空方案，状态不作为 `feasible` |
| 缺资源合同 | 四态核验标 `needs_confirmation`，不声称可排期 |
| "需采购" | 条件而非阻塞，写清货期核对要求 |
| "不具备" | 硬阻塞，给出外协/改设计路径 |
| 设备未绑定步骤 | E1 记 `not_satisfied`，列步骤序号 |
| 参数越界 | H3 记 `not_satisfied`，列越界值；P2 核对越界处置 |
| 成本/时长非数值 | 按 0 计入重算，T1 记 inconsistency |
| 超预算/超工期 | T2 记 `not_satisfied`，列精确差额 |
| 伦理状态未定 | S2 记 `needs_confirmation`/`not_stated`，绝不写已批准 |
| 自相矛盾/超长文档 | 逐项独立判定，不因局部问题否定整份方案；在 uncertainty 说明 |

## Self-check

1. `output-check.json` 中 `ok=true`；
2. `result.json` 有正确 `case_id`，保留原 `output_contract` 字段；
3. `verdict.decision` 与 `status` 一致，条件/阻塞逐条写清；
4. 每条 `not_stated` 都可追溯到方案的缺失字段，而非模型假设；
5. 四态资源判定与条件清单一致，需采购不冒充已具备；
6. 未提交正式案例答案、白板、平台分数或二进制报告。

详细规则见 `references/checklist.md`、`references/resource-states.md`、`references/time-sample-risk.md`、`references/output-contract.md`、`references/workflow.md`。
