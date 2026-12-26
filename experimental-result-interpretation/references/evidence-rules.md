# 证据、阈值与诚实性规则

## 1. Locator 规范

每条结论、每条支持/排除证据、每条复核动作都要带 `locator`，至少包含下列一项并尽量精确到最小粒度：

| 材料 | locator 字段 |
|-|-|
| CSV / TSV / 表格 | `file`、`sheet`、`column`、`row` 或 `rows` |
| Excel 工作簿 | `file`、`sheet`（Sheet 名）、`column`（列字母或列名）、`row` |
| PDF / 文档 | `file`、`page`、`section` / `table` / `figure` |
| 图像 / 曲线图 | `file`、`figure`、`panel`、`curve_id` |
| 脚本 / 日志 | `file`、`line` 或 `section` |
| 输入契约 | `file`（`case.json`）、`field` |

`locator` 中出现的 `file` 必须是 `/input` 下真实存在的文件名（或 `case.json` / `task.md`），不得引用不存在的材料。

## 2. 阈值规则

1. 案例 `case.json` 或任务说明给出阈值、接受范围或判据时**优先采用**，并把来源记入 `thresholds.provided`。
2. 未给出时使用事实层默认稳健规则：异常 = `|robust_z| ≥ 3.5`（σ = 1.4826×MAD，MAD=0 时回退标准差）**且/或**越出 `[Q1 − 1.5×IQR, Q3 + 1.5×IQR]`；平台期 = 尾部斜率绝对值 ≤ 0.1×MAD。
3. 阈值必须与结论一同落盘，供他人复算；不得在结论中写"明显偏离"而不给数值和规则。
4. 材料中的单位、方法与阈值歧义必须**原样保留**并列为 `needs_confirmation`，不替作者抹平或擅自换算。

## 3. 支持与排除并列规则

- 每个原因候选至少 1 条 `support_evidence`（带 locator）和 1 条 `refuting_evidence`（带 locator）；若确实无排除证据，写 `exclusion_status` 解释为何暂不能排除，并说明需要哪份材料。
- 排除证据不是客套话，而是真能削弱该候选的事实：同批次其他点正常、对照无变化、日志时间不吻合、重复数不足等。
- 按 `strong → moderate → weak` 排序；证据强度升级必须有新的 E1 材料证据，不能只因为文字写得更肯定。
- 明确写 `correlation_not_causation`：统计关联只是线索，机理需对照实验或日志证据分离。

## 4. 异常处置与状态诚实性

| 情况 | 必须落盘的处置 |
|-|-|
| 缺失值 | `data_quality.missing_values` 含文件/列/数量，不填补 |
| 单位冲突 | `data_quality.unit_conflict` 含 token 与文件，列入待确认 |
| 重复数 < 3 | `data_quality.insufficient_replicates` 含组名与 n，原因强度不得为 strong |
| 对照缺失 | `data_quality.control_missing=true`，结论按统计基线表述 |
| 端点聚集 / 饱和 | `data_quality.saturation_or_range` 含行号，建议重测而非断言机理 |
| 结论冲突 | `uncertainty.conflicts` 与 `routing.conflicts` 并列双方证据 |
| PDF / 图像不可读 | `material_unreadable` + 使用 pdf-text / ocr 后的真实读取记录 |

`status=complete` 只允许在五段均被真实材料支撑、审计零 issue、无 `pending` 占位时使用；否则用 `partial` 并在 `uncertainty` 写明限制。`blocked` 用于无法读取真实数据。

## 5. 禁止事项

- 不得把事实层的 `testable_leads` 直接复制为原因结论；
- 不得编造湿实验读数、重复数、日志内容、参考范围或机理；
- 不得提交正式案例答案、白板或平台分数；
- 不得写账号凭证或 API Key；
- 不得因领域标签而假设文件内容（以实际读取为准）。
