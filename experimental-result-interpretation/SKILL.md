---
name: experimental-result-interpretation
description: "Interpret real experimental readings into five checkable conclusions: result trend, anomaly points, ranked possible causes, executable verification steps and follow-up experiment suggestions. Use for 实验结果判读, 结果解释, 异常分析, 异常归因, 趋势判读, 拐点, 平台期, 批次效应, 通道异常, 原因候选排序, 复核清单, 补做实验, curve/table/spectrum/batch data interpretation. Read the actual case files and data; never assume content from a domain label. Not for writing experimental plans, literature reviews, paper drafting, or replacing safety/ethics review."
---

# 实验结果判读与异常归因 Skill v4.0

把真实读数、曲线、图谱、工作簿与设备日志，解释成**五段可被第二个人复算的结论**：
**结果趋势 → 异常点 → 可能原因 → 复核步骤 → 后续实验建议**。

本 Skill 的分工原则：**机器算事实，人（Agent）做判断**。
确定性脚本先把原始单元格变成可复算的 E1/E2 事实，并落盘一份**五段齐全、诚实标为 weak 的初稿骨架**（`status=partial`）；Agent 亲自读真实材料后，把统计引出的待检假设升级为有材料证据的原因结论，或依据反证排除。不得把统计脚本生成的 `testable_leads` 当成已证实机理。

## 输入、预算与交付

- 输入：`/input/case.json`、`/input/task.md` 及题目提供的全部材料（表格、曲线、PDF 论文、MATLAB/脚本、日志）。
- 工作区：`/app/work/`（放 `facts.json` 与判读草稿）；最终产物：`/app/output/`（`result.json`、`validation.json`、`evidence.json`、`output-check.json`）。
- `result.json` 必须保留 `case.json` 中 `output_contract` 的全部字段与 `case_id`；契约主字段 `result` 与 `five_segments` 同源，**不得留空 `{}`**。
- 预算：64 次模型请求、900 秒、16384 tokens/响应。Skill 资源：最多 50 个 UTF-8 文本文件、单文件 500KB、总计 2MB，无符号链接。
- 只用 Python 标准库；不得写入账号凭证或 API Key；不得提交正式案例答案、白板或平台分数。

## 三步硬流程（命令用绝对路径）

脚本随 Skill 安装在 `/skills/weekly-skill/scripts/`。

### 第 1 步：先落盘数据事实（防失败零产物）

```bash
python3 /skills/weekly-skill/scripts/interp_facts.py \
  --case /input/case.json --input-dir /input \
  --work /app/work --output /app/output
```

脚本只读真实文件，产出 `/app/work/facts.json` 与保底 `/app/output/result.json`：

- `trend_facts`：每列的样本数、中位数、MAD、线性斜率/R²、拐点、平台期、区间与行列定位；
- `anomaly_facts`：稳健双阈值（1.4826×MAD 的 z ≥ 3.5 且/或 IQR×1.5）命中的**精确行号**、偏离幅度与所在 batch/channel/well/sample 上下文；
- `group_shifts`：按分组维度的中位数偏移；`paired_comparisons`：两分组维度逐层配对差、方向一致率与偏离层；
- `data_quality`：缺失、单位冲突、重复不足、对照缺失、端点饱和、冲突六类标志；
- `testable_leads`：由上述事实引出的待检线索，附须补查的材料类型；初稿 `result.json` 已据此形成完整五段骨架，其中原因候选标为 `weak` / `candidate_needs_material_check`，复核与后续实验均针对真实缺口可执行；
- `capability_trace`：本案例实际触发的能力计数与阈值来源（真实运行证据，不是自述分数）。

案例给定阈值优先于默认规则；单位、方法与阈值歧义一律保留。运行完立即核对 `facts.json.input_summary.unparsed_materials`——那里列出脚本未能解析、必须由你亲自读取的材料。

### 第 2 步：亲自读真实材料，形成科学判读

`facts.json` 的 `materials_to_read_by_agent` 指出文本、PDF、图像与其他未解析文件。按材料类型执行：

| 材料形态 | 必做动作 |
|-|-|
| PDF 论文 / 说明书 | 用 pdf-text / pdf-render / ocr 工具读方法、对照、判据、单位与阈值章节，按页码/章节/表号/图号记录出处 |
| 多工作表工作簿 | 逐 Sheet 对齐论文方法，记 Sheet 名、列字母与行号；区分原始读数、汇总与公式缓存 |
| 原始曲线族 / 图像 | 读坐标与实验元数据（样本、批次、通道、重复），按曲线本身判断走势与重复性，不按文件名或领域标签猜测 |
| MATLAB / 分析脚本 | 读参数、阈值、分组定义与排除规则，核对是否与论文一致 |
| 计算实验对照表 | 按“分层 × 方法/估计器”配对比较，报告方向一致率与偏离层，不把相关写成因果 |
| 设备与批次日志 | 核对时间点、仪器、通道、校准与异常记录，用来支持或排除原因线索 |

