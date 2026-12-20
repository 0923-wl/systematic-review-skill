# systematic-review-skill — 使用与方法说明

一句话：把一个研究问题做成**可复核**的系统性文献综述——每条论断顺着证据链走回原文，且能被别人重算。

## 定位

本 Skill 围绕题面判断做对与否的三条标准设计：纳入排除有可查理由、论断能回链具体证据、他人能复跑出基本一致结果。检索式、纳排标准、筛选记录、质量评价作为证据链的上游，与可复核综述流程串成一条简洁线性的链路。案例规模通常 10 条量级（9 个真实来源 / 10 条题录），**全量逐条处理**——不做抽样、不做分档、不堆砌治理层。

## 目录结构

```
systematic-review-skill/
├── SKILL.md                       # Skill 本体：证据链主线 + 五阶段流程 + 异常/自检
├── README.md                      # 本文件
├── SUBMISSION.md                  # 提交说明（好任务/好作品/好效果）
├── GITHUB_URL.txt                 # GitHub 公开链接
├── templates/
│   ├── search_strategy_template.md              # 检索式（数据库/字段/布尔/意图/语法适配）
│   ├── inclusion_exclusion_criteria_template.md # 纳排条款化标准
│   ├── criteria_clause_library.md               # 五类成熟条款库，只填参数
│   ├── screening_log_template.md                # 两轮筛选记录 + PRISMA 重算规则
│   ├── quality_appraisal_rubric.md              # 六维质量量表 + A/B/C/D 权重规则
│   ├── evidence_table_template.md               # 证据表（含原文位置列，E## 回链锚点）
│   ├── review_report_template.md                # 综述报告（论断回链 + 三分标注）
│   └── runlog_template.md                       # 版本/计数/修改记录
├── scripts/
│   └── build_result.py            # 组装 result.json（容错模式，中断也留诚实结果）
└── examples/
    ├── example_case_input.json    # 示例输入（标注为示例）
    └── minimal_call_example.md    # 最小调用示例（示意输出均标注为示例）
```

## 调用步骤（评测环境）

1. 平台把 Skill 安装到 `/skills/weekly-skill/`，输入在 `/input/case.json` 与 `/input/task.md`。
2. Agent 读 SKILL.md，按阶段 1→5 执行；中间产物写 `/app/work/`，最终产物写 `/app/output/`。
3. 阶段 4 交付前就地自查证据链（无悬空 `[E##]`、类型标注齐全、PRISMA 可重算），发现问题直接修——**不写独立校验脚本**（脚本校验会挤占执行预算，导致流程跑不完）。
4. 阶段 5 运行 `python3 /skills/weekly-skill/scripts/build_result.py` 生成最终 result.json。

## 输入输出

- 输入：`case.json`（case_id、研究问题、材料清单、output_contract）、`task.md`（任务说明与约束）。
- 输出（`/app/output/`）：`result.json`（结构化主结果）+ `review_report.md`、`search_strategy.md`、`screening_log.csv`、`prisma_counts.md`、`quality_appraisal.md`、`evidence_table.csv`、`runlog.md`。

## 核心方法：证据链四层

```
综述论断 [E##]  →  证据表 E## 行  →  纳入文献 S##  →  原文位置 S##:p.N§段
```

每条实质论断以 `[E##]` 结尾并标注【事实】/【推断】/【无法确定】；证据表每个 E## 写清 record_id、可比较字段、原文位置、质量等级；C 级证据降权、D 级不支撑结论。综述六要素（问题拆解、检索覆盖、证据回链、冲突证据、综合结论、研究空白）逐节可见。

## 适用与限制

- 适用：给定研究问题与题录/全文材料的系统筛选、综述、趋势分析、选题评估。
- 限制：不做单篇精读翻译、不做写作润色、不替代学术审查；联网检索受环境工具可用性约束；预算不足时优先保住 result.json + review_report.md + screening_log.csv，status 标 partial 并说明缺什么。

## 失败处理与自查

- 失败处理：见 SKILL.md 第 6 节异常处理表。
- 自查：交付前按 SKILL.md 第 8 节清单逐项确认；result.json 的 status 非 completed 时须在 uncertainty 说明原因。

## 依赖与版本

- 仅依赖 Python 3 标准库（build_result.py），无第三方依赖。
- 可选使用环境预装工具：pdf-text-tool、pdf-render-tool、ocr-tool、browser-automation、office-renderer、latex-compiler（以实际 resources.yaml 为准）。
- 版本 5.0.0。
