#!/usr/bin/env python3
"""feasibility_review — 实验方案资源与风险可行性审查 (deterministic, offline).

Given a case file with an organizer resource/price/booking contract, finite
parameter domains, required controls, candidate plans and source material,
this tool performs a *review* (not a generation) of every candidate plan:

  * seven-category checklist (hypothesis/variables, controls, equipment &
    materials, time & cost, parameter ranges, risk & contingency, ethics &
    safety) with an explicit per-item verdict and a source locator;
  * resource reconciliation into four states: 已具备 / 可外协 / 需采购 / 不具备;
  * explainable time & sample estimation (equipment / manual / waiting / assay
    turnaround) and sample–ethics matching;
  * risk & contingency paths (downgrade / alternative / human-escalation);
  * an ethics & safety compliance path with approval level, materials and lead
    time;
  * an executable verdict (feasible / conditional / blocked / infeasible) with
    explicit conditions and blockers.

Governing correctness rule: "not written" is NEVER reported as "satisfied".
Every checklist item is one of satisfied / not_satisfied / not_stated /
needs_confirmation / not_applicable.  Resource numbers are organizer scenario
inputs, never real vendor quotes or granted safety approvals.

Python 3.10+, standard library only.

Usage:
    python3 feasibility_review.py preflight  --case CASE --work WORK [--task TASK]
    python3 feasibility_review.py review     --case CASE --work WORK [--plan PLAN]
    python3 feasibility_review.py resources  --case CASE --work WORK [--plan PLAN]
    python3 feasibility_review.py timesample --case CASE --work WORK [--plan PLAN]
    python3 feasibility_review.py risk       --case CASE --work WORK [--plan PLAN]
    python3 feasibility_review.py ethics     --case CASE --work WORK [--plan PLAN]
    python3 feasibility_review.py verdict    --case CASE --work WORK
    python3 feasibility_review.py result     --case CASE --work WORK --output OUT
    python3 feasibility_review.py verify-output --output OUT --case CASE
    python3 feasibility_review.py all        --case CASE --work WORK --output OUT [--task TASK]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from copy import deepcopy
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

VERSION = "3.0.0"
TOOL = "feasibility_review"

# Verdict vocabulary for a single checklist item.  The distinction between
# not_stated (missing evidence) and satisfied is the core correctness rule.
SATISFIED = "satisfied"
NOT_SATISFIED = "not_satisfied"
NOT_STATED = "not_stated"
NEEDS_CONFIRM = "needs_confirmation"
NOT_APPLICABLE = "not_applicable"
ITEM_VERDICTS = {SATISFIED, NOT_SATISFIED, NOT_STATED, NEEDS_CONFIRM, NOT_APPLICABLE}

# Four-state resource reconciliation vocabulary.
RES_AVAILABLE = "已具备"
RES_OUTSOURCE = "可外协"
RES_PROCURE = "需采购"
RES_UNAVAILABLE = "不具备"
RES_STATES = {RES_AVAILABLE, RES_OUTSOURCE, RES_PROCURE, RES_UNAVAILABLE}

CATEGORIES = [
    "假设与变量", "对照组", "设备材料", "时间成本", "参数范围", "风险与异常", "伦理与安全",
]


# ---------------------------------------------------------------------------
# generic helpers (robust to heterogeneous field names / encodings)
# ---------------------------------------------------------------------------

def read_json(path: Path, default: Any = None) -> Any:
    p = Path(path)
    if not p.exists():
        return default
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except (ValueError, OSError):
        return default


def write_json(path: Path, data: Any) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, ensure_ascii=False, indent=2, default=_default) + "\n",
                 encoding="utf-8")


def _default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    return str(value)


def read_text(path: Path) -> str:
    p = Path(path)
    if not p.exists():
        return ""
    try:
        return p.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError):
        return ""


def first_present(obj: Any, keys: Iterable[str], default: Any = None) -> Any:
    if not isinstance(obj, dict):
        return default
    for k in keys:
        if k in obj and obj[k] not in (None, ""):
            return obj[k]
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
    if isinstance(value, bool) or value is None:
        return None
    try:
        d = Decimal(str(value))
        return d if d.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def number(value: Any, default: float = 0.0) -> float:
    d = to_decimal(value)
    return float(d) if d is not None else default


def present(value: Any) -> bool:
    """True only if a field carries real, reviewable content."""
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, tuple, dict, set)):
        return len(value) > 0
    return True


def is_number(value: Any) -> bool:
    return to_decimal(value) is not None and not isinstance(value, bool)


def dedupe(seq: Iterable[str]) -> List[str]:
    out: List[str] = []
    for item in seq:
        if item and item not in out:
            out.append(item)
    return out


# ---------------------------------------------------------------------------
# normalization — accept the case variants seen across this challenge family
# ---------------------------------------------------------------------------

def normalize_case(raw: Any, case_path: Optional[Path] = None) -> Dict[str, Any]:
    raw = as_dict(raw)
    case_id = str(first_present(raw, ["case_id", "id", "caseId", "case"],
                                case_path.stem if case_path else "unknown"))
    goal = first_present(raw, ["goal", "research_goal", "objective", "question",
                               "task", "research_objective", "目标", "研究目标"], "")
    resources = first_present(raw, ["resources", "resource_contract", "equipment",
                                    "available_equipment", "equipment_list", "条件清单",
                                    "设备清单"], {})
    domains = first_present(raw, ["parameter_domains", "parameters", "domains",
                                  "parameter_domain", "参数域"], {})
    constraints = first_present(raw, ["constraints", "requirements", "hard_thresholds",
                                      "rubrics", "hard_constraints", "constraints_list",
                                      "约束", "硬阈值"], {})
    controls_req = first_present(raw, ["required_controls", "controls", "control_requirements",
                                       "对照要求"], [])
    candidates = first_present(raw, ["candidate_plans", "plans", "candidates", "versions",
                                     "候选方案"], [])
    sources = first_present(raw, ["sources", "evidence", "materials", "source_materials",
                                  "evidence_items"], [])
    output_contract = first_present(raw, ["output_contract", "outputContract", "outputs",
                                          "output_fields"], {})
    confirmations = first_present(raw, ["confirmations", "approval", "expert_confirmations",
                                        "确认项"], {})
    samples = first_present(raw, ["samples", "sample_plan", "sample_requirements", "样本"], {})
    ethics = first_present(raw, ["ethics", "ethics_safety", "safety", "伦理", "安全"], {})
    risks = first_present(raw, ["risks", "risk_register", "failure_modes", "风险"], [])
    notes = first_present(raw, ["notes", "note", "说明", "备注"], "")
    return {
        "case_id": case_id,
        "raw": raw,
        "goal": goal if isinstance(goal, str) else str(goal),
        "resources": as_dict(resources),
        "domains": as_dict(domains),
        "constraints": constraints if isinstance(constraints, (dict, list)) else {},
        "required_controls": as_list(controls_req),
        "candidates": [c for c in as_list(candidates) if isinstance(c, (dict, str))],
        "sources": as_list(sources),
        "output_contract": output_contract,
        "confirmations": confirmations,
        "samples": samples,
        "ethics": ethics,
        "risks": as_list(risks),
        "notes": notes if isinstance(notes, str) else str(notes),
    }


def normalize_plan(raw: Any, case_id: str, default_id: str = "candidate") -> Dict[str, Any]:
    """Normalize a candidate plan (or a plan dict) into a reviewable structure."""
    if isinstance(raw, str):
        return {"id": raw, "version": raw, "raw": {"id": raw}, "_from_string": True}
    raw = as_dict(raw)
    pid = str(first_present(raw, ["id", "plan_id", "version", "name", "label"], default_id))
    steps_raw = first_present(raw, ["steps", "experimental_steps", "procedure", "步骤"], [])
    steps: List[Dict[str, Any]] = []
    for i, s in enumerate(as_list(steps_raw)):
        if not isinstance(s, dict):
            steps.append({"index": i, "name": str(s), "source": f"steps[{i}]"})
            continue
        steps.append({
            "index": i,
            "name": first_present(s, ["name", "step", "title", "操作"], f"step-{i}"),
            "equipment_id": first_present(s, ["equipment_id", "equipment", "device", "device_id",
                                              "instrument", "设备"], ""),
            "duration_h": first_present(s, ["duration_h", "hours", "time_h", "duration", "时长"], None),
            "cost": first_present(s, ["cost", "price", "成本", "费用"], None),
            "parameters": as_dict(first_present(s, ["parameters", "params", "参数"], {})),
            "resources": as_list(first_present(s, ["resources", "reagents", "materials",
                                                   "consumables", "耗材", "试剂"], [])),
            "wait_h": first_present(s, ["wait_h", "waiting_h", "lead_h", "等待"], None),
            "assay_h": first_present(s, ["assay_h", "turnaround_h", "检测周转"], None),
            "manual_h": first_present(s, ["manual_h", "labor_h", "人工"], None),
            "source_refs": as_list(first_present(s, ["source_refs", "evidence", "evidence_refs",
                                                     "locator", "source"], [])),
            "raw": s,
        })
    variables = as_list(first_present(raw, ["variables", "vars", "变量"], []))
    controls = as_list(first_present(raw, ["controls", "对照组", "control"], []))
    parameters = as_list(first_present(raw, ["parameters", "parameter_ranges", "参数"], []))
    risks = as_list(first_present(raw, ["risks", "failure_modes", "risk_and_contingency", "风险"], []))
    resources = as_dict(first_present(raw, ["resources", "equipment", "设备材料"], {}))
    schedule = as_list(first_present(raw, ["schedule", "timeline", "booking", "排期"], []))
    samples = first_present(raw, ["samples", "sample_plan", "样本"], {})
    ethics = first_present(raw, ["ethics", "ethics_safety", "safety", "伦理", "安全"], {})
    confirmations = as_dict(first_present(raw, ["confirmations", "approval", "确认项"], {}))
    sources = as_list(first_present(raw, ["sources", "evidence", "证据"], []))
    return {
        "id": pid,
        "version": str(first_present(raw, ["version", "v"], pid)),
        "hypothesis": first_present(raw, ["hypothesis", "hypotheses", "假设"], None),
        "variables": variables,
        "controls": controls,
        "steps": steps,
        "parameters": parameters,
        "risks": risks,
        "resources": resources,
        "schedule": schedule,
        "samples": samples,
        "ethics": ethics,
        "confirmations": confirmations,
        "sources": sources,
        "declared_total_cost": first_present(raw, ["total_cost", "cost_total", "总成本"], None),
        "declared_total_h": first_present(raw, ["total_duration_h", "total_hours", "duration_h",
                                                "总时长"], None),
        "raw": raw,
    }


def choose_plan(case: Dict[str, Any], plan_path: Optional[str], work: Path) -> Dict[str, Any]:
    """Pick the plan to review: explicit --plan, else work/plan.json, else first candidate."""
    if plan_path and Path(plan_path).exists():
        p = read_json(Path(plan_path), None)
        if p is not None:
            return normalize_plan(p if isinstance(p, dict) and "steps" in p else
                                  (p.get("plan") if isinstance(p, dict) else p) or p,
                                  case["case_id"])
    wp = work / "plan.json"
    if wp.exists():
        p = read_json(wp, None)
        if p is not None:
            inner = p.get("plan") if isinstance(p, dict) else None
            return normalize_plan(inner or p, case["case_id"])
    if case["candidates"]:
        return normalize_plan(case["candidates"][0], case["case_id"])
    return normalize_plan({}, case["case_id"], default_id="missing")


def all_plans(case: Dict[str, Any]) -> List[Dict[str, Any]]:
    return [normalize_plan(c, case["case_id"], default_id=f"candidate-{i+1}")
            for i, c in enumerate(case["candidates"])]


# ---------------------------------------------------------------------------
# checklist — seven categories, each item with a criterion source
# ---------------------------------------------------------------------------

def _item(cid: str, category: str, item: str, criterion_source: str,
          verdict: str, locator: str, reason: str,
          evidence_quote: str = "", impact: str = "", action: str = "") -> Dict[str, Any]:
    if verdict not in ITEM_VERDICTS:
        verdict = NOT_STATED
    return {
        "id": cid, "category": category, "item": item,
        "criterion_source": criterion_source, "verdict": verdict,
        "locator": locator, "evidence_quote": evidence_quote,
        "reason": reason, "impact": impact, "action": action,
    }


def check_hypothesis_variables(plan: Dict[str, Any], case: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    hyp = plan.get("hypothesis")
    out.append(_item(
        "H1", "假设与变量", "存在可检验的假设（不是复述研究目标）",
        "题目 rubric / 方案正文 hypothesis 段",
        SATISFIED if present(hyp) else NOT_STATED,
        "plan.hypothesis",
        "假设已填写，仍需复核其可检验性" if present(hyp) else "方案未给出假设；不得视为默认满足",
        str(hyp)[:240] if present(hyp) else "",
        impact="缺假设则后续变量、对照与判读标准没有锚点",
        action="补一条可被数据支持或否证的操作性假设"))
    vars_ = plan.get("variables") or []
    typed = 0
    with_def = 0
    with_measure = 0
    for v in vars_:
        vd = v if isinstance(v, dict) else {"name": str(v)}
        if first_present(vd, ["kind", "type", "role", "变量类型"], None):
            typed += 1
        if present(first_present(vd, ["operational_definition", "definition", "操作定义", "定义"], None)):
            with_def += 1
        if present(first_present(vd, ["measurement", "measure", "检测", "测量方式"], None)):
            with_measure += 1
    n = len(vars_)
    out.append(_item(
        "H2", "假设与变量", "变量区分自变量/因变量/混杂并给出操作定义",
        "SOP §变量定义 / 方案 variables 段",
        NOT_STATED if n == 0 else (SATISFIED if typed == n and with_def == n else NEEDS_CONFIRM),
        "plan.variables[]",
        f"共 {n} 个变量；{typed} 个标注类型，{with_def} 个有操作定义，{with_measure} 个有测量方式",
        impact="变量无操作定义会导致他人复跑时口径不一致",
        action="为每个变量补 kind / operational_definition / measurement / unit / range"))
    out.append(_item(
        "H3", "假设与变量", "关键自变量取值落在案例有限域内且有依据",
        "case.parameter_domains / 设备手册 / 预实验",
        _domain_verdict(plan, case),
        "plan.parameters[] vs case.parameter_domains",
        _domain_reason(plan, case),
        impact="越界参数会导致方案不可执行或结论无效",
        action="把越界值改回有限域，或提供书面依据并标 needs_confirmation"))
    return out


def check_controls(plan: Dict[str, Any], case: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    required = [c for c in case["required_controls"]]
    req_keys = {_control_key(c) for c in required}
    controls = plan.get("controls") or []
    present_keys = {_control_key(c) for c in controls}
    missing = sorted(k for k in req_keys if k and k not in present_keys)
    if not req_keys:
        out.append(_item(
            "C1", "对照组", "对照组设置与案例要求一致",
            "题目 rubric / case.required_controls",
            NOT_STATED if not controls else NEEDS_CONFIRM,
            "case.required_controls / plan.controls[]",
            "案例未声明必需对照类型；已有对照无法据案例核对，标为需确认" if controls else "案例与方案均未给出对照要求",
            impact="无法判断是否缺关键对照", action="向案例方确认必需对照清单"))
    else:
        out.append(_item(
            "C1", "对照组", "案例要求的对照类型全部覆盖",
            "题目 rubric / case.required_controls",
            NOT_SATISFIED if missing else SATISFIED,
            "plan.controls[] vs case.required_controls",
            "缺失对照：" + "、".join(missing) if missing else "必需对照均已覆盖",
            impact="缺对照无法排除混杂，结论可能失真",
            action="补：" + "、".join(missing) if missing else ""))
    no_purpose = 0
    only_blank = True
    for c in controls:
        cd = c if isinstance(c, dict) else {"type": str(c)}
        if not present(first_present(cd, ["purpose", "排除", "rationale", "用途"], None)):
            no_purpose += 1
        if _control_key(c) not in ("blank", "空白", "阴性", "negative"):
            only_blank = False
    out.append(_item(
        "C2", "对照组", "每个对照说明排除哪类混杂，且不止空白对照",
        "SOP §对照设计",
        NOT_STATED if not controls else (NEEDS_CONFIRM if (no_purpose or only_blank) else SATISFIED),
        "plan.controls[].purpose",
        f"{no_purpose}/{len(controls)} 个对照未写用途；" + ("仅空白对照" if only_blank and controls else "") if controls else "方案未给出对照",
        impact="无用途说明的对照无法复核其必要性",
        action="为每个对照写明排除的混杂因素，并补充阳性/基线等对照"))
    return out


def check_equipment_materials(plan: Dict[str, Any], case: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    used = dedupe([str(s.get("equipment_id")) for s in plan.get("steps", [])
                   if present(s.get("equipment_id"))])
    recon = reconcile_resources(plan, case)
    unbound = [s["index"] for s in plan.get("steps", []) if not present(s.get("equipment_id"))]
    out.append(_item(
        "E1", "设备材料", "每个步骤绑定到资源合同中的设备/型号",
        "设备手册 / case.resources 资源合同",
        NOT_STATED if not plan.get("steps") else (NOT_SATISFIED if unbound else SATISFIED),
        "plan.steps[].equipment_id vs case.resources",
        f"未绑定设备的步骤序号：{unbound}" if unbound else (f"{len(used)} 个设备已绑定" if used else "方案未给出步骤"),
        impact="未绑定设备的步骤无法核对可用性，成本/时长也无依据",
        action="为每个步骤填写设备 ID 并与资源合同对齐"))
    unavailable = [r for r in recon if r["status"] == RES_UNAVAILABLE]
    procure = [r for r in recon if r["status"] in (RES_PROCURE, NEEDS_CONFIRM)]
    # "不具备" is a hard blocker; "需采购" is only a condition — it can be
    # bought, provided the lead time fits the schedule.  Never conflate the two.
    if unavailable:
        ev = NOT_SATISFIED
        reason = "不具备：" + "、".join(r["item"] for r in unavailable)
    elif procure:
        ev = NEEDS_CONFIRM
        reason = "需采购/待确认货期：" + "、".join(f"{r['item']}({r['status']})" for r in procure)
    elif recon:
        ev = SATISFIED
        reason = "所需资源均为已具备或可外协"
    else:
        ev = NOT_STATED
        reason = "方案未绑定设备/材料，无法核验"
    out.append(_item(
        "E2", "设备材料", "所需设备材料在现有条件下具备或可外协",
        "资源与条件核验（四态：已具备/可外协/需采购/不具备）",
        ev, "review.resource_reconciliation[]", reason,
        impact="不具备会直接阻塞开工；需采购须核对货期是否赶得上排期",
        action="对需采购项给出货期与替代；对不具备项给出外协路径或改设计"))
    # Explicit confirmation items provided by the case become conditions.
    conf = case.get("confirmations") or {}
    pending = [str(k) for k, v in as_dict(conf).items()
               if _confirm_status(v) in ("needs_confirmation", "pending", "未定", "待确认")]
    if pending:
        out.append(_item(
            "E3", "设备材料", "设备可用性/安全/专家复核等确认项已闭合",
            "case.confirmations / 题目 rubric 确认项",
            NEEDS_CONFIRM, "case.confirmations",
            "未闭合确认项：" + "、".join(pending),
            impact="未闭合的确认项不能写成可执行事实",
            action="逐项补齐安全、伦理、设备可用性与专家复核确认"))
    return out


def check_time_cost(plan: Dict[str, Any], case: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    est = estimate_time_sample(plan, case)
    arithmetic_ok = est["arithmetic"]["consistent"]
    out.append(_item(
        "T1", "时间成本", "成本与时长从步骤逐项重算且声明值一致",
        "资源合同价格 / 步骤时长求和",
        NOT_STATED if not plan.get("steps") else (SATISFIED if arithmetic_ok else NOT_SATISFIED),
        "plan.steps[].cost / duration_h",
        est["arithmetic"]["note"],
        impact="算术不一致使预算与排期结论不可信",
        action="按步骤重算 total_cost / total_duration_h 并回填"))
    viol = est["constraint_violations"]
    out.append(_item(
        "T2", "时间成本", "总成本与总时长满足预算/工期硬阈值",
        "case.constraints / 题目 rubric 硬阈值",
        NOT_SATISFIED if viol else (NEEDS_CONFIRM if not est["has_constraints"] else SATISFIED),
        "case.constraints vs estimate.total_cost/total_hours",
        "；".join(viol) if viol else ("无硬阈值可核对，标需确认" if not est["has_constraints"] else "预算与工期均在阈值内"),
        impact="超预算/超工期方案不可开工",
        action="压缩步骤、外协或调整参数；不得删必需对照来凑预算"))
    out.append(_item(
        "T3", "时间成本", "样本来源、数量、保存条件与伦理审批进度匹配",
        "样本台账 / 伦理审批表 / SOP",
        _sample_verdict(plan, case, est),
        "plan.samples vs plan.ethics / case.samples",
        est["sample"]["note"],
        impact="样本不足或审批未完成会造成停工或数据不可用",
        action="核对入组数、保存条件与审批进度，必要时延长窗口"))
    return out


def check_parameter_ranges(plan: Dict[str, Any], case: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    params = plan.get("parameters") or []
    no_source = 0
    for p in params:
        pd = p if isinstance(p, dict) else {"name": str(p)}
        if not present(first_present(pd, ["source", "basis", "依据", "来源"], None)):
            no_source += 1
    out.append(_item(
        "P1", "参数范围", "关键参数给出单位、允许区间和取值依据",
        "设备手册 / 预实验 / 文献（参数依据来源）",
        NOT_STATED if not params else (NEEDS_CONFIRM if no_source else SATISFIED),
        "plan.parameters[].source / unit / min / max",
        f"{no_source}/{len(params)} 个参数未写依据" if params else "方案未给出参数",
        impact="无依据的参数容差无法复核，复跑易漂移",
        action="为每个参数补 unit / min / max / source（手册/预实验/文献）"))
    out.append(_item(
        "P2", "参数范围", "参数越界有判据和处置（止损/降级）",
        "SOP §异常处置 / 风险清单",
        _out_of_range_action_verdict(plan, case),
        "plan.parameters[].out_of_range_action vs plan.risks[]",
        "越界值存在但无对应处置" if _has_out_of_range(plan, case) and not _has_oob_action(plan) else
        ("参数均在域内" if not _has_out_of_range(plan, case) else "已给出越界处置"),
        impact="越界无处置会导致无效数据被误用",
        action="为越界情形写明停止条件、降级参数与转人工节点"))
    return out


def check_risk_contingency(plan: Dict[str, Any], case: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    risks = plan.get("risks") or []
    with_criterion = 0
    with_action = 0
    with_downgrade = 0
    for r in risks:
        rd = r if isinstance(r, dict) else {"failure": str(r)}
        if present(first_present(rd, ["criterion", "criteria", "判据", "检测"], None)):
            with_criterion += 1
        if present(first_present(rd, ["action", "处置", "处理"], None)):
            with_action += 1
        if present(first_present(rd, ["downgrade", "downgrade_path", "替代", "alternative",
                                     "fallback", "降级路径"], None)):
            with_downgrade += 1
    out.append(_item(
        "R1", "风险与异常", "每个失败模式有判据与处置动作",
        "风险清单 / SOP §异常处置",
        NOT_STATED if not risks else (SATISFIED if with_criterion == len(risks) and with_action == len(risks) else NEEDS_CONFIRM),
        "plan.risks[].criterion/action",
        f"{len(risks)} 项风险；{with_criterion} 项有判据，{with_action} 项有处置" if risks else "方案未给出风险清单",
        impact="无判据的处置无法触发，风险清单形同虚设",
        action="为每项风险补 detection criterion 与具体 action"))
    out.append(_item(
        "R2", "风险与异常", "给出降级路径、替代方案和转人工节点",
        "突破方向4 / 风险与异常处置",
        NOT_STATED if not risks else (SATISFIED if with_downgrade >= max(1, len(risks)//2) else NEEDS_CONFIRM),
        "plan.risks[].downgrade/alternative/escalation",
        f"{with_downgrade}/{len(risks)} 项风险给出降级或替代路径" if risks else "方案未给出风险清单",
        impact="设备故障、批次差异、样本不足时没有可执行退路",
        action="为高风险项补 downgrade_path / alternative / human_escalation"))
    return out


def check_ethics_safety(plan: Dict[str, Any], case: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    path = ethics_path(plan, case)
    out.append(_item(
        "S1", "伦理与安全", "正确识别涉及的动物/人体样本/危险试剂/个人数据",
        "伦理规范条目 / 突破方向5",
        NOT_STATED if path["indicators"] is None else SATISFIED,
        "plan.ethics / plan.samples / plan.steps[].reagents",
        path["indicator_note"],
        impact="漏识别受监管对象会导致方案无法过审",
        action="若涉及受监管对象，明确到具体条目与审批级别"))
    out.append(_item(
        "S2", "伦理与安全", "给出审批级别、材料清单与大致时长，且不冒充已批准",
        "伦理审批表 / 安全规范 / 题目 rubric",
        path["verdict"],
        "plan.ethics / plan.confirmations",
        path["note"],
        impact="把未审批写成已批准会让方案被误判为可执行",
        action="补 approval_level / required_materials / lead_time，并标 needs_confirmation"))
    return out


# ---------------------------------------------------------------------------
# rule helpers
# ---------------------------------------------------------------------------

def _confirm_status(value: Any) -> str:
    if isinstance(value, dict):
        v = first_present(value, ["status", "state", "状态", "value"], "")
    else:
        v = value
    return str(v or "").strip().lower()


def _control_key(value: Any) -> str:
    if isinstance(value, dict):
        v = first_present(value, ["type", "name", "kind", "对照类型"], "")
    else:
        v = value
    s = str(v or "").strip().lower()
    aliases = {
        "blank": "blank", "空白": "blank", "空白对照": "blank", "阴性": "negative",
        "negative": "negative", "阴性对照": "negative", "阳性": "positive",
        "positive": "positive", "阳性对照": "positive", "baseline": "baseline",
        "基线": "baseline", "标准": "standard", "standard": "standard",
    }
    return aliases.get(s, s)


def _param_domains(case: Dict[str, Any]) -> Dict[str, Any]:
    return case["domains"] if isinstance(case["domains"], dict) else {}


def _param_value(p: Any) -> Tuple[str, Any]:
    pd = p if isinstance(p, dict) else {"name": str(p)}
    name = str(first_present(pd, ["name", "parameter", "参数"], ""))
    val = first_present(pd, ["value", "val", "设定值", "取值"], None)
    return name, val


def _has_out_of_range(plan: Dict[str, Any], case: Dict[str, Any]) -> bool:
    dom = _param_domains(case)
    for p in plan.get("parameters") or []:
        name, val = _param_value(p)
        d = dom.get(name)
        if not isinstance(d, dict) or not is_number(val):
            continue
        lo, hi = d.get("min"), d.get("max")
        allowed = first_present(d, ["allowed", "values", "允许值"], None)
        if (is_number(lo) and number(val) < number(lo)) or \
           (is_number(hi) and number(val) > number(hi)) or \
           (present(allowed) and val not in as_list(allowed)):
            return True
    return False


def _domain_violations(plan: Dict[str, Any], case: Dict[str, Any]) -> List[str]:
    dom = _param_domains(case)
    bad: List[str] = []
    for p in plan.get("parameters") or []:
        name, val = _param_value(p)
        d = dom.get(name)
        if not isinstance(d, dict) or not is_number(val):
            continue
        lo, hi = d.get("min"), d.get("max")
        allowed = first_present(d, ["allowed", "values", "允许值"], None)
        if is_number(lo) and number(val) < number(lo):
            bad.append(f"{name}={val}<min {lo}")
        if is_number(hi) and number(val) > number(hi):
            bad.append(f"{name}={val}>max {hi}")
        if present(allowed) and val not in as_list(allowed):
            bad.append(f"{name}={val}∉allowed")
    return bad


def _domain_verdict(plan: Dict[str, Any], case: Dict[str, Any]) -> str:
    params = plan.get("parameters") or []
    if not params:
        return NOT_STATED
    return NOT_SATISFIED if _domain_violations(plan, case) else SATISFIED


def _domain_reason(plan: Dict[str, Any], case: Dict[str, Any]) -> str:
    params = plan.get("parameters") or []
    if not params:
        return "方案未给出参数取值"
    bad = _domain_violations(plan, case)
    return "越界：" + "；".join(bad) if bad else f"{len(params)} 个参数均在案例有限域内"


def _has_oob_action(plan: Dict[str, Any]) -> bool:
    for r in plan.get("risks") or []:
        rd = r if isinstance(r, dict) else {}
        text = json.dumps(rd, ensure_ascii=False)
        if any(k in text for k in ("越界", "out_of_range", "超范围", "stop", "止损")):
            return True
    return False


def _out_of_range_action_verdict(plan: Dict[str, Any], case: Dict[str, Any]) -> str:
    if not (plan.get("parameters") or []):
        return NOT_STATED
    if not _has_out_of_range(plan, case):
        return SATISFIED
    return SATISFIED if _has_oob_action(plan) else NEEDS_CONFIRM


def _sample_verdict(plan: Dict[str, Any], case: Dict[str, Any], est: Dict[str, Any]) -> str:
    s = plan.get("samples") or case.get("samples") or {}
    if not present(s):
        return NOT_STATED
    eth = ethics_path(plan, case)
    if eth["involves_human"] and eth["approval_status"] in (None, "", "pending", "未定", "unknown"):
        return NEEDS_CONFIRM
    if present(first_present(as_dict(s), ["source", "来源", "origin"], None)) and \
       present(first_present(as_dict(s), ["count", "n", "数量"], None)):
        return SATISFIED
    return NEEDS_CONFIRM


# ---------------------------------------------------------------------------
# resource reconciliation (four states)
# ---------------------------------------------------------------------------

def reconcile_resources(plan: Dict[str, Any], case: Dict[str, Any]) -> List[Dict[str, Any]]:
    contract = case["resources"]
    plan_res = plan.get("resources") or {}
    rows: List[Dict[str, Any]] = []

    def state_of(raw: Any, key: str) -> Tuple[str, str, str, str]:
        d = raw if isinstance(raw, dict) else {}
        status = str(first_present(d, ["status", "availability", "available", "状态",
                                      "condition", "state", "owner"], "")).strip().lower()
        requested = first_present(d, ["model", "型号", "spec", "规格", "precision", "精度",
                                      "attachment", "附件", "name", "设备"], key)
        text = json.dumps(d, ensure_ascii=False).lower()
        if any(k in status or k in text for k in ("不具备", "unavailable", "not_available", "missing", "无")):
            return RES_UNAVAILABLE, str(requested), "资源合同标注不具备", "case.resources." + key
        if any(k in status or k in text for k in ("外协", "outsourc", "external", "core facility")):
            return RES_OUTSOURCE, str(requested), "资源合同标注可外协", "case.resources." + key
        if any(k in status or k in text for k in ("采购", "procure", "purchase", "order", "待到货", "lead time")):
            return RES_PROCURE, str(requested), "资源合同标注需采购/有货期", "case.resources." + key
        if any(k in status or k in text for k in ("已具备", "available", "in_house", "in-house", "ready", "具备")):
            return RES_AVAILABLE, str(requested), "资源合同标注已具备", "case.resources." + key
        # no explicit status: present in contract but unspecified -> needs confirmation,
        # never silently "available" (not written != satisfied).
        return NEEDS_CONFIRM, str(requested), "资源合同未标注可用性状态", "case.resources." + key

    # resources used by plan steps
    for s in plan.get("steps", []):
        eid = s.get("equipment_id")
        if not present(eid):
            continue
        key = str(eid)
        raw = contract.get(key)
        if raw is None:
            # try fuzzy key match
            for ck, cv in contract.items():
                if key.lower() in str(ck).lower() or str(ck).lower() in key.lower():
                    raw, key = cv, ck
                    break
        if raw is None:
            # look inside plan-declared resources
            raw = plan_res.get(key)
            rows.append({
                "item": key, "requested": str(first_present(as_dict(raw), ["model", "型号", "spec"], key)),
                "status": NEEDS_CONFIRM, "basis": "资源合同中未找到该设备，无法核对",
                "locator": f"plan.steps[{s['index']}].equipment_id", "source": "plan/contract",
            })
            continue
        st, req, basis, loc = state_of(raw, key)
        rows.append({"item": key, "requested": req, "status": st, "basis": basis,
                     "locator": loc, "source": "case.resources"})
    # materials/reagents declared per step
    for s in plan.get("steps", []):
        for mat in s.get("resources", []):
            name = str(first_present(mat, ["name", "material", "reagent", "耗材", "试剂"], mat)
                       if isinstance(mat, dict) else mat)
            if not name:
                continue
            match = None
            for ck, cv in contract.items():
                if name.lower() in str(ck).lower() or str(ck).lower() in name.lower():
                    match = cv
                    break
            if match is None:
                st, basis, src = NEEDS_CONFIRM, "材料未在条件清单中找到", "plan.steps.resources"
            else:
                st, _, basis, _ = state_of(match, name)
                src = "case.resources"
            rows.append({"item": name, "requested": name, "status": st,
                         "basis": basis, "locator": f"plan.steps[{s['index']}].resources",
                         "source": src})
    # de-duplicate by (item, status)
    seen = set()
    uniq = []
    for r in rows:
        k = (r["item"], r["status"])
        if k not in seen:
            seen.add(k)
            uniq.append(r)
    return uniq


# ---------------------------------------------------------------------------
# explainable time & sample estimation
# ---------------------------------------------------------------------------

def estimate_time_sample(plan: Dict[str, Any], case: Dict[str, Any]) -> Dict[str, Any]:
    steps = plan.get("steps", [])
    total_cost = 0.0
    total_hours = 0.0
    equip_h = 0.0
    manual_h = 0.0
    wait_h = 0.0
    assay_h = 0.0
    non_numeric: List[int] = []
    breakdown: List[Dict[str, Any]] = []
    for s in steps:
        dur = to_decimal(s.get("duration_h"))
        cost = to_decimal(s.get("cost"))
        if dur is None or cost is None:
            non_numeric.append(s["index"])
        dh = number(dur)
        ch = number(cost)
        total_hours += dh
        total_cost += ch
        equip_h += dh
        mh = to_decimal(s.get("manual_h"))
        wh = to_decimal(s.get("wait_h"))
        ah = to_decimal(s.get("assay_h"))
        manual_h += number(mh)
        wait_h += number(wh)
        assay_h += number(ah)
        breakdown.append({
            "step": s["index"], "name": s.get("name"), "equipment_id": s.get("equipment_id"),
            "duration_h": dh, "cost": ch,
            "wait_h": number(wh), "assay_h": number(ah), "manual_h": number(mh),
        })
    declared_cost = to_decimal(plan.get("declared_total_cost"))
    declared_h = to_decimal(plan.get("declared_total_h"))
    consistent = True
    notes: List[str] = []
    if declared_cost is not None and abs(float(declared_cost) - total_cost) > 1e-6:
        consistent = False
        notes.append(f"声明成本 {declared_cost} ≠ 重算 {total_cost:.2f}")
    if declared_h is not None and abs(float(declared_h) - total_hours) > 1e-6:
        consistent = False
        notes.append(f"声明时长 {declared_h} ≠ 重算 {total_hours:.2f}")
    if non_numeric:
        notes.append(f"步骤 {non_numeric} 的成本/时长非数值，按 0 计入重算")
    if not notes:
        notes.append("步骤成本/时长求和与声明值一致" if steps else "方案未给出步骤，无法重算")

    cons = case["constraints"]
    has_constraints = False
    violations: List[str] = []
    if isinstance(cons, dict):
        max_cost = first_present(cons, ["max_cost", "budget", "max_budget", "预算"], None)
        max_time = first_present(cons, ["max_time_h", "deadline_h", "max_hours", "工期"], None)
        max_samples = first_present(cons, ["max_samples", "min_samples", "样本上限"], None)
        if is_number(max_cost):
            has_constraints = True
            if total_cost > number(max_cost):
                violations.append(f"总成本 {total_cost:.2f} 超预算 {max_cost}")
        if is_number(max_time):
            has_constraints = True
            if total_hours > number(max_time):
                violations.append(f"总时长 {total_hours:.2f} 超工期 {max_time}")
    elif isinstance(cons, list):
        has_constraints = bool(cons)
        for c in cons:
            if not isinstance(c, dict):
                continue
            lhs = first_present(c, ["lhs", "field", "name"], "")
            op = first_present(c, ["op", "operator"], "<=")
            rhs = first_present(c, ["rhs", "limit", "value", "max"], None)
            val = total_cost if "cost" in str(lhs).lower() or "成本" in str(lhs) else total_hours
            if not is_number(rhs):
                continue
            if op == "<=" and val > number(rhs):
                violations.append(f"{lhs} 重算 {val:.2f} > 上限 {rhs}")
            if op == ">=" and val < number(rhs):
                violations.append(f"{lhs} 重算 {val:.2f} < 下限 {rhs}")

    s = as_dict(plan.get("samples") or case.get("samples") or {})
    count = first_present(s, ["count", "n", "数量", "sample_n"], None)
    source = first_present(s, ["source", "来源", "origin", "bank"], None)
    storage = first_present(s, ["storage", "保存", "condition", "储存条件"], None)
    if not s:
        sample_note = "方案未给出样本来源/数量/保存条件"
    else:
        bits = []
        bits.append(f"来源={source}" if present(source) else "来源未写")
        bits.append(f"数量={count}" if present(count) else "数量未写")
        bits.append(f"保存={storage}" if present(storage) else "保存条件未写")
        sample_note = "；".join(bits)

    return {
        "case_id": case["case_id"], "plan_id": plan.get("id"),
        "equipment_hours": round(equip_h, 4), "manual_hours": round(manual_h, 4),
        "waiting_hours": round(wait_h, 4), "assay_hours": round(assay_h, 4),
        "total_cost": round(total_cost, 4), "total_hours": round(total_hours, 4),
        "declared_total_cost": float(declared_cost) if declared_cost is not None else None,
        "declared_total_hours": float(declared_h) if declared_h is not None else None,
        "arithmetic": {"consistent": consistent, "note": "；".join(notes),
                       "non_numeric_steps": non_numeric},
        "breakdown": breakdown, "has_constraints": has_constraints,
        "constraint_violations": violations,
        "sample": {"source": source, "count": count, "storage": storage, "note": sample_note},
        "method": "equipment_h + manual_h + wait_h + assay_h 分解；成本/时长逐步求和后与声明值核对，再与硬阈值比较",
    }


# ---------------------------------------------------------------------------
# risk & ethics helpers
# ---------------------------------------------------------------------------

def risk_paths(plan: Dict[str, Any], case: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for r in (plan.get("risks") or case.get("risks") or []):
        rd = r if isinstance(r, dict) else {"failure": str(r)}
        failure = first_present(rd, ["failure", "failure_mode", "risk", "事件", "风险"], "")
        criterion = first_present(rd, ["criterion", "criteria", "判据", "检测", "detection"], None)
        action = first_present(rd, ["action", "处置", "处理", "response"], None)
        downgrade = first_present(rd, ["downgrade", "downgrade_path", "降级路径", "降级"], None)
        alternative = first_present(rd, ["alternative", "替代", "替代方案", "fallback"], None)
        escalation = first_present(rd, ["escalation", "human_escalation", "转人工", "专家复核"], None)
        out.append({
            "failure_mode": failure, "criterion": criterion, "action": action,
            "downgrade_path": downgrade, "alternative": alternative,
            "human_escalation": escalation,
            "completeness": sum(present(x) for x in (criterion, action, downgrade, alternative, escalation)),
            "locator": "plan.risks[]",
        })
    return out


def ethics_path(plan: Dict[str, Any], case: Dict[str, Any]) -> Dict[str, Any]:
    eth = as_dict(plan.get("ethics") or case.get("ethics") or {})
    samples = as_dict(plan.get("samples") or case.get("samples") or {})
    conf = as_dict(plan.get("confirmations") or case.get("confirmations") or {})
    blob = json.dumps({"ethics": eth, "samples": samples, "steps": plan.get("steps", [])},
                      ensure_ascii=False).lower()

    def hit(keywords: Iterable[str], *, word_boundary: bool = False) -> bool:
        for kw in keywords:
            kw = kw.lower()
            if word_boundary and re.fullmatch(r"[a-z]+", kw):
                if re.search(r"\b" + re.escape(kw) + r"\b", blob):
                    return True
            elif kw in blob:
                return True
        return False

    # English tokens require word boundaries to avoid e.g. "rat" in "temperature".
    involves_animal = hit(("动物", "小鼠", "大鼠", "实验动物")) or \
        hit(("animal", "mouse", "mice", "rat", "rabbit"), word_boundary=True)
    involves_human = hit(("人体", "人样本", "受试者", "临床", "志愿者", "血液样本", "人体样本")) or \
        hit(("human", "patient", "volunteer", "clinical"), word_boundary=True)
    hazardous = hit(("危险试剂", "有毒", "放射", "腐蚀性", "生物安全", "剧毒", "易燃")) or \
        hit(("hazard", "toxic", "radioactive", "corrosive", "biosafety"), word_boundary=True)
    personal_data = hit(("个人数据", "隐私", "基因数据", "个人信息")) or \
        hit(("pii",), word_boundary=True) or ("personal data" in blob)
    any_indicator = involves_animal or involves_human or hazardous or personal_data
    indicators = {
        "animal": involves_animal, "human_sample": involves_human,
        "hazardous_reagent": hazardous, "personal_data": personal_data,
    }
    approval = first_present(eth, ["approval_level", "approval", "审批级别", "level"], None)
    materials = first_present(eth, ["required_materials", "materials", "所需材料", "材料"], None)
    lead = first_present(eth, ["lead_time", "duration_days", "审批时长", "周期"], None)
    status = first_present(eth, ["status", "state", "状态"], None)
    if status is None:
        status = first_present(as_dict(conf.get("ethics")), ["status", "state"], None)
    if not any_indicator:
        return {
            "indicators": indicators, "indicator_note": "未检测到需伦理/安全审批的对象",
            "involves_human": False, "approval_status": status,
            "approval_level": approval, "required_materials": materials, "lead_time": lead,
            "verdict": NOT_APPLICABLE,
            "note": "方案未涉及动物/人体样本/危险试剂/个人数据；如实际涉及需重新核对",
        }
    provided = [present(x) for x in (approval, materials, lead)]
    if all(provided) and str(status or "").lower() in ("approved", "已批准", "granted"):
        verdict = SATISFIED
        note = "已给出审批级别、材料与时长，并标注已批准（仍需按原文复核批件）"
    elif all(provided):
        verdict = NEEDS_CONFIRM
        note = "已给出审批级别/材料/时长，但批准状态未确认；不得写成已批准"
    else:
        verdict = NOT_STATED
        note = "涉及受监管对象，但审批级别/材料/时长不全：" + \
               "/".join(n for n, ok in zip(("审批级别", "材料清单", "时长"), provided) if not ok) + "缺失"
    return {
        "indicators": indicators,
        "indicator_note": "检测到：" + "、".join(k for k, v in indicators.items() if v),
        "involves_human": involves_human, "approval_status": status,
        "approval_level": approval, "required_materials": materials, "lead_time": lead,
        "verdict": verdict, "note": note,
    }


# ---------------------------------------------------------------------------
# evidence grounding — bind every judgement to verbatim source text
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# high-score pattern: hard-constraint ledger, sample accounting,
# evidence ledger, confirmation binding, infeasibility witness
# ---------------------------------------------------------------------------

def _constraint_items(case: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Normalize case constraints (dict or list) into atomic constraint records."""
    items: List[Dict[str, Any]] = []
    cons = case.get("constraints")
    if isinstance(cons, dict):
        special = {
            "max_cost": ("total_cost", "<=", "currency"),
            "budget": ("total_cost", "<=", "currency"),
            "max_budget": ("total_cost", "<=", "currency"),
            "max_time_h": ("total_hours", "<=", "h"),
            "deadline_h": ("total_hours", "<=", "h"),
            "max_hours": ("total_hours", "<=", "h"),
            "min_samples": ("independent_n", ">=", "samples"),
            "max_samples": ("independent_n", "<=", "samples"),
        }
        for key, val in cons.items():
            metric, op, unit = special.get(str(key), (str(key), "<=", ""))
            items.append({"id": str(key), "name": str(key), "metric": metric,
                          "op": op, "limit": val, "unit": unit,
                          "source": "case.constraints." + str(key)})
    elif isinstance(cons, list):
        for i, c in enumerate(cons):
            if not isinstance(c, dict):
                continue
            lhs = first_present(c, ["lhs", "field", "name", "metric", "id"], f"constraint_{i}")
            items.append({
                "id": str(first_present(c, ["id"], f"C{i + 1}")),
                "name": str(lhs), "metric": str(lhs),
                "op": str(first_present(c, ["op", "operator"], "<=")),
                "limit": first_present(c, ["rhs", "limit", "value", "max", "min"], None),
                "unit": str(first_present(c, ["unit"], "")),
                "source": str(first_present(c, ["source", "evidence", "locator"],
                                            f"case.constraints[{i}]")),
            })
    return items


