# 输出契约字段定义

`result.json` 必须保留 `case.json.output_contract.fields` 的全部字段（原键名不改），并至少提供下述判读字段。字段名compatible别名同时给出，便于不同评审脚本读取。

## 标识与状态

| 字段 | 类型 | 定义 |
|-|-|-|
| `case_id` | string | 与 `/input/case.json` 完全一致 |
| `status` | enum | `complete` / `partial` / `blocked` |
| `valid` | bool | 是否形成了可复核的判读结论 |
| `routing` | object | `status`、`reason`、`conflicts`、`output_contract_fields` |

## 契约主字段（`result`）

`case.json.output_contract.fields` 中的主字段（通常是 `result`，也可能是 `interpretation`/`conclusion`/`answer`/`output`）**必须填充完整判读对象**，禁止留空 `{}` 或 `{"state":"pending_fill"}`。其值为五段结论 + `summary` + `six_elements` + `data_quality` + `thresholds`。审计器 `contract_main_field_populated`、`contract_main_has_five_segments` 会拦截空主字段。

## 五段结论（`five_segments`，别名 `interpretation`）

| 字段 | 内容 |
|-|-|
| `trend[]` | `claim`、`interval`、`baseline`、`fit`、`threshold`、`locator` |
| `anomaly_points[]` | `object{file,sheet,column,row,batch_or_channel}`、`degree{robust_z,relative_deviation,absolute_deviation}`、`threshold`、`locator{file,sheet,column,row,rows:[row]}`（须精确到行） |
| `possible_causes[]` | `id`、`label`、`evidence_strength`、`support_evidence[]`、`refuting_evidence[]`、`testability`、`correlation_not_causation`、`status` |
| `verification_steps[]` | `id`、`priority`、`checks[]{action,target_file,sheet,column,rows,expected,executable}` |
| `followup_experiments[]` | `id`、`change`、`addresses[]`、`expected`、`priority` |

## 证据与要素

| 字段 | 内容 |
|-|-|
| `evidence[]` / `sources[]` | `source`、`locator`（异常证据精确到行）、`claim`、`kind`、`version` |
| `six_elements` | `hypothesis_and_variables`、`controls`、`equipment_and_material_batches`、`time_and_cost`、`parameter_ranges`、`risk_and_anomaly` |
| `data_quality` | `missing_values[]`、`unit_conflict[]`、`insufficient_replicates[]`、`control_missing`、`saturation_or_range[]`、`conflicts[]`、`dimension_missing[]` |
| `thresholds` | `source`（`default_rule`/`case_provided`）、`mad_z`、`iqr_k`、`provided[]` |
| `innovation_evidence` | `anomaly_dimension_binding`、`robust_dual_threshold`、`cause_ranking`、`executable_checklist`、`exception_awareness`、`coverage` |
| `group_comparisons[]` | 双分组维度配对比较：`measure`、`factor_a`、`factor_b`、`levels[]`、`median_difference`、`direction_consistency`、`per_stratum[]`、`deviant_strata[]` |
| `uncertainty` | `unresolved[]`、`assumptions[]`、`needs_confirmation[]`、`conflicts[]`、`data_quality_flags` |
| `changes[]` | `from`、`to`、`reason`、`evidence`、`impact_on_scope` |

## locator 约定

```json
{"file": "/input/.../workbook.xlsx", "sheet": "Sheet1",
 "column": "OD600", "rows": [4, 7, 12],
 "page": 3, "figure": "Fig.2"}
```

- 文件用输入目录下的真实相对/绝对路径；不要写"数据文件"这类泛称。
- 表格必须给 sheet 与列；文本/论文给页码、章节、表名或图号。
- 版本写 `as-provided` 或材料中的真实版本号；不得虚构版本。

## 状态判定

- `complete`：五段齐全、证据定位完整、契约主字段已填充、无审计 issue；未决科学判断列在 `uncertainty.needs_confirmation`（属正常科研边界，不算未完成）。
- `partial`：形成了部分结论，但存在五段缺失、审计 issue 或关键字段未填。
- `blocked`：无法读取任何真实数据，或输入材料根本缺失。

部分结果必须写清限制；不得把 `partial` 包装成 `complete`。
