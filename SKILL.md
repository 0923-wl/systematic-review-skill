---
name: systematic-literature-review
description: 系统性文献综述（SLR）可复核流程 Skill。当任务要求围绕固定研究问题完成系统性文献综述、系统筛选（systematic screening）、文献趋势分析、深度研究综合或选题评估，且要求可复跑的检索式、条款化纳排标准、两轮筛选留痕、逐维度质量评价与带证据回链（evidence back-link）的综述结论时使用。内置全局预算治理：按题录规模自动选择三档执行模式，边跑边存增量结果，跑完自动自检。不适用于单篇文献精读翻译、论文写作润色或学术事实核验。
---

# 系统性文献综述可复核流程（systematic-literature-review）

版本：2.0.0 ｜ 安装位置：`/skills/weekly-skill/`（模板 `templates/`，脚本 `scripts/`）

## 1. 用途与适用条件

把固定研究问题转化为一条**别人可以沿着走一遍**的综述流程：问题拆解 → 检索式 → 检索与题录池 → 条款化纳排 → 两轮筛选 → 质量评价 → 带证据回链的综合结论。适用于案例给定研究问题与题录/全文材料的系统筛选、综述、趋势分析、选题评估。

不适用：单篇精读翻译、写作润色、替代学术审查。

## 2. 运行约定（Runtime contract）

- 输入：`/input/case.json` + `/input/task.md`，**以实际文件内容为准**，不凭题目标签猜内容。
- 中间产物：`/app/work/`，按阶段编号命名（`01_search_strategy.md`、`03_criteria.md`…）。
- 最终产物：`/app/output/`，**每阶段结束后立即重跑一次 `build_result.py`，让 result.json 始终保持当前最好状态**（增量保存，防中断丢成果）。
- 资源上限：≤50 个 UTF-8 文本文件、单文件 ≤500KB、总计 ≤2MB；运行时 **64 次模型请求 / 900 秒 / 单次响应 ≤16384 tokens**。输出用中文（案例另有要求除外）。

## 3. 全局预算治理（阶段 0 必做）

总预算 64 次模型请求。阶段 0 先统计题录池规模 N（来自 case 材料），按下表选定执行模式并写入 runlog 与 result.json 的 `notes`：

| 模式 | 触发条件 | 筛选判定策略 | 阶段 4 预算 |
|---|---|---|---|
| **A 全量三判定** | N ≤ 50 且全文 ≤ 20 | 每篇独立判定 3 次（r1/r2/分歧复核），全部留痕 | ≤22 次 |
| **B 抽审三判定**（默认） | 50 < N ≤ 300 | 全部一次判定（r1）；对①全部 undetermined、②理由为泛化表述的 exclude、③include 的 10% 抽审 做第二/三次判定；其余单判定留痕 | ≤20 次 |
| **C 分批抽审** | N > 300 | 按批 100 条单判定；undetermined 全部复审 + include 的 5% 抽审；声明未逐篇三判定 | ≤18 次 |

预算分配（模式 B 基准，可按模式微调）：阶段0≤2、1≤5、2≤4、3≤3、4≤20、5≤8、6≤10、7≤3，**合计 ≤55，预留 9 次应急**。

**检查点**：每阶段结束立刻做两件事——① 更新 result.json（增量保存）；② 对比"剩余预算"与"后续阶段最低需求"（阶段4后至少剩 13 次）。不足时立即启动降级链（见第 6 节），并在 runlog 与 uncertainty 中如实记录。

## 4. 七阶段流水线

每阶段开始/结束在 `/app/work/runlog.md` 追加一行（阶段号、起止、请求消耗、产出）。**已定稿产物（检索式、纳排标准、已判定题录）的任何修改必须升版本号并在 runlog「修改记录」写明改前/改后/原因。**

### 阶段 0：启动、输入解析与模式选择（≤2 次请求）

1. 读 case.json / task.md；提取 case_id、研究问题、材料清单、output_contract、证据范围要求。
2. 统计题录池规模 N 与全文数量；按第 3 节选定模式 A/B/C；初始化 runlog、state.json（含 mode、case_id、产物路径）。
3. 用系统时间记录检索基准日期（禁止手算时间戳）。**立即跑一次 build_result.py 生成初始 result.json（status=running）。**

### 阶段 1：问题拆解与检索式构造【突破方向 1】（≤5 次请求）

