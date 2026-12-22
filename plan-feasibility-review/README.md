# Feasibility Review — 实验方案资源与风险可行性审查 Skill

一个可被 Agent 调用的 Skill + 一套确定性 Python 工具链（`feasibility_review.py`，仅标准库）。它把一个实验方案审查成**能执行的结论**，而不仅是"建议清单"。

## 解决什么问题

实验方案纸面上常说得通，但能不能开工取决于设备是否到位、货期/排期、样本量、参数容差、异常处置和伦理审批。现有 Agent 往往只评技术合理性、把"没写"当"满足"、时间成本靠感觉、结论停在"建议进一步确认"。本 Skill 把这些约束逐条对上原文与清单，产出可复核、可比较、可执行的审查结果。

## 核心能力

- **七类 + 判读标准逐项审查**：假设与变量、对照组、设备材料、时间成本、参数范围、风险与异常、伦理与安全、判读标准——18 个原子检查项，每项带判定词、判据来源、原文定位、影响与行动。
- **逐字证据落地（v2）**：每项自动从方案原文提取 `evidence_quote` + `evidence_locator`，`verifiable=true`；`evidence_coverage` 报告覆盖率，换人复跑可逐条核对。
- **"未写≠满足"**：五值判定词表把"缺失(not_stated)"与"满足(satisfied)"严格分开。
- **逐条硬约束台账（v3）**：每条硬阈值给 value/limit/unit/带符号余量/decision/source，负 margin 直接判硬阻塞、unknown 不冒充通过；硬可行性优先。
- **样本核算 + 确认项绑定（v3）**：独立重复与技术读数分开（groups×per_group+controls）；确认项绑定到受影响步骤并写清解除条件。
- **四态资源核验**：已具备 / 可外协 / 需采购 / 不具备；"需采购"是货期条件、"不具备"是硬阻塞，绝不混同。
- **可解释时间样本估算**：设备占用/人工/等待/检测周转分解，逐步求和与硬阈值核对。
- **风险与伦理路径**：失败模式→判据→处置→降级→替代→转人工；伦理审批级别/材料/时长，未确认不冒充已批准。
- **证据分类 + 失败见证（v3）**：证据台账按 source_fact/assumption/calculation/confirmation 分类并标注提取不确定性；阻塞时给 `infeasibility_witness`（具体失败点+约束，声明非科学绝对不可行）。
- **可执行结论**：feasible / conditional / blocked，顶层直接给 decision/feasibility/recommended_plan/rejection_reasons；条件与阻塞逐条写清，多候选按固定规则排序并说明推荐与淘汰理由。
- **输出契约**：result.json 保留原 output_contract 全部字段，verify-output 强制顶层结论一致 + 证据可复核。

## 目录

```
SKILL.md                        Agent 入口（用途/调用/输入输出/异常处理）
scripts/feasibility_review.py   确定性审查工具（14 个子命令）
references/                     检查项、四态、时间风险伦理、输出契约、工作流、硬约束台账
examples/case.example.json      输入示例（3 个版本化候选方案）
examples/task.example.md        任务示例（接口演示，非官方案例）
examples/review.example.json    输出示意（示例，非官方答案）
tests/test_feasibility_review.py 25 项回归测试
```

## 快速开始

```bash
# 全流程
python3 scripts/feasibility_review.py all \
  --case examples/case.example.json --work /tmp/work --output /tmp/out
# 校验
python3 scripts/feasibility_review.py verify-output \
  --output /tmp/out --case examples/case.example.json
# 测试
python3 -B -m unittest discover -s tests -v
```

## 设计原则

1. 事实、计算结果、设计假设、待确认项分别标注；
2. 资源/价格/预约来自组织方情景合同，不是真实报价或已获审批；
3. 每条判断可定位、可复核；同一输入必得同一输出（确定性）；
4. 不编造正式案例答案、白板或平台分数。

版本：见脚本 `VERSION`。GitHub 公开链接见 `GITHUB_URL.txt`。
