# 提交说明 — 实验方案资源与风险可行性审查 Skill

## 好任务：解决什么真实问题

实验方案在纸面上往往都通得过，真正决定能否开工的是另一组约束——设备是否到位、货期/排期、样本来源与量、参数容差依据、异常处置、动物/人体样本与危险试剂的伦理安全审批。这些约束分散在方案文档、设备清单、采购记录、SOP 和审批表里，需要逐条对上。现有 AI Agent 常只评"技术上是否合理"，把"方案没写"当"方案满足"，时间成本靠感觉，结论停在"建议进一步确认"，过程不留原文定位和版本，导致审查意见进不了真实科研流程。本题把这一高频、可检查的任务做成可复跑、可核验的审查 Skill。

## 好作品：怎么用，关键流程，输入输出与适用条件

**用法**：Agent 被加载后按 SKILL.md 执行——`preflight` 预检 → `all` 确定性骨架（review+verdict+result+verify）先落合法 `result.json` → 用真实材料补证据（PDF/手册/采购记录/审批表按页定位）→ 复核候选排序 → 交付。仅用 Python 标准库，脚本随 Skill 安装在 `/skills/weekly-skill/scripts/`。

**输入**：`/input/case.json`（目标、资源/价格/预约合同、参数有限域、必需对照、3 个版本化候选方案、样本/伦理/确认项、source 材料）。

**输出**（`/app/output`）：`result.json`（含原 output_contract 全部字段 + case_id，顶层直接给 `decision/feasibility/recommended_plan/conditions/blockers/rejection_reasons`）、`review.json`（每项带逐字 `evidence_quote` + `evidence_locator`）、`verdict.json`、`comparison.json`、四态资源/时间样本/风险/伦理明细、`output-check.json`。

**关键流程**：
1. 七类检查项 + 判读标准（共 18 项）逐项判定，采用五值词表 `satisfied/not_satisfied/not_stated/needs_confirmation/not_applicable`，每项带 `criterion_source`、`locator` 与自动从原文提取的 `evidence_quote`（`verifiable=true`）；
2. 四态资源核验——"需采购"是货期条件、"不具备"是硬阻塞，严格区分；
3. 时间/成本逐步重算并核对硬阈值，样本-伦理进度匹配；
4. 风险五段路径与伦理审批路径；
5. 可执行结论 + 多候选固定规则排序 + 推荐方案与淘汰理由；
6. `evidence_coverage` 报告证据覆盖，`changes` 记录确定性核对动作，`verify-output` 强制顶层结论一致性。

**适用条件**：实验方案可行性/资源与风险审查、候选方案比较。不适用：写方案、文献综述、数据建模、论文写作、替代正式伦理/安全审批。

## 好效果：对比与增益

- **相对基础 Agent**：基础 Agent 倾向给定性建议清单、把缺失当满足、成本/时长无依据。本 Skill 把审查固化为 18 个带判据来源和定位的原子判定，缺失一律 `not_stated`，成本/时长从步骤重算并与声明值核对——审查质量与可核验性可结构性对比。
- **相对无 Skill 的同一版本**：同一 `case.json` + 同一方案因确定性脚本必得同一 `review`，满足"换个人复跑得到可比较结论"；`verdict` 把"有条件可行"的条件逐条写清，直接可供课题组决策，减少返工与补充材料轮次。
- **增益可验证**：判定词表、四态核验、算术重算、候选排序都是机器可核对的结构，不依赖文字自述；`verify-output` 的 `ok=true` 是硬性自检。
- **逐字证据落地（v2 核心改进）**：每条判定自动绑定方案原文片段与 JSON 路径，不依赖模型事后补写——示例 case 从 1/17 提升到 17/18 项可复核；`evidence_coverage` 与 `verify-output` 把"独立可复核"从口号变成硬性检查，直击"审查是否落到原文"这一最大评分项。
- **可执行决策**：顶层 `decision/feasibility/recommended_plan/rejection_reasons` 让结论无需解析嵌套 verdict 即可使用，并说明推荐哪个候选、为何淘汰其余——把"建议进一步确认"变成可落地决策。
- **可核验增益的本地证据**：19 项回归测试全部通过，覆盖四态区分、需采购≠阻塞、未写≠满足、判读标准缺失、参数越界、算术重算与不一致检测、伦理词边界无误报、逐字证据落地、顶层结论一致性、候选排序、输出契约保留与交付物齐全。

说明：本提交不编造平台分数、白板结果或正式案例答案；实际增益由平台固定案例的基础 Agent / Skill Agent 对照评测产生。示例中的数字均为接口演示，不代表真实厂商报价或已批准的实验方案。
