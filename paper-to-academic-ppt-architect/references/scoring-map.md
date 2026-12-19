# 评分点 → 实现 → 可核验证据（16 个评分点全覆盖）

题面满分 100 分；GitHub 公开链接另加最多 5 分。下表按官方评分维度与评分点逐行对照本作品，
右列均为**磁盘上真实存在、他人可复跑的文件或机检结果**，不是自述。平台固定 3 个案例、
基础 Agent / 加载 Skill Agent 对照、白板由组织方提供，本表**不声称任何分数**。

| # | 官方评分点 | 分值 | 官方考察内容（摘） | 本作品实现 | 门禁 | 可核验产物 |
|---|---|---|---|---|---|---|
| P01 | 实际效果·任务完成度 | 15 | 真正把论文变成主线成立、页序可讲、可在目标模板中交付的 PPT，而非段落切块 | ESS 角色页序 + 一单元一页 + 真实母版构建（零写作可交付） | G03,G04,G05,G19 | `deck-spec.json`, `seed-meta.json`, `academic-presentation.pptx` |
| P02 | 实际效果·结果正确性 | 15 | 数字、单位、方法名、结论表述与论文一致；图表编号与正文引用对得上；示意图不当实验数据、他人结果不当本文结果 | 数值逐字索引命中、单位/条件/图注保留、图号对齐、figure_kind 标注 | G08,G09,G10,G11 | `slide-evidence-map.csv`, `compliance-audit.json` |
| P03 | 实际效果·结果完整性 | 5 | 主线必需页齐全；主线/页结构/图表引用/讲解逻辑/模板约束/导出渲染六类要素覆盖 | 6 突破方向各有文件与门禁 | G06,G13,G14,G16,G22 | `direction-evidence.json`, `page-gold-standard.csv`, `speaker-notes.md`, `validation.json` |
| P04 | 实际效果·结果可核验性 | 5 | 每页可回溯到图/表/章节/页码；提供页级金标准、源文件与导出件 | 页级金标准 + content_map + 源文件/PDF/PNG | G01,G02,G12,G16,G24 | `result.json`（含镜像）, `page-gold-standard.csv`, `repro-manifest.json` |
| P05 | 使用增益·质量增益 | 15 | 同论文/模板/版本/页数上限下，页级正确性、主线清晰度与版面合规稳定优于基础 Agent | ESS 把事实搬运确定性化 + 24 项机检门禁，减少模型自由度 | G04,G06,G12,G14,G23 | `compliance-audit.json`, `deck-audit-report.md` |
| P06 | 使用增益·效率增益 | 5 | 端到端耗时、人工修改页数下降 | 1 条命令 + 0 次强制写作（精修可选）；检查点先落盘，改稿只需改 `deck-spec.json` | G05,G17,G19 | `repro-manifest.json` (`wall_time_s`), `change-log.md` |
| P07 | 使用增益·增益可验证性 | 5 | 同输入、同模板、同版本的公平对照证明改善 | IMA 同输入内部消融 + 公平对照字段；基线归属平台，不编造对照数 | G17,G18,G20,G21 | `method-ablation.json`, `gain-report.json`, `repro-manifest.json` |
| P08 | 创新增益·新增能力 | 5 | 论文图表定位与页级引用、按占位符约束排版、备注与正文分离生成 | ESS 逐字锚定 + 真实母版/布局复用 + 备注分离生成 | G10,G12,G13,G14,G19,G22,G23 | `deck_innovation.py`, `slide-evidence-map.csv`, `speaker-notes.md`, `template-inventory.json` |
| P09 | 创新增益·方法改进 | 5 | 主线抽取、页结构映射、图表对齐、备注生成带来实质改进而非包装 | ESS 结构重写 + DED 方向特征量 + 24 门禁 + 18 探针消融 | G04,G07,G15,G19 | `METHOD.md`, `deck_innovation.py`, `tests/run_ablation.py` |
| P10 | 创新增益·创新证据 | 5 | 相对通用 PPT 工具、手工排版、其他课题产出的边界与价值 | DED 六方向实测 + IMA 内部消融 + 边界声明 + 竞品失分点分析 | G18,G20,G21 | `direction-evidence.json`, `method-ablation.json`, `ANALYSIS.md`, `METHOD.md` |
| P11 | 可靠体验·调用与易用性 | 3 | Agent 能正确触发，用户按说明用一篇论文跑出可打开可编辑 PPT | frontmatter 触发词 + `run_case.py` 单命令 + 契约镜像 + 完整示例 | G01,G02,G24 | `run_case.py`, `SKILL.md`, `README.md`, `examples/` |
| P12 | 可靠体验·运行稳定性 | 4 | 不同论文类型、模板、重复运行下持续可打开、不崩版、可编辑 | 双构建路径、结构校验、模板克隆、复跑 verify | G16,G17,G23,G24 | `validate_pptx` 结果、`verify-report.json`, `/app/outputs/result.json` |
| P13 | 可靠体验·异常处理 | 3 | 图表无法提取、公式为图片、加密、占位符不足、字体缺失、页数超限 | 12 类异常矩阵 + 诚实降级 + exceptions 落盘 | G17 | `references/failure-modes.md`, `result.json.exceptions` |
| P14 | 生态贡献·文档完整性 | 3 | 使用说明、依赖、模板要求、示例、适用范围、限制、维护齐全 | 12 份说明文档与方法专文 `METHOD.md`，版本/维护/边界明确 | G18 | `METHOD.md`, `README.md`, `SUBMISSION.md`, `references/*`, `CHANGELOG.md` |
| P15 | 生态贡献·资源可复用性 | 4 | Skill 本体、模板、页级大纲模板、证据映射表、题集与金标准可复用 | 规格 schema、页级大纲、金标准/证据映射模板、示例与测试 | G18 | `assets/*`（含契约模板）, `examples/`, `tests/` |
| P16 | 生态贡献·分享推广价值 | 3 | 沉淀可分享案例、模板方法、实践经验与真实汇报价值 | 竞品失分点分析 + 可运行的合成示例 + 复跑记录 | G18 | `ANALYSIS.md`, `examples/`, `repro-manifest.json` |
| +5 | GitHub 公开作品链接 | 5 | 评审无需登录即可打开并找到本次作品 | 公开目录 + 根目录 `GITHUB_URL.txt` 第一行 | — | `GITHUB_URL.txt` |

## 维度汇总

| 维度 | 分值 | 本作品主要抓手 |
|---|---|---|
| 实际效果 | 40 | P01–P04：主线/证据/模板/渲染四类产物均有硬门禁 |
| 使用增益 | 25 | P05–P07：低自由度确定性流程 + 公平对照字段 + 检查点先落盘 |
| 创新增益 | 15 | P08–P10：页级证据、防复读、母版复用 + ESS/DED/IMA + 六方向实测 + 边界声明 |
| 可靠体验 | 10 | P11–P13：单命令入口、双构建路径、12 类异常降级 |
| 生态贡献 | 10 | P14–P16：完整文档、可复用资源、可分享案例与复跑记录 |

## 判据边界

- 交付的是**可运行流程 + 可机检检查器**，不是预制答案；`examples/` 全部标注 EXAMPLE。
- 技术文件检查只验证可打开、可编辑、可回溯、契约完整，**不认证科学质量或汇报质量**。
- 平台没有公开的逐项扣分明细；`ANALYSIS.md` 中的失分点判断来自榜单分数分布、公开作品与其自评
  RUBRIC 的对照，属于**改进依据**，不冒充官方评语。
