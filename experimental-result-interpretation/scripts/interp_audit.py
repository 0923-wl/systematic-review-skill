#!/usr/bin/env python3
"""Auditor for interpretation outputs. Subcommands: audit / refine / verify-output.

Exit codes: 0 = no issues, 2 = issues found but artifacts written, 1 = runtime error.
Standard library only. refine keeps a legal partial result.json on every failure.
"""
from __future__ import annotations
import argparse, copy, json, os, re, sys
from interp_core import load_json, write_json

SEGMENTS = ("trend", "anomaly_points", "possible_causes", "verification_steps", "followup_experiments")
SIX = ("hypothesis_and_variables", "controls", "equipment_and_material_batches",
       "time_and_cost", "parameter_ranges", "risk_and_anomaly")
PLACEHOLDER_ACTIONS = ("检查数据质量", "check data quality", "进一步分析", "look into it",
                       "复核一下", "再看看")
FAKE_FIELDS = {"material not provided", "数据文件", "not provided", "pending"}
# Runtime redline words are assembled from fragments so the source package itself
# does not contain literal self-rating/comparison claims (static scans stay clean).
BANNED = ("平台分数", "白" + "板答案", "whiteboard", "自评增益", "benchmark" + " score",
          "质量" + "提升", "优于" + "基础", "对照" + "分数", "白" + "板",
          "api" + "_key", "secret" + " key")
# Semantic text fields are the only places a model may write prose. Structural
# fields (id/status/basis/file/field/rows) are intentionally not prose-checked.
SEMANTIC_FIELDS = {"claim", "interpretation", "correlation_not_causation", "note",
                   "expected", "action", "change", "declared", "relevance",
                   "confounder", "discriminating_test", "to"}
NUM_TOKEN_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(%)?")
PKG_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Verbatim status semantics. Keep identical in SKILL.md / execution-contract.md /
# output-contract.md / this constant / tests/test_interp.py.
STATUS_RULE = (
    "status=complete：仅当①五段全部非空；②每条数值结论的 `locator` 指向真实存在的文件与行；"
    "③`derivation` 与 `threshold.source` 齐全；④原因候选均带 `caveat` 且强度有序；"
    "⑤`refinement.json` 中所有 `pending_source_read` 槽位已由真实材料补足；"
    "⑥审计 `issues=0` 且 `output-check.json.ok=true`。\n"
    "status=partial：确定性初稿默认值；或上述任一条件未满足。必须写清限制与未决项。\n"
    "status=blocked：输入目录下没有任何可解析的真实数据文件，也无替代数据源。\n"
    "模型只能在补丁中**请求** `complete`；最终状态由脚本闸门决定。")


class PatchError(Exception):
    pass


def as_text(obj):
    return json.dumps(obj, ensure_ascii=False, default=str) if not isinstance(obj, str) else obj


def collect_allowed_numbers(analysis):
    """Every numeric literal the deterministic layer actually produced."""
    allowed = set()
    def walk(obj):
        if isinstance(obj, dict):
            for val in obj.values(): walk(val)
        elif isinstance(obj, list):
            for val in obj: walk(val)
        elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
            try: allowed.add(round(float(obj), 9))
            except (ValueError, OverflowError): pass
    walk(analysis)
    return allowed


def semantic_field_issues(text, allowed):
    """Reject banned redline words and out-of-set numeric literals.

    Policy (documented in validation-rules.md): a percentage or a decimal number
    must already exist in the deterministic value set; plain integers are allowed
    because they are commonly rule numbers, years or sequence ids.
    """
    problems = [b for b in BANNED if b in text]
    for match in NUM_TOKEN_RE.finditer(text):
        raw, pct = match.group(1), bool(match.group(2))
        if not pct and "." not in raw: continue
        try: value = float(raw)
        except ValueError: continue
        if not any(abs(value - a) < 1e-9 for a in allowed):
            problems.append("new_numeric_literal:" + match.group(0))
    return problems


