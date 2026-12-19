# 异常识别与处置矩阵（12 类）

原则：**识别 → 如实标注 → 降级 → 写进 exceptions / uncertainties → 不冒充完成**。
技术检查只证明可打开/可编辑/可回溯，不认证科学结论或汇报质量。

| 代码 | 触发情况 | 识别方式 | 处置 | 落盘位置 |
|---|---|---|---|---|
| `no_text_layer` | 扫描件/无文字层 PDF | PDF 文本单元数为 0 | 报告可读/不可读页，不用模型记忆补正文 | `result.exceptions`, `material-index.json.pdf_state` |
| `encrypted_pdf` | PDF 加密/权限受限 | PDF 解析抛错 | 只读解析重试，仍失败报 unable | `exceptions`, `limitations` |
| `image_table` | 表格/公式为图片 | 表格解析返回空 | 标注 image_table，不手造行与数值 | `exceptions`, `slide-evidence-map.csv` |
| `garbled_font` | 乱码字体/私有编码 | 文本单元含异常替换字符 | 给页码与原始片段，不猜字 | `exceptions` |
| `furniture` | 页眉页脚混入正文 | 跨页重复块检测 | 标为 furniture 并排除，抽查 3 页 | `material-index.json` |
| `figure_extract_failed` | 图表无法提取 | 图片资产为空或引用无对应文件 | 保留图号与图注文字说明，不造图 | `compliance-audit.json` G10, `exceptions` |
| `template_placeholder_shortage` | 模板占位符不足 | `invalid_layout_indices` 或布局缺 body/title | 复用最接近版式并记录索引回退 | `template-inventory.json`, `repro-manifest.json` |
| `font_missing` | 字体缺失/换机替换 | 主题字体不在字体发现集合 | 记 `font_risks` 与嵌入字体清单 | `export_artifact.font_risks` |
| `slide_limit_exceeded` | 页数超限 | `slide_count > slide_limit` | 删支撑性细节页，保留主线必需页并记 change_log | G05, `change-log.md` |
| `office_renderer_missing` | office 渲染器缺失 | `soffice` 不可用 | 保底逐页预览 + runtime_blocked，不伪称 PDF | `exceptions`, `render_and_version_record` |
| `contract_field_missing` | 契约字段缺失 | `_contract(case)` 与 result 键比对 | 确定性补形状，不编造内容 | `compliance-audit.json` G01 |
| `case_id_mismatch` | case_id 不一致/缺失 | 逐字比对 | 缺失直接 `input_error`，绝不自编号 | G02, `result.status` |

## 与官方评分点的对应

- 运行稳定性（4 分）：双构建路径、结构校验、模板克隆、重复运行 verify。
- 异常处理（3 分）：上表 12 类均可在 `compliance-audit.json` 与 `exceptions` 中查到识别结果。
- 效率增益（5 分）：异常不会让流程卡死，检查点保证任何时刻磁盘上有一份可用结果。

## 诚实性红线

- 缺失不是 0、不是默认值、不是常识补齐。
- 不编造基线数字、平台分数、白板结果或正式案例答案。
- 保底渲染 ≠ office 渲染；文件存在 ≠ 视觉验收通过；退出码为零 ≠ 内容正确。
