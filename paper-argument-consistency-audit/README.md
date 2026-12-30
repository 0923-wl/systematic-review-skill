# 论证与章节一致性审查 Skill（paper-argument-consistency-audit）

对一篇论文或科研稿件做"论证与章节一致性审查"的可被 Agent 调用的 Skill：抽取作者主张（区分作者主张 / 转述他人 / 假设情形 / 对照与限定条件），逐条对齐证据，核查推理链与章节衔接，输出**定位到句子的逐字原句、问题类型、可解释严重度与可执行修改建议**，并如实列出待复核与未检查项。

## 目录

```
SKILL.md                       Skill 本体：触发、执行协议、判定规则、异常处理、自查
scripts/audit.py               确定性工具层（仅标准库；pymupdf/pypdf/pdftotext 可选）
references/severity_rubric.md  严重度三问判据、问题类型、确定性与边界
references/finding_schema.md   记录 schema 与 result.json 结构、契约角色匹配规则
references/checklists.md       主张抽取清单、六类检查项、章节衔接四对照、误报防线
templates/report_template.md   审查报告模板
templates/result_template.md   结果结构模板
examples/case.example.json     示例 case.json（合成占位）
examples/synthetic_example.md   最小调用示例（合成占位，非真实案例结果）
tests/test_audit.py            纯标准库冒烟测试（12 项）
SUBMISSION.md                   提交说明（好任务 / 好作品 / 好效果）
GITHUB_URL.txt                  本作品的 GitHub 公开链接
```

## 快速使用

环境：Python 3.9+（标准库即可）。PDF 文本层抽取按顺序尝试 pymupdf → pypdf → pdftotext；扫描版请配合平台 OCR 工具（见 SKILL.md 第 2 步）。

```bash
A=<本目录>/scripts/audit.py
python $A bootstrap --input /input --work /app/work --output /app/output   # 解析契约/要点/材料，落一份诚实的 partial 结果
python $A extract   --input /input --work /app/work --output /app/output   # 带锚点全文、分块、结构、数字候选
python $A packet    --input /input --work /app/work --output /app/output   # 证据包：主张×证据、跨章节并排
python $A validate  --input /input --work /app/work --output /app/output --stage final  # 校验模型写的记录
python $A assemble  --input /input --work /app/work --output /app/output   # result.json + report.md
python $A verify    --input /input --work /app/work --output /app/output   # 只读终检 output-check.json
```

模型（或人工）写的三类记录放在工作目录：`claims*.jsonl`、`findings*.jsonl`、`checks.jsonl`，格式见 references/finding_schema.md。

## 关键方法

1. **契约从真实输入读取**：output_contract 的任意形状（字典、fields 子字典、列表）都会被解析，字段名与描述只用于猜测填充角色（可用 `work/mapping.json` 覆盖），result.json 保留全部原始字段与 case_id。
2. **逐字原句校验**：每条主张和问题的 `quote` 必须在稿件对应段落中逐字命中；不命中时脚本给出最接近的原句，模型照抄或删除记录，杜绝凭记忆改写。
3. **可解释严重度**：每条问题回答三问（是否动摇主结论 / 能否用现有材料修正 / 是否影响可复现性），脚本据此推导等级并校验一致性，避免"一律中等"。
4. **跨章节并排证据包**：摘要 / 引言承诺 / 方法 / 结果标题与图表 / 讨论结论并排呈现，并给出"只在摘要或结论出现的数字"候选，供模型逐项核对。
5. **诚实覆盖台账**：六类检查项与全部审查要点各有判定（pass 也写依据）；未处理段落、缺失章节、扫描版、引用不可得都进入 uncertainty；bootstrap 先落 partial 骨架，终检未替换占位符即失败。
6. **只读终检**：verify 只写 output-check.json，不改 result.json；测试验证终检前后文件哈希一致、重复终检幂等。

## 运行测试

```bash
python -m unittest tests.test_audit -v
```

12 项测试覆盖：契约形状解析与角色匹配、标题识别与章节归组、逐字原句校验（命中 / 段落错位 / 不存在 / 近似）、严重度判据、占位词检测、全流程组装与只读终检、默认契约兜底、角色覆盖、伪造原句拒绝、PDF 文本层往返与扫描版识别（有 PDF 库时）。

## 适用范围与限制

- 适用于 PDF、txt、md、docx、html 等可抽取文本的稿件；扫描版需外部 OCR。
- 引用支持只能判断稿内可判断的部分；被引文献全文不在材料内时标 needs_review，不编造文献内容。
- 脚本不做判断：数字候选、自动提示只是线索，必须由模型回到原句核对。
- 不做文字润色、查重、参考文献格式检查、原始数据复算、投稿选刊。

## 维护

- 版本 1.0.0；记录 schema 与枚举变更需同步 SKILL.md、references/finding_schema.md 与 tests。
- 问题反馈请附 work/validation.json 与 output/output-check.json。