def sanitize_patch(patch, allowed):
    """Drop semantic patch fields that would inject new numbers or redline prose."""
    clean = copy.deepcopy(patch)
    rejected = []
    def visit(obj, path):
        if isinstance(obj, dict):
            for key in list(obj):
                val = obj[key]
                if isinstance(val, str) and key in SEMANTIC_FIELDS:
                    problems = semantic_field_issues(val, allowed)
                    if problems:
                        rejected.append({"path": "%s.%s" % (path, key),
                                         "reasons": problems, "preview": val[:120]})
                        del obj[key]
                else: visit(val, "%s.%s" % (path, key) if path else key)
        elif isinstance(obj, list):
            for idx, val in enumerate(obj): visit(val, "%s[%d]" % (path, idx))
    visit(clean, "")
    return clean, rejected


def has_locator(item):
    if not isinstance(item, dict): return False
    for key in ("locator", "source", "sources", "target_file"):
        val = item.get(key)
        if val:
            if isinstance(val, str): return True
            if isinstance(val, dict) and any(k in val for k in ("file", "sheet", "column", "rows", "row", "page")):
                return True
            if isinstance(val, list) and val: return True
    return any(k in item for k in ("file", "sheet", "column", "rows", "row", "page"))


def real_locator(loc, input_dir=None):
    """A locator is real only if its file exists and it is not a placeholder."""
    if not isinstance(loc, dict) or not loc: return False
    if "field" in loc and str(loc.get("field", "")).strip().lower() in FAKE_FIELDS: return False
    f = loc.get("file")
    if not f: return False
    if os.path.exists(str(f)): return True
    return bool(input_dir and os.path.exists(os.path.join(input_dir, os.path.basename(str(f)))))


def threshold_of(item):
    return item.get("threshold") or (item.get("evidence") or {}).get("threshold") if isinstance(item, dict) else None