把 E1（原始出处）、E2（事实层计算）、E3（材料支撑的待验证原因假设）、E4（待确认项）分开标注。**优先处理初稿中的 weak 原因候选：对每个 `testable_leads` 至少找一条支持或排除它的材料证据**，据此把有材料支撑的候选升级到 moderate/strong、补上真实 locator，把被反证排除的候选删除或降级并写明理由；找不到证据就保持 weak 并写入不确定性，不得凭常识补造机理、湿实验读数或重复数。

### 第 3 步：写回五段结论并审计

只修改 `/app/output/result.json`（同步 `result`、`interpretation`、`five_segments` 三处同源字段）与 `/app/work/analysis.json`。哪怕预算紧张、来不及读完全部材料，初稿骨架本身也是合法可交付的 `partial` 结果；任何修订都要保持五段齐全、不引入 `pending` 占位。然后运行：

```bash
python3 /skills/weekly-skill/scripts/interp_validate.py audit \
  --case /input/case.json --result /app/output/result.json \
  --work /app/work --output /app/output

python3 /skills/weekly-skill/scripts/interp_validate.py verify-output \
  --case /input/case.json --output /app/output
```

按 `validation.json` 的 `issues` 做最多 3 轮最小修订，每轮记录 `changes[]`（`from`、`to`、`reason`、`evidence`、`impact_on_scope`）。`output-check.json.ok=true` 才算完成。仍有未解决缺陷时状态写 `partial` 或 `blocked`，并在 `routing` 与 `uncertainty` 写明限制；不要为了好看把 `pending` 占位留在最终产物里。

## 五段结论的完成标准

| 段落 | 必须写清 | 常见失分（禁止） |
|-|-|-|
| `trend` | 区间、对照基线、拟合方式、方向、幅度、阈值、来源定位 | 把读数复述当趋势；无区间与基线 |
| `anomaly_points` | 真实对象（样本/批次/通道/孔位/时间点/行号）、偏离幅度、判定阈值、与对照或重复的偏离关系 | 归错样本或批次；把正常波动当异常 |
| `possible_causes` | 按 strong → moderate → weak 排序；每条带 `support_evidence[]` 与 `refuting_evidence[]`（均含 locator），声明相关不等于因果；写明待验证状态 | 只给一个无排除过程的机理猜测 |
| `verification_steps` | 第二个人能照做的动作：回查具体文件/字段/行、核对批次与设备日志、加做对照或平行重复；每条有 `target` 与可判定的 `expected` | “检查数据质量”一类无法执行的空话 |
| `followup_experiments` | 补对照、加密采样、调整参数范围、扩大重复数等具体改动；`addresses` 指向具体原因候选 id 或证据缺口 | 与原因候选和证据缺口脱节的泛泛建议 |

同时覆盖六类科研要素（假设与变量、对照组、设备与材料批次、时间成本、参数范围、风险异常），每条结论能回指其依据；缺项写 `not_provided` 或 `needs_confirmation`。

## 状态语义

- `complete`：五段均由真实材料证据支撑、审计零 issue、无 `pending` 占位、契约字段齐全。
- `partial`：形成部分结论，必须在 `uncertainty` 与 `routing` 明确列出限制、未解释部分与待确认项。
- `blocked`：无法读取真实数据或核心材料缺失，说明原因，不编造结论。

## 异常处置

| 情况 | 处置 |
|-|-|
| 缺失 / 空单元格 | 记 `missing_count` 与定位，不补造数值 |
| 单位不一致 | 标 `unit_conflict` 与换算疑点，列入待确认，不擅自换算 |
| 重复数不足 | 标 `insufficient_replicates`，降低原因结论强度 |
| 对照缺失 | 标 `control_missing`，按统计基线而非实验对照表述 |
| 超量程 / 饱和 | 用端点聚集与仪器日志佐证，建议重测，不直接断言机理 |
| 结论冲突 | 在 `routing.conflicts` 与 `uncertainty.conflicts` 并列双方证据 |
| PDF / 图像不可读 | 标 `material_unreadable`，换 pdf-text / ocr 后重读，不猜内容 |
| 材料与标签不符 | 以实际文件为准，记录差异 |
| 脚本解析失败 | 事实层记录 `parse_errors` 并继续处理其余文件，不得整轮中断 |

## Self-check（交付前逐项确认）

1. `output-check.json.ok=true`，`validation.json.issues=[]`；
2. `result.json` 有正确 `case_id`，原 `output_contract` 字段齐全，主字段 `result` 非空且与五段同源；
3. 五段齐全且无 `pending` 占位，趋势有区间/基线/阈值，异常落点精确到行与维度；
4. 原因按证据强度排序，每条同时有支持与排除证据及定位，声明相关不等于因果；
5. 复核动作可被第二个人按文件、字段、行号执行；后续实验对应原因与证据缺口；
6. 六类要素齐全，不确定性区分事实、计算、假设与待确认；
7. 未提交正式案例答案、白板、平台分数、凭证或二进制文件。

规则与模板：`references/judging-playbook.md`、`references/evidence-rules.md`、`references/data-formats.md`、`templates/`、`examples/`（示例均标明为示例，非官方案例结果）。
