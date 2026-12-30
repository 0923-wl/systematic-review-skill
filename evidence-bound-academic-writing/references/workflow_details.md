# 抽取与写作细则

## 1. 定位符（source_locator）统一规范

| 材料 | 定位符示例 | 说明 |
|---|---|---|
| PDF | `p.3.L12`、`p.4.table.1.row.5` | 页码从 1 开始；表格抽取时附行列 |
| DOCX | `P14`、`T2.R3` | 段落序号、表格序号与行号 |
| XLSX | `Sheet1!row.7` | 工作表名加行号；需要时补单元格列 |
| CSV/TSV | `row.7` | 表头为 row.1 |
| MD/TXT/JSON/BIB | `L42` | 原始文件行号 |
| 图像 | `metadata` / `OCR.L5` | 仅当 OCR 真实可用时使用 OCR 文本 |

`pipeline.py` 已在 `/app/work/extracted/` 生成 `[locator] text` 行，审计脚本按相同前缀读回并核对 `verbatim_quote`，因此台账中的引文必须逐字或仅规范化空白后与原行一致。

## 2. 按任务动作调整写法

- **生成章节稿**：先用 `manuscript_skeleton.md` 建章节，再逐段写入台账覆盖的事实；输出成品稿件而非提纲。
- **改写/润色**：先逐句对照原稿标出哪些数值、引用和结论属于「保留」，哪些属于「修改」；运行 `diff.py <原稿> /app/output/manuscript.md /app/output/diff.md /app/output/change_records.json` 生成真实 unified diff 与结构化 `change_records`，并核查章节层级、图/表编号与引用格式是否保留；不得借改写新增事实。
- **校对/事实一致性检查**：除主稿外输出逐条差异清单（`review_checklist.md`），把正文-图表、摘要-结果、方法-步骤、引用-文献四处冲突全部列出并给出定位。
- **格式/引用统一**：仅统一格式与标点，不改动论文实质内容；`evidence_map.json.citations` 记录每条文献的规范化字段与核验状态。
- **双语写作**：按任务给定的段落/章节对应关系组织，两种语言的信息量严格一致，避免某一语言补出额外数值或结论；数值与引用键保持完全一致。
- **结构化写作结果**：在 `result.json` 的 `output_contract` 字段中给出结构化条目，同时保留可编辑正文与证据映射。

## 3. 材料读取优先级与预算控制

评测预算有限（64 次模型请求、900 秒）。建议：
1. 一次运行 `pipeline.py` 获取全部机器可抽取信息，避免逐个文件反复试探；
2. 先读 `contract_fields.json`、`case_profile.json` 与 `task.md`，明确要求后再读 `fact_candidates.json` 与关键抽取文本；尽早写入一版 `status: partial` 的 `result.json` 与 `manuscript.md` 落盘；
3. 大材料按 `inventory.json` 排序，优先读被任务点名的文件、含数值/表格/文献的段落；
4. 图像、扫描 PDF 若无法读取，写明 `unreadable_files`（来自 pipeline 摘要）与 `limitations`，不要为了「看起来完整」而编造。

## 4. 常见陷阱与正确做法

| 陷阱 | 正确做法 |
|---|---|
| 把图名当图注内容 | 图注只能写原文出现的图注；缺图注标 `[MISSING_IN_MATERIALS: figure caption]` |
| 把 p<0.05 写成「显著改善/证实有效」 | 按原文统计量陈述，不超出研究设计与样本量做因果或临床推论 |
| 从常识补样本量、单位、置信区间 | 标 `[MISSING_IN_MATERIALS: n / unit / CI]` |
| 引用「著名文献」补背景 | 只引用材料给出的文献条目；核对不到 DOI 就标 `[UNVERIFIED: doi]` |
| 摘要里的数字与结果段不一致 | 以原始材料定位为准，修订后重跑 `audit.py` 的 X01 检查 |
| 生成提纲代替稿件 | 主稿件必须是完整成文段落；`audit.py` 的 M01 会拦截过短稿件 |
