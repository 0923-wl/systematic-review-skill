# 创新点识别与可行性判断规则

## 创新四分类（逐条判定，不得混用）

| 类型 | 判定内容 | 容易被误判的情形 |
|-|-|-|
| `method` 方法创新 | 新算法、新模型结构、新流程或新机制，且与近邻工作有可核验差异 | 把已有基线的参数/实现变体当新方法 |
| `data` 数据创新 | 新数据集、新标注体系、新采集协议 | 仅换了数据子集或时间窗 |
| `application_transfer` 场景迁移 | 将已有方法用于新场景、新领域 | 把迁移说成理论或方法创新 |
| `conclusion_revision` 结论修正 | 用新证据反驳、修正或重新界定已有结论 | 没有逐字对照原结论就宣称修正 |

## 覆盖判定

每条创新声明必须给出 `coverage_status`，只允许以下三种：

1. `covered_by_provided_material`：有近邻工作逐字支持，列 `covered_by[]` 与 locator；
2. `possibly_covered_by_provided_material`：存在词项/维度重叠但需 Agent 读全文确认；
3. `not_covered_in_provided_corpus_only`：仅在本语料范围内未发现，**必须附范围限定语**。

`undetermined` 只允许出现在创新类型无法从材料判定时，并写在 `uncertainty` 中。

## 可行性五前提台账

| 维度 | 核查内容 |
|-|-|
| `data` 数据 | 数据是否存在、样本量、标注、获取条件 |
| `compute` 算力 | GPU/CPU、显存、机时与预算 |
| `experimental_conditions` 实验条件 | 设备、试剂、平台、权限、SOP |
| `time_window` 时间窗口 | 周期、截止、等待与周转时间 |
| `personnel` 人员能力 | 团队规模、技能、培训与外协 |

每条前提状态只能是：

- `stated_with_source`：有材料来源与逐字引文；
- `assumption_only`：仅作为假设给出，必须写入 `conditions`；
- `not_stated_in_materials`：材料未提供，**绝不视为已满足**；
- `conflicting`：不同材料矛盾，须说明取舍。

顶层 `conditional_verdict` 必须同时给 `conditions[]`（解除前提的条件）与 `failure_risks[]`（前提不成立时的失败模式）。只给笼统可行性口号会被审计器拦截。
