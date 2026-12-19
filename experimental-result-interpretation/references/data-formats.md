# 支持的数据形态与读取约定

`interp_bootstrap.py` 只读 `/input` 下真实存在的文件，按扩展名分派；解析失败会写入 `unparsed`，绝不猜测内容。

| 形态 | 扩展名 | 读取方式 | 定位字段 |
|-|-|-|-|
| 定界表 | .csv/.tsv/.dat/.txt | csv 模块，首行表头；自动识别 tab | `file`、`column`、行号（从 2 起） |
| JSON | .json | 对象数组 / 键值数组递归展开 | `file`、`sheet`=键名、索引 |
| Excel | .xlsx/.xlsm | 纯标准库 zipfile + ElementTree；解析 sharedStrings、内联字符串、缓存值 | `file`、`sheet`=工作表名、单元格列字母、行号 |
| 文本/脚本 | .md/.m/.py/.log/.yaml | 只读记录字符数，供 Agent 人工判读 | `file`、章节/行号由 Agent 补 |
| PDF | .pdf | 用平台 pdf-text-tool / pdf-render-tool / ocr-tool 读取 | `file`、`page`、`figure` |

## Excel 注意

- 使用公式的缓存值；无缓存值时记 `formula_no_cached_value`，不自行计算。
- 合并单元格、批注、图表不进入确定性统计；Agent 需用 office-renderer 或 pdf-renderer 复核后补写。
- 多工作表逐表统计，locator 必须带 sheet 名。

## 曲线与图谱

- 原始弯曲曲线等时序数据，按 `order` 列或行号建立顺序；斜率与拐点在原始顺序上计算。
- 图谱读数若为图片，先 OCR 或用渲染工具查看，再以"图号 + 峰值/峰位"形式记录，不写虚构数值。

## 多批次

- 存在 batch/channel/well/sample/replicate/day 等字段时自动做组级统计与偏移检测。
- 组级结论必须同时给组名、组内中位数、总体中位数、偏移量与 locator。

## 版本与溯源

每个 source 记录 `version: as-provided` 或材料中真实版本号。若材料无版本字段，保持 `as-provided`，不得编造日期或哈希。
