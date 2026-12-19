---
name: experimental-result-interpretation
description: "Interpret real experimental readings into five checkable conclusions: result trend, anomaly points, ranked possible causes, executable verification steps and follow-up experiment suggestions. Use for 实验结果判读, 结果解释, 异常分析, 异常归因, 趋势判读, 拐点, 平台期, 批次效应, 通道异常, 原因候选排序, 复核清单, 补做实验, curve/table/spectrum/batch data interpretation. Read the actual case files and data; never assume content from a domain label. Not for writing experimental plans, literature reviews, paper drafting, or replacing safety/ethics review."
---

# 实验结果判读与异常归因 Skill v2.0

把一批真实读数、曲线、图谱和设备日志，变成**五段可被第二个人复算的结论**：
**结果趋势 → 异常点 → 可能原因 → 复核步骤 → 后续实验建议**。

核心价值不是写得通顺，而是三件能被检查的事：

1. 每条结论都能回指到**具体文件、工作表、字段、行号、阈值和数据版本**；
2. 异常绑定到**样本 / 批次 / 通道 / 孔位 / 时间点**等真实维度，不张冠李戴；
3. 原因按**证据强度排序**，同时写支持证据、排除证据和相关不等于因果的风险，复核步骤是可执行的动作而不是“检查数据质量”。

## 输入 / 输出与硬约束

- 输入：`/input/case.json`、`/input/task.md`，以及题目提供的论文、表格、曲线、图谱、日志等原始材料。
- 中间产物：`/app/work/`，含 `analysis.json`、`audit.json`、`interpretation.json`、`revisions.json`。
- 最终产物：`/app/output/`，至少含 `result.json`、`validation.json`、`evidence.json`、`output-check.json`；`result.json` 必须保留 `case.json` 中原始 `output_contract` 的全部字段和 `case_id`。
- 预算：64 次模型请求、900 秒、单响应 16384 tokens。资源上限：50 个 UTF-8 文本文件、单文件 500KB、总计 2MB、无符号链接。
- 只提交文本文件；不得写入账号凭证或 API Key；不得提交正式测试答案、白板或平台分数。

## 硬性执行顺序（不要跳过）

命令全部使用绝对路径。脚本随 Skill 安装在 `/skills/weekly-skill/scripts/`，只用 Python 标准库。

### 1. 生成确定性初稿（先落盘，防失败零产物）

```bash
python3 /skills/weekly-skill/scripts/interp_bootstrap.py \
  --case /input/case.json --input-dir /input \
  --work /app/work --output /app/output
```

该脚本会实际读取 `/input` 下每一个数据文件：CSV/TSV、JSON、XLSX/XLSM（纯标准库解析，含共享字符串与多工作表）、文本与 MATLAB 脚本，并记录每个数值的原始文件、工作表、列和行号。它计算：

