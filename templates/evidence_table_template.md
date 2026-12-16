# 证据表（06_evidence_table.csv）

> 模板用途：阶段 6 产出。综述中的每条论断用 [E##] 回链到本表行号；E## = 证据表中的行编号（E01、E02…），与 record_id（S##）的映射写在表首注释行。

```csv
evidence_id,record_id,study_design,participants_or_sample,timeframe,measures,main_findings,quality_grade,limits
```

| 字段 | 含义 |
|---|---|
| evidence_id | E01、E02…（综述回链用） |
| record_id | 对应筛选日志的文献 ID（S##） |
| study_design | 研究设计类型 |
| participants_or_sample | 对象/样本/材料范围 |
| timeframe | 研究覆盖时间 |
| measures | 测量方式/指标/数据来源 |
| main_findings | 主要结果（材料原意的压缩，不得夸大） |
| quality_grade | 阶段 5 的质量等级（A/B/C/D） |
| limits | 该研究自述或可见的局限 |

规则：

1. 每篇最终纳入研究至少一行；一篇研究支撑多个可比较发现时可多行，evidence_id 不同、record_id 相同。
2. main_findings 必须能在原文中找到对应位置（校验脚本会抽查回链存在性）。
3. quality_grade 为 C/D 的行，在综述中被引用时结论降权。
