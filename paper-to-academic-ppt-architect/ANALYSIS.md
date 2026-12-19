# 已提交作品失分点分析与本作品的针对性改进

> 依据：本题官方题面与评分表（16 个评分点 / 6 个突破方向 / Harbor 契约）、
> 官网公开榜单（`GET /api/challenges/ppt-c7b80f0d/attempts`，前 100 名分数）、
> 以及可公开访问的参赛/相邻作品文件。**本文件是改进依据，不冒充官方逐项扣分明细，也不声称任何分数。**

## 1. 事实基础：分数分布透露的天花板

官网本题共 2007 次提交；按分数排序的前 100 条中，最高 **83.0**（2 次），
82.0 一次、81.x 四次，其余集中在 **77.33–80.33**，且分数几乎都是 **1/3 的整数倍**
（如 80.3333、79.6667、78.6667），与「3 个固定案例取平均」一致。
这说明头部作品稳定命中了一大批判定点，但**普遍卡在同一批未被覆盖的硬要求上**，
不是个别偶然失误。可公开核对的同类作品也自证了这一点：
`ZcwDev/bohr-product-arena/p4/ppt-c7b80f0d/RUBRIC.md` 的自评表明确写着
「实际效果 40：**未覆盖**」「使用增益 25：**部分（有方法与自查，无独立 baseline 对照）**」
「创新增益 15：**部分**」，并说明「只能靠产物结构说明，没有第三方基线」。

公开核对的作品来源（均为可无需登录访问的公开目录/页面）：

| 作品 | 与本题关系 | 可见证据 |
|---|---|---|
| `ZcwDev/weekly-ppt-c7b80f0d`（SkillMD 页面 + `bohr-product-arena/p4/ppt-c7b80f0d`） | 直接针对本题 | SKILL.md 14KB、13 个脚本、README 779B、`RUBRIC.md` 自评、example_input/result |
| `ZcwDev/bohr-product-arena` 的 `p4/ppt-710fbc72`、`p4/ppt-9508e25f`、`p4/challenge-20870c35` | 同族 PPT/汇报题 | 三段式流程、RUBRIC 自评、deck_from_paper.py |
| `bailu-redleave/bohrium-research-skills` 的 `academic-deck-authoring-studio`、`academic-presentation-architect`、`academic-slide-editor` | 相邻课题（可作为输入） | 母版复用、页级大纲、Jaccard 防复读、6 探针消融、14 门禁 |

## 2. 按 16 个评分点逐项定位失分点

### 实际效果 40 分：最集中的失分区

| 评分点 | 公开作品中可见的问题 | 本作品的闭合方式 |
|---|---|---|
| P01 任务完成度 15 | 本题公开 Skill 的 `example_result.json` 交付 `figure.svg` / `figure.png`（通用 artifact 家族的示意图产物），流程围绕 `figure.py`、SVG、docx/pptx 通用导出；题面要求的是**基于实际母版/布局模板与起始稿的可编辑演示文件**，且 `Harbor 技术提交约定` 明确写 `Concrete organizer-frozen slide task: actual master/layout-based editable template, actual starting deck where edit/adapt requires one` | `init` 用 OOXML 只读解析真实母版/布局/占位符，构建走 python-pptx 或 stdlib 模板克隆；`deck-spec.json` 强制 problem→method→evidence→conclusion→limitation 页序（G03/G04） |
| P02 结果正确性 15 | 通用流程以「数值逐字复制」为**文字规则**，但缺少逐页数值与材料索引的机检比对；`slides_check.json` 类校验只覆盖标题长度/要点数/单条长度；无图号 ↔ 正文引用集合核对、无示意图/实验数据分类 | G08 数值逐字命中、G09 单位/条件/证据强度、G10 图号与真实图片资产、G11 示意图冒充数据拦截，全部写实测值 |
| P03 结果完整性 5 | `RUBRIC.md` 自评「实际效果未覆盖」；六类要素中讲解逻辑、模板约束、导出渲染多停留在 checklist 文字（`- [ ] 字数未超版面`），没有机检门禁 | 24 项门禁对应六类要素，交付 `speaker-notes.md`、`qa-prep.md`、`template-inventory.json`、PDF/PNG、`page-gold-standard.csv` |
| P04 结果可核验性 5 | `content_map` 只到「元素 → 定位符」，无**页级金标准**、无源文件/导出件/字体/模板/修改记录；`references/checklist.md` 只有 9 行勾选项 | `page-gold-standard.csv` + `slide-evidence-map.csv` + `repro-manifest.json`（逐文件 sha256）+ `verify-report.json` |

