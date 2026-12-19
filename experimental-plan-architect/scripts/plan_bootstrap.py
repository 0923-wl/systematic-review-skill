#!/usr/bin/env python3
"""Deterministic bootstrap for source-grounded experimental plans.

The evaluator may give the agent a complex case under a 900-second budget. This
command converts the real /input/case.json into a valid, reviewable first draft
without inventing scientific facts. The agent then refines scientific content
and reruns plan_audit.py. Standard library only; Python 3.10+.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

VERSION = "2.0.0"

CONTROL_PURPOSE = {
    "blank": "排除溶剂/载体、仪器基线和操作流程本身造成的背景信号",
    "negative": "排除非特异性结合、污染和假阳性",
    "positive": "证明检测体系与仪器处于可响应状态，排除假阴性",
    "dose": "建立剂量-响应关系，支持效应方向与阈值判断",
    "baseline": "提供干预前或标准条件下的比较基准",
    "reference": "用已知标准品/参考方法校准读数和批间差异",
    "vehicle": "排除溶剂或载体本身的影响",
    "control": "排除与该处理无关的背景因素",
}

RISK_TEMPLATES = [
    {
        "failure_mode": "污染或交叉反应",
        "criterion": "阴性对照出现预设阳性信号，或空白对照超出基线范围",
        "action": "停止该批次，隔离耗材，复核阴性/空白对照并重做",
        "stop_loss": "同一批次连续两次对照失败即停止后续样本",
        "alternative": "更换耗材批次并由设备负责人确认清洁流程",
        "status": "design_assumption",
    },
    {
        "failure_mode": "无信号或信号低于检出限",
        "criterion": "阳性对照未达到案例或手册规定的最低响应",
        "action": "检查试剂有效期、仪器状态和参数域，重跑阳性对照",
        "stop_loss": "阳性对照连续失败不改变参数外的设置",
        "alternative": "在案例允许域内调整检测参数或采用参考方法",
        "status": "design_assumption",
    },
    {
        "failure_mode": "重复性差",
        "criterion": "技术重复的变异超过案例给定阈值；若无阈值则标记为待确认",
        "action": "检查移液、混匀与温控一致性，增加独立重复",
        "stop_loss": "未确认变异来源前不据此下结论",
        "alternative": "先做小样本预实验再恢复正式样本量",
        "status": "design_assumption",
    },
    {
        "failure_mode": "样本量不足或入组失败",
        "criterion": "实际独立样本数低于案例要求的最小样本量",
        "action": "延长入组或缩减到仍能回答主要假设的方案",
        "stop_loss": "不得用技术重复冒充独立重复",
        "alternative": "记录结论范围限制并提交专家确认",
        "status": "design_assumption",
    },
    {
        "failure_mode": "设备排期或试剂不可用",
        "criterion": "预约窗口未覆盖步骤时长，或库存低于需求",
        "action": "调整到可用窗口或启动采购，保留原始需求记录",
        "stop_loss": "不可用依赖未解决时状态保持 blocked/partial",
        "alternative": "仅在合同允许的替代设备/耗材清单内替换",
        "status": "design_assumption",
    },
]


def as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, tuple):
        return list(value)
    return [value]


def as_dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def first_present(obj: Any, keys: Iterable[str], default: Any = None) -> Any:
    for key in keys:
        if isinstance(obj, dict) and obj.get(key) is not None:
            return obj[key]
    return default


def read_json(path: Path, default: Any = None) -> Any:
    try:
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        return default
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid JSON: {path}: {exc}") from exc


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def dec(value: Any) -> Optional[Decimal]:
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def num(value: Any, default: float = 0.0) -> float:
    d = dec(value)
    return float(d) if d is not None else default


def case_id_of(raw: Dict[str, Any], path: Path) -> str:
    return str(first_present(raw, ["case_id", "id", "caseId"], path.stem or "unknown-case"))


def goal_of(raw: Dict[str, Any]) -> str:
    candidates = [
        raw.get("goal"), raw.get("research_goal"), raw.get("objective"),
        raw.get("question"), raw.get("research_question"), raw.get("task"),
        raw.get("研究目标"), raw.get("目标"),
    ]
    task = as_dict(raw.get("task"))
    candidates.extend([task.get("goal"), task.get("description"), task.get("question")])
    for value in candidates:
        if isinstance(value, str) and value.strip():
            return value.strip()
        if isinstance(value, dict):
            nested = first_present(value, ["goal", "description", "text", "question"], "")
            if isinstance(nested, str) and nested.strip():
                return nested.strip()
    return ""


def parse_variables(goal: str) -> List[Dict[str, Any]]:
    text = goal or ""
    out: List[Dict[str, Any]] = []

    def add(kind: str, name: str, note: str) -> None:
        name = re.sub(r"\s+", " ", name).strip(" 。；;")
        if not name or any(v["name"] == name for v in out):
            return
        out.append({
            "kind": kind,
            "name": name,
            "operational_definition": "待根据论文方法/设备手册补全",
            "unit": "",
            "range": "",
            "measurement": "待根据案例材料补全",
            "note": note,
            "status": "needs_confirmation",
        })

    for pattern in [
        r"(?:effect|influence|impact|role)\s+of\s+(.+?)\s+on\s+(.+?)(?:[.;，。]|$)",
        r"(.+?)\s+对\s+(.+?)\s+的(?:影响|作用|效应)",
    ]:
        m = re.search(pattern, text, re.IGNORECASE)
        if m:
            add("independent", m.group(1), "自变量：研究目标中驱动变化的因素")
            add("dependent", m.group(2), "因变量：研究目标中要测量的结果")
            break
    m = re.search(r"(?:compare|comparison of)\s+(.+?)\s+(?:and|vs\.?|versus)\s+(.+?)(?:[.;，。]|$)", text, re.IGNORECASE)
    if m:
        add("group", m.group(1), "分组因素")
        add("group", m.group(2), "分组因素")
    if not out:
        for phrase in re.split(r"[,;，；。]", text):
            phrase = phrase.strip()
            if 2 <= len(phrase) <= 60:
                add("context", phrase, "从目标中析取的概念；变量类型待专家确认")
    return out[:8]


def normalize_evidence(raw: Dict[str, Any], case_path: Path) -> List[Dict[str, Any]]:
    rows = first_present(raw, ["evidence", "sources", "evidence_items"], [])
    if isinstance(rows, dict):
        rows = rows.get("evidence", [])
    out: List[Dict[str, Any]] = []
    for idx, item in enumerate(as_list(rows)):
        if not isinstance(item, dict):
            continue
        out.append({
            "id": str(first_present(item, ["id", "evidence_id"], f"E{idx+1}")),
            "source": str(first_present(item, ["source", "file", "path", "document"], case_path.name)),
            "locator": str(first_present(item, ["locator", "location", "page", "section"], "case.json")),
            "quote": str(first_present(item, ["quote", "text", "excerpt"], "")),
            "claim": str(first_present(item, ["claim", "finding"], "")),
            "status": str(item.get("status", "observed_fact")),
            "version": str(item.get("version", "")),
        })
    if not out:
        out.append({
            "id": "E1",
            "source": case_path.name,
            "locator": "case.json",
            "quote": "",
            "claim": "案例输入本身；具体文献/手册位置待 Agent 从原始材料抽取",
            "status": "observed_fact",
            "version": str(first_present(raw, ["version", "case_version"], "")),
        })
    return out


def normalize_resources(raw: Any) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw, dict):
        iterable = raw.items()
    elif isinstance(raw, list):
        iterable = []
        for idx, item in enumerate(as_list(raw)):
            if isinstance(item, dict):
                key = str(first_present(item, ["id", "resource_id", "equipment_id", "name"], idx))
                iterable.append((key, item))
    else:
        iterable = []
    for key, value in iterable:
        item = as_dict(value)
        rid = str(first_present(item, ["id", "resource_id", "equipment_id"], key))
        price = first_present(item, ["price", "cost", "unit_price", "cost_cny"], 0)
        duration = first_present(item, ["duration_h", "hours", "time_h", "duration"], 0)
        out[rid] = {
            **item,
            "id": rid,
            "name": str(first_present(item, ["name", "label", "step"], rid)),
            "model": str(first_present(item, ["model", "equipment_model", "specification"], "")),
            "cost": num(price),
            "duration_h": num(duration),
            "capacity": first_present(item, ["capacity", "max_capacity", "slots"], ""),
            "booking": first_present(item, ["booking", "booking_windows", "availability"], []),
            "unavailable": bool(item.get("unavailable", False)),
            "reagents": as_list(first_present(item, ["reagents", "consumables", "materials"], [])),
            "substitutes": as_list(item.get("substitutes", [])),
            "irreplaceable": bool(item.get("irreplaceable", False)),
        }
    return out


def normalize_domains(raw: Any) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw, dict):
        iterable = raw.items()
    elif isinstance(raw, list):
        iterable = []
        for idx, item in enumerate(as_list(raw)):
            if isinstance(item, dict):
                name = str(first_present(item, ["name", "parameter", "id"], idx))
                iterable.append((name, item))
    else:
        iterable = []
    for name, value in iterable:
        item = as_dict(value) if isinstance(value, dict) else {"value": value}
        allowed = first_present(item, ["allowed", "values", "domain", "options"])
        out[str(name)] = {
            **item,
            "name": str(name),
            "unit": str(first_present(item, ["unit", "units"], "")),
            "min": first_present(item, ["min", "minimum"]),
            "max": first_present(item, ["max", "maximum"]),
            "allowed": as_list(allowed) if allowed is not None else [],
            "step": first_present(item, ["step"]),
            "source": str(first_present(item, ["source", "basis", "provenance"], "")),
        }
    return out


def choose_value(domain: Dict[str, Any]) -> Any:
    for key in ["selected", "chosen", "preferred", "default", "value", "nominal"]:
        if domain.get(key) is not None:
            return domain[key]
    if domain.get("allowed"):
        return domain["allowed"][0]
    if domain.get("min") is not None:
        return domain["min"]
    return None


def build_parameters(domains: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for name, dom in domains.items():
        out.append({
            "name": name,
            "value": choose_value(dom),
            "unit": dom.get("unit", ""),
            "min": dom.get("min"),
            "max": dom.get("max"),
            "allowed": dom.get("allowed", []),
            "source": dom.get("source", ""),
            "basis": dom.get("basis", ""),
            "status": "observed_fact" if dom.get("source") else "design_assumption",
        })
    return out


def control_type(value: Any) -> str:
    text = str(value).strip().lower()
    for key in CONTROL_PURPOSE:
        if key in text:
            return key
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_") or "control"


def build_controls(raw: Dict[str, Any], evidence: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    required = first_present(raw, ["required_controls", "controls", "control_requirements"], [])
    out: List[Dict[str, Any]] = []
    for idx, item in enumerate(as_list(required)):
        if isinstance(item, str):
            ctype = control_type(item)
            name = item
            stated = ""
        elif isinstance(item, dict):
            ctype = control_type(first_present(item, ["type", "name", "control_type"], "control"))
            name = str(first_present(item, ["name", "type"], f"control-{idx+1}"))
            stated = str(first_present(item, ["purpose", "rationale", "confounder"], ""))
        else:
            continue
        out.append({
            "type": ctype,
            "name": name,
            "purpose": stated or CONTROL_PURPOSE.get(ctype, "排除与该处理无关的背景因素"),
            "level_or_dose": first_present(item, ["level", "dose", "level_or_dose"], "") if isinstance(item, dict) else "",
            "evidence_refs": [evidence[0]["id"]],
            "status": "observed_fact" if stated else "design_assumption",
        })
    return out


def steps_from_candidates(candidates: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    for cand in candidates:
        steps = first_present(cand, ["steps", "procedure", "protocol"], [])
        if isinstance(steps, list) and steps:
            out = []
            for idx, step in enumerate(steps):
                s = as_dict(step)
                out.append({
                    "id": str(first_present(s, ["id", "step_id"], f"S{idx+1}")),
                    "name": str(first_present(s, ["name", "step", "description"], f"step-{idx+1}")),
                    "equipment_id": str(first_present(s, ["equipment_id", "equipment", "resource_id"], "")),
                    "duration_h": num(first_present(s, ["duration_h", "duration", "hours"], 0)),
                    "cost": num(first_present(s, ["cost", "price"], 0)),
                    "reagents": as_list(first_present(s, ["reagents", "materials"], [])),
                    "parameters": as_dict(first_present(s, ["parameters", "settings"], {})),
                    "source_refs": as_list(s.get("source_refs", [])),
                    "depends_on": as_list(s.get("depends_on", [])),
                })
            return out
    return []


def build_steps(
    resources: Dict[str, Dict[str, Any]],
    candidates: List[Dict[str, Any]],
    evidence: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    # Resource contract is the authoritative source for schedulable steps.
    # Candidate steps are only a fallback when the case has no resource contract.
    out: List[Dict[str, Any]] = []
    ref = evidence[0]["id"] if evidence else "E1"
    for idx, (rid, res) in enumerate(resources.items(), 1):
        out.append({
            "id": f"S{idx}",
            "name": str(res.get("name") or rid),
            "equipment_id": rid,
            "model": res.get("model", ""),
            "duration_h": num(res.get("duration_h", 0)),
            "cost": num(res.get("cost", 0)),
            "reagents": as_list(res.get("reagents", [])),
            "parameters": as_dict(res.get("parameters", {})),
            "source_refs": [ref],
            "depends_on": [f"S{idx-1}"] if idx > 1 else [],
            "booking_window": res.get("booking", []),
            "capacity": res.get("capacity", ""),
        })
    if not out:
        out = steps_from_candidates(candidates)
    if not out:
        out.append({
            "id": "S1",
            "name": "待补充：依据材料定义可执行步骤",
            "equipment_id": "",
            "duration_h": 0,
            "cost": 0,
            "reagents": [],
            "parameters": {},
            "source_refs": [ref],
            "depends_on": [],
        })
    return out


def build_schedule(steps: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    cursor = 0.0
    out = []
    for step in steps:
        duration = num(step.get("duration_h", 0))
        out.append({
            "task_id": step.get("id", ""),
            "resource_id": step.get("equipment_id", ""),
            "start_h": cursor,
            "end_h": cursor + duration,
            "duration_h": duration,
            "depends_on": as_list(step.get("depends_on", [])),
        })
        cursor += duration
    return out


def constraint_rows(raw: Dict[str, Any], total_cost: float, total_hours: float) -> List[Dict[str, Any]]:
    constraints = as_dict(raw.get("constraints"))
    rows: List[Dict[str, Any]] = []

    def add(name: str, value: Any, limit: Any, unit: str, source: str) -> None:
        if limit is None or dec(limit) is None or dec(value) is None:
            return
        margin = float(dec(limit) - dec(value))
        rows.append({
            "constraint": name,
            "value": value,
            "limit": limit,
            "unit": unit,
            "signed_margin": margin,
            "decision": "pass" if margin >= 0 else "fail",
            "source": source,
        })

    add("budget", total_cost, first_present(constraints, ["max_cost", "budget", "cost_limit"]), "CNY", "case.constraints")
    add("duration", total_hours, first_present(constraints, ["max_time_h", "deadline_h", "time_limit_h"]), "h", "case.constraints")
    for item in as_list(first_present(raw, ["hard_constraints", "constraints_list", "rubrics"], [])):
        c = as_dict(item)
        if not c:
            continue
        name = str(first_present(c, ["name", "id", "lhs"], "constraint"))
        limit = first_present(c, ["limit", "rhs", "value"])
        rows.append({
            "constraint": name,
            "value": c.get("value"),
            "limit": limit,
            "unit": str(c.get("unit", "")),
            "signed_margin": "",
            "decision": "pending_explicit_check" if c.get("value") is None else "observed",
            "source": str(c.get("source", "case.hard_constraints")),
        })
    return rows


def build_plan(case_path: Path) -> Tuple[Dict[str, Any], List[Dict[str, Any]], Dict[str, Any]]:
    raw = as_dict(read_json(case_path, {}))
    case_id = case_id_of(raw, case_path)
    goal = goal_of(raw)
    evidence = normalize_evidence(raw, case_path)
    resources = normalize_resources(first_present(raw, ["resources", "resource_contract", "equipment", "prices"], {}))
    domains = normalize_domains(first_present(raw, ["parameter_domains", "domains", "parameters", "finite_domains"], {}))
    candidates = [as_dict(c) for c in as_list(first_present(raw, ["candidate_plans", "candidates", "plans", "versions"], []))]
    baselines = [as_dict(c) for c in as_list(first_present(raw, ["baseline", "original_plans", "原方案"], []))]
    steps = build_steps(resources, candidates, evidence)
    total_cost = sum(num(s.get("cost", 0)) for s in steps)
    total_hours = sum(num(s.get("duration_h", 0)) for s in steps)
    ev_ids = [e["id"] for e in evidence]

    plan = {
        "case_id": case_id,
        "source_case": str(case_path),
        "goal": goal,
        "hypothesis": goal or "研究目标为空，需从 task.md 与原始材料补全",
        "hypothesis_status": "observed_fact" if goal else "needs_confirmation",
        "variables": parse_variables(goal),
        "controls": build_controls(raw, evidence),
        "steps": steps,
        "parameters": build_parameters(domains),
        "resources": resources,
        "schedule": build_schedule(steps),
        "risks": [{**r, "evidence_refs": ev_ids} for r in RISK_TEMPLATES],
        "sources": evidence,
        "evidence": evidence,
        "confirmations": [
            {"item": "safety", "status": "needs_confirmation", "affects_steps": [s.get("id") for s in steps]},
            {"item": "ethics", "status": "needs_confirmation", "affects_steps": [s.get("id") for s in steps]},
            {"item": "equipment_availability", "status": "needs_confirmation", "affects_steps": [s.get("id") for s in steps]},
            {"item": "expert_review", "status": "needs_confirmation", "affects_steps": [s.get("id") for s in steps]},
        ],
        "assumptions": [
            "价格、库存、预约窗口和参数域仅按案例合同作为情景输入，不代表真实报价或安全审批。",
            "本初稿由确定性脚本生成；Agent 必须结合原始论文/手册/表格补足科学内容与证据定位。",
        ],
        "changes": [],
        "quality_gates": {
            "primary_endpoint": "待从材料确认",
            "acceptance_criteria": "待从材料确认",
            "missingness_rule": "待从材料确认",
            "independent_replicates": "待从材料确认，不得用技术重复替代",
        },
        "judgment_criteria": {
            "success": "主要终点达到案例给定判据且对照通过",
            "failure": "对照失败、参数越域、预算/时间/容量冲突或独立样本不足",
            "status": "design_assumption",
        },
        "total_cost": total_cost,
        "total_duration_h": total_hours,
        "hard_threshold_report": constraint_rows(raw, total_cost, total_hours),
        "candidate_plans": candidates,
        "baselines": baselines,
        "bootstrap_version": VERSION,
    }
    report = {
        "case_id": case_id,
        "goal_present": bool(goal),
        "resources": len(resources),
        "parameters": len(domains),
        "candidates": len(candidates),
        "steps": len(steps),
        "total_cost": total_cost,
        "total_duration_h": total_hours,
        "version": VERSION,
    }
    return plan, evidence, report


def main() -> int:
    parser = argparse.ArgumentParser(description="Bootstrap a checkable experimental plan from case.json")
    parser.add_argument("--case", required=True)
    parser.add_argument("--work", required=True)
    args = parser.parse_args()
    try:
        case_path = Path(args.case)
        work = Path(args.work)
        plan, evidence, report = build_plan(case_path)
        write_json(work / "plan.json", plan)
        if not (work / "evidence.json").exists():
            write_json(work / "evidence.json", {"evidence": evidence})
        write_json(work / "bootstrap.json", report)
        print(json.dumps({"plan": str(work / "plan.json"), "evidence": str(work / "evidence.json"), **report}, ensure_ascii=False))
        return 0
    except Exception as exc:  # noqa: BLE001 - CLI must fail honestly
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
