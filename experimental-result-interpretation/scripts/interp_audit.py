#!/usr/bin/env python3
"""Rubric-aligned auditor for experimental-result interpretation outputs.

Checks the five required segments, six scientific elements, evidence locator
quality, threshold transparency, cause ranking, executable verification steps,
output-contract fidelity, and honest status. Standard library only.

Exit codes: 0 = no issues, 2 = issues found but artifacts written, 1 = runtime error.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter

SEGMENTS = ["trend", "anomaly_points", "possible_causes",
            "verification_steps", "followup_experiments"]
SIX = ["hypothesis_and_variables", "controls", "equipment_and_material_batches",
       "time_and_cost", "parameter_ranges", "risk_and_anomaly"]
PLACEHOLDER_ACTIONS = ("检查数据质量", "check data quality", "进一步分析", "look into it",
                       "复核一下", "再看看")


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2, default=str)
        fh.write("\n")


def as_text(obj):
    return json.dumps(obj, ensure_ascii=False, default=str) if not isinstance(obj, str) else obj


def has_locator(item):
    if not isinstance(item, dict):
        return False
    for key in ("locator", "source", "sources", "target_file"):
        value = item.get(key)
        if value:
            if isinstance(value, str):
                return True
            if isinstance(value, dict) and any(
                k in value for k in ("file", "sheet", "column", "rows", "row", "page", "locator")
            ):
                return True
            if isinstance(value, list) and value:
                return True
    # Direct locator fields on the object itself also count.
    if any(k in item for k in ("file", "sheet", "column", "rows", "row", "page")):
        return True
    return False


def audit_result(result, case):
    issues = []
    warnings = []
    checks = []

    def record(name, ok, message, severity="issue"):
        entry = {"check": name, "ok": bool(ok), "detail": message}
        checks.append(entry)
        if not ok:
            (issues if severity == "issue" else warnings).append(entry)

    # --- identity and contract -------------------------------------------------
    case_id = case.get("case_id")
    record("case_id_present", bool(case_id), "case_id=%r" % case_id)
    record("case_id_match", result.get("case_id") == case_id,
           "result.case_id=%r case.case_id=%r" % (result.get("case_id"), case_id))

    oc = case.get("output_contract")
    fields = []
    if isinstance(oc, dict):
        fields = list(oc.get("fields") or oc.keys())
    elif isinstance(oc, list):
        fields = [f.get("name") if isinstance(f, dict) else f for f in oc]
    elif isinstance(oc, str):
        fields = [x.strip() for x in oc.split(",") if x.strip()]
    missing_fields = [str(f) for f in fields if str(f) not in result]
    record("output_contract_preserved", not missing_fields,
           "missing original contract fields: %s" % missing_fields)

    # The main contract result field must be populated with the interpretation,
    # not an empty placeholder. This is the most common silent score loss.
    main_field = None
    for cand in ("result", "interpretation", "conclusion", "answer", "output"):
        if cand in fields:
            main_field = cand
            break
    if main_field:
        mv = result.get(main_field)
        populated = bool(mv) and (not isinstance(mv, (dict, list)) or len(mv) > 0)
        if isinstance(mv, dict) and mv.get("state") == "pending_fill":
            populated = False
        record("contract_main_field_populated", populated,
               "%s=%s" % (main_field, type(mv).__name__))
        if isinstance(mv, dict):
            record("contract_main_has_five_segments",
                   all(k in mv for k in ("trend", "anomaly_points", "possible_causes",
                                         "verification_steps", "followup_experiments")),
                   "keys=%s" % list(mv)[:10])

    status = result.get("status")
    record("status_honest", status in {"complete", "partial", "blocked"},
           "status=%r" % status)

    five = result.get("five_segments")
    if five is None:
        alt = result.get("interpretation") or {}
        five = {k: alt.get(k) for k in SEGMENTS}
    record("five_segments_present", isinstance(five, dict),
           "five_segments is %s" % type(five).__name__)

    # --- five segments ---------------------------------------------------------
    for name in SEGMENTS:
        value = (five or {}).get(name)
        non_empty = bool(value) and (not isinstance(value, (list, dict)) or len(value) > 0)
        record("segment_%s_filled" % name, non_empty,
               "%s has %s items" % (name, len(value) if hasattr(value, "__len__") else "no"))

    trends = (five or {}).get("trend") or []
    bad_trends = []
    for t in trends if isinstance(trends, list) else []:
        if not isinstance(t, dict):
            bad_trends.append("not an object")
            continue
        missing = [k for k in ("interval", "baseline", "fit", "locator") if not t.get(k)]
        if missing:
            bad_trends.append("%s missing %s" % (t.get("claim"), missing))
        elif not has_locator(t):
            bad_trends.append("%s lacks source locator" % t.get("claim"))
    record("trend_has_interval_baseline_fit", not bad_trends,
           "issues: %s" % bad_trends[:5])

    anomalies = (five or {}).get("anomaly_points") or []
    bad_anom = []
    for a in anomalies if isinstance(anomalies, list) else []:
        if not isinstance(a, dict):
            bad_anom.append("not an object")
            continue
        missing = [k for k in ("object", "degree", "threshold") if not a.get(k)]
        if missing:
            bad_anom.append("anomaly missing %s" % missing)
        elif not has_locator(a.get("object", {})):
            bad_anom.append("anomaly object lacks file/row locator")
    record("anomaly_located_and_quantified", not bad_anom,
           "issues: %s" % bad_anom[:5])
    # A row-level locator is required: a whole-column locator cannot be audited.
    weak_loc = []
    for a in anomalies if isinstance(anomalies, list) else []:
        if not isinstance(a, dict):
            continue
        loc = a.get("locator") or {}
        obj = a.get("object") or {}
        if isinstance(loc, dict) and not loc.get("row") and obj.get("row"):
            weak_loc.append(obj.get("row"))
    record("anomaly_row_level_locator", not weak_loc,
           "anomalies without exact row in locator: %s" % weak_loc[:5])

    causes = (five or {}).get("possible_causes") or []
    bad_causes = []
    for c in causes if isinstance(causes, list) else []:
        if not isinstance(c, dict):
            bad_causes.append("not an object")
            continue
        missing = [k for k in ("label", "evidence_strength", "support_evidence",
                               "refuting_evidence", "correlation_not_causation") if not c.get(k)]
        if missing:
            bad_causes.append("%s missing %s" % (c.get("id"), missing))
        elif not any(has_locator(e) for e in c["support_evidence"]):
            bad_causes.append("%s support evidence has no locator" % c.get("id"))
    record("causes_ranked_with_support_refute", not bad_causes,
           "issues: %s" % bad_causes[:5])
    order = {"strong": 0, "moderate": 1, "weak": 2}
    strengths = [c.get("evidence_strength") for c in causes if isinstance(c, dict)]
    ranked = all(order.get(a, 9) <= order.get(b, 9)
                 for a, b in zip(strengths, strengths[1:]))
    record("causes_sorted_by_evidence", ranked, "strength order=%s" % strengths[:10])
    bad_refute = []
    for c in causes if isinstance(causes, list) else []:
        if not isinstance(c, dict):
            continue
        refs = c.get("refuting_evidence") or []
        for ref in refs:
            if isinstance(ref, str) or not (isinstance(ref, dict) and ref.get("locator")):
                bad_refute.append(c.get("id"))
                break
    record("refuting_evidence_located", not bad_refute,
           "causes with unlocated refuting evidence: %s" % bad_refute[:5])

    verify = (five or {}).get("verification_steps") or []
    bad_verify = []
    for v in verify if isinstance(verify, list) else []:
        if not isinstance(v, dict):
            bad_verify.append("not an object")
            continue
        for chk in v.get("checks") or []:
            action = str(chk.get("action", "")) if isinstance(chk, dict) else ""
            if not action or any(p in action.lower() for p in PLACEHOLDER_ACTIONS):
                bad_verify.append("placeholder action: %r" % action)
            elif not chk.get("target_file") and not chk.get("expected"):
                bad_verify.append("check lacks target and expected outcome")
    record("verification_steps_executable", not bad_verify,
           "issues: %s" % bad_verify[:5])

    follow = (five or {}).get("followup_experiments") or []
    bad_follow = []
    for f in follow if isinstance(follow, list) else []:
        if not isinstance(f, dict) or not f.get("change") or not f.get("addresses"):
            bad_follow.append("followup lacks change or addresses")
    record("followups_tied_to_causes", not bad_follow,
           "issues: %s" % bad_follow[:5])

    # --- six elements ----------------------------------------------------------
    six = result.get("six_elements") or {}
    for name in SIX:
        v = six.get(name)
        record("six_element_%s" % name, bool(v),
               "%s present=%s" % (name, bool(v)))

    # --- evidence safety -------------------------------------------------------
    evidence = result.get("evidence") or result.get("sources") or []
    bad_src = []
    for s in evidence if isinstance(evidence, list) else []:
        if not isinstance(s, dict) or not s.get("source"):
            bad_src.append("source missing")
        elif not s.get("locator"):
            bad_src.append("%s lacks locator" % s.get("source"))
    record("evidence_has_source_locator", not bad_src,
           "issues: %s" % bad_src[:5], severity="issue" if evidence else "warning")

    uncertainty = result.get("uncertainty") or {}
    record("uncertainty_declared", bool(uncertainty),
           "uncertainty keys=%s" % (list(uncertainty)[:8] if isinstance(uncertainty, dict) else type(uncertainty).__name__))
    if isinstance(uncertainty, dict):
        record("uncertainty_needs_confirmation", bool(uncertainty.get("needs_confirmation")),
               "needs_confirmation=%s" % uncertainty.get("needs_confirmation"))

    # Exception handling and innovation evidence are scored dimensions.
    dq = result.get("data_quality")
    record("data_quality_declared", isinstance(dq, dict) and all(
        k in dq for k in ("missing_values", "unit_conflict", "insufficient_replicates",
                          "control_missing", "saturation_or_range", "conflicts")),
        "data_quality keys=%s" % (list(dq) if isinstance(dq, dict) else type(dq).__name__))
    innov = result.get("innovation_evidence")
    record("innovation_evidence_declared", isinstance(innov, dict) and bool(innov),
           "innovation_evidence=%s" % (list(innov) if isinstance(innov, dict) else type(innov).__name__))

    banned = ("benchmark score", "平台分数", "whiteboard", "白板答案", "api_key", "secret key")
    text = as_text(result).lower()
    leaks = [b for b in banned if b in text]
    record("no_fabricated_scores_or_secrets", not leaks, "found: %s" % leaks)

    # --- status consistency ----------------------------------------------------
    if status == "complete":
        record("complete_requires_all_segments", all(
            (five or {}).get(k) for k in SEGMENTS), "complete status but some segments empty")
    if len(anomalies) == 0 and len(causes) == 0:
        record("nontrivial_analysis", False,
               "no anomalies and no causes; likely superficial reading", severity="warning")

    return issues, warnings, checks


def verify_output(output_dir, case_path):
    issues = []
    checks = []
    case = load_json(case_path) if os.path.exists(case_path) else {}
    path = os.path.join(output_dir, "result.json")
    record = lambda name, ok, detail: checks.append({"check": name, "ok": bool(ok), "detail": detail})
    record("result_json_exists", os.path.exists(path), path)
    if not os.path.exists(path):
        return [{"check": "result_json_exists", "ok": False, "detail": path}], checks
    size = os.path.getsize(path)
    record("result_json_utf8_readable", True, "%d bytes" % size)
    try:
        data = load_json(path)
    except Exception as exc:
        return [{"check": "result_json_parse", "ok": False, "detail": str(exc)}], checks
    record("result_json_object", isinstance(data, dict), type(data).__name__)
    record("result_has_case_id", data.get("case_id") == case.get("case_id"),
           "%r vs %r" % (data.get("case_id"), case.get("case_id")))
    record("result_has_status", data.get("status") in {"complete", "partial", "blocked"},
           repr(data.get("status")))
    oc = case.get("output_contract")
    fields = list(oc.get("fields") or oc.keys()) if isinstance(oc, dict) else []
    missing = [f for f in fields if f not in data]
    record("result_contract_fields", not missing, str(missing))
    bad = [c for c in checks if not c["ok"]]
    return bad, checks


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=["audit", "verify-output"])
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()

    if not os.path.exists(args.case):
        print("case file not found: %s" % args.case, file=sys.stderr)
        return 1
    case = load_json(args.case)

    if args.command == "verify-output":
        issues, checks = verify_output(args.output, args.case)
        write_json(os.path.join(args.output, "output-check.json"),
                   {"ok": not issues, "issues": issues, "checks": checks})
        print(json.dumps({"ok": not issues, "issues": len(issues)}, ensure_ascii=False))
        return 0 if not issues else 2

    if not os.path.exists(args.result):
        print("result file not found: %s" % args.result, file=sys.stderr)
        return 1
    result = load_json(args.result)
    issues, warnings, checks = audit_result(result, case)
    summary = {
        "case_id": case.get("case_id"), "status": result.get("status"),
        "ok": not issues, "issue_count": len(issues), "warning_count": len(warnings),
        "score_impact_estimate": {
            "实际效果": "five segments, correctness of locator and threshold",
            "使用增益": "measurable structure; comparison supplied by platform",
            "创新增益": "cause ranking, batch/channel binding, executable checks",
            "可靠体验": "status honesty and exception declaration",
            "生态贡献": "documented contract and reusable templates",
        },
    }
    write_json(os.path.join(args.work, "audit.json"),
               {"summary": summary, "issues": issues, "warnings": warnings, "checks": checks})
    write_json(os.path.join(args.output, "validation.json"),
               {"ok": not issues, "issues": issues, "warnings": warnings,
                "checks": checks, "case_id": case.get("case_id")})
    print(json.dumps(summary, ensure_ascii=False))
    return 0 if not issues else 2


if __name__ == "__main__":
    sys.exit(main())
