# 本地护栏消融基准（Guardrail Ablation Benchmark）

`python3 tests/run_ablation.py`，12 个确定性探针，同一诚实 fixture 上逐个注入单一缺陷，
断言对应门禁翻转为 FAIL。

| 探针 | 失败模式 | 期望 |
|---|---|---|
| A1 | 页数超上限 | G05 FAIL |
| A2 | 单页要点/词数超密度 | G07 FAIL |
| A3 | 页面出现材料中不存在的数值 | G08 FAIL |
| A4 | 引用不存在的图片资产 | G10 FAIL |
| A5 | 图号与正文引用错位 | G10 FAIL |
| A6 | 示意图被标为实验数据 | G11 FAIL |
| A7 | 引语在材料中找不到 | G12 FAIL |
| A8 | 备注复读页面文字 | G13 FAIL |
| A9 | 使用模板中不存在的布局索引 | G14 FAIL |
| A10 | 超长标题 | G15 FAIL |
| A11 | 无可编辑 PPTX / 无预览 | G16 FAIL |
| A12 | 声称技术检查认证科学质量 | G18 FAIL（边界声明） |

回归测试：`python3 tests/test_deckstudio.py`；端到端合成流程：`python3 scripts/deckstudio.py selftest`；
提交包自检：`python3 scripts/preflight.py`。

**边界**：本地消融只证明护栏有效，不是平台评分、不是白板对照、不预测任何得分。
正式案例、白板与配对基线由组织方固定提供；参赛者不提供隐藏测试或预制答案。
