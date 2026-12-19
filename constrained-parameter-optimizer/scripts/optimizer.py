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
import hashlib
import itertools
import json
import math
import re
import sys
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

VERSION = "1.1.0"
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


def nonempty(value: Any) -> bool:
    """A rubric item counts as present only when it actually carries content.

    An empty dict/list/string (e.g. judgment_criteria={}) is NOT a hit. This
    removes the old substring-match false positive on the JSON key itself.
    """
    if value is None:
        return False
    if isinstance(value, (dict, list, tuple, set, str)):
        return bool(value)
    return True


def first_nonempty(obj: Any, keys: Iterable[str]) -> Any:
    """First key whose value carries content (not merely present)."""
    if not isinstance(obj, dict):
        return None
    for key in keys:
        if key in obj and nonempty(obj[key]):
            return obj[key]
    return None


def field_explained(field: Any, explanation_blob: str) -> bool:
    """True when a null contract field is named (or token-named) in the
    agent-written uncertainty/changes text.

    This is the mechanical half of the "null + honest explanation" rule. The
    semantic half (does the explanation really address the field) stays with
    the agent/QA; this helper only avoids punishing an explicit placeholder.
    """
    if not explanation_blob:
        return False
    low = explanation_blob.lower()
    name = str(field).lower()
    if name and name in low:
        return True
    tokens = [t.lower() for t in re.split(r"[^A-Za-z0-9\u4e00-\u9fff]+", str(field))
              if len(t) >= 3]
    return any(t in low for t in tokens)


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
    """Recompute cost/duration from steps.

    Supports both flat totals (`cost`, `duration_h`) and per-unit forms
    (`unit_cost * count`, `unit_h * count`). Missing/non-numeric values are
    reported, never silently treated as a confident zero.
    """
    total_cost = Decimal(0)
    total_h = Decimal(0)
    non_numeric: List[Dict[str, Any]] = []
    for idx, step in enumerate(as_list(plan.get("steps", []))):
        s = as_dict(step)
        count = to_decimal(first_present(s, ["count", "n", "replicates", "samples"], 1))
        if count is None:
            count = Decimal(1)
        unit_cost = to_decimal(first_present(s, ["unit_cost", "cost_per_unit"], None))
        if unit_cost is not None:
            c = unit_cost * count
        else:
            raw_cost = first_present(s, ["cost", "cost_cny", "total_cost"], 0)
            c = to_decimal(raw_cost)
            if c is None and raw_cost not in (None, "", 0):
                non_numeric.append({"step": idx, "field": "cost", "value": raw_cost})
            c = c if c is not None else Decimal(0)
        unit_h = to_decimal(first_present(s, ["unit_h", "hours_per_unit", "duration_h_per_unit"], None))
        if unit_h is not None:
            d = unit_h * count
        else:
            raw_h = first_present(s, ["duration_h", "hours", "duration", "total_duration_h"], 0)
            d = to_decimal(raw_h)
            if d is None and raw_h not in (None, "", 0):
                non_numeric.append({"step": idx, "field": "duration_h", "value": raw_h})
            d = d if d is not None else Decimal(0)
        total_cost += c
        total_h += d
    return {"total_cost": float(total_cost), "total_duration_h": float(total_h),
            "non_numeric": non_numeric}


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