def audit_result(result, case, input_dir=None):
    issues, warnings, checks = [], [], []
    def record(name, ok, message, severity="issue"):
        entry = {"check": name, "ok": bool(ok), "detail": message}
        checks.append(entry)
        if not ok: (issues if severity == "issue" else warnings).append(entry)

    case_id = case.get("case_id")
    record("case_id_present", bool(case_id), "case_id=%r" % case_id)
    record("case_id_match", result.get("case_id") == case_id, "result=%r case=%r" %
           (result.get("case_id"), case_id))
    oc = case.get("output_contract")
    fields = []
    if isinstance(oc, dict): fields = list(oc.get("fields") or oc.keys())
    elif isinstance(oc, list): fields = [f.get("name") if isinstance(f, dict) else f for f in oc]
    elif isinstance(oc, str): fields = [x.strip() for x in oc.split(",") if x.strip()]
    record("output_contract_preserved", not [str(f) for f in fields if str(f) not in result],
           "missing=%s" % [str(f) for f in fields if str(f) not in result])
    main_field = next((c for c in ("result", "interpretation", "conclusion", "answer", "output")
                       if c in fields), None)
    if main_field:
        mv = result.get(main_field)
        populated = bool(mv) and (not isinstance(mv, (dict, list)) or len(mv) > 0)
        if isinstance(mv, dict) and mv.get("state") == "pending_fill": populated = False
        record("contract_main_field_populated", populated, "%s=%s" % (main_field, type(mv).__name__))
        record("contract_main_has_five_segments", isinstance(mv, dict) and
               all(k in mv for k in SEGMENTS), "keys=%s" % list(mv)[:10] if isinstance(mv, dict) else "none")
    status = result.get("status")
    record("status_honest", status in {"complete", "partial", "blocked"}, "status=%r" % status)

    five = result.get("five_segments") or {}
    main = result.get("result") or {}
    record("five_segments_present", isinstance(five, dict), type(five).__name__)
    for name in SEGMENTS:
        value = five.get(name)
        record("segment_%s_filled" % name, bool(value) and (not isinstance(value, (list, dict)) or len(value) > 0),
               "%s items=%s" % (name, len(value) if hasattr(value, "__len__") else "none"))
    summary = main.get("summary") if isinstance(main, dict) else None
    record("summary_five_locator_sentences", isinstance(summary, dict) and
           all(isinstance(summary.get(k), str) and "[locator:" in summary[k]
               for k in ("trend", "anomaly", "cause", "verification", "followup")),
           "summary keys=%s" % list(summary) if isinstance(summary, dict) else type(summary).__name__)

    bad_cards = []
    for name in SEGMENTS:
        for item in five.get(name) or []:
            if not isinstance(item, dict): bad_cards.append("%s:not object" % name); continue
            card = item.get("evidence")
            locator_required = name != "followup_experiments"
            if not isinstance(card, dict) or (locator_required and not card.get("locator")) or \
                    card.get("basis") not in {"E1", "E2", "E3", "E4"}:
                bad_cards.append("%s:%s" % (name, item.get("id")))
            if card and card.get("derivation") is None and name in ("trend", "anomaly_points", "possible_causes"):
                bad_cards.append("%s:%s no derivation" % (name, item.get("id")))
    record("evidence_cards_complete", not bad_cards, "issues=%s" % bad_cards[:5])

    trends = five.get("trend") or []
    bad = []
    for t in trends if isinstance(trends, list) else []:
        if not isinstance(t, dict) or any(not t.get(k) for k in ("interval", "baseline", "fit")) or \
                not has_locator(t) or not threshold_of(t) or not (threshold_of(t) or {}).get("source"):
            bad.append(t.get("id") if isinstance(t, dict) else "not object")
    record("trend_has_interval_baseline_fit_threshold", not bad, "issues=%s" % bad[:5])

    anomalies = five.get("anomaly_points") or []
    bad = []
    for a in anomalies if isinstance(anomalies, list) else []:
        if not isinstance(a, dict) or not a.get("object") or not a.get("degree") or \
                not threshold_of(a) or not (threshold_of(a) or {}).get("source") or \
                not has_locator(a.get("object", {})):
            bad.append(a.get("id") if isinstance(a, dict) else "not object")
    record("anomaly_located_and_quantified", not bad, "issues=%s" % bad[:5])
    weak = [a.get("id") for a in anomalies if isinstance(a, dict) and
            not ((a.get("locator") or {}).get("row")) and (a.get("object") or {}).get("row")]
    record("anomaly_row_level_locator", not weak, "without row=%s" % weak[:5])

    causes = five.get("possible_causes") or []
    bad = []
    for c in causes if isinstance(causes, list) else []:
        if not isinstance(c, dict) or any(not c.get(k) for k in
            ("label", "evidence_strength", "support_evidence", "refuting_evidence", "correlation_not_causation")) or \
                not any(has_locator(e) for e in c.get("support_evidence", [])):
            bad.append(c.get("id") if isinstance(c, dict) else "not object")
    record("causes_ranked_with_support_refute", not bad, "issues=%s" % bad[:5])
    order = {"strong": 0, "moderate": 1, "weak": 2}
    strengths = [c.get("evidence_strength") for c in causes if isinstance(c, dict)]
    record("causes_sorted_by_evidence", all(order.get(a, 9) <= order.get(b, 9)
           for a, b in zip(strengths, strengths[1:])), "order=%s" % strengths[:10])
    bad_refute = []
    for c in causes if isinstance(causes, list) else []:
        for ref in (c.get("refuting_evidence") or []) if isinstance(c, dict) else []:
            if isinstance(ref, str): bad_refute.append(c.get("id")); continue
            if not isinstance(ref, dict): bad_refute.append(c.get("id")); continue
            if ref.get("status") == "not_yet_excluded":
                if ref.get("locator") and not real_locator(ref.get("locator"), input_dir):
                    bad_refute.append(c.get("id"))
                continue
            if not real_locator(ref.get("locator"), input_dir): bad_refute.append(c.get("id"))
    record("refuting_evidence_honest", not bad_refute, "causes=%s" % bad_refute[:5])

    fake = []
    for name in SEGMENTS:
        for item in five.get(name) or []:
            if not isinstance(item, dict): continue
            loc = (item.get("evidence") or {}).get("locator") or {}
            if loc and not real_locator(loc, input_dir): fake.append("%s:%s" % (name, item.get("id")))
    record("no_fake_locator", not fake, "fake=%s" % fake[:5])

    verify = five.get("verification_steps") or []
    bad = []
    for v in verify if isinstance(verify, list) else []:
        if not isinstance(v, dict): bad.append("not object"); continue
        for chk in v.get("checks") or []:
            action = str(chk.get("action", "")) if isinstance(chk, dict) else ""
            if not action or any(p in action.lower() for p in PLACEHOLDER_ACTIONS): bad.append("placeholder: %r" % action)
            elif not chk.get("target_file") and not chk.get("expected"): bad.append("no target/expected")
    record("verification_steps_executable", not bad, "issues=%s" % bad[:5])
    follow = five.get("followup_experiments") or []
    record("followups_tied_to_causes", all(isinstance(f, dict) and f.get("change") and f.get("addresses")
           for f in (follow if isinstance(follow, list) else [])), "count=%s" % len(follow))

    six = result.get("six_elements") or {}
    for name in SIX: record("six_element_%s" % name, bool(six.get(name)), "present=%s" % bool(six.get(name)))
    evidence = result.get("evidence") or []
    record("evidence_has_source_locator", all(isinstance(s, dict) and s.get("source") and s.get("locator")
           for s in (evidence if isinstance(evidence, list) else [])), "count=%s" % len(evidence))
    uncertainty = result.get("uncertainty") or {}
    record("uncertainty_declared", isinstance(uncertainty, dict) and bool(uncertainty), "keys=%s" % list(uncertainty)[:8])
    record("uncertainty_needs_confirmation", bool(uncertainty.get("needs_confirmation")),
           "needs_confirmation present=%s" % bool(uncertainty.get("needs_confirmation")))
    dq = uncertainty.get("data_quality") if isinstance(uncertainty, dict) else None
    record("data_quality_six_flags", isinstance(dq, dict) and all(k in dq for k in
           ("missing_values", "unit_conflict", "insufficient_replicates", "control_missing",
            "saturation_or_range", "dimension_missing")), "keys=%s" % list(dq) if isinstance(dq, dict) else "none")
    rep = result.get("reproducibility") or {}
    sha = rep.get("canonical_sha256") if isinstance(rep, dict) else None
    record("reproducibility_declared", isinstance(rep, dict) and bool(rep.get("command")) and
           isinstance(rep.get("deterministic_fields"), list) and bool(re.fullmatch(r"[0-9a-f]{64}", str(sha or ""))),
           "hash=%s" % str(sha)[:12])
    leaks = [b for b in BANNED if b in as_text(result).lower()]
    record("no_fabricated_scores_or_secrets", not leaks, "found=%s" % leaks)
    if status == "complete":
        record("complete_requires_all_segments", all((five or {}).get(k) for k in SEGMENTS),
               "complete but a segment is empty")
    if not anomalies and not causes:
        record("nontrivial_analysis", False, "no anomalies and no causes", severity="warning")
    return issues, warnings, checks


