# 六方向特征量：定义、机检与产物

`direction-evidence.json` 由 `scripts/deck_innovation.py::direction_features` 在每次 build 时**从真实文件实测**生成；
每个特征含 `feature`（名）、`observed`（实测值）、`definition`（定义），每个方向含 `gates`、`score_points`、
`deliverables`、`gates_passing/gates_total`。本文件是这些字段的静态说明，不替代运行时实测。

## B1 论文主线提取

- **方向特点**：主线是「问题 → 方法 → 证据 → 结论 → 限制」的**角色序列**，不是论文章节顺序；主结论与支撑性细节必须分层。
- 特征：`role_coverage`（五类角色命中数）、`monotone_role_order`（角色序单调不回退）、
  `evidence_anchor_rate`（页级主张挂真实证据单元的比例）、`main_vs_support_split`（evidence 页占比）。
- 门禁 G03 / G04 / G19；评分点 P01/P05/P09；产物 `deck-spec.json#narrative_role`、`case-brief.md`、`page-gold-standard.csv`。
- ESS 实现：五类线索词典 + 数值/单位/图号信号加权排序 → 一单元一页 → 角色单调页序。

## B2 页结构与信息分层

- **方向特点**：一页一个**结论式行动标题**，长段落改写为可讲述短语，密度是 CJK 感知词数而不是主观"不挤"。
- 特征：`unique_action_titles`、`mean_bullets_per_slide`、`mean_words_per_slide`、`over_density_slides`。
- 门禁 G05/G06/G07/G20；评分点 P01/P03/P06/P09；产物 `deck-spec.json#slides`、`deck-audit-report.md`。
- ESS 实现：`_action_title` 从原文句子挑含数值/单位/图号的句子截断到 96 字符；
  `_bullets` 按句切分并累计词数上限 44；`is_backup` 与逐页 `duration_min` 处理下沉与时长。

## B3 图表引用与证据保留

- **方向特点**：编号、单位、图注、必要条件构成**四元组**，配 5 级引语命中与数值逐字接地，防止张冠李戴与改写。
- 特征：`numeric_grounding`、`quote_exactness`、`figure_unit_condition_coverage`、`schematic_as_data_violations`。
- 门禁 G08–G12/G19；评分点 P02/P04/P08；产物 `slide-evidence-map.csv`、`content_map`、`material-index.json`。
- 实现：`quote_snap`（L1 精确 → L5 省略锚定）、`numeric_grounding`、`FIGREF_RE`/`UNIT_RE` 从原文取值；
  `figure_kind`/`evidence_type` 如实标注，示意图不得与 experimental 组合。

## B4 讲解逻辑与备注

- **方向特点**：备注与页面文字**分离生成**，承担过渡、强调点、被问到时的补充证据三项功能。
- 特征：`notes_coverage`、`max_echo_jaccard`、`functional_marker_coverage`、`qa_items_bound_to_slides`。
- 门禁 G13/G22；评分点 P03/P08；产物 `speaker-notes.md`、`qa-prep.md`。
- 实现：`_note` 功能模板 + 真实定位符，`jaccard > 0.60` 自动切换为纯功能备注；Q&A 绑定页号与定位符。

## B5 模板约束与版面适配

- **方向特点**：真实母版/布局/占位符/字号层级/主题色/页脚**只读复用**，长标题、多图并列、大表格需适配而非覆盖样式。
- 特征：`real_master_reused`、`invalid_layout_indices`、`theme_colors_recorded`、`long_titles`。
- 门禁 G14/G15/G23；评分点 P03/P05/P08/P09/P12；产物 `template-inventory.json`、`repro-manifest.json`、PPTX。
- 实现：`deck_ooxml.inspect_templates` 读取真实母版；`layout_index` 只允许体检中存在的索引；
  双构建路径（python-pptx / 纯标准库 OOXML 模板克隆）均保留母版与备注母版。

## B6 导出渲染与可编辑性

- **方向特点**：源文件逐页可编辑 + 真实 PDF/PNG 预览 + 字体/软件版本/修改记录；保底栅格**不冒充** office 渲染。
- 特征：`editable_pptx`、`png_previews`、`office_render`、`notes_slides`；另由 G24 检查契约镜像与复跑 sha。
- 门禁 G16/G24；评分点 P03/P04/P11/P12；产物 PPTX、`slide_previews/`、`repro-manifest.json`、`/app/outputs/result.json`。
- 实现：`validate_pptx`（zip/关系/页数/备注/python-pptx 可打开）、`render_previews`、
  `verify_deck.py` 的独立复核、`cmd_verify` 的镜像一致性检查。

## 复跑

```bash
python3 "$SKILL_ROOT/scripts/deckstudio.py" seedcheck   # 零写作端到端
python3 -c "import json;d=json.load(open('/app/output/direction-evidence.json'));print(d['summary'])"
python3 "$SKILL_ROOT/scripts/deckstudio.py" verify --output /app/output --case /input/case.json
```

特征值是**机械实测**，不是评分；平台固定 3 案例、基础 Agent/Skill Agent 对照与白板由组织方提供。
