# 异常处理与鲁棒性

## 文件级异常

| 情况 | 识别 | 处置 |
|---|---|---|
| 损坏 PDF | pypdf 抛异常 | 转原始字节 regex 提取 DOI/年份/标题，status=`raw_byte_fallback`/`error:*`，不中断整批 |
| 加密 PDF | `reader.is_encrypted` | status=`encrypted`，元数据只能取文件名，写 uncertainty |
| 扫描件无文本层 | extract_text 为空 | status=`no_text_layer`，元数据缺失如实标注，按文件名保守分类 |
| 中文乱码 | 非 UTF-8 字节 | NFKC 归一化 + slugify 保留 CJK；读取用 latin-1 replace 兜底 |
| 哈希失败 | 权限不足/读取错误 | sha256=None，notes 记 `hash_unavailable`，去重时跳过该文件 |
| 同名不同版本 | DOI/标题族命中 | 建版本族，保留正式版，旧版归档，不覆盖 |
| 权限不足 | os.access/stat 失败 | 记 problems，操作 fail 记 conflict，列入未处理项 |
| 目标冲突 | dst 已存在 | 哈希相同→幂等跳过；不同→conflict 保留双方 |

## 元数据诚实性

- 每个提取字段带 `_provenance`：`pdf_metadata_or_text`（来自原文）或 `filename_inferred`（从文件名推断）。
- `_fields_missing` 列出 title/authors/year/journal/doi 中缺失项。
- 文件名推断的标题在 rationale 中标注 `not verbatim source`，不冒充原文标题。
- 全缺时 `status` 倾向 partial，文件仍进清单但不编造字段。

## 状态语义

- `complete`：无 problems、无 conflicts、有文件。
- `partial`：存在缺失元数据/冲突/失败/问题文件，但产出了部分结果。
- `blocked`：没有任何输入文件。

## 回滚

`undo.json` 存逆序操作。copy 模式撤销=删除复制出的文件（原件未动）；move 模式撤销=把 dst 移回 src。批量操作前可用 `--dry-run` 只生成 plan 与日志、不落盘文件。
