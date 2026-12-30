# 基于研究材料的学术论文写作 Skill —— 提交说明

作品名称：**Evidence-Bound Academic Writing（证据绑定式学术写作）**
Skill 入口：`SKILL.md`（frontmatter `name: evidence-bound-academic-writing`）
GitHub 公开作品目录：`https://github.com/0923-wl/systematic-review-skill/tree/main/evidence-bound-academic-writing`

## 一、好任务：解决什么真实问题，为什么值得做

把实验记录、图表、CSV/XLSX、PDF、参考文献清单转写成论文时，通用 Agent 最高频的失败不是「写得不好看」，而是**无法证明每个字来自哪里**：自行补出样本量、单位、p 值和 DOI；把相关趋势写成因果结论；引用与论断错配；章节、图注、数据可得性声明缺项；输出不可编辑的建议而非可继续修改的稿件。

本任务的价值在于把「材料 → 稿件」变成一个**可复核、可编辑、可对照**的过程：平台用固定 3 个案例分别跑基础 Agent 与加载 Skill 的 Agent，能够客观衡量事实一致性、引用对应、章节完整与编辑可用性的真实增益，而不是靠文字自述。题目明确的四条判断标准——**写得实、引得对、全得起来、改得动**——以及「目标产物 / 事实与来源映射 / 版本与边界」三项输出要求，恰好对应科研写作中最容易返工、也最影响可信度的环节。

本作品聚焦一个明确问题：**证据绑定的研究材料转写与成稿前审计**，不试图构建完整论文写作系统。

## 二、好作品：怎么用、关键流程、输入输出与适用条件

### 加载与调用

评测时 Skill 安装到 `/skills/weekly-skill`，Agent 读取 `SKILL.md` 后按六条硬规则执行。所有路径为绝对路径：

```bash
mkdir -p /app/work /app/output
python /skills/weekly-skill/scripts/pipeline.py --input /input --work /app/work --output /app/output
python /skills/weekly-skill/scripts/audit.py contract --input /input --work /app/work
```

随后 Agent 阅读 `contract_fields.json` / `case_profile.json` / `fact_candidates.json` 与抽取文本，填写 `evidence_map.json`、撰写 `manuscript.md`，并**尽早落盘一版 `status: partial` 的 `result.json`**，再执行：

```bash
python /skills/weekly-skill/scripts/audit.py --input /input --work /app/work --output /app/output
python /skills/weekly-skill/scripts/docx_export.py /app/output/manuscript.md /app/output/manuscript.docx
python /skills/weekly-skill/scripts/preview.py /app/output/manuscript.md /app/output/preview /app/output/manuscript.docx
python /skills/weekly-skill/scripts/diff.py <原稿> /app/output/manuscript.md /app/output/diff.md /app/output/change_records.json
```

### 关键流程（七步闭环）

1. **契约解析（动态、不猜字段）**：`pipeline.py` 直接从 `/input/case.json` 读取 `case_id` 与 `output_contract`，兼容直接字段字典、`{"fields": {...}}`、`{"required": [...]}` 与字段名列表，输出 `/app/work/contract_fields.json`；`audit.py contract` 可随时复核必填字段。`result.json` 逐字保留全部原始字段，绝不另造一套契约字段。
2. **带定位抽取**：递归盘点文件（路径/大小/SHA-256），用 PyMuPDF/pdfplumber/pypdf、python-docx 或标准库 OOXML、openpyxl、csv 抽取带 `p.3.L12` / `row.7` / `T1.R3` 等定位符的文本，并自动收割数值+单位、百分比、p 值、样本量、DOI、作者-年份、图表题等事实候选。
3. **证据台账**：每条正文事实性论断绑定 `claim_id → source_file → source_locator → verbatim_quote → verification(direct/derived/missing/conflict)`；引用再绑定 `citation_key → 文献条目`（作者/年份/题名/期刊/卷期页码/DOI 及来源定位），未核验字段标 `[UNVERIFIED: ...]`，识别过度引用、装饰性引用与引用错配。
4. **受约束写作**：按题目四条判断标准与骨架写出成品章节稿，保留章节层级、连续图/表编号、引用格式与术语/缩写统一；缺失项写 `[MISSING_IN_MATERIALS: ...]` / `[NEEDS_HUMAN_CONFIRMATION: ...]` 并同步 `uncertainties`；区分相关与因果。
5. **机械审计与修订回路**：`audit.py` 执行 20+ 类检查（契约字段齐备与非空、引文原文逐字匹配、正文数值与 DOI 可回溯、引用闭合与元数据、章节与编号连续、摘要-结果与 Methods-Results 一致、术语/缩写一致、缺项登记、因果措辞、DOCX 与真实预览、评分关键词覆盖提示 `rubric_hints`），最多 3 轮修订；`fail` 必须清零。
6. **可编辑导出与真实预览**：纯 Python 标准库导出保留标题层级、表格、图注/表注与引用的 `manuscript.docx`；`preview.py` 优先用 LibreOffice 把真实 DOCX 渲染为 PDF 再转 PNG，否则用 PyMuPDF 渲染稿件，均不可用时在 `preview_status.json` 诚实记录原因（不伪造预览）；改写任务用 `diff.py` 生成真实 unified diff 与结构化 `change_records`，并核查层级/编号/引用格式保留情况。
7. **三大块交付物组装**：`result.json` 顶层包含 `case_id`、全部原始 `output_contract` 字段，以及对齐题目的 `deliverable`（目标产物）、`evidence_and_sources`（事实与来源映射）、`version_and_boundaries`（版本与边界）三块和扁平 `change_records`/`uncertainties`/`limitations`；`status` 诚实反映 `completed`/`partial`/`failed`。

