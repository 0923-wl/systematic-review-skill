# Experimental Result Interpretation & Anomaly Attribution Skill v4.0

一个可被 Agent 调用的实验结果判读 Skill。把真实读数、曲线、工作簿、图谱与日志，解释成**趋势 / 异常点 / 可能原因 / 复核步骤 / 后续实验建议**五段可复算结论。

核心分工：**机器算事实，Agent 做判断**。确定性脚本只读真实文件、产出可复算的 E1/E2 事实和待检线索（`lead_not_conclusion`）；科学原因、复核与后续实验必须由 Agent 读取论文、工作簿、脚本、日志后依据证据形成。

## 快速开始

1. 平台将本目录安装为 Skill（`/skills/weekly-skill`）。
2. 第 1 步：`python3 /skills/weekly-skill/scripts/interp_facts.py --case /input/case.json --input-dir /input --work /app/work --output /app/output`（先落盘 `facts.json` 与五段齐全、原因诚实标为 weak 的保底 `result.json`）。
3. 第 2 步：按 `facts.json.materials_to_read_by_agent` 与 `SKILL.md` 亲自读真实材料，把骨架中 `weak` 的待检原因按材料证据升级为 moderate/strong、补上真实 locator，或依据反证排除。
4. 第 3 步：`python3 /skills/weekly-skill/scripts/interp_validate.py audit ...` 与 `verify-output ...`，按 `issues` 最多修订 3 轮，直到 `output-check.json.ok=true`。

## 文件结构

```
SKILL.md                     入口：触发词、三步流程、五段完成标准、异常处理、自检
SUBMISSION.md                好任务 / 好作品 / 好效果
GITHUB_URL.txt               公开作品链接（第一行）
scripts/
  interp_facts.py            只读事实层：表格/XLSX/JSON 解析 + 稳健阈值 + 行级异常 + 配对比较
  interp_validate.py         证据链审计与输出契约校验
references/
  judging-playbook.md        判读作战手册（五个突破方向的操作方法与正反例）
  evidence-rules.md          E1-E4 分级、locator、阈值、支持/排除、诚实性规则
  data-formats.md            支持格式、列角色、Excel/曲线/配对注意、输出契约
templates/
  result-template.json       结果模板（result 主字段与五段同源）
  verification-checklist.md  复核清单模板
  review-sheet.md            评分维度自检表
examples/                    最小接口示例（明确非官方案例答案）
tests/test_interp.py         回归测试
```

## 运行测试

```bash
python3 tests/test_interp.py
```

## 设计原则

- 先落盘合法结果，再逐步改进；失败时保持诚实的部分结果，不塞模板伪答案。
- E1（原始出处）/ E2（确定性计算）/ E3（材料支撑的原因假设）/ E4（待确认）全程分开标注。
- `testable_leads` 只是待检线索，不得直接复制成原因结论；每条原因必须同时有支持与排除证据及定位。
- `status=complete` 仅在五段均有真实材料证据、审计零 issue、无 `pending` 占位时使用；否则 `partial` 且写明限制。
- 不把固定案例名称、结论或答案写进 Skill；一切判断来自运行时读取的真实文件。
- 案例给定阈值优先，默认稳健双阈值（MAD z≥3.5 + IQR×1.5）随结论落盘，供他人复算。
- 异常绑定到样本/批次/通道/孔位/时间点与精确行号；复核动作可执行，拒绝"检查数据质量"式空话。
- 不编造平台分数、白板答案、湿实验数据或凭证。
