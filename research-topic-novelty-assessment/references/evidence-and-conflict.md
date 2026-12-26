# 证据回链、分级与冲突证据规则

## 证据四级

| 等级 | 含义 | 要求 |
|-|-|-|
| `E1_source_fact` | 原材料的逐字事实 | 必须带 `quote` 与 `locator`（真实文件 + 页/行/表/Sheet/字段） |
| `E2_computed_from_E1` | 由 E1 确定性计算得到 | 写清计算规则与输入定位，如词项重叠、冲突句命中 |
| `E3_agent_judgement` | Agent 读材料后的裁决假设 | 标注证据强度 weak→moderate→strong，附支持与尚未排除的证据 |
| `E4_unconfirmed` | 材料未提供或无法解析 | 写清缺失项，不得猜值 |

## locator 规范

统一使用相对 `/input` 的真实路径，并尽量精确到最小定位单元：

- PDF：`{"file": "...pdf", "page": 3}`
- Markdown/TXT/BibTeX：`{"file": "...md", "line": 12}` 或 `{"file": "...bib", "field": "key2023"}`
- CSV/XLSX：`{"file": "...csv", "row": 7}` / `{"file": "...xlsx", "sheet": "S2", "row": 14}`
- JSON：`{"file": "...json", "field": "records.2.abstract"}`
- case.json / task.md：`{"file": "case.json", "field": "..."}`

审计器会校验每个 `locator.file` 在输入目录中真实存在；凭空路径直接报 issue。

## 检索未命中守卫

材料少（<3 篇）、关键词无命中或检索为空时，只能给出：

- `conditional_verdict = insufficient_evidence_in_provided_corpus`
- 创新覆盖状态 `not_covered_in_provided_corpus_only`，并附范围限定语
- 在 `uncertainty.needs_confirmation` 写明需要补哪些检索式、时间窗或数据库

**禁止**把本语料未命中表述为全局首创或领域空白。

## 冲突证据登记与取舍

事实层用中英文否定/局限/相反词表逐句扫描，命中即写入 `conflicting_evidence[]`，每条含：

- `claim`：原文逐字摘录
- `locator`：精确位置与原文引文
- `resolution`：Agent 裁决结果（支持提案 / 削弱提案 / 适用条件不同 / 证据不足）
- `agent_action`：需要对照的任务、数据、评价口径

Agent 必须逐条给出取舍理由；只要仍有未裁决冲突，状态保持 `partial`。仅报支持性证据而漏报相反结论，直接冲击结果正确性与完整性。
