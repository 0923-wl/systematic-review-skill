# 工作流详解

## 目标函数

对每个案例，交付一份能独立复核的整理结果：每份文件的归属与标签可用原文核对；命名/去重/移动留下可回滚记录；换一批同类文件重跑得到一致结果。评分看实际文件系统改动 + 可核验记录，文字自述不能替代运行证据。

## 十一步流水线

1. **probe**：读 case.json，递归发现输入目录/文件清单字段，记录 output_contract 与 case_id。
2. **inventory**：递归扫描，逐文件算 sha256、记录大小/权限/可读性；PDF 用 pypdf 提取元数据与正文线索，解析失败降级到原始字节 regex；合并元数据并标注每个字段的出处（pdf_metadata_or_text / filename_inferred）与缺失字段。
3. **classify**：按 `organized/<doc_type>/<year>/<topic>` 分层，生成受控标签（主题+类型+年份），给归属依据与证据指针，低置信文件进 ambiguous。
4. **dedupe**：三类分组——sha256 完全相同（exact_duplicate）、DOI 相同（same_doi）、标题+作者+年份归一相同（same_work）。按 DOI>journal>非预印本>大小 选保留，其余归档；记录每份的版本阶段（preprint/published/revised/supplement）。
5. **naming**：按模板生成规范名，缺失字段降级为 NOAUTHOR/ND/NOTITLE/NODOI 占位符，特殊字符清洗、超长截断、保留 CJK。
6. **apply**：生成 move/copy 计划，默认 copy 保留原件；目标存在且哈希相同→幂等跳过，内容不同→conflict 保留双方；逐条写日志，生成逆序 undo。
7. **manifest**：生成逐文件清单（六类要素）、CSV 可检索表、前后对照。
8. **relations**：从 case.json 任意记录的 aliases/alias/aka 解析别名分组，从 version_note/version_notes/revision/status 与文件元数据 note 收集版本说明，映射到 file_id 并带证据。
9. **search**：对真实元数据/别名建 search_index.json，回答 case.json 的 queries/questions/searches（或 --query），token 重叠打分，输出命中与证据指针，无命中如实标注。
10. **verify**：重算原件/整理副本 SHA-256，核对 undo 完整性，逐项 pass/fail，输出 recovery_ok。
11. **result**：装配 result.json，保留 output_contract，状态与冲突/缺失一致，把 work 产物复制到 output 并声明真实路径；包含 relations/queries/verification 字段。

## 人工增强的判据

- 题目若指定分类维度（项目/主题/类型/年份），核对脚本的 target_dir 是否满足；不满足则改 classify 的规则并重跑。
- 题目若指定命名模板，用 `--template` 重跑 naming 及下游。
- 对 ambiguous 文件，打开原文确认后修正 classification.json 的 tags/target_dir/confidence，再重跑下游。
- 任何时候手改 work 下 JSON，最后必须重跑 result，保证 result.json 自洽。

## 幂等与回滚验证

- 连续运行两次 `all`，第二次 `apply` 应报告 `skipped_idempotent > 0`、`conflicts = 0`。
- 需要回滚时，按 `undo.json` 的逆序操作执行：copy 模式删除复制出的文件，move 模式把文件移回 src。

## 时间预算

900 秒、64 次模型请求。优先一键 `all` 得到基线并早保存，再针对性增强；不要在单个低价值文件上耗尽预算。
