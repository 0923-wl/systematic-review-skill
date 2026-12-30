# 记录 schema 与结果结构（references/finding_schema.md）

模型只写三类 JSONL 记录；result.json 由 `audit.py assemble` 生成，不要手写。

## 1. 主张记录 claims(_cNN).jsonl

```json
{"id":"C1","quote":"逐字原句","para":"P0123","speaker":"author","claim":"带限定词的一句话复述","strength":"causal","evidence_ref":["Table 2","[12]"]}
```

| 字段 | 说明 |
|---|---|
| speaker | author 作者主张；cited 转述他人观点；hypothetical 假设或可能性表述；control_or_assumption 对照组、限定条件、假设前提 |
| strength | causal 因果；predictive 预测；comparative 比较；correlational 相关；descriptive 描述 |
| evidence_ref | 支撑该主张的稿内位置：段落号、表/图标签、文献编号；本块内找不到写 `[]` |

## 2. 问题记录 findings(_xxx).jsonl

```json
{"id":"F1","category":"cross_section","type":"inconsistency","severity":"high","status":"confirmed","confidence":"high",
 "title":"一句话问题",
 "location":{"para":"P0001","quote":"逐字原句"},
 "related_location":{"para":"P0456","quote":"逐字原句"},
 "basis":"判断依据（含段落号）","impact":"对主结论的影响",
 "revision":"可执行修改：改后句子 / 补什么证据 / 降到什么强度",
 "severity_rationale":{"affects_main_conclusion":true,"fixable":true,"affects_reproducibility":false,"rationale_note":"一句理由"}}
```

| 字段 | 允许值 |
|---|---|
| category | fact_check / citation_support / method_design / statistical_reporting / argument_chain / academic_norm / evidence_support / cross_section |
| type | factual_error / evidence_insufficient / inconsistency / logic_gap / norm_issue / suggestion |
| severity | high / medium / low（与 severity_rationale 推导一致） |
| status | confirmed / needs_review（后者必填 review_reason） |
| confidence | high / medium / low |

## 3. 检查记录 checks.jsonl

```json
{"facet":"R1","verdict":"pass","finding_ids":[],"note":"核查了 P0010–P0020 与 Table 1，未发现问题"}
```

| verdict | 含义 |
|---|---|
| pass | 已核查，未发现问题（note 必须写依据） |
| finding | 发现问题（finding_ids 指向问题记录） |
| needs_review | 稿内无法判定（note 写缺什么） |
| unchecked | 未检查（预算、材料或工具限制），不得补结论 |

## 4. result.json 结构（由脚本生成）

```
case_id                       输入标识（来自 case.json）
<契约字段 1..n>               按名称/描述匹配角色填充：findings / evidence / status / uncertainty / coverage / revisions / claims / summary / full
audit                         完整审计明细
  ├ summary                   总览（状态、计数、最严重问题）
  ├ claims                    主张清单
  ├ findings                  问题清单（按严重度排序，含 page/section）
  ├ facet_checks              检查要点判定
  ├ coverage                  六类检查项、四维度、段落分块台账、章节检测
  ├ status                    overall / by_severity / by_type / confirmed_issues / needs_review / unchecked / rejected_records / input_health
  ├ uncertainty               待复核、不确定、未检查项（含范围、原因、处置）
  ├ evidence_index            每条问题的原句与位置索引
  ├ severity_rubric           判据与逐条理由
  ├ input_identity            材料路径与 sha256、解析引擎
  ├ run                       工具版本、校验状态
  └ change_log                组装变更记录
```

overall 取值：`issues_found`（有已确认或待复核问题）、`no_issue_found`（全部要点 pass 且无问题）、`partial`（材料或覆盖受限）、`blocked`（无可用文本）。

## 5. 契约角色匹配规则

脚本按契约字段的名称与描述猜测角色（可用 work/mapping.json 覆盖，例如 `{"my_report":"findings"}`）：

| 关键词（中英） | 角色 |
|---|---|
| finding/issue/problem/report/问题/清单/报告 | findings |
| evidence/basis/quote/location/source/依据/证据/原句/定位 | evidence |
| status/state/结果状态/状态 | status |
| uncertain/pending/limit/boundary/待复核/不确定/限制/边界 | uncertainty |
| coverage/check/facet/dimension/覆盖/检查/维度 | coverage |
| revision/suggestion/recommendation/建议/修改 | revisions |
| claim/argument/主张/论点 | claims |
| summary/overview/概述/总结 | summary |
| 无法匹配 | full（完整 audit 对象） |
