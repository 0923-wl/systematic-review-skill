---
name: research-topic-novelty-assessment
description: "Assess a research proposal against a real literature corpus through four linked deliverables: testable problem definition, prior-work comparison matrix, novelty classification and coverage check, and conditional feasibility judgement. Bind every claim to verbatim source quotes with exact file/page/line/sheet/row locators, register conflicting evidence and trade-offs, and never turn 'not found in this corpus' into 'no prior work'. Use for 科研选题评估, 创新性评估, 文献综述与证据边界, 研究空白判定, 立项评估, 选题可行性判断, novelty assessment, literature evidence review, research gap analysis. Not for doing the experiments, writing the full proposal, or claiming global novelty over an unsearched literature."
---

# 科研选题与创新性评估 Skill v1.0

把一份模糊的研究设想与一批真实文献材料，变成**四项相互一致、可逐条复核的评估结论**：
**可检验问题定义 → 已有工作比较 → 创新点识别与覆盖判定 → 条件化可行性判断**。

分工原则：**机器算事实，Agent 做判断**。确定性脚本只读真实文件，产出逐字摘录、精确行/页定位、词项覆盖、比较矩阵骨架与冲突句登记，并**先落盘一份五类内容齐全、诚实标为 `partial` 的骨架**；Agent 亲自读真实材料后，裁决近邻工作、创新覆盖、冲突取舍与带条件的可行性结论。

## 五个必避陷阱（题面明示的典型失分）

| # | 禁止（反面） | 必须（正面） |
|-|-|-|
| 1 | 检索不到就写「尚无人研究 / 首次提出」 | 明确限定「在本提供的语料与检索范围内未发现覆盖」，并写清检索式、纳排规则与语料规模 |
| 2 | 把旧方案、基线变体当成方法创新 | 按任务/方法/数据/评价/结论逐维对齐近邻工作，判定每条创新声明是否已被已有工作覆盖 |
| 3 | 把应用场景迁移说成理论或方法创新 | 严格区分 `method` / `data` / `application_transfer` / `conclusion_revision` 四类 |
| 4 | 可行性只给一句「技术路线可行」 | 核查数据、算力、实验条件、时间窗口、人员能力五类前提；每条有来源或明确标为假设，输出条件与失败风险 |
| 5 | 只报告支持性证据，忽略相反结论 | 登记结论相反或存在局限的文献并说明取舍，每条判断回指具体文献位置 |

## 输入、预算与交付

- 输入：`/input/case.json`、`/input/task.md`，以及题目提供的 PDF、Markdown/TXT、CSV/TSV、XLSX/XLSM、BibTeX/RIS、JSON/JSONL、XML 等真实材料。
- 工作区：`/app/work/`（`facts.json`、`analysis.json`）；最终产物：`/app/output/`（`result.json`、`evidence.json`、`validation.json`、`output-check.json`）。
- `result.json` 必须保留 `case.json` 中 `output_contract` 的全部字段与 `case_id`；主字段 `result` 与 `five_deliverables`、`interpretation` 同源，**不得留空 `{}`**。
- 预算：64 次模型请求、900 秒、16384 tokens/响应。资源上限：50 个 UTF-8 文本文件、单文件 500KB、总计 2MB、无符号链接。
- 只用 Python 标准库（PDF/XLSX 纯标准库解析，若环境已装 `pypdf`/`fitz` 会自动优先）；不写凭证或 API Key；不预置案例答案、白板或虚构分数。

## 三步硬流程（命令用绝对路径）

脚本随 Skill 安装在 `/skills/weekly-skill/scripts/`。

### 第 1 步：事实层先落盘（防失败零产物）

```bash
python3 /skills/weekly-skill/scripts/topic_facts.py \
  --case /input/case.json --input-dir /input \
  --work /app/work --output /app/output
```

产出 `/app/work/facts.json` 与保底 `/app/output/result.json`：

- `sources` / `evidence`：逐字摘录 + `file/page/sheet/row/line/field/section` 定位；
- `comparison_matrix`：按来源 × 任务/方法/数据/评价/结论/局限的比较矩阵，缺维度写 `not_stated_in_materials`；
- `overlaps`：提案与来源的词项重叠与近邻工作（仅作 E2 线索，不是新颖性结论）；
- `conflicting_evidence` / `supporting_evidence`：从真实句子中检出的相反/局限与支持性证据，均带原文定位；
- `four deliverables` 与 `six contents` 的诚实 `partial` 骨架：问题五要素、检索覆盖、创新四分类、可行性五前提与失败风险；
- `capability_trace`：真实运行计数（来源数、记录数、证据定位数、冲突数），不是自述分数。