def sample_accounting(plan: Dict[str, Any], case: Dict[str, Any]) -> Dict[str, Any]:
    """Separate independent units from technical readings; groups x units x readings."""
    raw = plan.get("raw", {}) or {}
    s = as_dict(plan.get("samples") or case.get("samples") or {})
    declared = first_present(s, ["count", "n", "total_n", "数量", "sample_n"], None)
    groups_raw = first_present(raw, ["groups", "treatment_groups", "arms", "处理组"], None)
    if groups_raw is None:
        groups_raw = first_present(s, ["groups", "treatment_groups", "arms", "处理组"], None)
    per_group = first_present(s, ["per_group", "n_per_group", "每组", "units_per_group"], None)
    readings = first_present(s, ["technical_readings", "technical_replicates", "replicates",
                                 "技术重复", "readings"], 1)
    controls = plan.get("controls") or []
    n_controls = len(controls) if isinstance(controls, list) else 0
    groups_n = (len(groups_raw) if isinstance(groups_raw, list)
                else (number(to_decimal(groups_raw)) if groups_raw is not None else None))
    independent_n = None
    if per_group is not None and groups_n is not None:
        independent_n = number(to_decimal(per_group)) * groups_n + n_controls
    elif declared is not None:
        independent_n = number(to_decimal(declared))
    tr = number(to_decimal(readings), 1.0)
    if tr <= 0:
        tr = 1.0
    note = ("独立重复(independent units)与技术读数(technical readings)分开计；"
            "技术重复不得当作 independent n；样本不足或审批未完成为阻塞/待确认。")
    if declared is not None and independent_n is not None and per_group is not None:
        if abs(number(to_decimal(declared)) - independent_n) > 1e-6:
            note += f" 声明样本数 {declared} 与组数核算 {independent_n} 不一致，须复核。"
    return {
        "case_id": case["case_id"], "plan_id": plan.get("id"),
        "source": first_present(s, ["source", "来源", "origin", "bank"], None),
        "storage": first_present(s, ["storage", "保存", "condition"], None),
        "groups": groups_n, "per_group": number(to_decimal(per_group)) if per_group is not None else None,
        "control_units": n_controls, "technical_readings": tr,
        "independent_n": independent_n,
        "declared_n": number(to_decimal(declared)) if declared is not None else None,
        "total_readings": independent_n * tr if independent_n is not None else None,
        "note": note,
    }


