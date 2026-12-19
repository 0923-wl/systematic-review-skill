#!/usr/bin/env python3
"""Deterministic audit utilities for experimental-plan-architect.

The script never invents scientific facts. It reads the real case, plan,
evidence and resource contracts, then reports arithmetic, domain, control,
schedule, risk and output-contract violations.

Python 3.10+, standard library only.
"""

from __future__ import annotations

import argparse
import ast
import csv
import itertools
import json
import math
import operator
import re
import sys
from decimal import Decimal, InvalidOperation, getcontext
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

VERSION = "1.1.0"
getcontext().prec = 50

REQUIRED_ELEMENTS = [
    "hypothesis", "variables", "steps", "controls", "parameters", "resources", "risks",
]
CONFIRMATION_KEYS = ["safety", "ethics", "equipment_availability", "expert_review"]
CONTROL_ALIASES = {
    "空白": "blank", "blank": "blank", "阴性": "negative", "negative": "negative",
    "阳性": "positive", "positive": "positive", "剂量": "dose", "dose": "dose",
    "梯度": "dose", "gradient": "dose", "基线": "baseline", "baseline": "baseline",
    "标准": "reference", "reference": "reference", "vehicle": "blank", "对照": "control",
}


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


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except (FileNotFoundError, UnicodeDecodeError):
        return ""


def first_present(obj: Dict[str, Any], keys: Iterable[str], default: Any = None) -> Any:
    for key in keys:
        if isinstance(obj, dict) and key in obj and obj[key] is not None:
            return obj[key]
    return default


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


def to_decimal(value: Any) -> Optional[Decimal]:
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError):
        return None


def number(value: Any) -> Optional[float]:
    d = to_decimal(value)
    return float(d) if d is not None else None


def same_number(a: Any, b: Any, tol: float = 1e-6) -> bool:
    da, db = to_decimal(a), to_decimal(b)
    if da is None or db is None:
        return False
    return abs(da - db) <= Decimal(str(tol))


def control_key(value: Any) -> str:
    text = str(value or "").strip().lower()
    if not text:
        return ""
    for token, canonical in CONTROL_ALIASES.items():
        if token in text:
            return canonical
    return re.sub(r"[^a-z0-9]+", "_", text).strip("_")


def normalize_resources(raw: Any) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw, dict):
        for key, value in raw.items():
            if isinstance(value, dict):
                item = dict(value)
            else:
                item = {"value": value}
            item.setdefault("id", key)
            out[str(key)] = item
    elif isinstance(raw, list):
        for idx, value in enumerate(raw):
            if not isinstance(value, dict):
                continue
            key = str(first_present(value, ["id", "equipment_id", "name", "resource_id"], idx))
            item = dict(value)
            item.setdefault("id", key)
            out[key] = item
    return out


def normalize_domains(raw: Any) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    if isinstance(raw, dict):
        iterable: Iterable[Tuple[Any, Any]] = raw.items()
    elif isinstance(raw, list):
        iterable = []
        for idx, value in enumerate(raw):
            if isinstance(value, dict):
                name = first_present(value, ["name", "parameter", "id"], idx)
                iterable.append((name, value))
    else:
        iterable = []
    for key, value in iterable:
        name = str(key)
        if isinstance(value, dict):
            item = dict(value)
        elif isinstance(value, list):
            item = {"allowed": value}
        else:
            item = {"value": value}
        allowed = first_present(item, ["allowed", "values", "domain", "options"])
        if allowed is not None:
            item["allowed"] = as_list(allowed)
        item["source"] = item.get("source") or item.get("basis") or item.get("provenance") or ""
        out[name] = item
    return out


def normalize_candidates(raw: Any) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for idx, value in enumerate(as_list(raw)):
        if not isinstance(value, dict):
            continue
        cid = str(first_present(value, ["id", "candidate_id", "version", "name"], f"candidate-{idx+1}"))
        item = dict(value)
        item["id"] = cid
        out.append(item)
    return out


def normalize_case(raw: Any, case_path: Optional[Path] = None) -> Dict[str, Any]:
    raw = as_dict(raw)
    case_id = str(first_present(raw, ["case_id", "id", "caseId"], case_path.stem if case_path else "unknown-case"))
    goal = first_present(raw, ["goal", "research_goal", "objective", "question", "task", "研究目标", "目标"], "")
    resources_raw = first_present(raw, ["resources", "resource_contract", "equipment", "prices", "资源合同"], {})
    domains_raw = first_present(raw, ["parameter_domains", "domains", "parameters", "有限参数域"], {})
    candidates_raw = first_present(raw, ["candidate_plans", "candidates", "plans", "versions", "候选方案"], [])
    baseline_raw = first_present(raw, ["baseline", "original_plans", "original_plans_by_case", "原方案"], [])
    controls = first_present(raw, ["required_controls", "controls", "control_requirements", "对照要求"], [])
    constraints = first_present(raw, ["constraints", "requirements", "hard_thresholds", "rubrics", "约束"], {})
    output_contract = first_present(raw, ["output_contract", "outputContract", "outputs"], {})
    evidence = first_present(raw, ["evidence", "sources", "evidence_items"], [])
    return {
        "case_id": case_id,
        "raw": raw,
        "goal": goal,
        "resources": normalize_resources(resources_raw),
        "domains": normalize_domains(domains_raw),
        "candidates": normalize_candidates(candidates_raw),
        "baselines": normalize_candidates(baseline_raw),
        "required_controls": as_list(controls),
        "constraints": as_dict(constraints),
        "output_contract": output_contract,
        "evidence": evidence,
        "notes": raw.get("notes") or raw.get("description") or "",
    }


def normalize_plan(raw: Any, case_id: str) -> Dict[str, Any]:
    raw = as_dict(raw)
    if any(k in raw for k in ["plan", "candidate_plan", "selected_plan", "experimental_plan"]):
        inner = first_present(raw, ["plan", "candidate_plan", "selected_plan", "experimental_plan"], {})
        if isinstance(inner, dict):
            merged = dict(inner)
            for key in ["case_id", "changes", "revision_history", "routing"]:
                if key in raw and key not in merged:
                    merged[key] = raw[key]
            raw = merged
    plan = dict(raw)
    plan.setdefault("case_id", case_id)
    for key in REQUIRED_ELEMENTS + ["schedule", "sources", "confirmations", "assumptions", "changes"]:
        plan.setdefault(key, [] if key not in ["resources"] else {})
    if isinstance(plan["resources"], list):
        plan["resources"] = normalize_resources(plan["resources"])
    return plan


