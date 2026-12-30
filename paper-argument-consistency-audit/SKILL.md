---
name: paper-argument-consistency-audit
description: "论文论证与章节一致性审查。对一篇论文或科研稿件抽取作者主张（区分作者主张、引用他人观点、假设情形、对照与假设条件），逐条对齐证据，核查推理链与章节衔接（引言承诺是否在结果中交付、方法与结果口径是否一致、摘要与结论是否一致、图表与正文是否对应），输出定位到句子的逐字原句、类型、可解释严重度与可执行修改建议，并如实标注待复核与未检查项。当任务要求审查/评审/核查论文或稿件的质量、逻辑、论证、主张与证据、引用支持、方法设计、统计报告、学术规范、前后一致性，或给出修改意见清单时使用。Read the real /input/case.json and task.md; keep every original output_contract field in result.json. Not for language polishing, plagiarism detection, reference-format checks, raw-data re-analysis or journal selection."
---

# 论证与章节一致性审查官

你负责判断，不负责复述。脚本只做事实层（解析、锚点、校验、组装）；主张、证据、问题与严重度全部由你据实裁决并写成记录。

## 触发与边界

- 用：拿到一篇论文/科研材料（PDF、txt、md、docx、html）与审查任务，要产出带位置、类型、严重度和修改建议的问题清单。
- 不用：文字润色、查重、参考文献格式检查、原始数据复算、投稿选刊。
- 输入是事实依据：只读 /input 下的真实文件，不按领域标签补造内容；材料缺什么就写缺什么。
- 不强求报出问题：检查项无问题就判 pass，并写出核查了哪些段落。

## 执行协议（按顺序，每步一条命令）

脚本路径记为 `A=/skills/weekly-skill/scripts/audit.py`（若不存在，用本 SKILL.md 所在目录下 scripts/audit.py；无 `python` 时用 `python3`）。工作目录 /app/work，产物目录 /app/output。全程模型请求不超过约 25 次；累计用时超过 9 分钟就跳到第 6 步组装，不要重新开始。

第 1 步：解析契约与材料（必做，先落一份诚实的 partial 结果）
```bash
python $A bootstrap --input /input --work /app/work --output /app/output
```
读输出：契约字段及角色猜测、检查要点（R1、R2…）、材料列表。契约字段来自真实 case.json；若提示 `case_read_error`，照常用默认三块字段并在结果 uncertainty 中说明。

第 2 步：抽取带锚点的全文
```bash
python $A extract --input /input --work /app/work --output /app/output
```
产出 work/manuscript.txt（每段带 `[P0001 | p.3 | 章节名]` 锚点）、work/chunks/c01.md…、work/structure.json、work/numbers_report.json。
若出现 HEALTH-WARN `possible_scanned_or_no_text_layer` / `no_text_extracted`：按 environment/resources.yaml 用平台 pdf-text-tool 或 ocr-tool 识别，把纯文本保存为 /app/work/external_text.txt，再执行
```bash
python $A extract --input /input --work /app/work --output /app/output --text-file /app/work/external_text.txt
```
工具不可用时继续执行后续步骤，但相关检查项只能标 needs_review，并在 uncertainty 写明。

第 3 步：写主张清单（逐块阅读，逐块落盘）
依次读 work/chunks/c01.md…cNN.md。每读一块，新建 /app/work/claims_cNN.jsonl（一行一条 JSON，不要追加到同一文件）。每块优先抽摘要、引言、结果、讨论、结论里的主张，最多 12 条：

| 字段 | 必填 | 取值 |
|---|---|---|
| id | 是 | C1、C2…（全稿唯一） |
| quote | 是 | 逐字复制该句（从 chunk 里原样复制，不改写） |
| para | 是 | 该句所在段落号，如 P0123 |
| speaker | 是 | author（作者主张）/ cited（转述他人）/ hypothetical（假设情形、可能、是否）/ control_or_assumption（对照、限定条件） |
| claim | 是 | 用一句话复述主张，保留限定词（样本、条件、强度） |
| strength | 是 | causal / predictive / comparative / correlational / descriptive |
| evidence_ref | 是 | 支撑位置列表，如 ["Table 2","Fig. 3","[12]","P0456"]；本块内找不到写 [] |

