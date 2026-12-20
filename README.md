# systematic-review-skill — 使用与方法说明

一句话：把一个研究问题做成**可复核**的系统性文献综述——每条论断顺着证据链走回原文，且能被别人重算。

## 定位

本 Skill 聚焦题面「可复核综述流程」这一个突破点，把它做深：证据链四层闭合 + 机械校验。检索式、纳排标准、筛选记录、质量评价作为证据链的上游，各保留最小可用骨架。题面明确「只需选择一个明确问题，形成最小成果」，本 Skill 按此收敛。

## 目录结构

```
systematic-review-skill/
├── SKILL.md                       # Skill 本体：证据链主线 + 五阶段流程 + 预算/异常/自检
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
│   ├── check_evidence_links.py    # 核心：证据链四层双向机械校验
│   ├── build_result.py            # 组装 result.json（容错模式）
│   └── validate_artifacts.py      # 全包自检（PRISMA/回链/质量/六要素等）
└── examples/
    ├── example_case_input.json    # 示例输入（标注为示例）
    └── minimal_call_example.md    # 最小调用示例（示意输出均标注为示例）
```

## 调用步骤（评测环境）

1. 平台把 Skill 安装到 `/skills/weekly-skill/`，输入在 `/input/case.json` 与 `/input/task.md`。
2. Agent 读 SKILL.md，按阶段 0→5 执行；中间产物写 `/app/work/`，最终产物写 `/app/output/`。
3. 阶段 4 运行 `python3 /skills/weekly-skill/scripts/check_evidence_links.py` 校验证据链（核心质量门）。
4. 阶段 5 依次运行 `validate_artifacts.py`、`build_result.py` 生成最终 result.json。

## 输入输出

- 输入：`case.json`（case_id、研究问题、材料清单、output_contract）、`task.md`（任务说明与约束）。
- 输出（`/app/output/`）：`result.json`（结构化主结果）+ `review_report.md`、`search_strategy.md`、`screening_log.csv`、`prisma_counts.md`、`quality_appraisal.md`、`evidence_table.csv`、`runlog.md`。

## 核心方法：证据链四层校验

```
综述论断 [E##]  →  证据表 E## 行  →  纳入文献 S##  →  原文位置 S##:p.N§段
```

`check_evidence_links.py` 机械检查 10 项：回链存在且无悬空、E## 有 S## 与原文位置、被引用文献在纳入集、三条类型标注齐全、无裸引用、D 级证据不越权进主结论、E## 无重复、每篇纳入研究都有证据行。报告写入 `evidence_check.json`，摘要并入 result.json 的 notes。

## 适用与限制

- 适用：给定研究问题与题录/全文材料的系统筛选、综述、趋势分析、选题评估。
- 限制：不做单篇精读翻译、不做写作润色、不替代学术审查；联网检索受环境工具可用性约束；超 64 次请求或 900 秒时按 SKILL.md 第 4 节降级，如实标注 partial。

## 失败处理与自查

- 失败处理：见 SKILL.md 第 5 节异常处理表。
- 自查：交付前 `check_evidence_links.py` 与 `validate_artifacts.py` 都通过；result.json 的 status 非 completed 时须在 uncertainty 说明原因。

## 依赖与版本

- 仅依赖 Python 3 标准库（三个脚本），无第三方依赖。
- 可选使用环境预装工具：pdf-text-tool、pdf-render-tool、ocr-tool、browser-automation、office-renderer、latex-compiler（以实际 resources.yaml 为准）。
- 版本 4.0.0。
