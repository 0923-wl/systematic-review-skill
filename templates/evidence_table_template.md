# 证据表（06_evidence_table.csv）

> 模板用途：阶段 6 产出。综述中的每条论断用 [E##] 回链到本表行号；E## = 证据表中的行编号（E01、E02…），与 record_id（S##）的映射写在表首注释行。

```csv
evidence_id,record_id,study_design,participants_or_sample,timeframe,measures,main_findings,quality_grade,evidence_location,limits
```

| 字段 | 含义 |
|---|---|
| evidence_id | E01、E02…（综述回链用，唯一不重复） |
| record_id | 对应筛选日志的文献 ID（S##），必须出现在最终纳入集 |
| study_design | 研究设计类型 |
| participants_or_sample | 对象/样本/材料范围 |
| timeframe | 研究覆盖时间 |
| measures | 测量方式/指标/数据来源 |
| main_findings | 主要结果（材料原意的压缩，不得夸大） |
| quality_grade | 阶段 3 的质量等级（A/B/C/D） |
| evidence_location | **原文位置**（如 `S001:p.3§第2段` / `S002:abstract§第1句`），必须含页码/摘要/图表/段落定位 |
| limits | 该研究自述或可见的局限 |

规则（check_evidence_links.py 会机械校验这条证据链）：

1. 证据链四层必须闭合：`综述论断 [E##]` → `证据表 E## 行` → `record_id S##` → `evidence_location 原文位置`。任一层缺失即判 FAIL。
2. 每篇最终纳入研究至少一行；一篇研究支撑多个可比较发现时可多行，evidence_id 不同、record_id 相同。
3. main_findings 不得夸大，必须能在 evidence_location 指位置找到原意。
4. quality_grade 为 C 的行被引用时结论标 [C] 降权；D 级不得进入主结论（校验脚本会拦截）。
