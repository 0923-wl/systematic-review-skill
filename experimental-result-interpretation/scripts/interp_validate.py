#!/usr/bin/env python3
"""Evidence-chain validator for experimental-result interpretation.

Checks the five required segments against the rubric: interval/baseline/threshold,
row-level anomaly objects, ranked causes with supporting and refuting evidence,
executable verification actions, follow-up experiments tied to evidence gaps,
six scientific elements, exception handling and contract integrity.

Standard library only. Never fabricates data or scores.
"""

from __future__ import annotations

import argparse
import json
import os
import re

PLACEHOLDER = ("检查数据质量", "检查数据", "再看一遍", "仔细分析", "check data quality",
               "review the data", "further investigation", "verify everything",
               "待 Agent", "pending_material_reading", "pending_scientific_judgement")
ORDER = {"strong": 0, "moderate": 1, "weak": 2}
DQ_KEYS = ("missing_values", "unit_conflict", "insufficient_replicates",
           "control_missing", "saturation_or_range", "conflicts")
SIX_KEYS = ("hypothesis_and_variables", "controls", "equipment_and_material_batches",
            "time_and_cost", "parameter_ranges", "risk_and_anomaly")
CRED = re.compile(r"(api[_-]?key|secret[_-]?key|access[_-]?token|password\s*[:=])", re.I)


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2, default=str)
        fh.write("\n")


def has_locator(item):
    if not isinstance(item, dict):
        return False
    loc = item.get("locator")
    if isinstance(loc, str):
        return bool(loc.strip())
    if isinstance(loc, dict):
        return any(k in loc for k in ("file", "source", "sheet", "column", "row",
                                      "rows", "page", "field", "table", "figure", "section"))
    for key in ("source", "sources", "target", "target_file"):
        v = item.get(key)
        if isinstance(v, str) and v.strip():
            return True
        if isinstance(v, dict) and any(k in v for k in ("file", "column", "row", "page")):
            return True
    return False


def is_pending(text):
    return any(p in str(text) for p in PLACEHOLDER)


