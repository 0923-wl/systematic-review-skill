# 评分维度到产出的逐项映射

| 维度（分值） | 评分点 | 本 Skill 的对应产出 | 自检动作 |
|-|-|-|-|
| 实际效果 40 | 任务完成度 15 | `result` 四项交付齐全且相互一致：问题定义、已有工作比较、创新点识别、可行性判断 | `validation.json: four_deliverables_complete` |
| | 结果正确性 15 | `evidence_matrix` 逐字比较字段、`novelty_assessment.claims` 覆盖判定、`feasibility_assessment.premises` | 逐条核对 locator 与原文；不把旧方法当新方法 |
| | 结果完整性 5 | `six_contents` 六类：问题拆解、检索覆盖、证据回链、冲突证据、综合结论、研究空白 | `six_contents_complete` |
| | 结果可核验性 5 | 检索式、纳排规则、证据表、判断理由、逐字 `quote` | `locators_point_to_real_files`、`evidence_matrix_valid` |
| 使用增益 25 | 质量增益 15 / 效率增益 5 / 增益可验证性 5 | 事实层先落盘完整骨架减少返工；`capability_trace` 记录真实来源/定位/冲突计数 | 对照基础 Agent：是否减少漏报冲突与空泛结论；不写自造分数 |
| 创新增益 15 | 新增能力 5 / 方法改进 5 / 创新证据 5 | 词项重叠近邻识别 + 冲突句定位 + 创新四分类 + 前提台账 | `capability_trace` 与 `evidence` 是真实运行证据 |
| 可靠体验 10 | 调用易用 3 / 稳定 4 / 异常 3 | 三步命令、标准库解析多格式、空语料/少文献/冲突/未解析材料显式处置 | `test_05_empty_corpus_stays_honest_partial`、`test_07` |
| 生态贡献 10 | 文档 3 / 复用 4 / 分享 3 | `SKILL.md`、`references/`、模板、示例、README、公开 GitHub 链接 | 版本一致、无凭证、未登录可见 |
| GitHub 附加 5 | 公开链接 | `GITHUB_URL.txt` 第一行直指本题目录 | 未登录浏览器打开确认 |

## 五个可选择突破方向（全部覆盖）

1. 研究问题定义 → `problem_definition` 五要素与可证伪条件
2. 已有工作比较 → `evidence_matrix` + `nearest_prior_work` + `not_directly_comparable`
3. 创新点识别 → `claims[].novelty_type` + `coverage_status`
4. 可行性判断 → `premises[].status` + `conditional_verdict` + `conditions` + `failure_risks`
5. 证据回链与冲突证据 → `evidence[]` + `conflicting_evidence[]` + `resolution`

## 状态语义

- `partial`：事实层初稿或仍有未决冲突/未核实纳排/前提缺口。**这是诚实的合法交付**，必须在 `uncertainty` 写清限制。
- `complete`：四项交付均由真实材料证据支撑、冲突已裁决、审计零 issue。
- `blocked`：无法读取任何真实输入材料。

不得为了观感把 `partial` 包装成 `complete`。