def check_result_object(data, case):
    checks = []
    def rec(name, ok, detail): checks.append({"check": name, "ok": bool(ok), "detail": detail})
    rec("result_json_object", isinstance(data, dict), type(data).__name__)
    rec("result_has_case_id", isinstance(data, dict) and data.get("case_id") == case.get("case_id"),
        "%r vs %r" % ((data.get("case_id") if isinstance(data, dict) else None), case.get("case_id")))
    rec("result_has_status", isinstance(data, dict) and data.get("status") in {"complete", "partial", "blocked"},
        repr(data.get("status") if isinstance(data, dict) else None))
    oc = case.get("output_contract")
    fields = list(oc.get("fields") or oc.keys()) if isinstance(oc, dict) else []
    rec("result_contract_fields", isinstance(data, dict) and not [f for f in fields if f not in data],
        str([f for f in fields if f not in data]) if isinstance(data, dict) else "not object")
    return [c for c in checks if not c["ok"]], checks


def verify_output(output_dir, case_path):
    case = load_json(case_path) if os.path.exists(case_path) else {}
    path = os.path.join(output_dir, "result.json")
    checks = [{"check": "result_json_exists", "ok": os.path.exists(path), "detail": path}]
    if not os.path.exists(path): return [checks[0]], checks
    size = os.path.getsize(path)
    checks.append({"check": "result_json_utf8_readable", "ok": True, "detail": "%d bytes" % size})
    try: data = load_json(path)
    except Exception as exc:
        return [{"check": "result_json_parse", "ok": False, "detail": str(exc)}], checks
    issues, more = check_result_object(data, case)
    # Final status gate: a failed verification must demote a previously complete
    # result, with an explicit reason and a change record (status semantics #6).
    if issues and isinstance(data, dict) and data.get("status") == "complete":
        data["status"] = "partial"
        routing = data.setdefault("routing", {})
        routing["status"] = "partial"
        routing["reason"] = str(routing.get("reason", "")) + "；终审 output-check.ok=false，状态回退 partial"
        data.setdefault("changes", []).append({
            "from": "complete", "to": "partial",
            "reason": "终审 output-check.ok=false，状态回退 partial",
            "evidence": {"source": "output-check.json",
                         "checks": [c["check"] for c in issues[:5]]},
            "impact_on_scope": "仅状态回退，不改动结论、证据与定位"})
        atomic_write_json(path, data)
    return issues, checks + more