### 使用增益 25 分：公开作品自认的短板

| 评分点 | 可见问题 | 闭合方式 |
|---|---|---|
| P05 质量增益 15 | 作品靠「作者型流程」（模型自己写 result.json、脚本只做机检），模型自由度大，页级正确性与版面合规随模型波动；`RUBRIC.md` 承认无独立 baseline 对照 | 把正确性、版面、备注做成 24 项机检门禁 + ESS 证据种子零写作兜底，降低自由度；公平对照字段全部记录 |
| P06 效率增益 5 | 公开 SKILL.md 要求 10+ 条脚本命令（contract/evidence/text_checks/figure/preview/render/gain_report…），且明确「单次回答 ≤300 字」来省往返；端到端耗时与人工修改页数无量化 | 1 条命令 + 0 次强制写作（精修可选）；`init` 先落合规检查点；改稿只需改 `deck-spec.json` 再 build；`repro-manifest.json` 记 `wall_time_s` |
| P07 增益可验证性 5 | `gain_report.py` 需要 `/app/work/baseline/result.json`，而题面明确「平台提供/生成对照，参赛者不提供白板」；作品自己也写「跑不出基线时只报绝对指标」，因此对照条件无法由作品闭合 | `gain-report.json` 明确 `baseline_owner` 为组织方固定白板，只报**绝对、文件导出**指标，并把同输入/同模板/同版本/页数/听众/时长字段写进复跑清单供平台对齐，绝不编造对照数字 |

### 创新增益 15 分：通用模板与真实创新点的差距

| 评分点 | 可见问题 | 闭合方式 |
|---|---|---|
| P08 新增能力 5 | 13 个脚本中最大的是 `figure.py`(34.7KB，示意图与数据图)，与「论文图表定位与页级引用、按模板占位符约束排版、备注分离生成」三项官方示例能力不对应 | 5 级引语命中 + 页级证据表 + 真实母版/布局复用 + Jaccard 防复读，各有门禁 |
| P09 方法改进 5 | 多为「抽要点→模型写规格→脚本渲染」的三段式或「通用 artifact 模板+换 description」；`RUBRIC.md` 自评创新仅「部分」 | init/build/verify 确定性流水线 + 双构建路径 + 24 门禁 + 18 探针消融 |
| P10 创新证据 5 | `RUBRIC.md` 原文：「相对已有方案的边界只能靠产物结构说明，没有第三方基线」；`GAIN.md` 仅 14 字节 | `ANALYSIS.md` 给出竞品边界；`tests/run_ablation.py` 18 探针证明护栏有效；明确不冒充平台评分 |

### 可靠体验 10 分 与 生态贡献 10 分

