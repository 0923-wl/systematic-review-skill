# 筛选记录（04_screening_log.csv）

> 模板用途：阶段 2 产出，CSV 表头如下。要求：每篇一条记录；排除必须有条款号和具体理由；三轮判定留痕。PRISMA 计数必须从本表重算得出。

## CSV 表头

```csv
record_id,title,authors,year,source,round,decision_r1,decision_r2,conflict_flag,final_decision,triggered_criterion,exclusion_reason,evidence_location,notes
```

字段说明：

| 字段 | 含义 |
|---|---|
| record_id | 文献 ID（S001…） |
| round | title_abstract（题录级）/ full_text（全文级） |
| decision_r1 / decision_r2 | 两次独立判定：include / exclude / undetermined |
| conflict_flag | r1 与 r2 不一致时为 yes（触发第三次复核） |
| final_decision | 复核后的最终结论 |
| triggered_criterion | 决定性命中的条款号（INC-##/EXC-##/NONE）；纳入写 NONE |
| exclusion_reason | 排除理由；纳入留空；信息不足写"信息不足：<缺什么>" |
| evidence_location | 依据位置（全文级必填，如 p.3 第2段 / abstract 第1句） |
| notes | 其他说明（全文不可得、OCR 质量等） |

## 记录规则

1. 题录级对题录池**全量**记录；全文级只对题录级纳入者记录。
2. 排除理由禁止写"不相关""质量差"这类无法复核的话；必须指向条款号 + 材料中的具体事实。
3. 全文不可得：final_decision=exclude，triggered_criterion=EXC-FULLTEXT-UNAVAILABLE，notes 写明尝试过的获取方式。
4. 判定中途发现条款有歧义：停止该批判定，回到阶段 2 升版本改条款，已判定批次重跑。

## PRISMA 计数（04_prisma_counts.md 格式）

| 节点 | 数量 | 重算方式（从筛选日志） |
|---|---|---|
| 识别（各来源合计） | | screening_log 行数（含重复） |
| 去重后 | | 去重标记后剩余 |
| 题录级排除 | | round=title_abstract 且 final=exclude |
| 题录级待定/排除理由分布 | | 按 triggered_criterion 分组计数 |
| 全文级排除 | | round=full_text 且 final=exclude |
| 全文不可得 | | criterion=EXC-FULLTEXT-UNAVAILABLE 计数 |
| 最终纳入 | | 两级均为 include |