class Auditor:
    def __init__(
        self,
        case: Dict[str, Any],
        plan: Dict[str, Any],
        evidence: List[Dict[str, Any]],
        task_text: str = "",
    ) -> None:
        self.case = case
        self.plan = plan
        self.evidence = evidence if isinstance(evidence, list) else []
        self.task_text = task_text
        self.issues: List[Dict[str, Any]] = []
        self.warnings: List[Dict[str, Any]] = []
        self.checks: List[Dict[str, Any]] = []

    def add(self, severity: str, check: str, path: str, detail: str, **extra: Any) -> None:
        row = {"check": check, "path": path, "detail": detail}
        row.update(extra)
        (self.issues if severity == "issue" else self.warnings).append(row)

    def issue(self, check: str, path: str, detail: str, **extra: Any) -> None:
        self.add("issue", check, path, detail, **extra)

    def warn(self, check: str, path: str, detail: str, **extra: Any) -> None:
        self.add("warning", check, path, detail, **extra)

    def check_elements(self) -> None:
        for key in REQUIRED_ELEMENTS:
            value = self.plan.get(key)
            if value in (None, "", [], {}):
                self.issue("element", key, f"缺少必需要素：{key}")
            else:
                self.checks.append({"check": "element", "path": key, "status": "pass"})

    def check_variables(self) -> None:
        variables = as_list(self.plan.get("variables"))
        if not variables:
            return
        for idx, var in enumerate(variables):
            if not isinstance(var, dict):
                self.issue("variable_shape", f"variables[{idx}]", "变量必须是对象")
                continue
            name = var.get("name") or var.get("variable") or f"variables[{idx}]"
            for field in ["operational_definition", "unit", "measurement", "range"]:
                if not var.get(field):
                    self.issue("variable_field", f"variables[{idx}].{field}", f"变量 {name} 缺少 {field}")
            if var.get("kind") not in {"independent", "dependent", "group", "context", "confounder", "自变量", "因变量", "分组", "混杂"}:
                self.warn("variable_kind", f"variables[{idx}].kind", f"变量 {name} 的 kind 未明确，请人工确认")
            if not var.get("evidence_refs"):
                self.warn("variable_evidence", f"variables[{idx}].evidence_refs", f"变量 {name} 未给出证据引用")

    def check_controls(self) -> None:
        controls = as_list(self.plan.get("controls"))
        present = {control_key(first_present(c, ["type", "name", "control_type"], "")) for c in controls if isinstance(c, dict)}
        present.discard("")
        required = [control_key(c) for c in self.case["required_controls"]]
        for req in required:
            if req and req not in present:
                self.issue("control", "controls", f"缺少案例要求的对照类型：{req}")
        for idx, control in enumerate(controls):
            if not isinstance(control, dict):
                self.issue("control_shape", f"controls[{idx}]", "对照必须是对象")
                continue
            ctype = first_present(control, ["type", "name", "control_type"], f"controls[{idx}]")
            if not (control.get("purpose") or control.get("confounder")):
                self.warn("control_purpose", f"controls[{idx}].purpose", f"对照 {ctype} 未说明排除哪类混杂")
            if not control.get("level_or_dose") and not control.get("dose"):
                self.warn("control_level", f"controls[{idx}].level_or_dose", f"对照 {ctype} 未写水平/剂量/处理条件")
        if present and present <= {"blank"}:
            self.warn("control_single_blank", "controls", "只有空白对照，可能不足以排除阳性/阴性/剂量混杂")

    def parameter_value(self, param: Dict[str, Any]) -> Any:
        for key in ["value", "chosen", "setting", "selected_value"]:
            if key in param:
                return param[key]
        return None

    def domain_for(self, name: str) -> Optional[Dict[str, Any]]:
        if name in self.case["domains"]:
            return self.case["domains"][name]
        norm = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
        for key, domain in self.case["domains"].items():
            if re.sub(r"[^a-z0-9]+", "_", key.lower()).strip("_") == norm:
                return domain
        return None

    @staticmethod
    def in_domain(value: Any, domain: Dict[str, Any]) -> bool:
        if value is None:
            return False
        allowed = domain.get("allowed")
        if allowed is not None:
            for item in as_list(allowed):
                if item == value or str(item) == str(value) or same_number(item, value):
                    return True
            return False
        num = number(value)
        lo, hi = number(domain.get("min")), number(domain.get("max"))
        if num is not None:
            if lo is not None and num < lo:
                return False
            if hi is not None and num > hi:
                return False
            return True
        return str(value) in {str(x) for x in as_list(domain.get("values", []))}

    def check_parameters(self) -> None:
        params = as_list(self.plan.get("parameters"))
        for idx, param in enumerate(params):
            if not isinstance(param, dict):
                self.issue("parameter_shape", f"parameters[{idx}]", "参数必须是对象")
                continue
            name = str(first_present(param, ["name", "parameter"], f"parameters[{idx}]"))
            value = self.parameter_value(param)
            domain = self.domain_for(name)
            if domain is None:
                self.warn("domain_missing", f"parameters[{idx}].value", f"案例未给出参数 {name} 的定义域")
            else:
                if value is None:
                    self.warn("parameter_value_missing", f"parameters[{idx}].value", f"参数 {name} 未给出选定值")
                elif not self.in_domain(value, domain):
                    self.issue("domain", f"parameters[{idx}].value", f"参数 {name} 的值 {value!r} 超出案例有限域")
                for field, key in [("min", "min"), ("max", "max"), ("allowed", "allowed")]:
                    if field in domain and field not in param:
                        param[field] = domain[field]
                if not param.get("unit") and domain.get("unit"):
                    param["unit"] = domain["unit"]
            if not param.get("source") and not param.get("basis"):
                self.warn("parameter_source", f"parameters[{idx}].source", f"参数 {name} 未标注来源/依据")

    def resource_ids(self) -> set:
        return set(self.case["resources"].keys()) | set(as_dict(self.plan.get("resources")).keys())

    def check_steps(self) -> Tuple[Decimal, Decimal]:
        steps = as_list(self.plan.get("steps"))
        total_cost = Decimal("0")
        total_hours = Decimal("0")
        if not steps:
            return total_cost, total_hours
        ids = self.resource_ids()
        for idx, step in enumerate(steps):
            if not isinstance(step, dict):
                self.issue("step_shape", f"steps[{idx}]", "步骤必须是对象")
                continue
            equipment = first_present(step, ["equipment_id", "equipment", "resource_id", "device"], "")
            if not equipment:
                self.issue("step_resource", f"steps[{idx}].equipment_id", "步骤未绑定设备/资源")
            elif ids and str(equipment) not in {str(i) for i in ids}:
                self.issue("step_resource", f"steps[{idx}].equipment_id", f"步骤绑定了合同外资源 {equipment!r}")
            cost = to_decimal(first_present(step, ["cost", "price", "cost_cny"], 0))
            hours = to_decimal(first_present(step, ["duration_h", "duration", "hours", "time_h"], 0))
            if cost is None:
                self.issue("cost_type", f"steps[{idx}].cost", "步骤成本不是数值")
            else:
                total_cost += cost
            if hours is None:
                self.issue("duration_type", f"steps[{idx}].duration_h", "步骤时长不是数值")
            else:
                total_hours += hours
            if not step.get("reagents") and not step.get("materials"):
                self.warn("step_materials", f"steps[{idx}].reagents", "步骤未列出试剂/耗材")
            if not step.get("source_refs"):
                self.warn("step_source", f"steps[{idx}].source_refs", "步骤未给出依据引用")
        return total_cost, total_hours

    def check_arithmetic(self, total_cost: Decimal, total_hours: Decimal) -> Dict[str, Any]:
        computed = {
            "total_cost": str(total_cost),
            "total_duration_h": str(total_hours),
            "steps": len(as_list(self.plan.get("steps"))),
        }
        declared_cost = first_present(self.plan, ["total_cost", "cost_total", "budget_total"])
        declared_hours = first_present(self.plan, ["total_duration_h", "duration_total_h", "total_hours"])
        if declared_cost is not None and not same_number(declared_cost, str(total_cost)):
            self.issue("cost_arithmetic", "total_cost", f"声明总价 {declared_cost!r} 与逐项重算 {total_cost} 不一致")
        if declared_hours is not None and not same_number(declared_hours, str(total_hours)):
            self.issue("duration_arithmetic", "total_duration_h", f"声明总时长 {declared_hours!r} 与逐项重算 {total_hours} 不一致")
        cons = self.case["constraints"]
        max_cost = first_present(cons, ["max_cost", "budget", "cost_limit", "预算上限"])
        max_time = first_present(cons, ["max_time_h", "deadline_h", "time_limit_h", "时间上限"])
        if max_cost is not None and number(max_cost) is not None and total_cost > Decimal(str(max_cost)):
            self.issue("budget", "total_cost", f"重算成本 {total_cost} 超出预算 {max_cost}")
        if max_time is not None and number(max_time) is not None and total_hours > Decimal(str(max_time)):
            self.issue("time", "total_duration_h", f"重算时长 {total_hours} 超出时间上限 {max_time}")
        if max_cost is None:
            self.warn("budget_missing", "constraints.max_cost", "案例未给出预算上限，无法判定预算可行性")
        if max_time is None:
            self.warn("time_missing", "constraints.max_time_h", "案例未给出时间上限，无法判定排期可行性")
        return computed

    def booking_contract(self) -> Dict[str, List[Dict[str, Any]]]:
        out: Dict[str, List[Dict[str, Any]]] = {}
        for rid, res in self.case["resources"].items():
            windows = first_present(res, ["booking", "booking_windows", "availability"], [])
            if isinstance(windows, dict):
                windows = [windows]
            rows = []
            for window in as_list(windows):
                if isinstance(window, dict):
                    rows.append(window)
            if rows:
                out[rid] = rows
        extra = first_present(self.case["raw"], ["booking_contract", "booking", "schedule_contract"], {})
        if isinstance(extra, dict):
            for rid, value in extra.items():
                out[str(rid)] = [value] if isinstance(value, dict) else [v for v in as_list(value) if isinstance(v, dict)]
        elif isinstance(extra, list):
            for idx, value in enumerate(extra):
                if isinstance(value, dict):
                    rid = str(first_present(value, ["resource_id", "equipment_id", "id"], idx))
                    out.setdefault(rid, []).append(value)
        return out

    def check_schedule(self) -> None:
        schedule = as_list(self.plan.get("schedule"))
        if not schedule:
            self.warn("schedule_missing", "schedule", "计划未给出显式排期，无法检查设备容量与截止时间")
            return
        bookings = self.booking_contract()
        tasks: Dict[str, Dict[str, Any]] = {}
        for idx, item in enumerate(schedule):
            if not isinstance(item, dict):
                self.issue("schedule_shape", f"schedule[{idx}]", "排期条目必须是对象")
                continue
            tid = str(first_present(item, ["task_id", "id"], f"task-{idx}"))
            rid = str(first_present(item, ["resource_id", "equipment_id", "equipment"], ""))
            start, end = number(item.get("start_h")), number(item.get("end_h"))
            if not rid:
                self.issue("schedule_resource", f"schedule[{idx}].resource_id", f"任务 {tid} 未绑定资源")
            if start is None or end is None:
                self.issue("schedule_time", f"schedule[{idx}]", f"任务 {tid} 的 start_h/end_h 缺失或非数值")
            elif end < start:
                self.issue("schedule_interval", f"schedule[{idx}]", f"任务 {tid} 的 end_h 早于 start_h")
            tasks[tid] = item
            if rid in bookings and start is not None and end is not None:
                covered = any(
                    number(first_present(w, ["start_h", "start"], 0)) is not None
                    and number(first_present(w, ["end_h", "end"], 0)) is not None
                    and number(first_present(w, ["start_h", "start"], 0)) <= start
                    and end <= number(first_present(w, ["end_h", "end"], 0))
                    for w in bookings[rid]
                )
                if not covered:
                    self.issue("booking_window", f"schedule[{idx}]", f"任务 {tid} 超出资源 {rid} 的预约窗口")
        for tid, item in tasks.items():
            deps = as_list(item.get("depends_on"))
            start = number(item.get("start_h"))
            for dep in deps:
                parent = tasks.get(str(dep))
                if parent is None:
                    self.issue("dependency", f"schedule[{tid}].depends_on", f"任务 {tid} 依赖不存在的任务 {dep}")
                elif start is not None and number(parent.get("end_h")) is not None and start < number(parent.get("end_h")):
                    self.issue("dependency", f"schedule[{tid}].start_h", f"任务 {tid} 在前置任务 {dep} 完成前开始")
        deadline = first_present(self.case["constraints"], ["deadline_h", "max_time_h", "time_limit_h"])
        if deadline is not None:
            for idx, item in enumerate(schedule):
                end = number(as_dict(item).get("end_h"))
                if end is not None and number(deadline) is not None and end > number(deadline):
                    self.issue("deadline", f"schedule[{idx}].end_h", f"任务完成时间 {end} 超过截止时间 {deadline}")
        for rid, windows in bookings.items():
            rid_tasks = [t for t in schedule if isinstance(t, dict) and str(first_present(t, ["resource_id", "equipment_id", "equipment"], "")) == rid]
            capacity_values = [number(w.get("capacity")) for w in windows if number(w.get("capacity")) is not None]
            capacity = min(capacity_values) if capacity_values else None
            if capacity is None:
                continue
            for i, a in enumerate(rid_tasks):
                a_start, a_end = number(a.get("start_h")), number(a.get("end_h"))
                if a_start is None or a_end is None:
                    continue
                overlap = 0
                for j, b in enumerate(rid_tasks):
                    if i == j:
                        continue
                    b_start, b_end = number(b.get("start_h")), number(b.get("end_h"))
                    if b_start is None or b_end is None:
                        continue
                    if a_start < b_end and b_start < a_end:
                        overlap += 1
                if overlap + 1 > capacity:
                    self.issue("capacity", f"schedule.resource={rid}", f"资源 {rid} 在 [{a_start},{a_end}) 存在容量冲突：{overlap+1} > {capacity}")

    def check_risks(self) -> None:
        risks = as_list(self.plan.get("risks"))
        for idx, risk in enumerate(risks):
            if not isinstance(risk, dict):
                self.issue("risk_shape", f"risks[{idx}]", "风险条目必须是对象")
                continue
            name = first_present(risk, ["failure_mode", "failure", "risk"], f"risks[{idx}]")
            for field in ["criterion", "action"]:
                if not risk.get(field):
                    self.issue("risk_criterion" if field == "criterion" else "risk_action", f"risks[{idx}].{field}", f"风险 {name} 缺少 {field}")
            if not risk.get("stop_loss"):
                self.warn("risk_stop_loss", f"risks[{idx}].stop_loss", f"风险 {name} 未写明止损点")
            if not risk.get("alternative"):
                self.warn("risk_alternative", f"risks[{idx}].alternative", f"风险 {name} 未给出替代路径")

    def check_evidence(self) -> None:
        evidence_ids = {str(e.get("id")) for e in self.evidence if isinstance(e, dict) and e.get("id")}
        if not evidence_ids:
            self.warn("evidence_missing", "evidence", "未提供证据条目；科学事实无法独立复核")
        for idx, ev in enumerate(self.evidence):
            if not isinstance(ev, dict):
                self.issue("evidence_shape", f"evidence[{idx}]", "证据条目必须是对象")
                continue
            for field in ["source", "locator", "claim"]:
                if not ev.get(field):
                    self.warn("evidence_field", f"evidence[{idx}].{field}", f"证据 {ev.get('id', idx)} 缺少 {field}")
            if ev.get("status") == "observed_fact" and not ev.get("quote"):
                self.warn("evidence_quote", f"evidence[{idx}].quote", f"观察事实 {ev.get('id', idx)} 缺少原文片段")
        for section in ["variables", "steps", "controls", "risks", "parameters"]:
            for idx, item in enumerate(as_list(self.plan.get(section))):
                if not isinstance(item, dict):
                    continue
                refs = as_list(item.get("evidence_refs") or item.get("source_refs"))
                for ref in refs:
                    ref_id = ref if isinstance(ref, str) else str(first_present(ref, ["id", "source"], ""))
                    if evidence_ids and ref_id and ref_id not in evidence_ids:
                        self.warn("evidence_ref", f"{section}[{idx}].evidence_refs", f"引用 {ref_id} 未在证据表中找到")

    def check_confirmations(self) -> None:
        conf = as_dict(self.plan.get("confirmations"))
        if not conf:
            self.issue("confirmations", "confirmations", "未列出安全/伦理/设备/专家确认项")
            return
        for key in CONFIRMATION_KEYS:
            if key not in conf and not any(key in str(k) for k in conf.keys()):
                self.issue("confirmation", f"confirmations.{key}", f"缺少确认项：{key}")
            elif as_dict(conf.get(key)).get("status") == "confirmed" and not as_dict(conf.get(key)).get("evidence"):
                self.warn("confirmation_evidence", f"confirmations.{key}", f"确认项 {key} 声称已确认但无证据/负责人")

    def check_changes(self) -> None:
        if not self.case["baselines"]:
            return
        changes = as_list(self.plan.get("changes"))
        if not changes:
            self.issue("changes", "changes", "案例提供 baseline，但修订方案无逐项变更记录")
            return
        for idx, change in enumerate(changes):
            if not isinstance(change, dict):
                self.issue("change_shape", f"changes[{idx}]", "变更记录必须是对象")
                continue
            for field in ["field", "from", "to", "reason"]:
                if field not in change:
                    self.warn("change_field", f"changes[{idx}].{field}", f"变更记录缺少 {field}")
            if not change.get("impact_on_scope"):
                self.warn("change_impact", f"changes[{idx}].impact_on_scope", "变更未说明对结论范围的影响")

    def run(self) -> Dict[str, Any]:
        self.check_elements()
        self.check_variables()
        self.check_controls()
        self.check_parameters()
        total_cost, total_hours = self.check_steps()
        arithmetic = self.check_arithmetic(total_cost, total_hours)
        self.check_schedule()
        self.check_risks()
        self.check_evidence()
        self.check_confirmations()
        self.check_changes()
        score = max(0, min(100, 100 - 10 * len(self.issues) - 2 * len(self.warnings)))
        return {
            "id": str(self.plan.get("id") or self.plan.get("plan_id") or self.plan.get("selected_plan") or "generated"),
            "valid": not self.issues,
            "score": score,
            "issues": self.issues,
            "warnings": self.warnings,
            "checks": self.checks,
            "arithmetic": arithmetic,
            "hypothesis": self.plan.get("hypothesis"),
            "variables": as_list(self.plan.get("variables")),
            "controls": as_list(self.plan.get("controls")),
            "steps": as_list(self.plan.get("steps")),
            "parameters": as_list(self.plan.get("parameters")),
            "resources": as_dict(self.plan.get("resources")),
            "schedule": as_list(self.plan.get("schedule")),
            "risks": as_list(self.plan.get("risks")),
            "sources": as_list(self.plan.get("sources")),
            "evidence": as_list(self.plan.get("evidence")),
            "confirmations": self.plan.get("confirmations"),
            "assumptions": as_list(self.plan.get("assumptions")),
            "changes": as_list(self.plan.get("changes")),
            "revision_history": as_list(self.plan.get("revision_history")),
            "quality_gates": self.plan.get("quality_gates"),
            "judgment_criteria": self.plan.get("judgment_criteria"),
            "hard_threshold_report": self.plan.get("hard_threshold_report"),
            "counts": {
                "issues": len(self.issues),
                "warnings": len(self.warnings),
                "variables": len(as_list(self.plan.get("variables"))),
                "controls": len(as_list(self.plan.get("controls"))),
                "parameters": len(as_list(self.plan.get("parameters"))),
                "steps": len(as_list(self.plan.get("steps"))),
                "risks": len(as_list(self.plan.get("risks"))),
                "schedule_tasks": len(as_list(self.plan.get("schedule"))),
            },
        }