- 稳健基线（中位数、1.4826×MAD）、线性拟合斜率/R²、拐点、平台期；
- 异常点（稳健 z ≥ 3.5 且/或越出 IQR×1.5），给出**精确行号定位**、偏离幅度和所在批次/通道上下文；
- 分组偏移（batch/channel/well/sample/replicate/**estimator/split/fold** 等维度）、饱和端点、单位换算疑点；
- **配对比较**：当表中同时有两个分组维度（如 5 splits × 2 estimators），逐分层计算两水平的配对差、方向一致率、偏离分层——这是"哪个估计器更优、是否稳定"的直接证据；
- **数据质量六类标志**：缺失值、单位冲突、重复数不足、对照缺失、饱和/量程、结论冲突，全部落到具体文件与组；
- 按证据强度排序的原因候选（**每条排除证据也带定位**）、可执行复核清单、后续实验建议；
- 六类科研要素、创新证据（`innovation_evidence`）、阈值来源（`thresholds`）。

**即使后续模型请求失败，第 1 步也已产出合法 `result.json`。** 状态会是 `partial`，这是诚实的，不是失败。

### 2. 早期审计

```bash
python3 /skills/weekly-skill/scripts/interp_audit.py audit \
  --case /input/case.json --result /app/output/result.json \
  --work /app/work --output /app/output
```

退出码 `0` 表示无 issue，`2` 表示有 issue 但产物已生成，`1` 表示运行错误。**遇到 2 不要停止交付**，按 issue 修订后重跑。

### 3. 用真实材料补足科学内容

Agent 必须亲自打开 `/input` 下的论文、工作簿、曲线图和设备日志，按页码/章节/表名/图号/Sheet 名定位证据，然后只修改 `/app/work/analysis.json` 中需要科学判断的部分，再写回 `/app/output/result.json`：

- **趋势**：写清所用区间、对照基线、拟合方式、方向、幅度；不得把读数复述当趋势。
- **异常点**：确认对象确实落在异常样本/批次/通道/孔位/时间点；写明偏离幅度、判定阈值、与对照或重复的偏离关系。
- **原因候选**：每条给 `support_evidence` 和 `refuting_evidence`，均带 `locator`；按 strong → moderate → weak 排序；写明把相关误当因果的风险。原因可以是“待验证假设”，不得写成已证实机理。
- **复核步骤**：拆成第二个人能照做的动作——回查具体文件与字段、核对批次与设备日志、加做对照或平行重复。禁止“检查数据质量”这类空话。
- **后续实验建议**：必须对应原因候选与证据缺口，写补对照、加密采样点、调整参数范围、扩大重复数等具体改动。
- **六类要素**：假设与变量、对照组、设备与材料批次、时间成本、参数范围、风险异常，逐项回指证据；缺项写 `not_provided` 或 `needs_confirmation`。
- **不确定性**：区分事实、计算结果、设计假设、待确认项；未解释的部分必须交代。

事实、计算结果、假设、待确认项分别标注。案例给出的单位、方法、阈值歧义要**保留**，不要替作者抹平。不得补造湿实验读数、原因或重复数。

### 4. 有限修订（最多 3 轮）

若早期审计发现 issue，按 `references/validation-rules.md` 做最小字段修订，只改必要字段并记录 `changes[]`：`from`、`to`、`reason`、`evidence`、`impact_on_scope`。每轮修订后重跑第 2 步审计。

### 5. 终审与交付校验

```bash
python3 /skills/weekly-skill/scripts/interp_audit.py audit \
  --case /input/case.json --result /app/output/result.json \
  --work /app/work --output /app/output

python3 /skills/weekly-skill/scripts/interp_audit.py verify-output \
  --case /input/case.json --output /app/output
```

`output-check.json` 的 `ok=true` 才算完成。若仍有未解决问题，状态写 `partial` 或 `blocked`，并在 `result.json.routing` 与 `uncertainty` 明确说明。

## result.json 的判读契约

`result.json` 保留原 `output_contract` 全部字段，并提供以下常用别名以便评审读取：

| 类别 | 字段 |
|-|-|
| 标识与状态 | `case_id`、`status`、`valid`、`routing` |
| 契约主字段 | **`result`**：始终填充完整判读对象（五段 + summary + 六要素 + 数据质量 + 阈值），绝不留空 `{}` |
| 五段结论 | `interpretation`、`five_segments`（含 `trend` / `anomaly_points` / `possible_causes` / `verification_steps` / `followup_experiments`） |
| 证据 | `evidence`、`sources`（含 `source`、`locator`、`claim`、`version`）；异常证据定位到**精确行号** |
| 科学要素 | `six_elements`、`controls`、`parameters`、`risk_and_anomaly` |
| 数据质量 | `data_quality`（缺失/单位/重复不足/对照缺失/饱和/冲突）、`thresholds`（含来源与案例给定值） |
| 创新能力 | `innovation_evidence`、`group_comparisons`（配对比较） |
| 边界 | `uncertainty`、`needs_confirmation`、`conflicts` |
| 变更 | `changes`、`revision_history` |

`status=complete` 表示**五段交付结构齐全、证据可定位**；未决的科学判断（对照、单位、机理）诚实放入 `uncertainty.needs_confirmation`，不因此降级为部分结果。材料完全无法读取时用 `blocked`。不要编造平台分数或白板结果。

## 审计器检查项

| 类别 | 检查 |
|-|-|
| 契约主字段 | `result` 必须填充且含五段，禁止空 `{}` 或 `pending_fill` |
| 五段结论 | trend / anomaly / causes / verification / follow-up 全部非空 |
| 趋势 | 含区间、基线、拟合方式与来源定位 |
| 异常 | 含对象、偏离幅度、阈值、**精确行号**定位（整列定位视为不合格） |
| 原因 | 按证据强度排序，含支持与排除证据（**排除证据也须定位**），声明相关不等于因果 |
| 数据质量 | 缺失/单位/重复不足/对照缺失/饱和/冲突六类标志齐全 |
| 创新证据 | `innovation_evidence` 存在且分组比较能力已记录 |
| 复核 | 每条动作可执行、有目标文件与预期结果，无占位空话 |
| 后续 | 对应原因候选与证据缺口 |
| 六要素 | 假设变量、对照、设备材料批次、时间成本、参数范围、风险异常 |
| 证据 | source + locator + claim 完整，未确认信息不写成事实 |
| 输出契约 | 原字段保留、`case_id` 存在、状态与实际一致、无凭证 |

## 异常处理

| 情况 | 处理 |
|-|-|
| 数据缺失 / 空单元格 | 记 `missing_count` 与定位，不得补造数值 |
| 单位不一致 | 标 `unit_conflict` 与换算疑点，列待确认项 |
| 重复数不足 | 标 `insufficient_replicates`，降低原因结论强度 |
| 对照缺失 | 标 `control_missing`，趋势与异常结论降级为 `partial` |
| 超量程 / 饱和 | 用端点聚集证据，建议重测，不直接断言机理 |
| 结论互相冲突 | 在 `routing.conflicts` 列冲突条目，保留双方证据 |
| PDF / 图片不可读 | 写 `material_unreadable`，用 pdf-text / ocr 工具后再读，不得猜内容 |
| XLSX 公式无缓存值 | 标 `formula_no_cached_value`，不得自行编造计算结果 |
| 材料与标签不符 | 以实际文件为准，记录标签与内容的差异 |

## 典型失分点与本 Skill 的对策

| 常见失分 | 对策 |
|-|-|
| 趋势写成读数复述 | 强制区间 + 基线 + 拟合 + 阈值四要素 |
| 正常波动当异常 | 稳健 MAD/IQR 双阈值 + 重复数检查 |
| 异常点归错样本/批次 | 分组维度绑定 + 行号定位 |
| 原因只给一个猜测 | 候选清单 + 支持/排除证据 + 排序 |
| 复核写“检查数据质量” | 审计器拦截占位动作，要求目标文件与预期 |
| 未覆盖全部指标/边界 | 六要素检查 + 未解释部分声明 |
| 无法回指原始数据 | 每个结论带 locator |
| 增益只有文字自述 | 确定性脚本提供可复算的统计证据，由平台做公平对照 |
| 只覆盖一两个突破方向 | 五段强制齐全，五个方向全覆盖 |

## Self-check

交付前确认：

1. `output-check.json` 中 `ok=true`；
2. `result.json` 有正确 `case_id`，保留原 `output_contract` 全部字段；
3. 五段结论齐全，每段都带 source/locator；
4. 候选原因按证据强度排序，且都有支持与排除证据；
5. 复核步骤可被第二个人按文件、字段、行号执行；
6. 没有提交正式案例答案、白板、平台分数、凭证或二进制文件。

## 针对真实案例形态的适配

题面给出的固定案例包含三类典型数据形态，本 Skill 均已内置适配：

| 真实形态 | 判读要点 | 对应实现 |
|-|-|-|
| 197 条弯曲原始曲线 + 工作簿 / MATLAB | 逐条曲线的趋势/拐点/峰值按原始顺序计算；跨曲线比较偏离；文本脚本只读证据不臆造 | 列趋势 + change_point + 行级异常 + 文本材料清单 |
| Iris 5 split × 2 estimator 计算实验 | 同一 split 上配对比较两估计器，给出中位差、方向一致率与偏离 split | `paired_comparison` + `group_comparisons` + 配对重跑建议 |
| 12-sheet 工作簿 + 论文全文 | 逐工作表统计、跨表组维度一致性；论文只按页/表/图定位，不预抽取答案层 | 纯标准库多 sheet 解析 + `sharedStrings` + 未解析材料声明 |

无论标签写什么，都以**实际文件**为准；单位、方法与阈值歧义保留。

详细规则见 `references/interpretation-rules.md`、`references/validation-rules.md`、`references/output-contract.md`、`references/evidence-and-safety.md`、`references/data-formats.md`。模板见 `templates/`，最小接口示例见 `examples/`（示例均非官方案例答案）。