def constraint_ledger(plan: Dict[str, Any], case: Dict[str, Any]) -> Dict[str, Any]:
    """Check each hard threshold: value / limit / unit / signed margin / decision / source."""
    est = estimate_time_sample(plan, case)
    acct = sample_accounting(plan, case)
    metrics = {
        "total_cost": est["total_cost"], "total_hours": est["total_hours"],
        "independent_n": acct["independent_n"],
        "technical_readings": acct["technical_readings"],
    }
    rows: List[Dict[str, Any]] = []
    for c in _constraint_items(case):
        limit = to_decimal(c.get("limit"))
        metric = c["metric"]
        value = to_decimal(metrics.get(metric))
        if value is None:
            value = to_decimal(_raw_field(plan, case, metric))
        if value is None:
            value = to_decimal(first_present(plan.get("raw", {}), [metric, str(c["name"])], None))
        op = c["op"]
        if value is None or limit is None:
            decision, margin = "unknown", None
        else:
            v, l = float(value), float(limit)
            if op == "<=":
                margin, decision = round(l - v, 6), ("pass" if v <= l else "fail")
            elif op == ">=":
                margin, decision = round(v - l, 6), ("pass" if v >= l else "fail")
            elif op == "==":
                margin, decision = round(-abs(v - l), 6), ("pass" if abs(v - l) < 1e-9 else "fail")
            elif op == "<":
                margin, decision = round(l - v, 6), ("pass" if v < l else "fail")
            elif op == ">":
                margin, decision = round(v - l, 6), ("pass" if v > l else "fail")
            else:
                decision, margin = "unknown", None
        rows.append({
            "id": c["id"], "name": c["name"], "metric": metric,
            "computed_value": float(value) if value is not None else None,
            "limit": float(limit) if limit is not None else None,
            "unit": c["unit"], "op": op, "signed_margin": margin,
            "decision": decision, "source": c["source"],
            "locator": f"{c['source']} vs review.time_sample / review.sample_accounting",
        })
    counts = {d: sum(1 for r in rows if r["decision"] == d) for d in ("pass", "fail", "unknown")}
    return {
        "case_id": case["case_id"], "plan_id": plan.get("id"), "rows": rows, "counts": counts,
        "failed": [r["id"] for r in rows if r["decision"] == "fail"],
        "method": ("逐条硬约束：computed value / limit / unit / signed margin / decision / source；"
                   "通过方向 margin>=0 表示有余量，负值表示越界；unknown 不冒充通过。"),
    }