def load_evidence(work: Path, case: Dict[str, Any]) -> List[Dict[str, Any]]:
    evidence = read_json(work / "evidence.json", [])
    rows = evidence.get("evidence") if isinstance(evidence, dict) else evidence
    if not rows:
        rows = case.get("evidence")
    out = [row for row in as_list(rows) if isinstance(row, dict)]
    if isinstance(case["evidence"], dict):
        out.extend([row for row in as_list(case["evidence"].get("evidence")) if isinstance(row, dict)])
    return out


def contract_value(
    key: Any,
    case: Dict[str, Any],
    plan: Dict[str, Any],
    audit: Dict[str, Any],
    validation: Dict[str, Any],
    selected_eval: Dict[str, Any],
) -> Any:
    """Map a common output-contract field name to an honest computed value."""
    name = str(key).strip().lower()
    selected = validation.get("selected")
    selected_plan = plan
    if selected != audit.get("generated", {}).get("id"):
        for cand in case["candidates"]:
            if str(cand.get("id")) == str(selected):
                selected_plan = normalize_plan(cand.get("plan") or cand, case["case_id"])
                break
    generated = audit.get("generated", {}) if isinstance(audit.get("generated"), dict) else {}

    def pv(field: str) -> Any:
        value = selected_plan.get(field)
        return generated.get(field) if value in (None, "", [], {}) else value

    table: Dict[str, Any] = {
        "case_id": case["case_id"],
        "status": "complete" if selected_eval.get("valid") and selected_eval.get("counts", {}).get("issues") == 0 else "partial",
        "valid": bool(selected_eval.get("valid")),
        "selected_plan": selected,
        "selected_plan_id": selected,
        "selected_version": selected,
        "plan_id": selected,
        "plan": selected_plan,
        "experiment_plan": selected_plan,
        "experimental_plan": selected_plan,
        "hypothesis": pv("hypothesis"),
        "variables": pv("variables"),
        "controls": pv("controls"),
        "steps": pv("steps"),
        "experimental_steps": pv("steps"),
        "procedure": pv("steps"),
        "parameters": pv("parameters"),
        "parameter_ranges": pv("parameters"),
        "resources": pv("resources"),
        "equipment": pv("resources"),
        "equipment_materials": pv("resources"),
        "materials": pv("resources"),
        "schedule": pv("schedule"),
        "timeline": pv("schedule"),
        "time_cost": pv("schedule"),
        "risks": pv("risks"),
        "failure_modes": pv("risks"),
        "risk_and_contingency": pv("risks"),
        "evidence": audit.get("evidence"),
        "sources": [e.get("source") for e in as_list(audit.get("evidence")) if isinstance(e, dict) and e.get("source")],
        "evidence_locators": [e.get("locator") for e in as_list(audit.get("evidence")) if isinstance(e, dict) and e.get("locator")],
        "confirmations": pv("confirmations"),
        "expert_confirmations": pv("confirmations"),
        "safety_ethics": pv("confirmations"),
        "changes": pv("changes"),
        "revisions": pv("changes"),
        "change_log": pv("changes"),
        "revision_history": pv("revision_history"),
        "quality_gates": pv("quality_gates"),
        "judgment_criteria": pv("judgment_criteria"),
        "decision_criteria": pv("judgment_criteria"),
        "uncertainty": [w["detail"] for w in audit["generated"]["warnings"]] + [str(x) for x in as_list(pv("assumptions")) if x],
        "uncertainties": [w["detail"] for w in audit["generated"]["warnings"]] + [str(x) for x in as_list(pv("assumptions")) if x],
        "validation": validation,
        "audit": audit,
        "comparison": validation.get("ranking"),
        "candidate_comparison": validation.get("ranking"),
        "feasible": bool(selected_eval.get("valid")),
        "feasibility": {
            "valid": bool(selected_eval.get("valid")),
            "issues": selected_eval.get("counts", {}).get("issues"),
            "warnings": selected_eval.get("counts", {}).get("warnings"),
            "arithmetic": selected_eval.get("arithmetic"),
        },
        "hard_constraints": pv("hard_threshold_report"),
        "hard_threshold_report": pv("hard_threshold_report"),
        "total_cost": selected_eval.get("arithmetic", {}).get("total_cost"),
        "cost": selected_eval.get("arithmetic", {}).get("total_cost"),
        "total_duration_h": selected_eval.get("arithmetic", {}).get("total_duration_h"),
        "duration_h": selected_eval.get("arithmetic", {}).get("total_duration_h"),
        "score_local_audit": selected_eval.get("score"),
        "version": VERSION,
    }
    if name in table:
        return table[name]
    for alias, value in table.items():
        compact = re.sub(r"[^a-z0-9]", "", alias)
        if compact and compact in re.sub(r"[^a-z0-9]", "", name):
            return value
    return None


