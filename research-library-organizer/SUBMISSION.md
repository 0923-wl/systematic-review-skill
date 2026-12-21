# 提交说明 — Research Library Organizer

## 好任务

科研人员的资料库往往混杂着期刊论文、预印本、会议论文、学位论文、补充材料、数据集和扫描件。让它真正可用需要把每份文件归入正确目录、补齐元数据、统一命名、识别重复与版本差异，并在一次操作中完成批量整理。常见失败是把"分类"做成聊天建议、凭文件名猜元数据、改名去重不可逆。这道题要求交付能被独立复核、可回滚、换批文件重跑一致的真实整理结果，具有明确的资料管理价值。

## 好作品

一个可被 Agent 调用的 Skill + 一套确定性 Python 工具链（`library_organizer.py`），十一步流水线：

1. **probe** 从 case.json / 文件系统发现输入；
2. **inventory** 逐文件算 sha256、记录权限、从原文（pypdf + 原始字节兜底）提取元数据并标注出处；
3. **classify** 按 `organized/<类型>/<年份>/<主题>` 分层，生成受控标签与归属依据；
4. **dedupe** 用哈希/DOI/标题+作者年份识别重复与版本族，确定性选保留、其余归档；
5. **naming** 按模板生成规范名，缺失字段降级为显式占位符；
6. **apply** 生成并执行可回滚、幂等的批量操作，冲突保留双方；
7. **manifest** 生成六类要素逐文件清单与前后对照；
8. **relations** 解析 case.json 的别名（aliases/aka）与行政版本说明（version_note/revision/status），映射到文件并带证据；
9. **search** 对真实元数据/别名建索引，回答 case.json 的检索问题（queries/questions），给出命中与证据，无命中如实标注；
10. **verify** 重算原件/副本 SHA-256 与 undo 完整性，逐项 pass/fail，输出 `recovery_ok`；
11. **result** 装配自洽的 result.json，保留 output_contract 并声明真实交付物路径。

输入输出：读 `/input/case.json`、`task.md` 与材料文件；写 `/app/work` 中间产物与 `/app/output` 最终结果（含 result.json、manifest、undo 与 organized 目录）。适用条件：任何需要整理、分类、命名、去重科研资料库的场景。异常处理覆盖损坏/加密 PDF、无文本层扫描件、中文乱码、同名不同版本、权限不足与目标冲突。

## 好效果

- 与基础 Agent 只给建议清单相比，本 Skill 产出 `/app/output/organized/` 实体目录与逐条操作日志，交付物可直接进入资料库并独立复核。
- 可核验增益：每份文件有 sha256、元数据出处、哈希去重决策、前后对照与 undo 方案；重跑幂等（第二次运行报告 skipped_idempotent、conflicts=0）。
- 覆盖题面"整理文件，也保留版本关系"：别名与版本说明映射带证据、检索问答给出命中文件与证据指针、恢复核验逐项 pass/fail，均写入 result.json 的 `relations`/`queries`/`verification` 字段。
- 11 项回归测试覆盖：全文件哈希、精确重复与 DOI 重复检测、原文元数据提取、契约字段、交付物存在性、实体目录生成、幂等性、回滚文件、别名/版本说明解析、检索问答证据、恢复核验。测试全部通过。
- 说明：本提交不编造平台分数、白板结果或正式案例答案；实际增益由平台固定案例的基础 Agent / Skill Agent 对照评测产生。

## 公开作品链接

见 `GITHUB_URL.txt` 第一行，评审无需登录即可打开并找到本作品目录。
