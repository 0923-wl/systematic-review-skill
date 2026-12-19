# 证据分级、异常处理与安全边界

## 证据分级

| 级别 | 来源 | 允许写法 |
|-|-|-|
| E1 原始事实 | 原始数据单元格、设备日志、材料原文 | 直接陈述并给 locator |
| E2 计算结果 | 由 E1 按公开规则计算 | 写 rule、inputs、result 与阈值来源，他人可复算 |
| E3 设计假设 | 为判读引入的统计或实验假设 | 标 assumption，说明影响范围 |
| E4 待确认 | 材料未给出或歧义未消 | 标 needs_confirmation，不得写成事实 |

只由 E3 或 E4 支撑的结论必须降级为 weak 或 partial。E2 证据卡必须写 derivation，不写自分类标签。

## 相关不等于因果

每条原因候选给 confounder（具体混杂项）与 discriminating_test（能区分的判别实验）。排除证据只有两种合法形态：带真实 locator 的已查证据；只有 claim 与 not_yet_excluded 状态、不带 locator 的未排除项。禁止为通过审计伪造指向不存在 field 的定位。

## 六类异常处置

| 情况 | 处置 | 落点 |
|-|-|-|
| 缺失或空单元格 | 记 count 与 locator，不补造数值 | uncertainty.data_quality.missing_values |
| 单位不一致 | 记 tokens 与各自定位，不擅自换算 | uncertainty.data_quality.unit_conflict |
| 重复不足 | 结论强度降级为 weak | uncertainty.data_quality.insufficient_replicates |
| 对照缺失 | 按统计基线表述，状态 partial | control_missing 三态：declared、absent_schema、not_applicable |
| 超量程或饱和 | 端点聚集作疑点，建议重测 | uncertainty.data_quality.saturation_or_range |
| 结论冲突 | 双方 locator 并列，增加消解动作 | routing.conflicts |

PDF 未解析写 pdf_needs_text_tool，图片写图号与峰位但不得虚构数值；材料与标签不符时以实际文件为准。

## 红线

不根据领域标签补造读数、批次、重复数或湿实验结果；不虚构平台分数、白板或任何基线对照结果；不写账号、令牌或凭证；不提交二进制、符号链接；不把未经确认的建议写成可执行事实；不写死任何真实案例名称。
