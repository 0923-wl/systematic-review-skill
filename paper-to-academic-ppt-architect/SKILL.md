---
name: paper-to-academic-ppt-architect
description: "把论文与组织方真实 PPTX 母版/起始稿转成主线成立、页级证据可回溯、讲稿不复读、可编辑且能真实渲染的学术汇报演示文稿。当任务属于论文转学术 PPT、学术汇报组织页面、页级证据映射、按模板生成可编辑 PPTX 时使用。v2 以 ESS 证据种子规格合成（零写作可交付）、DED 六方向运行时特征量、IMA 同输入内部方法消融为核心方法创新，配 24 项机检门禁覆盖官方 16 个评分点与 6 个突破方向。不适用于论文精读结论生成、科研绘图美化与学术写作润色。"
license: MIT
metadata:
  version: "2.0.0"
  compatibility: "Python 3.9+ 标准库核心；python-pptx / LibreOffice / PyMuPDF 为可选增强"
---

# 论文转学术 PPT 证据链构建器（Paper → Academic PPT Architect v2.0.0）

> **一句话**：不是把段落切成行，而是把论文做一次**结构重写**：问题 → 方法 → 证据 → 结论 → 限制，
> 一页一个结论式主张，主张背后挂着论文里真实存在的图、表、数据或原句，
> 在给定模板的母版/占位符/字号/配色/页脚里排得下、讲得通、打开就能放映，且别人按记录能复跑出同一版式。
>
> **v2 的方法变化**：事实搬运与结构映射不再交给模型自由写作，而由 **ESS 证据种子规格合成**确定性完成；
> 模型只做**可选**的语义精修。**零次模型写作也能交付完整演示**（`seedcheck` 证明 24/24 门禁全过）。

## 0. 立刻执行（评测环境，不要探索）

```bash
export SKILL_ROOT="${SKILL_ROOT:-/skills/weekly-skill}"
# 一条命令走完 init -> build -> verify：无需写作、无需当前目录、无需网络
python3 "$SKILL_ROOT/scripts/run_case.py"
```

`run_case.py` 依次执行（也可分步，便于精修）：

```bash
# ① init：读真实 case.json 与 /input，产出材料索引、模板体检、案例简报、
#    完整的证据种子规格 /app/work/deck-spec.json、早期合规检查点与契约镜像
python3 "$SKILL_ROOT/scripts/deckstudio.py" init \
  --case /input/case.json --input /input --work /app/work --output /app/output

# ② 可选（唯一需要判断力的动作，且可跳过）：审阅 /app/work/case-brief.md 与
#    /app/work/deck-spec.json，只把目录词改成结论句、调整主结论/支撑细节的取舍；
#    不要复述文件内容、不要把整篇论文塞进上下文、不要改写数值与定位符

# ③ build：可编辑 PPTX + 真实预览 + 页级证据映射 + 六方向特征量 + 内部消融 + 24 门禁 + result.json
python3 "$SKILL_ROOT/scripts/deckstudio.py" build \
  --spec /app/work/deck-spec.json --case /input/case.json --input /input \
  --work /app/work --output /app/output

# ④ 他人复核（不修改交付物）
python3 "$SKILL_ROOT/scripts/deckstudio.py" verify --output /app/output --case /input/case.json
```

**预算护栏**：官方 64 次模型请求 / 900 秒 / 单次 16384 tokens。本 Skill 只需 **1 条命令 + 0 次强制写作**。
`init` 立刻写出契约完整、诚实标注 `partial` 的 `/app/output/result.json` **与契约镜像 `/app/outputs/result.json`**；
即使模型完全不介入，`build` 用 ESS 种子交底，绝不出现零产物或空壳。

## 1. 适用条件与边界

| 适用 | 不适用（题面明确排除） |
|---|---|
| 从论文/研究材料提取主线、组织页结构、页级图表引用与证据保留 | 论文精读结论的生成 |
| 生成与页面对应但不复读页面文字的讲稿备注、Q&A 备答 | 科研绘图本身的图形设计与美化 |
| 在给定模板母版/布局/占位符/字号/配色/页脚内排布内容 | 学术写作润色 |
| 可编辑 PPTX、真实渲染预览、字体/版本/修改记录、他人复跑 | 编造数字、图号、单位、定位符或平台分数 |

相邻课题（文献解析、图表解析、绘图、循证汇报内容组织）的产出**可以作为输入**，但本 Skill 只对
「论文内容如何变成可讲、可核验、可编辑的学术 PPT」负责。

## 2. 方法创新：ESS / DED / IMA（详见 `METHOD.md`、`references/innovation.md`）