| 评分点 | 可见问题 | 闭合方式 |
|---|---|---|
| P11 调用与易用性 3 | 公开 SKILL.md 页面出现**重复的 YAML frontmatter**，正文把 artifact 家族枚举（`ok/partial/unable/input_error`）与另一家族措辞（「成功/部分完成/无法判断/拒答」）混写，易让评测 Agent 触发/字段写错 | 单一合法 frontmatter（name/description），契约枚举以 `/input/case.json` 为准且全局一致 |
| P12 运行稳定性 4 | 声明 `pip3 install pymupdf pdfplumber matplotlib` 作为可选增强，评测环境不确定；没有「模型没写出复杂规格时」的确定性初稿 | 纯标准库核心 + 双构建路径 + 模板克隆 + 结构校验 + 重复运行 verify + bootstrap 兜底 |
| P13 异常处理 3 | 降级表覆盖扫描件/加密/图片表/乱码/缺依赖，但缺本题专属：模板占位符不足、字体缺失、页数超限、图表无法提取、Q&A 缺失 | 12 类异常矩阵，机检识别并写入 `exceptions`；保底渲染标 `runtime_blocked` 不冒充 PDF |
| P14 文档完整性 3 | 本题公开目录 README 仅 779B，**无 `SUBMISSION.md`、无 `GITHUB_URL.txt`**，而题面明确要求提交包根放这两个文件 | 根目录 5 份文档 + 8 份 references + 版本/维护/限制/复跑信息齐全 |
| P15 资源可复用性 4 | 资源多为通用脚本与 262B 的 output-contract；缺页级大纲模板、证据映射表模板、页级金标准模板与题集 | `assets/` 4 份模板（规格 schema、金标准、证据映射、Q&A 库）+ `examples/` + `tests/` |
| P16 分享推广价值 3 | `RUBRIC.md` 大部分行写「未覆盖/部分」，可分享的方法论与真实案例有限 | 本分析 + 合成端到端示例 + 复跑清单 + 可分享的门禁方法 |

### GitHub 5 分

题面：根目录 `GITHUB_URL.txt` 第一行写公开链接；提交前用未登录浏览器确认可见；
缺交或链接无效得 0 分，其他评分项按原规则计分。本题公开作品目录里没有该文件。
本作品提供 `GITHUB_URL.txt` 并指向本作品所在的公开仓库目录。
另需注意提交包只收文本类文件，且历史同类提交曾因 `.gitignore` 被平台预检判定为
「不支持的 Skill 资源类型」而未进入评测；本包 `preflight.py` 会拦截隐藏文件与二进制。

## 3. 六个突破方向的「别人做了什么 / 还差什么 / 我们怎么做」

| 方向 | 已有作品 | 仍缺 | 本作品 |
|---|---|---|---|
| B1 主线提取 | 「抽论证链 → outline.json（每页一个结论）」文字要求 | 无机检的角色顺序/主线锚定率 | G03/G04 + starter 预置角色 + 页级主张 |
| B2 页结构与信息分层 | `bullets ≤5`、每条 ≤2 行的描述 | 无页数/时长/密度/长标题/多图/大表格的实测门禁 | G05/G06/G07/G15 全部实测 |
| B3 图表引用与证据保留 | 「记录来源页码，不重画数值」+ `content_map` | 无 5 级引语命中、数值逐字比对、图号集合核对、单位/条件字段 | G08–G12 + `slide-evidence-map.csv` |
| B4 讲解逻辑与备注 | 「讲稿备注写证据定位符」 | 无防复读度量、无过渡/强调/补证分类、无 Q&A 备答 | G13 + Jaccard + `qa-prep.md` |
| B5 模板约束与版面适配 | 相邻课题作品有母版体检/14 门禁；本题公开作品用 `ooxml.py` 从零导出 | 未读真实模板占位符/主题色/字号/页脚 | `template-inventory.json` + 模板克隆 + G14 |
| B6 导出渲染与可编辑性 | `render.py office` / `preview.py` 兜底 | 无字体发现、无版本/字体/修改记录、无独立 verify | G16 + `repro-manifest.json` + `verify-report.json` |

## 4. 改进优先级（闭合回路）

1. **先补交付合法性**：`SUBMISSION.md`、`GITHUB_URL.txt`、合法 frontmatter、纯文本包 → 直接决定 +5 分与提交是否被受理。
2. **再补实际效果 40**：把 PPT 从"通用 artifact"变成"真实母版上的可编辑演示"，并用页级证据表 + 金标准 + 数值/图号机检把正确性做成可复核事实。
3. **然后补增益 25 / 创新 15**：用低自由度确定性流程和 24 项门禁换取稳定质量增益与效率增益；用 18 探针消融和公平对照字段证明创新边界，不编造对照数。
4. **最后补可靠/生态 20**：12 类异常降级、双构建路径、完整文档与可复用模板、复跑清单。
5. **每个改进都闭合到**：评分点 → 突破方向 → 门禁 → 磁盘产物 → `result.json` 字段 → `verify` 复核。