def validate(case, result, work_dir):
    issues, warnings, checks = [], [], {}

    def record(name, ok, detail=""):
        checks[name] = bool(ok)
        if not ok:
            issues.append({"check": name, "severity": "error", "detail": detail})

    contract = case.get("output_contract") or {}
    fields = contract.get("fields") if isinstance(contract, dict) else None
    missing = [f for f in (fields or []) if f not in result]
    record("contract_fields_preserved", not missing, "missing=%s" % missing)
    record("case_id_match", result.get("case_id") == case.get("case_id"),
           "result=%s case=%s" % (result.get("case_id"), case.get("case_id")))

    primary = result.get("result")
    five = result.get("five_segments")
    if not isinstance(five, dict):
        five = result.get("interpretation") if isinstance(result.get("interpretation"), dict) else {}
    record("result_primary_nonempty", isinstance(primary, dict) and bool(primary),
           "primary result missing or empty")
    keys = ("trend", "anomaly_points", "possible_causes",
            "verification_steps", "followup_experiments")
    if isinstance(primary, dict):
        for k in keys:
            if k not in primary and k in five:
                primary[k] = five[k]

    for k in keys:
        val = (primary or {}).get(k)
        ok = isinstance(val, list) and len(val) > 0 and not is_pending(json.dumps(val, ensure_ascii=False))
        record("segment_%s" % k, ok, "%s empty or still pending" % k)

    status = result.get("status")
    record("status_valid", status in {"complete", "partial", "blocked"}, "status=%s" % status)
    if status == "complete":
        record("complete_only_without_pending", not issues,
               "complete requires every check to pass with no pending placeholders")
    if status == "partial":
        unc = result.get("uncertainty")
        limits = bool(unc) and any(
            [unc.get("unresolved"), unc.get("needs_confirmation"),
             unc.get("assumptions"), unc.get("conflicts")]
            if isinstance(unc, dict) else [unc])
        record("partial_identifies_limits", limits, "partial result must identify its limits")

    # trend: interval, baseline, fit, threshold, locator
    bad_trend = []
    for t in (primary or {}).get("trend", []) or []:
        if not isinstance(t, dict):
            bad_trend.append("not_object")
            continue
        if not (t.get("interval") or t.get("rows") or t.get("range")):
            bad_trend.append("no_interval")
        if not (t.get("baseline") or t.get("reference")):
            bad_trend.append("no_baseline")
        if not (t.get("fit") or t.get("method") or t.get("comparison")):
            bad_trend.append("no_fit_or_method")
        if not (t.get("threshold") or t.get("criterion")):
            bad_trend.append("no_threshold")
        if not has_locator(t):
            bad_trend.append("no_locator")
    record("trend_interval_baseline_threshold", not bad_trend, "issues=%s" % bad_trend[:6])

    # anomalies: exact object, degree, threshold, locator
    bad_anom = []
    for a in (primary or {}).get("anomaly_points", []) or []:
        if not isinstance(a, dict):
            bad_anom.append("not_object")
            continue
        obj = a.get("object") if isinstance(a.get("object"), dict) else a
        if not any(obj.get(k) for k in ("row", "rows", "sample", "batch", "channel", "well", "time_point")):
            bad_anom.append("no_object_dimension")
        if not (a.get("degree") or a.get("deviation") or a.get("robust_z")):
            bad_anom.append("no_degree")
        if not (a.get("threshold") or a.get("criterion")):
            bad_anom.append("no_threshold")
        if not has_locator(a) and not has_locator(obj):
            bad_anom.append("no_locator")
    record("anomaly_located_and_quantified", not bad_anom, "issues=%s" % bad_anom[:6])

    # causes: ranked, support + refute with locators, correlation != causation
    causes = (primary or {}).get("possible_causes", []) or []
    strengths = [c.get("evidence_strength") for c in causes if isinstance(c, dict)]
    ranked = all(s in ORDER for s in strengths) and strengths == sorted(strengths, key=lambda s: ORDER[s])
    record("causes_sorted_by_evidence", ranked, "strength order=%s" % strengths[:10])
    bad_cause = []
    for c in causes:
        if not isinstance(c, dict):
            bad_cause.append("not_object")
            continue
        sup = c.get("support_evidence")
        ref = c.get("refuting_evidence")
        if not isinstance(sup, list) or not sup:
            bad_cause.append("no_support")
        elif not all(has_locator(e) for e in sup):
            bad_cause.append("support_without_locator")
        if not isinstance(ref, list):
            bad_cause.append("no_refuting_field")
        elif not ref and not (c.get("exclusion_status") or c.get("refuted_by") or
                              c.get("no_refuting_reason")):
            bad_cause.append("empty_refute_without_reason")
        elif any(not has_locator(e) for e in ref if isinstance(e, dict)):
            bad_cause.append("refute_without_locator")
        if not c.get("correlation_not_causation") and not c.get("causation_caveat"):
            bad_cause.append("no_causation_caveat")
        if is_pending(json.dumps(c, ensure_ascii=False)):
            bad_cause.append("pending_placeholder")
    record("causes_ranked_with_support_refute", not bad_cause, "issues=%s" % bad_cause[:8])

    # verification: executable actions with target and expected outcome
    bad_ver = []
    for v in (primary or {}).get("verification_steps", []) or []:
        if not isinstance(v, dict):
            bad_ver.append("not_object")
            continue
        action = str(v.get("action") or v.get("step") or "")
        if len(action.strip()) < 8 or is_pending(action):
            bad_ver.append("placeholder_or_empty")
        if not has_locator(v):
            bad_ver.append("no_target")
        if not (v.get("expected") or v.get("criterion") or v.get("decision_rule")):
            bad_ver.append("no_expected")
    record("verification_executable", not bad_ver, "issues=%s" % bad_ver[:8])

    # followups: tie to causes or evidence gaps
    cause_ids = {c.get("id") for c in causes if isinstance(c, dict) and c.get("id")}
    bad_fu = []
    for f in (primary or {}).get("followup_experiments", []) or []:
        if not isinstance(f, dict):
            bad_fu.append("not_object")
            continue
        if is_pending(json.dumps(f, ensure_ascii=False)):
            bad_fu.append("pending_placeholder")
        addr = f.get("addresses") or f.get("addresses_gaps") or []
        if isinstance(addr, str):
            addr = [addr]
        if addr and cause_ids and not (set(addr) & cause_ids):
            bad_fu.append("addresses_unknown_cause")
        if not (f.get("change") or f.get("design")):
            bad_fu.append("no_change")
    record("followup_tied_to_gaps", not bad_fu, "issues=%s" % bad_fu[:8])

    # six elements and evidence traceability
    six = result.get("six_elements") or {}
    record("six_elements_present", all(k in six or k in result for k in SIX_KEYS),
           "missing=%s" % [k for k in SIX_KEYS if k not in six and k not in result])
    ev = result.get("evidence")
    if not isinstance(ev, list):
        ev = result.get("sources") or []
    bad_ev = [e for e in ev if not (isinstance(e, dict) and has_locator(e) and e.get("claim"))]
    record("evidence_traceable", isinstance(ev, list) and len(ev) > 0 and not bad_ev,
           "bad_entries=%d" % len(bad_ev))

    dq = result.get("data_quality") or {}
    record("data_quality_flags_present", all(k in dq for k in DQ_KEYS),
           "missing=%s" % [k for k in DQ_KEYS if k not in dq])
    unc = result.get("uncertainty") or {}
    if isinstance(unc, dict):
        record("uncertainty_needs_confirmation", bool(unc.get("needs_confirmation")),
               "needs_confirmation empty")
        record("uncertainty_distinguishes_levels", bool(unc.get("assumptions") or
               any("E1" in str(v) or "E2" in str(v) or "E3" in str(v)
                   for v in unc.values())), "no fact/calculation/assumption distinction")

    raw = json.dumps(result, ensure_ascii=False)
    record("no_fabricated_scores", not re.search(r"(harbor_score|白板得分|基础\s*Agent\s*得分\s*[:=]\s*\d)", raw, re.I),
           "benchmark scores must not be invented")
    record("no_credentials", not CRED.search(raw), "credential-like pattern found")

    # Locators must refer to real input files when a file is named.
    known_files = set()
    facts_path = os.path.join(work_dir, "facts.json")
    if os.path.exists(facts_path):
        try:
            f = load_json(facts_path)
            for t in f.get("input_summary", {}).get("data_tables", []):
                known_files.add(os.path.basename(t.get("file", "")))
            for u in f.get("input_summary", {}).get("unparsed_materials", []):
                known_files.add(os.path.basename(u.get("file", "")))
            known_files.add("case.json")
            known_files.add("task.md")
        except Exception:
            pass
    if known_files:
        bad_files = set()
        def walk(obj):
            if isinstance(obj, dict):
                for k, v in obj.items():
                    if k in ("file", "source") and isinstance(v, str):
                        base = os.path.basename(v)
                        if base and base not in known_files and not base.endswith(".json"):
                            bad_files.add(base)
                    else:
                        walk(v)
            elif isinstance(obj, list):
                for v in obj:
                    walk(v)
        walk(result)
        record("locators_reference_real_files", not bad_files, "unknown=%s" % sorted(bad_files)[:6])

    return {"ok": not issues, "checks": checks, "issues": issues, "warnings": warnings,
            "passed": sum(1 for v in checks.values() if v), "total": len(checks)}


