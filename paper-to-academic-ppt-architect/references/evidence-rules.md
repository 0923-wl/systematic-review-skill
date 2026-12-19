# 图表引用、证据保留与备注生成规则

## 1. 页级证据映射表（slide-evidence-map.csv）

每页至少一个来源行，列：
`slide_no, claim, narrative_role, source_rel, locator, quote, snap_level, quote_matched,
 figure_id, unit, condition, evidence_strength, evidence_index`。

- `locator`：PDF 用 `p<页>b<块>`（由 PDF 文本层解析生成），文本用 `L起-L止` 或 `文件#段号`，
  图表用原论文图号（如 `Figure 1`、`Table 1`）。定位符只能来自**真的读过**的文件。
- `quote`：材料中的原文短引，必须能被 5 级命中之一验证；不命中即 `unmatched`，写进 exceptions。
- `evidence_strength`：`direct | secondary | tentative | synthesis | background | not_reported`。

## 2. 5 级引语命中（quote_snap）

| 级别 | 判据 |
|---|---|
| L1_exact | 原文短引逐字出现在某个文本单元中 |
| L2_normalized | NFKC/空白归一后完全相等 |
| L3_loose | 去标点、小写后包含 |
| L4_token_anchor | 词元重合 ≥0.8（用于跨行/连字符差异） |
| L5_ellipsis_anchor | 前 40 字省略锚点可命中 |
| L6_unmatched | 未命中 → 不得作为已核验证据 |

## 3. 数值、单位、图注、条件

- 页面所有数值由 `numbers_in()` 提取，与材料索引全文做逐字比对；缺失数值写入
  `compliance-audit.json.numeric.missing` 并触发 G08 失败。
- 单位、样本量 n、误差线含义、图注、实验条件写在 `unit` / `condition` 字段，不做换算、不补写。
- 图号/表号由 `FIGREF_RE` 从页面文本与材料正文分别抽取，页面引用必须能在正文引用集合中找到（G10）；
  引用到的 `images[].source_rel` 必须是 `material-index.json` 里真实存在的图片资产（sha256 可复核）。
- `figure_kind` = `data | schematic | concept | table | formula`；`evidence_type` =
  `experimental | derived | conceptual | background`。示意图当实验数据、他人结果当本文结果会触发 G11。

## 4. 讲解备注与页面文字分离（防复读）

`speaker_notes` 与页面要点计算 Jaccard 词元重合（阈值 0.72）。备注应包含：

1. **过渡**：从上一页到本页的衔接句（"接下来/过渡/transition"类标记）；
2. **强调点**：本页最该被听众记住的数字或条件（"强调/注意/重点/emphas"类标记）；
3. **补充证据**：被追问时的备用证据位置（"如果/追问/补充/备用/if asked"类标记）。

`qa_prep` 至少覆盖机制、数据/统计、对照基线、研究局限四类高概率追问，每条绑定
`ref_slide_no`、`backup_slide_no` 与 `locator`。缺 Q&A 预案会写入 exceptions。

## 5. 页级金标准（page-gold-standard.csv）

列：`slide_no, action_title, narrative_role, claim, bullets, figure_ids, locators,
snap_level, evidence_pass, uncertainty_note, is_backup`。
它把"每页内容能否回溯到论文中的图、表、章节或页码"变成可逐行核对的表，
与 `result.json.content_map` 同源，供评分方与复跑者比对。

## 6. 禁止事项

- 不编造数字、图号、单位、定位符、引语或"实测值"。
- 不把示意图当实验数据展示，不把他人结果当本文结果。
- 不用「符合要求」代替实测值；不把文件存在或退出码为零当作视觉/内容验收通过。