运行完立即核对 `facts.json.input_summary.unparsed_materials`——那里列出事实层未解析、必须由你亲自读取的材料。

### 第 2 步：亲自读真实材料，完成科学裁决

按材料形态执行：

| 材料形态 | 必做动作 |
|-|-|
| PDF 论文 / 全文 | 方法、数据、评价、局限与结论逐节按页码/表号定位；不要依据文件名或领域标签猜内容 |
| 多 Sheet 工作簿 / CSV | 逐 Sheet/行核对指标、样本量与结论，记 Sheet 名、列与行号 |
| BibTeX / RIS / JSON 元数据 | 核对年份、作者、DOI、摘要原文；不得把摘要缺失当成未发表 |
| 文本 / Markdown | 按行号与章节回链逐字引文；区分原文事实与自己的转述 |

必须完成的四项裁决（对应评分表 40 分实际效果）：

1. **问题定义**：把设想拆成研究对象、关键变量、比较基线、预期结论、可证伪条件，写清可检验问题陈述并回指材料。
2. **已有工作比较**：逐条核对纳排理由与可比性，确认真正相近的工作；对不能直接比较的写明原因（任务/数据/指标不同、仅摘要、时间窗不同）。
3. **创新点识别**：逐条给创新声明标注 `method` / `data` / `application_transfer` / `conclusion_revision`，对照近邻工作判定覆盖情况，给出支持与尚未排除的证据；范围限定在本次语料。
4. **可行性判断**：数据、算力、实验条件、时间窗口、人员能力逐前提判定「有来源」或「明确假设」，输出带条件结论与失败风险，禁止空泛口号。

证据分级：`E1_source_fact`（可逐字回指）、`E2_computed_from_E1`（脚本计算）、`E3_agent_judgement`（读材料后的裁决假设）、`E4_unconfirmed`。**对每个冲突证据写明取舍理由**；找不到材料支持就降级并写入 `uncertainty`，不得补造文献、实验数据或分数。

### 第 3 步：写回并审计

只修改 `/app/output/result.json`（同步 `result`、`five_deliverables`、`interpretation` 三处同源字段）与 `/app/work/analysis.json`，然后运行：

```bash
python3 /skills/weekly-skill/scripts/topic_validate.py audit \
  --case /input/case.json --result /app/output/result.json \
  --work /app/work --output /app/output

python3 /skills/weekly-skill/scripts/topic_validate.py verify-output \
  --case /input/case.json --output /app/output
```

按 `validation.json` 的 `issues` 做最多 3 轮最小修订，逐条记录 `changes[]`（`from`、`to`、`reason`、`evidence`、`impact_on_scope`）。`output-check.json.ok=true` 才算完成。若预算紧张或材料不足，保持 `partial` 并在 `uncertainty` 写清限制；`complete` 仅在四项交付均由真实材料证据支撑、冲突已裁决且零 issue 时允许。

## 五个突破方向与输出字段映射

| 突破方向 | 主字段 | 完成标准 |
|-|-|-|
| 1 研究问题定义 | `result.problem_definition` / `six_contents.problem_decomposition` | 五要素齐全、可证伪、回指材料 |
| 2 已有工作比较 | `result.prior_work_comparison` / `evidence_matrix` | 比较矩阵、近邻工作、不可比原因、纳排理由 |
| 3 创新点识别 | `result.novelty_assessment.claims` | 四分类、覆盖判定、支持与未排除证据、范围限定 |
| 4 可行性判断 | `result.feasibility_assessment` | 五前提、来源或假设、条件与失败风险 |
| 5 证据回链与冲突证据 | `evidence` / `conflicting_evidence` / `six_contents.conflicting_evidence` | 逐条 locator、相反文献登记与取舍 |

六类内容完整性（`six_contents`）：`problem_decomposition`、`search_coverage`、`evidence_linking`、`conflicting_evidence`、`synthesized_conclusion`、`research_gaps`。

详细规则见 `references/rubric-mapping.md`、`references/evidence-and-conflict.md`、`references/novelty-and-feasibility.md`、`references/data-formats.md`。模板见 `templates/`，最小调用示例见 `examples/`（示例均标为示意，非正式案例答案）。
