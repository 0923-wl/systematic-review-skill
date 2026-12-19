# 审计规则与最小修订

audit 输出 audit.json 与 validation.json。issue 阻断 complete，warning 记录但不阻断；退出码 2 表示有 issue 但产物已生成，必须继续修订而非停手。

## 检查键到最小修订

| 检查键 | 失败条件 | 最小修订 |
|-|-|-|
| case_id_match | 与输入不一致 | 用输入原值覆盖 |
| output_contract_preserved | 原契约字段缺失 | 从 case.json 补齐键 |
| contract_main_field_populated | 主字段空或 pending_fill | 用五段与摘要填充 |
| contract_main_has_five_segments | 主字段缺五段 | 从五段同源复制 |
| segment_*_filled | 任一段为空 | 从真实数据补写，禁占位文本 |
| summary_five_locator_sentences | 摘要不是五句带指针 | 按 trend、anomaly、cause、verification、followup 补句 |
| evidence_cards_complete | 缺 locator、basis 或 derivation | 补证据卡槽位，不用自分类标签 |
| trend_has_interval_baseline_fit_threshold | 缺区间、基线、拟合或阈值来源 | 补四要素与阈值来源 |
| anomaly_located_and_quantified | 缺对象、偏离或阈值 | 补 degree 与行级 locator |
| anomaly_row_level_locator | 只定位整列 | 补 locator.row 与 rows |
| causes_ranked_with_support_refute | 缺字段或支持证据无定位 | 补候选字段与定位 |
| causes_sorted_by_evidence | 强度顺序错 | 按 strong、moderate、weak 排序 |
| refuting_evidence_honest | 写成已排除却无定位 | 改 not_yet_excluded 并去掉伪 locator |
| no_fake_locator | locator 文件不存在或 field 为占位 | 指向真实文件与行，或留空并标待确认 |
| verification_steps_executable | 占位动作或无可判定预期 | 给具体文件、字段、行号与 expected |
| followups_tied_to_causes | 未指向原因 id | 补 addresses |
| data_quality_six_flags | 六标志不全或位置重复 | 只在 uncertainty.data_quality 保留一份 |
| reproducibility_declared | 哈希或命令缺失 | 用脚本重算 canonical_sha256 |
| no_fabricated_scores_or_secrets | 出现分数、白板或凭证字样 | 删除并改为真实记录 |
| complete_requires_all_segments | 状态升级但段缺失 | 降为 partial |

## 修订纪律

只改必要字段；每条修订写 changes（from、to、reason、evidence、impact_on_scope）；最多重试一次补丁；有 issue 时保持 partial 并在 routing.reason 写明未过闸门。不得为通过审计删除对照、降低异常强度或编造证据。

## refine 的 schema 闸门

补丁必须是 UTF-8 JSON 对象且不超过 2048 字节；status_request 与 evidence_strength 取枚举值；分段项必须带已存在的 id；白名单外字段忽略并记 warning；six_elements 中新增的 evidence.locator 必须指向真实文件。任一硬性条件失败：写 patch-error.json，保留 bootstrap 已落盘的合法 partial，退出码 2。

## 语义字段数值白名单（硬性接口契约）

模型只能引用脚本已产出的数据。合并前对 claim、interpretation、correlation_not_causation、note、expected、action、change、declared、relevance、confounder、discriminating_test 等语义文本做字面量校验：

- 合法值集合来自 analysis.json 中全部数值：原始单元格值、统计量与拟合值、行号、阈值、组级偏移、配对差、derivation 的 inputs/result。
- 判定口径：带百分号的数值与带小数点的数值必须在合法值集合中；纯整数放行，避免误伤规则编号、年份与序号。合法表述如"相关不等于因果""按同一阈值复算"无数值，不受影响。
- 命中红线词（自评增益、对照分数、白板、基准分数等）或集合外数值时，丢弃该字段、不合并进 result.json，写入 patch-error.json 的 rejected_fields，并在 validation.json 记 issue；状态保持 partial，不得升级 complete。
- refine 的 g6 还会读取既有 output-check.json：若其 ok=false，同样禁止升级；verify-output 若判 ok=false 且当前 status=complete，会把状态回退为 partial 并写 changes 记录。
