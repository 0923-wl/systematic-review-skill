# 支持的数据形态与读取约定

脚本只读输入目录下真实存在的文件，按扩展名分派；解析失败写 unparsed，绝不猜测内容。

| 形态 | 扩展名 | 读取方式 | 定位字段 |
|-|-|-|-|
| 定界表 | csv、tsv、dat、txt | 标准库 csv，首行表头，自动识别 tab | file、column、行号从 2 起 |
| JSON | json | 对象数组与键值数组递归展开 | file、sheet 为键名、索引 |
| Excel | xlsx、xlsm | 纯标准库 zipfile 与 ElementTree；共享字符串、内联字符串、缓存值 | file、sheet 为工作表名、列字母（含 AA）、行号 |
| 文本与脚本 | md、m、py、log、yaml、yml | 只读并记录字符数，供模型人工判读 | file，章节或行号由模型补 |
| PDF | pdf | 平台文本或渲染工具读取 | file、page、figure |

## Excel 注意

使用公式缓存值；无缓存值标 formula_no_cached_value，不自行计算。合并单元格、批注与图表不进入确定性统计，需复核后补写。多工作表逐表统计，locator 必须带 sheet 名与多字母列字母。

## 曲线、图谱与多批次

曲线按时序列或行号建立顺序，斜率与拐点在原始顺序上计算。图谱图片先 OCR 或渲染查看，再以图号与峰位记录，不写虚构数值。存在 batch、channel、well、sample、replicate、day 等字段时做组级统计与偏移；分组依据由列结构与基数判定，不依赖领域词表。两个分组维度时做配对比较并附在趋势段。

## 版本与溯源

证据来源写 as-provided 或材料中的真实版本；材料无版本字段时保持 as-provided，不编造日期或哈希。符号链接一律跳过。