1. 按问题类型选框架拆要素：干预类 PICO、现象/选题类 SPIDER、趋势类「主题词 × 时间窗」；每要素展开同义词、缩写、上下位词、受控词。
2. 组装布尔检索式：**每段注明数据库、字段（标题/摘要/关键词）、时间、语言限制，段后写一句意图说明**；给出通用语法，并注明按目标数据库语法微调（如 WoS 用 `TS=(...)`，Scopus 用 `TITLE-ABS-KEY(...)`）。
3. 无联网条件时：检索式照常写全（供复跑者使用），但记录命中处写「离线：未执行联网检索，覆盖范围为案例给定材料」，**禁止虚构命中数**。
4. 产出 `01_search_strategy.md`（模板 `templates/search_strategy_template.md`）。
5. 质量门：字段限定、布尔逻辑、时间/语言限制、逐段意图缺一项即重写。跑 build_result.py。

### 阶段 2：检索执行与题录池（≤4 次请求）

1. 案例给定论题录 → 逐一登记并分配 ID（S001…），记录来源；需联网时用 browser-automation 在阶段 1 指定的库执行，**记录库名、执行日期、检索式原文、命中数**；超时重试 ≤2 次后降级并记录。
2. 去重（同标题/同 DOI/同作者同年同题），记录规则与去除数。
3. 产出 `02_records_pool.csv`。跑 build_result.py。

### 阶段 3：纳排标准制定【突破方向 2】（≤3 次请求）

1. 只从 task.md、case.json 与材料实际信息提条件，形成条款化标准：INC-01… / EXC-01…，**每条可判定（是/否/信息不足）并写明判定依据字段**；可从 `templates/criteria_clause_library.md` 选取成熟条款改写。
2. 写明优先级与冲突处理：排除优先于纳入；信息不足默认排除并注明缺什么；条款冲突按编号小者优先。
3. 定稿 `criteria v1.0` 于 `03_criteria.md`（模板 `templates/inclusion_exclusion_criteria_template.md`），此后修改必须升版本+留痕。

### 阶段 4：两轮筛选与筛选记录【突破方向 3】（按第 3 节模式预算）

1. **题录级**：按 03_criteria.md 对题录池全量逐条判定（include/exclude/undetermined）；exclude 必须写**触发条款号 + 材料事实 + 结论**（禁止"不相关""质量差"这类不可复核表述）；undetermined 注明缺什么。
2. **第二/三次判定**（按模式）：两判定不一致 → 标记 conflict_flag=yes 并第三次复核，最终结论以复核为准；**分歧记录就是创新证据，禁止删改**。
3. **全文级**：对题录级纳入者取全文（pdf-text-tool；扫描件 → pdf-render-tool + ocr-tool），逐篇按条款判定，exclude 给出条款号、理由与**依据位置**（格式 `S##:p.N§段`）；全文不可得记 `EXC-FULLTEXT-UNAVAILABLE` 并写尝试过的获取方式，**禁止凭题录猜内容**。
4. **PRISMA 计数**：识别→去重→题录级排除（按理由分布）→全文排除→纳入，每个数字必须能从 `04_screening_log.csv` 重算。
5. 产出 `04_screening_log.csv`（表头见模板）、`04_prisma_counts.md`；跑 build_result.py。

### 阶段 5：质量评价【突破方向 4】（≤8 次请求）

1. 用 `templates/quality_appraisal_rubric.md` 六维量表对每篇纳入研究逐维判定（满足/部分满足/不满足/无法判断）+ **依据位置**（`S##:p.N§段`）。
2. 给出总体等级 A/B/C/D，并在 `05_quality.md` 写明**该等级如何影响结论**（A/B 入主证据链；C 仅佐证并标注[C]；D 不支撑结论）。
3. 产出 `05_quality.csv`、`05_quality.md`；跑 build_result.py。

### 阶段 6：证据综合与综述【突破方向 5】（≤10 次请求）

1. 填 `06_evidence_table.csv`：evidence_id（E01…）、record_id、设计、对象/样本、时间、测量、主要发现（原文原意的压缩，不夸大）、质量等级、局限。
2. 写 `06_review.md`（模板 `templates/review_report_template.md`），**六大覆盖要素逐节可见**：问题拆解（方法节回链检索式）、检索覆盖（含库名/日期/限制）、证据回链（每条论断 `[E##]`）、冲突证据（成对列出 E## vs E## + 可能解释）、综合结论（每条标注 `【事实】/【推断】/【无法确定】`）、研究空白（写判断依据）。禁止越过证据范围扩展结论。
3. runlog 收尾：版本汇总、模式与计数、人工修改记录（无则写"无"）。

