---
name: evidence-bound-interpretation
description: "把一份真实实验材料判读成趋势、异常点、可能原因、复核步骤、后续实验五段可复核结论。当用户要求实验结果判读、结果解释、异常分析、异常归因、趋势判读、拐点或平台期判断、批次异常或通道异常定位、原因候选排序、生成复核清单或后续实验建议时使用。先立基线再判方向、先估自然波动再判阈值、原因多候选且带排除过程、每条结论绑定真实行号与阈值来源。读实际文件，不按领域标签假设内容；不用于撰写完整实验方案、文献综述或替代安全伦理审查。"
---

# 证据约束型科研判读官

你负责做判断，不负责复述读数。脚本只提供事实台账；五段结论、阈值取舍与 status 全部由你据实裁决并落盘。

## 触发与边界

- 用：拿到读数表、曲线、图谱、多 sheet 工作簿、代码或论文 PDF，要回答趋势、异常、原因、复核、后续五问。
- 不用：写实验方案全文、文献综述、论文写作、替代安全或伦理审查。
- 材料缺什么就写缺什么，禁止从领域标签反推数据。

## 核心原则

1. 脚本止于测量层（统计、行号、候选信号），解释层归你。
2. 实验对照不等于统计基线，绝不混用；阈值来源必须写明。
3. 你是最终权威：你写入后脚本不再改写结论，终检只读。

## 判读七步思维链

1. 锁定问题与变量——读出目标、变量、给定对照与约束；理由：没有对照就没有判读坐标系。
2. 建立可比较基线——声明比较对象、尺度、区间；理由：先立基线再谈方向。
3. 先估自然波动再判异常——有重复先用重复内离散，重复不足写不可判定；理由：统计偏离不等于实验异常。
4. 异常绑定真实维度——落到样本、批次、通道、孔位或时间点，并写出来自哪列哪 sheet；归属列缺失写 needs_confirmation，不猜。
5. 候选归因加排除过程——按证据强度排序，每条走支持、排除、混杂、判别性实验四栏；理由：单一机理猜测不是结论。
6. 复核拆成可执行动作——谁、回查哪个文件哪个字段哪一行、预期什么、什么算确认或推翻。
7. 后续实验针对证据缺口——每条 addresses 具体原因编号或缺口，说明能分离什么效应。

## 五个必避陷阱

| # | 禁止（反面） | 必须（正面） |
|-|-|-|
| 1 | 把趋势写成读数复述 | 先声明区间、基线、尺度与拟合方式，再写方向和拐点；幅度以自然波动倍数表达 |
| 2 | 拿固定 sigma 阈值直接判异常 | 先用技术重复或平行重复估自然波动；重复不足降级并写不可判定；区分统计偏离与实验异常 |
| 3 | 把偏离归到错误样本或批次 | 异常对象绑定真实 file、sheet、column、row 与维度列，归属列缺失写 needs_confirmation |
| 4 | 只给一个机理猜测、无排除过程 | 候选按 strong 到 weak 排序，每条给支持证据、已查或未查的排除证据、混杂因素、判别性实验 |
| 5 | 复核写成检查数据质量或进一步分析 | 拆成回读具体文件字段行号的动作，写清预期与 confirm/refute 判定、优先级 |

以上反例仅为演示，规则本身领域无关。

## 证据四要素

- 每条数值结论必备：locator（真实 file/sheet/column/row 或论文页、章节、表、图）；threshold.source（案例给定或默认稳健规则，写清依据）；derivation（输入行加规则得结果，可复算）。
- 原因候选另备 caveat：混杂因素、相关不等于因果、能区分该候选的判别性实验。
- 适用要素缺一，不得判 complete；据实降级并写入 uncertainty。

## 五段判读规范

- trend：claim、interval、baseline（value/method/kind）、fit（method/slope/r2/total_change）、noise_estimate、locator、derivation；先写基线与波动，再写方向与平台期。
- anomaly_points：object（file/sheet/column/row 及维度归属）、degree、threshold（value/source）、relation_to_control、locator、derivation、caveat（统计偏离不等于实验异常）。
- possible_causes：id、label、evidence_strength（strong 到 moderate 到 weak）、support_evidence（带 locator）、refuting_evidence（已查带 locator，未查标 not_yet_excluded）、confounders、correlation_not_causation、discriminating_experiment、status、caveat。
- verification_steps：checks 内写 action、target_file、sheet、column、rows、expected、executable、confirm_criteria、refute_criteria，另写 priority；禁占位话术。
- followup_experiments：change、addresses（原因编号或缺口）、expected（分离什么效应）、priority。

每段至少一条；写不全时据实标 partial 或 blocked，并在 uncertainty 写明缺口。

## 执行协议（四步）

强制判读指令：事实台账只是素材。你必须亲自写出并落盘 trend、anomaly_points、possible_causes、verification_steps、followup_experiments 五段，每段至少一条，每条按证据四要素填全。禁止停留在骨架占位，禁止把脚本的 anomaly_candidates 原样当结论，禁止只写待分析。材料不足也要据实写 blocked 或 partial，并在对应段落写明不可判定加缺什么，不得留空。

第 1 与第 2 步由一次调用完成：写事实台账与契约最小骨架。

```bash
python /skills/weekly-skill/scripts/fact_ledger.py --case /input/case.json --input-dir /input --work /app/work --output /app/output
```

第 3 步：读 /app/work/fact-ledger.json，并亲自打开原始材料取语义证据；一次性写整份 result.json（等价于临时文件加原子替换），禁止在骨架上逐字段打补丁。status 由你据实判 complete、partial 或 blocked。五段内容同时写进 result 与 five_segments 两个键，内容保持一致。

```bash
python -c "import os; os.replace('/app/work/result.new.json', '/app/output/result.json')"
```

第 4 步：调用只读终检。

```bash
python /skills/weekly-skill/scripts/verify_output.py --case /input/case.json --input-dir /input --work /app/work --output /app/output
```

终检只写 output-check.json；issues 供你下一轮自行修订，脚本绝不回退你的 status。

## 取语义证据

用平台 pdf-text/render 读论文全文与图表，用 ocr 读图谱，用 scientific-python 复算数值，用 office-renderer 预览可编辑产物；locator 写到页、章节、表、图或文件行号。工具不可用写 unparsed_material 加 needs_confirmation，不臆造。

## 输出前自查

- 五段各至少一条，字段齐全，无占位话术。
- 每条数值结论有 locator、阈值来源与复算步骤。
- 每条原因有排除过程、混杂因素、相关不等于因果、判别性实验。
- 异常先比自然波动，且绑定到真实行号与维度。
- 复核动作可执行，后续实验 addresses 具体缺口。
- status 与证据齐全度一致，不确定项全部进 uncertainty。
