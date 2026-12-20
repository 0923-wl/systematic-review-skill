# 证据卡、字段字典与输出对齐

本文件说明五段字段、证据卡、status 语义、locator 写法与 output_contract 动态对齐。示例均为结构演示，领域无关且非答案。

## 五段字段字典

trend 每条：claim（判断句）、interval（start_row/end_row）、baseline（value/method/kind，kind 取 experiment_control 或 statistical）、fit（method/slope/r2/total_change）、noise_estimate（method/value/source）、threshold（value/source）、locator、derivation、caveat（可选）。数值结论必备 locator、threshold.source、derivation。

anomaly_points 每条：object（file/sheet/column/row 及 batch、channel、well、sample、time 等维度归属）、degree（robust_z/relative_deviation）、threshold（value/source）、relation_to_control、locator、derivation、caveat。caveat 必须写明统计偏离不等于实验异常。

possible_causes 每条：id、label、evidence_strength（strong/moderate/weak）、support_evidence（元素含 claim、locator、value）、refuting_evidence（元素含 claim 与带 locator 的已查证据，或未查标 status=not_yet_excluded）、confounders、correlation_not_causation、discriminating_experiment、testability、status（candidate_needs_verification）、caveat。caveat 必备。

verification_steps 每条：id、priority、checks 数组。每个 check 含 action、target_file、sheet、column、rows、expected、executable、confirm_criteria、refute_criteria。禁止占位话术。

followup_experiments 每条：id、change、addresses（指向 cause id 或不确定性缺口）、expected、priority。addresses 不得为空。

## 顶层结构

```
case_id       来自 case.json，必须一致
status        complete / partial / blocked，由模型据实判定
valid         布尔值，模型判定
result        五段判读正文（权威位置）
five_segments 五段别名，与 result 内容一致，兼容按样例读取的评审
six_elements  六要素对象
evidence      顶层证据汇总：source / locator / claim / kind / version
uncertainty   unresolved / assumptions / needs_confirmation / conflicts / limitations
routing       status / reason / output_contract_fields
change_record step / writer / version / summary 数组
```

## output_contract 动态对齐（双保险）

脚本写骨架时不硬编码样例字段，而是逐字段读取 case.json 的 output_contract.fields 占位。模型在步骤③覆盖写整份文件时，做两件事：

1. 五段正文放 result 键；
2. 同一对象复制为 five_segments 键。

这样按契约读 result 与按样例读 five_segments 的评审都能命中。终检逐字段核对契约字段在顶层存在。两处内容不一致时终检给出警告，由你修订。

## status 语义

- complete：五段各至少一条，且每条适用证据要素齐全，六要素与不确定性齐全。
- partial：有可用结论但存在明确缺口；缺口写入 uncertainty 对应栏，并在相关段落写明不可判定与缺什么。
- blocked：材料无法支撑判读（例如无可解析数值表、关键 PDF 未提取）；写明阻塞原因与已尝试路径。禁止编造缺失数据。

最小骨架的 status 恒为 partial；终检只读校验，绝不回退模型 status。

## locator 约定

表格场景：file 为输入材料绝对路径，sheet 为表名（CSV/TSV 用 table，JSON 用 json），column 为表头名，row 为物理行号（表头为第 1 行，第一条数据为第 2 行）。事实台账的 location.row_span 与 anomaly_candidates 的 location.row 遵循同一约定。论文场景：locator 写页码、章节、表名或图号，并附文件路径。代码场景：写文件路径与行号。

## 六要素与不确定性

六要素：假设与变量、对照组、设备材料批次、时间成本、参数范围、风险异常。缺项写 not_provided 或 needs_confirmation。

不确定性四栏加 limitations：unresolved 放未解释部分，assumptions 放采用但材料未明示的假设，needs_confirmation 放需专家确认项，conflicts 放互相冲突的证据，limitations 放能力边界。六类降级情形（数据缺失、单位不一致、重复不足、对照缺失、超量程饱和、结论冲突）按栏归类，不空着。

## 证据卡好卡与坏卡

好卡：claim 写明判断；locator 精确到文件与行；threshold.source 写明案例给定或默认规则；derivation 给出输入行、规则、结果；caveat 写混杂与判别性实验。

坏卡：claim 只有方向词；locator 写成"数据文件"；threshold.source 空；derivation 写"按统计方法"；caveat 空或只写"相关不等于因果"却没有判别性实验。

示例仅为演示，规则本身领域无关。
