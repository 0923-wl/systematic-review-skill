# 结果结构模板（templates/result_template.md）

> result.json 由 `audit.py assemble` 生成。本模板说明其结构与契约字段的填充规则，便于他人复用或对接其他审查工具。

## 顶层结构

```json
{
  "case_id": "<来自 case.json；缺失时为 unknown_case_id 并在 uncertainty 说明>",
  "<契约字段名 1>": "<按角色填充，见下表>",
  "<契约字段名 2>": "...",
  "audit": {
    "case_id": "...",
    "input_identity": {"materials": [{"path": "...", "sha256": "..."}], "primary_material": "...", "engine": "...", "n_paragraphs": 0, "n_chunks": 0},
    "summary": {"overall": "...", "n_claims": 0, "n_findings": 0, "by_severity": {}, "by_type": {}, "one_line": "..."},
    "claims": [],
    "findings": [],
    "facet_checks": [],
    "coverage": {"six_categories": {}, "required_six_status": {}, "four_dimensions": {}, "facets": {}, "paragraphs": {}, "sections_detected": {}},
    "status": {"overall": "...", "by_severity": {}, "by_type": {}, "confirmed_issues": [], "needs_review": [], "unchecked": [], "rejected_records": [], "input_health": []},
    "uncertainty": [{"item": "...", "reason": "...", "effect": "...", "scope": "..."}],
    "evidence_index": [{"finding_id": "F1", "quote": "...", "para": "...", "page": 0, "section": "...", "related": {}}],
    "severity_rubric": {"rule": "...", "per_finding": {}},
    "run": {"tool": "...", "version": "...", "assembled_at": "...", "stage": "...", "validation": {}},
    "change_log": []
  }
}
```

## 契约字段的角色填充

| 角色 | 填充内容 |
|---|---|
| findings | n_findings、by_severity、findings（完整问题记录）、severity_rubric |
| evidence | evidence_index、claims_ledger、evidence_basis、boundaries |
| status | audit.status |
| uncertainty | uncertainty、needs_review、unchecked |
| coverage | audit.coverage |
| revisions | 每条问题的 finding_id / severity / action |
| claims | audit.claims |
| summary | audit.summary |
| full | 完整 audit 对象（无法匹配角色时使用） |

## 兜底契约

case.json 未声明 output_contract 时，按题面三块输出：`review_report`（审查报告）、`evidence_and_boundaries`（依据与边界）、`result_status`（结果状态），并在 uncertainty 中记录 `contract_defaulted`。

## 早期诚实骨架

`audit.py bootstrap` 会先写出每个契约字段都存在但标注 `__PENDING__` 的 partial 结果；`verify` 在占位符未被替换时会失败，防止半成品被当作完成品。
