#!/usr/bin/env python3
"""build_result.py — 组装 /app/output/result.json（系统性文献综述 Skill）。

职责：把 /app/work 的各阶段产物组装成结构化结果，写入 /app/output/result.json。
- 容错模式：state.json 缺失/损坏时自动扫描实际产物，推断 status，登记 outputs/sources，
  绝不留下空壳结果；
- 始终成功：任何异常都不阻断 result.json 写入（中断也留下诚实的部分结果）；
- 摘要合流：self_check.json 与 evidence_check.json 的摘要并入 notes；
- output_contract 兼容 dict 与字段名列表两种形态，缺失字段标 unable_to_determine
  并追加 uncertainty 说明。

state.json 约定格式（Agent 维护；缺失时进入容错模式）：
{
  "case_id": "...", "status": "running|completed|partial|failed",
  "outputs": {...}, "contract_fields": {...},
  "uncertainty": [...], "change_records": [...], "notes": "..."
}

纯标准库。路径可用 SLR_WORK / SLR_OUTPUT / SLR_CASE 环境变量覆盖。
"""
import json
import os
import sys

WORK = os.environ.get("SLR_WORK", "/app/work")
OUT = os.environ.get("SLR_OUTPUT", "/app/output")
CASE = os.environ.get("SLR_CASE", "/input/case.json")
UNKNOWN = "unable_to_determine"

ARTIFACT_KEYS = {  # 逻辑名 -> 文件名（在 /app/output 与 /app/work 中寻找）
    "review_report": ["review_report.md", "06_review.md"],
    "search_strategy": ["search_strategy.md", "01_search_strategy.md"],
    "screening_log": ["screening_log.csv", "04_screening_log.csv"],
    "prisma_counts": ["prisma_counts.md", "04_prisma_counts.md"],
    "quality_appraisal": ["quality_appraisal.md", "05_quality.md"],
    "quality_table": ["05_quality.csv"],
    "evidence_table": ["evidence_table.csv", "06_evidence_table.csv"],
    "runlog": ["runlog.md"],
    "criteria": ["03_criteria.md"],
}


def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError, UnicodeDecodeError):
        return default


def find_artifact(names):
    """在输出目录与工作目录中按优先级找产物，返回 (路径, 所在根)。"""
    for root in (OUT, WORK):
        for name in names:
            p = os.path.join(root, name)
            if os.path.isfile(p) and os.path.getsize(p) > 0:
                return p, root
    return None, None


def infer_status(state, outputs):
    """容错模式下的状态推断：有综述报告才算 completed 候选。"""
    declared = state.get("status")
    if declared in ("completed", "partial", "failed", "running"):
        base = declared
    else:
        base = UNKNOWN
    review = outputs.get("review_report")
    if base in (UNKNOWN, "running"):
        base = "completed" if review else ("partial" if outputs else "failed")
    return base


def main():
    state_raw = read_json(os.path.join(WORK, "state.json"), default={})
    state = state_raw if isinstance(state_raw, dict) else {}
    degraded = state_raw is None or not isinstance(state_raw, dict) or not state
    case = read_json(CASE, default={}) or {}
    if not isinstance(case, dict):
        case = {}

    case_id = state.get("case_id") or case.get("case_id") or UNKNOWN

    # 1) 产物登记：state 声明优先，缺失则扫描实际文件
    outputs = dict(state.get("outputs") or {})
    for key, names in ARTIFACT_KEYS.items():
        if not outputs.get(key):
            path, _ = find_artifact(names)
            if path:
                outputs[key] = path

    # 2) output_contract：dict 或字段名列表两种形态都兼容
    contract = case.get("output_contract") or {}
    contract_keys = []
    if isinstance(contract, dict):
        contract_keys = list(contract.keys())
    elif isinstance(contract, list):
        contract_keys = [str(k) for k in contract]
    provided = state.get("contract_fields") or {}
    if not isinstance(provided, dict):
        provided = {}
    contract_fields = {k: provided.get(k, UNKNOWN) for k in contract_keys}
    for k, v in provided.items():
        contract_fields.setdefault(k, v)

    # 3) 标准信封
    uncertainty = list(state.get("uncertainty") or [])
    n_unknown = sum(1 for v in contract_fields.values() if v == UNKNOWN)
    if n_unknown and case_id != UNKNOWN:
        uncertainty.append(
            f"无法判断：output_contract 有 {n_unknown} 个字段未能给出确定值（标为 unable_to_determine）")
    if degraded:
        uncertainty.append("运行受限：state.json 缺失或损坏，result.json 由 build_result.py 容错模式自动组装")

    notes = state.get("notes")
    if not notes:
        mode = state.get("mode", "?")
        notes = (f"result.json 由 build_result.py 生成（执行模式 {mode}）；"
                 "计数与论断回链见 screening_log.csv 与 evidence_table.csv。")
    self_check = read_json(os.path.join(WORK, "self_check.json"))
    if isinstance(self_check, dict) and "summary" in self_check:
        notes += f" 自检：{self_check['summary']}"
    ev_check = read_json(os.path.join(WORK, "evidence_check.json"))
    if isinstance(ev_check, dict) and "summary" in ev_check:
        notes += f" 证据链校验：{ev_check['summary']}"

    result = {
        "case_id": case_id,
        "status": infer_status(state, outputs),
        "result": contract_fields,
        "outputs": outputs,
        "sources": state.get("sources") or {
            k: v for k, v in outputs.items() if v
        },
        "uncertainty": uncertainty,
        "change_records": state.get("change_records") or [],
        "notes": notes,
    }

    # 4) 写入：绝不因任何异常而失败
    try:
        os.makedirs(OUT, exist_ok=True)
        out_path = os.path.join(OUT, "result.json")
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
    except OSError as e:  # 目录不可写等极端情况：打印到 stderr，仍返回 0
        print(f"[build_result] 致命：无法写入 result.json: {e}", file=sys.stderr)
        return 0

    print(f"[build_result] 写入 {OUT}/result.json | case_id={case_id} "
          f"status={result['status']} 产物 {len([v for v in outputs.values() if v])} 件 "
          f"contract 字段 {len(contract_fields)} 个（{n_unknown} 个 unable_to_determine）"
          + (" | 容错模式" if degraded else ""))
    if result["status"] != "completed":
        print("[build_result] 提示：状态非 completed，请确认 uncertainty 已说明受限原因")
    return 0


if __name__ == "__main__":
    sys.exit(main())
