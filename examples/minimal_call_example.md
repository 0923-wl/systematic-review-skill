# 最小调用示例（示例性质说明）

> 本文件演示一次完整调用的输入、调用方式与输出形态。**所有输出均为示意（标注【示例】），不代表任何正式案例的真实结果。**

## 1. 示例输入

见 `examples/example_case_input.json`（case_id: EXAMPLE-DEMO-001，3 条题录、2 篇全文，演示"全文不可得"场景）。

## 2. 调用方式

Agent 在评测环境中加载本 Skill 后：

```
读 /input/case.json 与 /input/task.md
→ 阶段 1：问题拆解 + 检索式 → 01_search_strategy.md
→ 阶段 2：纳排标准 + 题录级/全文级两轮筛选 → 03_criteria.md、04_screening_log.csv、04_prisma_counts.md
→ 阶段 3：质量评价 → 05_quality.csv、05_quality.md
→ 阶段 4：证据表 + 综述 → 06_evidence_table.csv、06_review.md
→ 阶段 5：复制产物到 /app/output/ → build_result.py 生成 result.json
```

## 3. 示意执行轨迹（【示例】）

- 阶段1 检索式：`("XX material" OR "XX compound") AND ("zinc-ion batter*" OR "aqueous zinc") AND ("cathode" OR "positive electrode")`，字段：标题/摘要/关键词；时间 2020-2025；意图：要素1限定材料，要素2限定电池体系，要素3限定电极角色；语法适配注明 WoS `TS=(...)`。【示例】
- 阶段2 纳排标准 v1.0：INC-01 研究对象为水系锌离子电池正极；EXC-01 非电池应用（如催化）；EXC-02 非正极部件；EXC-03 超出时间范围。【示例】
- 阶段2 两轮筛选：识别 3 → 去重 3 → 题录级排除 1（S002，EXC-02）→ 全文级排除 1（S003，EXC-01，依据 p.2 第1段）→ 纳入 1（S001）。每条两次独立判定，无分歧。【示例】
- 阶段3 质量评价：S001 六维判断 D1-D4 满足、D5 部分满足、D6 满足 → 等级 A；依据位置：p.4 第2段。【示例】
- 阶段4 证据表：E01 → S001，main_findings="0.5A/g 下循环 500 圈容量保持 82%"，evidence_location="S001:p.4§第2段"，quality_grade=A。【示例】
- 阶段4 综述：结论"XX 材料在 0.5A/g 下循环 500 圈容量保持 82% [E01]【事实】"；冲突证据：无（仅 1 篇纳入）；研究空白：倍率性能与全电池验证缺失【推断】。【示例】
- 阶段5 自查：E01 回链到 S001:p.4§第2段，E01 在证据表、S001 在纳入集，三条标注齐全，PRISMA 可重算——全部就地确认，无悬空回链。【示例】

## 4. 示意输出 result.json（【示例】）

```json
{
  "case_id": "EXAMPLE-DEMO-001",
  "status": "completed",
  "result": {
    "summary": "纳入 1 项研究：XX 材料用于水系锌离子电池正极在 0.5A/g 下循环 500 圈容量保持 82%（质量等级 A）。证据量不足以支撑倍率与全电池结论。【示例】",
    "included_count": 1,
    "main_findings": ["XX 正极 500 圈容量保持 82% [E01]【示例】"]
  },
  "outputs": {
    "review_report": "/app/output/review_report.md",
    "screening_log": "/app/output/screening_log.csv",
    "evidence_table": "/app/output/evidence_table.csv"
  },
  "uncertainty": [
    "材料缺失：S002 全文不可得，未进入质量评价【示例】",
    "无法判断：材料未覆盖倍率性能证据【示例】"
  ],
  "change_records": [],
  "notes": "示意输出，仅说明接口形态。【示例】"
}
```

## 5. 该示例展示的要点

- 全文不可得 → 规范排除并写入不确定性（异常处理）；
- 每条论断有 `[E##]` 回链与类型标注（事实/推断/无法确定）；
- PRISMA 数字（3→3→1 排除→1 排除→1 纳入）与筛选日志一致；
- result.json 覆盖 output_contract 三个字段 + 标准信封字段。