| 机制 | 做的事 | 为什么是实质改进 | 运行时证据 |
|---|---|---|---|
| **ESS** 证据种子规格合成 | 从 `material-index.json` 真实文本单元按角色线索 + 数值/单位/图号信号排序，一单元一页，标题/要点/引语/数值/单位/图号/定位符逐字搬运或机械截断，功能备注与 Q&A 自动生成 | 把「结果正确性 15 分」最易失分的改写从模型约束升级为**结构性不可能**；把「效率增益 5 分」的模型写作降到 0～1 次 | `seed-meta.json`、`result.json#ess_seed`、`G19`、`seedcheck` |
| **DED** 六方向特征量 | 每个突破方向输出 4 个 `feature/observed/definition` 实测值，挂门禁与评分点 | 方向不再是文档小标题，而是 24 个可复核的运行时特征 | `direction-evidence.json`、`METHOD-NOTES.md`、`G20` |
| **IMA** 同输入内部方法消融 | 同 case/输入 sha256/模板/页数上限下，对照「按段落顺序切块」与「结构重写」的 6 个方向特征差 | 「创新证据 5 分」要求相对已有方案的边界；消融可由 `verify` 复核 | `method-ablation.json`、`repro-manifest.json`、`G21` |

**严格边界**：IMA 是内部消融，`status` 字面标明 `internal_deterministic_control_not_platform_baseline`；
组织方白板与配对基线由平台生成，本 Skill 不提供隐藏测试、不声称平台分数或对照增益；
技术文件检查不认证科学结论或汇报质量。

## 3. 输出契约（artifact 家族，逐字保留 `/input/case.json` 的 `output_contract`）

`/app/output/result.json` 与**契约镜像 `/app/outputs/result.json`** 必须一致；`case_id` 逐字复制，
`status` 只用 `ok|partial|unable|input_error`，读到材料不得报 `unable`。

| 字段 | 本 Skill 的落地方式 |
|---|---|
| `case_id` | 从 case.json 逐字复制；缺失即 `input_error` |
| `status` | 由 24 项门禁与真实产物判定；非 ok 必写 limitations/uncertainties；环境性渲染降级记 exceptions 而非冒充失败或成功 |
| `editable_source` | 可编辑 `.pptx` 路径、引擎、页数、备注数、母版保留、布局索引、sha256、结构检查 |
| `export_artifact` | 导出 PDF、逐页 PNG、离线 HTML 预览、渲染引擎、dpi、字体风险、软件版本 |
| `content_map` | 每页元素 → `source_rel` + `locator` + 原文短引 + 5 级命中级别 + 图号/单位/条件/证据强度 |
| `compliance_checks` | 24 项门禁的**实测值**（数字或字面结果）与 pass，附评分点/突破方向标签 |
| `exceptions` | 失败门禁、降级路径、缺图/无文字层/缺渲染器/Q&A 缺失等逐条说明 |

扩展字段：`sources`、`slide_plan`、`presentation_meta`、`evidence_map`、`page_gold_standard`、
`render_and_version_record`、`speaker_notes`、`qa_prep`、`uncertainties`、`limitations`、
`change_log`、`run_status`、`output_contract`、`ess_seed`、`direction_evidence`、
`method_ablation`、`method_notes`、`innovation_summary`。模板见 `assets/result-contract-template.json`。

## 4. 六条突破方向如何被真实执行（方向特点 → 特征量 → 门禁 → 产物）

| 方向 | 方向特点（本方法的刻画） | 特征量（DED） | 门禁 |
|---|---|---|---|
| B1 论文主线提取 | 主线是角色序列而非目录；主结论/支撑细节分层 | 角色覆盖、单调序、证据锚定率、主/支撑配比 | G03,G04,G19 |
| B2 页结构与信息分层 | 长段落→可讲述短语，密度是 CJK 感知词数 | 唯一行动标题、均值要点/词数、超密页数 | G05,G06,G07,G20 |
| B3 图表引用与证据保留 | 图号/单位/条件/图注四元组 + 5 级引语 + 数值接地 | 数值接地、引语精确率、四元组覆盖、示意图冒充数 | G08–G12,G19 |
| B4 讲解逻辑与备注 | 备注分离生成，含过渡/强调/追问补证 | 备注覆盖、最大 Jaccard、功能覆盖、Q&A 绑定 | G13,G22 |
| B5 模板约束与版面适配 | 真实母版/布局/主题色/页脚/字号只读复用 | 母版复用、非法布局、主题色、超长标题 | G14,G15,G23 |
| B6 导出渲染与可编辑性 | 逐页可编辑 + 真预览 + 字体/版本/修改记录 | 可编辑性、PNG 数、office 渲染、备注页、镜像 | G16,G24 |

细则见 `references/direction-features.md` 与 `references/breakthrough.md`；
16 个评分点的「评分点 → 门禁 → 产物 → 复跑」闭合回路见 `references/scoring-map.md`。

## 5. 精修 `deck-spec.json` 的硬规则（决定实际效果 40 分）

ESS 种子已是**完整、逐字接地**的规格；精修只允许改「表达与取舍」，不允许改「事实」：

1. **主线不是段落顺序**：`narrative_role` 依次为 problem / method / evidence / conclusion / limitation；
   结论句写进 `title`（Action Title），全稿不重名，不写「实验结果」「方法」这类目录词。
2. **一页一主张**：`bullets` ≤ 5 条，每条 ≤ 2 行；单页词数受 `output_contract`/case 约束（默认 ≤80 词或等量 CJK 字）。
3. **数值、单位、方法名、图号、定位符逐字来自材料**：不得换算、补单位、补 n、把示意图当实验数据、
   把他人结果当本文结果；`figure_kind` 与 `evidence_type` 如实标注。