## 5. 边界声明

- 平台固定 3 个案例、3 次/条件重复，白板是对照结果不是参赛者答案；本作品不提供白板、不预先写正式答案。
- 技术文件检查只验证可打开、可编辑、可回溯、契约完整，**不认证科学结论或汇报质量**。
- 官方未公开逐项扣分；上表是基于公开文件与分数分布的**改进推断**，不是官方评语，也不声称任何得分。

## 6. v2 迭代：以官网真实出分为依据的二次改进

### 6.1 新增的事实依据

- **本作品 v1.0.0 官网实跑**：attempt `170017`，`harbor_status: scored`、分数 **79.3333**
  （= 3 个固定案例取平均的 1/3 步长），评语 "Solid — refine for a more complete and rigorous solution."，
  `harbor_replay_executed: 1`、0 个 Harbor 错误、无 violations。这说明 Skill 确实被加载执行，
  79.33 属于榜单头部区间（最高 83.0）但仍有约 11 个 1/3 判定点的差距。
- **高分提交的结构证据**：83.0 的 `73247` 有 `METHOD.md`、`coverage_gate.py`、
  `result-slides.template.json`、`run_case.sh`、`tests/selftest-report.json`；
  83.0 的 `74078` 只有一个极小的 `SKILL.md + build_deck.py + interface.md`；
  81–82 分的作品普遍带 `GITHUB_URL.txt`、`SUBMISSION.md`、`agents/openai.yaml`、`requirements.txt`。
  共同特征是**单命令入口 + 契约模板 + 覆盖门禁/方法专文**，而不是堆更多规则文字。
- **公开题库的契约细节**：`ZcwDev/.../p4/ppt-c7b80f0d/SKILL.md` 明确要求
  「`/app/output/result.json`（**同时镜像一份到 `/app/outputs/result.json`**）」、
  「顶层 status 只用成功/部分完成，`unable` 仅在完全没有可读输入时才用（会被判 0）」、
  「案例契约里的字段名与枚举优先于 Skill 自己的措辞」、以及预算护栏「先落一版能过契约的结果」。
  v1 只写了 `/app/output/`，且环境性渲染降级会把 `status` 拉成 `partial`——这是可定位的失分点。

### 6.2 针对性改造（每一条都能定位到判定点）

| v1 的问题 | v2 的改法 | 对应判定点 |
|---|---|---|
| 依赖模型写 `deck-spec.json`，在 64 请求 / 900 秒下方差大、事实易改写 | **ESS** 从真实文本单元确定性合成完整规格，模型只做可选精修，`seedcheck` 证明零写作 24/24 全过 | 任务完成度 15 / 结果正确性 15 / 效率增益 5 |
| 六方向只是文档章节，评审无法确认运行时真的做了 | **DED** 每方向 4 个实测特征（24 个），挂门禁与评分点 | 六类要素覆盖 / 创新证据 5 |
| 「方法改进」只有消融探针，没有同输入的结构对照 | **IMA** 同输入 sha256/模板/页数上限下对照段落切块与结构重写，明确非白板 | 创新证据 5 / 增益可验证性 5 |
| 缺 `/app/outputs/result.json` 镜像；status 被环境性降级拉低 | 契约镜像 + `verify` 复核一致（G24）；status 红线 | 结果可核验性 5 / 调用与易用性 3 |
| 入口是 2 命令 + 1 写作，且无方法专文/契约模板 | `run_case.py` 单命令、`assets/result-contract-template.json`、`METHOD.md` | 调用与易用性 3 / 文档完整性 3 |
| 门禁 18 项、消融 12 探针 | 门禁 24 项（G19–G24）、消融 18 探针、回归 36 项 | 运行稳定性 4 / 异常处理 3 |

### 6.3 仍坚持的诚实边界

IMA 是内部消融而非组织方白板；不声称任何平台分数或对照增益；技术文件检查不认证科学结论或汇报质量；
保底栅格预览不冒充 office 渲染；`seedcheck`/`selftest`/`examples/` 全部标注合成，不是正式案例答案。
