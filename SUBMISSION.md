# SUBMISSION — 系统性文献综述 Skill v2.0.0

## 好任务：这道题解决什么真实问题，为什么值得做

系统性文献综述是科研的底座工序，但现有 Agent 在这条流程上反复犯同一类错误：检索式退化成关键词串、纳排标准在筛选途中被悄悄放宽、排除理由缺失或前后矛盾、质量评价只剩一句"质量较高"、综述论断找不到原文位置、任务中断后无法定位错在哪一步。结果是文档看起来像综述，却进不了真实科研流程。

本作品解决的核心问题是：**让 Agent 产出的综述可以被复核**——纳入与排除的每一篇都有可查的理由，每条论断都能回链到具体证据，换一个人拿着同样的输入和记录能复跑出基本一致的纳入集与结论。它追求的不是"写得更长"，而是"经得起重跑"，直接对应科研工作者对 AI 综述的真实信任门槛。

## 好作品：方案怎么用，关键流程、输入输出、适用条件

本作品是可被 Agent 调用的 Skill（`systematic-literature-review`，版本 2.0.0），把综述拆成七阶段流水线，五个突破方向各成环节、各有固定格式的产物模板；v2.0 在首评基础上增加了两项工程增强：

1. **检索式**（templates/search_strategy_template.md）：PICO/SPIDER 拆解，数据库/字段/布尔/同义词/时间语言限制逐段意图说明，**附 WoS/Scopus/PubMed 语法适配与离线诚实声明**（禁止虚构命中数）。
2. **纳排标准**（templates/inclusion_exclusion_criteria_template.md + **criteria_clause_library.md 条款库**）：INC/EXC 条款化、逐条可判定、依据字段明确、排除优先、版本化；条款库提供五类成熟条款可直接套用，只填参数不改结构。
3. **筛选记录**（templates/screening_log_template.md）：两轮逐条留痕；**模式化双人判定**——A 全量三判定（N≤50）/ B 抽审三判定（N≤300，对 undetermined、泛化理由 exclude、include 10% 抽审）/ C 分批抽审（N>300）；分歧必标记，PRISMA 可重算。
4. **质量评价**（templates/quality_appraisal_rubric.md）：六维量表逐维判定 + 依据位置，A/B/C/D 等级明确影响结论权重（C 降权、D 不作支撑）。
5. **可复核综述流程**（review_report_template.md + runlog_template.md）：[E##] 回链 + 事实/推断/无法确定三分标注；冲突证据成对列出；研究空白注明依据；综述内置**六要素覆盖自查表**。
6. **预算治理（v2 新增）**：64 次请求上限内按模式分配（≤55+9 应急），每阶段检查点触发**四级降级链**（保 result.json/screening_log/review_report 三件底线），保证不同题录规模（数百至数千条）下都能跑完。
7. **自动自检（v2 新增）**：`validate_artifacts.py` 10 项机械检查（新增排除理由泛化检测、六要素覆盖、回链悬空、版本号、runlog 模式记录），产出 self_check.json 并入 result.json.notes——自检报告本身即"可核验性/创新"的落地产物。`build_result.py` v2 具备**容错模式**：state.json 缺失/损坏时自动扫描产物组装诚实的部分结果，任何情况下都不留空壳 result.json。

**输入**：`/input/case.json` + `/input/task.md`（以实际文件为准）。
**输出**：`/app/output/` 下 result.json + review_report.md + search_strategy.md + screening_log.csv + prisma_counts.md + quality_appraisal.md + evidence_table.csv + runlog.md。
**调用**：平台将 Skill 装于 `/skills/weekly-skill/`，Agent 按 SKILL.md 执行；**每阶段结束跑 build_result.py 增量保存**；阶段 7 自检后定稿。
**适用条件**：给定研究问题与题录/全文材料的系统筛选、综述、趋势分析、选题评估；不适用单篇精读翻译、写作润色与学术事实核验。
**约束遵守**：纯文本资源（16 个文件，远低于 50 文件/2MB 上限）；脚本仅依赖 Python 标准库；不内置预制答案；不写入任何凭证。

## 好效果：有无对比，效果如何

**平台实测（v1.0 提交，attempt 166719）**：**70.67/100**，Harbor 全量评分、轨迹无扣分，评语 "Solid — refine for a more complete and rigorous solution"，当时位于全部提交前 5% 左右、与榜首差距 2.33 分。这是真实平台分数，未作任何修饰。

**v1 → v2 改进对照（针对首评暴露的风险点）**：

| 风险/失分点（推断） | v2 对策 |
|---|---|
| 固定阶段预算在未知题录规模下可能爆 64 次上限 → 链路中断、任务完成度受损 | 三档执行模式 + 四级降级链 + 每阶段检查点 |
| 无增量保存：中途失败只能交空壳或残件 | 每阶段结束强制 build_result.py 增量保存；容错模式兜底 |
| 创新/核验只停留在文字规定，无机械证据 | 10 项自检脚本，self_check.json 并入 result.json |
| 纳排模板是空骨架，复用者要从零写条款 | 条款库（五类 14 条成熟条款），只填参数 |
| 检索式语法不可直接执行 | WoS/Scopus/PubMed 语法适配模板 + 离线诚实声明 |

**自测观察（本地模拟运行）**：build_result.py 在 state.json 缺失时正确进入容错模式并产出 partial 状态的完整结构；validate_artifacts.py 对构造的坏数据（悬空回链/泛化理由/缺质量评价）全部按预期报 FAIL。v2 的最终效果以平台本次评测为准，本作品不虚构任何分数。