def make_result(
    case: Dict[str, Any],
    plan: Dict[str, Any],
    audit: Dict[str, Any],
    validation: Dict[str, Any],
    selected_eval: Dict[str, Any],
) -> Dict[str, Any]:
    issues = selected_eval["counts"]["issues"]
    status = "complete" if issues == 0 and selected_eval["valid"] else "partial"
    if any(i.get("check") in {"budget", "time", "capacity", "deadline"} for i in selected_eval["issues"]):
        status = "blocked"
    uncertainties = [w["detail"] for w in audit["generated"]["warnings"]]
    uncertainties.extend(str(x) for x in as_list(plan.get("assumptions")) if x)
    generated = audit.get("generated", {}) if isinstance(audit.get("generated"), dict) else {}

    def rv(field: str) -> Any:
        value = plan.get(field)
        return generated.get(field) if value in (None, "", [], {}) else value

    result: Dict[str, Any] = {
        "case_id": case["case_id"],
        "task": "experimental-plan-design",
        "status": status,
        "valid": bool(selected_eval.get("valid")),
        "score_local_audit": selected_eval.get("score"),
        "selected_plan": validation["selected"],
        "selected_evaluation": {
            "id": selected_eval.get("id"),
            "valid": selected_eval.get("valid"),
            "counts": selected_eval.get("counts"),
            "arithmetic": selected_eval.get("arithmetic"),
        },
        "deliverables": {
            "plan": "plan.json",
            "validation": "validation.json",
            "comparison": "comparison.csv",
            "audit": "audit.json",
            "bootstrap": "bootstrap.json",
        },
        "counts": selected_eval.get("counts"),
        "routing": {
            "uncertainty": uncertainties,
            "needs_confirmation": as_list(plan.get("confirmations")),
            "conflicts": [i["detail"] for i in selected_eval["issues"] if i.get("check") in {"budget", "time", "capacity", "deadline", "domain"}],
        },
        "sources": [e.get("source") for e in as_list(audit.get("evidence")) if isinstance(e, dict) and e.get("source")],
        "evidence": audit.get("evidence"),
        "changes": as_list(rv("changes")),
        "revision_history": as_list(rv("revision_history")),
        "experiment_plan": plan,
        "hypothesis": rv("hypothesis"),
        "variables": rv("variables"),
        "controls": rv("controls"),
        "steps": rv("steps"),
        "parameters": rv("parameters"),
        "resources": rv("resources"),
        "schedule": rv("schedule"),
        "risks": rv("risks"),
        "confirmations": rv("confirmations"),
        "quality_gates": rv("quality_gates"),
        "judgment_criteria": rv("judgment_criteria"),
        "hard_threshold_report": rv("hard_threshold_report"),
        "audit": audit,
        "validation": validation,
        "version": VERSION,
    }
    contract = case.get("output_contract")
    fields: List[Any] = []
    if isinstance(contract, dict):
        fields = as_list(contract.get("fields") or contract.get("required_fields") or [])
        fields = list(contract.keys()) + fields
    elif isinstance(contract, list):
        fields = list(contract)
    for key in fields:
        key_str = str(key)
        result[key_str] = contract_value(key_str, case, plan, audit, validation, selected_eval)
    return result


