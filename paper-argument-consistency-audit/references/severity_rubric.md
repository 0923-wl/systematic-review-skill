# 严重度分级与问题类型（references/severity_rubric.md）

## 严重度：三个可解释问题

每条问题都要回答三个问题，脚本据此推导等级并校验一致性（`severity_rationale`）：

| 问题 | 字段 | 含义 |
|---|---|---|
| 是否动摇主结论？ | affects_main_conclusion | 摘要/结论中的核心主张若失去支撑或自相矛盾，即为 true |
| 能否用现有材料修正？ | fixable | 仅靠改写表述、补充对已有数据的分析即可修正 → true；需要新实验、新数据或稿外文献 → false |
| 是否影响可复现性？ | affects_reproducibility | 缺少让他人重复研究所需的信息（参数、样本、随机化、检验）→ true |

推导规则：
1. `affects_main_conclusion = true` → **high**
2. 否则，`fixable = false` 或 `affects_reproducibility = true` → **medium**
3. 否则 → **low**

`rationale_note` 用一句话写出理由，评审据此复核分级是否合理。

## 等级含义与修订优先级

| 等级 | 含义 | 修订动作 |
|---|---|---|
| high | 主结论不成立、自相矛盾或强度超出证据 | 必须先改：降强度、补分析或重写结论 |
| medium | 次要结论或严谨性受损，但主结论可保留 | 本轮修订：补报告、补限定、补引用 |
| low | 规范、表述或建议性意见 | 可选修订 |

## 问题类型（type）

| type | 定义 | 判定要点 |
|---|---|---|
| factual_error 事实错误 | 稿内可核对的事实前后矛盾 | 两处原句都能定位；数字、方向、定义相反 |
| evidence_insufficient 证据不足 | 主张缺少支撑，或支撑强度不足以支撑该表述 | 指出应有的证据类型与缺失位置 |
| inconsistency 前后不一致 | 摘要/引言/方法/结果/结论/图表之间的口径不一致 | related_location 必填 |
| logic_gap 推理跳跃 | 前提到结论之间缺少环节、隐含假设未说明、替代解释未排除 | 写出缺的环节或未排除的解释 |
| norm_issue 规范问题 | 图表未被引用、术语不一致、局限未交代等 | 不涉及语言润色 |
| suggestion 建议性意见 | 不构成缺陷但可增强论证 | severity 不得为 high |

## status：确定性与边界

- `confirmed`：依据全部在稿内，评审可按段落号直接核对。
- `needs_review`：需要稿外材料（被引文献全文、原始数据、补充材料）才能确认；必须写 `review_reason`。不得为了凑数把 needs_review 写成 confirmed，也不得因无法确认而编造结论。

## 常见失真与纠正

- 全部 medium：按三问重新判断；若确实全部动摇主结论，就全部 high 并在 rationale_note 说明。
- 建议标 high：建议性意见只能是 low。
- 把假设情形报成矛盾：先看 speaker；hypothetical / control_or_assumption 不报 inconsistency。
