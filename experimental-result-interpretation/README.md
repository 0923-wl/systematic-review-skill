# Experimental Result Interpretation & Anomaly Attribution Skill v2.0

一个可被 Agent 调用的实验结果判读 Skill。把真实读数、曲线、图谱与日志，转换成**趋势 / 异常点 / 可能原因 / 复核步骤 / 后续实验建议**五段可复算结论。

## 快速开始

1. 将本目录安装为 Skill（平台会放到 `/skills/weekly-skill`）。
2. 按 `SKILL.md` 的硬性顺序执行两个脚本：`scripts/interp_bootstrap.py`、`scripts/interp_audit.py`。
3. 用真实材料补足科学解释，最多 3 轮修订。
4. 运行 `interp_audit.py verify-output`，确认 `output-check.json.ok=true`。

## v2.0 相对 v1.0 的关键修复

- **契约主字段 `result` 从空 `{}` 改为完整判读对象**——上一版最可能的静默失分点。
- 修复分组数据触发的 `KeyError` 崩溃（单位换算检测取错层级），避免真实案例零产物。
- 异常定位精确到行；排除证据也带定位；`status=complete` 语义与未决项分离。
- 新增配对比较（5 split × 2 estimator）、数据质量六类标志、创新证据字段。
- Excel 列字母支持 AA/AZ 以后，不再因 `chr(65+i)` 越界。

## 文件结构

```
SKILL.md                     入口：触发词、工作流、输入输出、异常处理、自检
SUBMISSION.md                好任务 / 好作品 / 好效果
GITHUB_URL.txt               公开作品链接（第一行）
scripts/
  interp_bootstrap.py        确定性判读：真实文件解析 + 统计 + 五段初稿
  interp_audit.py            评分维度对齐的审计与输出校验
references/
  interpretation-rules.md    判读规则（趋势/异常/原因/复核/后续）
  validation-rules.md        审计规则与最小修订纪律
  output-contract.md         输出字段与 locator 约定
  evidence-and-safety.md     证据分级、安全边界、冲突处理
  data-formats.md            数据形态与读取约定
templates/
  result-template.json       结果模板
  verification-checklist.md  复核清单模板
  review-sheet.md            评分维度评审表
examples/                    最小接口示例（明确非官方案例答案）
tests/test_interp.py         10 项回归测试
```

## 运行测试

```bash
python3 tests/test_interp.py
```

## 设计原则

- 先落盘合法结果，再逐步改进；失败时保持诚实的部分结果。
- 只读真实输入；标签与内容不符时以文件为准。
- 每条结论可回指文件、字段、行号、阈值与版本。
- 原因候选按证据强度排序，支持与排除证据并列，不把相关写成因果。
- 复核动作可执行，拒绝"检查数据质量"式空话。
- 不编造平台分数、白板答案、湿实验数据或凭证。
