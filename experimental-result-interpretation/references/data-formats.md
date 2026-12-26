# 支持的数据形态、依赖与边界

## 1. 运行环境与依赖

- Python 3 标准库：`csv`、`json`、`math`、`statistics`、`zipfile`、`xml.etree.ElementTree`、`re`、`argparse`。**无需 pip 安装任何包。**
- 运行时脚本：`/skills/weekly-skill/scripts/interp_facts.py`、`/skills/weekly-skill/scripts/interp_validate.py`。
- PDF / 图像 / Office 用平台 `pdf-text-tool`、`pdf-render-tool`、`ocr-tool`、`office-renderer` 读取；事实层不解析二进制，只把路径与原因列入 `unparsed_materials` / `materials_to_read_by_agent`。

## 2. 事实层支持的格式

`interp_facts.py` 只读 `/input` 下真实存在的文件，按扩展名分派；解析失败写入 `parse_errors`，绝不猜测内容。

| 形态 | 扩展名 | 读取方式 | 定位字段 |
|-|-|-|-|
| 定界表 | .csv/.tsv/.dat/.txt | csv 模块，首行表头；自动识别 tab | `file`、`column`、原始行号 |
| JSON | .json | 对象数组 / 键值数组递归展开 | `file`、`sheet`=键名、索引 |
| Excel | .xlsx/.xlsm | 纯标准库 zipfile + ElementTree；解析 sharedStrings、内联字符串、缓存值 | `file`、`sheet`=工作表名、列字母（含 AA+）、行号 |
| 文本/脚本 | .md/.m/.py/.log/.yaml | 记录字符数，列入 `materials_to_read_by_agent` 供 Agent 读取 | `file`、行号/章节由 Agent 补 |
| PDF / 图像 / 其他 | .pdf 等 | 列入 `materials_to_read_by_agent`，由 Agent 用工具读取 | `file`、`page`、`figure` |

### Excel 注意

- 使用公式的缓存值；无缓存值时记 `formula_no_cached_value`，不自行计算。
- 合并单元格、批注、图表不进入确定性统计；Agent 需用 office-renderer 或 pdf-renderer 复核后补写。
- 多工作表逐表统计，locator 必须带 Sheet 名，并与论文/说明中的表号对齐。

### 曲线与图谱

- 原始曲线等时序数据，按 `order` 列或行号建立顺序；斜率与拐点在原始顺序上计算，逐条保留所属样本/批次/重复上下文。
- 图谱若为图片，先用 OCR 或渲染工具查看，再以"图号 + 峰值/峰位"记录，不写虚构数值。

### 多批次与配对设计

- 存在 batch/channel/well/sample/replicate/estimator/split 等字段时自动做组级统计与偏移检测。
- 组级结论必须给组名、组内中位数、总体中位数、偏移量与 locator。
- 两个分组维度 × 一个数值指标时，逐分层做配对差、方向一致率与偏离层识别；方向标签按"较高水平 − 较低水平"给出，解读时须回到实际列名与水平值。

## 3. 列角色识别

`group`（batch/channel/well/sample/replicate/estimator/split/fold/classifier/model 等）、`order`（time/date/cycle/step 等）、`value`（可解析为数值的列）。角色只是启发式，Agent 应以真实表头与材料定义为准，不因字段名误判实验设计。

## 4. 输出契约

`result.json` 至少保留 `case.json.output_contract.fields` 全部键与 `case_id`；常用字段：

- 标识与状态：`case_id`、`status`、`valid`、`routing`
- 契约主字段与五段：`result`、`interpretation`、`five_segments`（三处同源，各含 `trend`、`anomaly_points`、`possible_causes`、`verification_steps`、`followup_experiments`）
- 证据：`evidence` / `sources`（`source`、`locator`、`claim`、`kind`、`version`）
- 科学要素：`six_elements`、`controls`、`parameters`、`risk_and_anomaly`
- 事实层产物：`data_quality`、`thresholds`、`group_comparisons`、`capability_trace`、`testable_leads`
- 边界与变更：`uncertainty`（`unresolved`、`assumptions`、`needs_confirmation`、`conflicts`）、`changes`（`from`、`to`、`reason`、`evidence`、`impact_on_scope`）

## 5. 适用边界与不适用情况

- 适用：实验读数、曲线族、多批次/多通道表格、多工作表工作簿、计算实验对照、仪器日志的解释与异常归因。
- 不适用：从零撰写实验方案、文献综述、论文起草、替代安全与伦理审查、给出未经验证的临床或工艺决策。
- 限制：事实层无法读取扫描版 PDF 或图像像素；无法验证仪器真实状态；不掌握题外历史记录。此类缺口一律写 `needs_confirmation`。
- 版本与溯源：每个 source 记录 `version: as-provided` 或材料中真实版本号；材料无版本字段时保持 `as-provided`，不得编造日期或哈希。
