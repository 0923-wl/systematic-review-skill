---
name: paper-to-academic-ppt-architect
description: "把论文与组织方真实 PPTX 母版/起始稿转成主线成立、页级证据可回溯、讲稿不复读、可编辑且能真实渲染的学术汇报演示文稿。当任务属于论文转学术 PPT、学术汇报组织页面、页级证据映射、按模板生成可编辑 PPTX 时使用。提供 init/build/verify 确定性流水线与 18 项机检门禁，覆盖官方 16 个评分点与 6 个突破方向。不适用于论文精读结论生成、科研绘图美化与学术写作润色。"
license: MIT
metadata:
  version: "1.0.0"
  compatibility: "Python 3.9+ 标准库核心；python-pptx / LibreOffice / PyMuPDF 为可选增强"
---

# 论文转学术 PPT 证据链构建器（Paper → Academic PPT Architect v1.0.0）

> **一句话**：不是把段落切成行，而是把论文做一次**结构重写**：问题 → 方法 → 证据 → 结论 → 限制，
> 一页一个结论式主张，主张背后挂着论文里真实存在的图、表、数据或原句，
> 在给定模板的母版/占位符/字号/配色/页脚里排得下、讲得通、打开就能放映，且别人按记录能复跑出同一版式。

## 0. 立刻执行（评测环境，不要探索）

```bash
export SKILL_ROOT="${SKILL_ROOT:-/skills/weekly-skill}"
# ① 一条命令：读真实 case.json 与 /input，产出索引、模板体检、页级骨架、早期合规检查点
python3 "$SKILL_ROOT/scripts/deckstudio.py" init \
  --case /input/case.json --input /input --work /app/work --output /app/output

# ② 唯一的写作动作：读 /app/work/case-brief.md 与 deck-spec.starter.json，
#    写出 /app/work/deck-spec.json（页级主张/要点/图引用/备注/Q&A/限制），可另写 /app/work/answer.md
#    （不要在此步调脚本、不要复述文件内容、不要把整篇论文塞进上下文）

# ③ 一条命令：生成可编辑 PPTX + 真实预览 + 页级证据映射 + 18 项门禁 + result.json
python3 "$SKILL_ROOT/scripts/deckstudio.py" build \
  --spec /app/work/deck-spec.json --case /input/case.json --input /input \
  --work /app/work --output /app/output

# ④ 他人复核（不修改交付物）
python3 "$SKILL_ROOT/scripts/deckstudio.py" verify --output /app/output --case /input/case.json
```

**预算护栏**：官方为 64 次模型请求 / 900 秒 / 单次 16384 tokens。本 Skill 只要求 **2 条脚本命令 + 1 次写作 + 1 条复核命令**，
主要耗时在确定性脚本而非模型往返。`init` 会立刻写出**契约完整、诚实标注为 partial 的 `/app/output/result.json` 检查点**；
即使模型写作失败，`build` 会自动以确定性 starter 兜底并如实降级，绝不出现零产物或空壳。

## 1. 适用条件与边界

| 适用 | 不适用（题面明确排除） |
|---|---|
| 从论文/研究材料提取主线、组织页结构、页级图表引用与证据保留 | 论文精读结论的生成 |
| 生成与页面对应但不复读页面文字的讲稿备注、Q&A 备答 | 科研绘图本身的图形设计与美化 |
| 在给定模板母版/布局/占位符/字号/配色/页脚内排布内容 | 学术写作润色 |
| 可编辑 PPTX、真实渲染预览、字体/版本/修改记录、他人复跑 | 编造数字、图号、单位、定位符或平台分数 |

相邻课题（文献解析、图表解析、绘图、循证汇报内容组织）的产出**可以作为输入**，但本 Skill 只对
「论文内容如何变成可讲、可核验、可编辑的学术 PPT」负责。

## 2. 输出契约（artifact 家族，逐字保留 `/input/case.json` 的 `output_contract`）

`/app/output/result.json` 必须包含原契约全部字段，`case_id` 逐字复制，`status` 只用 `ok|partial|unable|input_error`：

