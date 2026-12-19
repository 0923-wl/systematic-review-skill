# 复跑、公平对照与创新消融

## 1. 他人如何按记录复跑出同一版式

```bash
export SKILL_ROOT=/skills/weekly-skill
python3 "$SKILL_ROOT/scripts/deckstudio.py" init \
  --case /input/case.json --input /input --work /app/work --output /app/output
# 复跑时直接使用提交包内 /app/work 或随交付物保存的 deck-spec.json
python3 "$SKILL_ROOT/scripts/deckstudio.py" build \
  --spec /app/work/deck-spec.json --case /input/case.json --input /input \
  --work /app/work --output /app/output
python3 "$SKILL_ROOT/scripts/deckstudio.py" verify --output /app/output --case /input/case.json
```

`repro-manifest.json` 给出命令序列、skill/python 版本、构建与渲染引擎、模板 rel 与 sha256、
布局索引、主题字体、输入逐文件 sha256、输出逐文件 sha256、`change_log` 与 `wall_time_s`。
`verify-report.json` 是独立复核结果（契约、PPTX 结构、sha256、预览存在性）。

## 2. 公平对照条件（使用增益 25 分 / 增益可验证性 5 分）

平台固定 3 个案例、3 次/条件重复，白板是对照结果而不是参赛者答案。
本作品把可对齐的字段全部记录到 `repro-manifest.json.fair_comparison_fields`：

`case_id`、`input_sha256`（同一论文/材料）、`template_sha256` 与 `layout_indices`（同一模板）、
`software_version`（引擎/版本）、`target_slide_count` / `slide_limit`、`audience`、
`time_budget_minutes`、`fonts`。

`gain-report.json` 只报**绝对、由文件导出的指标**：契约缺项数、定位覆盖率、引语命中率、
数值接地率、备注非复读率、门禁通过率、模型步数预算。它明确声明
`baseline_owner: organizer_fixed_whiteboard`，**不编造任何对照增益数值**。
效率侧：1 条命令 + 0 次强制写作（精修可选），检查点先落盘，人工改稿只需改 `deck-spec.json` 后重跑 build。

## 3. 创新证据：18 探针消融

`tests/run_ablation.py` 用确定性探针验证每项护栏确实会拦截对应失败模式：

| 探针 | 注入的失败模式 | 期望 |
|---|---|---|
| A1 | 页数超上限 | G05 FAIL |
| A2 | 单页要点/词数超密度 | G07 FAIL |
| A3 | 页面出现材料中不存在的数值 | G08 FAIL |
| A4 | 引用不存在的图片资产 | G10 FAIL |
| A5 | 图号与正文引用错位 | G10 FAIL |
| A6 | 示意图被标为实验数据 | G11 FAIL |
| A7 | 引语在材料中找不到 | G12 FAIL |
| A8 | 备注复读页面文字（Jaccard 超阈） | G13 FAIL |
| A9 | 使用模板中不存在的布局索引 | G14 FAIL |
| A10 | 超长标题/超长单条要点 | G15 FAIL |
| A11 | 无可编辑 PPTX / 无预览 | G16 FAIL |
| A12 | 声称技术检查认证科学质量 | 边界声明拦截（G18/文档门禁） |

运行：`python3 tests/run_ablation.py`。消融只证明**护栏有效**，不等于平台评分或白板对照结果。

## 4. 相对已有方案的边界

- 通用 PPT 生成工具：优化视觉与模板套用，缺少页级图表定位、数值逐字接地与备注防复读机检。
- 手工排版流程：可复现但依赖个人经验，没有 24 项实测门禁与 sha256 复跑记录。
- 相邻课题产出（文献解析、图表解析、循证汇报内容组织）：可作为输入；本作品只负责
  「论文内容 → 可讲、可核验、可编辑学术 PPT」这条链路，不负责精读结论、绘图设计与写作润色。

详细竞品失分点分析见根目录 `ANALYSIS.md`。

## 5. v2 新增的复跑入口

```bash
python3 scripts/run_case.py                    # 单命令 init -> build -> verify（0 次模型写作）
python3 scripts/deckstudio.py seedcheck       # 合成材料零写作端到端：24/24 门禁 + verify PASS + 镜像一致
python3 scripts/deckstudio.py selftest        # 合成材料 + 精修路径端到端
python3 tests/test_deckstudio.py             # 36 项回归（含 ESS/DED/IMA 机制断言）
python3 tests/run_ablation.py                # 18 探针（A13–A18 覆盖 G19–G24）
```

运行时新增三份可复核证据：`direction-evidence.json`（6 方向 24 特征）、
`method-ablation.json`（同输入内部消融，非平台白板）、`METHOD-NOTES.md`（方法与差异表）。
新增探针：A13 ESS 种子缺失 → G19；A14 方向特征量缺失 → G20；A15 消融冒充平台基线 → G21；
A16 Q&A 未绑定 → G22；A17 字体风险未记录 → G23；A18 契约镜像不一致 → G24。
