# CHANGELOG

## v2.0.0（依据官网 attempt 170017 实跑 79.3333 的针对性迭代）

- **ESS 证据种子规格合成**（`scripts/deck_innovation.py::seed_spec`）：从真实文本单元按角色线索 +
  数值/单位/图号信号排序，一单元一页；标题/要点/引语/数值/单位/图号/定位符逐字搬运或机械截断，
  功能备注与 Q&A 自动生成。`init` 直接写出完整 `deck-spec.json`，模型精修可选，零写作可交付。
- **DED 六方向特征量**（`direction_features`）：B1–B6 各 4 个 `feature/observed/definition`，
  挂 24 项门禁与 16 评分点，运行时写 `direction-evidence.json` / `METHOD-NOTES.md`。
- **IMA 同输入内部方法消融**（`method_ablation`）：同 case/输入 sha256/模板/页数上限下
  对照段落切块与结构重写，写 `method-ablation.json`；明确 `not_platform_baseline`，不声称增益数值。
- 门禁 18 → 24（G19 ESS 逐字接地 / G20 DED / G21 IMA / G22 Q&A 绑定 / G23 模板与字体记录 / G24 契约镜像）。
- 补 `/app/outputs/result.json` 契约镜像与 `verify` 一致性复核；`status` 红线：读到材料不报 `unable`，
  环境性渲染降级记 exceptions 而不拉低交付状态。
- `scripts/run_case.py` 单命令入口（init → build → verify，0 次模型写作）；
  `assets/result-contract-template.json` 契约模板；`METHOD.md` 方法与创新专文；
  `references/direction-features.md`、`references/innovation.md` 两份新规则文档。
- `deckstudio.py seedcheck` 零写作端到端（合成材料，24/24 门禁、verify PASS、镜像一致）；
  `selftest` 精修路径同步；`tests/run_ablation.py` 12 → 18 探针；`tests/test_deckstudio.py` 24 → 36 项回归。
- 文档全面同步：SKILL.md / SUBMISSION.md / README.md / ANALYSIS.md / references/* / tests/BENCHMARK.md / examples/。
- 验证：preflight PASS、36/36 回归、18/18 消融、selftest 24/24、seedcheck 24/24、
  两条纯标准库 OOXML 路径均可被 python-pptx 打开。

## v1.0.0

- 建立 `init → 写 deck-spec.json → build → verify` 确定性流水线（2 条命令 + 1 次写作）。
- 真实材料索引（文本单元 + 定位符 + sha256）、真实 PPTX 母版/布局/占位符/主题/字体只读体检。
- 双构建路径：python-pptx 基于真实模板，或纯标准库 OOXML 模板克隆/最小自带母版包；原生文本形状 + 备注页保证可编辑。
- 真实渲染（LibreOffice → PDF → PNG）与诚实保底渲染（显式 `runtime_blocked` / `fallback_raster_not_office`）+ 字体发现。
- 页级证据映射（5 级引语命中）、数值/单位/图号/示意图分类机检、页级金标准。
- 讲稿备注 Jaccard 防复读、过渡/强调/补证分类、Q&A 备答预案。
- 18 项机械门禁，逐项映射官方 16 个评分点与 6 个突破方向；实测值写入 `result.json.compliance_checks`。
- 早期合规检查点 + 确定性 starter 兜底，避免模型失败导致零产物。
- `gain-report.json` 只报绝对指标；`repro-manifest.json` 记录公平对照字段与逐文件 sha256；`verify` 独立复核。
- 12 探针消融、回归测试、提交包 preflight；完整文档与可复用模板。
- 维护约定：新增门禁/异常/示例须同步 `references/scoring-map.md`、`references/breakthrough.md`、
  `references/failure-modes.md`，示例永远标注 EXAMPLE。