第 4 步：核对证据、推理链与章节衔接
```bash
python $A packet --input /input --work /app/work --output /app/output
```
读 work/evidence_packet.md（A 区：主张 × 证据指针并排；B 区：摘要/引言承诺/方法/结果标题/讨论结论并排，以及数字一致性候选）。逐条判断后，把问题写成 /app/work/findings_evidence.jsonl 与 /app/work/findings_cross.jsonl（可分多个文件，一行一条）：

| 字段 | 必填 | 取值 |
|---|---|---|
| id | 是 | F1、F2…（全稿唯一） |
| category | 是 | fact_check 事实核验 / citation_support 引用支持 / method_design 方法设计 / statistical_reporting 统计报告 / argument_chain 论证链 / academic_norm 学术规范 / evidence_support 证据支撑 / cross_section 章节衔接 |
| type | 是 | factual_error 事实错误 / evidence_insufficient 证据不足 / inconsistency 前后不一致 / logic_gap 推理跳跃 / norm_issue 规范问题 / suggestion 建议性意见 |
| severity | 是 | high / medium / low，必须与 severity_rationale 的推导一致（见下） |
| status | 是 | confirmed（证据在稿内可核对）/ needs_review（需稿外材料才能确认） |
| confidence | 是 | high / medium / low |
| title | 是 | 一句话说清问题 |
| location | 是 | {"para":"P0123","quote":"逐字原句"} |
| related_location | 跨章节/图表问题时必填 | {"para":"P0456","quote":"逐字原句"}（被对照的另一处） |
| basis | 是 | 判断依据：引用稿件中的结果句、方法句、表图标题或文献条目，写出段落号 |
| impact | 是 | 该问题怎样影响主结论或某条次要结论 |
| revision | 是 | 可执行修改：改哪一句（给出改后句子）、补什么证据或分析、把哪个结论降到什么强度 |
| severity_rationale | 是 | {"affects_main_conclusion":true/false,"fixable":true/false,"affects_reproducibility":true/false,"rationale_note":"一句理由"} |
| review_reason | needs_review 时必填 | 缺什么材料才能确认 |

严重度判据（脚本会校验一致性）：`affects_main_conclusion=true` → high；否则 `fixable=false` 或 `affects_reproducibility=true` → medium；否则 → low。严重度不得一律为 medium。

第 5 步：逐个检查要点给出判定
对照第 1 步列出的 R1…Rn，写 /app/work/checks.jsonl，一行一条：`{"facet":"R1","verdict":"pass|finding|needs_review|unchecked","finding_ids":["F3"],"note":"核查了哪些段落/图表，依据是什么"}`。每个 R 都要有且只有一条记录；pass 也必须写依据。
另外为六类检查项各写一条判定记录到同一个 checks.jsonl：facet 直接填类别键（fact_check / citation_support / method_design / statistical_reporting / argument_chain / academic_norm），verdict 同上，note 写核查了哪些段落。查过且无问题记 pass；确实无法核查（如无引用文献全文）记 needs_review 并说明，不要补造结论。

第 6 步：校验记录并修正
```bash
python $A validate --input /input --work /app/work --output /app/output --stage final
```
ERROR 逐条修正对应记录文件后重跑，直到输出 `OK`（最多 3 轮）。常见错误：quote 不是逐字原句（脚本会给出最接近的原句，照抄）；para 填错；severity 与判据不一致；revision 含"待补充"等占位词。

第 7 步：组装并终检
```bash
python $A assemble --input /input --work /app/work --output /app/output && python $A verify --input /input --work /app/work --output /app/output
```
VERIFY 出现 ERROR 时按提示修正记录并重跑第 6、7 步（最多 2 轮）。终检通过后停止：/app/output/result.json（含全部契约字段与 audit 明细）、report.md、output-check.json 即为交付物。不要手工改写 result.json。

