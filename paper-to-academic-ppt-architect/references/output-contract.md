# 输出契约与结构化结果字段

## 1. 平台公布的 artifact 家族契约

`/input/case.json` 的 `output_contract` 为真实依据；本题官方 interface-example 展示的字段为：

```json
["case_id", "status", "editable_source", "export_artifact",
 "content_map", "compliance_checks", "exceptions"]
```

`status` 枚举：`ok | partial | unable | input_error`。非 `ok` 时必须在 `limitations` / `uncertainties`
写清缺口与人工接管位置。**契约优先于本 Skill 自己的措辞**：`_contract(case)` 以 case 中的
`output_contract` 为准并强制补 `case_id`，`result.json` 逐字段保留，缺失字段由脚本补形状而非编内容。

## 2. 题面「Skill 运行后的输出要求」对照

| 题面要求 | 本作品字段/文件 | 完成标准 |
|---|---|---|
| 可编辑演示文件：页级结构、主张、图表、讲稿/备注、模板结果 | `editable_source`, `academic-presentation.pptx`, `slide_plan`, `speaker-notes.md` | 能围绕论文主线讲清楚 |
| 页级证据映射：每页内容对应论文图、表、章节或数据 | `content_map`, `slide-evidence-map.csv`, `page-gold-standard.csv` | 引用准确，未改写事实 |
| 渲染与版本记录：源文件、导出件、字体/模板和修改记录 | `export_artifact`, `repro-manifest.json`, `change-log.md`, `validation.json` | 可打开、播放、编辑并复核 |

## 3. 结构化结果：输入标识、主结果、证据定位、运行状态、不确定性

| 要求 | 字段 |
|---|---|
| 输入标识 | `case_id`, `sources[]`（source_rel + sha256 + locator）, `output_contract` |
| 主结果 | `editable_source`, `export_artifact`, `slide_plan`, `presentation_meta` |
| 证据/来源定位 | `content_map[]`（element/locator/quote/snap_level/figure_id/unit/condition/evidence_strength） |
| 运行状态 | `status`, `run_status`, `compliance_checks`, `validation.json` |
| 不确定性 | `uncertainties`, `limitations`, `exceptions`, `change_log` |

## 4. 机检规则（避免"符合要求"式自述）

`compliance_checks` 的每一项都是 `{rule, measured, pass, score_points, breakthrough}`：
`measured` 必须是数字、字典或字面结果，例如 `{"numbers_checked": 17, "numbers_missing": [], "coverage": 1.0}`，
不能写「符合要求」。24 项门禁由 `deck_audit.py` 计算，结果同时写入 `compliance-audit.json`
与 `deck-audit-report.md`，供他人逐条复核。

## 4.1 契约镜像与新增字段（v2）

官方示例契约要求 `/app/output/result.json` **同时镜像一份到 `/app/outputs/result.json`**。
`scripts/deckstudio.py` 在 init 检查点、build 最终结果、verify 复核三处保证镜像一致，
G24 与 `cmd_verify` 独立检查。读到材料时顶层 `status` 不报 `unable`；
缺 office 渲染器属于环境性降级，只写 `exceptions`，不冒充 office 渲染、也不把完整交付误判为失败。

v2 追加的结构化字段：`ess_seed`、`direction_evidence`、`method_ablation`、
`method_notes`、`innovation_summary`。契约形状模板见 `assets/result-contract-template.json`；
运行时六方向特征见 `direction-evidence.json`，内部消融见 `method-ablation.json`（明确非平台白板）。

## 5. 严禁事项

- 不用预制答案或正式案例输出代替实际运行；`examples/` 与 `selftest` 均显式标注合成/示例。
- 不写账号凭证或 API Key；不编造平台分数、白板结果、对照数值。
- 不把「文件存在/退出码为零/SVG 预览」当成视觉与内容验收通过的证据。