def cmd_preflight(args: argparse.Namespace) -> int:
    case_path = Path(args.case)
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    errors: List[str] = []
    try:
        raw = read_json(case_path, {})
    except ValueError as exc:
        raw = {}
        errors.append(str(exc))
    case = normalize_case(raw, case_path)
    task_text = read_text(Path(args.task)) if args.task else ""
    if not task_text:
        errors.append("task.md 缺失或为空")
    materials = []
    input_dir = case_path.parent
    if input_dir.exists():
        materials = [str(p.name) for p in sorted(input_dir.iterdir()) if p.is_file()]
    preflight = {
        "case_id": case["case_id"],
        "case_path": str(case_path),
        "task_present": bool(task_text),
        "materials": materials,
        "output_contract": case["output_contract"],
        "resource_contract_ids": sorted(case["resources"].keys()),
        "parameter_domains": sorted(case["domains"].keys()),
        "required_controls": case["required_controls"],
        "constraints": case["constraints"],
        "errors": errors,
        "version": VERSION,
    }
    write_json(work / "preflight.json", preflight)
    print(json.dumps({"preflight": str(work / "preflight.json"), "errors": errors}, ensure_ascii=False))
    return 1 if errors else 0


def cmd_audit(args: argparse.Namespace) -> int:
    try:
        raw_case = read_json(Path(args.case), {})
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    case = normalize_case(raw_case, Path(args.case))
    plan_raw = read_json(Path(args.plan))
    if plan_raw is None:
        print(f"plan file not found: {args.plan}", file=sys.stderr)
        return 1
    plan = normalize_plan(plan_raw, case["case_id"])
    work, output = Path(args.work), Path(args.output)
    work.mkdir(parents=True, exist_ok=True)
    output.mkdir(parents=True, exist_ok=True)
    evidence = load_evidence(work, case)
    task_text = read_text(Path(args.task)) if args.task else read_text(Path(args.case).parent / "task.md")

    main_eval = Auditor(case, plan, evidence, task_text).run()
    all_evals = [{"id": main_eval["id"], **main_eval}]
    for idx, candidate in enumerate(case["candidates"]):
        cand_plan = normalize_plan(candidate.get("plan") or candidate, case["case_id"])
        cand_plan["id"] = candidate.get("id", f"candidate-{idx+1}")
        all_evals.append(Auditor(case, cand_plan, evidence, task_text).run())
    all_evals.sort(key=lambda e: (not e["valid"], e["counts"]["issues"], e["counts"]["warnings"], -e["score"]))
    selected = all_evals[0]["id"]
    selected_plan = plan if selected == main_eval["id"] else next(
        (normalize_plan(c.get("plan") or c, case["case_id"]) for c in case["candidates"] if str(c.get("id")) == str(selected)),
        plan,
    )
    selected_plan["id"] = selected

    comparison_rows = []
    for ev in all_evals:
        comparison_rows.append({
            "id": ev["id"],
            "valid": ev["valid"],
            "score": ev["score"],
            "issues": ev["counts"]["issues"],
            "warnings": ev["counts"]["warnings"],
            "cost": ev["arithmetic"]["total_cost"],
            "duration_h": ev["arithmetic"]["total_duration_h"],
            "controls": ev["counts"]["controls"],
            "parameters": ev["counts"]["parameters"],
        })
    comparison_path = output / "comparison.csv"
    with comparison_path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(comparison_rows[0].keys()))
        writer.writeheader()
        writer.writerows(comparison_rows)

    main_audit = {
        "case_id": case["case_id"],
        "generated": main_eval,
        "candidates": all_evals[1:],
        "selected": selected,
        "ranking": [{"id": e["id"], "valid": e["valid"], "score": e["score"], "issues": e["counts"]["issues"]} for e in all_evals],
        "evidence": evidence,
        "summary": {
            "issues": main_eval["counts"]["issues"],
            "warnings": main_eval["counts"]["warnings"],
            "checks": len(main_eval["checks"]),
            "steps": main_eval["counts"]["steps"],
            "cost": main_eval["arithmetic"]["total_cost"],
            "duration_h": main_eval["arithmetic"]["total_duration_h"],
        },
        "valid": main_eval["valid"],
        "score_local_audit": main_eval["score"],
        "blocked": any(i.get("check") in {"budget", "time", "capacity", "deadline"} for i in main_eval["issues"]),
        "version": VERSION,
    }
    validation = {
        "case_id": case["case_id"],
        "generated": main_eval,
        "candidates": all_evals[1:],
        "selected": selected,
        "ranking": main_audit["ranking"],
        "version": VERSION,
    }
    audit_path = output / "audit.json"
    validation_path = output / "validation.json"
    plan_path = output / "plan.json"
    result_path = output / "result.json"
    write_json(audit_path, main_audit)
    write_json(validation_path, validation)
    write_json(plan_path, selected_plan)
    selected_eval = all_evals[0]
    result = make_result(case, selected_plan, main_audit, validation, selected_eval)
    write_json(result_path, result)
    print(json.dumps({
        "audit": str(audit_path), "validation": str(validation_path),
        "plan": str(plan_path), "result": str(result_path),
        "selected": selected, "issues": main_audit["summary"]["issues"],
        "warnings": main_audit["summary"]["warnings"],
    }, ensure_ascii=False))
    return 0 if main_audit["summary"]["issues"] == 0 else 2