def bind_confirmations(plan: Dict[str, Any], case: Dict[str, Any]) -> Dict[str, Any]:
    """Bind every confirmation to affected steps and its clearance condition."""
    conf = as_dict(plan.get("confirmations") or case.get("confirmations") or {})
    steps = plan.get("steps", []) or []
    key_hints = {
        "safety": ("危险", "toxic", "hazard", "放射", "腐蚀", "安全", "biosafety"),
        "ethics": ("动物", "人体", "animal", "human", "patient", "受试", "样本", "伦理"),
        "equipment_availability": ("equipment", "设备", "仪器", "furnace", "microscope", "采购"),
        "expert_review": ("参数", "判读", "统计", "expert", "复核"),
    }
    rows: List[Dict[str, Any]] = []
    for key, val in conf.items():
        if isinstance(val, dict):
            status = first_present(val, ["status", "state"], "unknown")
            condition = first_present(val, ["clearance", "clear", "condition", "要求",
                                           "解除条件", "材料"], "")
            evidence = first_present(val, ["evidence", "依据", "source"], "")
        else:
            status, condition, evidence = str(val), "", ""
        hints = key_hints.get(str(key), (str(key),))
        affected = []
        for s in steps:
            blob = json.dumps(s, ensure_ascii=False).lower()
            if any(h.lower() in blob for h in hints):
                affected.append(s["index"])
        rows.append({
            "id": str(key), "status": str(status), "affected_steps": affected,
            "clearance_condition": condition, "evidence": evidence,
            "executable": str(status) in ("approved", "confirmed", "not_applicable"),
            "note": ("未确认项不得写成已批准；须绑定受影响步骤并写清解除条件。" ),
        })
    return {"case_id": case["case_id"], "plan_id": plan.get("id"), "rows": rows,
            "open": [r["id"] for r in rows if not r["executable"]]}


