# Paper → Academic PPT Architect（论文转学术 PPT 证据链构建器）v2.0.0

面向 `ppt-c7b80f0d`：把论文/研究材料与组织方真实 PPTX 母版（或起始稿）转成
**主线成立、页级证据可回溯、讲稿不复读、可编辑、能真实渲染**的学术汇报演示文稿。
交付的是可运行流程 + 可机检检查器，不是提示词包装、更不是预制答案。

## 快速使用

```bash
export SKILL_ROOT=/skills/weekly-skill   # 平台安装位置；本地可用本包根目录
python3 "$SKILL_ROOT/scripts/run_case.py"        # 一条命令：init -> build -> verify，0 次模型写作
```

分步（便于可选的语义精修）：

```bash
python3 "$SKILL_ROOT/scripts/deckstudio.py" init \
  --case /input/case.json --input /input --work /app/work --output /app/output
# init 已用 ESS 写出完整的 /app/work/deck-spec.json；可只读审阅、可精修、可完全跳过
python3 "$SKILL_ROOT/scripts/deckstudio.py" build \
  --spec /app/work/deck-spec.json --case /input/case.json --input /input \
  --work /app/work --output /app/output
python3 "$SKILL_ROOT/scripts/deckstudio.py" verify --output /app/output --case /input/case.json
python3 "$SKILL_ROOT/scripts/verify_deck.py" --output /app/output --case /input/case.json  # 独立复核
```

完整规则见 `SKILL.md`，方法创新见 `METHOD.md`；
端到端合成示例：`deckstudio.py seedcheck`（零写作 24/24 门禁）与 `deckstudio.py selftest`（精修路径）。

## 输入 / 输出

| 输入 | 说明 |
|---|---|
| `/input/case.json` | `case_id`（逐字复制）、`output_contract`、听众、时长、页数上限、模板与 full-source 规则 |
| `/input/*` | 论文 PDF/Markdown/TXT、真实图片资产、`.pptx/.potx` 模板或起始稿 |

| 输出（`/app/output`） | 说明 |
|---|---|
| `result.json`（+ 镜像 `/app/outputs/result.json`） | 保留原 `output_contract` 全部字段 + 来源/状态/不确定性/变更记录 + `ess_seed`/`innovation_summary` |
| `academic-presentation.pptx` | 基于真实母版/布局的**可编辑**演示稿，含逐页备注 |
| `academic-presentation.pdf`, `slide_previews/*.png`, `-preview.html` | 真实渲染预览（无 office 时保底渲染会如实标注） |
| `slide-evidence-map.csv`, `page-gold-standard.csv` | 页级证据映射与页级金标准 |
| `speaker-notes.md`, `qa-prep.md` | 防复读讲稿与追问预案 |
| `compliance-audit.json`, `deck-audit-report.md` | 24 项门禁实测值与评分点/突破方向标签 |
| `direction-evidence.json`, `METHOD-NOTES.md` | 六方向 24 个运行时实测特征与方法说明 |
| `method-ablation.json` | 同输入内部方法消融（明确非平台白板、不声称增益） |
| `gain-report.json`, `repro-manifest.json`, `validation.json`, `verify-report.json` | 绝对增益指标、复跑清单、终验、独立复核 |

## 目录

```
SKILL.md / README.md / SUBMISSION.md / ANALYSIS.md / METHOD.md / CHANGELOG.md / GITHUB_URL.txt
scripts/   run_case.py（单命令入口）, deckstudio.py（CLI）, deck_common.py, deck_ooxml.py,
           deck_audit.py, deck_innovation.py（ESS/DED/IMA）, verify_deck.py, preflight.py
references/ scoring-map.md, breakthrough.md, direction-features.md, innovation.md,
            output-contract.md, storyline-rules.md, evidence-rules.md,
            template-render-rules.md, failure-modes.md, reproduction.md
assets/    deck-spec-schema.json, result-contract-template.json,
           page-gold-standard-template.csv, evidence-map-template.csv, qa-bank.json
examples/  README.md, case.json, deck-spec.json, result.json （均标注 EXAMPLE）
tests/     test_deckstudio.py, run_ablation.py, BENCHMARK.md
```

## 依赖与版本

- **必需**：Python 3.9+ 标准库（`zipfile`、`xml.etree`、`csv`、`json`、`hashlib`），无网络、无凭证。
- **可选增强**：`python-pptx`（真实模板/图片/备注）、`LibreOffice/soffice` + `PyMuPDF` 或 `pdftoppm`
  （PDF/PNG 真渲染）、`matplotlib`（字体发现）、`PIL`（保底逐页预览）、`pypdf`（PDF 文本层）。
- 所有可选依赖缺失时自动降级并在 `exceptions` 中说明使用路径，绝不假称跑过。
- 版本：v2.0.0；Python 版本、引擎、模板 sha256 与字体风险写入 `repro-manifest.json`。

## 自查与维护

```bash
python3 scripts/preflight.py          # 提交包合法性（文本/大小/数量/frontmatter/语法）
python3 tests/test_deckstudio.py      # 36 项回归（含 selftest 与零写作 seedcheck）
python3 tests/run_ablation.py         # 18 探针护栏消融
python3 scripts/deckstudio.py seedcheck   # 零写作端到端，24/24 门禁 + verify PASS
```

维护约定：新增门禁必须同步 `references/scoring-map.md`（评分点）、`references/breakthrough.md`
与 `references/direction-features.md`（突破方向与特征量）；
新增异常必须同步 `references/failure-modes.md`；示例永远标注 EXAMPLE。

## 适用范围与限制

- 适用：论文主线提取、页结构、图表引用与证据保留、讲解备注、模板约束、导出渲染与可编辑性。
- 不适用（题面明确排除）：论文精读结论生成、科研绘图本身的图形设计与美化、学术写作润色。
- 技术文件检查只证明可打开/可编辑/可回溯/契约完整，**不认证科学结论或汇报质量**。
- 保底栅格预览 ≠ office 渲染；文件存在 ≠ 视觉验收通过；绝对指标 ≠ 平台对照增益。
- 平台固定 3 案例、3 次/条件重复，白板与配对基线由组织方提供；本作品不编造分数或对照数值。

## 提交约定

- 提交包只收 UTF-8 文本类文件（≤50 个、单文件 ≤500KB、总计 ≤2MB、无符号链接、无隐藏文件）。
- 根目录 `SUBMISSION.md` 与 `GITHUB_URL.txt`（第一行公开链接）。
- 任何提交文件不含账号凭证或 API Key。