def cmd_verify_output(args: argparse.Namespace) -> int:
    output = Path(args.output)
    errors: List[str] = []
    required = ["result.json", "audit.json", "validation.json", "plan.json", "comparison.csv"]
    for name in required:
        if not (output / name).exists():
            errors.append(f"missing {name}")
    result = read_json(output / "result.json", {})
    case = normalize_case(read_json(Path(args.case), {}), Path(args.case))
    if result.get("case_id") != case["case_id"]:
        errors.append(f"case_id mismatch: {result.get('case_id')} != {case['case_id']}")
    contract = case.get("output_contract")
    fields: List[str] = []
    if isinstance(contract, dict):
        fields = [str(k) for k in contract.keys()]
        fields.extend(str(k) for k in (contract.get("fields") or contract.get("required_fields") or []))
    elif isinstance(contract, list):
        fields = [str(k) for k in contract]
    for field in fields:
        if field not in result:
            errors.append(f"output_contract field missing: {field}")
    selected_eval = result.get("selected_evaluation") or {}
    eval_issues = (selected_eval.get("counts") or {}).get("issues")
    if eval_issues is None:
        eval_issues = (read_json(output / "audit.json", {}).get("summary") or {}).get("issues")
    if eval_issues and result.get("status") == "complete":
        errors.append("status=complete while selected plan has issues")
    report = {"ok": not errors, "errors": errors, "checked": required, "version": VERSION}
    write_json(output / "output-check.json", report)
    print(json.dumps(report, ensure_ascii=False))
    return 0 if not errors else 2