def _evidence_kind(item: Dict[str, Any]) -> str:
    loc = " ".join(item.get("evidence_locator") or [item.get("locator", "")]).lower()
    src = str(item.get("criterion_source", "")).lower()
    if "review." in loc or "重算" in loc or "constraint" in loc:
        return "calculation"
    if any(k in src or k in str(item.get("item", "")) for k in ("确认", "approv", "伦理", "安全")):
        return "confirmation"
    if any(k in src for k in ("假设", "assumption")):
        return "assumption"
    return "source_fact"


def evidence_ledger(plan: Dict[str, Any], case: Dict[str, Any],
                    review: Dict[str, Any]) -> Dict[str, Any]:
    """Structured evidence ledger with locators, verbatim quotes and extraction uncertainty."""
    rows: List[Dict[str, Any]] = []
    for item in review.get("checklist", []):
        quote = item.get("evidence_quote", "")
        rows.append({
            "evidence_id": "EV-" + str(item.get("id", "")),
            "source_id": "SRC-" + str(item.get("id", "")),
            "path_locator": item.get("evidence_locator") or [item.get("locator", "")],
            "quote": quote,
            "criterion_source": item.get("criterion_source", ""),
            "kind": _evidence_kind(item),
            "extraction_uncertainty": ("verbatim from supplied input; no OCR/inference"
                                       if quote else "no source text available — not satisfied by default"),
            "claim": item.get("item", ""), "verdict": item.get("verdict", ""),
        })
    return {"case_id": case["case_id"], "plan_id": plan.get("id"), "rows": rows,
            "note": ("区分 source_fact / assumption / calculation / confirmation / proposal；"
                     "模拟价格与预约仍是场景输入，不冒充真实报价或已批准状态。")}


