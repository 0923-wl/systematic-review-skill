---
name: evidence-bound-academic-writing
description: "面向「基于研究材料撰写/修改学术论文」的证据绑定式写作 Skill。当任务要求依据固定科研材料、实验记录、图表、参考文献或 case.json/task.md 产出可编辑论文稿件、章节稿、结果段、图注、引用核对、结构化写作结果或事实一致性复核时使用；覆盖材料索引、论断-来源映射、引用核验、章节完整性与输出契约校验。Triggers: academic paper writing, manuscript draft, results section, figure caption, citation verification, evidence mapping, 学术论文写作, 科研材料转写, 章节稿, 事实一致性, 引用核验."
---

# Evidence-Bound Academic Writing（证据绑定式学术写作）

## 1. 定位：四条判断标准与评分落点

本 Skill 聚焦一个明确问题：**把分散、异构的研究材料转写为「每一条事实与引用都可逐条回溯」的可编辑论文产物**。它不是提纲生成器，也不替代科研判断；所有内容来自真实输入文件。

题目明确要求判断本课题是否做对，看四件事；本 Skill 的落点如下：

| 题目判断标准 | 必须落在交付物中的具体内容 | 主要审计项 |
|---|---|---|
| **写得实**：数值、单位、样本量、统计显著性、图注、结论来自给定材料与真实文献，不自行补全 | 正文每个数值/单位/样本量/p 值/误差范围/图注都在 `evidence_map.json` 中有 `source_file + source_locator + verbatim_quote` | `N01`, `E03`, `X01` |
| **引得对**：每条引用真正支撑所在论断，作者、年份、期刊与 DOI 准确可查 | `citations` 逐条记录作者/年份/题名/期刊/卷期页码/DOI 及来源定位；论断 `claim_id` → `citation_key` 绑定，不认识就标 `[UNVERIFIED: ...]` | `F01`, `F02`, `E03` |
| **全得起来**：学科模板与任务要求的章节、图表、参考文献和声明字段齐备，缺失项显式标注 | 按 `task.md` 与 `case.json` 抽取章节/图/表/参考文献/数据可得性/伦理/利益冲突/基金/致谢，缺项写 `[MISSING_IN_MATERIALS: ...]` 并登记 `uncertainties` | `M01`, `M02`, `G01`, `U02` |
| **改得动**：保留章节层级、图注编号和引用格式，可直接在 Word/Markdown 继续修改并逐条复核 | `manuscript.md` + `manuscript.docx` 内容一致、保留 `#`/`##`/`###`、连续图号表号、引用键；改写任务附 `change_records` 与真实 `diff` | `D01`, `G01`, `C03`, `X03` |

**适用**：给定输入材料与明确写作要求（生成、改写、校对、格式化、双语、结构化结果）的论文/章节/摘要/结果段/图注/引用核对任务。
**不适用**：无材料的自由创作、必须联网检索未提供文献才能回答的问题（此时显式标注材料缺口，不补造实验事实）。

## 2. 六条硬规则（任何情况下不得违反）

1. **契约优先、逐字保留**：先读 `/input/case.json` 与 `/input/task.md`。`case_id` 与 `output_contract` 声明的**每一个原始字段**必须按原名、原类型出现在 `/app/output/result.json` 顶层，不得删改或改名；`output_contract` 可能是直接字段字典，也可能是 `{"fields": {...}}` / `{"required": [...]}` / 字段名列表，一律用 `pipeline.py` 解析出的 `/app/work/contract_fields.json` 为准，不得凭猜测另造一套契约字段。
2. **零补造**：数字、单位、样本量、统计显著性、图注编号、作者、年份、期刊、卷期、DOI 必须能在输入材料原文中找到。材料没有就写 `[MISSING_IN_MATERIALS: ...]` 并列入 `uncertainties`；禁止用「常见值」「合理推断」填空。实际输入文件和原论文是事实依据，不依据错误领域标签补造数据。
3. **逐条可回溯**：每条事实性论断在 `evidence_map.json` 中有记录，含 `claim_id`、正文原句、`source_file`、`source_locator`（页码/行号/表号/单元格）、`verbatim_quote` 与 `verification`（`direct` / `derived` / `missing` / `conflict`）；`derived` 必须附计算式与输入定位。
4. **显式标注不确定性**：材料冲突、口径不一致、缺图注、文献只有题名、扫描页未读取、引用格式不认识，必须进 `uncertainties` 与 `review_checklist.md`，写明冲突双方位置，不静默择一。
5. **诚实状态与可编辑性**：`result.json.status` 取 `completed` / `partial` / `failed`；部分完成必须列 `limitations`。正文与 `manuscript.docx` 内容一致，保留章节层级、图表编号与引用格式。
6. **增量保存、控制预算**：执行预算为 64 次模型请求、900 秒、每次响应 16384 tokens（含推理）。**先尽早写入一版诚实的 `/app/output/result.json`（`status: partial`）与 `manuscript.md`，再逐轮改进到 `completed`**，避免超时后无产物；不伪造软件状态或科学数据。

