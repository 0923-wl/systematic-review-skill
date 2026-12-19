# 创新证据与诚实边界

## 1. 三个机制的证据链

| 机制 | 运行时文件 | 机检门禁 | 复跑命令 | 对应评分点 |
|---|---|---|---|---|
| ESS 证据种子规格合成 | `seed-meta.json`(work)、`result.json#ess_seed`、`slide-evidence-map.csv` | G19 | `deckstudio.py seedcheck` | P01/P06/P08/P09 |
| DED 六方向特征量 | `direction-evidence.json`、`METHOD-NOTES.md` | G20 | `deckstudio.py verify` | P07/P10 |
| IMA 同输入内部方法消融 | `method-ablation.json`、`repro-manifest.json` | G21 | `deckstudio.py verify` | P07/P10 |

`scripts/run_case.py` 是单命令入口（init → build → verify，模型写作 0 步）；
`tests/run_ablation.py` 的 18 个确定性探针逐个注入失败模式，验证 G01–G24 会真实翻转，
证明门禁是机制而非描述。

## 2. IMA 的公平对照字段

`method-ablation.json#same_input` 固定：`case_id`、输入逐文件 sha256、模板、页数上限、听众、时长。
只变**转换方法**：`naive_paragraph_chunking`（按文档顺序复制前 n 段）vs
`ours_structural_rewrite`（ESS 角色页序 + 逐字锚定 + 功能备注 + 真实母版 + 门禁与预览）。
`deltas_ours_minus_naive` 只报文件可导出的方向特征差（角色覆盖数、超密页数、引语锚定率、
备注覆盖率、母版复用、预览数）。

**这不是组织方白板**。`status` 字面写明 `internal_deterministic_control_not_platform_baseline`；
`boundaries` 逐条声明不声称平台分数、不声称对照增益、技术检查不认证科学结论或汇报质量。
平台固定 3 个案例、3 次/条件重复、配对基线由组织方生成；参赛者不交隐藏测试、白板或预先生成的正式答案。

## 3. 相对已有方案的边界（创新增益 / 创新证据 5 分）

- **通用 PPT 生成工具**：视觉与模板套用强；无页级论文图表定位、无数值逐字接地、无备注分离生成、无可复跑证据表。
- **手工排版流程**：语义判断好，但无实测门禁、无 sha256 复跑记录，换人无法保证同版式。
- **相邻课题产出**（文献解析、图表解析、绘图、循证内容组织）：可作为输入；本 Skill 只对
  「论文内容如何变成可讲、可核验、可编辑的学术 PPT」负责。
- **自由写作型 Agent Skill**：灵活但方差大；预算 64 请求 / 900 秒下，事实在改写中走形是主要失分来源。
  ESS 把事实搬运确定性化，模型只保留可选精修。

## 4. 诚实性红线

1. `case_id` 逐字来自 `/input/case.json`；`status` 只用 `ok|partial|unable|input_error`，读到材料不得报 `unable`。
2. 缺失写 `not_reported` / 写进 `uncertainties` 与 `limitations`，不写 0、默认值或常识补齐。
3. 数值、单位、方法名、图号、定位符、引语来自真实文本单元；字面命中不等于语义正确，引用前确认主谓宾与否定/条件从句。
4. 示意图不冒充实验数据，他人结果不冒充本文结果；保底 PNG 标 `fallback_raster_not_office`，不伪称 PDF/office 渲染。
5. `examples/` 与 `selftest`/`seedcheck` 的合成材料明确标注，**不是正式案例结果**；
   不编造软件状态、科学数据、白板结果或平台分数。
6. 技术文件检查只证明可打开/可编辑/可回溯/契约完整，**不认证科学结论或汇报质量**。
7. 契约镜像 `/app/outputs/result.json` 与 `/app/output/result.json` 必须由 `verify` 复核一致。

## 5. 交付前自查（新增项）

- [ ] `direction-evidence.json` 有 6 个方向、24 个特征，且 `observed` 均为实测值
- [ ] `method-ablation.json` 的 `status` 为内部消融，且 `same_input` 含输入 sha256
- [ ] `METHOD-NOTES.md` 的差异表只含文件可导出特征，无平台分数
- [ ] `result.json` 含 `ess_seed` / `direction_evidence` / `method_ablation` / `innovation_summary`
- [ ] `/app/outputs/result.json` 与主结果一致
- [ ] `G19–G24` 全过；失败项已写入 `exceptions`
