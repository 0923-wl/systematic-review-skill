#!/usr/bin/env python3
"""
Bounded parameter optimization engine.

Deterministic, standard-library-only engine for the "Constrained Optimization
of Experimental Parameters" challenge. It turns a case.json with finite
parameter domains, resource/price/booking contracts, derived expressions,
constraints and objectives into a fully checkable, reproducible optimisation
result: feasible-domain construction, response/arbitrary safe arithmetic,
grid / staged / lexicographic search with an explicit stop criterion,
cost-response trade-off, candidate comparison, conflict diagnosis and a
result.json that preserves every original output_contract field.

Subcommands:
  inspect     - report the REAL fields of case.json (never guess the contract)
  verify      - check result.json preserves the contract fields + three blocks
  preflight   - normalise case + record the output contract
  optimize    - enumerate finite domains, evaluate, rank, pick a feasible point
  audit       - validate a chosen plan against the case contracts
  finalize    - assemble result.json with all original output_contract fields
  run         - preflight -> optimize -> audit -> finalize (one shot)

The optimiser is a helper, not an authority: it never fabricates a value for a
field it cannot read from the real case.json, and the agent must ground every
plan in the actual input material.
"""
from __future__ import annotations

import argparse
import ast
import csv
import itertools
import json
import math
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

VERSION = "1.0.0"
MAX_ENUMERATION = 200000
OPS = {
    "<=": lambda a, b: a <= b,
    ">=": lambda a, b: a >= b,
    "<": lambda a, b: a < b,
    ">": lambda a, b: a > b,
    "==": lambda a, b: a == b,
    "!=": lambda a, b: a != b,
}
FUNCS = {
    "ceil": math.ceil, "floor": math.floor, "abs": abs,
    "min": min, "max": max, "int": int, "round": round,
    "sqrt": math.sqrt,
}
CONFIRMATION_KEYS = ["safety", "ethics", "equipment_availability", "expert_review"]


# --------------------------------------------------------------------------- #
# generic helpers
# --------------------------------------------------------------------------- #
def read_json(path: Path, default: Any = None) -> Any:
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default


def write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2, default=str)
        fh.write("\n")


def read_text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8")
    except Exception:
        return ""


def as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def as_dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def to_decimal(value: Any) -> Optional[Decimal]:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float, Decimal)):
        try:
            return Decimal(str(value))
        except InvalidOperation:
            return None
    if isinstance(value, str):
        try:
            return Decimal(value.strip())
        except InvalidOperation:
            return None
    return None


def number(value: Any, default: float = 0.0) -> float:
    d = to_decimal(value)
    return float(d) if d is not None else default


def same_number(a: Any, b: Any, tol: float = 1e-6) -> bool:
    da, db = to_decimal(a), to_decimal(b)
    if da is None or db is None:
        return False
    return abs(da - db) <= Decimal(str(tol))


def first_present(obj: Dict[str, Any], keys: Iterable[str], default: Any = None) -> Any:
    for k in keys:
        if isinstance(obj, dict) and k in obj:
            return obj[k]
    return default


def case_id_of(raw: Dict[str, Any], path: Path) -> str:
    cid = first_present(raw, ["case_id", "id", "caseId", "case"])
    if cid:
        return str(cid)
    return path.parent.name or path.stem or "unknown-case"


