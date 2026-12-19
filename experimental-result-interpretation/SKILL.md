---
name: experimental-result-interpretation
description: "Interpret real experimental readings into five checkable conclusions: result trend, anomaly points, ranked possible causes, executable verification steps and follow-up experiment suggestions. Use for 实验结果判读, 结果解释, 异常分析, 异常归因, 趋势判读, 拐点, 平台期, 批次效应, 通道异常, 原因候选排序, 复核清单, 补做实验, curve/table/spectrum/batch data interpretation. Read the actual case files and data; never assume content from a domain label. Not for writing experimental plans, literature reviews, paper drafting, or replacing safety/ethics review."
---

# 实验结果判读与异常归因 Skill

把真实读数、曲线、图谱与日志，变成五段可被第二个人复算的结论：趋势、异常点、可能原因、复核步骤、后续实验建议。

## 1. 定位与核心价值

只做可检查的三件事：每条结论回指真实文件/工作表/列/行/阈值来源；异常绑定到样本、批次、通道等真实维度；原因按证据强度排序并附支持、排除与相关不等于因果的风险。示例只演示结构，规则本身与领域无关。

## 2. 输入输出与预算

| 项 | 约定 |
|-|-|
| 输入 | `/input/case.json`、`/input/task.md` 及题目提供的全部原始材料 |
| 中间产物 | `/app/work/analysis.json`、`/app/work/audit.json`、`/app/work/refinement.json` |
| 最终产物 | `/app/output/result.json`（保留原始契约全部字段与 case_id）、validation.json、output-check.json |
| 预算 | 64 次请求 / 900 秒 / 单响应 16384 tokens；≤50 个 UTF-8 文本文件、单文件 500KB、总计 2MB、无符号链接 |

## 3. 硬性执行顺序

命令全部为绝对路径；脚本只用 Python 标准库。唯一必读参考见 `references/execution-contract.md`。

```bash
python3 /skills/weekly-skill/scripts/interp_bootstrap.py \
  --case /input/case.json --input-dir /input \
  --work /app/work --output /app/output
```

步骤 1 实际读取每个数据文件，计算稳健基线、双阈值异常、行级定位、分组偏移与配对比较，先落盘合法 partial 结果；即使后续失败也不会零产物。

步骤 2：你亲自打开真实材料，按页码、章节、表名、图号、Sheet 名定位证据，只补语义，不新增脚本未给出的数值、来源或对照。

```bash
python3 /skills/weekly-skill/scripts/interp_audit.py refine \
  --case /input/case.json --work /app/work --output /app/output
python3 /skills/weekly-skill/scripts/interp_audit.py verify-output \
  --case /input/case.json --output /app/output
```

步骤 3：把不超过 2KB 的严格 JSON 补丁写到 `/app/work/refinement.json`，字段白名单见 `templates/refinement-patch.json`。补丁只含带 id 的语义字段：`claim`、`interpretation`、`correlation_not_causation`、`refuting_evidence`、`verification` 的 `expected`、`followup`、`six_elements` 待确认槽位与 `status_request`。补丁非法或缺失时 `refine` 保留步骤 1 的合法 partial，写 patch-error.json 并以退出码 2 退出；最多重试一次。步骤 4 由脚本合并、重算哈希、审计并校验输出。

## 4. 五段判读契约

| 段 | 必填槽位（证据卡落在每条结论上） |
|-|-|
| trend | claim、interval、baseline、fit、locator、evidence（derivation + threshold + basis） |
| anomaly_points | object、degree、locator（精确到行）、evidence（derivation + threshold + basis） |
| possible_causes | label、evidence_strength、support_evidence、refuting_evidence、correlation_not_causation、evidence.caveat |
| verification_steps | checks[]{action, target_file, sheet, column, rows, expected, executable}、evidence |
| followup_experiments | change、addresses（指向原因 id）、expected、evidence |

契约主字段 result 与五段同源，另含 5 句带 locator 指针的中文摘要。字段字典见 `references/output-contract.md`。

## 5. 状态语义

```
status=complete：仅当①五段全部非空；②每条数值结论的 `locator` 指向真实存在的文件与行；③`derivation` 与 `threshold.source` 齐全；④原因候选均带 `caveat` 且强度有序；⑤`refinement.json` 中所有 `pending_source_read` 槽位已由真实材料补足；⑥审计 `issues=0` 且 `output-check.json.ok=true`。
status=partial：确定性初稿默认值；或上述任一条件未满足。必须写清限制与未决项。
status=blocked：输入目录下没有任何可解析的真实数据文件，也无替代数据源。
模型只能在补丁中**请求** `complete`；最终状态由脚本闸门决定。
```

## 6. 红线

不写死真实案例名；不补造读数、重复数、对照或平台分数；不为通过审计伪造 locator；不把相关写成已证实机理；不提交凭证、白板或二进制文件；不自评相对任何基线的增益。

## 7. 按需参考

`references/execution-contract.md` 必读；`references/interpretation-rules.md`、`references/evidence-and-safety.md`、`references/output-contract.md`、`references/validation-rules.md`、`references/data-formats.md` 按需展开。模板与最小接口示例在 `templates/` 与 `examples/`，示例均非官方案例答案。