OPS = {
    "add": operator.add, "sub": operator.sub, "mul": operator.mul, "truediv": operator.truediv,
}
FUNCS = {
    "ceil": lambda x: Decimal(math.ceil(x)), "floor": lambda x: Decimal(math.floor(x)),
    "abs": abs, "min": min, "max": max, "int": int,
}


class SafeExpr:
    def __init__(self, expr: str) -> None:
        self.tree = ast.parse(expr, mode="eval").body

    def eval(self, env: Dict[str, Any]) -> Decimal:
        return self._eval(self.tree, env)

    def _eval(self, node: ast.AST, env: Dict[str, Any]) -> Decimal:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                raise ValueError("bool constants are not allowed")
            return Decimal(str(node.value))
        if isinstance(node, ast.Name):
            if node.id not in env:
                raise KeyError(node.id)
            return to_decimal(env[node.id]) if env[node.id] is not None else Decimal("0")
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = self._eval(node.operand, env)
            return value if isinstance(node.op, ast.UAdd) else -value
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = self._eval(node.left, env), self._eval(node.right, env)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if right == 0:
                raise ZeroDivisionError
            return left / right
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in FUNCS:
            args = [self._eval(arg, env) for arg in node.args]
            if node.keywords:
                raise ValueError("keyword arguments are not allowed")
            return to_decimal(FUNCS[node.func.id](*args)) or Decimal("0")
        raise ValueError(f"unsupported expression node: {ast.dump(node)}")


