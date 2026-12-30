# 审查报告模板（templates/report_template.md）

> 本模板说明 report.md 的结构；实际报告由 `audit.py assemble` 自动生成，无需手写。

```markdown
# 论证与章节一致性审查报告

- case_id: <输入标识>
- 总体状态: issues_found / no_issue_found / partial / blocked
- 主张: N 条；问题: N 条（高 a / 中 b / 低 c）；待复核: N；未检查项: N
- 材料与引擎: <文件> (<pymupdf|pypdf|pdftotext|text|docx-xml>)

## 一、问题清单（按严重度排序）

### F1 [high/cross_section/inconsistency/confirmed] <一句话问题>
- 位置: <章节> p.<页> P<段落>
- 原句: “<逐字原句>”
- 关联位置: <章节> p.<页> P<段落>  “<逐字原句>”
- 依据: <稿件内的证据，含段落号>
- 对主结论的影响: <说明>
- 严重度理由: {"affects_main_conclusion": true, "fixable": true, "affects_reproducibility": false, "rationale_note": "<一句理由>"}
- 修改建议: <可执行修改>

## 二、检查覆盖

| 类别 | 问题数 | 状态 |
|---|---|---|
| 事实核验 (fact_check) | n | finding / no_finding_recorded |
| ... | | |

| 检查维度 | 判定 | 关联问题 | 说明 |
|---|---|---|---|
| R1 | pass / finding / needs_review / unchecked | F1, F2 | <核查了哪些段落，依据是什么> |

## 三、依据与边界

### 待复核 / 不确定 / 未检查
- [<item>] 范围: <scope>；原因: <reason>；处置: <effect>

### 主张清单（已区分作者主张 / 引用他人 / 假设情形 / 对照与假设条件）
- C1 [author/causal] @P0001: <主张>  ← <证据指针>

## 四、运行记录
- 工具: paper-argument-consistency-audit vX；组装时间
- 分块数 / 未处理段落 / 被拒绝的记录 / 变更记录
```

## 写作要求

- 原句必须逐字，位置精确到段落号与页码。
- 每条问题必须回答：在哪、为什么是问题、怎样影响结论、怎么改。
- 待复核与未检查项单独列出，不与已确认问题混在一起。
