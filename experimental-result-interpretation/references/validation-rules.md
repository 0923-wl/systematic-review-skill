# 审计规则与最小修订

审计器 `interp_audit.py audit` 输出 `audit.json` 与 `validation.json`。`issue` 影响 `status=complete`；`warning` 记录但不阻断交付。退出码 2 表示"有 issue 但产物已生成"，必须继续修订而非停手。

## 逐项规则

| 检查键 | 失败条件 | 最小修订 |
|-|-|-|
| `case_id_match` | 结果 case_id 与 case.json 不一致 | 用 case.json 原值覆盖 |
| `output_contract_preserved` | 原 `output_contract.fields` 有缺失 | 从 case.json 重新补齐字段键 |
| `contract_main_field_populated` | 契约主字段 `result` 为空或 `pending_fill` | 用 `five_segments` + summary 填充，禁止空对象 |
| `contract_main_has_five_segments` | 主字段缺五段键 | 从 `five_segments` 复制五段 |
| `status_honest` | status 非 complete/partial/blocked | 改为 partial |
| `segment_*_filled` | 五段任一段为空 | 从真实数据补写，禁止占位文本 |
| `trend_has_interval_baseline_fit` | 趋势缺区间/基线/拟合/定位 | 补 `interval`、`baseline`、`fit`、`locator` |
| `anomaly_located_and_quantified` | 异常缺对象/偏离/阈值 | 补 `object`、`degree`、`threshold` |
| `anomaly_row_level_locator` | 定位只到整列、无精确行号 | 补 `locator.row` 与 `locator.rows:[row]` |
| `causes_ranked_with_support_refute` | 原因缺字段或支持证据无定位 | 补证据 locator，缺失的写空数组并说明 |
| `refuting_evidence_located` | 排除证据为纯字符串或无定位 | 转成对象并补 locator，标 `not_yet_excluded` |
| `data_quality_declared` | 缺六类异常标志 | 补 `data_quality` 六键 |
| `innovation_evidence_declared` | 缺创新能力证据 | 补 `innovation_evidence` |
| `causes_sorted_by_evidence` | 强度顺序非 strong→moderate→weak | 按 strong/moderate/weak 排序 |
| `verification_steps_executable` | 出现占位动作或无可判定预期 | 改为具体文件/字段/行号 + expected |
| `followups_tied_to_causes` | 后续实验未指向原因 id | 补 `addresses` |
| `six_element_*` | 六类要素缺项 | 补节；无数据写 `not_provided` |
| `evidence_has_source_locator` | 证据缺 source 或 locator | 补真实文件路径与定位 |
| `uncertainty_declared` | 无不确定性字段 | 补 unresolved / assumptions / needs_confirmation |
| `no_fabricated_scores_or_secrets` | 出现平台分数/白板/凭证字样 | 删除并改为真实记录 |
| `complete_requires_all_segments` | status=complete 但段缺失 | 降为 partial |

## 修订纪律

1. 只改必要字段，保留其余原始内容。
2. 每次修订写一条 `changes[]`：`from`、`to`、`reason`、`evidence`、`impact_on_scope`。
3. 最多 3 轮；仍有 issue 时保持 `partial` 并在 `routing.reason` 说明。
4. 不得为了通过审计而删除对照、降低异常强度或编造证据。
5. 审计 exit 2 时 `validation.json` 已写入，是有效产物，不要丢弃。

## verify-output

`interp_audit.py verify-output` 检查 `/app/output/result.json` 存在、UTF-8 可读、对象类型正确、`case_id` 匹配、原契约字段齐备、status 合法。输出 `output-check.json`，`ok=true` 为最终门槛。
