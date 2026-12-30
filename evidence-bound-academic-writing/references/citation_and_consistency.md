# 引用核验与一致性检查清单

## 1. 论断—引用—文献三元绑定

每条带引用的论断必须同时满足：
1. 论断本身在 `evidence_map.json.evidence` 中有 `claim_id` 与 `source_file`/`source_locator`；
2. `citation_keys` 中的键在 `citations` 表中存在，并在正文以任务指定格式出现；
3. `citations` 条目的作者、年份、题名、期刊/出处、卷期页码、DOI 均能在输入材料中找到；缺少任何一项写 `[UNVERIFIED: 字段]`，不得凭记忆补全。

常见格式（按任务优先）：
- GB/T 7714：`[1] 作者. 题名[J]. 期刊, 年, 卷(期): 起止页码. DOI:...`
- APA 7：`Author, A. (Year). Title. Journal, Volume(Issue), pages. https://doi.org/...`
- Vancouver：`1. Author AA, Author BB. Title. Journal. Year;Vol(Issue):Pages. doi:...`
- Nature：`Author, A. & Author, B. Title. Journal Volume, Pages (Year).`
- IEEE：`[1] A. Author and B. Author, "Title," Journal, vol. X, no. Y, pp. A–B, Year.`

DOI 核验规则：只接受材料中明文出现的 `10.xxxx/...` 字符串；正则命中不等于真实可查，若材料未给出文献元数据，状态写 `unverified`，并把该条列入 `uncertainties`（`type: unverifiable_citation`）。

## 2. 事实一致性核对表（成稿前逐条勾选）

- [ ] **数值与单位**：结果段、图注、表注、摘要中的同一指标数值、单位、小数位完全一致；误差项（SD/SEM/CI）含义未混淆。
- [ ] **样本量**：`n` / `N` 在方法、结果、图注、表注一致；亚组样本量与总数关系自洽；材料未给出则标缺失。
- [ ] **统计显著性**：p 值、检验方法、显著性标记与材料一致；「趋势」不写成「显著差异」，「相关」不写成「因果」。
- [ ] **图表对应**：正文提到的每个图/表都有对应编号与图注/表注；编号连续；图表内容与正文描述一致；缺图注显式标注。
- [ ] **摘要与结论**：摘要中的定量结论均出现在结果段；结论未超出材料支持范围。
- [ ] **方法与步骤**：方法段所列试剂、仪器、参数、分组均来自材料；材料未说明的步骤不自行补写。
- [ ] **章节与声明**：任务要求的章节、参考文献、数据可得性/伦理/利益冲突/基金/致谢字段齐备，缺失项显式标注而非删除。
- [ ] **引用对应**：每条引用支撑其所在句；无装饰性引用、无错配、无臆造 DOI。
- [ ] **可编辑性**：Markdown 层级清晰，图注/表注编号保留，引用格式统一，DOCX 与 Markdown 内容一致。

## 3. `audit.py` 检查项与处置

| 编号 | 检查 | 级别 | 处置 |
|---|---|---|---|
| R01–R03 | result.json 合法性、case_id、status | fail | 立即修复 |
| C01 | output_contract 全部字段齐备（含嵌套 `fields`/`required` 形态） | fail | 以 `/app/work/contract_fields.json` 为准补齐原名字段 |
| C01b | 契约字段非空或已登记缺项 | fail / warn | 填真实值；确实缺失则写标记并登记 `uncertainties`，不得静默 null |
| C02–C03 | uncertainties / change_records | warn | 补全记录 |
| M01–M02 | 稿件长度与必需章节 | fail / warn | 写成成品并补章节或显式标注 |
| E01–E04 | 证据台账结构与引文原文匹配 | fail / warn | 修正 source_file、locator、verbatim_quote |
| N01 | 正文数值/DOI 可回溯性 | fail | 删除无依据数值或补入真实证据 |
| F01 | 引用键闭合 | fail / warn | 在 citations 表登记或删除悬空引用 |
| F02–F03 | 文献元数据核验与装饰性引用 | warn | 缺项标 `[UNVERIFIED: ...]`；删除未被论断支撑的引用 |
| G01 | 图表编号连续性 | warn | 修正编号或说明 |
| X01 / X04 | 摘要-结果、方法-结果数值一致性 | warn | 核对并修订 |
| U01–U02 | 占位符规范与缺项登记 | warn | 使用约定标记并同步 uncertainties |
| X02 | 因果措辞 | warn | 改为相关性表述或给出因果依据 |
| X03 | 术语与缩写统一 | warn | 统一缩写与全称用法 |
| D01 / D02 | 可编辑 DOCX 与真实 PDF/PNG 预览 | warn | 运行 docx_export.py 与 preview.py；不可用时诚实记录 |
| rubric_hints | 评分关键词覆盖提示（非失败项） | advisory | 按提示补齐正文/台账中的对应内容 |

`fail` 必须清零；`warn` 若无法消除，必须在 `uncertainties` 与 `review_checklist.md` 说明原因。
