# 材料形态、解析边界与降级矩阵

本文件说明脚本能确定解析什么、必须留给平台工具取语义的是什么，以及材料缺陷如何写进不确定性。示例均为通用演示，领域无关。

## 脚本可解析范围

CSV 与 TSV：首行为表头，物理行号从 1 计；空行跳过；缺列按空值计入 missing。编码按 utf-8-sig、utf-8、gb18030、latin-1 顺序尝试。

JSON：取第一个由扁平对象组成的数组作为表；键并集为表头；不支持嵌套对象作为数值列，嵌套值转为字符串。

XLSX：仅用 zipfile 与 xml.etree，读取 sharedStrings、workbook、rels 与每张 sheet。支持共享字符串、内联字符串、数值单元格；列号支持 A 到 Z、AA 到 ZZ 及更高；多 sheet 全部输出。合并单元格只有锚点格有值，其余按缺失处理。损坏的工作簿显式报错并保留已解析部分。

文本与代码：脚本识别类型并记录大小，不判断方法对错。模型读代码文本时引用变量名与行号写 locator。

PDF 与图片：脚本只登记路径并标 needs_platform_tool，不臆造内容。

## 维度发现规则

表头 token 归一化后匹配通用词族：batch、channel、estimator、split、replicate、well、sample、time、group、run、plate、lot、day、operator、method、arm、condition、site、position、tech、repeat、cycle、block 等。低基数分类列（不同值数在 2 到 min(行数一半, 20) 之间）也作为候选维度。命中即输出 distinct_values 与 location。哪个维度是真批次或真通道由你结合任务说明裁决，脚本不贴标签。

## 自然波动估计规则

有 replicate、tech、repeat、parallel、duplicate 类维度且每组至少两个值时，用组内中位数的绝对偏离 pooled MAD，source 写该维度列名；否则用列级 MAD，source 写 default_robust；MAD 为零但有极差时用极差除以四兜底并写明方法。稳健 z 尺度为 1.4826 乘以波动估计值。默认阈值：稳健 z 3.5，IQR 系数 1.5，尾部斜率参考 0.1 倍 MAD。案例给定阈值优先，来源写明。

## 平台工具取语义证据

PDF 全文与图表用 pdf-text/render 读取，结论写页码、章节、表名或图号；图谱与曲线用 ocr 读数，写图号；数值复算用 scientific-python，写输入与规则；可编辑产物用 office-renderer 预览确认。工具不可用写 unparsed_material 与 needs_confirmation，不把标签当内容。

## 六类降级矩阵

| 情形 | 识别信号 | 处置 | uncertainty 落栏 |
|-|-|-|-|
| 数据缺失 | missing 大于零或列为空 | 写明缺失行号，不补造 | unresolved 或 limitations |
| 单位不一致 | 同列跨 sheet 量纲不同 | 声明不可直接比较，需确认 | needs_confirmation |
| 重复数不足 | 组内样本少于 3 | 自然波动不可判定，候选降 weak | limitations |
| 对照缺失 | 材料无控制组 | 只用统计基线并显式标注 | needs_confirmation |
| 超量程饱和 | 读数贴上下限、极差异常小 | 标饱和区，不纳入线性趋势 | conflicts 或 limitations |
| 结论冲突 | 两表或图文给出相反方向 | 并列证据，不强行择一 | conflicts |

## 端到端命令

```bash
python /skills/weekly-skill/scripts/fact_ledger.py --case /input/case.json --input-dir /input --work /app/work --output /app/output
python /skills/weekly-skill/scripts/verify_output.py --case /input/case.json --input-dir /input --work /app/work --output /app/output
```

步骤③由模型原子覆盖写整份 result.json，脚本不参与。
