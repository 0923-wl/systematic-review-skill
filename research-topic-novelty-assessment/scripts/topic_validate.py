#!/usr/bin/env python3
"""Evidence-chain auditor for research topic & novelty assessment.

Checks output contract, four deliverables, six required contents, real-file
locators, conflict registration, novelty taxonomy + scope qualifiers,
conditional feasibility premises, and anti-patterns from the rubric.
Standard library only.
"""

import argparse
import json
import os
import re
import sys

FOUR = ("problem_definition", "prior_work_comparison", "novelty_assessment", "feasibility_assessment")
SIX = ("problem_decomposition", "search_coverage", "evidence_linking",
       "conflicting_evidence", "synthesized_conclusion", "research_gaps")
NOVELTY_TYPES = {"method", "data", "application_transfer", "conclusion_revision", "undetermined"}
BANNED = [
    "尚无人研究", "无人研究", "前所未有的", "首次提出", "完全空白",
    "技术路线可行", "方案可行", "检查数据质量", "进一步分析", "待进一步研究",
    "no prior work", "first ever", "never been studied", "technically feasible",
]
CRED_RE = re.compile(r"sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{20,}|Bearer [A-Za-z0-9]{12,}|(?:api[_-]?key|password)\s*[:=]\s*['\"]?[A-Za-z0-9]{8,}", re.I)
PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|pending_fill|placeholder)\b|待填写|<from case\.json>", re.I)


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def has_locator(item):
    if not isinstance(item, dict):
        return False
    loc = item.get("locator")
    if isinstance(loc, str):
        return bool(loc.strip())
    if isinstance(loc, dict):
        return any(k in loc for k in ("file", "source", "sheet", "row", "line", "page", "field", "section"))
    return any(k in item for k in ("source", "source_id", "target_file"))


RULE_KEYS = {"prohibition", "scope_qualifier", "rule", "agent_action", "prohibition_note"}


def collect_claim_strings(obj):
    if isinstance(obj, dict):
        out = []
        for k, v in obj.items():
            if k in RULE_KEYS:
                continue
            out.extend(collect_claim_strings(v))
        return out
    if isinstance(obj, list):
        out = []
        for v in obj:
            out.extend(collect_claim_strings(v))
        return out
    return [obj] if isinstance(obj, str) else []


