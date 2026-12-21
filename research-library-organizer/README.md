# Research Library Organizer v3.0

面向「文献与资料自动分类」挑战的 Skill。它对混杂着期刊论文、预印本、会议论文、学位论文、补充材料、数据集和扫描件的科研资料库做**真实的文件系统整理**，全部可回滚、幂等、可复核；并补齐题面强调的**别名、版本关系、检索与恢复核验**能力。

## 目录

```
SKILL.md                          Agent 工作流入口（含 YAML frontmatter）
SUBMISSION.md                     挑战提交说明
GITHUB_URL.txt                    公开作品链接
README.md                         本文件
scripts/
  library_organizer.py             盘点/分类/标签/命名/去重/执行/清单/关系/检索/核验/result 全流程工具
references/
  workflow.md                      流水线与人工增强判据
  classification-rules.md          文档类型、目录层级、主题词表、命名模板
  dedup-and-versions.md            三组去重判据与版本区分
  exception-handling.md            异常识别与处置
  output-contract.md               输出字段与映射
  relations-search-recovery.md     别名/版本说明/检索问答/恢复核验（v3）
examples/                          最小接口示例（非正式案例答案）
tests/test_library_organizer.py     11 项回归测试
```

## 快速开始

```bash
python3 scripts/library_organizer.py all \
  --case /input/case.json --work /app/work --output /app/output --mode copy
```

`all` 一次跑通 11 步：probe → inventory → classify → dedupe → naming → apply → manifest → relations → search → verify → result。或分步执行（见 SKILL.md）。脚本只用 Python 3 标准库；pypdf 存在时用于 PDF 元数据，缺失时自动降级到原始字节提取。

## 设计要点

- **真执行**：产出 `/app/output/organized/` 实体目录，而不是停在建议清单。
- **元数据从原文取**：pypdf 解析 + 原始字节 regex 兜底；取不到就如实标注缺失，不凭空补作者/年份/DOI。
- **可回滚 + 幂等**：默认 copy 模式保留原件；逐条 `operation_log.jsonl` + 逆序 `undo.json`；重跑相同目标哈希一致则跳过。
- **不覆盖不误删**：目标冲突保留双方；重复与旧版本归档到 `_archive/`，不删除。
- **六类要素逐文件交代**：文件类型、元数据字段、目录层级、重复文件、版本差异、权限与来源。
- **别名与版本关系（v3）**：从 case.json 读取 aliases/version_note，映射到文件并带证据，不当场猜测。
- **检索问答（v3）**：对真实元数据建索引，回答 case.json 的 queries，给出命中与证据，无命中如实标注。
- **恢复核验（v3）**：重算原件/副本 SHA-256 与 undo 完整性，逐项 pass/fail，输出 `recovery_ok`。
- **诚实状态**：complete / partial / blocked 与冲突缺失一致；result.json 保留 output_contract 并声明真实交付物路径。

## 与常见做法的差异

- 不只输出分类建议，而是真正改动目录并记录回滚。
- 元数据带出处（原文 vs 文件名推断），缺失不编造。
- 去重按 DOI>journal>非预印本>大小 确定性选保留，换批文件重跑结论一致。
- 同时覆盖分类、标签、命名、去重、版本、别名、检索、批量整理、恢复核验与异常处理，而非只做单一环节。

## 能力边界

工具验证文件归属、元数据出处、命名一致性、去重与版本决策、别名/版本关系、检索命中、操作可回滚性与清单完整性；不证明文献科学结论，不替代安全/伦理审批。示例中数字与文件名均为接口演示，不是正式案例答案。