### 阶段 7：组装、自检与输出（≤3 次请求）

1. 复制产物到 `/app/output/`：review_report.md、search_strategy.md、screening_log.csv、prisma_counts.md、quality_appraisal.md、evidence_table.csv、runlog.md。
2. 运行 `python3 /skills/weekly-skill/scripts/validate_artifacts.py`：**逐条处理 FAIL**——能修就修，修不了的在 result.json 的 uncertainty 中说明。
3. 运行 `build_result.py` 生成最终 `result.json`（status=completed/partial 如实填写；output_contract 字段全填，缺者标 `unable_to_determine` 并在 uncertainty 说明；**材料缺失/无法判断/运行失败三类分开陈述**）。
4. 有 Office/图表类可编辑产物时，用 office-renderer/latex-compiler 生成真实渲染的 PDF/PNG 预览一并放入。

## 5. 引用定位与格式规范（全部产物统一）

- 文献：`S##`；证据：`E##`（= 证据表行）；定位：`S##:p.N§段` 或 `S##:abstract§句`。
- 排除理由三段式：`条款号 + 材料事实 + 结论`（例：`EXC-01；摘要写明对象为锂硫电池（非锌离子）；排除`）。
- 版本号：检索式 `search-v1.0`、纳排标准 `criteria v1.0`、流程 `run-v1.0`；修改升 minor，结构变升 major。

## 6. 降级链（预算不足时按序执行，全程留痕）

1. **降级 1**：模式 A→B→C（减少多判定覆盖，保留全量一次判定 + 分歧机制）。
2. **降级 2**：全文级只对题录级纳入的前 80% 执行，其余记 undetermined-fulltext 进不确定性。
3. **降级 3**：阶段 6 压缩为「结论 + 冲突 + 空白」三节的短综述。
4. **底线**：**任何时刻 result.json、screening_log.csv、review_report.md 三件必须先保住**；状态标 partial 并说明缺什么。任何降级不许伪装成完整结果。

## 7. 异常处理

| 异常 | 处置 |
|---|---|
| 检索为空 | 只放宽指定段并升版本记录；仍空写「该库未命中」，不编造文献 |
| 库/接口超时 | 重试 ≤2 次；失败降级为案例材料并声明覆盖受限 |
| 全文不可得 | 标记排除或待定，理由栏写明尝试过的获取方式 |
| 术语歧义 | 已覆盖的同义词按条款判定；新表述回填检索式（升版本） |
| 条款冲突 | 按阶段 3 优先级处理并记录，禁止现场改条款 |
| 证据互相矛盾 | 进冲突证据矩阵，不擅自取舍 |
| 权限不足/文件不可读 | 记录路径与错误，材料标「不可用」，不臆测内容 |
| state.json 缺失/损坏 | build_result.py 自动进入容错模式组装 result.json（status 标 partial 并注明） |

## 8. 硬性禁止事项

- 禁止编造题录池之外的文献、元数据、页码、数据、命中数。
- 禁止筛选途中改纳排标准（必须走版本化修改）。
- 禁止把示例输出冒充正式结果。
- 禁止在产物中写入凭证、API Key。
- 禁止虚构基准分数。

## 9. 完成前自检清单（与 validate_artifacts.py 对应）

- [ ] 检索式含字段、布尔逻辑、时间/语言限制、逐段意图、语法适配说明
- [ ] 每条 exclude 有条款号 + 材料事实 + 结论（两级筛选都是）
- [ ] PRISMA 数字可从筛选日志重算且一致
- [ ] 每条论断有 [E##] 且 E## 存在；事实/推断/无法确定标注齐全
- [ ] 纳入研究均有逐维质量评价 + 等级 + 依据位置 + 权重说明
- [ ] 综述六要素（问题拆解/检索覆盖/证据回链/冲突证据/综合结论/研究空白）逐节可见
- [ ] runlog 含模式、阶段计数、版本修改记录
- [ ] result.json 含 case_id、output_contract 全字段、status、sources、uncertainty、change_records
