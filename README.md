# systematic-literature-review Skill — 使用与方法说明（v2.0.0）

一句话：把一个研究问题变成一条**别人能复跑**的系统性文献综述流程，产出带证据回链、可逐条复核的结构化结果。**v2.0 核心升级：全局预算治理（按题录规模三档模式）+ 边跑边存增量结果 + 10 项自动自检（报告即创新证据）。**

## 目录结构

```
systematic-review-skill/
├── SKILL.md                 # Skill 本体：三档执行模式、七阶段流程、降级链、异常处理、自检清单
├── README.md                # 本文件
├── SUBMISSION.md            # 提交说明（好任务/好作品/好效果）
├── GITHUB_URL.txt           # GitHub 公开链接
├── templates/               # 产物模板与可复用资源
│   ├── search_strategy_template.md              # 阶段1：检索式（含 WoS/Scopus/PubMed 语法适配）
│   ├── inclusion_exclusion_criteria_template.md # 阶段3：条款化纳排标准（编号/依据字段/优先级/版本化）
│   ├── criteria_clause_library.md               # 阶段3：可直接套用的纳排条款库（生态复用件）
│   ├── screening_log_template.md                # 阶段4：两轮筛选记录 + PRISMA 重算规则
│   ├── quality_appraisal_rubric.md              # 阶段5：六维质量量表 + 等级影响规则
│   ├── evidence_table_template.md               # 阶段6：证据表（E## 回链锚点）
│   ├── review_report_template.md                # 阶段6：综述报告（六要素自查表内置）
│   └── runlog_template.md                       # 全程：模式、版本、计数、修改记录
├── scripts/
│   ├── build_result.py      # v2.0：容错模式自动组装 result.json，绝不在中断时留下空壳
│   └── validate_artifacts.py# v2.0：10 项自检，产出 self_check.json 并入 result.json
└── examples/
    ├── example_case_input.json  # 示例输入（标注为示例，非正式案例）
    └── minimal_call_example.md  # 最小调用示例（示意输出均标注为示例）
```

## 调用步骤（评测环境）

1. 平台把本 Skill 安装到 `/skills/weekly-skill/`，案例输入位于 `/input/case.json` 与 `/input/task.md`。
2. Agent 读取 SKILL.md：**阶段 0 先按题录规模 N 选定模式 A/B/C**，再按阶段 0→7 执行；中间产物写 `/app/work/`，最终产物写 `/app/output/`。
3. **每个阶段结束立即运行 `python3 /skills/weekly-skill/scripts/build_result.py`**（增量保存 result.json，防中断丢成果）。
4. 阶段 7：运行 `validate_artifacts.py` 自检（逐条处理 FAIL），最后跑一次 `build_result.py` 定稿。

## 输入输出解释

- 输入：`case.json`（case_id、研究问题、材料清单、output_contract）、`task.md`（任务说明与约束）。
- 输出（/app/output/）：
  - `result.json`：结构化主结果。含 case_id、output_contract 全部字段、status、sources、uncertainty、change_records，notes 内嵌自检摘要。
  - `review_report.md`：综述报告（论断以 [E##] 回链证据表，六要素逐节可见）。
  - `search_strategy.md` / `screening_log.csv` / `prisma_counts.md` / `quality_appraisal.md` / `evidence_table.csv` / `runlog.md`：五个环节的复核证据链。

## 关键方法（对应五个突破方向 + 两项工程增强）

1. **检索式**：PICO/SPIDER 拆解 + 逐段意图 + 字段/时间/语言限制 + 目标数据库语法适配，可重放。
2. **纳排标准**：INC/EXC 条款化（可从条款库直接取用）、排除优先、版本化管理。
3. **筛选记录**：两轮筛选；**模式化双人判定**（A 全量三判定 / B 抽审三判定 / C 分批抽审）——分歧必标记，PRISMA 可重算。
4. **质量评价**：六维量表逐维判定 + 依据位置；等级决定结论权重。
5. **可复核流程**：runlog 记录模式/版本/计数/修改；综述论断三分法标注。
6. **预算治理（v2 新）**：总预算 64 次请求内分配 ≤55 + 预留 9 应急；每阶段检查点对比剩余预算，触发四级降级链，底线是先保住 result.json + screening_log.csv + review_report.md。
7. **自动自检（v2 新）**：10 项机械检查（含排除理由泛化检测、六要素覆盖、回链悬空检测），self_check.json 并入 result.json 作为可复核证据。

## 适用场景与限制

- 适用：给定研究问题 + 题录/全文材料的系统筛选、综述、趋势分析、选题评估。
- 限制：不做单篇精读翻译、不做写作润色、不替代学术审查；联网检索能力受环境工具可用性约束；超大体量题录会触发降级并如实声明。

## 失败处理与自查

- 失败处理：见 SKILL.md 第 6 节降级链与第 7 节异常处理表。
- 自查：交付前运行 `validate_artifacts.py`，FAIL 项必须修复或在 uncertainty 说明；`status != completed` 时必须已在 `uncertainty` 说明原因。

## 依赖与版本

- 仅依赖 Python 3 标准库（两个脚本）。
- 可选使用环境预装工具：pdf-text-tool、pdf-render-tool、ocr-tool、browser-automation、office-renderer、latex-compiler（以 environment/resources.yaml 实际列表为准）。
- 当前版本：2.0.0（2026-12-17，基于平台首评 70.67 分的改进版，详见 SUBMISSION.md「好效果」）。