## 3. 快速开始（推荐路径，减少反复试错）

评测容器中 Skill 位于 `/skills/weekly-skill`，工作目录 `/app/work`，最终产物目录 `/app/output`。所有脚本路径用绝对路径：

```bash
mkdir -p /app/work /app/output
python /skills/weekly-skill/scripts/pipeline.py --input /input --work /app/work --output /app/output
python /skills/weekly-skill/scripts/audit.py contract --input /input --work /app/work
```

`pipeline.py` **只做机械准备，不替你写论文**，一次性产出：
- `/app/work/contract_fields.json`：`case_id`、`output_contract` 的原始声明形式与规范化后的**必填字段清单及类型**；
- `/app/work/case_profile.json`：写作动作、体裁/受众、章节/格式/字数/引用风格线索；
- `/app/work/inventory.json`：所有输入文件路径、大小、SHA-256、类型；
- `/app/work/extracted/*.txt` + `index.json`：按页/行/表带定位符的纯文本；
- `/app/work/fact_candidates.json`：数值+单位、百分比、p 值、样本量、DOI、作者-年份、图表题等候选事实及其精确位置；
- `/app/work/manuscript_skeleton.md`、`/app/work/evidence_map.template.json`。

> 脚本是辅助而非硬流程：若脚本因缺依赖或路径不同失败，按第 8 节降级为纯手工执行；绝不因脚本报错而中止任务，也不要把脚本的模板输出当成成品稿件。

## 4. 分步工作流

### Step 0 — 读取任务约束（必须先做）
读取 `/input/case.json` 与 `/input/task.md`，记录：`case_id`、写作动作、目标体裁与受众、章节清单、字数范围、语言、引用格式、图表要求、声明字段、`output_contract` 全部键。若 `task.md` 与 `case.json` 表述冲突，按 `case.json` 结构化字段执行并把冲突写入 `uncertainties`。

**按写作动作选择重点**（同一闭环，不同落脚点）：
| 动作 | 主产物 | 特别检查 |
|---|---|---|
| 生成（章节稿/结果段/图注） | 成品正文 + 证据台账 | 章节齐备、数值/图注来自材料、不写因果越界 |
| 改写 / 校对 | 修订稿 + `change_records` + `diff.md` | 用 `diff.py` 生成真实差异；保持原层级/编号/引用格式 |
| 格式 / 引用统一 | 格式化稿 + `citations` + `references.bib` | 作者/年份/期刊/DOI 逐项核对；引用闭合、无错配 |
| 双语 | 逐段对照稿 | 不自行增删信息，数值与引用两侧一致 |
| 结构化写作 | `result.json` + 表格/清单 | 保留全部契约字段，字段值与证据定位一一对应 |

### Step 1 — 盘点并读取真实材料
运行第 3 节 `pipeline.py`，**实际阅读** `/app/work/extracted/*.txt` 与 `inventory.json`；不要根据文件名或学科标签推测内容。检查图像、PDF 图表、表格、参考文献列表、补充材料；图像无法 OCR 时如实标注「图像内容未读取」。抽取细则见 `references/workflow_details.md`。

### Step 2 — 建立证据台账（核心增量）
以 `/app/work/fact_candidates.json` 为种子，补全 `/app/output/evidence_map.json`（结构见 `templates/evidence_map.template.json`）：
- 候选事实映射到正文句子；每条正文事实性论断均有 `source_file` + `source_locator` + `verbatim_quote`；
- `verification`：`direct`（原文直接给出）、`derived`（原文数字明确计算，附计算式）、`missing`（材料缺失）、`conflict`（多处口径冲突，列出全部位置）；
- 引用三元组：`claim_id` → `citation_key` → 文献条目（作者、年份、题名、期刊/出处、卷期页码、DOI），每项均需原文依据；核对不到逐项标 `[UNVERIFIED: ...]`，**绝不补写 DOI 或年份**；识别过度引用、装饰性引用与引用错配并记入 `uncertainties`。

### Step 3 — 受约束写作（尽早保存初版）
基于 `templates/manuscript_template.md` 与 `/app/work/manuscript_skeleton.md` 写出 `/app/output/manuscript.md`：
- 用任务要求的语言与体裁；双语按给定对照结构逐段对应；
- 只写台账已覆盖的事实；正文不出现台账外的具体数值或文献信息；
- 保留章节层级（`#`/`##`/`###`）、连续图号表号（图 1、表 1…）与图注表注；术语与缩写首次出现给出全称并全文统一；
- 引用采用任务指定格式（未指定时用 `[@key]` 或 `(Author, Year)` 并与 `references.bib` / 参考文献列表一致）；
- 缺失章节/声明不删除，写 `[MISSING_IN_MATERIALS: ...]` 或 `[NEEDS_HUMAN_CONFIRMATION: ...]`；
- 区分趋势描述与因果断言：材料未支持因果设计时用「相关/伴随/观察到」，不写「导致/证明」。
- **此时立即写一版 `status: partial` 的 `result.json` 落盘**，再进入审计与修订。

