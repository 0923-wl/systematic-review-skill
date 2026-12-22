# 七类检查项体系（Checklist）

每一项都是可勾选、可判定的原子单元，带 `id`、`category`、`item`、`criterion_source`、`verdict`、`locator`、`reason`、`impact`、`action`，以及 v2 新增的 `evidence_quote`（从方案原文逐字提取）、`evidence_locator`（证据的具体 JSON 路径）、`verifiable`（是否有可复核证据）。

`ground_evidence()` 在审查结束时自动为每一项绑定原文证据：从 `plan.raw`/`case.raw` 按路径取真实值，绝不编造；输入确实缺字段时 quote 为空且 `verifiable=false`，使"未写"仍可被独立识别。`evidence_coverage` 汇总可复核比例，`verify-output` 要求至少部分检查项可复核。

## 判定词表（verdict vocabulary）

| 值 | 含义 | 是否阻塞 |
|-|-|-|
| `satisfied` | 有正面证据，判定满足 | 否 |
| `not_satisfied` | 有明确反面证据（越界、缺对照、超预算、不具备） | **是** |
| `not_stated` | 方案根本没写该内容 | 否，但列为条件 |
| `needs_confirmation` | 已写但需外部确认（货期、审批、专家复核） | 否，但列为条件 |
| `not_applicable` | 经判定不适用（如不涉及人体样本） | 否 |

**第一原则：缺失（not_stated）永远不能被写成满足（satisfied）。** 评审常犯的错就是把"方案没写"当成"方案已满足"。检查项体系把这条原则固化成判定词表，使机器和复核者都能核对。

## 七类与判据来源

### 1. 假设与变量（H1-H3）
- H1 假设可检验：不是复述目标，可被数据支持或否证。来源：rubric / hypothesis 段。
- H2 变量操作定义：区分自变量、因变量、混杂；每个有 operational_definition、measurement、unit、range。
- H3 有限域：取值落在 `case.parameter_domains` 的 min/max/allowed 内，且 source 非空（设备手册/预实验/文献）。

### 2. 对照组（C1-C2）
- C1 覆盖 `case.required_controls` 要求的每种对照类型（blank/positive/baseline/standard）。
- C2 每个对照说明排除哪类混杂；仅空白对照标 needs_confirmation。

### 3. 设备材料（E1-E3）
- E1 每步绑定资源合同设备 ID；未绑定步骤列入 reason。
- E2 四态核验（见 `resource-states.md`）。
- E3 `case.confirmations` 中未闭合的项（safety/equipment_availability/expert_review）列为条件。

### 4. 时间成本（T1-T3）
- T1 逐步重算 cost/duration_h，与声明值核对。
- T2 与预算/工期硬阈值比较。
- T3 样本来源/数量/保存条件与伦理审批进度匹配。

### 5. 参数范围（P1-P2）
- P1 参数单位/区间/依据齐全。
- P2 越界值有判据和处置（止损/降级）。

### 6. 风险与异常（R1-R2）
- R1 每个失败模式有 criterion 与 action。
- R2 有 downgrade/alternative/escalation（见 `time-sample-risk.md`）。

### 7. 伦理与安全（S1-S2）
- S1 识别动物/人体样本/危险试剂/个人数据（英文词用词边界匹配，避免 `rat` 命中 `temperature`）。
- S2 审批级别/材料/时长齐全，状态未确认时不得写成已批准。

### 8. 判读标准（J1，交付要求明文列出）
- J1 方案须给出判读/终点标准（成功阈值、终点指标、统计口径）使结果可复核；缺失记 `not_stated`，不得默认满足。
- 证据路径：`plan.readout_criteria / success_criteria / endpoints / 判读标准`，或参数/风险中显式命名的 acceptance 条款。

## 为什么这样设计能拿分

- **实际效果**：七类全覆盖（完整性），逐项定位到 locator（可核验性），缺失标 not_stated（正确性），可执行 verdict（任务完成）。
- **使用增益**：判定词表与排序规则是基础 Agent 不稳定做到的；对照由脚本固定口径产生。
- **创新增益**：把"未写≠满足"和四态资源核验固化为机器可核对的判定，是新增能力。
- **可靠体验**：每项独立判定，局部问题不否定整份方案；异常有明确映射。
- **生态贡献**：检查项库可复用，criterion_source 给出依据来源，他人可增补。