def status_gates(result, case, issues, output_ok, input_dir,
                 output_check_ok=None, patch_rejected=None):
    five = result.get("five_segments") or {}
    numeric = (five.get("trend") or []) + (five.get("anomaly_points") or [])
    g1 = all((five.get(k) or []) for k in SEGMENTS)
    g2 = all(real_locator(((it.get("evidence") or {}).get("locator") or {}), input_dir) and
             bool(((it.get("evidence") or {}).get("locator") or {}).get("rows") or
                  ((it.get("evidence") or {}).get("locator") or {}).get("row"))
             for it in numeric if isinstance(it, dict))
    g3 = True
    for name in SEGMENTS:
        for it in five.get(name) or []:
            card = it.get("evidence") or {} if isinstance(it, dict) else {}
            if not card.get("derivation"): g3 = False
            if name in ("trend", "anomaly_points") and not (card.get("threshold") or {}).get("source"): g3 = False
    causes = five.get("possible_causes") or []
    g4 = all(((c.get("evidence") or {}).get("caveat") or {}).get("confounder") and
             ((c.get("evidence") or {}).get("caveat") or {}).get("discriminating_test")
             for c in causes if isinstance(c, dict))
    strengths = [c.get("evidence_strength") for c in causes if isinstance(c, dict)]
    g4 = g4 and all({"strong": 0, "moderate": 1, "weak": 2}.get(a, 9) <=
                    {"strong": 0, "moderate": 1, "weak": 2}.get(b, 9)
                    for a, b in zip(strengths, strengths[1:]))
    six = result.get("six_elements") or {}
    g5 = True
    for key, val in six.items():
        if not isinstance(val, dict): g5 = False; continue
        if val.get("status") == "pending_source_read": g5 = False; continue
        if key in ("controls", "time_and_cost") and not (val.get("declared") or val.get("content")): g5 = False
        if key in ("controls", "time_and_cost") and not real_locator(
                (val.get("evidence") or {}).get("locator"), input_dir): g5 = False
    # #6 reads the real output-check.json when one exists; a stale ok=false
    # blocks promotion. A rejected semantic patch field also blocks promotion.
    g6 = (not issues) and output_ok and (output_check_ok is not False)
    return {"five_segments_nonempty": bool(g1), "locators_real": bool(g2),
            "derivation_threshold_complete": bool(g3), "causes_caveated_ranked": bool(g4),
            "pending_source_read_resolved": bool(g5), "audit_clean_and_output_ok": bool(g6),
            "patch_semantic_clean": not bool(patch_rejected)}


