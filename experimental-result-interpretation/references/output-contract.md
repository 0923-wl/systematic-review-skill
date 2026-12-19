# 输出契约字段字典（唯一事实源）

result.json 保留 case.json 的 output_contract 全部原键与 case_id；未给出的字段不臆造。

## 顶层

| 字段 | 定义 |
|-|-|
| case_id / status / valid | 与输入一致；status 为 complete、partial 或 blocked |
| routing | status、reason、conflicts（冲突唯一位置）、output_contract_fields |
| result | 契约主字段，与五段同源：summary + metrics + 五段；绝不能留空 |
| five_segments | 同一份五段结论 |
| evidence / sources | 仅 primary_data 与 unparsed_material，不重复段内异常证据 |
| six_elements | 六类要素；缺项写 not_provided 或 needs_confirmation |
| uncertainty | unresolved、assumptions、needs_confirmation、data_quality（六标志唯一位置） |
| thresholds | source、mad_z、iqr_k、observed_keys、applied_from、reference |
| changes | from、to、reason、evidence、impact_on_scope |
| reproducibility | command、deterministic_fields、canonical_sha256、generated_by |

已移除的顶层别名：interpretation、innovation_evidence、group_comparisons、data_quality。配对比较并入趋势段的 paired_contrast。

## 五段与证据卡

每段每条结论带一个 evidence 对象：

```
evidence {
  locator   : {file, sheet, column, rows:[精确行号]}      # 数值结论必填
  derivation: {rule, inputs:{rows, values[<=20], ...}, result}  # 声称计算结果时必填
  threshold : {value, source, reference}                   # 阈值判定时必填
  basis     : E1 | E2 | E3 | E4
  caveat    : {confounder, discriminating_test}            # 仅原因候选必填
}
```

| 段 | 内容 |
|-|-|
| trend | claim、interval、baseline、fit、locator、evidence、可选 paired_contrast |
| anomaly_points | id、object{file,sheet,column,row,batch_or_channel}、degree、locator（行级）、evidence |
| possible_causes | id、label、evidence_strength、support_evidence、refuting_evidence、testability、correlation_not_causation、status、evidence.caveat |
| verification_steps | id、priority、checks[]{action,target_file,sheet,column,rows,expected,executable}、evidence |
| followup_experiments | id、change、addresses、expected、priority、evidence |

契约主字段的 summary 为五句带 locator 指针的中文短句：trend、anomaly、cause、verification、followup 各一句。

## locator 约定

文件写输入目录下的真实路径；表格给工作表与列；行号用 rows 数组精确到单元格；XLSX 多字母列另给 column_letter；文本与论文给页码、章节、表名或图号。禁止指向不存在的 field，禁止 "material not provided" 一类占位。

## 状态判定（逐字规则）

```
status=complete：仅当①五段全部非空；②每条数值结论的 `locator` 指向真实存在的文件与行；③`derivation` 与 `threshold.source` 齐全；④原因候选均带 `caveat` 且强度有序；⑤`refinement.json` 中所有 `pending_source_read` 槽位已由真实材料补足；⑥审计 `issues=0` 且 `output-check.json.ok=true`。
status=partial：确定性初稿默认值；或上述任一条件未满足。必须写清限制与未决项。
status=blocked：输入目录下没有任何可解析的真实数据文件，也无替代数据源。
模型只能在补丁中**请求** `complete`；最终状态由脚本闸门决定。
```