### 输入输出与适用条件

- **输入**：`/input` 下的 `case.json`、`task.md` 及任意文本/PDF/DOCX/XLSX/CSV/图片材料；不依赖作者个人文件或联网检索。
- **输出**：`/app/output/result.json`、`manuscript.md`、`manuscript.docx`、`evidence_map.json`、`review_checklist.md`、`audit_report.json`、`references.bib`（涉及引用时）、`diff.md`（改写/校对时）及可选真实 PDF/PNG 预览。
- **适用**：有明确输入材料与写作要求的生成/改写/校对/格式化/双语/结构化论文任务。
- **限制**：扫描件无 OCR、文献元数据缺失、材料冲突时均显式标注并进入 `partial` 或 `uncertainties`，不臆造数据；执行预算 64 次模型请求 / 900 秒 / 16384 tokens 每响应。

## 三、好效果：对比与可核验证据

**对照方式**：本作品的设计目标是与同案例基础 Agent 对照，由平台提供 3 个固定案例、白板与基础 Agent 结果；此处**不编造任何官方分数或对照数值**。

**可核验的自测证据**（使用自建合成案例，非任何正式案例结果，未包含在提交包中）：
- **嵌套契约 + 异名字段案例** `synth-nested-002`：`output_contract.fields` 声明 `draft_text` / `source_ledger` / `review_flags` / `docx_preview_status`，`pipeline.py` 正确识别 `nested:fields:dict`、写作动作 `revise`、8 个章节/声明、GB/T 7714 与 7 条事实候选；`audit.py contract` 准确回读 4 个必填字段。
- 完整链路运行后 `audit.py` 得 **0 fail / 3 warn / 19 pass**，评分关键词覆盖 **100%**；`diff.py` 生成 38 行真实 unified diff 与结构化修改记录；DOCX 7 个 OOXML 部件 XML 合法；PDF/PNG 预览真实生成（PNG 33,082 bytes）。
- **直接契约回归案例** `smoke-demo-001`：同样 0 fail / 3 warn / 19 pass，证明兼容直接字段字典形态。
- **负向注入验证**：删除一个契约字段、将另一个字段静默置 `null`、并在稿件注入材料外的 `9.99 ng/mL` 后，`audit.py` 准确报出 `C01`（字段缺失）、`C01b`（静默空值）、`N01`（数值不可回溯）三项 fail——证明伪造内容与契约蒙混可被机器拦截。

**预期增益及机制**：相对通用 Agent 直接写作，本 Skill 新增「带定位事实候选 → 证据台账 → 引文逐字核验 → 动态契约字段审计 → 真实差异与纯标准库可编辑 DOCX/真实预览」回路，可同时降低事实补造、引用错配、章节缺项与返工轮次；增益是否成立以平台固定案例的实际对照结果为准。

## 四、资源清单与复用说明

全部为 UTF-8 文本（14 个文件，约 65 KB），无二进制、无软链、无凭证：

- `SKILL.md`：触发条件、四条判断标准与评分落点、六条硬规则、七步工作流、三大块交付物骨架、异常处理
- `scripts/pipeline.py`、`audit.py`、`docx_export.py`、`preview.py`、`diff.py`：纯标准库优先、可选依赖增强
- `templates/manuscript_template.md`、`evidence_map.template.json`、`result.template.json`
- `references/workflow_details.md`、`references/citation_and_consistency.md`
- `examples/minimal_example.md`：明确标注为「示例」的最小调用流程（虚构数据，不作正式答案）
- `SUBMISSION.md`、`GITHUB_URL.txt`

任何人可在任意 Python 3 环境运行 `scripts/` 下的脚本复现抽取、审计、差异与导出流程；脚本无网络调用、无隐藏依赖、无预置答案。