def main():
    p = argparse.ArgumentParser(description="Validate five-segment interpretation output")
    sub = p.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("audit")
    a.add_argument("--case", required=True)
    a.add_argument("--result", required=True)
    a.add_argument("--work", required=True)
    a.add_argument("--output", required=True)
    v = sub.add_parser("verify-output")
    v.add_argument("--case", required=True)
    v.add_argument("--output", required=True)
    args = p.parse_args()

    case = load_json(args.case)
    if args.cmd == "audit":
        result = load_json(args.result)
        report = validate(case, result, args.work)
        write_json(os.path.join(args.output, "validation.json"), report)
        print("audit: ok=%s passed=%d/%d issues=%d" % (
            report["ok"], report["passed"], report["total"], len(report["issues"])))
        for issue in report["issues"][:15]:
            print("  - %s: %s" % (issue["check"], issue["detail"]))
        raise SystemExit(0 if report["ok"] else 2)
    else:
        result_path = os.path.join(args.output, "result.json")
        val_path = os.path.join(args.output, "validation.json")
        result = load_json(result_path) if os.path.exists(result_path) else {}
        report = validate(case, result, args.output)
        ok = report["ok"] and result.get("case_id") == case.get("case_id")
        contract = case.get("output_contract") or {}
        missing = [f for f in (contract.get("fields") or []) if f not in result]
        ok = ok and not missing
        write_json(os.path.join(args.output, "output-check.json"), {
            "ok": ok, "case_id_match": result.get("case_id") == case.get("case_id"),
            "missing_contract_fields": missing, "validation": report})
        print("verify-output: ok=%s" % ok)
        raise SystemExit(0 if ok else 2)


if __name__ == "__main__":
    main()