### Step 4 — 机械审计与修订回路
```bash
python /skills/weekly-skill/scripts/audit.py --input /input --work /app/work --output /app/output
```
审计覆盖契约字段与非空值、引文原文逐字匹配、正文数值与 DOI 来源、引用键闭合与文献元数据、章节/图表编号连续性、摘要-结果与 Methods-Results 数值一致、术语/缩写一致、占位符与缺项登记、因果措辞、可编辑 DOCX 与真实预览，并给出**评分关键词覆盖提示**（`rubric_hints`）。**必须修复所有 `fail` 项**后重跑审计；最多 3 轮修订，遵守 900 秒 / 64 请求 / 16384 tokens 预算；无法消除的 `warn` 写入 `uncertainties` 与 `review_checklist.md` 并说明原因。规则详见 `references/citation_and_consistency.md`。

### Step 5 — 导出可编辑产物与真实预览
```bash
python /skills/weekly-skill/scripts/docx_export.py /app/output/manuscript.md /app/output/manuscript.docx
python /skills/weekly-skill/scripts/preview.py /app/output/manuscript.md /app/output/preview /app/output/manuscript.docx
```
`docx_export.py` 仅依赖 Python 标准库，保留标题层级、段落、表格、图注/表注与引用；`preview.py` 优先用 LibreOffice 把真实 DOCX 渲染为 PDF 再转 PNG，否则用 PyMuPDF 渲染稿件，均不可用时在 `/app/output/preview/preview_status.json` 诚实写明原因（**不伪造预览**）。改写任务另跑 `diff.py <原稿> /app/output/manuscript.md /app/output/diff.md`。

### Step 6 — 组装最终 `result.json`
顶层**必须**包含 `case_id` 与第 2 节规则 1 解析出的全部 `output_contract` 字段：
- 字段语义像正文/稿件/内容（manuscript/text/content/draft/section…）时填**完整稿件正文**，另附 `manuscript_path` 指向文件；
- 字段语义像路径/文件名（path/file/docx_url…）时填相对路径，并同时附正文到辅助字段；
- 字段在材料里无法确定时，保留原字段名，填带 `[MISSING_IN_MATERIALS: ...]` 的字符串或 `null`，**同时**在 `uncertainties` 说明，不得省略字段；
- 按第 5 节补齐三大块辅助字段（`deliverable`、`evidence_and_sources`、`version_and_boundaries`）、`status`、`change_records`、`uncertainties`、`limitations`、`audit_summary`、`reproduction`；
- 重跑 `audit.py` 确认 `C01`/`C01b` 无 `fail`。

### Step 7 — 交稿前自查
1. `result.json` 合法，含 `case_id` 与全部 `output_contract` 字段且非空（或有显式缺项说明）；
2. 稿件是成品文本而非提纲/建议，含任务要求的章节、图表、参考文献与声明；
3. 每个数值、单位、样本量、p 值、DOI、作者年份都能在 `evidence_map.json` 指回具体材料位置；
4. 冲突与缺口已显式标注，未无依据补全；
5. `manuscript.md` 与 `manuscript.docx` 内容一致且可编辑，预览真实或诚实说明不可用；
6. `audit_report.json` 无未修复 `fail`，`review_checklist.md` 列出人工复核点。

## 5. 交付物三大块骨架（对齐题目输出要求）

题目「Skill 运行后的输出要求」要求每案例返回：输入标识、主结果、证据/来源定位、运行状态和不确定性。除保留原始 `output_contract` 字段外，在 `result.json` 顶层补齐以下三块辅助字段（不覆盖、不替换契约字段）；**同时在顶层保留扁平字段 `change_records`、`uncertainties`、`limitations`**（内容与 `version_and_boundaries` 一致），并在 `uncertainties[].description` 中复述稿件里的对应标记原文（如 `[MISSING_IN_MATERIALS: ...]`），便于通用评估器与机器审计直接读取：

