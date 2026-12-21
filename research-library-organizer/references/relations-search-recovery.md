# 关系、检索与恢复核验（v3）

题面："整理文件，也保留版本关系""输出可检索、可交接的清单或知识结构""记录跳过、失败、冲突和恢复方式"。真实评测案例常是资料库修复：带别名、行政版本说明、检索问题与恢复操作。本 Skill 用三个确定性命令覆盖这些能力，全部只读真实数据。

## 别名解析（relations）

- 数据来源：`case.json` 中任意 dict 记录的 `aliases` / `alias` / `aka` 字段（`documents` / `files` / `items` 等容器均可）。
- 映射：用记录里的 `path` / `file` / `filename` / `name` 的 basename，或 `doi` / `title` 映射到 inventory 的 `file_id`。
- 结果：每条别名分组含 `canonical_file_ids`、`aliases`、`evidence`、`case_record_keys`。
- 诚实性：映射不到时 `canonical_file_ids` 为空但保留别名，不猜测归属。

## 版本说明（relations）

- 数据来源：记录的 `version_note` / `version_notes` / `revision` / `status` 字段，以及文件元数据里的 `note`（来自 PDF 原文或文件名）。
- 与 `dedupe.json` 的版本族（`version_decisions`：`preprint` / `published` / `revised` / `supplement`）合并，构成"谁替换谁、保留谁、归档谁"的版本关系。
- 每条说明带 `evidence` 指针（如 `inventory.json:files[F0001].metadata.note`）。

## 检索问答（search）

- 先建 `search_index.json`：每文件记录 title/authors/year/journal/doi/doc_type/aliases/sha256。
- 读取 `case.json` 中的 `search` / `searches` / `query` / `queries` / `question` / `questions`，支持字符串、dict、list 三种形式；也接受 `--query`。
- 打分：query 与真实字段的 CJK/字母数字 token 重叠计数，按分数降序、file_id 升序排列。
- 结果：每题 `answers[]` 含 `matches`（file_id + score + matched_tokens + evidence_refs）与 `match_count`；无命中记 `status=no_match`，不编造答案。

## 恢复核验（verify）

- 逐文件重算原件 SHA-256，与 inventory 比对 → `original_intact` pass/fail。
- 逐计划步骤重算整理副本 SHA-256 → `organized_copy_intact` pass/fail（dry-run/move 模式标 `not_applicable`）。
- 比对 `apply_summary.done` 与 `undo.json` 条目数 → `undo_completeness` pass/fail。
- 汇总 `failures` 与 `recovery_ok`，写入 output/verification.json 与 work/verification.json。

## 与 result.json 的衔接

`result.json` 顶层与 `output_contract` 映射均包含：
`relations` / `aliases` / `alias_groups` / `version_notes` / `search` / `search_results` / `queries` / `verification` / `recovery` / `recovery_ok`。
summary 中含 `alias_groups` / `version_notes` / `queries_answered` / `verification_failures` / `recovery_ok`。

当案例未提供别名或检索问题时，这些产物结构良好且为空（如 `query_count=0`），并在 `policy` 字段说明口径，绝不编造。
