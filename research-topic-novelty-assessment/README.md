# Research Topic & Novelty Assessment Skill v1.0

面向「科研选题与创新性评估」的 Agent 可调用 Skill：把一个模糊的研究设想与一批真实文献材料，转化为四项相互一致、可逐条复核的评估结论。

## 快速开始

```bash
python3 -B /skills/weekly-skill/scripts/topic_facts.py \
  --case /input/case.json --input-dir /input \
  --work /app/work --output /app/output

python3 -B /skills/weekly-skill/scripts/topic_validate.py audit \
  --case /input/case.json --result /app/output/result.json \
  --work /app/work --output /app/output

python3 -B /skills/weekly-skill/scripts/topic_validate.py verify-output \
  --case /input/case.json --output /app/output
```

第 1 步先落盘合法 `result.json` 与 `facts.json`；第 2 步由 Agent 按 `SKILL.md` 亲自读真实材料完成四项科学裁决；第 3 步审计证据链。

## 输入输出

- 输入：`/input/case.json`（含 `case_id`、`output_contract`、研究设想、创新声明、检索与纳排规则、约束）、`/input/task.md` 与真实材料（PDF、Markdown/TXT、CSV/TSV、XLSX/XLSM、BibTeX/RIS、JSON/JSONL、XML/YAML）。
- 输出：`/app/output/result.json`（保留原 `output_contract` 全部字段 + `case_id`，主字段 `result` 含四项交付）、`evidence.json`、`validation.json`、`output-check.json`；`/app/work/facts.json` 供 Agent 阅读。
- 四项交付：可检验问题定义、已有工作比较、创新点识别与覆盖判定、条件化可行性判断。
- 六类内容：问题拆解、检索覆盖、证据回链、冲突证据、综合结论、研究空白。

## 关键方法

1. **机器算事实，Agent 做判断**：脚本只输出逐字引文 + 精确 locator、词项重叠近邻线索、比较矩阵骨架和冲突句登记；不把统计重叠冒充新颖性结论。
2. **诚实初稿先落盘**：`partial` 骨架五类内容齐全、原因与判断标 `weak`，预算紧张时也可独立交付，避免零产物。
3. **证据四级**：`E1_source_fact` / `E2_computed_from_E1` / `E3_agent_judgement` / `E4_unconfirmed`，逐条可回指真实文件。
4. **冲突与边界守卫**：登记相反/局限证据并要求写明取舍；检索未命中只限定于本语料，不推断全局首创；可行性前提逐级标明来源或假设。

## 依赖与限制

- Python 3 标准库即可运行；`pypdf` 或 `fitz` 存在时自动用于 PDF，否则降级到标准库内容流解析。
- 不联网、不依赖个人文件、不提交正式案例答案、白板或虚构分数。
- 提交包仅含 UTF-8 文本文件（≤50 个、单文件 ≤500KB、总计 ≤2MB、无符号链接、无凭证）。

## 文件结构

```
SKILL.md                          触发条件、三步流程、五个必避陷阱
scripts/topic_facts.py            只读事实层与诚实完整骨架
scripts/topic_validate.py         证据链审计与输出校验
references/rubric-mapping.md      评分维度与突破方向映射
references/evidence-and-conflict.md 证据分级、定位与冲突取舍
references/novelty-and-feasibility.md 创新四分类与可行性五前提
references/data-formats.md        支持格式与异常处置
templates/                        结果、证据矩阵、评审表、核验清单
examples/                         最小示意输入与输出（非正式案例）
tests/test_topic.py               12 项回归测试（含反向验证）
SUBMISSION.md / GITHUB_URL.txt    提交说明与公开链接
```
