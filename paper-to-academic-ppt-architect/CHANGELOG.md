# CHANGELOG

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