def booking_issues(case: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Deterministic booking sanity: invalid window, overlap, over-capacity.

    Booking windows are organizer scenario inputs, never real vendor quotes.
    """
    issues: List[Dict[str, Any]] = []
    by_resource: Dict[str, List[Dict[str, Any]]] = {}
    for row in booking_rows(case):
        rid = row["resource_id"]
        cap = to_decimal(row.get("capacity"))
        if cap is None or cap < 1:
            issues.append({"check": "booking:capacity",
                           "detail": "%s capacity=%s is not a positive number" % (rid, row.get("capacity"))})
        start, end = to_decimal(row.get("start_h")), to_decimal(row.get("end_h"))
        if start is None or end is None or end <= start:
            issues.append({"check": "booking:window",
                           "detail": "%s has invalid window %s..%s" % (rid, row.get("start_h"), row.get("end_h"))})
            continue
        for prev in by_resource.get(rid, []):
            ps, pe = to_decimal(prev.get("start_h")), to_decimal(prev.get("end_h"))
            if ps is not None and pe is not None and start < pe and ps < end:
                issues.append({"check": "booking:overlap",
                               "detail": "%s windows %s..%s and %s..%s overlap"
                                         % (rid, ps, pe, start, end)})
        by_resource.setdefault(rid, []).append(row)
    return issues


def build_comparison_evidence(opt: Dict[str, Any]) -> Dict[str, Any]:
    """Same-case / same-caliber internal baseline-vs-optimised comparison.

    Uses only the organizer-provided candidate plans and the deterministic
    evaluator output. It is NOT a platform whiteboard and must never be used
    to claim a gain relative to the base Agent.
    """
    rows = [as_dict(r) for r in as_list(opt.get("candidate_comparison"))]
    baseline = next((r for r in rows if r.get("is_baseline")), None)
    selected = as_dict(opt.get("selected_point"))
    sel_params = as_dict(selected.get("parameters"))
    chosen = next((r for r in rows if as_dict(r.get("parameters")) == sel_params and sel_params), None)
    if chosen is None:
        chosen = {"parameters": sel_params, "metrics": as_dict(selected.get("metrics")),
                  "feasible": bool(sel_params),
                  "objective_vector": selected.get("objective_vector")}
    deltas: Dict[str, Any] = {}
    if baseline and sel_params:
        deltas["feasible"] = {"baseline": baseline.get("feasible"),
                              "optimized": chosen.get("feasible")}
        b_metrics, o_metrics = as_dict(baseline.get("metrics")), as_dict(chosen.get("metrics"))
        for metric in sorted(set(b_metrics) | set(o_metrics)):
            bv, ov = to_decimal(b_metrics.get(metric)), to_decimal(o_metrics.get(metric))
            if bv is not None and ov is not None:
                deltas[metric] = {"baseline": float(bv), "optimized": float(ov),
                                  "delta": float(ov - bv)}
        deltas["objective_vector"] = {"baseline": baseline.get("objective_vector"),
                                      "optimized": chosen.get("objective_vector")}
    return {
        "scope": "same case, same measurement caliber; internal comparison only",
        "baseline": baseline,
        "optimized": chosen,
        "deltas": deltas,
        "source_refs": [
            {"artifact": "optimization.json", "locator": "candidate_comparison",
             "claim": "evaluator output for organizer-provided versioned candidate plans"},
            {"artifact": "optimization.json", "locator": "selected_point",
             "claim": "deterministically selected feasible point"},
        ],
        "claim_boundary": "Internal same-caliber comparison. Not a platform whiteboard; "
                          "do NOT claim improvement relative to the base Agent.",
    }


ENGINE_EVIDENCE_FIELDS = {
    "selected_point", "feasible_domain", "pareto_frontier", "candidate_comparison",
    "best_minimal_change", "hard_threshold_report", "validation", "audit", "search",
    "conflicts", "total_cost", "total_duration_h", "counts", "provenance",
    "comparison_evidence", "optimization",
}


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
    fields = contract_fields(contract)
    if not fields:
        preflight = {"status": "error", "case_id": case["case_id"],
                     "error": "output_contract declares no fields; refusing to preflight "
                              "because an empty field list would fake a successful check",
                     "output_contract": contract}
        write_json(work / "preflight.json", preflight)
        print(json.dumps(preflight, ensure_ascii=False), file=sys.stderr)
        return 2
    preflight = {
        "status": "ok",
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
    rounds: List[Dict[str, Any]] = []
    truncated = False

    def log_round(round_no: int, phase: str, axis: Any, start_idx: int) -> None:
        """Record a real evaluation round: how many points, how many feasible,
        and exactly which points were added ("补点"). Counts are logged at
        evaluation time, before final de-duplication."""
        added = records[start_idx:]
        rounds.append({
            "round": round_no,
            "phase": phase,
            "axis": axis,
            "strategy": strategy,
            "evaluated": len(added),
            "cumulative_evaluated": len(records),
            "cumulative_feasible": sum(1 for r in records if r["feasible"]),
            "added_points": [r["parameters"] for r in added],
        })

    if strategy == "exhaustive":
        if total > MAX_ENUMERATION:
            truncated = True
        start = len(records)
        combos = itertools.islice(itertools.product(*axes), MAX_ENUMERATION) if axes else []
        for combo in combos:
            ev, _ = evaluate_point(names, combo, case)
            ev["objective_vector"] = objective_vector(ev, case["objectives"])
            records.append(ev)
        log_round(1, "exhaustive", None, start)
    else:  # staged: coarse sample then refine around best feasible region
        start = len(records)
        sample = list(itertools.islice(itertools.product(*axes), MAX_ENUMERATION // 20)) if axes else []
        for combo in sample:
            ev, _ = evaluate_point(names, combo, case)
            ev["objective_vector"] = objective_vector(ev, case["objectives"])
            records.append(ev)
        log_round(1, "coarse", None, start)
        feasible_now = [r for r in records if r["feasible"]]
        if feasible_now:
            best = min(feasible_now, key=lambda r: r["objective_vector"])
            for idx, name in enumerate(names):
                start = len(records)
                axis = axes[idx]
                centre = best["parameters"][name]
                ordered = sorted(axis, key=lambda v: abs(number(v) - number(centre)))
                for v in ordered[: max(2, len(axis) // 2)]:
                    combo = list(best["parameters"][n] for n in names)
                    combo[idx] = v
                    ev, _ = evaluate_point(names, combo, case)
                    ev["objective_vector"] = objective_vector(ev, case["objectives"])
                    records.append(ev)
                log_round(2 + idx, "refine", name, start)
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
    # Fail-soft: with no baseline candidate, do NOT take min() of an empty
    # generator (that crashed the whole run). best_minimal is simply absent.
    best_minimal = None
    if feasible and baselines:
        best_minimal = min(
            (min(feasible, key=lambda r: (changes_from(r["parameters"], b), r["objective_vector"]))
             for b in baselines),
            key=lambda r: r["objective_vector"],
        )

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
            "rounds": rounds,
            "rounds_note": "Real evaluation rounds (exhaustive: 1 round; staged: coarse "
                           "round 1 + one refine round per axis). Counts logged at "
                           "evaluation time, before final de-duplication. added_points "
                           "are the points supplemented in that round.",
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
    # parameters in domain + arithmetic
    durs = derive_cost_duration(plan, case)
    signed_margins: List[Dict[str, Any]] = []
    for key, limit in [("total_cost", "max_cost"), ("total_duration_h", "max_time_h")]:
        lim = first_present(case["raw"], [limit, "budget" if limit == "total_cost" else "deadline_h"])
        if lim is not None:
            chk(durs[key] <= number(lim) + 1e-6, "limit:" + key,
                "%s=%.3f exceeds limit %s" % (key, durs[key], lim))
            signed_margins.append({
                "metric": key,
                "limit_field": limit,
                "computed": durs[key],
                "limit": number(lim),
                "signed_margin": number(lim) - durs[key],
                "interpretation": "non-negative means within the hard threshold",
            })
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

    # Lightweight semantic-smell checks: WARNING only (semantic judgement is QA's).
    hyp = str(plan.get("hypothesis") or "").strip()
    goal = str(case["goal"] or "").strip()
    if hyp and goal and hyp == goal:
        warnings.append({"check": "hypothesis:restates_goal",
                         "detail": "hypothesis is verbatim the goal; make it falsifiable"})
    for e in ev:
        quote = as_dict(e).get("quote")
        if isinstance(quote, str) and quote.strip().lower() in ("derived", "case contract"):
            warnings.append({"check": "evidence:placeholder_quote",
                             "detail": "evidence quote is a placeholder string, not a real citation"})
    if not as_list(plan.get("risks")):
        warnings.append({"check": "risks:missing",
                         "detail": "no risk entries (also reported as an issue)"})
    for r in as_list(plan.get("risks")):
        if not all(as_dict(r).get(k) for k in
                   ["failure_mode", "criterion", "action", "stop_loss", "alternative"]):
            warnings.append({"check": "risk:detail",
                             "detail": "risk entry lacks one of failure_mode/criterion/action/stop_loss/alternative"})
    for item in durs.get("non_numeric", []):
        warnings.append({"check": "arithmetic:non_numeric",
                         "detail": "step %s field %s is non-numeric: %s"
                                   % (item["step"], item["field"], item["value"])})

    # Booking sanity (organizer scenario inputs): overlap / over-capacity are issues.
    for b in booking_issues(case):
        checks.append(b["check"])
        issues.append(b)

    # Material-sourced constraints are re-checked against the selected point.
    # An out-of-range selection is an issue and therefore blocks `complete`.
    sel_params = as_dict((opt.get("selected_point") or {}).get("parameters"))
    for cm in as_list(plan.get("constraints_material")):
        cm = as_dict(cm)
        name = first_present(cm, ["name", "parameter"])
        if name is None or str(name) not in sel_params:
            continue
        val = number(sel_params[str(name)])
        lo, hi = to_decimal(cm.get("min")), to_decimal(cm.get("max"))
        ok = True
        if lo is not None and Decimal(str(val)) < lo:
            ok = False
        if hi is not None and Decimal(str(val)) > hi:
            ok = False
        chk(ok, "material:" + str(name),
            "selected %s=%s outside material-sourced bounds %s..%s" % (name, val, lo, hi))

    audit = {
        "issues": issues, "warnings": warnings, "checks": checks,
        "valid": len(issues) == 0,
        "arithmetic": durs,
        "signed_margins": signed_margins,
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
    fields = contract_fields(contract)
    if not fields:
        # Never let all([]) masquerade as a successful contract check.
        err = {"case_id": case["case_id"], "status": "error",
               "error": "output_contract declares no fields; refusing to write a result "
                        "that would fake a complete contract check",
               "output_contract": contract}
        write_json(output / "result.json", err)
        write_json(output / "output-check.json",
                   {"ok": False, "status": "error", "contract_fields": [],
                    "error": err["error"]})
        print(json.dumps(err, ensure_ascii=False), file=sys.stderr)
        return 2

    selected = opt.get("selected_point") or {}
    plan_present = bool(plan)  # any plan.json here was written by the Agent, never by the engine
    # `complete` is allowed ONLY when the Agent actually supplied a grounded plan,
    # the optimiser found a point and the audit passed. Otherwise honest partial.
    status = "complete" if (plan_present and opt.get("status") == "complete"
                            and audit.get("valid") and selected.get("parameters")) else "partial"
    if opt.get("status") == "blocked":
        status = "blocked"

    provenance = {
        "case_id": case["case_id"],
        "engine_version": VERSION,
        "case_input_sha256": hashlib.sha256(case_path.read_bytes()).hexdigest(),
        "case_input_file": case_path.name,
        "commands": ["inspect", "preflight", "optimize", "audit", "finalize", "verify"],
        "note": "Artifacts derived by the deterministic engine from the real case input; "
                "agent-supplied grounding is recorded in the plan and sources.",
    }
    field_mapping = {
        "note": "Agent must fill: contract field <- section-6 skeleton content, and "
                "record the mapping in changes[]. Engine-derived fields are pre-mapped.",
        "entries": {f: {"source": "deterministic engine" if f in ENGINE_EVIDENCE_FIELDS
                        else "agent-supplied plan / real material"}
                    for f in fields},
    }
    uncertainty = opt.get("uncertainty", []) + as_list(plan.get("assumptions"))
    if not plan_present:
        uncertainty = uncertainty + [
            "grounding_pending: plan.json was not supplied by the Agent; the engine "
            "will not invent a hypothesis, variables, controls or evidence. "
            "Read the real material and enrich /app/work/plan.json before claiming complete."
        ]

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
        "uncertainty": uncertainty,
        "changes": as_list(plan.get("changes")),
        "routing": {
            "uncertainty": opt.get("uncertainty", []),
            "conflicts": opt.get("conflicts", []),
            "needs_confirmation": {k: as_dict(plan.get("confirmations", {})).get(k)
                                   for k in CONFIRMATION_KEYS},
        },
        "quality_gates": plan.get("quality_gates", {}),
        "judgment_criteria": plan.get("judgment_criteria", {}),
        "response_metrics": as_list(plan.get("response_metrics")),
        "hard_threshold_report": {
            "arithmetic": audit.get("arithmetic", {}),
            "signed_margins": audit.get("signed_margins", []),
            "note": "Hard thresholds are organizer scenario inputs; non-negative "
                    "signed_margin means within the threshold.",
        },
        "comparison_evidence": build_comparison_evidence(opt),
        "provenance": provenance,
        "field_mapping": field_mapping,
        "grounding_pending": not plan_present,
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
    ok = bool(fields) and all(f in base for f in fields) and bool(base.get("case_id"))
    write_json(output / "output-check.json", {
        "ok": ok, "missing": [f for f in fields if f not in base],
        "status": status, "contract_fields": fields,
        "grounding_pending": not plan_present,
        "note": "ok means the contract fields are present; it does NOT assert "
                "complete. Check result.json status and grounding_pending.",
    })
    print(json.dumps({"status": status, "ok": ok, "grounding_pending": not plan_present,
                      "result": str(output / "result.json")}, ensure_ascii=False))
    return 0 if ok else 2


def write_grounding_required(work: Path, case: Dict[str, Any], fields: List[str]) -> Dict[str, Any]:
    """Record exactly which plan content the Agent must ground in real material.

    Reuses existing明文边界: SKILL.md §1 (no ungrounded speculation), §4 rule 6
    (partial/blocked stated honestly) and task.md L75 (missing material /
    undecidable / run failure stated separately). No new rule is invented.
    """
    grounding = {
        "status": "partial",
        "reason": "plan.json was not supplied by the Agent. The engine will NOT fabricate "
                  "a hypothesis, variables, controls, measurements, costs or evidence.",
        "case_id": case["case_id"],
        "contract_fields": fields,
        "required_fields": [
            {"field": "hypothesis",
             "requirement": "falsifiable statement grounded in real material, not a restatement of goal"},
            {"field": "variables[]",
             "requirement": "name/kind/operational_definition/unit/measurement/range/evidence_refs"},
            {"field": "parameters[]",
             "requirement": "name/value/unit/allowed_interval/source/out_of_range_action"},
            {"field": "steps[]",
             "requirement": "name/equipment_id/reagent/duration_h/cost/source_refs"},
            {"field": "controls[]",
             "requirement": "type/purpose/level_or_dose for every required_control"},
            {"field": "judgment_criteria",
             "requirement": "response_metric_definition/acceptable_variation/success_rule/verification_method"},
            {"field": "response_metrics[]",
             "requirement": "name/unit/definition/measurement/acceptable_variation/proxy_method/"
                            "uncertainty/source_refs"},
            {"field": "risks[]",
             "requirement": "failure_mode/criterion/action/stop_loss/alternative"},
            {"field": "evidence[]/sources[]",
             "requirement": "id/source/locator/claim/status with a real file locator"},
            {"field": "confirmations",
             "requirement": "safety/ethics/equipment_availability/expert_review"},
            {"field": "constraints_material[]",
             "requirement": "name/min/max/source read from the real manual/spec; audited against selected_point"},
        ],
        "next_steps": "Agent reads real /input material, writes /app/work/plan.json, then "
                      "runs audit -> finalize -> verify. Only then may the result be complete.",
        "boundary": "Reuses SKILL.md §1 (no ungrounded speculation), §4 rule 6 (partial/blocked "
                    "stated honestly) and task.md L75 (missing material / undecidable / "
                    "run failure stated separately).",
    }
    write_json(work / "grounding_required.json", grounding)
    return grounding


def cmd_run(args: argparse.Namespace) -> int:
    a = argparse.Namespace(case=args.case, work=args.work, strategy=args.strategy)
    rc = cmd_preflight(a)
    if rc != 0:
        return rc
    rc_opt = cmd_optimize(a)
    if rc_opt not in (0, 2):
        return rc_opt

    work = Path(args.work)
    raw = read_json(Path(args.case), {})
    case = normalize_case(raw, Path(args.case))
    fields = contract_fields(case["output_contract"])
    # Any plan.json present here was written by the Agent. The engine never writes one.
    plan_present = bool(read_json(work / "plan.json", None))

    if rc_opt == 2:
        # No feasible point: skip a meaningless audit, record a blocked audit and
        # finalize honestly (P2-14).
        write_json(work / "audit.json", {
            "issues": [{"check": "optimizer", "detail": "no feasible point in the finite domains"}],
            "warnings": [], "checks": [], "valid": False,
            "arithmetic": derive_cost_duration({}, case), "signed_margins": [],
            "selected_feasible": False, "optimizer_status": "blocked",
        })
        if not plan_present:
            write_grounding_required(work, case, fields)
        return cmd_finalize(args)

    if not plan_present:
        # Scientific content flow stops here: write grounding_required.json and an
        # honest partial skeleton (P0-1 early landing). Never fabricate plan.json.
        grounding = write_grounding_required(work, case, fields)
        cmd_audit(args)  # deterministic arithmetic still lands for review
        rc_final = cmd_finalize(args)
        print(json.dumps({"status": "partial", "grounding_required": True,
                          "required_fields": len(grounding["required_fields"])},
                         ensure_ascii=False))
        return rc_final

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
    if not fields:
        out = {"ok": False,
               "error": "output_contract declares no fields; refusing a false-success verify",
               "contract_fields": []}
        print(json.dumps(out, ensure_ascii=False))
        return 2
    missing_fields = [f for f in fields if f not in result]
    null_fields = [f for f in fields if f in result and result[f] is None]

    # "null + honest explanation" is an allowed placeholder (task.md L75).
    # Only a null with NO explanation in uncertainty/changes is a failure.
    explanation_blob = json.dumps(
        {"uncertainty": result.get("uncertainty"), "changes": result.get("changes")},
        ensure_ascii=False)
    explained_nulls = [f for f in null_fields if field_explained(f, explanation_blob)]
    unexplained_nulls = [f for f in null_fields if f not in explained_nulls]

    status = result.get("status")
    honest_statuses = ("complete", "partial", "blocked", "material_unreadable")
    is_partial = status in ("partial", "blocked", "material_unreadable")

    def has_plan(obj: Any) -> bool:
        if not isinstance(obj, dict):
            return False
        return any(k in obj for k in ("experiment_plan", "plan", "hypothesis", "variables", "steps"))

    plan_obj = result.get("experiment_plan") or result.get("plan") or {}
    if not isinstance(plan_obj, dict):
        plan_obj = {}

    checks = {
        "case_id_present": bool(result.get("case_id")),
        "contract_fields_present": not missing_fields,
        # explained null placeholders do not fail; unexplained ones do
        "contract_fields_filled": not unexplained_nulls,
        "status_honest": status in honest_statuses,
        "has_uncertainty": "uncertainty" in result,
        "has_changes": "changes" in result,
    }
    if is_partial:
        # A partial/blocked artefact must state its limits instead of pretending
        # to carry all three finished content blocks (task.md L75).
        checks["partial_limits_documented"] = bool(
            result.get("grounding_pending") or result.get("conflicts")
            or nonempty(result.get("uncertainty")) or nonempty(result.get("changes")))
    else:
        checks["has_sources"] = bool(result.get("sources") or result.get("evidence"))
        checks["block_experiment_plan"] = has_plan(plan_obj)
        evidence = result.get("evidence") or result.get("sources") or plan_obj.get("evidence")
        risks = result.get("risks") or plan_obj.get("risks")
        # A plan's presence is NOT a substitute for declared risks (P2-13).
        checks["block_evidence_risk"] = bool(evidence) and bool(risks)
        confirm = result.get("confirmations") or plan_obj.get("confirmations")
        checks["block_confirmations"] = bool(confirm)
    ok = all(checks.values()) and not missing_fields

    # Structured advisory rubric coverage — does NOT affect ok. An empty dict or
    # list is NOT a hit (the old substring match reported judgment_criteria={} as true).
    jc_raw = first_nonempty(plan_obj, ["judgment_criteria", "判读标准"]) or \
        first_nonempty(result, ["judgment_criteria", "判读标准"])
    jc = jc_raw if isinstance(jc_raw, dict) else {}
    search = as_dict(first_nonempty(result, ["search"]) or first_nonempty(plan_obj, ["search"]))
    ev_items = [as_dict(e) for e in as_list(
        result.get("evidence") or plan_obj.get("evidence") or
        result.get("sources") or plan_obj.get("sources"))]

    def in_blocks(keys: Iterable[str]) -> bool:
        return nonempty(first_nonempty(result, keys)) or nonempty(first_nonempty(plan_obj, keys))

    controls = first_nonempty(plan_obj, ["controls", "对照组"])
    rubric_hints = {
        "对照组_controls": isinstance(controls, list) and bool(controls),
        "判读标准_judgment_criteria": nonempty(jc),
        "验证方式_verification": nonempty(first_nonempty(jc, ["verification_method", "验证方式"]))
                                 or in_blocks(["verification_method"]),
        "可行区间_allowed_interval": in_blocks(["allowed_interval", "可行区间", "range"]),
        "搜索停止判据_stop_criterion": nonempty(search.get("stop_criterion"))
                                     or in_blocks(["stop_criterion", "停止判据"]),
        "取舍理由_tradeoff": nonempty(first_nonempty(search, ["tradeoff_reasons", "取舍理由"]))
                             or in_blocks(["tradeoff_reasons"]),
        "响应指标口径_metric": nonempty(first_nonempty(jc, ["response_metric_definition", "response_metrics"]))
                               or nonempty(first_nonempty(plan_obj, ["response_metrics", "variables"])),
        "成本口径_cost": any(nonempty(result.get(k)) for k in ("total_cost", "hard_threshold_report"))
                         or in_blocks(["cost", "成本", "预算"]),
        "来源定位_sources": any(nonempty(e.get("locator")) for e in ev_items),
    }

    out = {
        "ok": ok,
        "checks": checks,
        "rubric_hints_advisory": rubric_hints,
        "contract_fields": fields,
        "missing_contract_fields": missing_fields,
        "null_contract_fields": null_fields,
        "explained_null_contract_fields": explained_nulls,
        "unexplained_null_contract_fields": unexplained_nulls,
        "note": "A null contract field named/explained in uncertainty or changes is an honest "
                "placeholder and does not fail; an unexplained null does. Partial/blocked "
                "artefacts are checked for stated limits instead of finished content blocks. "
                "rubric_hints_advisory is structured (empty content is not a hit) and never "
                "affects ok. This tool never fabricates values.",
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
