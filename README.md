# systematic-literature-review Skill — 使用与方法说明

一句话：把一个研究问题变成一条**别人能复跑**的系统性文献综述流程，产出带证据回链、可逐条复核的结构化结果。

## 目录结构

```
systematic-review-skill/
├── SKILL.md                 # Skill 本体：触发条件、七阶段流程、预算、异常处理、自检清单
├── README.md                # 本文件
├── SUBMISSION.md            # 提交说明（好任务/好作品/好效果）
├── GITHUB_URL.txt           # GitHub 公开链接（提交前替换为真实地址）
├── templates/               # 七阶段产物模板
│   ├── search_strategy_template.md              # 阶段1：检索式（数据库/字段/布尔/同义词/限制/逐段意图）
│   ├── inclusion_exclusion_criteria_template.md # 阶段3：条款化纳排标准（编号/依据字段/优先级/版本化）
│   ├── screening_log_template.md                # 阶段4：两轮筛选记录 + PRISMA 重算规则
│   ├── quality_appraisal_rubric.md              # 阶段5：六维质量量表 + 等级影响规则
│   ├── evidence_table_template.md               # 阶段6：证据表（E## 回链锚点）
│   ├── review_report_template.md                # 阶段6：综述报告（论断回链/冲突证据/研究空白/不确定性）
│   └── runlog_template.md                       # 全程：版本、计数、修改记录
├── scripts/
│   ├── build_result.py      # 生成 /app/output/result.json（纯标准库）
│   └── validate_artifacts.py# 完成前自检（PRISMA 一致性/回链完整性/质量覆盖）
└── examples/
    ├── example_case_input.json  # 示例输入（标注为示例，非正式案例）
    └── minimal_call_example.md  # 最小调用示例（示意输出均标注为示例）
```

## 调用步骤（评测环境）

1. 平台把本 Skill 安装到 `/skills/weekly-skill/`，案例输入位于 `/input/case.json` 与 `/input/task.md`。
2. Agent 读取 SKILL.md，按阶段 0→7 执行；中间产物写 `/app/work/`，最终产物写 `/app/output/`。
3. 阶段 7 运行：`python3 /skills/weekly-skill/scripts/build_result.py` 生成 `result.json`。
4. （可选）运行 `python3 /skills/weekly-skill/scripts/validate_artifacts.py` 自检。

## 输入输出解释

- 输入：`case.json`（case_id、研究问题、材料清单、output_contract）、`task.md`（任务说明与约束）。
- 输出（/app/output/）：
  - `result.json`：结构化主结果。含 case_id、output_contract 全部字段、status、sources、uncertainty、change_records。
  - `review_report.md`：综述报告（论断以 [E##] 回链证据表）。
  - `search_strategy.md` / `screening_log.csv` / `prisma_counts.md` / `quality_appraisal.md` / `evidence_table.csv` / `runlog.md`：五个环节的复核证据链。

## 关键方法（对应五个突破方向）

1. **检索式**：PICO/SPIDER 拆解 + 逐段意图说明 + 字段/时间/语言限制，保证可重放。
2. **纳排标准**：INC/EXC 条款化、每条可判定、依据字段明确、排除优先、版本化管理（v1.0 起，修改必留痕）。
3. **筛选记录**：题录级 + 全文级两轮；双人模拟三次判定、分歧必标记；PRISMA 数字全部可从日志重算。
4. **质量评价**：六维量表逐维判定 + 依据位置；A/B/C/D 等级直接决定结论权重（C 降权、D 不用于结论）。
5. **可复核流程**：runlog 贯穿全程（版本、计数、人工修改），综述论断三分法标注（事实/推断/无法确定）。

## 适用场景与限制

- 适用：给定研究问题 + 题录/全文材料的系统筛选、综述、趋势分析、选题评估。
- 限制：不做单篇精读翻译、不做写作润色、不替代学术审查；联网检索能力受环境工具可用性约束；模型请求预算 64 次，超大体量题录会触发抽样降级（会如实声明）。

## 失败处理与自查

- 失败处理：见 SKILL.md 第 5 节异常处理表（检索为空/超时/全文不可得/条款冲突/证据矛盾/权限不足）。
- 自查：交付前运行 `validate_artifacts.py`，六项检查全过再提交；result.json 中 `status != completed` 时必须已在 `uncertainty` 说明。

## 依赖与版本

- 仅依赖 Python 3 标准库（两个脚本）。
- 可选使用环境预装工具：pdf-text-tool、pdf-render-tool、ocr-tool、browser-automation、office-renderer、latex-compiler（以 environment/resources.yaml 实际列表为准）。
- Skill 版本：1.0.0。模板与脚本同版本演进，修改记录见各文件头。