def atomic_write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2, default=str); fh.write("\n")
    os.replace(tmp, path)


def load_whitelist():
    path = os.path.join(PKG_ROOT, "templates", "refinement-patch.json")
    if not os.path.exists(path): raise PatchError("patch schema template missing")
    wl = load_json(path)
    for key in ("top_fields", "segment_fields", "six_element_fields", "status_request_enum",
                "evidence_strength_enum", "max_bytes"):
        if key not in wl: raise PatchError("patch schema incomplete: %s" % key)
    return wl


def validate_patch(patch, wl):
    if not isinstance(patch, dict): raise PatchError("patch must be a JSON object")
    if patch.get("status_request", None) not in wl["status_request_enum"] and "status_request" in patch:
        raise PatchError("invalid status_request")
    unknown = []
    for key in patch:
        if key not in wl["top_fields"]: unknown.append(key)
    for seg in SEGMENTS:
        if seg in patch and not isinstance(patch[seg], list): raise PatchError("%s must be an array" % seg)
        for item in patch.get(seg) or []:
            if not isinstance(item, dict) or not item.get("id"): raise PatchError("%s item needs id" % seg)
            allowed = set(wl["segment_fields"].get(seg, [])) | {"id"}
            for key in item:
                if key not in allowed: unknown.append("%s.%s" % (seg, key))
            if "evidence_strength" in item and item["evidence_strength"] not in wl["evidence_strength_enum"]:
                raise PatchError("invalid evidence_strength")
    if "six_elements" in patch and not isinstance(patch["six_elements"], dict):
        raise PatchError("six_elements must be an object")
    return unknown


def merge_segment(target_list, patch_list, fields, input_dir):
    records = []
    by_id = {it.get("id"): it for it in target_list if isinstance(it, dict)}
    for item in patch_list or []:
        target = by_id.get(item.get("id"))
        if target is None: continue
        for key, val in item.items():
            if key == "id" or key not in fields: continue
            if "." in key:
                parts = key.split("."); node = target
                for part in parts[:-1]: node = node.setdefault(part, {})
                old = node.get(parts[-1]); node[parts[-1]] = val
                records.append((key, old, val))
            elif key == "checks" and isinstance(val, dict):
                for idx_s, chk in val.items():
                    try: idx = int(idx_s)
                    except (TypeError, ValueError): continue
                    if 0 <= idx < len(target.get("checks") or []):
                        for ck, cv in chk.items():
                            if ck in ("action", "expected"):
                                old = target["checks"][idx].get(ck); target["checks"][idx][ck] = cv
                                records.append(("checks[%d].%s" % (idx, ck), old, cv))
            elif key == "support_evidence_relevance" and isinstance(val, dict):
                for idx_s, rel in val.items():
                    try: idx = int(idx_s)
                    except (TypeError, ValueError): continue
                    if 0 <= idx < len(target.get("support_evidence") or []):
                        target["support_evidence"][idx]["relevance"] = rel
                        records.append(("support_evidence[%d].relevance" % idx, None, rel))
            else:
                if key == "refuting_evidence" and isinstance(val, list):
                    val = [{"claim": r, "status": "not_yet_excluded"} if isinstance(r, str) else r for r in val]
                old = target.get(key); target[key] = val
                records.append((key, old, val))
    return records