def compare_values(left: Any, op: str, right: Any) -> bool:
    a, b = to_decimal(left), to_decimal(right)
    if a is None or b is None:
        return str(left) == str(right) if op == "==" else False
    return {
        "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b,
        "==": a == b, "!=": a != b,
    }[op]


def cmd_revise(args: argparse.Namespace) -> int:
    case_raw = read_json(Path(args.case), {})
    case = normalize_case(case_raw, Path(args.case))
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    raw = case["raw"]
    domains = case["domains"] or normalize_domains(raw.get("domains"))
    if not domains:
        print("no finite parameter domains found", file=sys.stderr)
        return 1
    constants = {**as_dict(raw.get("constants")), **as_dict(raw.get("prices"))}
    derived = as_list(first_present(raw, ["derived", "formulas", "calculations"], []))
    constraints = as_list(first_present(raw, ["constraints_list", "hard_constraints"], [])) or as_list(case["constraints"])
    objectives = as_list(first_present(raw, ["objectives", "objective_order"], ["cost", "duration"]))
    baselines = case["baselines"] or normalize_candidates(first_present(raw, ["baseline", "original_plans"], []))

    exprs: Dict[str, SafeExpr] = {}
    for item in derived:
        if isinstance(item, dict) and item.get("name") and item.get("expr"):
            exprs[str(item["name"])] = SafeExpr(str(item["expr"]))

    names = list(domains.keys())
    choices = []
    for name in names:
        dom = domains[name]
        vals = as_list(dom.get("allowed"))
        if not vals and dom.get("min") is not None and dom.get("max") is not None:
            step = to_decimal(dom.get("step", 1))
            lo, hi = to_decimal(dom["min"]), to_decimal(dom["max"])
            if step is None or step <= 0:
                vals = [lo, hi]
            else:
                vals, cur = [], lo
                while cur <= hi and len(vals) < 1000:
                    vals.append(str(cur))
                    cur += step
        choices.append(vals or [""])
    total_points = math.prod(max(1, len(c)) for c in choices)
    limit = int(first_present(raw, ["max_enumeration", "search_limit"], 100000))
    if total_points > limit:
        print(f"enumeration {total_points} exceeds limit {limit}", file=sys.stderr)
        return 1

    def evaluate(params: Dict[str, Any]) -> Tuple[Dict[str, Any], List[str]]:
        env: Dict[str, Any] = dict(constants)
        env.update(params)
        errors: List[str] = []
        for name, expr in exprs.items():
            try:
                env[name] = expr.eval(env)
            except Exception as exc:  # noqa: BLE001 - audit should report, not crash
                errors.append(f"{name}: {exc}")
        violates = []
        for con in constraints:
            if not isinstance(con, dict):
                continue
            lhs = first_present(con, ["lhs", "name"], "")
            rhs = first_present(con, ["rhs", "limit", "value"], "")
            op = str(con.get("op", "<="))
            if isinstance(rhs, str) and rhs in env:
                rhs = env[rhs]
            if lhs and lhs in env:
                try:
                    if not compare_values(env[lhs], op, rhs):
                        violates.append(str(lhs))
                except Exception:
                    violates.append(str(lhs))
        return env, violates

    feasible = []
    for combo in itertools.product(*choices):
        params = {name: value for name, value in zip(names, combo)}
        env, violates = evaluate(params)
        if violates:
            continue
        feasible.append((params, env))
    revisions = []
    for baseline in baselines:
        base_params = as_dict(first_present(baseline, ["parameters", "values"], baseline))
        best = None
        for params, env in feasible:
            changed = sum(1 for k, v in base_params.items() if str(params.get(k)) != str(v))
            objective_values = []
            for obj in objectives:
                val = number(env.get(str(obj)))
                objective_values.append(val if val is not None else math.inf)
            key = (changed, objective_values)
            if best is None or key < best[0]:
                best = (key, params, env)
        if best is None:
            revisions.append({"id": baseline.get("id"), "status": "no_feasible_point", "baseline": base_params})
            continue
        _, params, env = best
        changes = [
            {"field": k, "from": base_params.get(k), "to": v, "reason": "finite-domain feasibility search"}
            for k, v in params.items() if str(base_params.get(k)) != str(v)
        ]
        revisions.append({
            "id": baseline.get("id"), "status": "revised", "baseline": base_params,
            "parameters": params,
            "derived": {k: str(v) for k, v in env.items() if k in exprs},
            "changes": changes,
        })
    report = {
        "case_id": case["case_id"], "status": "completed" if feasible else "infeasible",
        "complete_enumeration": True, "evaluated": total_points,
        "feasible_count": len(feasible), "revisions": revisions,
        "objectives": objectives, "version": VERSION,
    }
    write_json(work / "revisions.json", report)
    print(json.dumps({"revisions": str(work / "revisions.json"), "feasible": len(feasible)}, ensure_ascii=False))
    return 0 if feasible else 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Experimental plan audit (standard library only)")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("preflight")
    p.add_argument("--case", required=True)
    p.add_argument("--task")
    p.add_argument("--work", required=True)
    p.set_defaults(func=cmd_preflight)
    p = sub.add_parser("audit")
    p.add_argument("--case", required=True)
    p.add_argument("--plan", required=True)
    p.add_argument("--work", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--task")
    p.set_defaults(func=cmd_audit)
    p = sub.add_parser("verify-output")
    p.add_argument("--output", required=True)
    p.add_argument("--case", required=True)
    p.set_defaults(func=cmd_verify_output)
    p = sub.add_parser("revise")
    p.add_argument("--case", required=True)
    p.add_argument("--work", required=True)
    p.set_defaults(func=cmd_revise)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    try:
        return args.func(args)
    except Exception as exc:  # noqa: BLE001 - CLI must emit honest error
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