def iter_locators(obj, path="root"):
    if isinstance(obj, dict):
        if "locator" in obj and isinstance(obj["locator"], dict):
            yield path, obj["locator"]
        for k, v in obj.items():
            if k == "locator" and isinstance(v, dict):
                continue
            yield from iter_locators(v, path + "." + str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from iter_locators(v, path + "[%d]" % i)


def read_json(path):
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def audit(case_path, result_path, work_dir, output_dir):
    case = read_json(case_path)
    result = read_json(result_path)
    oc = case.get("output_contract") or {}
    fields = oc.get("fields") if isinstance(oc, dict) else oc
    if not isinstance(fields, list) or not fields:
        fields = ["case_id", "status", "result", "evidence", "uncertainty"]
    facts_path = os.path.join(work_dir, "facts.json")
    facts = read_json(facts_path) if os.path.isfile(facts_path) else {}
    issues, warnings, checks = [], [], {}

    def record(name, ok, detail=""):
        checks[name] = {"ok": bool(ok), "detail": detail}
        if not ok:
            issues.append({"check": name, "detail": detail})

    # 1. contract
    missing = [f for f in fields if f not in result]
    record("output_contract_preserved", not missing, "missing=%s" % missing)
    record("case_id_match", result.get("case_id") == case.get("case_id"),
           "result=%s case=%s" % (result.get("case_id"), case.get("case_id")))
    status = result.get("status")
    record("honest_status", status in ("partial", "complete", "blocked"), "status=%s" % status)
    if status == "complete":
        warnings.append("complete 仅在四项交付均由真实材料证据支撑且零 issue 时允许")

    main = result.get("result")
    if not isinstance(main, dict):
        main = result.get("five_deliverables") or {}
    record("main_result_filled", isinstance(main, dict) and all(k in main for k in FOUR),
           "keys=%s" % (list(main.keys()) if isinstance(main, dict) else type(main).__name__))
    empty_four = [k for k in FOUR if not isinstance(main.get(k), dict) or not main[k]]
    record("four_deliverables_complete", not empty_four, "empty=%s" % empty_four)

    six = result.get("six_contents") or {}
    empty_six = [k for k in SIX if not isinstance(six.get(k), dict) or not six[k]]
    record("six_contents_complete", not empty_six, "empty=%s" % empty_six)

    # 2. no placeholders / banned claims (rule/explanation fields excluded)
    blob = json.dumps(result, ensure_ascii=False)
    claim_text = " ".join(collect_claim_strings(result)).lower()
    placeholder_hit = PLACEHOLDER_RE.search(claim_text)
    record("no_placeholder_tokens", not placeholder_hit,
           "match=%s" % (placeholder_hit.group(0) if placeholder_hit else ""))
    hits = [b for b in BANNED if b in claim_text]
    record("banned_claims_absent", not hits, "hits=%s" % hits)
    record("no_credentials", not CRED_RE.search(blob),
           "credential pattern found" if CRED_RE.search(blob) else "")

    # 3. locators point to real files
    input_dir = os.path.dirname(os.path.abspath(case_path))
    bad_files = []
    total_loc = 0
    for path, loc in iter_locators(result):
        f = loc.get("file")
        if not f:
            continue
        total_loc += 1
        f = str(f)
        if f in ("case.json", "task.md"):
            continue
        cand = f if os.path.isabs(f) else os.path.join(input_dir, f)
        if not os.path.isfile(cand):
            bad_files.append({"path": path, "file": f})
    record("locators_point_to_real_files", not bad_files,
           "checked=%d bad=%s" % (total_loc, bad_files[:5]))
    record("evidence_locators_present", total_loc > 0, "locator_count=%d" % total_loc)

    # 4. evidence matrix
    matrix = result.get("evidence_matrix") or []
    if not isinstance(matrix, list):
        matrix = []
    bad_rows = []
    for i, row in enumerate(matrix):
        if not isinstance(row, dict) or not row.get("source_id"):
            bad_rows.append(i)
            continue
        if not has_locator(row) or not row.get("inclusion_reason") or not isinstance(row.get("fields"), dict):
            bad_rows.append(i)
    record("evidence_matrix_valid", bool(matrix) and not bad_rows,
           "rows=%d bad=%s" % (len(matrix), bad_rows[:5]))
    ev = result.get("evidence") or []
    record("evidence_class_labeled", isinstance(ev, list) and len(ev) > 0 and
           all(isinstance(x, dict) and x.get("kind") for x in ev),
           "evidence_items=%d" % (len(ev) if isinstance(ev, list) else 0))

    # 5. problem five elements
    prob = main.get("problem_definition") or {}
    five_keys = ("research_object", "key_variables", "comparison_baseline",
                 "expected_conclusion", "falsifiable_condition")
    record("problem_five_elements", all(k in prob for k in five_keys),
           "missing=%s" % [k for k in five_keys if k not in prob])
    record("problem_locator", has_locator(prob), "problem definition must be locatable")

    # 6. search coverage
    prior = main.get("prior_work_comparison") or {}
    record("search_coverage_reported", all(k in prior for k in
           ("search_scope", "inclusion_criteria", "exclusion_criteria", "source_count")) and
           bool(prior.get("source_count")),
           "keys=%s" % list(prior.keys()))
    record("comparability_limits_declared", isinstance(prior.get("not_directly_comparable"), list),
           "must explain why works cannot be compared directly")

    # 7. novelty taxonomy + scope qualifier
    nov = main.get("novelty_assessment") or {}
    claims = nov.get("claims") or []
    bad_claims = []
    for i, c in enumerate(claims):
        if not isinstance(c, dict) or c.get("novelty_type") not in NOVELTY_TYPES:
            bad_claims.append((i, "type"))
            continue
        if not c.get("coverage_status") or not c.get("scope_qualifier"):
            bad_claims.append((i, "coverage_or_scope"))
        elif not has_locator(c):
            bad_claims.append((i, "locator"))
    record("novelty_taxonomy_and_scope", isinstance(claims, list) and len(claims) > 0 and not bad_claims,
           "claims=%d bad=%s" % (len(claims), bad_claims[:5]))

    # 8. conflict evidence
    fact_conflicts = facts.get("conflicting_evidence") or []
    out_conflicts = (result.get("conflicting_evidence") or
                     (six.get("conflicting_evidence") or {}).get("items") or
                     (nov.get("conflicting_evidence") or []))
    record("conflicting_evidence_registered", (not fact_conflicts) or
           (isinstance(out_conflicts, list) and len(out_conflicts) > 0 and
            all(has_locator(c) for c in out_conflicts)),
           "detected=%d registered=%d" % (len(fact_conflicts), len(out_conflicts) if isinstance(out_conflicts, list) else 0))
    if fact_conflicts and isinstance(out_conflicts, list):
        unresolved = [c.get("id") or c.get("claim", "")[:30] for c in out_conflicts
                      if isinstance(c, dict) and "not_yet_resolved" in str(c.get("resolution", ""))]
        if status == "complete" and unresolved:
            issues.append({"check": "conflicts_resolved_before_complete",
                           "detail": "仍有 %d 条未裁决冲突却标记 complete" % len(unresolved)})
        warnings.append("冲突证据尚未全部裁决，保持 partial 直到写明取舍")

    # 9. feasibility
    feas = main.get("feasibility_assessment") or {}
    premises = feas.get("premises") or []
    dims = {p.get("dimension") for p in premises if isinstance(p, dict)}
    required = {"data", "compute", "experimental_conditions", "time_window", "personnel"}
    record("feasibility_five_premises", required.issubset(dims), "missing=%s" % sorted(required - dims))
    overclaim = [p.get("dimension") for p in premises if isinstance(p, dict) and
                 p.get("status") == "stated_with_source" and not p.get("evidence")]
    record("no_unsupported_premise", not overclaim, "overclaim=%s" % overclaim)
    record("conditional_verdict_with_risks", bool(feas.get("conditional_verdict")) and
           isinstance(feas.get("conditions"), list) and bool(feas.get("failure_risks")),
           "verdict=%s" % feas.get("conditional_verdict"))

    # 10. uncertainty + capability
    unc = result.get("uncertainty") or {}
    record("uncertainty_declared", isinstance(unc, dict) and
           bool(unc.get("assumptions")) and bool(unc.get("needs_confirmation")) and
           bool(unc.get("scope_boundary")), "keys=%s" % list(unc.keys()))
    ct = result.get("capability_trace") or {}
    numeric = any(isinstance(v, int) for v in ct.values()) if isinstance(ct, dict) else False
    record("capability_trace_real_counts", numeric and "no_fabricated_scores" in ct,
           "trace=%s" % ct)
    record("changes_recorded", isinstance(result.get("changes"), list),
           "changes_count=%d" % (len(result.get("changes") or [])))

    ok = len(issues) == 0
    val = {"ok": ok, "case_id": case.get("case_id"), "status": status,
           "checks_passed": sum(1 for v in checks.values() if v["ok"]),
           "checks_total": len(checks), "issues": issues, "warnings": warnings,
           "checks": checks}
    write_json(os.path.join(output_dir, "validation.json"), val)
    write_json(os.path.join(output_dir, "output-check.json"), {"ok": ok, "issues": issues})
    print("audit: %d/%d ok, issues=%d" % (val["checks_passed"], val["checks_total"], len(issues)))
    return 0 if ok else 2


def verify_output(case_path, output_dir):
    result_path = os.path.join(output_dir, "result.json")
    check_path = os.path.join(output_dir, "output-check.json")
    if not os.path.isfile(result_path):
        print("verify: result.json missing")
        return 2
    r = read_json(result_path)
    c = read_json(check_path) if os.path.isfile(check_path) else {"ok": False}
    ok = bool(c.get("ok")) and bool(r.get("case_id")) and isinstance(r.get("result"), dict)
    print("verify-output: ok=%s" % ok)
    return 0 if ok else 2


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("audit")
    a.add_argument("--case", required=True)
    a.add_argument("--result", required=True)
    a.add_argument("--work", required=True)
    a.add_argument("--output", required=True)
    v = sub.add_parser("verify-output")
    v.add_argument("--case", required=True)
    v.add_argument("--output", required=True)
    args = ap.parse_args()
    if args.cmd == "audit":
        return audit(args.case, args.result, args.work, args.output)
    return verify_output(args.case, args.output)


if __name__ == "__main__":
    sys.exit(main())
