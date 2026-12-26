# 支持的数据形态与异常处理

## 事实层可解析格式（Python 标准库）

| 格式 | 定位单元 | 说明 |
|-|-|-|
| PDF | `page` | 优先 `pypdf` / `fitz`，不可用时自动降级到 zlib + PDF 文本内容流解析，并标注 extraction 来源 |
| Markdown / TXT / TeX / RST | `line` + `section` | 按空行分段，记录起始行号与最近标题 |
| CSV / TSV | `row` | 自动嗅探分隔符，记录表头与行号 |
| XLSX / XLSM | `sheet` + `row` + 单元格列字母 | zipfile + XML，支持共享字符串与内联字符串 |
| BibTeX | `line` + `field`（entry key） | 抽取 title/author/year/abstract/doi 等字段并附行号 |
| JSON / JSONL | `field`（JSON 路径） | 递归抽取文本字段，保留路径定位 |
| XML / RIS / YAML / LOG | `line` | 逐行保留原文与行号 |

## 异常处置

| 异常 | 处置 |
|-|-|
| 检索为空 / 语料 < 3 篇 | `data_quality.insufficient_corpus = true`，结论限定为 `insufficient_evidence_in_provided_corpus` |
| 文献过少或元数据缺失 | 在 `evidence_matrix.fields` 写 `not_stated_in_materials`，不得补造年份/指标 |
| 证据互相冲突 | 登记双侧 `conflicting_evidence`，写明取舍前状态保持 `partial` |
| 材料无法解析 | 记入 `unparsed_materials` 与 `uncertainty.unresolved`，由 Agent 用专用工具读取 |
| 接口或文件异常 | 保持已落盘的合法 `result.json`，在 `routing` 与 `uncertainty` 记录失败点 |
| PDF 扫描件无文本层 | 使用 OCR 工具读取后按页回链，不依据文件名猜测内容 |

其他二进制资源（PDF 原文件、图片、Office 文件）允许作为运行时材料存在，但**不得放入提交包**；提交包只收 UTF-8 文本文件（≤50 个、单文件 ≤500KB、总计 ≤2MB、无符号链接、无凭证）。
