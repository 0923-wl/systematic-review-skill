# 最小调用示例（合成占位，非真实案例结果）

> 本示例中的稿件、要点与输出全部是**合成占位**（"占位样本""占位指标"），仅用于说明接口与流程；不代表平台固定案例，也不是预先生成的正式答案。真实输入以 /input/case.json 与 task.md 为准。

## 1. 输入

`/input/case.json`（见 case.example.json）

`/input/task.md`

```markdown
# 示例任务（合成占位）
对 manuscript.txt 做论证与章节一致性审查，按 case.json 的要点逐条判定。
```

`/input/manuscript.txt`（合成占位稿件）

```text
Abstract
【合成占位】本研究以占位样本为例，占位处理使占位指标提高了 12%，表明占位处理导致占位结果改善。

Introduction
本研究旨在检验占位处理对占位指标的影响。本文提出占位方法。

Methods
本研究采用横断面设计，在占位点收集占位数据，样本量 n = 40。统计分析使用占位检验。

Results
占位组与对照组的占位指标差异显著 (p < 0.05)。Table 1 占位组结果：占位组 20，对照组 22。

Discussion
结果表明占位处理导致占位指标提升。然而本研究为横断面设计。

Conclusion
占位处理使占位指标提高了 15%。本研究存在占位局限。

References
[1] 占位作者. 占位文献标题. 占位期刊, 2020.
```

## 2. 调用

```bash
A=/skills/weekly-skill/scripts/audit.py
python $A bootstrap --input /input --work /app/work --output /app/output
python $A extract   --input /input --work /app/work --output /app/output
# 模型逐块阅读 chunks/c01.md，写 claims_c01.jsonl
python $A packet    --input /input --work /app/work --output /app/output
# 模型阅读 evidence_packet.md，写 findings_evidence.jsonl、findings_cross.jsonl、checks.jsonl
python $A validate  --input /input --work /app/work --output /app/output --stage final
python $A assemble  --input /input --work /app/work --output /app/output
python $A verify    --input /input --work /app/work --output /app/output
```

模型写的记录示例（一行一条，节选）：

```json
{"id":"C1","quote":"占位处理使占位指标提高了 12%，表明占位处理导致占位结果改善。","para":"P0001","speaker":"author","claim":"占位处理导致占位指标提高 12%（因果表述）","strength":"causal","evidence_ref":[]}
{"id":"F2","category":"argument_chain","type":"logic_gap","severity":"high","status":"confirmed","confidence":"high","title":"横断面设计使用了因果表述","location":{"para":"P0001","quote":"占位处理使占位指标提高了 12%，表明占位处理导致占位结果改善。"},"related_location":{"para":"P0003","quote":"本研究采用横断面设计，在占位点收集占位数据，样本量 n = 40。"},"basis":"方法段明确为横断面设计，无法排除反向因果与混杂；摘要却写“导致”","impact":"主结论的因果性质不成立","revision":"将“表明占位处理导致占位结果改善”改为“与占位结果改善相关”，并在讨论中列出未排除的替代解释","severity_rationale":{"affects_main_conclusion":true,"fixable":true,"affects_reproducibility":false,"rationale_note":"因果强度超出设计"}}
{"facet":"R2","verdict":"finding","finding_ids":["F1"],"note":"摘要 12% 与结论 15% 不一致"}
{"facet":"statistical_reporting","verdict":"pass","finding_ids":[],"note":"核查 P0004：报告了 p 值但未给效应量与区间；样本量 n = 40 已报告"}
```

## 3. 示意输出（节选，由脚本真实生成）

`/app/output/result.json` 顶层键：`case_id`、`review_report`、`evidence_and_boundaries`、`result_status`、`audit`（契约三字段按角色填充；audit 含 claims、findings、facet_checks、coverage、status、uncertainty、evidence_index、severity_rubric、run、change_log）。

`result_status`：

```json
{"overall": "issues_found", "by_severity": {"high": 2, "medium": 1, "low": 1},
 "by_type": {"factual_error": 0, "evidence_insufficient": 1, "inconsistency": 1, "logic_gap": 1, "norm_issue": 1, "suggestion": 0},
 "confirmed_issues": ["F2", "F1", "F3"], "needs_review": ["F4"], "unchecked": [], "rejected_records": [], "input_health": []}
```

`report.md`（节选）：

```markdown
### F2 [high/argument_chain/logic_gap/confirmed] 横断面设计使用了因果表述
- 位置: Abstract p.1 P0001
- 原句: “占位处理使占位指标提高了 12%，表明占位处理导致占位结果改善。”
- 关联位置: Methods p.1 P0003  “本研究采用横断面设计，在占位点收集占位数据，样本量 n = 40。”
- 依据: 方法段明确为横断面设计，无法排除反向因果与混杂；摘要却写“导致”
- 对主结论的影响: 主结论的因果性质不成立
- 严重度理由: {"affects_main_conclusion": true, "fixable": true, "affects_reproducibility": false, "rationale_note": "因果强度超出设计"}
- 修改建议: 将“表明占位处理导致占位结果改善”改为“与占位结果改善相关”，并在讨论中列出未排除的替代解释

| 类别 | 问题数 | 状态 |
|---|---|---|
| 事实核验 (fact_check) | 0 | pass |
| 引用支持 (citation_support) | 1 | finding |
| 方法设计 (method_design) | 0 | pass |
| 统计报告 (statistical_reporting) | 0 | pass |
| 论证链 (argument_chain) | 1 | finding |
| 学术规范 (academic_norm) | 1 | finding |
| 证据支撑 (evidence_support) | 0 | not_checked |
| 章节衔接与前后一致性 (cross_section) | 1 | finding |

- [needs_review:F4] 范围: P0001；原因: 引用文献全文不在材料内；处置: 获取 [1] 全文后核对是否报告同类效应；若不支持，删除该引用
```

`output-check.json`：`{"passed": true, "errors": [], "warnings": []}`
