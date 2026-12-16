#!/usr/bin/env python3
"""build_result.py — 组装 /app/output/result.json（系统性文献综述 Skill 阶段 7 使用）。

行为：
1. 读取 /app/work/state.json（Agent 在各阶段写入的中间状态，见下）；
2. 读取 /input/case.json 中的 output_contract（若有），把其中每个字段填入结果；
   state.json 里有的键直接取值，没有的填 "unable_to_determine"；
3. 附加 status / sources / uncertainty / change_records / case_id；
4. 写入 /app/output/result.json。

state.json 约定格式（Agent 在阶段 0-7 维护）：
{
  "case_id": "...",
  "status": "completed | partial | failed",
  "outputs": {"review_report": "/app/output/review_report.md", ...},
  "contract_fields": {"<output_contract 中的字段名>": <值>, ...},
  "uncertainty": ["材料缺失：...", "无法判断：...", "运行受限：..."],
  "change_records": [{"time": "...", "file": "...", "version": "v1.0->v1.1", "reason": "..."}]
}

纯标准库，无第三方依赖。路径可用 SLR_WORK / SLR_OUTPUT / SLR_CASE 环境变量覆盖。
"""
import json
import os
import sys

WORK = os.environ.get("SLR_WORK", "/app/work")
OUT = os.environ.get("SLR_OUTPUT", "/app/output")
CASE = os.environ.get("SLR_CASE", "/input/case.json")
UNKNOWN = "unable_to_determine"


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return default


def main():
    state = read_json(os.path.join(WORK, "state.json"), default={}) or {}
    case = read_json(CASE, default={}) or {}

    case_id = state.get("case_id") or case.get("case_id") or UNKNOWN

    # 1) output_contract：以 case.json 声明的字段为准，逐个填入
    contract = case.get("output_contract") or {}
    contract_fields = {}
    if isinstance(contract, dict):
        provided = state.get("contract_fields") or {}
        for key in contract.keys():
            contract_fields[key] = provided.get(key, UNKNOWN)
    # state 中额外提供了值但 contract 未声明的字段，也带上（不丢信息）
    for key, val in (state.get("contract_fields") or {}).items():
        contract_fields.setdefault(key, val)

    # 2) 标准信封字段
    result = {
        "case_id": case_id,
        "status": state.get("status", UNKNOWN),
        "result": contract_fields,
        "outputs": state.get("outputs", {}),
        "sources": state.get("sources", {
            "search_strategy": "/app/output/search_strategy.md",
            "screening_log": "/app/output/screening_log.csv",
            "quality_appraisal": "/app/output/quality_appraisal.md",
            "evidence_table": "/app/output/evidence_table.csv",
        }),
        "uncertainty": state.get("uncertainty", []),
        "change_records": state.get("change_records", []),
        "notes": state.get("notes",
                           "result.json 由 build_result.py 生成；"
                           "计数与论断回链见 screening_log.csv 与 evidence_table.csv。"),
    }

    os.makedirs(OUT, exist_ok=True)
    out_path = os.path.join(OUT, "result.json")
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    n_unknown = sum(1 for v in contract_fields.values() if v == UNKNOWN)
    print(f"[build_result] 写入 {out_path}")
    print(f"[build_result] case_id={case_id} status={result['status']} "
          f"contract 字段 {len(contract_fields)} 个（{n_unknown} 个 unable_to_determine）")
    if result["status"] != "completed":
        print("[build_result] 警告：状态非 completed，请确认已在 uncertainty 中说明受限原因")
    return 0


if __name__ == "__main__":
    sys.exit(main())