# --------------------------------------------------------------------------- #
# safe expression evaluator (no arbitrary Python)
# --------------------------------------------------------------------------- #
class SafeExpr:
    """Evaluate arithmetic expressions from a restricted AST.

    Supports numbers, variable names, + - * / // %, unary +/-, parentheses and
    calls to the whitelisted FUNCS. No attribute access, subscripts, lambdas or
    arbitrary function calls.
    """

    def __init__(self, expr: str) -> None:
        self.expr = str(expr)
        self.node = ast.parse(self.expr, mode="eval").body

    def eval(self, env: Dict[str, Any]) -> Decimal:
        return self._eval(self.node, env)

    def _eval(self, node: ast.AST, env: Dict[str, Any]) -> Decimal:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool):
                return Decimal(1 if node.value else 0)
            d = to_decimal(node.value)
            if d is None:
                raise ValueError("unsupported constant")
            return d
        if isinstance(node, ast.Name):
            if node.id not in env:
                raise KeyError(node.id)
            d = to_decimal(env[node.id])
            if d is None:
                raise ValueError("non-numeric variable: %s" % node.id)
            return d
        if isinstance(node, ast.UnaryOp):
            v = self._eval(node.operand, env)
            if isinstance(node.op, ast.UAdd):
                return v
            if isinstance(node.op, ast.USub):
                return -v
            raise ValueError("unsupported unary op")
        if isinstance(node, ast.BinOp):
            left = self._eval(node.left, env)
            right = self._eval(node.right, env)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                if right == 0:
                    raise ZeroDivisionError
                return left / right
            if isinstance(node.op, ast.FloorDiv):
                if right == 0:
                    raise ZeroDivisionError
                return Decimal(int(left // right))
            if isinstance(node.op, ast.Mod):
                if right == 0:
                    raise ZeroDivisionError
                return left % right
            if isinstance(node.op, ast.Pow):
                return left ** int(right) if right == int(right) else left ** float(right)
            raise ValueError("unsupported binary op")
        if isinstance(node, ast.Call):
            if not isinstance(node.func, ast.Name) or node.func.id not in FUNCS:
                raise ValueError("unsupported function")
            args = [self._eval(a, env) for a in node.args]
            if node.keywords:
                raise ValueError("keyword args not allowed")
            return Decimal(str(FUNCS[node.func.id](*args)))
        raise ValueError("unsupported expression node: %s" % type(node).__name__)


def safe_eval(expr: Any, env: Dict[str, Any]) -> Optional[Decimal]:
    try:
        return SafeExpr(str(expr)).eval(env)
    except Exception:
        return None


# --------------------------------------------------------------------------- #
# case normalisation
# --------------------------------------------------------------------------- #
def normalize_domains(raw: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    """Unify parameter_domains / domains / parameter_space into one mapping.

    Each domain: {unit, allowed: [...], min, max, step, source}
    """
    out: Dict[str, Dict[str, Any]] = {}
    sources = [
        ("parameter_domains", raw.get("parameter_domains")),
        ("domains", raw.get("domains")),
        ("parameter_space", raw.get("parameter_space")),
        ("params", raw.get("params")),
    ]
    for src_name, block in sources:
        for name, spec in as_dict(block).items():
            if isinstance(spec, dict):
                d = dict(spec)
            elif isinstance(spec, list):
                d = {"allowed": list(spec)}
            else:
                d = {"value": spec}
            d.setdefault("source", src_name)
            if name in out:
                merged = dict(out[name])
                merged.update({k: v for k, v in d.items() if v is not None})
                out[name] = merged
            else:
                out[name] = d
    return out


def normalize_resources(raw: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    out: Dict[str, Dict[str, Any]] = {}
    resources = first_present(raw, ["resources", "equipment", "instruments"], {}) or {}
    for rid, spec in as_dict(resources).items():
        if isinstance(spec, dict):
            d = dict(spec)
        else:
            d = {"cost": spec}
        d.setdefault("id", rid)
        out[rid] = d
    return out


def normalize_constraints(raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for c in as_list(first_present(raw, ["constraints_list", "constraints", "hard_constraints"], [])):
        if isinstance(c, dict):
            lhs = first_present(c, ["lhs", "name", "field", "variable"])
            op = first_present(c, ["op", "operator"], "<=")
            rhs = first_present(c, ["rhs", "value", "limit", "bound"])
            if lhs is not None and rhs is not None:
                rows.append({"lhs": str(lhs), "op": str(op), "rhs": rhs,
                             "note": c.get("note", "")})
        elif isinstance(c, str):
            for op in ["<=", ">=", "==", "!=", "<", ">"]:
                if op in c:
                    lhs, rhs = c.split(op, 1)
                    rows.append({"lhs": lhs.strip(), "op": op, "rhs": rhs.strip(), "note": ""})
                    break
    # top-level scalar constraints (max_cost, max_time_h, budget, deadline_h ...)
    for key, op in [("max_cost", "<="), ("budget", "<="), ("max_time_h", "<="),
                    ("deadline_h", "<="), ("max_duration", "<=")]:
        if key in raw and raw[key] is not None:
            lhs = "cost" if "cost" in key else "duration"
            rows.append({"lhs": lhs, "op": op, "rhs": raw[key], "note": "top-level " + key})
    return rows


def normalize_objectives(raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Return ordered list of {name, direction} where direction is min|max."""
    objs: List[Dict[str, Any]] = []
    directions = as_dict(raw.get("objective_directions", {}))
    for o in as_list(first_present(raw, ["objectives", "objective", "targets"], [])):
        if isinstance(o, dict):
            name = first_present(o, ["name", "field", "metric"])
            direction = first_present(o, ["direction", "goal"], "min")
        else:
            name, direction = str(o), directions.get(str(o), "min")
        if name:
            objs.append({"name": str(name), "direction": "max" if str(direction).lower() in
                         ("max", "maximize", "higher", "larger") else "min"})
    if not objs:
        objs = [{"name": "cost", "direction": "min"},
                {"name": "duration", "direction": "min"}]
    return objs


def normalize_candidates(raw: Dict[str, Any]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for c in as_list(first_present(raw, ["candidate_plans", "plans", "versions", "candidates"], [])):
        d = as_dict(c) if isinstance(c, dict) else {"id": str(c)}
        d.setdefault("id", "candidate-%d" % (len(out) + 1))
        out.append(d)
    for b in as_list(first_present(raw, ["baseline", "original_plans", "baseline_plans"], [])):
        d = as_dict(b) if isinstance(b, dict) else {"id": str(b)}
        d.setdefault("id", "baseline-%d" % (len(out) + 1))
        d.setdefault("is_baseline", True)
        out.append(d)
    return out


def normalize_case(raw: Dict[str, Any], path: Path) -> Dict[str, Any]:
    return {
        "case_id": case_id_of(raw, path),
        "goal": first_present(raw, ["goal", "objective", "task", "research_goal"], ""),
        "domains": normalize_domains(raw),
        "resources": normalize_resources(raw),
        "constraints": normalize_constraints(raw),
        "objectives": normalize_objectives(raw),
        "constants": as_dict(raw.get("constants", {})),
        "derived": as_list(raw.get("derived", [])),
        "candidates": normalize_candidates(raw),
        "required_controls": as_list(raw.get("required_controls", [])),
        "output_contract": as_dict(raw.get("output_contract", {})),
        "raw": raw,
    }


# --------------------------------------------------------------------------- #
# domain grid + enumeration
# --------------------------------------------------------------------------- #
def domain_values(spec: Dict[str, Any]) -> List[Any]:
    """Finite candidate values for one parameter, honouring allowed/min/max/step."""
    if "allowed" in spec and spec["allowed"] is not None:
        vals = as_list(spec["allowed"])
        if vals:
            return vals
    lo, hi = spec.get("min"), spec.get("max")
    if lo is not None and hi is not None:
        a, b = number(lo), number(hi)
        step = spec.get("step")
        if step is not None and number(step) > 0:
            s = number(step)
            vals, cur = [], a
            while cur <= b + 1e-9 and len(vals) < 64:
                vals.append(round(cur, 6))
                cur += s
            return vals or [a, b]
        # bounded grid of at most 5 points
        n = 4
        return [round(a + (b - a) * i / n, 6) for i in range(n + 1)]
    if "value" in spec:
        return [spec["value"]]
    return []


def build_grid(domains: Dict[str, Dict[str, Any]]) -> Tuple[List[str], List[Dict[str, Any]]]:
    names, axes = [], []
    for name, spec in domains.items():
        vals = domain_values(spec)
        if vals:
            names.append(name)
            axes.append(vals)
    return names, axes


def evaluate_point(names: Sequence[str], values: Sequence[Any], case: Dict[str, Any]
                   ) -> Tuple[Dict[str, Any], List[str]]:
    """Evaluate one parameter point: derived metrics + constraint satisfaction."""
    env: Dict[str, Any] = dict(case["constants"])
    env.update({n: v for n, v in zip(names, values)})
    errors: List[str] = []
    metrics: Dict[str, Any] = {}
    # derived expressions may depend on earlier ones -> evaluate repeatedly
    pending = {str(first_present(d, ["name", "field"], "")): first_present(d, ["expr", "formula", "value"])
               for d in case["derived"] if isinstance(d, dict)}
    for _ in range(len(pending) + 1):
        progress = False
        for name, expr in list(pending.items()):
            if name in metrics or expr is None:
                continue
            val = safe_eval(expr, env)
            if val is not None:
                metrics[name] = float(val)
                env[name] = float(val)
                pending.pop(name, None)
                progress = True
        if not progress:
            break
    for name, expr in pending.items():
        errors.append("derived_evaluation_failed:" + name)

    constraint_results = []
    for c in case["constraints"]:
        lhs_val = safe_eval(c["lhs"], env)
        rhs_val = safe_eval(c["rhs"], env)
        if lhs_val is None or rhs_val is None:
            # allow non-expression string literals
            lhs_val = safe_eval(c["lhs"], env)
            rhs_val = to_decimal(c["rhs"])
        ok = False
        if lhs_val is not None and rhs_val is not None:
            try:
                ok = bool(OPS.get(c["op"], lambda a, b: False)(lhs_val, rhs_val))
            except Exception:
                ok = False
        constraint_results.append({
            "lhs": c["lhs"], "op": c["op"], "rhs": c["rhs"],
            "lhs_value": float(lhs_val) if lhs_val is not None else None,
            "rhs_value": float(rhs_val) if rhs_val is not None else None,
            "satisfied": ok,
            "note": c.get("note", ""),
        })
    feasible = all(r["satisfied"] for r in constraint_results) and not errors
    return {
        "parameters": {n: v for n, v in zip(names, values)},
        "metrics": metrics,
        "constraints": constraint_results,
        "feasible": feasible,
        "errors": errors,
    }, errors


def objective_vector(evaluated: Dict[str, Any], objectives: List[Dict[str, Any]]
                     ) -> List[float]:
    env = dict(evaluated["metrics"])
    env.update(evaluated["parameters"])
    vec = []
    for o in objectives:
        v = safe_eval(o["name"], env)
        val = float(v) if v is not None else math.inf
        vec.append(val if o["direction"] == "min" else -val)
    return vec


def dominates(a: List[float], b: List[float], tol: float = 1e-9) -> bool:
    no_worse = all(x <= y + tol for x, y in zip(a, b))
    strictly = any(x < y - tol for x, y in zip(a, b))
    return no_worse and strictly


def changes_from(point: Dict[str, Any], baseline: Dict[str, Any]) -> int:
    bp = as_dict(first_present(baseline, ["parameters", "params", "settings"], {}))
    keys = set(point) | set(bp)
    return sum(1 for k in keys if k not in bp or k not in point or not same_number(point[k], bp[k]))


# --------------------------------------------------------------------------- #
# resource / cost / schedule derivations
# --------------------------------------------------------------------------- #
def derive_cost_duration(plan: Dict[str, Any], case: Dict[str, Any]) -> Dict[str, Any]:
    total_cost = Decimal(0)
    total_h = Decimal(0)
    for step in as_list(plan.get("steps", [])):
        c = to_decimal(first_present(as_dict(step), ["cost", "unit_cost", "cost_cny"], 0))
        d = to_decimal(first_present(as_dict(step), ["duration_h", "hours", "duration"], 0))
        total_cost += c if c is not None else Decimal(0)
        total_h += d if d is not None else Decimal(0)
    return {"total_cost": float(total_cost), "total_duration_h": float(total_h)}


def booking_rows(case: Dict[str, Any]) -> List[Dict[str, Any]]:
    rows = []
    for rid, res in case["resources"].items():
        b = first_present(res, ["booking", "booking_windows", "availability"], {})
        for w in (as_list(b) if isinstance(b, list) else [b]):
            w = as_dict(w)
            if w:
                rows.append({"resource_id": rid,
                             "start_h": w.get("start_h", w.get("start")),
                             "end_h": w.get("end_h", w.get("end")),
                             "capacity": w.get("capacity", 1)})
    return rows


# --------------------------------------------------------------------------- #
# commands
# --------------------------------------------------------------------------- #
def cmd_preflight(args: argparse.Namespace) -> int:
    case_path = Path(args.case)
    work = Path(args.work)
    raw = read_json(case_path, {})
    case = normalize_case(raw, case_path)
    work.mkdir(parents=True, exist_ok=True)
    contract = case["output_contract"]
    fields = as_list(first_present(contract, ["fields", "required_fields", "keys"], []))
    preflight = {
        "case_id": case["case_id"],
        "goal": case["goal"],
        "output_contract_fields": fields,
        "output_contract": contract,
        "parameter_domains": case["domains"],
        "resource_contract": case["resources"],
        "constraints": case["constraints"],
        "objectives": case["objectives"],
        "constants": case["constants"],
        "derived": case["derived"],
        "candidate_plans": case["candidates"],
        "required_controls": case["required_controls"],
        "booking_windows": booking_rows(case),
        "warnings": [],
    }
    if not case["domains"]:
        preflight["warnings"].append("no finite parameter domains found")
    if not case["resources"]:
        preflight["warnings"].append("no resource/price contract found")
    write_json(work / "preflight.json", preflight)
    print(json.dumps({"status": "ok", "case_id": case["case_id"],
                      "domains": len(case["domains"]),
                      "contract_fields": fields}, ensure_ascii=False))
    return 0


def cmd_optimize(args: argparse.Namespace) -> int:
    case_path = Path(args.case)
    work = Path(args.work)
    raw = read_json(case_path, {})
    case = normalize_case(raw, case_path)
    work.mkdir(parents=True, exist_ok=True)

    names, axes = build_grid(case["domains"])
    total = 1
    for ax in axes:
        total *= len(ax)
    strategy = args.strategy or ("exhaustive" if total <= MAX_ENUMERATION else "staged")
    records: List[Dict[str, Any]] = []
    truncated = False
    if strategy == "exhaustive":
        if total > MAX_ENUMERATION:
            truncated = True
        combos = itertools.islice(itertools.product(*axes), MAX_ENUMERATION) if axes else []
        for combo in combos:
            ev, _ = evaluate_point(names, combo, case)
            ev["objective_vector"] = objective_vector(ev, case["objectives"])
            records.append(ev)
    else:  # staged: coarse sample then refine around best feasible region
        sample = list(itertools.islice(itertools.product(*axes), MAX_ENUMERATION // 20)) if axes else []
        for combo in sample:
            ev, _ = evaluate_point(names, combo, case)
            ev["objective_vector"] = objective_vector(ev, case["objectives"])
            records.append(ev)
        feasible = [r for r in records if r["feasible"]]
        if feasible:
            best = min(feasible, key=lambda r: r["objective_vector"])
            for idx, name in enumerate(names):
                axis = axes[idx]
                centre = best["parameters"][name]
                ordered = sorted(axis, key=lambda v: abs(number(v) - number(centre)))
                for v in ordered[: max(2, len(axis) // 2)]:
                    combo = list(best["parameters"][n] for n in names)
                    combo[idx] = v
                    ev, _ = evaluate_point(names, combo, case)
                    ev["objective_vector"] = objective_vector(ev, case["objectives"])
                    records.append(ev)
    # deduplicate by parameter point
    seen, uniq = set(), []
    for r in records:
        key = json.dumps(r["parameters"], sort_keys=True, default=str)
        if key not in seen:
            seen.add(key)
            uniq.append(r)
    records = uniq

    feasible = [r for r in records if r["feasible"]]
    best_by_objective = min(feasible, key=lambda r: r["objective_vector"]) if feasible else None
    baselines = [c for c in case["candidates"] if c.get("is_baseline")] or case["candidates"]
    # With no declared baseline there is nothing to measure "minimal change" from;
    # degrade gracefully instead of calling min() on an empty generator.
    if feasible and baselines:
        best_minimal = min(
            (min(feasible, key=lambda r: (changes_from(r["parameters"], b), r["objective_vector"]))
             for b in baselines),
            key=lambda r: r["objective_vector"])
    else:
        best_minimal = None

    # Pareto frontier over feasible objective vectors
    frontier = []
    for r in feasible:
        if not any(dominates(o["objective_vector"], r["objective_vector"]) for o in feasible if o is not r):
            frontier.append(r)

    # conflicts: infeasible points with per-constraint failure frequency
    failures: Dict[str, int] = {}
    for r in records:
        for c in r["constraints"]:
            if not c["satisfied"]:
                key = "%s %s %s" % (c["lhs"], c["op"], c["rhs"])
                failures[key] = failures.get(key, 0) + 1
    conflicts = [{"constraint": k, "violations": v} for k, v in
                 sorted(failures.items(), key=lambda kv: -kv[1])]

    # candidate comparison using the same evaluator
    comparison = []
    for cand in case["candidates"]:
        params = as_dict(first_present(cand, ["parameters", "params", "settings"], {}))
        chosen_names = [n for n in names if n in params]
        combo = [params[n] for n in chosen_names]
        ev, _ = evaluate_point(chosen_names, combo, case)
        ev["objective_vector"] = objective_vector(ev, case["objectives"])
        comparison.append({
            "id": cand.get("id", "unknown"),
            "is_baseline": bool(cand.get("is_baseline")),
            "feasible": ev["feasible"],
            "parameters": params,
            "metrics": ev["metrics"],
            "objective_vector": ev["objective_vector"],
            "failed_constraints": [c for c in ev["constraints"] if not c["satisfied"]],
        })

    selected = best_by_objective or best_minimal
    result = {
        "status": "complete" if selected else "blocked",
        "strategy": strategy,
        "search": {
            "strategy": strategy,
            "grid_size": total,
            "evaluated_points": len(records),
            "feasible_points": len(feasible),
            "truncated": truncated,
            "stop_criterion": ("all finite-domain points evaluated" if strategy == "exhaustive" and not truncated
                               else "enumeration cap reached" if truncated else "no improvement after staged refinement"),
            "initial_points": [r["parameters"] for r in records[:3]],
            "rounds": [{"round": 1, "strategy": strategy, "evaluated": len(records),
                        "feasible": len(feasible)}],
        },
        "feasible_domain": {
            "parameters": names,
            "axes": {n: domain_values(case["domains"][n]) for n in names},
            "size": total,
        },
        "candidate_points": records,
        "feasible_points": feasible,
        "best_by_objective": best_by_objective,
        "best_minimal_change": best_minimal,
        "selected_point": selected,
        "objectives": case["objectives"],
        "constraint_summary": conflicts,
        "pareto_frontier": frontier,
        "candidate_comparison": comparison,
        "conflicts": conflicts,
        "uncertainty": [],
    }
    if not feasible:
        result["uncertainty"].append("no feasible point in the provided finite domains")
    write_json(work / "optimization.json", result)
    write_json(work / "search_log.json", result["search"])
    print(json.dumps({"status": result["status"], "strategy": strategy,
                      "evaluated": len(records), "feasible": len(feasible),
                      "selected": selected["parameters"] if selected else None},
                     ensure_ascii=False))
    return 0 if selected else 2


def cmd_audit(args: argparse.Namespace) -> int:
    case_path = Path(args.case)
    work = Path(args.work)
    raw = read_json(case_path, {})
    case = normalize_case(raw, case_path)
    opt = read_json(work / "optimization.json", {})
    plan = read_json(work / "plan.json", {}) or {}
    issues, warnings, checks = [], [], []

    def chk(cond: bool, code: str, detail: str) -> None:
        checks.append(code)
        if not cond:
            issues.append({"check": code, "detail": detail})

    chk(bool(plan.get("hypothesis")), "hypothesis", "hypothesis is empty")
    for key in ["variables", "steps", "controls", "parameters", "risks"]:
        chk(bool(as_list(plan.get(key))), key, key + " is empty")
    chk(bool(as_list(plan.get("resources")) or case["resources"]), "resources", "no resources")
    for k in CONFIRMATION_KEYS:
        chk(k in as_dict(plan.get("confirmations", {})), "confirmation:" + k,
            "missing confirmation " + k)
    # controls coverage
    have = {str(first_present(as_dict(c), ["type", "kind"], "")).lower()
            for c in as_list(plan.get("controls"))}
    for req in case["required_controls"]:
        chk(str(req).lower() in have, "control:" + str(req), "missing required control " + str(req))
    # each control must state its purpose (task: "每种写清目的与水平/剂量")
    for c in as_list(plan.get("controls")):
        c = as_dict(c)
        chk(bool(c.get("purpose")), "control:purpose:" + str(first_present(c, ["type", "kind"], "?")),
            "control has no purpose/dose")
    # parameters in domain + arithmetic
    durs = derive_cost_duration(plan, case)
    for key, limit in [("total_cost", "max_cost"), ("total_duration_h", "max_time_h")]:
        lim = first_present(case["raw"], [limit, "budget" if limit == "total_cost" else "deadline_h"])
        if lim is not None:
            chk(durs[key] <= number(lim) + 1e-6, "limit:" + key,
                "%s=%.3f exceeds limit %s" % (key, durs[key], lim))
    for p in as_list(plan.get("parameters")):
        p = as_dict(p)
        name = first_present(p, ["name", "parameter"])
        val = first_present(p, ["value", "chosen", "setting"])
        dom = case["domains"].get(str(name), {})
        if dom:
            allowed = as_list(dom.get("allowed", []))
            lo, hi = dom.get("min"), dom.get("max")
            ok = True
            if allowed:
                ok = any(same_number(val, a) for a in allowed)
            elif lo is not None and hi is not None:
                ok = number(lo) - 1e-9 <= number(val) <= number(hi) + 1e-9
            chk(ok, "domain:" + str(name), "value %s outside domain of %s" % (val, name))
    # evidence
    ev = as_list(plan.get("evidence")) or as_list(plan.get("sources"))
    if not ev:
        warnings.append({"check": "evidence", "detail": "no evidence entries"})
    for e in ev:
        e = as_dict(e)
        for f in ["source", "locator", "claim"]:
            if not e.get(f):
                warnings.append({"check": "evidence:" + f, "detail": "missing " + f})
    audit = {
        "issues": issues, "warnings": warnings, "checks": checks,
        "valid": len(issues) == 0,
        "arithmetic": durs,
        "selected_feasible": bool((opt.get("selected_point") or {}).get("parameters")),
        "optimizer_status": opt.get("status", "unknown"),
    }
    write_json(work / "audit.json", audit)
    print(json.dumps({"valid": audit["valid"], "issues": len(issues),
                      "warnings": len(warnings)}, ensure_ascii=False))
    return 0 if audit["valid"] else 2


def cmd_finalize(args: argparse.Namespace) -> int:
    case_path = Path(args.case)
    work, output = Path(args.work), Path(args.output)
    raw = read_json(case_path, {})
    case = normalize_case(raw, case_path)
    opt = read_json(work / "optimization.json", {})
    audit = read_json(work / "audit.json", {})
    plan = read_json(work / "plan.json", {}) or {}
    output.mkdir(parents=True, exist_ok=True)

    contract = case["output_contract"]
    fields = as_list(first_present(contract, ["fields", "required_fields", "keys"], []))
    selected = opt.get("selected_point") or {}
    status = "complete" if (opt.get("status") == "complete" and audit.get("valid")
                            and selected.get("parameters")) else "partial"
    if opt.get("status") == "blocked":
        status = "blocked"

    base = {
        "case_id": case["case_id"],
        "status": status,
        "valid": audit.get("valid", False),
        "goal": case["goal"],
        "experiment_plan": plan,
        "plan": plan,
        "selected_plan": selected.get("parameters"),
        "selected_point": selected,
        "optimization": opt,
        "search": opt.get("search", {}),
        "feasible_domain": opt.get("feasible_domain", {}),
        "pareto_frontier": opt.get("pareto_frontier", []),
        "candidate_comparison": opt.get("candidate_comparison", []),
        "conflicts": opt.get("conflicts", []),
        "validation": audit,
        "audit": audit,
        "evidence": as_list(plan.get("evidence")) or as_list(plan.get("sources")),
        "sources": as_list(plan.get("sources")),
        "uncertainty": opt.get("uncertainty", []) + as_list(plan.get("assumptions")),
        "changes": as_list(plan.get("changes")),
        "routing": {
            "uncertainty": opt.get("uncertainty", []),
            "conflicts": opt.get("conflicts", []),
            "needs_confirmation": {k: as_dict(plan.get("confirmations", {})).get(k)
                                   for k in CONFIRMATION_KEYS},
        },
        "quality_gates": plan.get("quality_gates", {}),
        "judgment_criteria": plan.get("judgment_criteria", {}),
        "hard_threshold_report": audit.get("arithmetic", {}),
        "total_cost": audit.get("arithmetic", {}).get("total_cost"),
        "total_duration_h": audit.get("arithmetic", {}).get("total_duration_h"),
        "counts": {
            "issues": len(audit.get("issues", [])),
            "warnings": len(audit.get("warnings", [])),
            "checks": len(audit.get("checks", [])),
            "evaluated_points": opt.get("search", {}).get("evaluated_points", 0),
            "feasible_points": opt.get("search", {}).get("feasible_points", 0),
        },
    }
    # preserve every original output_contract field (never delete/rename)
    for f in fields:
        if f not in base:
            base[f] = None
    base["output_contract"] = contract

    write_json(output / "result.json", base)
    # human-readable companion artifacts
    write_json(output / "validation.json", audit)
    write_json(output / "audit.json", audit)
    write_json(output / "optimization.json", opt)
    write_json(output / "plan.json", plan)
    write_json(output / "feasible_domain.json", opt.get("feasible_domain", {}))
    write_json(output / "pareto_frontier.json", opt.get("pareto_frontier", []))
    write_json(output / "candidate_comparison.json", opt.get("candidate_comparison", []))
    with open(output / "comparison.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["id", "is_baseline", "feasible", "objective_vector", "parameters"])
        for c in opt.get("candidate_comparison", []):
            w.writerow([c.get("id"), c.get("is_baseline"), c.get("feasible"),
                        json.dumps(c.get("objective_vector"), default=str),
                        json.dumps(c.get("parameters"), default=str)])
    ok = all(f in base for f in fields) and bool(base.get("case_id"))
    write_json(output / "output-check.json", {"ok": ok, "missing": [f for f in fields if f not in base],
                                               "status": status, "contract_fields": fields})
    print(json.dumps({"status": status, "ok": ok, "result": str(output / "result.json")},
                     ensure_ascii=False))
    return 0 if ok else 2


def cmd_run(args: argparse.Namespace) -> int:
    a = argparse.Namespace(case=args.case, work=args.work, strategy=args.strategy)
    rc = cmd_preflight(a)
    if rc not in (0, 2):
        return rc
    rc = cmd_optimize(a)
    # build a minimal plan if none exists yet (agent may enrich it later)
    work = Path(args.work)
    if not (work / "plan.json").exists():
        # Deterministic bootstrap from the REAL case contract only. This is a
        # scaffold for the agent to ground in real material, never a finished
        # scientific plan: every judgment field stays explicitly unconfirmed.
        # Never fabricate a measurement method, evidence quote or hypothesis.
        raw = read_json(Path(args.case), {})
        case = normalize_case(raw, Path(args.case))
        opt = read_json(work / "optimization.json", {})
        sel = opt.get("selected_point") or {}
        plan = {
            "case_id": case["case_id"],
            "_bootstrap_scaffold": True,
            "_note": "Derived from case.json contract only. The agent MUST ground each "
                     "field in real /input material before delivery; unconfirmed fields "
                     "are placeholders, not facts.",
            "hypothesis": None,  # agent must write a testable hypothesis from real goal
            "variables": [{"name": n, "kind": "independent", "operational_definition": None,
                           "unit": as_dict(case["domains"].get(n)).get("unit", ""),
                           "measurement": None,
                           "range": str(domain_values(case["domains"].get(n, {}))),
                           "source": as_dict(case["domains"].get(n)).get("source", ""),
                           "status": "needs_confirmation"}
                          for n in sel.get("parameters", {})],
            "parameters": [{"name": n, "value": v,
                            "unit": as_dict(case["domains"].get(n)).get("unit", ""),
                            "source": "finite domain from case.json",
                            "status": "derived_from_contract"} for n, v in sel.get("parameters", {}).items()],
            "steps": [{"name": rid, "equipment_id": rid,
                       "cost": number(res.get("cost")), "duration_h": number(res.get("duration_h")),
                       "source_refs": [], "status": "derived_from_contract"}
                      for rid, res in case["resources"].items()],
            "controls": [{"type": c, "purpose": None, "status": "needs_confirmation"}
                         for c in case["required_controls"]],
            "resources": case["resources"],
            "risks": [{"failure_mode": "no feasible solution", "criterion": "optimizer status=blocked",
                       "action": "escalate", "stop_loss": "halt", "alternative": "revise constraints",
                       "status": "derived_from_contract"}],
            "confirmations": {k: {"status": "needs_confirmation"} for k in CONFIRMATION_KEYS},
            "evidence": [],
            "sources": [{"id": "C1", "source": "case.json",
                         "locator": "parameter_domains/resource_contract",
                         "claim": "finite domains and resource prices are organizer scenario inputs",
                         "status": "derived"}],
            "assumptions": [], "changes": [],
        }
        write_json(work / "plan.json", plan)
    cmd_audit(args)
    return cmd_finalize(args)


def contract_fields(contract: Any) -> List[str]:
    """Extract the declared output field names from an output_contract of any shape.

    Accepts: {"fields":[...]}, {"required_fields":[...]}, {"keys":[...]},
    a bare list of names, or {"schema":{"properties":{...}}}. Never invents names.
    """
    if isinstance(contract, list):
        return [str(x) for x in contract if isinstance(x, (str, int, float))]
    if not isinstance(contract, dict):
        return []
    for key in ("fields", "required_fields", "keys", "output_fields"):
        if key in contract:
            return [str(x) for x in as_list(contract[key])
                    if isinstance(x, (str, int, float))]
    schema = contract.get("schema")
    if isinstance(schema, dict):
        props = schema.get("properties", schema)
        if isinstance(props, dict):
            return list(props.keys())
    required = contract.get("required")
    if required is not None:
        return [str(x) for x in as_list(required)]
    return []


def cmd_inspect(args: argparse.Namespace) -> int:
    """Report the REAL structure of case.json so the agent never guesses fields."""
    case_path = Path(args.case)
    raw = read_json(case_path, {})
    if not isinstance(raw, dict):
        print(json.dumps({"status": "error", "error": "case.json is not an object"},
                         ensure_ascii=False), file=sys.stderr)
        return 1

    def shape(value: Any) -> str:
        if isinstance(value, dict):
            return "object{%d}" % len(value)
        if isinstance(value, list):
            return "array[%d]" % len(value)
        return type(value).__name__

    top = {k: shape(v) for k, v in raw.items()}
    contract = raw.get("output_contract")
    fields = contract_fields(contract)
    case = normalize_case(raw, case_path)
    report = {
        "status": "ok",
        "case_id": case["case_id"],
        "top_level_fields": top,
        "output_contract_raw": contract,
        "output_contract_fields": fields,
        "detected": {
            "parameter_domains": list(case["domains"].keys()),
            "resources": list(case["resources"].keys()),
            "constraints": len(case["constraints"]),
            "objectives": case["objectives"],
            "candidate_plans": [as_dict(c).get("id") for c in case["candidates"]],
            "required_controls": case["required_controls"],
            "derived_metrics": [as_dict(d).get("name") for d in case["derived"]],
        },
        "note": "Fields above are read from the real case.json. Do not assume any "
                "field that is absent; supply it from the real material or mark it missing.",
    }
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    """Check result.json preserves the contract fields + three content blocks.

    This only checks presence/honesty. It never fills or fabricates a value.
    """
    raw = read_json(Path(args.case), {})
    result = read_json(Path(args.result), None)
    if not isinstance(result, dict):
        print(json.dumps({"ok": False, "error": "result.json missing or not an object"},
                         ensure_ascii=False))
        return 2
    fields = contract_fields(raw.get("output_contract") if isinstance(raw, dict) else None)
    missing_fields = [f for f in fields if f not in result]
    null_fields = [f for f in fields if f in result and result[f] is None]
    checks = {
        "case_id_present": bool(result.get("case_id")),
        "contract_fields_present": not missing_fields,
        "contract_fields_filled": not null_fields,
        "status_honest": result.get("status") in ("complete", "partial", "blocked"),
        "has_sources": bool(result.get("sources") or result.get("evidence")),
        "has_uncertainty": "uncertainty" in result,
        "has_changes": "changes" in result,
    }

    def has_plan(obj: Any) -> bool:
        if not isinstance(obj, dict):
            return False
        return any(k in obj for k in ("experiment_plan", "plan", "hypothesis", "variables", "steps"))

    # three blocks: experiment plan / evidence & risk / confirmations
    plan_obj = result.get("experiment_plan") or result.get("plan") or result
    checks["block_experiment_plan"] = has_plan(plan_obj)
    checks["block_evidence_risk"] = bool(result.get("evidence") or result.get("sources")) and (
        bool(result.get("risks")) or has_plan(plan_obj))
    confirm = result.get("confirmations")
    if confirm is None and isinstance(plan_obj, dict):
        confirm = plan_obj.get("confirmations")
    checks["block_confirmations"] = bool(confirm)
    ok = all(checks.values()) and not missing_fields

    # Advisory rubric coverage — does NOT affect ok (field names vary by real case).
    # These are the exact items the task statement says the deliverable must contain.
    blob = json.dumps(result, ensure_ascii=False)
    rubric_terms = {
        "对照组_controls": ["controls", "对照"],
        "判读标准_judgment_criteria": ["judgment_criteria", "判读标准"],
        "验证方式_verification": ["verification_method", "verification", "验证方式", "验证"],
        "可行区间_allowed_interval": ["allowed_interval", "allowed", "可行区间", "范围", "range"],
        "搜索停止判据_stop_criterion": ["stop_criterion", "stop_criterion", "停止判据", "收敛"],
        "取舍理由_tradeoff": ["tradeoff_reasons", "取舍", "权衡"],
        "响应指标口径_metric": ["response_metric", "响应指标", "口径"],
        "成本口径_cost": ["cost", "成本", "预算"],
        "来源定位_sources": ["locator", "source", "来源", "定位"],
    }
    rubric_hints = {name: any(t in blob for t in terms)
                    for name, terms in rubric_terms.items()}

    out = {
        "ok": ok,
        "checks": checks,
        "rubric_hints_advisory": rubric_hints,
        "contract_fields": fields,
        "missing_contract_fields": missing_fields,
        "null_contract_fields": null_fields,
        "note": "null contract fields are unfilled placeholders. The agent MUST fill each from "
                "the real case/material, or explain why it cannot in uncertainty/changes. "
                "This tool never fabricates values. rubric_hints_advisory lists task-required "
                "content items found in result.json; missing ones are the agent's responsibility "
                "and do not fail this check because real field names differ by case.",
    }
    print(json.dumps(out, ensure_ascii=False, indent=2))
    return 0 if ok else 2


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Bounded parameter optimization engine v" + VERSION)
    sub = p.add_subparsers(dest="command", required=True)
    si = sub.add_parser("inspect")
    si.add_argument("--case", required=True)
    si.set_defaults(func=cmd_inspect)
    sv = sub.add_parser("verify")
    sv.add_argument("--case", required=True)
    sv.add_argument("--result", required=True)
    sv.set_defaults(func=cmd_verify)
    sp = sub.add_parser("preflight")
    sp.add_argument("--case", required=True)
    sp.add_argument("--work", required=True)
    sp.set_defaults(func=cmd_preflight)
    so = sub.add_parser("optimize")
    so.add_argument("--case", required=True)
    so.add_argument("--work", required=True)
    so.add_argument("--strategy", choices=["exhaustive", "staged"], default=None)
    so.set_defaults(func=cmd_optimize)
    sa = sub.add_parser("audit")
    sa.add_argument("--case", required=True)
    sa.add_argument("--work", required=True)
    sa.set_defaults(func=cmd_audit)
    sf = sub.add_parser("finalize")
    sf.add_argument("--case", required=True)
    sf.add_argument("--work", required=True)
    sf.add_argument("--output", required=True)
    sf.set_defaults(func=cmd_finalize)
    sr = sub.add_parser("run")
    sr.add_argument("--case", required=True)
    sr.add_argument("--work", required=True)
    sr.add_argument("--output", required=True)
    sr.add_argument("--strategy", choices=["exhaustive", "staged"], default=None)
    sr.set_defaults(func=cmd_run)
    return p


def main() -> int:
    args = build_parser().parse_args()
    try:
        return args.func(args)
    except Exception as exc:  # never crash without an honest record
        print(json.dumps({"status": "error", "error": str(exc)}, ensure_ascii=False), file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