## 判定规则

1. 先分清说话人再下判断：转述他人（"X 等发现…"）、假设情形（"可能""如果""我们假设"）、明确标注的对照组或限定条件，不是作者自相矛盾，不得报为缺陷。
2. 结论强度不得超过证据强度：横断面/相关设计写因果、未做校正写"独立影响"、样本有限却推广到总体，都属 evidence_support 或 argument_chain 问题；定位到用了过强措辞的那一句，related_location 指向设计或样本描述句。
3. 引用支持只看稿内：被引文献全文不在材料内时，只能标 needs_review 并写明缺什么，不得编造文献内容。
4. 章节衔接四对照：引言承诺 ↔ 结果交付；方法口径 ↔ 结果口径；摘要数字与方向 ↔ 结论；图表标题与数值 ↔ 正文描述。数字候选（packet B6）只是线索，必须回到原句核对后才能写 finding。
5. 位置精确到句：location.quote 必须是稿件逐字原句，段落号正确；跨章节问题两处位置都给。
6. 修改建议必须可执行：给出改后句子或具体补充内容，不写"建议加强论证"。
7. 诚实覆盖：长文按块处理，未处理的段落由脚本记入 coverage.unprocessed，不得声称全文已审；解析失败、章节缺失、引用无法获取分别说明。

## 六类检查清单

| 类别 | 核查什么 | 常见问题 |
|---|---|---|
| 事实核验 fact_check | 稿内可核对的事实：定义、数值方向、样本描述前后是否一致 | 摘要与正文的数值或方向相反 |
| 引用支持 citation_support | 所引文献是否支撑所引句子（仅限稿内可判断者） | 文献条目与论断主题不符；其余标 needs_review |
| 方法设计 method_design | 设计能否回答研究问题；对照、样本、测量是否交代 | 研究问题是因果，设计却是相关 |
| 统计报告 statistical_reporting | 显著性、样本量、检验方法、区间是否报告并与结论一致 | 写"显著"但无检验；多组比较未校正 |
| 论证链 argument_chain | 前提到结论的推理：跳跃、隐含假设、替代解释未排除、相关冒充因果 | 讨论把相关写成因果 |
| 学术规范 academic_norm | 图表是否被正文引用、术语是否前后一致、局限性是否交代 | 列出文献却从未被引用 |

另有两类逻辑问题必须覆盖：证据支撑 evidence_support（结论超出数据）与章节衔接 cross_section（承诺未交付、口径不一致）。

## 异常处理

| 情况 | 处置 |
|---|---|
| case.json 缺失或不可解析 | 用题面默认三块字段；uncertainty 记录 contract_defaulted |
| PDF 无文本层/扫描版 | 用平台 OCR 工具，`extract --text-file` 重抽取；OCR 不可用则标 blocked/partial |
| 篇幅超长 | 按块处理，保证摘要/引言/结果/讨论/结论全部进入；未处理段落如实列出 |
| 引用文献无法获取 | citation_support 只标 needs_review，写 review_reason |
| 章节缺失（无方法/无讨论） | structure.health 记录；相关要点判 needs_review |
| 记录校验反复失败 | 删除无法逐字核对的记录，宁可少报不虚构 |
| 脚本异常退出 | 保留已落盘的 partial 结果，在 report 中说明到哪一步 |

## 输出前自查

- result.json 含 case_id 与全部契约字段，无 `__PENDING__`。
- 每条问题：逐字原句 + 段落号 + 页码 + 章节 + 类型 + 严重度理由 + 可执行修改。
- 作者主张、转述、假设、对照已区分；无误报对照组或假设情形。
- 六类检查项与全部 R 要点都有判定；pass 有依据，未检查项如实列出。
- 严重度有区分，且与判据一致；needs_review 有 review_reason。
- VERIFY 通过，verify 未改动 result.json。
