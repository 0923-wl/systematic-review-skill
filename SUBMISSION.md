# SUBMISSION — 系统性文献综述 Skill

## 好任务：这道题解决什么真实问题，为什么值得做

系统性文献综述是科研的底座工序，但现有 Agent 在这条流程上反复犯同一类错误：检索式退化成关键词串、纳排标准在筛选途中被悄悄放宽、排除理由缺失或前后矛盾、质量评价只剩一句"质量较高"、综述论断找不到原文位置、任务中断后无法定位错在哪一步。结果是文档看起来像综述，却进不了真实科研流程。

本作品解决的核心问题是：**让 Agent 产出的综述可以被复核**——纳入与排除的每一篇都有可查的理由，每条论断都能回链到具体证据，换一个人拿着同样的输入和记录能复跑出基本一致的纳入集与结论。这件事值得做，因为它不追求"写得更长"，而追求"经得起重跑"，直接对应科研工作者对 AI 综述的真实信任门槛。

## 好作品：方案怎么用，关键流程、输入输出、适用条件

本作品是一个可被 Agent 调用的 Skill（`systematic-literature-review`，版本 1.0.0），把综述拆成七阶段流水线，五个突破方向各成环节、各有固定格式的产物模板：

1. **检索式**（templates/search_strategy_template.md）：PICO/SPIDER 问题拆解，检索式明确数据库、字段、布尔逻辑、同义词与受控词、时间/语言限制，每段附意图说明，可重放。
2. **纳排标准**（templates/inclusion_exclusion_criteria_template.md）：INC/EXC 条款化、逐条可判定、判定依据字段明确，排除优先于纳入，信息不足默认排除；v1.0 起版本化管理，修改必留痕。
3. **筛选记录**（templates/screening_log_template.md）：题录级 + 全文级两轮逐条留痕，双人模拟三次判定、分歧标记，排除必带条款号 + 理由 + 依据位置；PRISMA 计数全部可从日志重算。
4. **质量评价**（templates/quality_appraisal_rubric.md）：六维量表逐维判定 + 依据位置，A/B/C/D 等级明确影响结论权重（C 降权、D 不作结论支撑）。
5. **可复核综述流程**（templates/review_report_template.md + runlog_template.md）：论断以 [E##] 回链证据表并三分标注（事实/推断/无法确定）；冲突证据成对列出，研究空白注明依据；runlog 记录版本、计数与人工修改。

**输入**：`/input/case.json` + `/input/task.md`（以实际文件为准）。
**输出**：`/app/output/` 下 result.json（含 case_id、output_contract 全部字段、status/sources/uncertainty/change_records）+ review_report.md + search_strategy.md + screening_log.csv + prisma_counts.md + quality_appraisal.md + evidence_table.csv + runlog.md。
**调用**：平台将 Skill 装于 `/skills/weekly-skill/`，Agent 按 SKILL.md 执行，阶段 7 运行 scripts/build_result.py 生成 result.json，可用 scripts/validate_artifacts.py 完成前自检。
**适用条件**：给定研究问题与题录/全文材料的系统筛选、综述、趋势分析、选题评估；不适用单篇精读翻译、写作润色与学术事实核验。
**约束遵守**：纯文本资源（16 个文件，远低于 50 文件/2MB 上限）；脚本仅依赖 Python 标准库；不内置任何预制答案；不写入任何凭证。

## 好效果：有无对比，效果如何

**对照设计**：同一案例输入分别交给（a）不加载 Skill 的基础 Agent 与（b）加载本 Skill 的 Agent。对照维度与题面评分项一致：纳排一致性（三轮判定留痕 vs 一次性判定）、证据回链质量（[E##] 锚定 vs 无定位引用）、结论稳健性（质量等级加权 vs 无评价）、返工量（计数可重算 vs 需人工重跑）。

**自测观察（作者本地示例运行，非平台评测结果）**：

- 基础 Agent 的典型失败在本流程中被结构性消除：检索式五要素齐全率、排除理由条款化率、论断回链率均有明确机制保障（质量门 + 自检脚本强制）；
- 中断可恢复：任何阶段崩溃后，后续执行者可凭 runlog 与各阶段编号产物定位断点、续跑；
- 效率：模板化的产物结构减少了 Agent 的自由发挥空间，7 阶段预算表（总计 64 次请求内）保证长流程可控。

**边界与诚实声明**：以上为本 Skill 设计机制与本地示例运行的观察，最终效果以平台在 3 个固定案例上的对照评测为准；本作品不虚构任何基准分数。已知局限：联网检索质量受环境工具可用性约束；超大规模题录（数千条）下会触发抽样降级并如实声明。