```json
{
  "case_id": "<与 /input/case.json 逐字一致>",
  "<output_contract 的原始字段逐一照抄并填入真实值>": "...",
  "status": "completed | partial | failed",
  "deliverable": {
    "target_text": "<可编辑稿件/改稿/引用格式结果/结构化写作产物正文，与 manuscript.md 一致>",
    "genre": "<体裁>", "audience": "<受众>",
    "format": "<章节/字数/引用格式/语言要求>",
    "manuscript_path": "manuscript.md", "docx_path": "manuscript.docx"
  },
  "evidence_and_sources": {
    "evidence_map_path": "evidence_map.json",
    "source_index": [{"source_file": "...", "used_for": ["结果"], "locators": ["p.1.L5"]}],
    "fact_claim_count": 0,
    "no_outside_facts": true
  },
  "version_and_boundaries": {
    "change_records": [{"order": 1, "target": "...", "action": "create|revise|delete|flag", "before": null, "after": "...", "basis": "文件:定位"}],
    "diff_path": "diff.md",
    "uncertainties": [{"id": "U001", "type": "missing|conflict|unverifiable_citation|unreadable_material|runtime_limit", "description": "...", "evidence_locators": [], "suggested_human_action": "..."}],
    "limitations": []
  },
  "reproduction": {"skill": "evidence-bound-academic-writing", "steps": ["pipeline.py", "evidence_map.json", "manuscript.md", "audit.py", "docx_export.py", "preview.py"]}
}
```

## 6. 输出目录约定

```text
/app/output/
├── result.json               # 必需：case_id + output_contract 全部字段 + 三大块 + 状态/来源/不确定性
├── manuscript.md             # 必需：可编辑主稿件（Markdown）
├── manuscript.docx           # 推荐：可编辑 Word 稿件（保留层级/编号/引用）
├── evidence_map.json         # 必需：论断-来源-引用映射与修改记录
├── references.bib            # 若涉及引用：结构化文献条目（未核实项显式标注）
├── review_checklist.md       # 必需：人工复核点、材料冲突、缺口
├── audit_report.json         # 推荐：机械审计明细与评分关键词覆盖提示
├── diff.md                   # 改写/校对任务：真实差异与修改留痕
└── preview/                  # 真实 PDF/PNG 预览 + preview_status.json
```

## 7. 异常处理

| 情形 | 处置 |
|---|---|
| 材料缺图注/图号 | 不编造图题；标 `[MISSING_IN_MATERIALS: figure caption]`，列入 uncertainties |
| 图表与正文数字冲突 | 两者都记录，标 `conflict`，给出各自定位，交人工确认，不擅自改数 |
| 文献只有题名、无作者/年份/DOI | 保留已有字段，其余写 `[UNVERIFIED: author/year/doi]`，不得联网猜补 |
| 引用格式不认识 | 保留原文引用串，按出现顺序编号并登记 `citations`，说明格式未识别 |
| 材料超长或文件过多 | 先按 `inventory.json` 分类，优先读 `case.json`/`task.md` 指定主材料；在 `limitations` 说明未覆盖文件 |
| PDF 为扫描件、OCR 不可用 | `status: partial`，`limitations` 注明「扫描页未读取」，不得凭文件名补数据 |
| `output_contract` 为嵌套/非字典结构 | 以 `/app/work/contract_fields.json` 的规范化字段清单为准，保留全部原字段名 |
| 输入路径不是 `/input` | 用 `--input` 指向实际目录；不硬编码文件列表 |
| 脚本依赖缺失 | 使用标准库降级路径；仍失败则手工完成清单与审计并在 `limitations` 如实记录 |

## 8. 资源索引

| 路径 | 用途 |
|---|---|
| `scripts/pipeline.py` | 盘点、带定位抽取、事实候选、契约解析（含嵌套）、骨架生成 |
| `scripts/audit.py` | 契约完整性/非空、数值与引文溯源、引用闭合与元数据、章节/编号、一致性、评分关键词提示 |
| `scripts/docx_export.py` | 纯标准库 Markdown → 可编辑 DOCX 导出 |
| `scripts/preview.py` | 真实 DOCX→PDF/PNG 预览，不可用时诚实记录 |
| `scripts/diff.py` | 改写/校对任务的真实差异与结构化修改记录 |
| `templates/manuscript_template.md` | 论文结构与标注约定模板 |
| `templates/evidence_map.template.json` | 证据台账 JSON 结构模板 |
| `templates/result.template.json` | `result.json` 三大块骨架模板 |
| `references/workflow_details.md` | 抽取细节、定位符规范、双语/改写/校对任务处理细则 |
| `references/citation_and_consistency.md` | 引用格式、DOI 核验、数值/单位/显著性一致性检查清单 |
| `examples/minimal_example.md` | 标明为「示例」的最小调用样例（非任何正式案例结果） |

所有脚本为 UTF-8 文本，仅使用 Python 3 标准库；检测到 `pymupdf`/`fitz`、`pypdf`、`pdfplumber`、`python-docx`、`openpyxl`、`PIL`、LibreOffice 时自动增强。无隐藏依赖、无网络调用、无预置答案。