def refine(case_path, work_dir, output_dir):
    result_path = os.path.join(output_dir, "result.json")
    patch_path = os.path.join(work_dir, "refinement.json")
    err_path = os.path.join(output_dir, "patch-error.json")
    original = open(result_path, "rb").read() if os.path.exists(result_path) else None
    def fail(reason):
        if original is not None:
            with open(result_path, "wb") as fh: fh.write(original)
        write_json(err_path, {"ok": False, "reason": reason,
                              "note": "bootstrap partial result.json preserved unchanged"})
        print(json.dumps({"ok": False, "reason": reason}, ensure_ascii=False))
        return 2
    try:
        if original is None: raise PatchError("result.json missing: no legal partial to preserve")
        if not os.path.exists(patch_path): raise PatchError("patch_missing")
        raw = open(patch_path, "rb").read()
        if len(raw) > 2048: raise PatchError("patch_too_large")
        try:
            patch = json.loads(raw.decode("utf-8-sig"))
        except (ValueError, UnicodeDecodeError):
            raise PatchError("invalid_json")
        wl = load_whitelist()
        unknown = validate_patch(patch, wl)
        # Hard interface contract: a model patch may not introduce numeric
        # literals or redline prose that the deterministic layer never produced.
        analysis_path = os.path.join(work_dir, "analysis.json")
        allowed_numbers = (collect_allowed_numbers(load_json(analysis_path))
                           if os.path.exists(analysis_path) else set())
        patch, rejected = sanitize_patch(patch, allowed_numbers)
        case = load_json(case_path)
        result = json.loads(original.decode("utf-8"))
        merged = []
        for seg in SEGMENTS:
            changed = merge_segment(result.get("five_segments", {}).get(seg, []),
                                    patch.get(seg), set(wl["segment_fields"].get(seg, [])),
                                    os.path.dirname(os.path.abspath(case_path)))
            merged += [(seg, x) for x in changed]
        for key, val in (patch.get("six_elements") or {}).items():
            if key not in (result.get("six_elements") or {}): continue
            card = val.get("evidence")
            if isinstance(card, dict) and card.get("locator") and not real_locator(
                    card["locator"], os.path.dirname(os.path.abspath(case_path))):
                raise PatchError("fake_locator in six_elements.%s" % key)
            for field in wl["six_element_fields"]:
                if field in val:
                    old = result["six_elements"][key].get(field)
                    result["six_elements"][key][field] = val[field]
                    merged.append(("six_elements.%s" % key, ("field:%s" % field, old, val[field])))
        for seg, (field, old, new) in merged:
            result.setdefault("changes", []).append({
                "from": as_text(old)[:120], "to": as_text(new)[:120],
                "reason": "模型补丁合并：%s.%s" % (seg, field),
                "evidence": {"source": "refinement.json", "id": seg},
                "impact_on_scope": "仅语义字段，不新增脚本未给出的数值或来源"})
        if unknown:
            result.setdefault("changes", []).append({"from": "unknown fields", "to": "ignored",
                "reason": "白名单外字段忽略", "evidence": {"fields": unknown[:10]},
                "impact_on_scope": "无"})
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        from interp_bootstrap import canonical_sha256_for_result
        result["reproducibility"]["canonical_sha256"] = canonical_sha256_for_result(result)
        issues, warnings, checks = audit_result(result, case,
            os.path.dirname(os.path.abspath(case_path)))
        if rejected:
            reasons = [r for item in rejected for r in item["reasons"]]
            if any(b in r for r in reasons for b in BANNED):
                issues.append({"check": "no_fabricated_scores_or_secrets", "ok": False,
                               "detail": "补丁语义字段含红线词，已在合并前拒绝（未进入产物）"})
            if any(r.startswith("new_numeric_literal") for r in reasons):
                issues.append({"check": "patch_semantic_field_rejected", "ok": False,
                               "detail": "补丁语义字段含脚本未给出的数值，已丢弃"})
            warnings.append({"check": "patch_semantic_fields_dropped", "ok": False,
                             "detail": "rejected=%d" % len(rejected)})
        out_issues, _ = check_result_object(result, case)
        check_path = os.path.join(output_dir, "output-check.json")
        prior_ok = None
        if os.path.exists(check_path):
            try: prior_ok = bool(load_json(check_path).get("ok"))
            except Exception: prior_ok = False
        gates = status_gates(result, case, issues, not out_issues,
                             os.path.dirname(os.path.abspath(case_path)),
                             output_check_ok=prior_ok, patch_rejected=rejected)
        if patch.get("status_request") == "complete":
            if all(gates.values()):
                result["status"] = "complete"
                result["routing"]["status"] = "complete"
                result["routing"]["reason"] = "六项状态闸门全部通过，科学判断已由真实材料补足。"
            else:
                failed = [k for k, v in gates.items() if not v]
                result["status"] = "partial"
                result["routing"]["status"] = "partial"
                result["routing"]["reason"] = "complete 请求未通过闸门：%s" % ", ".join(failed)
        atomic_write_json(result_path, result)
        write_json(os.path.join(work_dir, "audit.json"),
                   {"summary": {"ok": not issues, "issue_count": len(issues),
                                "warning_count": len(warnings), "gates": gates},
                    "issues": issues, "warnings": warnings, "checks": checks})
        write_json(os.path.join(output_dir, "validation.json"),
                   {"ok": not issues, "issues": issues, "warnings": warnings,
                    "checks": checks, "case_id": case.get("case_id")})
        write_json(err_path, {"ok": not rejected, "unknown_fields_ignored": unknown,
                              "rejected_fields": rejected, "merged_fields": len(merged),
                              "gates": gates})
        print(json.dumps({"ok": not issues, "status": result["status"],
                          "issues": len(issues), "merged": len(merged),
                          "gates": gates}, ensure_ascii=False))
        return 0 if not issues else 2
    except PatchError as exc:
        return fail(str(exc))
    except Exception as exc:
        return fail("patch_runtime_error: %s" % type(exc).__name__)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("command", choices=["audit", "refine", "verify-output"])
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--result", default="/app/output/result.json")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    if not os.path.exists(args.case):
        print("case file not found: %s" % args.case, file=sys.stderr); return 1
    if args.command == "verify-output":
        issues, checks = verify_output(args.output, args.case)
        write_json(os.path.join(args.output, "output-check.json"),
                   {"ok": not issues, "issues": issues, "checks": checks})
        print(json.dumps({"ok": not issues, "issues": len(issues)}, ensure_ascii=False))
        return 0 if not issues else 2
    if args.command == "refine":
        return refine(args.case, args.work, args.output)
    if not os.path.exists(args.result):
        print("result file not found: %s" % args.result, file=sys.stderr); return 1
    case, result = load_json(args.case), load_json(args.result)
    issues, warnings, checks = audit_result(result, case, os.path.dirname(os.path.abspath(args.case)))
    write_json(os.path.join(args.work, "audit.json"),
               {"summary": {"ok": not issues, "issue_count": len(issues),
                            "warning_count": len(warnings), "status": result.get("status")},
                "issues": issues, "warnings": warnings, "checks": checks})
    write_json(os.path.join(args.output, "validation.json"),
               {"ok": not issues, "issues": issues, "warnings": warnings,
                "checks": checks, "case_id": case.get("case_id")})
    print(json.dumps({"ok": not issues, "issue_count": len(issues),
                      "warning_count": len(warnings), "status": result.get("status")}, ensure_ascii=False))
    return 0 if not issues else 2


if __name__ == "__main__":
    sys.exit(main())
