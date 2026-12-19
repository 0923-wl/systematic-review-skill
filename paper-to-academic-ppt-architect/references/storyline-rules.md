# 主线提取与页结构规则

## 1. 从论文到页序：一次结构重写

论文是连续叙述（一个问题、一套方法、若干证据、一段讨论，读者可以来回翻页）；
学术 PPT 是页级离散表达（一页一个主张，主张背后挂着论文里某张图、某张表或某段结论）。
转换规则：

1. 从材料中识别**研究问题**（gap / motivation）、**核心做法**（method / pipeline）、
   **关键证据**（figure/table/数值/条件）、**结论**（contribution）、**限制**（limitation / future work）。
2. 把五类内容映射为 `narrative_role` 顺序：
   `problem → method → evidence(可多页) → conclusion → limitation`。
   证据页数量由材料中的关键图表数量与页数上限共同决定，不按段落顺序搬运。
3. 区分**主结论**与**支撑性细节**：主结论进主体页，支撑性细节进 `is_backup: true` 页、
   `speaker_notes` 或 `qa_prep`，并在 `presentation_meta.selection_rationale` 写清取舍理由。
4. 页序必须"可讲"：相邻页之间由 `speaker_notes` 的过渡句衔接；逐页 `duration_min` 之和与
   目标时长相差不超过 25%（G05）。

## 2. 页级主张（Action Title）

- 标题写**一句话结论**，不是「实验结果」「方法」「讨论」这类目录词。
- 全稿标题不重名（G06）；长度 ≤100 字符（G15），超长标题改写而非缩小字号。
- 标题句里的数值、方法名、结论强度必须与 `sources[].quote` 一致，不得越级夸大
  （相关性不能写成因果，趋势不能写成显著）。

## 3. 信息密度

| 约束 | 默认值 | 来源 |
|---|---|---|
| 每页要点数 | ≤5 | case 的 `max_bullets` 优先 |
| 单页词数 | ≤80（CJK 按字计） | case 的 `max_words_per_slide` 优先 |
| 单条要点长度 | ≤400 字符，≤2 行 | 版面适配门禁 G15 |
| 主体页数 | 等于 `slide_count_target` 且不超 `max_slides` | case 硬约束 |
| 字号下限 | 标题 ≥28pt、正文 ≥20pt（模板有则用模板层级） | 模板体检 + 投影可读性 |

长段落改写为可讲述的短语；细节下沉到备注与备用页，不用自动缩放把字号压到看不清。

## 4. 模板与版本的取舍记录

`presentation_meta` 必须写 `goal_statement`、`audience_type`、`target_duration_min`、
`target_slide_count`、`selection_rationale`。听众类型影响密度：
`conference_talk` ≤50 词、`thesis_defense` ≤65 词、`group_meeting` ≤75 词；
case 给出更严格约束时以 case 为准。

## 5. 诚实性

- 材料没有的单位、n、条件、误差线含义一律写 `not_reported`，不补常识。
- 字面命中不等于语义正确：引用前核对主谓宾、否定词与条件从句。
- 跨页续表先合并再取值；只读片段不够时读整段/前后页。
