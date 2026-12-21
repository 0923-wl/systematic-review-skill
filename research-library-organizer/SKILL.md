---
name: research-library-organizer
description: 文献与资料自动分类、元数据补齐、统一命名、去重与版本区分、批量整理。对混杂着期刊论文、预印本、会议论文、学位论文、补充材料、数据集和扫描件的科研资料库做真实的文件系统操作，全部可回滚、幂等、可复核。当任务要求整理文献目录、给文件分类打标签、按模板重命名、识别重复下载、区分预印本与正式版、生成可检索清单或批量整理科研资料时使用。不用于单篇文献精读、全文翻译、写作润色或文献检索发现。
---

# Research Library Organizer

把真实科研资料库整理成一个可检索、可交接、可回滚的目录。核心承诺：**真正改动文件系统、元数据只从原文提取、每次操作留痕可回滚、重跑结果一致**。

v3 在 v2 的分类/去重/命名/批量整理之上，补齐论文题面明确要求的四类高价值能力：**别名解析（aliases）、行政版本说明（version notes）、检索问答（searches/questions）、恢复与索引核验（recovery/index verification）**。这些能力都从 `case.json` 与真实文件读取，绝不编造。

## 何时使用 / 何时不用

- 用：整理文件目录、分类打标签、按规则重命名、识别重复、区分版本、批量归档、生成清单、补元数据、记录跳过/冲突/恢复。
- 不用：精读单篇文献、全文翻译、润色写作、检索发现新文献（属于文献检索课题）。

## 运行契约（必须遵守）

- 原始输入在 `/input/case.json` 与 `/input/task.md`；材料文件在 `/input` 下（按题目给出的目录）。
- 所有中间产物写到 `/app/work`；最终结果与可编辑产物写到 `/app/output`，其中必须包含 `result.json`。
- 本 Skill 的所有脚本位于本目录的 `scripts/` 下，评测时安装到 `/skills/weekly-skill/scripts/`。只用 Python 3 标准库；`pypdf` 存在时用于 PDF 元数据，不存在时自动降级到原始字节提取，无需安装依赖。
- 时间预算 900 秒、每响应 16384 tokens、最多 64 次模型请求。**尽早保存诚实的中间结果，再增量改进**。
- 提交包只含文本文件；不得编造分数、白板结果、正式案例答案或缺失的软件状态。

## 关键原则（违反即失分）

1. **真执行，不停在建议**：必须调用脚本把文件实际归入目录、改名、归档，产出 `/app/output/organized/` 实体目录，而不是只在回复里列清单。
2. **元数据从原文取**：标题/作者/年份/期刊/DOI 只能来自文件本身（pypdf 解析或原始字节 regex）；取不到就写进 `_fields_missing` 和 `uncertainty`，**绝不凭空补**。
3. **可回滚 + 幂等**：批量操作默认 `copy` 模式保留原件；每次操作写 `operation_log.jsonl` 与 `undo.json`；重跑遇到相同目标且哈希一致时跳过。
4. **不覆盖、不误删**：目标已存在且内容不同 → 记为 conflict 并保留双方；重复文件/旧版本 → 归档到 `_archive/`，不删除。
5. **诚实状态**：有缺失/冲突/失败时 `status=partial`，只在全部干净时才写 `complete`，无文件写 `blocked`。

## 标准流程

脚本：`python3 /skills/weekly-skill/scripts/library_organizer.py <命令> ...`

### 0. 一键跑通（首选）

```bash
python3 /skills/weekly-skill/scripts/library_organizer.py all \
  --case /input/case.json --work /app/work --output /app/output \
  --mode copy
```

`all` 依次执行 probe → inventory → classify → dedupe → naming → apply → manifest → **relations → search → verify** → result。默认扫描 `/input`（由 probe 自动发现），`copy` 模式保留原件。若已知材料在固定子目录，加 `--root /input/<材料目录>`（可重复）。想先看方案可加 `--dry-run`。若有额外检索问题可加 `--query "问题文本"`。

**优先用 `all` 一次跑通全部 11 步**，确保 `result.json` 同时包含整理结果与关系/检索/核验产物。

### 1. 分步执行（需要人工判断时）

```bash
S=/skills/weekly-skill/scripts/library_organizer.py
python3 $S probe     --case /input/case.json --work /app/work
python3 $S inventory --case /input/case.json --work /app/work --root /input/materials
python3 $S classify  --case /input/case.json --work /app/work
python3 $S dedupe    --case /input/case.json --work /app/work
python3 $S naming    --case /input/case.json --work /app/work --template '{author}_{year}_{title}'
python3 $S apply     --case /input/case.json --work /app/work --output /app/output --mode copy
python3 $S manifest  --case /input/case.json --work /app/work --output /app/output
python3 $S relations --case /input/case.json --work /app/work                 # 别名 + 版本说明
python3 $S search    --case /input/case.json --work /app/work --query "..."   # 检索问答
python3 $S verify    --case /input/case.json --work /app/work --output /app/output  # 恢复核验
python3 $S result    --case /input/case.json --work /app/work --output /app/output
```

### 2. 读题后按需人工增强