| 字段 | 本 Skill 的落地方式 |
|---|---|
| `case_id` | 从 case.json 逐字复制；缺失即 `input_error`，绝不自编号 |
| `status` | 由 18 项门禁与真实产物判定；非 ok 必写 limitations/uncertainties |
| `editable_source` | 可编辑 `.pptx` 路径、引擎、页数、备注数、母版保留、布局索引、sha256、结构检查 |
| `export_artifact` | 导出 PDF、逐页 PNG、离线 HTML 预览、渲染引擎、dpi、字体风险、软件版本 |
| `content_map` | 每页元素 → `source_rel` + `locator` + 原文短引 + 5 级命中级别 + 图号/单位/条件/证据强度 |
| `compliance_checks` | 18 项门禁的**实测值**（数字或字面结果）与 pass，附评分点/突破方向标签 |
| `exceptions` | 失败门禁、降级路径、缺图/无文字层/缺渲染器/Q&A 缺失等逐条说明 |

扩展字段（题面「结构化结果」要求）：`sources`、`slide_plan`、`presentation_meta`、`evidence_map`、
`page_gold_standard`、`render_and_version_record`、`speaker_notes`、`qa_prep`、`uncertainties`、
`limitations`、`change_log`、`run_status`、`output_contract`。详见 `references/output-contract.md`。

## 3. 六条突破方向如何被真实执行（不是写进文档，而是写进流程与门禁）

| 方向 | 落地文件 / 门禁 |
|---|---|
| B1 论文主线提取 | `deck-spec.json` 的 `narrative_role` 顺序 + `case-brief.md`；G03/G04 检查问题→方法→证据→结论→限制与页级锚定率 |
| B2 页结构与信息分层 | `slides[]` 的 title/claim/bullets/duration_min/is_backup；G05/G06/G07 检查页数上限、时长、唯一行动标题、单页密度 |
| B3 图表引用与证据保留 | `slide-evidence-map.csv`、5 级引语命中、数值逐字核对；G08/G09/G10/G11/G12 |
| B4 讲解逻辑与备注 | `speaker-notes.md`、Jaccard 防复读、过渡/强调/补证三类标记、Q&A 预案；G13 |
| B5 模板约束与版面适配 | `template-inventory.json` 读真实母版/布局/占位符/主题色/字号/页脚；G14/G15 检查布局索引、字号下限、长标题、多图并列、大表格 |
| B6 导出渲染与可编辑性 | python-pptx 或纯标准库 OOXML、LibreOffice→PDF→PNG、字体发现、repro-manifest；G16 检查结构、预览、字体风险 |

评分点（16 个）与门禁、交付文件的逐项映射见 `references/scoring-map.md`；突破方向细则见 `references/breakthrough.md`。

## 4. 写作 `deck-spec.json` 的硬规则（决定实际效果 40 分）

Starter 已给出页数、角色、布局索引和字段骨架。**只填真实内容**：

1. **主线不是段落顺序**：`narrative_role` 依次为 problem / method / evidence / conclusion / limitation；
   结论句写进 `title`（Action Title），全稿不重名，不写「实验结果」「方法」这类目录词。
2. **一页一主张**：`bullets` ≤ 5 条，每条 ≤ 2 行；单页词数受 `output_contract`/case 约束（默认 ≤80 词或等量 CJK 字）；
   长段落改写为可讲述的短语，细节下沉到 `speaker_notes` 或 `is_backup` 页。
3. **数值、单位、方法名逐字来自材料**：不得换算、不得补单位、不得补 n、不得把示意图当实验数据、
   不得把他人结果当本文结果。`figure_kind` 与 `evidence_type` 必须如实标注。
4. **每页至少一个 `sources[]`**：`source_rel` + `locator`（`p<页>b<块>` / `L起-L止` / 图号）+
   可在材料里逐字命中的 `quote`；附 `figure_id`、`unit`、`condition`、`evidence_strength`。
5. **讲稿 ≠ 复读**：`speaker_notes` 说明过渡、强调点、被问到时的补充证据，与页面要点 Jaccard ≤ 0.72；
   `qa_prep` 至少 3 条高概率追问，绑定 `ref_slide_no` 与备用页。
