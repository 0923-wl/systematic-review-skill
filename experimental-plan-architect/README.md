# Experimental Plan Architect

面向「实验方案生成与优化」挑战的 Skill。它把研究目标、真实材料与资源合同连接成一份可排期、可执行、可复核的实验方案，并用标准库 Python 工具做确定性审计。

## 目录

```text
SKILL.md                        Agent 工作流入口
SUBMISSION.md                   挑战提交说明
GITHUB_URL.txt                  公开作品链接
README.md                       本文件
scripts/plan_audit.py           审计、预检、修订搜索、输出验证
references/                     输出契约、校验规则、工作流、证据边界
examples/                       最小接口示例（不是正式案例答案）
tests/test_plan_audit.py        7 项回归测试
```

## 快速开始

```bash
python3 scripts/plan_audit.py preflight --case /input/case.json --task /input/task.md --work /app/work
python3 scripts/plan_audit.py audit --case /input/case.json --plan /app/work/plan.json --work /app/work --output /app/output
python3 scripts/plan_audit.py verify-output --output /app/output --case /input/case.json
python3 -B -m unittest discover -s tests -v
```

脚本只使用 Python 3.10+ 标准库，无需安装依赖或 API Key。

## 设计要点

1. **源材料驱动**：先读取实际 `case.json`、`task.md`、论文/合同/表格；PDF 等由 Agent 工具真实解析，证据必须可定位到页码、表号或字段。
2. **六要素强制**：假设、变量、对照、步骤、参数、资源、风险逐一检查；变量有操作定义和单位，对照写明排除的混杂，风险有判据、止损点和替代路径。
3. **算术与合同重算**：从步骤级成本/时长重新求和，和声明值、预算、时间上限、预约窗口、设备容量、依赖关系、截止时间逐项核对。
4. **有限域修订搜索**：在案例给定参数域内穷举，先满足硬约束，再按目标优先级比较；修订优先选择改动字段数最少的点。
5. **公平候选比较**：同一审计器评估生成方案和所有候选版本，保留胜出理由与失败原因。
6. **诚实状态**：无法确认的安全、伦理、设备与专家项进入 `routing.needs_confirmation`；硬约束冲突写 `partial` 或 `blocked`，不伪造平台分数或科学结论。
7. **输出契约自洽**：`result.json` 保留原 `output_contract` 字段，且 `status` 与审计 issues 一致。

## 与已有公开作品的差异

- 常见实验规划 Skill 生成结构较完整，但对候选方案、采购/排期和原方案修订的确定性检查较弱。本作品把生成和审计放在同一闭环，并把 issues 直接映射回方案字段。
- 独立的验证工具通常只做有限域搜索或排期审核。本作品保留这些能力，同时增加证据定位、对照目的、风险止损、确认项、修订轨迹和输出契约检查。
- 本作品不把示例值写成科学事实，也不把条件性最优写成普适结论。

## 能力边界

本 Skill 验证的是方案结构、声明模型算术、证据定位和显式排期。它不证明科学假设为真，不判断单位物理意义，不预测未测响应，也不替代安全、伦理或专家审批。

示例中的数字均为接口演示，不代表真实厂商报价、已批准实验或正式测试答案。
