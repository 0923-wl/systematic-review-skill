# 六个可选择的突破方向：问题、方法、门禁、产物

题面允许优先选择六个方向之一，也允许提出其他有明确科研价值的转换问题。本作品把六个方向
合并为一条**可运行、可验证、可复跑**的链路，而不是并列写六段说明；每个方向都有对应门禁，
实测值落在 `compliance-audit.json`，失败项落到 `result.json.exceptions`。

## B1 论文主线提取

- **问题**：现有 Agent 把摘要和正文段落按顺序贴进页面，主线丢失；主结论与支撑性细节不分。
- **方法**：`init` 从真实材料建索引（文本单元 + 定位符 + sha256）；`deck-spec.starter.json` 预置
  `narrative_role` 的 problem → method → evidence → conclusion → limitation 页序；写作者只需在
  每页填一个挂在证据单元上的主张句。
- **门禁**：G03（角色覆盖 ≥4 且顺序单调）、G04（≥80% 页面有证据锚点）。
- **产物**：`case-brief.md`、`deck-spec.json`、`page-gold-standard.csv`。

## B2 页结构与信息分层

- **问题**：长段落塞进窄文本框后溢出或被自动缩放成看不清的字号；页数/时长/听众约束被忽略。
- **方法**：每页 title/claim/bullets/duration_min/is_backup；页数取 case 的 `slide_count_target`，
  逐页 `duration_min` 之和与 `time_budget_minutes` 对齐；单页要点数、词数和单条长度受控。
- **门禁**：G05（页数不超限、时长比 ≤1.25）、G06（唯一行动标题）、G07（密度不超限）、G15（长标题/多图/大表格）。
- **产物**：`deck-spec.json.slides[]`、`academic-presentation.pptx`、`deck-audit-report.md`。

## B3 图表引用与证据保留

- **问题**：图号与正文引用错位，讲到第三页引用不存在的图；示意图被当实验数据；数值与单位被改写。
- **方法**：`slide-evidence-map.csv` 逐页记录 claim → `source_rel`/`locator`/`quote`/`figure_id`/`unit`/
  `condition`/`evidence_strength`；5 级引语命中（exact → normalized → loose → token anchor → ellipsis
  anchor → unmatched）；数字与材料索引逐字比对；图号在正文引用集合里核对；真实图资产 sha256 核对。
- **门禁**：G08（数值覆盖率 ≥0.99）、G09（单位/条件/证据强度）、G10（图号与资产）、
  G11（示意图不冒充数据）、G12（页级定位与页级金标准）。
- **产物**：`slide-evidence-map.csv`、`result.json.content_map`、`page-gold-standard.csv`。

## B4 讲解逻辑与备注

- **问题**：备注缺失，或把页面文字重复一遍，起不到提示作用。
- **方法**：`speaker_notes` 独立生成，要求含过渡句、强调点、被追问时的补充证据；
  计算备注与页面要点的 Jaccard 重合度（阈值 0.72）；`qa_prep` 绑定关联页与备用页。
- **门禁**：G13（每页有备注、无复读、含过渡与强调）。
- **产物**：`speaker-notes.md`、`qa-prep.md`、`compliance-audit.json` 的 notes 报告。

## B5 模板约束与版面适配

- **问题**：模板标题、页脚、配色被覆盖；交付时无法套用单位或会议统一版式；长标题、多图、大表格崩版。
- **方法**：`template-inventory.json` 用纯标准库解析真实 `.pptx/.potx` 的母版数、全部布局索引/名称、
  占位符 type/idx/位置、主题色、主题字体、标题/正文字号层级、页脚页码占位符、嵌入字体、现有页与备注；
  构建时以该模板为基底（`python-pptx`，或 stdlib 克隆模板包并追加绑定既有 layout 的页面），不重画母版。
