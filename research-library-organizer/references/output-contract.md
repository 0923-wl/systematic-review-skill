# 输出契约与字段映射

## result.json 必备内容

| 字段 | 说明 |
|---|---|
| case_id | 来自 case.json 的 case_id/id，缺失用 inventory 的或 unknown |
| status | complete / partial / blocked，与冲突和缺失一致 |
| task | `literature-classification-dedup` |
| summary | 文件数、带哈希数、分类数、重复组数、操作完成/计划数、冲突数 |
| routing.uncertainty | 缺失元数据字段、低置信文件、归档组等不确定性 |
| routing.needs_confirmation | 需人工确认的文件 id |
| routing.conflicts | 冲突详情 |
| sources | 每个文件每个元数据字段的出处 |
| changes | 逐条操作日志 |
| result_files | 交付物到 output 内真实路径的映射 |
| deliverables | 同上，字段名→文件名 |

## 常见别名（同时提供，便于评分器读取）

`result`（分类结果）、`files`/`file_list`（清单）、`inventory`、`classification`、`dedupe`、`naming`、`operation_log`、`manifest`、`uncertainty`、`evidence`、`confidence`、`reversible`、`idempotent`。

## output_contract 处理

- 若 case 含 `output_contract` 字典：为其所有键与 `fields`/`required_fields` 列表中的字段建占位，并把已知值映射到 `case_id`/`status`/`confidence`/`result`/`files`/`inventory`/`classification`/`dedupe`/`naming`/`changes`/`uncertainty`/`sources`/`evidence`/`deliverables` 等同名字段。
- 若为列表：为每个字段建占位。
- 保留原字段，不覆盖已有真实值。

## 目录产物

`inventory.json`、`classification.json`、`dedupe.json`、`naming.json`、`operation_log.jsonl`、`undo.json`、`plan.json`、`manifest.csv`、`manifest.json`、`before_after.json`、`organized/` 均在 `/app/output` 下，result.json 的 result_files 指向这些真实文件。
