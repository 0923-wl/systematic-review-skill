# 输出字段契约

## 路径

- 工作区：`/app/work`
- 最终输出：`/app/output`
- 平台主结果：`/app/output/result.json`
- Skill 安装路径：`/skills/weekly-skill`
- 审计脚本：`/skills/weekly-skill/scripts/plan_audit.py`
- 初稿脚本：`/skills/weekly-skill/scripts/plan_bootstrap.py`

## `result.json`

必须包含：

- `case_id`：来自 `/input/case.json`，不得改写。
- `status`：`complete` / `partial` / `blocked`。只有**所选方案** `issues == 0` 且有效时才能写 `complete`。
- `valid`：所选方案是否无 issue。
- `selected_plan`：生成方案或候选方案 ID。
- `selected_evaluation`：所选方案的 valid/issues/算术，防止生成初稿的 issue 误判胜者。
- `deliverables`：`plan.json`、`validation.json`、`comparison.csv`、`audit.json`、`bootstrap.json`。
- `counts`：issues、warnings、checks、steps、cost、duration_h。
- `routing`：
  - `uncertainty`：所有 warning 与显式假设。
  - `needs_confirmation`：安全、伦理、设备、专家确认项。
  - `conflicts`：预算、时间、容量、参数域冲突。
- `sources`：证据来源列表。
- `changes` / `revision_history`：逐项修改与原因。
- `experiment_plan`：完整方案。
- `audit` / `validation`：审计与候选比较结果。

如果 `case.json` 给出 `output_contract`，脚本会保留其所有一级字段，并把已知字段映射到实际产物；不得删除或改名。

## `plan.json` 最小结构

```json
{
  "case_id": "...",
  "goal": "...",
  "hypothesis": "...",
  "variables": [
    {"name":"X","kind":"independent","operational_definition":"...","unit":"...","measurement":"...","range":"...","evidence_refs":["E1"]}
  ],
  "steps": [
    {"index":0,"name":"...","equipment_id":"...","duration_h":2,"cost":100,"reagents":["..."],"parameters":{},"source_refs":["E2"]}
  ],
  "controls": [
    {"type":"positive","purpose":"排除检测体系无响应造成的假阴性","level_or_dose":"...","evidence_refs":["E3"]}
  ],
  "parameters": [
    {"name":"temperature","value":80,"unit":"C","min":80,"max":150,"source":"案例合同","basis":"设备手册","evidence_refs":["E4"]}
  ],
  "resources": {},
  "schedule": [
    {"task_id":"T1","resource_id":"incubator","start_h":0,"end_h":2,"depends_on":[]}
  ],
  "risks": [
    {"failure_mode":"污染","criterion":"阴性对照出现信号","action":"废弃该批并回溯","stop_loss":"停止该批","alternative":"重配试剂","evidence_refs":["E5"]}
  ],
  "sources": [{"id":"E1","source":"paper.pdf","locator":"p.3 Table 1","quote":"...","claim":"...","status":"observed_fact"}],
  "confirmations": {
    "safety": {"status":"needs_confirmation","owner":"PI"},
    "ethics": {"status":"not_applicable","reason":"..."},
    "equipment_availability": {"status":"needs_confirmation","owner":"平台"},
    "expert_review": {"status":"needs_confirmation","owner":"领域专家"}
  },
  "assumptions": [],
  "changes": []
}
```

## 证据条目

- `id`：稳定标识。
- `source`：实际文件名、URL 或案例合同名。
- `locator`：页码/表名/图号/章节/字段名。
- `quote`：观察事实的原文片段；计算结果可写 `derived` 并用 `status:"derived"`。
- `claim`：这条证据支持的具体判断。
- `status`：`observed_fact` / `derived` / `design_assumption` / `needs_confirmation`。

## 不要提交

- 不要把测试案例的正式答案写进 Skill 或 `SUBMISSION.md`。
- 不要把示例输出冒充正式案例结果。
- 不要写账号凭证、API Key 或私有路径。
- 不要提交 pdf/docx/pptx 等二进制文档作为提交包文本交付物。