def infeasibility_witness(review: Dict[str, Any], ledger: Dict[str, Any],
                          verdict: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """For a blocked verdict, give a concrete failing point with the fewest failed constraints."""
    if verdict.get("decision") not in ("blocked", "infeasible"):
        return None
    est = review.get("time_sample", {}) or {}
    return {
        "decision": verdict["decision"],
        "failed_constraints": ledger.get("failed", []),
        "failed_checks": [{"id": b.get("id"), "item": b.get("item"), "reason": b.get("reason")}
                          for b in review.get("blockers", [])],
        "concrete_point": {
            "total_cost": est.get("total_cost"), "total_hours": est.get("total_hours"),
            "independent_n": (review.get("sample_accounting") or {}).get("independent_n"),
        },
        "claim": ("该方案在给定输入与声明硬阈值下不通过；这是具体失败见证，"
                  "不等于证明科学上绝对不可行——修复失败约束后可重新审查。"),
    }


def _snippet(value: Any, maxlen: int = 300) -> str:
    """Render a source value as a compact, verbatim, reviewable quote."""
    if value is None:
        return ""
    if isinstance(value, str):
        s = value.strip()
    else:
        s = json.dumps(value, ensure_ascii=False, sort_keys=True)
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= maxlen else s[:maxlen] + "…"


def _raw_field(plan: Dict[str, Any], case: Dict[str, Any], path: str) -> Any:
    """Resolve a dotted path against raw plan/case data for verbatim quoting."""
    root_name, _, rest = path.partition(".")
    root = plan.get("raw", {}) if root_name == "plan" else case.get("raw", {})
    cur: Any = root
    for token in [t for t in rest.split(".") if t]:
        if isinstance(cur, list):
            try:
                cur = cur[int(token)]
            except (ValueError, IndexError):
                return None
        elif isinstance(cur, dict):
            cur = cur.get(token)
        else:
            return None
    return cur


def ground_evidence(checklist: List[Dict[str, Any]], plan: Dict[str, Any],
                    case: Dict[str, Any], review: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Attach verbatim source quotes + evidence_locator to every checklist item.

    Correctness rule: a quote must come from the actual input.  When the input
    genuinely lacks the field, the quote states the exact path that was checked
    and is empty of invented content — so "not written" stays distinguishable
    from "satisfied" and every judgement can be independently re-checked.
    """
    # Map each check id to the raw paths that justify it.
    path_map: Dict[str, List[str]] = {
        "H1": ["plan.hypothesis"],
        "H2": ["plan.variables"],
        "H3": ["plan.parameters", "case.parameter_domains"],
        "C1": ["plan.controls", "case.required_controls"],
        "C2": ["plan.controls"],
        "E1": ["plan.steps"],
        "E2": ["plan.steps", "case.resources"],
        "E3": ["case.confirmations"],
        "T1": ["plan.steps", "plan.total_cost", "plan.total_duration_h"],
        "T2": ["case.constraints", "plan.steps"],
        "T3": ["plan.samples", "case.samples", "plan.ethics"],
        "P1": ["plan.parameters"],
        "P2": ["plan.parameters", "plan.risks"],
        "R1": ["plan.risks"],
        "R2": ["plan.risks"],
        "S1": ["plan.ethics", "plan.samples", "plan.steps"],
        "S2": ["plan.ethics", "case.confirmations"],
        "J1": ["plan.readout_criteria", "plan.success_criteria",
               "plan.endpoints", "plan.判读标准"],
    }
    est = review.get("time_sample", {}) or {}
    recon = review.get("resource_reconciliation", []) or []
    for item in checklist:
        cid = item.get("id", "")
        quotes: List[str] = []
        evidence_locators: List[str] = []
        for p in path_map.get(cid, []):
            val = _raw_field(plan, case, p)
            if val is not None and present(val):
                q = _snippet(val)
                if q:
                    quotes.append(f"{p} = {q}")
                    evidence_locators.append(p)
        # Structured computed evidence (still derived strictly from input).
        if cid == "E2" and recon:
            rows = "; ".join(f"{r.get('item')}:{r.get('status')}" for r in recon)
            quotes.append(f"review.resource_reconciliation = {rows}")
            evidence_locators.append("review.resource_reconciliation")
        if cid in ("T1", "T2") and est:
            calc = (f"重算 total_cost={est.get('total_cost')}, total_hours={est.get('total_hours')}, "
                    f"约束违例={est.get('constraint_violations')}")
            quotes.append(f"review.time_sample = {calc}")
            evidence_locators.append("review.time_sample")
        existing = item.get("evidence_quote", "")
        if existing and not quotes:
            # A quote already supplied by the check/Agent — keep it verbatim.
            if not evidence_locators:
                evidence_locators = [item.get("locator", "")]
        elif quotes:
            merged = " || ".join(quotes)
            if existing and existing not in merged:
                # Preserve an Agent-supplied quote but label the auto-grounded source.
                merged = merged + " || " + existing
            item["evidence_quote"] = merged
        else:
            item["evidence_quote"] = ""
        item["evidence_locator"] = evidence_locators or [item.get("locator", "")]
        item["verifiable"] = bool(item.get("evidence_quote"))
    return checklist


def check_readout_criteria(plan: Dict[str, Any], case: Dict[str, Any]) -> List[Dict[str, Any]]:
    """J1 — readout/interpretation criteria are part of the required deliverable."""
    raw = plan.get("raw", {}) or {}
    val = first_present(raw, ["readout_criteria", "success_criteria", "endpoints",
                              "readout", "判读标准", "终点指标", "判读"], None)
    # Also accept criteria embedded in parameters/risks when explicitly named.
    blob = json.dumps({"parameters": plan.get("parameters", []), "risks": plan.get("risks", [])},
                      ensure_ascii=False)
    implicit = any(k in blob for k in ("判读", "readout", "acceptance", "终点", "success criterion"))
    has = present(val) or implicit
    return [_item(
        "J1", "判读标准", "给出判读/终点标准使结果可复核",
        "交付要求：实验方案含判读标准 / 方案 readout 段",
        NOT_STATED if not has else SATISFIED,
        "plan.readout_criteria / plan.parameters[].acceptance",
        ("方案给出判读标准，仍需按原文复核阈值" if has else
         "方案未给出判读/终点标准；结果无法据固定口径判读，不得视为默认满足"),
        _snippet(val) if present(val) else "",
        impact="缺判读标准会让同一数据得出不同结论，复跑不可比",
        action="补成功/失败阈值、终点指标与统计口径（如 CV 上限、效应量判据）")]


# ---------------------------------------------------------------------------
# full review of one plan + comparisons + verdict
# ---------------------------------------------------------------------------

def review_plan(plan: Dict[str, Any], case: Dict[str, Any]) -> Dict[str, Any]:
    checklist: List[Dict[str, Any]] = []
    checklist += check_hypothesis_variables(plan, case)
    checklist += check_controls(plan, case)
    checklist += check_equipment_materials(plan, case)
    checklist += check_time_cost(plan, case)
    checklist += check_parameter_ranges(plan, case)
    checklist += check_risk_contingency(plan, case)
    checklist += check_ethics_safety(plan, case)
    checklist += check_readout_criteria(plan, case)
    counts = {v: sum(1 for i in checklist if i["verdict"] == v) for v in sorted(ITEM_VERDICTS)}
    blockers = [i for i in checklist if i["verdict"] == NOT_SATISFIED]
    conditions = [i for i in checklist if i["verdict"] in (NEEDS_CONFIRM, NOT_STATED)]
    review = {
        "plan_id": plan.get("id"), "version": plan.get("version"),
        "checklist": checklist, "checklist_counts": counts,
        "resource_reconciliation": reconcile_resources(plan, case),
        "time_sample": estimate_time_sample(plan, case),
        "risk_contingency": risk_paths(plan, case),
        "ethics_safety": ethics_path(plan, case),
        "sample_accounting": sample_accounting(plan, case),
        "hard_constraint_ledger": constraint_ledger(plan, case),
        "confirmation_bindings": bind_confirmations(plan, case),
        "blockers": [{"id": i["id"], "item": i["item"], "reason": i["reason"],
                      "locator": i["locator"], "action": i["action"]} for i in blockers],
        "conditions": [{"id": i["id"], "item": i["item"], "reason": i["reason"],
                        "locator": i["locator"], "action": i["action"]} for i in conditions],
    }
    # Bind every judgement to verbatim source text (independently re-checkable).
    review["checklist"] = ground_evidence(checklist, plan, case, review)
    review["evidence_coverage"] = {
        "total": len(review["checklist"]),
        "verifiable": sum(1 for i in review["checklist"] if i.get("verifiable")),
    }
    review["evidence_ledger"] = evidence_ledger(plan, case, review)
    return review


def decide_verdict(review: Dict[str, Any]) -> Dict[str, Any]:
    counts = review["checklist_counts"]
    n_block = counts.get(NOT_SATISFIED, 0)
    n_cond = counts.get(NEEDS_CONFIRM, 0) + counts.get(NOT_STATED, 0)
    # A failed hard threshold is an independent hard blocker (high-score rule:
    # hard feasibility comes first, numerical slack decides pass/fail).
    ledger = review.get("hard_constraint_ledger") or {}
    failed_thresholds = ledger.get("failed", []) or []
    if failed_thresholds:
        n_block += len(failed_thresholds)
    if n_block:
        decision = "blocked"
    elif n_cond:
        decision = "conditional"
    else:
        decision = "feasible"
    conditions = [c["reason"] for c in review["conditions"] if c.get("reason")]
    blockers = [b["reason"] for b in review["blockers"] if b.get("reason")]
    if failed_thresholds:
        blockers = blockers + [f"硬阈值越界: {fid}" for fid in failed_thresholds]
    if decision == "blocked":
        rationale = (f"存在 {n_block} 项明确不满足的检查项/硬阈值越界，方案当前不可开工；"
                     "须先消除阻塞，失败见证见 infeasibility_witness。")
    elif decision == "conditional":
        rationale = f"无明确不满足项，但有 {n_cond} 项缺失或待确认；只有满足所列条件后才可推进。"
    else:
        rationale = "七类检查项均有正面证据且无缺失/冲突；可按方案推进（仍需执行阶段常规确认）。"
    vd = {
        "plan_id": review["plan_id"], "version": review["version"],
        "decision": decision, "rationale": rationale,
        "conditions": dedupe(conditions), "blockers": dedupe(blockers),
        "checklist_counts": counts,
        "failed_hard_thresholds": failed_thresholds,
    }
    vd["infeasibility_witness"] = infeasibility_witness(review, ledger, vd)
    return vd


# ---------------------------------------------------------------------------
# output-contract mapping
# ---------------------------------------------------------------------------

def contract_value(key: Any, case: Dict[str, Any], result: Dict[str, Any]) -> Any:
    name = str(key).strip().lower()
    compact = re.sub(r"[^a-z0-9]", "", name)
    review = result.get("review", {})
    verdict = result.get("verdict", {})
    table: Dict[str, Any] = {
        "case_id": case["case_id"],
        "status": result.get("status"),
        "task": "feasibility-review",
        "feasible": verdict.get("decision") == "feasible",
        "feasibility": verdict.get("decision"),
        "decision": verdict.get("decision"),
        "recommended_plan": verdict.get("recommended_plan"),
        "selected_plan": verdict.get("selected_plan") or verdict.get("plan_id"),
        "rejection_reasons": verdict.get("rejection_reasons"),
        "plan_comparison": verdict.get("plan_comparison"),
        "comparison": verdict.get("plan_comparison"),
        "verdict": verdict,
        "review": review,
        "review_report": review,
        "checklist": review.get("checklist"),
        "checks": review.get("checklist"),
        "checklist_counts": review.get("checklist_counts"),
        "evidence_coverage": review.get("evidence_coverage"),
        "resource_reconciliation": review.get("resource_reconciliation"),
        "resource_status": review.get("resource_reconciliation"),
        "resources_checked": review.get("resource_reconciliation"),
        "equipment_status": review.get("resource_reconciliation"),
        "time_sample_estimate": review.get("time_sample"),
        "time_cost": review.get("time_sample"),
        "estimate": review.get("time_sample"),
        "total_cost": review.get("time_sample", {}).get("total_cost"),
        "cost": review.get("time_sample", {}).get("total_cost"),
        "total_duration_h": review.get("time_sample", {}).get("total_hours"),
        "total_hours": review.get("time_sample", {}).get("total_hours"),
        "risk_contingency": review.get("risk_contingency"),
        "risks": review.get("risk_contingency"),
        "risk_and_contingency": review.get("risk_contingency"),
        "ethics_safety": review.get("ethics_safety"),
        "ethics": review.get("ethics_safety"),
        "safety": review.get("ethics_safety"),
        "conditions": verdict.get("conditions"),
        "blockers": verdict.get("blockers"),
        "selected_plan": verdict.get("plan_id"),
        "selected_plan_id": verdict.get("plan_id"),
        "plan_id": verdict.get("plan_id"),
        "plan": result.get("plan"),
        "experiment_plan": result.get("plan"),
        "sources": result.get("sources"),
        "evidence": result.get("evidence"),
        "uncertainty": result.get("uncertainty"),
        "uncertainties": result.get("uncertainty"),
        "needs_confirmation": verdict.get("conditions"),
        "changes": result.get("changes"),
        "routing": result.get("routing"),
        "version": VERSION,
    }
    if name in table:
        return table[name]
    for alias, value in table.items():
        c = re.sub(r"[^a-z0-9]", "", alias)
        if c and (c in compact or compact in c):
            return value
    return None


def make_result(case: Dict[str, Any], plan: Dict[str, Any],
                review: Dict[str, Any], verdict: Dict[str, Any]) -> Dict[str, Any]:
    checklist = review["checklist"]
    sources = dedupe([str(i.get("locator")) for i in checklist if present(i.get("locator"))])
    evidence = [{"id": i["id"], "source": i.get("criterion_source", ""),
                 "locator": i.get("locator", ""), "quote": i.get("evidence_quote", ""),
                 "verdict": i["verdict"], "claim": i["item"]} for i in checklist]
    uncertainty = dedupe(
        [i["reason"] for i in checklist if i["verdict"] in (NEEDS_CONFIRM, NOT_STATED) and i.get("reason")]
    )
    # Honest change/operation record: what this deterministic pass actually did.
    changes = [
        {"step": "normalize", "action": "规范化 case.json 字段并保留原始值用于逐字引用",
         "result": f"case_id={case['case_id']}, candidates={len(case['candidates'])}"},
        {"step": "checklist", "action": "七类+判读标准逐项判定并绑定原文证据",
         "result": f"items={len(checklist)}, coverage={review.get('evidence_coverage')}"},
        {"step": "reconcile", "action": "资源四态核验（已具备/可外协/需采购/不具备）",
         "result": f"rows={len(review['resource_reconciliation'])}"},
        {"step": "recompute", "action": "按步骤重算成本/时长并与声明值、硬阈值核对",
         "result": f"cost={review['time_sample']['total_cost']}, hours={review['time_sample']['total_hours']}, "
                   f"consistent={review['time_sample']['arithmetic']['consistent']}"},
        {"step": "constraint_ledger", "action": "逐条硬阈值核对（value/limit/unit/signed_margin/decision/source）",
         "result": f"counts={review.get('hard_constraint_ledger', {}).get('counts')}, "
                   f"failed={review.get('hard_constraint_ledger', {}).get('failed')}"},
        {"step": "sample_accounting", "action": "区分独立重复与技术读数，按组数核算样本量",
         "result": f"independent_n={review.get('sample_accounting', {}).get('independent_n')}, "
                   f"technical_readings={review.get('sample_accounting', {}).get('technical_readings')}"},
        {"step": "confirmations", "action": "确认项绑定受影响步骤并写清解除条件",
         "result": f"open={review.get('confirmation_bindings', {}).get('open')}"},
        {"step": "verdict", "action": "生成可执行结论并排序候选方案",
         "result": f"decision={verdict.get('decision')}, recommended={verdict.get('recommended_plan')}"},
    ]
    decision = verdict.get("decision")
    result: Dict[str, Any] = {
        "case_id": case["case_id"],
        "task": "feasibility-review",
        "status": "complete" if decision in ("feasible", "conditional") else "blocked",
        "tool": TOOL, "version": VERSION,
        # Top-level executable conclusion — always present, not only via contract.
        "decision": decision,
        "feasibility": decision,
        "recommended_plan": verdict.get("recommended_plan"),
        "selected_plan": verdict.get("selected_plan") or verdict.get("plan_id") or plan.get("id"),
        "plan_comparison": verdict.get("plan_comparison"),
        "rejection_reasons": verdict.get("rejection_reasons"),
        "infeasibility_witness": verdict.get("infeasibility_witness"),
        "recommendation_rationale": verdict.get("recommendation_rationale"),
        "review": review,
        "verdict": verdict,
        "plan": plan.get("raw", plan),
        "plan_id": plan.get("id"),
        "checklist_counts": review["checklist_counts"],
        "hard_constraint_ledger": review.get("hard_constraint_ledger"),
        "sample_accounting": review.get("sample_accounting"),
        "confirmation_bindings": review.get("confirmation_bindings"),
        "evidence_ledger": review.get("evidence_ledger"),
        "evidence_coverage": review.get("evidence_coverage"),
        "conditions": verdict["conditions"],
        "blockers": verdict["blockers"],
        "sources": sources,
        "evidence": evidence,
        "uncertainty": uncertainty,
        "changes": changes,
        "routing": {
            "decision": verdict["decision"],
            "needs_confirmation": verdict["conditions"],
            "conflicts": verdict["blockers"],
            "uncertainty": uncertainty,
        },
    }
    contract = case.get("output_contract")
    fields: List[Any] = []
    if isinstance(contract, dict):
        fields = list(contract.keys()) + [f for f in as_list(
            first_present(contract, ["fields", "required_fields", "required"], []))]
    elif isinstance(contract, list):
        fields = list(contract)
    for key in fields:
        result[str(key)] = contract_value(key, case, result)
    return result


# ---------------------------------------------------------------------------
# commands
# ---------------------------------------------------------------------------

def cmd_preflight(args: argparse.Namespace) -> int:
    raw = read_json(Path(args.case), {})
    case = normalize_case(raw, Path(args.case))
    task_text = read_text(Path(args.task)) if args.task else read_text(Path(args.case).parent / "task.md")
    materials: List[str] = []
    inp = Path(args.case).parent
    if inp.exists():
        materials = sorted(p.name for p in inp.iterdir() if p.is_file())
    errors: List[str] = []
    if not present(case["goal"]):
        errors.append("研究目标/任务说明缺失")
    if not case["candidates"]:
        errors.append("未提供候选方案（candidate_plans/plans），审查将针对空方案")
    if not case["resources"]:
        errors.append("未提供资源/条件清单，四态核验将标 needs_confirmation")
    pf = {
        "case_id": case["case_id"], "goal": case["goal"], "task_present": bool(task_text),
        "materials": materials, "output_contract": case["output_contract"],
        "resource_contract_ids": sorted(case["resources"].keys()),
        "parameter_domains": sorted(case["domains"].keys()),
        "required_controls": case["required_controls"],
        "constraints": case["constraints"], "candidate_count": len(case["candidates"]),
        "checklist_categories": CATEGORIES, "errors": errors, "version": VERSION,
    }
    write_json(Path(args.work) / "preflight.json", pf)
    print(json.dumps({"preflight": str(Path(args.work) / "preflight.json"),
                      "errors": errors}, ensure_ascii=False))
    return 1 if not case["candidates"] else 0


def _review_and_write(case: Dict[str, Any], plan: Dict[str, Any], work: Path) -> Dict[str, Any]:
    review = review_plan(plan, case)
    write_json(work / "review.json", review)
    write_json(work / "resource_reconciliation.json",
               {"case_id": case["case_id"], "plan_id": plan.get("id"),
                "rows": review["resource_reconciliation"]})
    write_json(work / "time_sample.json", review["time_sample"])
    write_json(work / "risk_contingency.json",
               {"case_id": case["case_id"], "plan_id": plan.get("id"),
                "paths": review["risk_contingency"]})
    write_json(work / "ethics_safety.json",
               {"case_id": case["case_id"], "plan_id": plan.get("id"),
                "path": review["ethics_safety"]})
    write_json(work / "hard_constraint_ledger.json", review.get("hard_constraint_ledger", {}))
    write_json(work / "sample_accounting.json", review.get("sample_accounting", {}))
    write_json(work / "confirmation_bindings.json", review.get("confirmation_bindings", {}))
    write_json(work / "evidence_ledger.json", review.get("evidence_ledger", {}))
    return review


def cmd_review(args: argparse.Namespace) -> int:
    case = normalize_case(read_json(Path(args.case), {}), Path(args.case))
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    plan = choose_plan(case, getattr(args, "plan", None), work)
    review = _review_and_write(case, plan, work)
    write_json(work / "plan.json", plan.get("raw", plan))
    print(json.dumps({"case_id": case["case_id"], "plan_id": plan.get("id"),
                      "counts": review["checklist_counts"],
                      "review": str(work / "review.json")}, ensure_ascii=False))
    return 0


def _simple_cmd(args: argparse.Namespace, name: str, builder) -> int:
    case = normalize_case(read_json(Path(args.case), {}), Path(args.case))
    work = Path(args.work)
    work.mkdir(parents=True, exist_ok=True)
    plan = choose_plan(case, getattr(args, "plan", None), work)
    data = builder(plan, case)
    write_json(work / f"{name}.json", data)
    print(json.dumps({"case_id": case["case_id"], "plan_id": plan.get("id"),
                      "out": str(work / f"{name}.json")}, ensure_ascii=False))
    return 0


def cmd_verdict(args: argparse.Namespace) -> int:
    case = normalize_case(read_json(Path(args.case), {}), Path(args.case))
    work = Path(args.work)
    review = read_json(work / "review.json", None)
    if review is None:
        plan = choose_plan(case, None, work)
        review = _review_and_write(case, plan, work)
    # review all candidates for comparison
    comparisons = []
    for p in all_plans(case):
        if str(p.get("id")) == str(review.get("plan_id")):
            rv = review
        else:
            rv = review_plan(p, case)
        vd = decide_verdict(rv)
        comparisons.append({"plan_id": p.get("id"), "version": p.get("version"),
                            "decision": vd["decision"],
                            "blockers": rv["checklist_counts"].get(NOT_SATISFIED, 0),
                            "failed_thresholds": len(vd.get("failed_hard_thresholds", [])),
                            "conditions": rv["checklist_counts"].get(NEEDS_CONFIRM, 0) +
                                          rv["checklist_counts"].get(NOT_STATED, 0),
                            "total_cost": rv["time_sample"]["total_cost"],
                            "total_hours": rv["time_sample"]["total_hours"]})
    order = {"feasible": 0, "conditional": 1, "blocked": 2, "infeasible": 3}
    comparisons.sort(key=lambda c: (order.get(c["decision"], 9), c["blockers"], c["conditions"]))
    decision = decide_verdict(review)
    decision["selected_plan"] = review.get("plan_id")
    decision["plan_comparison"] = comparisons
    decision["ranking_rule"] = "可行 > 有条件可行 > 阻塞；同级按不满足项数、待确认项数"
    # Executive recommendation: the best-ranked candidate, with explicit
    # reasons why each other candidate was not chosen (executable decision).
    if comparisons:
        best = comparisons[0]
        decision["recommended_plan"] = best["plan_id"]
        decision["recommendation_rationale"] = (
            f"候选 {best['plan_id']} 排序最优：decision={best['decision']}，"
            f"不满足项={best['blockers']}，待确认项={best['conditions']}，"
            f"重算成本={best['total_cost']}，时长={best['total_hours']}。")
        rejection = []
        for c in comparisons[1:]:
            why = []
            if c["blockers"]:
                why.append(f"{c['blockers']} 项明确不满足")
            if c["conditions"]:
                why.append(f"{c['conditions']} 项待确认/缺失")
            if c["decision"] != best["decision"]:
                why.append(f"结论为 {c['decision']} 劣于 {best['decision']}")
            rejection.append({"plan_id": c["plan_id"], "decision": c["decision"],
                              "reason": "；".join(why) or "同级但排序靠后"})
        decision["rejection_reasons"] = rejection
    else:
        decision["recommended_plan"] = None
        decision["rejection_reasons"] = []
        decision["recommendation_rationale"] = "案例未给出候选方案，无法推荐"
    write_json(work / "verdict.json", decision)
    write_json(work / "comparison.json",
               {"case_id": case["case_id"], "comparison": comparisons,
                "ranking_rule": decision["ranking_rule"]})
    print(json.dumps({"decision": decision["decision"], "plan_id": decision.get("plan_id"),
                      "comparison_rows": len(comparisons)}, ensure_ascii=False))
    return 0


def cmd_result(args: argparse.Namespace) -> int:
    case = normalize_case(read_json(Path(args.case), {}), Path(args.case))
    work, out = Path(args.work), Path(args.output)
    work.mkdir(parents=True, exist_ok=True)
    review = read_json(work / "review.json", None)
    if review is None:
        plan = choose_plan(case, None, work)
        review = _review_and_write(case, plan, work)
    verdict = read_json(work / "verdict.json", None) or decide_verdict(review)
    plan = choose_plan(case, None, work)
    result = make_result(case, plan, review, verdict)
    write_json(work / "result.json", result)
    out.mkdir(parents=True, exist_ok=True)
    for fname in ("result.json", "review.json", "verdict.json", "comparison.json",
                  "resource_reconciliation.json", "time_sample.json", "risk_contingency.json",
                  "ethics_safety.json", "hard_constraint_ledger.json", "sample_accounting.json",
                  "confirmation_bindings.json", "evidence_ledger.json"):
        src = work / fname
        if src.exists():
            write_json(out / fname, read_json(src, {}))
    print(json.dumps({"result": str(out / "result.json"), "case_id": case["case_id"],
                      "status": result["status"], "decision": verdict["decision"]}, ensure_ascii=False))
    return 0


def cmd_verify_output(args: argparse.Namespace) -> int:
    out, case = Path(args.output), normalize_case(read_json(Path(args.case), {}), Path(args.case))
    result = read_json(out / "result.json", None)
    errors: List[str] = []
    if result is None:
        errors.append("result.json 缺失")
        result = {}
    if result.get("case_id") != case["case_id"]:
        errors.append(f"case_id 不一致: {result.get('case_id')} != {case['case_id']}")
    contract = case.get("output_contract")
    required: List[str] = ["case_id", "status", "review", "verdict", "sources", "uncertainty",
                           "decision", "feasibility", "conditions", "blockers",
                           "plan_comparison", "rejection_reasons", "changes", "evidence_coverage",
                           "hard_constraint_ledger", "sample_accounting",
                           "confirmation_bindings", "evidence_ledger"]
    if isinstance(contract, dict):
        required += [str(f) for f in as_list(
            first_present(contract, ["fields", "required_fields", "required"], []))]
        required += [str(k) for k in contract.keys() if k not in ("fields", "required_fields", "required")]
    elif isinstance(contract, list):
        required += [str(f) for f in contract]
    for f in dedupe(required):
        if f not in result:
            errors.append(f"result.json 缺字段: {f}")
    verdict = result.get("verdict") or {}
    if verdict.get("decision") not in ("feasible", "conditional", "blocked", "infeasible", None):
        errors.append("verdict.decision 非法")
    if result.get("decision") != verdict.get("decision"):
        errors.append("顶层 decision 与 verdict.decision 不一致")
    # Independent re-checkability: at least some judgements must carry verbatim quotes.
    cov = result.get("evidence_coverage") or {}
    if isinstance(cov, dict) and cov.get("total") and not cov.get("verifiable"):
        errors.append("无任何检查项带原文证据引用，无法独立复核")
    ok = not errors
    write_json(out / "output-check.json", {"ok": ok, "errors": errors,
                                           "case_id": case["case_id"], "version": VERSION})
    print(json.dumps({"ok": ok, "errors": errors}, ensure_ascii=False))
    return 0 if ok else 2


def cmd_all(args: argparse.Namespace) -> int:
    case = normalize_case(read_json(Path(args.case), {}), Path(args.case))
    work, out = Path(args.work), Path(args.output)
    work.mkdir(parents=True, exist_ok=True)
    out.mkdir(parents=True, exist_ok=True)
    # preflight
    cmd_preflight(argparse.Namespace(case=args.case, work=args.work, task=getattr(args, "task", None)))
    # choose and review
    plan = choose_plan(case, getattr(args, "plan", None), work)
    review = _review_and_write(case, plan, work)
    write_json(work / "plan.json", plan.get("raw", plan))
    # verdict
    cmd_verdict(argparse.Namespace(case=args.case, work=args.work))
    # result
    rc = cmd_result(argparse.Namespace(case=args.case, work=args.work, output=args.output))
    # output contract self-check
    cmd_verify_output(argparse.Namespace(output=args.output, case=args.case))
    return rc


# ---------------------------------------------------------------------------
# parser
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog=TOOL, description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)

    def common(sp: argparse.ArgumentParser, plan: bool = False) -> None:
        sp.add_argument("--case", required=True)
        sp.add_argument("--work", required=True)
        if plan:
            sp.add_argument("--plan", default=None)

    sp = sub.add_parser("preflight")
    common(sp)
    sp.add_argument("--task", default=None)
    sp.set_defaults(func=cmd_preflight)

    sp = sub.add_parser("review"); common(sp, plan=True); sp.set_defaults(func=cmd_review)
    sp = sub.add_parser("resources"); common(sp, plan=True)
    sp.set_defaults(func=lambda a: _simple_cmd(a, "resource_reconciliation",
                                               lambda pl, ca: {"case_id": ca["case_id"],
                                                               "plan_id": pl.get("id"),
                                                               "rows": reconcile_resources(pl, ca)}))
    sp = sub.add_parser("timesample"); common(sp, plan=True)
    sp.set_defaults(func=lambda a: _simple_cmd(a, "time_sample", estimate_time_sample))
    sp = sub.add_parser("risk"); common(sp, plan=True)
    sp.set_defaults(func=lambda a: _simple_cmd(a, "risk_contingency",
                                               lambda pl, ca: {"case_id": ca["case_id"],
                                                               "plan_id": pl.get("id"),
                                                               "paths": risk_paths(pl, ca)}))
    sp = sub.add_parser("ethics"); common(sp, plan=True)
    sp.set_defaults(func=lambda a: _simple_cmd(a, "ethics_safety",
                                               lambda pl, ca: {"case_id": ca["case_id"],
                                                               "plan_id": pl.get("id"),
                                                               "path": ethics_path(pl, ca)}))
    sp = sub.add_parser("constraints"); common(sp, plan=True)
    sp.set_defaults(func=lambda a: _simple_cmd(a, "hard_constraint_ledger", constraint_ledger))
    sp = sub.add_parser("samples"); common(sp, plan=True)
    sp.set_defaults(func=lambda a: _simple_cmd(a, "sample_accounting", sample_accounting))
    sp = sub.add_parser("confirmations"); common(sp, plan=True)
    sp.set_defaults(func=lambda a: _simple_cmd(a, "confirmation_bindings", bind_confirmations))
    sp = sub.add_parser("verdict"); common(sp); sp.set_defaults(func=cmd_verdict)

    sp = sub.add_parser("result")
    common(sp)
    sp.add_argument("--output", required=True)
    sp.set_defaults(func=cmd_result)

    sp = sub.add_parser("verify-output")
    sp.add_argument("--output", required=True)
    sp.add_argument("--case", required=True)
    sp.set_defaults(func=cmd_verify_output)

    sp = sub.add_parser("all")
    common(sp, plan=True)
    sp.add_argument("--output", required=True)
    sp.add_argument("--task", default=None)
    sp.set_defaults(func=cmd_all)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return int(args.func(args) or 0)
    except Exception as exc:  # never crash without a deliverable signal
        print(json.dumps({"status": "failed", "error": f"{type(exc).__name__}: {exc}"},
                         ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