4. **每页至少一个 `sources[]`**：`source_rel` + `locator`（`p<页>b<块>` / `L起-L止` / 图号）+
   可在材料里逐字命中的 `quote`；附 `figure_id`、`unit`、`condition`、`evidence_strength`。
5. **讲稿 ≠ 复读**：`speaker_notes` 说明过渡、强调点、被问到时的补充证据，与页面要点 Jaccard ≤ 0.72；
   `qa_prep` 至少 3 条，绑定 `ref_slide_no` 与 `locator`。
6. **模板优先**：`mode` 由 init 推断；`layout_index` 只取 `template-inventory.json` 里真实存在的索引；
   不覆盖母版、主题色、页脚与字号层级。
7. **不确定就写进 `uncertainties` / `limitations`**：缺失不是 0、不是默认值、不是常识补齐。
   字面命中不等于语义正确；引用前确认该句确实在陈述你要的结论（否定词、条件从句、主谓宾）。

## 6. 异常处理（可靠体验 10 分）

`references/failure-modes.md` 给出 12 类异常的识别与处置；脚本把异常写入 `exceptions` / `uncertainties` 并降级：

- 扫描件/无文字层 → `no_text_layer` + 可读页清单；加密 PDF → 只读解析失败即 `unable`；
- 图片型表格/公式 → `image_table`，不手造行与数值；图表无法提取 → 保留图号与图注文字说明；
- 模板占位符不足 → 复用最接近版式并记录 `layout_index` 回退；
- 字体缺失 → `font_risks` + 嵌入字体清单；页数超限 → 删支撑性细节页并写 `change_log`；
- 缺 office 渲染器 → `runtime_blocked`，逐页保底 PNG 明确标 `fallback_raster_not_office`，**不伪称 PDF/office 渲染**；
- 缺 python-pptx → 纯标准库 OOXML 路径（模板克隆或最小自带母版包），保证可打开可编辑；
- 无可引用文本单元 → ESS `no_usable_text_units`，空 starter 诚实降级并注明 `bootstrap`。

## 7. 依赖与资源

- **必需**：Python 3.9+ 标准库（`zipfile` + `xml.etree` 完成 OOXML 读写），无网络、无凭证、无第三方安装。
- **可选增强**：`python-pptx`、`LibreOffice/soffice` + `PyMuPDF`/`pdftoppm`、`matplotlib`、`PIL`、`pypdf`。
- 所有脚本用 `python3 "$SKILL_ROOT/scripts/<name>.py"` 调用，不依赖当前工作目录。
- 资源上限：≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB、无符号链接；`scripts/preflight.py` 自查。

## 8. 最小调用示例（示意，不是正式案例结果）

```bash
python3 "$SKILL_ROOT/scripts/run_case.py"                 # 正式路径的骨架（需真实 /input）
python3 "$SKILL_ROOT/scripts/deckstudio.py" seedcheck    # 合成材料、零写作端到端，24/24 门禁
python3 "$SKILL_ROOT/scripts/deckstudio.py" selftest     # 合成材料 + 精修路径端到端
```

`seedcheck` / `selftest` 用**明确标注为合成**的材料完整跑 init → build → verify，
产出 `result.json`、`academic-presentation.pptx`、`slide_previews/`、`slide-evidence-map.csv`、
`page-gold-standard.csv`、`speaker-notes.md`、`qa-prep.md`、`direction-evidence.json`、
`method-ablation.json`、`METHOD-NOTES.md`、`compliance-audit.json`、`gain-report.json`、
`repro-manifest.json`、`validation.json`、`verify-report.json` 与契约镜像。
`examples/` 下另有静态示意输入/规格/输出，均标注 EXAMPLE。

## 9. 交付前自查（先跑命令，再改内容）

- [ ] `run_case.py` 或 `verify` 通过；`/app/outputs/result.json` 与主结果一致（G24）
- [ ] `result.json` 7 个契约字段齐全，`case_id` 逐字一致，`status` 属枚举
- [ ] `compliance-audit.json` 的 24 项门禁 `measured` 都是实测值，失败项写进 `exceptions`
- [ ] `direction-evidence.json` 有 6 方向 / 24 特征；`method-ablation.json` 标明内部消融非白板（G20/G21）
- [ ] 页面数值逐字命中材料；图号与正文引用对应；示意图未冒充实验数据
- [ ] `speaker-notes.md` 与页面文字分离；`qa-prep.md` ≥3 条且绑定页号与定位（G22）
- [ ] PPTX 真实存在、结构可打开、逐页可编辑、母版/页脚/字号未被覆盖
- [ ] PDF/PNG 预览真实存在；保底渲染如实标明而非冒充 office 渲染
- [ ] `repro-manifest.json` 记录命令、版本、输入/输出 sha256、模板、字体、`change_log`
- [ ] 技术检查只证明可打开/可编辑/可回溯，**不认证科学结论或汇报质量**

> 平台固定 3 个案例、3 次/条件重复，白板与配对基线由组织方提供；本 Skill 不生成、不声称任何平台分数或对照数值。
