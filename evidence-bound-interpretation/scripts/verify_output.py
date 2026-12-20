#!/usr/bin/env python3
"""verify_output.py - step 4: READ-ONLY structural check of result.json.

This script opens result.json for reading only. It writes ONLY output-check.json.
It never downgrades a model status: no branch converts complete to partial or
blocked. Placeholder hits and unmatched numbers are warnings (candidate signals)
for QA; the model decides how to revise in a later turn.
"""
import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

VALID_STATUS = ("complete", "partial", "blocked")
SEGMENT_NAMES = ("trend", "anomaly_points", "possible_causes",
                 "verification_steps", "followup_experiments")
UNCERTAINTY_KEYS = ("unresolved", "assumptions", "needs_confirmation",
                    "conflicts", "limitations")
PLACEHOLDER_RE = re.compile(
    r"检查数据质量|进一步分析|待分析|待补充|待确认|略$|\bTBD\b|\bTODO\b|略过|暂无分析"
)
DECIMAL_RE = re.compile(r"-?\d+\.\d+")


def write_json(path, obj):
    """Atomic deterministic write of the check file only."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    fd, tmp = tempfile.mkstemp(prefix=".check-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def read_json(path):
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def add(issues, severity, code, where, note):
    issues.append({"code": code, "severity": severity, "where": where, "note": note})


def is_nonempty(value):
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict, tuple)):
        return len(value) > 0
    return True


def threshold_source(item):
    threshold = item.get("threshold")
    if isinstance(threshold, dict):
        return threshold.get("source")
    if isinstance(threshold, str):
        return threshold
    return item.get("threshold_source")


def collect_segments(result):
    """Return (chosen_container, alias_present_flags)."""
    direct = result.get("result")
    alias = result.get("five_segments")
    direct_ok = isinstance(direct, dict) and any(k in direct for k in SEGMENT_NAMES)
    alias_ok = isinstance(alias, dict) and any(k in alias for k in SEGMENT_NAMES)
    if direct_ok:
        return direct, (direct_ok, alias_ok)
    if alias_ok:
        return alias, (direct_ok, alias_ok)
    return {}, (direct_ok, alias_ok)


def check_files_in_item(item, where, input_dir, issues):
    """Locators must point to real material files."""
    keys = ("file", "source", "target_file")
    for key in keys:
        value = item.get(key)
        if not isinstance(value, str) or not value.strip():
            continue
        candidate = Path(value)
        exists = candidate.exists()
        if not exists and not candidate.is_absolute():
            exists = (input_dir / candidate.name).exists()
        if not exists:
            add(issues, "error", "E-LOCATOR-FILE-NOT-FOUND", where + "." + key,
                "locator file does not exist: " + value)


def check_four_elements(segments, status, issues):
    """Check applicable evidence elements. Severity follows model status."""
    level = "error" if status == "complete" else "warning"

    def need(cond, code, where, note):
        if not cond:
            add(issues, level, code, where, note)

    for idx, item in enumerate(segments.get("trend", []) or []):
        where = "result.trend[" + str(idx) + "]"
        need(is_nonempty(item.get("locator")), "E-EVIDENCE-LOCATOR", where, "locator required")
        need(is_nonempty(threshold_source(item)), "E-THRESHOLD-SOURCE", where, "threshold.source required")
        need(is_nonempty(item.get("derivation")), "E-DERIVATION", where, "derivation required")
        check_files_in_item(item, where, INPUT_DIR_GLOBAL, issues)

    for idx, item in enumerate(segments.get("anomaly_points", []) or []):
        where = "result.anomaly_points[" + str(idx) + "]"
        need(is_nonempty(item.get("locator")), "E-EVIDENCE-LOCATOR", where, "locator required")
        need(is_nonempty(threshold_source(item)), "E-THRESHOLD-SOURCE", where, "threshold.source required")
        need(is_nonempty(item.get("derivation")), "E-DERIVATION", where, "derivation required")
        need(is_nonempty(item.get("caveat")), "E-CAVEAT", where, "caveat required for anomaly")
        check_files_in_item({"file": (item.get("object") or {}).get("file")},
                            where + ".object", INPUT_DIR_GLOBAL, issues)
        check_files_in_item(item, where, INPUT_DIR_GLOBAL, issues)

    for idx, item in enumerate(segments.get("possible_causes", []) or []):
        where = "result.possible_causes[" + str(idx) + "]"
        need(is_nonempty(item.get("support_evidence")), "E-SUPPORT-EVIDENCE", where, "support_evidence required")
        need(is_nonempty(item.get("refuting_evidence")), "E-REFUTING-EVIDENCE", where, "refuting_evidence required")
        need(is_nonempty(item.get("caveat")), "E-CAVEAT", where, "caveat required for cause")
        need(is_nonempty(item.get("discriminating_experiment")),
             "E-DISCRIMINATING-EXPERIMENT", where, "discriminating_experiment required")
        need(is_nonempty(item.get("correlation_not_causation")),
             "E-CORRELATION-CAUSATION", where, "correlation_not_causation statement required")
        for group in ("support_evidence", "refuting_evidence"):
            for j, ev in enumerate(item.get(group, []) or []):
                sub = where + "." + group + "[" + str(j) + "]"
                if not is_nonempty(ev.get("locator")) and ev.get("status") != "not_yet_excluded":
                    add(issues, "warning", "W-EVIDENCE-UNLOCATED", sub,
                        "evidence has neither locator nor not_yet_excluded status")
                check_files_in_item(ev, sub, INPUT_DIR_GLOBAL, issues)

    for idx, item in enumerate(segments.get("verification_steps", []) or []):
        where = "result.verification_steps[" + str(idx) + "]"
        checks = item.get("checks") or []
        need(is_nonempty(checks), "E-VERIFY-CHECKS", where, "at least one check required")
        for j, chk in enumerate(checks):
            sub = where + ".checks[" + str(j) + "]"
            for key in ("action", "target_file", "expected", "confirm_criteria", "refute_criteria"):
                need(is_nonempty(chk.get(key)), "E-VERIFY-FIELD", sub, key + " required")
            check_files_in_item(chk, sub, INPUT_DIR_GLOBAL, issues)

    for idx, item in enumerate(segments.get("followup_experiments", []) or []):
        where = "result.followup_experiments[" + str(idx) + "]"
        need(is_nonempty(item.get("addresses")), "E-FOLLOWUP-ADDRESSES", where, "addresses required")
        need(is_nonempty(item.get("change")), "E-FOLLOWUP-CHANGE", where, "change required")
        need(is_nonempty(item.get("expected")), "E-FOLLOWUP-EXPECTED", where, "expected required")


def soft_checks(result, segments, issues):
    """Candidate signals only: never change status, never fail hard."""
    dump = json.dumps(segments, ensure_ascii=False, sort_keys=True)
    if PLACEHOLDER_RE.search(dump):
        add(issues, "warning", "W-PLACEHOLDER-PHRASE", "result.five_segments",
            "placeholder phrase candidate; QA decides")
    numbers = set(DECIMAL_RE.findall(dump))
    if numbers:
        for seg_name in SEGMENT_NAMES:
            for idx, item in enumerate(segments.get(seg_name, []) or []):
                claim = item.get("claim")
                if not isinstance(claim, str):
                    continue
                for number in DECIMAL_RE.findall(claim):
                    if number not in LEDGER_NUMBERS_GLOBAL:
                        add(issues, "warning", "W-UNVERIFIED-NUMBER",
                            "result." + seg_name + "[" + str(idx) + "].claim",
                            "number not found in fact ledger: " + number + " (manual check)")
    if not is_nonempty(result.get("change_record")):
        add(issues, "warning", "W-CHANGE-RECORD", "change_record", "change_record missing")
    if not is_nonempty(result.get("six_elements")):
        add(issues, "warning", "W-SIX-ELEMENTS", "six_elements", "six_elements missing or empty")
    uncertainty = result.get("uncertainty")
    if isinstance(uncertainty, dict):
        for key in UNCERTAINTY_KEYS:
            if key not in uncertainty:
                add(issues, "warning", "W-UNCERTAINTY-KEY", "uncertainty." + key, "key missing")
    else:
        add(issues, "warning", "W-UNCERTAINTY", "uncertainty", "uncertainty must be an object")
    for idx, ev in enumerate(result.get("evidence", []) or []):
        for key in ("source", "locator", "kind", "version"):
            if not is_nonempty(ev.get(key)):
                add(issues, "warning", "W-EVIDENCE-FIELD", "evidence[" + str(idx) + "]." + key,
                    "evidence field missing")


def check_locator_rows(segments, issues):
    for seg_name in SEGMENT_NAMES:
        for idx, item in enumerate(segments.get(seg_name, []) or []):
            locator = item.get("locator") or (item.get("object") if seg_name == "anomaly_points" else None)
            if not isinstance(locator, dict):
                continue
            row = locator.get("row")
            if not isinstance(row, int):
                continue
            key = (str(locator.get("file", "")), str(locator.get("sheet", "")), str(locator.get("column", "")))
            bound = LEDGER_ROWS_GLOBAL.get(key)
            if bound is not None and row > bound:
                add(issues, "warning", "W-LOCATOR-ROW-OOB",
                    "result." + seg_name + "[" + str(idx) + "].locator.row",
                    "row exceeds ledger range " + str(bound))


def main(argv=None):
    global INPUT_DIR_GLOBAL, LEDGER_NUMBERS_GLOBAL, LEDGER_ROWS_GLOBAL
    parser = argparse.ArgumentParser(description="READ-ONLY structural check of result.json.")
    parser.add_argument("--case", required=True)
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--result", default=None, help="override result.json path")
    parser.add_argument("--check", default=None, help="override output-check.json path")
    args = parser.parse_args(argv)

    case_path = Path(args.case)
    result_path = Path(args.result) if args.result else Path(args.output) / "result.json"
    check_path = Path(args.check) if args.check else Path(args.output) / "output-check.json"
    ledger_path = Path(args.work) / "fact-ledger.json"
    INPUT_DIR_GLOBAL = Path(args.input_dir)

    # READ-ONLY: result.json is read here and nowhere else is it opened for writing.
    try:
        result = read_json(result_path)
    except Exception as exc:
        sys.stderr.write("verify_output: cannot read result.json: " + str(exc) + "\n")
        return 1
    if not isinstance(result, dict):
        sys.stderr.write("verify_output: result.json must be a JSON object\n")
        return 1
    try:
        case_data = read_json(case_path)
        case_id = case_data.get("case_id")
        fields = list(case_data.get("output_contract", {}).get("fields", []))
    except Exception as exc:
        sys.stderr.write("verify_output: cannot read case.json: " + str(exc) + "\n")
        return 1

    LEDGER_NUMBERS_GLOBAL = set()
    LEDGER_ROWS_GLOBAL = {}
    if ledger_path.exists():
        try:
            ledger = read_json(ledger_path)
            ledger_text = json.dumps(ledger, ensure_ascii=False, sort_keys=True)
            LEDGER_NUMBERS_GLOBAL = set(DECIMAL_RE.findall(ledger_text))
            for col in ledger.get("columns", []):
                loc = col.get("location", {})
                key = (str(loc.get("file", "")), str(loc.get("sheet", "")), str(loc.get("column", "")))
                LEDGER_ROWS_GLOBAL[key] = loc.get("row_span", [0, 0])[-1]
        except Exception:
            LEDGER_NUMBERS_GLOBAL = set()
            LEDGER_ROWS_GLOBAL = {}

    issues = []
    status = result.get("status")
    if result.get("case_id") != case_id:
        add(issues, "error", "E-CASE-ID", "case_id", "case_id differs from case.json")
    if status not in VALID_STATUS:
        add(issues, "error", "E-STATUS-ENUM", "status", "status must be complete, partial or blocked")
    for field in fields:
        if field not in result:
            add(issues, "error", "E-CONTRACT-FIELD", field, "output_contract field missing")

    segments, flags = collect_segments(result)
    segment_level = "error" if status == "complete" else "warning"
    for name in SEGMENT_NAMES:
        if not is_nonempty(segments.get(name)):
            add(issues, segment_level, "E-SEGMENT-EMPTY", "result." + name, "segment missing or empty")
    if flags[0] and flags[1]:
        direct = result.get("result", {})
        alias = result.get("five_segments", {})
        if json.dumps(direct, ensure_ascii=False, sort_keys=True) != json.dumps(alias, ensure_ascii=False, sort_keys=True):
            add(issues, "warning", "W-ALIAS-DIVERGENCE", "five_segments",
                "result and five_segments differ; QA decides")

    check_four_elements(segments, status, issues)
    check_locator_rows(segments, issues)
    soft_checks(result, segments, issues)

    errors = sum(1 for i in issues if i["severity"] == "error")
    warnings = sum(1 for i in issues if i["severity"] == "warning")
    check = {
        "ok": errors == 0,
        "status_preserved": True,
        "issues": issues,
        "stats": {
            "case_id": case_id,
            "status_before": status,
            "status_after": status,
            "contract_fields_checked": len(fields),
            "segments_found": [n for n in SEGMENT_NAMES if is_nonempty(segments.get(n))],
            "alias_present": list(flags),
            "errors": errors,
            "warnings": warnings,
            "ledger_available": ledger_path.exists(),
        },
    }
    write_json(check_path, check)
    return 0 if errors == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