6. **模板优先**：`mode` 由 init 推断（from_template / adapt_existing / from_scratch）；
   `layout_index` 只取 `template-inventory.json` 里真实存在的索引；不覆盖母版、主题色、页脚与字号层级。
7. **不确定就写进 `uncertainties` / `limitations`**：缺失不是 0、不是默认值、不是常识补齐。
   字面命中不等于语义正确；引用前确认该句确实在陈述你要的结论（否定词、条件从句、主谓宾）。

## 5. 异常处理（可靠体验 10 分）

`references/failure-modes.md` 给出 12 类异常的识别与处置；脚本把识别到的异常写入
`exceptions` / `uncertainties` 并降级，绝不假称成功。常见情况：

- 扫描件/无文字层 → `no_text_layer` + 可读页清单；加密 PDF → 只读解析失败即 `unable`；
- 图片型表格/公式 → `image_table`，不手造行与数值；图表无法提取 → 保留图号与图注文字说明；
- 模板占位符不足 → 复用最接近版式并记录 `layout_index` 回退；
- 字体缺失 → `font_risks` + 嵌入字体清单；页数超限 → 删支撑性细节页并写 `change_log`；
- 缺 office 渲染器 → `runtime_blocked`，逐页保底 PNG 明确标为 `fallback_raster_not_office`，**不伪称 PDF/office 渲染**；
- 缺 python-pptx → 纯标准库 OOXML 路径（模板克隆或最小自带母版包），保证可打开可编辑。

## 6. 依赖与资源

- **必需**：Python 3.9+ 标准库（`zipfile` + `xml.etree` 完成 OOXML 读写），无网络、无凭证、无第三方安装。
- **可选增强**：`python-pptx`（真实母版/布局/图片/备注）、`LibreOffice/soffice` + `PyMuPDF`/`pdftoppm`（PDF/PNG 真渲染）、
  `matplotlib`（字体发现）、`PIL`（保底逐页预览）、`pypdf`（PDF 文本层）。
- 所有脚本用 `python3 "$SKILL_ROOT/scripts/<name>.py"` 调用，不依赖当前工作目录。
- 资源上限：≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；`scripts/preflight.py` 可自查。

## 7. 最小调用示例（示意，不是正式案例结果）

```bash
python3 "$SKILL_ROOT/scripts/deckstudio.py" selftest
```

`selftest` 在临时目录用**明确标注为合成**的论文与 6 页规格完整跑 init → build → verify，
产出 `result.json`、`academic-presentation.pptx`、`slide_previews/`、`slide-evidence-map.csv`、
`page-gold-standard.csv`、`speaker-notes.md`、`qa-prep.md`、`compliance-audit.json`、
`gain-report.json`、`repro-manifest.json`、`validation.json`、`verify-report.json`。
`examples/` 下另有静态示意输入/规格/输出，**均标注 EXAMPLE，绝不冒充正式案例答案**。

## 8. 交付前自查（先跑命令，再改内容）

- [ ] `result.json` 7 个契约字段齐全，`case_id` 逐字一致，`status` 属枚举
- [ ] `compliance-audit.json` 的 18 项门禁 `measured` 都是实测值，失败项写进 `exceptions`
- [ ] 页面数值逐字命中材料；图号与正文引用对应；示意图未冒充实验数据
- [ ] `speaker-notes.md` 与页面文字分离；`qa-prep.md` 有备答与证据定位
- [ ] `academic-presentation.pptx` 真实存在、结构可打开、逐页可编辑、母版/页脚/字号未被覆盖
- [ ] PDF/PNG 预览真实存在；若为保底渲染，已如实标明而非冒充 office 渲染
- [ ] `repro-manifest.json` 记录命令、版本、输入/输出 sha256、模板、字体、`change_log`
- [ ] `verify` 复核通过；技术检查只证明可打开/可编辑/可回溯，**不认证科学结论或汇报质量**

> 平台固定 3 个案例、3 次/条件重复，白板与配对基线由组织方提供；本 Skill 不生成、不声称任何平台分数或对照数值。
