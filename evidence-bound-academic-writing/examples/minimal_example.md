# 最小调用示例（示例数据，非任何正式案例结果）

> 本页所有数值、文献与输出均为**虚构示例**，仅用于说明接口与完整使用流程；不得作为正式案例答案或事实依据。

## 示例输入

`/input/case.json`：
```json
{
  "case_id": "demo-case-001",
  "task": "依据实验记录撰写结果段与图注，保留来源定位",
  "output_contract": {
    "manuscript": "string",
    "status": "string",
    "evidence_map": "object",
    "uncertainties": "array"
  }
}
```

`/input/lab_notes.txt`：
```text
L1: 样本量 n = 24，处理组 12 只、对照组 12 只。
L2: 处理组平均表达量为 3.42 ± 0.31 ng/mL，对照组为 2.10 ± 0.28 ng/mL。
L3: 组间比较 p < 0.01。图 1 为两组表达量柱状图，图注未提供。
```

## 示例调用

```bash
mkdir -p /app/work /app/output
python /skills/weekly-skill/scripts/pipeline.py --input /input --work /app/work --output /app/output
python /skills/weekly-skill/scripts/audit.py contract --input /input --work /app/work
# 阅读 /app/work/contract_fields.json、/app/work/case_profile.json、/app/work/fact_candidates.json 与 /app/work/extracted/lab_notes__txt.txt
# 填写 /app/output/evidence_map.json 与 /app/output/manuscript.md，并尽早落盘一版 partial 的 result.json
python /skills/weekly-skill/scripts/audit.py --input /input --work /app/work --output /app/output
python /skills/weekly-skill/scripts/docx_export.py /app/output/manuscript.md /app/output/manuscript.docx
python /skills/weekly-skill/scripts/preview.py /app/output/manuscript.md /app/output/preview /app/output/manuscript.docx
# 若为改写任务：python /skills/weekly-skill/scripts/diff.py <原稿> /app/output/manuscript.md /app/output/diff.md
# 按 contract_fields.json 保留全部原始字段写出 /app/output/result.json，再次运行 audit.py 确认无 fail
```

## 示意输出（示例，非真实结果）

`manuscript.md` 片段：
```markdown
## 结果

在 24 个样本（处理组 12 只、对照组 12 只）中，处理组平均表达量为 3.42 ± 0.31 ng/mL，对照组为 2.10 ± 0.28 ng/mL，组间差异 p < 0.01。

图 1：[MISSING_IN_MATERIALS: figure caption]
图注：[MISSING_IN_MATERIALS: figure caption]
```

`evidence_map.json` 对应条目（示意）：
```json
{
  "claim_id": "E001",
  "section": "结果",
  "claim_text": "处理组平均表达量为 3.42 ± 0.31 ng/mL，对照组为 2.10 ± 0.28 ng/mL",
  "source_file": "lab_notes.txt",
  "source_locator": "L2",
  "verbatim_quote": "处理组平均表达量为 3.42 ± 0.31 ng/mL，对照组为 2.10 ± 0.28 ng/mL",
  "verification": "direct",
  "citation_keys": []
}
```

`result.json` 示意：按 `output_contract` 顶层给出 `manuscript`、`status: "partial"`（因图注缺失）、`evidence_map`、`uncertainties`（含 `missing` 项：图注未提供），并附三大块辅助字段 `deliverable`、`evidence_and_sources`、`version_and_boundaries` 以及 `change_records`、`manuscript_path`、`docx_path`、`audit_report_path`。
