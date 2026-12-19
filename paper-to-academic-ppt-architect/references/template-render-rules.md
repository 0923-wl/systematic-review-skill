# 模板约束、版面适配、导出渲染与可编辑性

## 1. 真实母版/布局体检（stdlib OOXML 只读解析）

`inspect_templates()` 遍历 `/input` 的 `.pptx/.potx`，用 `zipfile` + `xml.etree` 读取：
`presentation.xml`（幻灯片尺寸、现有页）、`slideMaster1.xml`（clrMap、txStyles 标题/正文字号层级）、
`slideLayout*.xml`（索引、名称、type、每个 `p:ph` 的 idx/type/位置/尺寸/默认字号）、
`theme*.xml`（clrScheme 主题色、majorFont/minorFont 的 latin/ea 字体）、
页脚/页码/日期占位符、`ppt/fonts/` 嵌入字体、现有页文字与备注页数。
结果落 `template-inventory.json`，`kind` 区分 `template`（母版新建）与 `starting_deck`（保留原稿改编）。

## 2. 构建两条真实路径

| 路径 | 条件 | 行为 |
|---|---|---|
| python-pptx | 依赖可用 | 以组织方模板为 `Presentation()` 基底，按 `layout_index` 复用真实布局；填入标题/正文占位符、写 `notes_slide`、按宽高比插入真实图片资产；`from_template` 清空自带页，`adapt_existing` 复用起始稿页面 |
| stdlib OOXML | 依赖不可用 | 有模板则克隆模板 zip 并追加绑定既有 layout 的 slide/notesSlide，更新 presentation.xml、rels、Content_Types；无模板则生成自带母版/布局/主题/notesMaster 的最小完整包 |

两条路径都产出**原生文本形状 + 备注页**，因此可逐页编辑；均不覆盖母版、主题色、页脚与字号层级。
`validate_pptx()` 检查 zip 完整性、每个 XML 可解析、所有 rels 目标存在、页数与 spec 一致、
以及（可用时）python-pptx 能打开。结构检查只证明可打开/可编辑，不认证科学或汇报质量。

## 3. 版面适配

- 长标题：≤100 字符，改写而非缩字号；`G15` 记录 `long_titles`。
- 多图并列：最多 4 张真实图片/页，宽高比锁定，不拉伸、不用低分辨率占位图；
  `multi_image_slides` 记录需人工复核的页。
- 大表格：`table_rows > 8` 记为 `large_tables`，建议下沉到备注或备用页并记录取舍。
- 字号层级取模板 `titleStyle/bodyStyle`，无模板时 28pt/20pt，下限 14pt（G14）。
- 页脚/页码/主题色/主题字体写入 `repro-manifest.json`，便于换机复核。

## 4. 真实渲染与诚实降级

1. 有 `soffice/libreoffice`：`--headless --convert-to pdf` → PyMuPDF 或 `pdftoppm` 输出每页 PNG（110 dpi），
   `export_artifact.pdf_path`、`png_previews`、`render_engine` 记录真实引擎。
2. 无 office 渲染器：生成 16:9 离线 HTML 预览与逐页保底 PNG
   （`fallback-slide-*.png`，`fallback_raster_not_office`），写 `runtime_blocked` 到 exceptions，
   **绝不把保底栅格图冒充 PDF/office 渲染**。
3. 字体发现：matplotlib `font_manager` 比对主题字体，`font_risks` 列出换机可能替换的字体；
   不可用时记 "font discovery unavailable"，不声称已验证字体不崩。

## 5. 版本与修改记录（他人按记录复跑同一版式）

`repro-manifest.json` 记录：命令序列、skill 版本、Python/平台版本、构建与渲染引擎、模板 rel 与 sha256、
布局索引、主题字体与字体风险、输入逐文件 sha256、输出逐文件 sha256、
`change_log` 与 `wall_time_s`、`fair_comparison_fields`。
`verify` 子命令独立重跑契约检查、PPTX 结构检查、输出 sha256 比对与预览存在性，写 `verify-report.json`。