脚本给出确定性基线后，Agent 应读取 `/input/task.md` 与真实文件内容，做脚本无法自动完成的部分：

- 核对分类/标签是否符合本题的具体维度（项目/主题/类型/年份）；
- 对 `ambiguous` 与低置信文件，打开原文确认后修正 `classification.json`；
- 完善命名模板（作者-年份-标题、DOI、期刊缩写等题目指定格式）后重跑 `naming`/`apply`/`manifest`/`result`；
- 对扫描件无文本层、加密 PDF、中文乱码、同名不同版本，确认脚本已记录到 notes/conflicts 并如实说明。

**每次手改 work 下的 JSON 后，必须重跑下游命令并最后重跑 `result`，保证 result.json 与产物一致。**

## 输出结构

`/app/output/` 下：

| 文件 | 内容 |
|---|---|
| `result.json` | 主结果：case_id、status、主结果、不确定性、来源、变更记录、output_contract 原字段 |
| `inventory.json` | 每文件哈希、路径、大小、权限、doc_type、元数据与出处 |
| `classification.json` | 目录归属、标签、置信度、归属依据、证据指针 |
| `dedupe.json` | 重复/版本分组、保留与归档决策、版本判定 |
| `naming.json` | 原名→规范名、模板、降级字段、字段来源 |
| `operation_log.jsonl` | 逐条操作与状态（done/skipped/conflict/failed） |
| `undo.json` | 逆序回滚方案 |
| `plan.json` | 完整执行计划 |
| `manifest.csv` / `.json` | 可检索清单，六类要素逐文件交代 |
| `before_after.json` | 整理前后对照 |
| `relations.json` | 别名分组（aliases）+ 行政版本说明（version notes），每条带证据来源 |
| `search_index.json` | 可检索索引：标题/作者/期刊/DOI/标签/别名/哈希 |
| `search_results.json` | 对 `case.json` 中 searches/questions 的回答，含命中文件与证据指针；无命中如实标 `no_match` |
| `verification.json` | 恢复核验：原件哈希、整理副本哈希、undo 完整性逐项 pass/fail |
| `organized/` | 实际整理后的文件库（按 类型/年份/主题 分层，重复入 `_archive/`） |

`result.json` 会保留 `case.json` 中 `output_contract` 的所有字段，并填充 `result`/`files`/`uncertainty`/`sources`/`evidence`/`relations`/`aliases`/`version_notes`/`queries`/`verification`/`recovery_ok` 等常见别名。

## 关系、检索与恢复核验（v3 重点）

题面强调"整理文件，也保留版本关系"，并要求输出可检索、可交接、可复核的结果。评测的真实案例往往是"资料库修复"：给出带别名、行政版本说明、检索问题和恢复操作的真实文件。务必让 `result.json` 覆盖这些：

1. **别名解析**：`relations` 从 `case.json` 的 `documents/aliases/aka` 记录中读取别名，用路径 basename、DOI、标题映射到 inventory 的 file_id；映射不到时保留别名但 `canonical_file_ids` 为空并说明，绝不猜。
2. **版本说明**：`relations` 收集 `version_note/version_notes/revision/status` 及文件元数据里的 `note`，与 `dedupe.json` 的版本族一起构成版本关系，说明谁替换谁、谁保留谁归档。
3. **检索问答**：`search` 对真实元数据/文件名/别名建索引，回答 `case.json` 中的 `queries/questions/searches` 或 `--query`；用透明 token 重叠打分，给出命中文件与证据指针，无命中如实报告。
4. **恢复核验**：`verify` 重算每个原件与整理副本的 SHA-256，核对 undo 条目数与 done 数一致，输出逐项 pass/fail 与 `recovery_ok`。这是"可回滚、可复核"的直接证据。

当 `case.json` 没有给别名或检索问题时，这些命令产出空的、结构良好的产物（如 `query_count=0`），并如实说明，不要编造。

## 六类要素逐项交代

清单对每份文件都记录：文件类型（doc_type）、元数据字段（present/missing）、目录层级（target_dir）、重复文件（duplicate_decision）、版本差异（version_decisions）、权限与来源（permissions + provenance）。缺一不可。

## 异常处理

| 情况 | 处理 |
|---|---|
| 损坏/加密 PDF | pypdf 失败 → 原始字节 regex 提取，status 记 `raw_byte_fallback`/`encrypted`，不中断 |
| 扫描件无文本层 | status `no_text_layer`，元数据缺失写 uncertainty，按文件名保守分类 |
| 中文乱码 | NFKC 归一化，slugify 保留 CJK 字符 |
| 同名不同版本 | dedupe 用 DOI/标题+作者+年份建版本族，保留正式版、归档预印本，不覆盖 |
| 权限不足 | 哈希取不到记 `hash_unavailable`，操作失败记 conflict，写清未处理项 |

## 边界

工具验证的是文件归属、元数据出处、命名一致性、去重/版本决策、操作可回滚性与清单完整性；不证明文献科学结论，不判断单位物理意义，不替代安全/伦理审批。示例中的数字与文件名均为接口演示，不是正式案例答案。
