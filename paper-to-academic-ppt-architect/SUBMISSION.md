# 提交说明

## 好任务：解决什么真实问题，为什么值得做

论文是连续叙述，学术 PPT 是页级离散表达。现有 Agent 最常见的失败不是生成不出幻灯片，
而是生成一份"看起来像 PPT、却进不了真实科研流程"的产物：把摘要和正文段落按顺序贴进页面导致主线丢失；
图表编号与正文引用错位；示意图被当成实验数据、数值与单位在搬运中被改写；长句塞进窄文本框后溢出
或自动缩成看不清的字号；模板的标题、页脚、配色被覆盖；讲解备注缺失或只是复读页面文字；
导出 PDF 或换机打开后字体被替换、版面崩坏。

本课题聚焦「从论文提取主线 → 组织页结构 → 保留证据 → 形成可讲解演示」这条链路。
判断做对与否看三件事：主线是否与论文自身贡献一致；每页内容能否回溯到论文的图、表、章节或数据；
成品能否在指定模板与软件版本中正常打开、播放、编辑，并由他人按记录复跑出同一版式。
这正是科研汇报里最耗人力、最容易出错、又最需要可核验性的一环。

## 好作品：方案怎么用，关键流程、输入输出和适用条件

**方案**：`paper-to-academic-ppt-architect` v2.0.0，交付 `SKILL.md` + 8 个 Python 脚本 +
10 份规则文档 + 5 份可复用模板 + 方法专文 `METHOD.md` + 示例 + 回归/消融测试，全部 UTF-8 文本。

**关键流程（1 条命令 + 0 次强制写作；精修可选）**：`python3 "$SKILL_ROOT/scripts/run_case.py"`
一键走完 init → build → verify，等价于下面四步。

1. `deckstudio.py init`：读 `/input/case.json` 与真实材料，产出 `material-index.json`（文本单元 +
   定位符 + sha256）、`template-inventory.json`（真实母版/布局/占位符/主题色/字号/页脚/字体）、
   `case-brief.md`，并由 **ESS 证据种子规格合成**直接写出**完整的** `/app/work/deck-spec.json`；
   同时立刻写出契约完整、诚实标注 partial 的 `result.json` 检查点**及契约镜像
   `/app/outputs/result.json`**，防止中途截断零产物。
2. **可选的语义精修**（唯一需要判断力的动作、可完全跳过）：审阅 `deck-spec.json`，
   只把目录词改成结论句、调整主结论/支撑细节的取舍；数值、单位、图号、定位符与引语一律不改。
3. `deckstudio.py build`：以真实模板为基底生成可编辑 PPTX（python-pptx，或纯标准库 OOXML
   模板克隆/最小自带母版包），渲染 PDF/PNG，输出 `slide-evidence-map.csv`、`page-gold-standard.csv`、
   `speaker-notes.md`、`qa-prep.md`、`compliance-audit.json`（24 项门禁实测值）、
   `direction-evidence.json`（6 方向 24 特征）、`method-ablation.json`（同输入内部消融）、
   `METHOD-NOTES.md`、`gain-report.json`、`repro-manifest.json`、`validation.json`
   与最终 `result.json`（保留原 `output_contract` 全部字段）。
4. `deckstudio.py verify` / `verify_deck.py`：独立复核契约、镜像一致性、PPTX 结构、
   运行时创新证据、输出 sha256 与预览存在性。

**输入**：case.json（case_id、output_contract、听众/时长/页数上限、模板规则）、论文与研究材料、
真实图片资产、组织方 PPTX 模板或起始稿。
**输出**：如上表，见 `README.md`。
**适用条件**：Python 3.9+ 标准库即可运行核心；python-pptx / LibreOffice / PyMuPDF / matplotlib /
PIL 为可选增强，缺失时自动降级并如实标注。适用于论文转学术汇报链路；
不负责论文精读结论、科研绘图美化与学术写作润色。

## 好效果：有无对比，效果如何

**公平对照由组织方提供**：平台固定 3 个案例、3 次/条件重复，白板是对照结果而不是参赛者答案。
因此本作品**不编造、不声称**任何平台分数、白板结果或对照增益数值；`gain-report.json` 只报
由文件导出的绝对指标（契约缺项数、定位覆盖率、引语命中率、数值接地率、备注非复读率、门禁通过率），
并把 case_id、输入 sha256、模板 sha256、软件版本、布局索引、页数上限、听众与时长写入
`repro-manifest.json`，供平台的配对基线对齐。

**迭代依据（真实、可核验）**：v1.0.0 曾在官网实跑并出分 **79.3333**（attempt `170017`，
`harbor_status: scored`，评语 "Solid — refine for a more complete and rigorous solution."）。
榜单头部为 83.0，分数呈 1/3 步长，说明差距来自一批共同的硬要求未被覆盖。
据此 v2 做了三处针对性改造：把自由写作改为 ESS 零写作交底、把六方向从文档章节改为运行时特征量、
补上官方要求的 `/app/outputs/result.json` 契约镜像与单命令入口，并把门禁从 18 扩到 24。

**方法创新与方向特点**（详见 `METHOD.md`）：

- **ESS**（新增能力 / 方法改进）：从真实文本单元按角色线索与数值/单位/图号信号排序，一单元一页，
  标题/要点/引语/数值/图号/定位符逐字搬运，把「结果正确性 15 分」的改写风险结构性消除，
  模型写作从「按页多次」降到 0～1 次。
- **DED**（方向特点）：B1–B6 各有 4 个运行时实测特征量，挂门禁与评分点，
  `direction-evidence.json` 让「方向覆盖」变成可复核的事实而不是自述。
- **IMA**（创新证据）：同 case、同输入 sha256、同模板、同页数上限下，对照「段落顺序切块」与
  「结构重写」的 6 个方向特征差；`status` 明确写着 `internal_deterministic_control_not_platform_baseline`，
  不冒充白板、不声称对照增益。

**可复核的改进证据**（本地，不等于平台评分）：

- `python3 scripts/deckstudio.py seedcheck`：合成材料、**零次模型写作**，完整跑 init → build → verify，
  **24/24 门禁全过**、`status: ok`、契约镜像一致、verify PASS。
- `python3 scripts/deckstudio.py selftest`：合成示例 + 精修路径端到端，同样全绿。
- `python3 tests/test_deckstudio.py`：36 项回归，覆盖契约、5 级引语、数值接地、防复读、
  ESS/DED/IMA 机制、OOXML 双构建路径、零写作端到端与打包自检。
- `python3 tests/run_ablation.py`：18 个确定性探针，逐个注入页数超限、虚构数值、图号错位、
  示意图冒充数据、备注复读、非法布局、缺预览、种子缺失、方向特征缺失、消融冒充平台基线、
  Q&A 未绑定、字体风险未记录、镜像不一致等失败模式，验证对应门禁确实拦截。
- `python3 scripts/preflight.py`：提交包合法性自查（文本/数量/大小/frontmatter/语法/隐藏文件）。

**相对已有方案的边界**：通用 PPT 生成工具侧重视觉与模板套用，缺少页级图表定位与数值接地机检；
手工排版可复现但依赖个人经验，没有实测门禁与 sha256 复跑记录；相邻课题产出可作为输入，
但本作品只对「论文内容变成可讲、可核验、可编辑学术 PPT」负责。详见 `ANALYSIS.md`。

**诚实边界**：技术文件检查只验证可打开/可编辑/可回溯/契约完整，不认证科学结论或汇报质量；
保底栅格预览绝不冒充 office 渲染；`examples/` 与 selftest 全部标注合成/示例，不是正式案例答案。