- **门禁**：G14（模板存在性、布局索引合法、字号下限、页脚/配色记录）、G15（版面适配）。
- **产物**：`template-inventory.json`、`repro-manifest.json.layout_indices`、`academic-presentation.pptx`。

## B6 导出渲染与可编辑性

- **问题**：导出 PDF 或换机打开后字体被替换、图形与项目符号崩坏；源文件无法逐页编辑。
- **方法**：可编辑 PPTX 用原生文本形状 + 备注页（notesSlide），图片保持宽高比；有 LibreOffice 时
  `soffice → PDF → PNG` 真渲染并做字体发现；无渲染器时生成逐页保底 PNG 与 16:9 离线 HTML 预览，
  并明确标为 `fallback_raster_not_office` 与 `runtime_blocked`，绝不伪称 office 渲染；
  `repro-manifest.json` 记录命令、Python/引擎版本、输入/输出逐文件 sha256、模板、字体风险与变更记录。
- **门禁**：G16（PPTX 结构、备注、预览数量、字体风险、渲染引擎）、G12（他人可复跑）。
- **产物**：`academic-presentation.pptx`、`.pdf`、`slide_previews/*.png`、`-preview.html`、
  `repro-manifest.json`、`validation.json`、`verify-report.json`。

## 额外方向（题面允许「其他有明确科研价值的转换问题」）

在六方向之外补了两条与评分直接相关的工程问题，均有机检：

1. **契约完整性与零产物防护**：`init` 立刻写契约完整、诚实标注 partial 的检查点；
   `build` 在 `deck-spec.json` 缺失时以确定性 starter 兜底并降级状态（G01/G02/G17）。
2. **增益可验证的公平对照字段**：把 case_id、输入 sha256、模板 sha256、软件版本、布局索引、
   页数上限、听众与时长写进 `repro-manifest.json` 与 `gain-report.json`，让组织方的白板对照可对齐；
   本作品只报绝对指标，不编造基线数字（G18/P07/P10）。

## v2：方向的特点如何被实测（DED）与方法创新（ESS / IMA）

前六节写的是「方法 → 门禁 → 产物」；`scripts/deck_innovation.py` 再补一层
**方向特征量**，让每个方向在运行时有 4 个可复核的实测值，写入 `direction-evidence.json`：

| 方向 | 4 个特征量 | 特征说明文件 |
|---|---|---|
| B1 | 角色覆盖率 / 单调序 / 证据锚定率 / 主-支撑配比 | `references/direction-features.md` |
| B2 | 唯一行动标题 / 均值要点数 / 均值词数 / 超密页数 | 同上 |
| B3 | 数值接地率 / 引语精确率 / 四元组覆盖率 / 示意图冒充数 | 同上 |
| B4 | 备注覆盖率 / 最大 Jaccard / 功能标记最弱覆盖 / Q&A 绑定数 | 同上 |
| B5 | 母版复用 / 非法布局数 / 主题色数 / 超长标题数 | 同上 |
| B6 | 可编辑性 / PNG 数 / office 渲染标志 / 备注页数 | 同上 |

- **ESS 证据种子规格合成**（G19）：`init` 从真实文本单元按角色线索与数值/单位/图号信号排序，
  一单元一页，标题/要点/引语/数值/图号/定位符逐字搬运，功能备注与 Q&A 自动生成；
  `deck-spec.json` 直接完整可用，模型精修是可选的。`seedcheck` 是零写作端到端证明。
- **IMA 同输入内部方法消融**（G21）：同 case/输入 sha256/模板/页数上限下对照
  「段落顺序切块」与「结构重写」的 6 个方向特征差，写 `method-ablation.json`，
  明确 `internal_deterministic_control_not_platform_baseline`，不冒充组织方白板。
- **契约镜像**（G24）：`/app/outputs/result.json` 与主结果一致，由 `verify` 复核。

方法创新的因果链、相对已有方案的边界与 16 个评分点的闭合回路见 `METHOD.md`
与 `references/innovation.md`。
