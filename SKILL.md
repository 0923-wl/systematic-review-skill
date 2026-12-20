---
name: systematic-review-skill
version: 4.0.0
agent_created: true
description: 把固定研究问题做成可复核的系统性文献综述。当任务要求围绕一个研究问题完成系统筛选、文献综述、趋势分析或选题评估，且结论必须能逐条回链到原始证据、能被他人复跑复核时使用。核心能力是证据链双向校验：每条综述论断用 [E##] 回链证据表，每个 E## 回链到纳入文献及其原文位置，任何悬空引用或越界结论都会被 scripts/check_evidence_links.py 检出。输出带纳排理由、质量等级、冲突证据与研究空白的结构化结果。不适用于单篇文献精读翻译、论文润色或学术事实核验。
---

# 可复核的系统性文献综述

本 Skill 只解决一件事：**让综述的每条论断都能顺着证据链走回原文，且能被别人重算**。题面判断做对与否的三条标准——纳入排除有可查理由、论断能回链具体证据、他人能复跑出基本一致结果——全部落在一个可机械校验的证据链上。其余环节（检索式、纳排、筛选、质量评价）作为这条证据链的上游，各保留最小可用骨架。

## 1. 运行约定

- 输入：`/input/case.json` + `/input/task.md`，**以实际文件内容为准**。
- 中间产物写 `/app/work/`，最终产物写 `/app/output/`。
- 每阶段结束跑一次 `python3 /skills/weekly-skill/scripts/build_result.py`，让 result.json 始终是当时的最好结果。
- 上限：64 次模型请求 / 900 秒 / 单次响应 ≤16384 tokens。输出用中文。

## 2. 证据链主线（本 Skill 的核心，优先保证）

一条完整的证据链是四层，缺一层即不可复核：

```
综述论断 [E##]  →  证据表 E## 行  →  纳入文献 S##  →  原文位置 S##:p.N§段
```

- 综述里每条实质论断必须以 `[E##]` 结尾，并标注【事实】（原文直接给出）/【推断】（由证据合理推出，写明依据）/【无法确定】（材料不支持）。
- 证据表每个 E## 必须写清 record_id（S##）、可比较字段、原文位置、质量等级。
- 结论不得越过证据：C 级证据只作佐证并标 [C]，D 级不支撑结论；同一问题的矛盾证据成对进冲突矩阵，不擅自裁决。
- 收尾运行 `python3 /skills/weekly-skill/scripts/check_evidence_links.py`，它机械检查：论断回链是否有悬空 E##、E## 是否都有 S## 与原文位置、纳入文献是否都有质量等级、三条类型标注是否齐全、结论是否越权引用 C/D 级。检查报告写入 `/app/work/evidence_check.json`，摘要并入 result.json。

## 3. 五阶段流程

每阶段开始/结束在 `/app/work/runlog.md` 追加一行（阶段号、请求消耗、产出）。任何已定稿产物的修改必须升版本号并在 runlog 写明改前/改后/原因。

### 阶段 0 启动（≤2 次）

读 case.json / task.md，提取 case_id、研究问题、材料清单、output_contract；统计题录数 N；取系统当前时间为检索基准日期；初始化 runlog.md 与 state.json（case_id、产物路径）；跑一次 build_result.py。

### 阶段 1 检索式与题录池（≤7 次）

1. 按问题类型拆要素：干预类 PICO、现象/选题类 SPIDER、趋势类「主题词 × 时间窗」；每要素列同义词、缩写、受控词。
2. 写布尔检索式：**每段注明数据库、字段、时间限制、语言限制，段后一句意图说明**，给通用语法并注明目标库语法适配；无联网条件时命中处写「离线：未执行联网检索」，不虚构命中数。产出 `01_search_strategy.md`（模板 `templates/search_strategy_template.md`）。
3. 题录登记编号 S001…、记录来源、去重（同标题/DOI/作者同年同题），产出 `02_records_pool.csv`。

### 阶段 2 纳排标准与两轮筛选（≤22 次）

1. 只从 task/case/材料提条件，写成 INC-01… / EXC-01… 条款，**每条可判定并写明依据字段**，从 `templates/criteria_clause_library.md` 选成熟条款只填参数；排除优先、信息不足默认排除、冲突按编号小者优先；定稿 `criteria v1.0` 于 `03_criteria.md`。此后修改必须升版本并留痕。
2. 题录级：对每篇依据条款做两次独立判定（r1/r2），不一致标 conflict_flag=yes 并做第三次复核，三次留痕；全文级：对纳入者取全文（扫描件走 pdf-render-tool + ocr-tool），逐篇判定并写依据位置 `S##:p.N§段`。
3. 排除理由三段式：**条款号 + 材料事实 + 结论**，禁止「不相关」「质量差」；全文不可得记 `EXC-FULLTEXT-UNAVAILABLE` 并写尝试过的获取方式。
4. PRISMA 每个数字必须能从 `04_screening_log.csv` 重算。产出 `04_screening_log.csv`（模板 `templates/screening_log_template.md`）、`04_prisma_counts.md`。

### 阶段 3 质量评价（≤6 次）

用 `templates/quality_appraisal_rubric.md` 六维量表对每篇纳入研究逐维判定 + 依据位置；给总体等级 A/B/C/D 并在 `05_quality.md` 写明权重规则（A/B 入主证据链；C 仅佐证并标 [C]；D 不支撑结论）。产出 `05_quality.csv`、`05_quality.md`。

### 阶段 4 证据表与综述（≤14 次）

1. 填 `06_evidence_table.csv`：E##、record_id、研究设计、对象/样本、时间、测量、主要发现、质量等级、原文位置、局限。每篇纳入研究至少一行。
2. 写 `06_review.md`（模板 `templates/review_report_template.md`）：执行摘要、方法、筛选结果、综合结论、冲突证据、研究空白、局限性、不确定性。**六要素逐节可见**，每条论断按第 2 节规范回链并标注类型。
3. 运行 `check_evidence_links.py` 校验证据链；有 FAIL 就修到过为止（这是本 Skill 的核心质量门，优先于其他收尾工作）。

### 阶段 5 组装输出（≤3 次）

1. 复制到 `/app/output/`：`review_report.md`、`search_strategy.md`、`screening_log.csv`、`prisma_counts.md`、`quality_appraisal.md`、`evidence_table.csv`、`runlog.md`。
2. 跑 `validate_artifacts.py` 做全包自检。
3. 跑 build_result.py 生成最终 `result.json`：status 如实（completed/partial）；output_contract 字段全填，缺者标 `unable_to_determine` 并在 uncertainty 说明；材料缺失/无法判断/运行失败三类分开陈述；把证据链校验摘要写入 notes。

## 4. 预算与降级

- 分配：阶段0:2 / 1:7 / 2:22 / 3:6 / 4:14 / 5:3，合计 ≤54，留 10 次机动。
- 题录 >300 条：按每批 100 条做两轮判定，undetermined 一律二次判定。
- 时间不足：优先保住 result.json、review_report.md、evidence_table.csv、screening_log.csv 四件；status 标 partial 并说明缺什么，不许伪装完整。

## 5. 异常处理

| 异常 | 处置 |
|---|---|
| 检索为空 | 只放宽指定段并升版本记录；仍空写「该库未命中」，不编造文献 |
| 库/接口超时 | 重试 ≤2 次；失败降级为案例给定材料并声明覆盖受限 |
| 全文不可得 | 标记并写明尝试过的获取方式，排除或待定 |
| 术语歧义 | 已覆盖同义词按条款判定；新表述回填检索式（升版本） |
| 条款冲突 | 按阶段 2 优先级处理并记录，禁止现场改条款 |
| 证据互相矛盾 | 进冲突证据矩阵，不擅自取舍 |
| 权限不足/文件不可读 | 记录路径与错误，材料标「不可用」，不臆测内容 |
| state.json 缺失/损坏 | build_result.py 自动进入容错模式组装 result.json（标 partial 并注明） |

## 6. 硬性禁止

- 禁止编造题录池之外的文献、元数据、页码、命中数。
- 禁止筛选途中改纳排标准（必须走版本化修改）。
- 禁止把示例输出冒充正式结果。
- 禁止在产物中写入凭证、API Key。
- 禁止虚构基准分数。

## 7. 交付前自检

- [ ] 每条论断有 [E##]，E## 存在于证据表且回链到 S## 与原文位置
- [ ] 三条类型标注（事实/推断/无法确定）齐全，结论未越权引用低质量证据
- [ ] 排除理由三段式（条款号+材料事实+结论），PRISMA 数字可重算
- [ ] 每篇纳入研究有逐维质量评价 + 等级 + 依据位置
- [ ] 综述六要素（问题拆解/检索覆盖/证据回链/冲突证据/综合结论/研究空白）逐节可见
- [ ] check_evidence_links.py 与 validate_artifacts.py 均通过
- [ ] result.json 含 case_id、output_contract 全字段、status、sources、uncertainty、change_records
