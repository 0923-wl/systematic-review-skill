#!/usr/bin/env python3
"""Deterministic bootstrap for experimental-result interpretation.

Reads real case/data files, computes reproducible evidence, writes an early
contract-complete result.json. Standard library only; no fabricated data,
case names or self-rated scores. Paths are absolute CLI args; resources
are resolved relative to this file (see interp_core.py for the parse layer).
"""
from __future__ import annotations
import argparse, hashlib, json, math, os, re, sys, statistics
from collections import Counter, defaultdict
from interp_core import (DEFAULT_MAD_Z, DEFAULT_IQR_K, MIN_POINTS, RULES_REF, clamp_inputs,
                         ev_card, load_json, write_json, safe_num, column_role, robust_stats,
                         linear_fit, change_point, plateau, iqr_bounds, thr, read_delimited,
                         xlsx_shared_strings, xlsx_sheets, read_xlsx, read_json_data,
                         discover_input_files, parse_data_files)
SCRIPT_NAME = "interp_bootstrap.py"
SEGMENT_KEYS = ("trend", "anomaly_points", "possible_causes", "verification_steps", "followup_experiments")

# ---- thresholds: applied, not merely recorded ------------------------------

def resolve_thresholds(case, cli_mad_z, cli_iqr_k):
    found, observed = {"mad_z": [], "iqr_k": []}, []
    def walk(obj, path=""):
        if isinstance(obj, dict):
            for k, v in obj.items(): walk(v, "%s.%s" % (path, k) if path else str(k))
        elif isinstance(obj, list):
            for i, v in enumerate(obj): walk(v, "%s[%d]" % (path, i))
        elif isinstance(obj, (int, float)) and not isinstance(obj, bool):
            key = path.lower().replace("-", "_")
            if any(h in key for h in ("threshold", "cutoff", "zscore", "z_score", "sigma", "iqr")):
                observed.append({"field": path, "value": obj})
                if "iqr" in key: found["iqr_k"].append((float(obj), path))
                elif "mad" in key or "z" in key: found["mad_z"].append((float(obj), path))
    walk(case)
    mad_z, iqr_k, applied = cli_mad_z, cli_iqr_k, []
    if found["mad_z"]:
        val, path = found["mad_z"][0]
        if 0 < val <= 20: mad_z, applied = val, applied + [path]
    if found["iqr_k"]:
        val, path = found["iqr_k"][0]
        if 0 < val <= 10: iqr_k, applied = val, applied + [path]
    return {"source": "case_provided" if applied else "default_rule", "mad_z": mad_z,
            "iqr_k": iqr_k, "observed_keys": observed, "applied_from": applied,
            "reference": "%s#2" % RULES_REF}


# ---- analysis ---------------------------------------------------------------

def analyse_column(table, col, rows, mad_z, iqr_k):
    nums = [safe_num(r.get(col, "")) for r in rows]
    present = [v for v in nums if v is not None]
    stats = robust_stats(present)
    if stats is None or stats["n"] < 3: return None
    letters = (rows[0].get("__col_letters") or {}) if rows else {}
    loc = {"file": table["file"], "sheet": table.get("sheet"), "column": col,
           "rows": [r.get("__row") for r in rows]}
    if letters.get(col): loc["column_letter"] = letters[col]
    out = {"file": table["file"], "sheet": table.get("sheet"), "column": col,
           "role": column_role(col), "stats": stats, "locator": loc,
           "missing_count": len(nums) - len(present), "threshold": thr(mad_z, "default_rule", "2")}
    if stats["n"] >= MIN_POINTS:
        fit = linear_fit(nums)
        if fit:
            direction = "plateau" if abs(fit["slope_per_step"]) <= 0.1 * (stats["mad"] or 1e-12) else \
                        ("increasing" if fit["slope_per_step"] > 0 else "decreasing")
            fit["direction"] = direction
            fit["magnitude_over_mad"] = abs(fit["total_change"]) / (stats["mad"] or 1e-12)
            if change_point(nums): fit["change_point"] = change_point(nums)
            if plateau(nums, fit): fit["plateau"] = plateau(nums, fit)
            out["trend"] = fit
    bounds = iqr_bounds(present, iqr_k)
    sigma = stats["mad"] or stats["sd"] or 1e-12
    anomalies = []
    for idx, value in enumerate(nums):
        if value is None: continue
        z = (value - stats["median"]) / sigma
        flags = []
        if abs(z) >= mad_z: flags.append("robust_z>=%.2f" % mad_z)
        if bounds and (value < bounds[0] or value > bounds[1]): flags.append("outside_IQR*%.2f" % iqr_k)
        if flags:
            anomalies.append({"row": rows[idx].get("__row"), "value": value, "robust_z": round(z, 4),
                              "deviation_from_median": value - stats["median"],
                              "relative_deviation": (value - stats["median"]) / (abs(stats["median"]) or 1e-12),
                              "flags": flags,
                              "context": {k: v for k, v in rows[idx].items()
                                          if k != "__row" and column_role(k) == "group"}})
    out["anomalies"] = anomalies
    return out


def detect_group_columns(rows):
    """Structural grouping-factor detection: low-cardinality non-numeric columns."""
    if not rows: return []
    out = []
    for key in rows[0]:
        if key.startswith("__"): continue
        vals = [str(r.get(key, "")).strip() for r in rows[:200]]
        vals = [v for v in vals if v]
        if vals and 2 <= len(set(vals)) <= max(12, len(vals) // 2) and \
                all(safe_num(v) is None for v in vals): out.append(key)
    return out


def group_analysis(table, rows, group_cols, value_cols, mad_z):
    out = []
    for gcol in group_cols:
        buckets = defaultdict(list)
        for r in rows:
            key = str(r.get(gcol, "")).strip()
            if key and key.lower() not in {"nan", "none"}: buckets[key].append(r)
        if len(buckets) < 2: continue
        summaries, shifts = [], []
        for key, group_rows in buckets.items():
            per_value = {}
            for vcol in value_cols:
                vals = [v for v in (safe_num(r.get(vcol)) for r in group_rows) if v is not None]
                if len(vals) >= 2:
                    s = robust_stats(vals)
                    per_value[vcol] = {"median": s["median"], "n": s["n"], "mad": s["mad"],
                                       "min": s["min"], "max": s["max"]}
            if per_value:
                summaries.append({"group_value": key, "n_rows": len(group_rows), "values": per_value,
                                  "locator": {"file": table["file"], "sheet": table.get("sheet"),
                                              "column": gcol, "group_value": key}})
        overall = {}
        for vcol in value_cols:
            vals = [v for v in (safe_num(r.get(vcol)) for r in rows) if v is not None]
            if len(vals) >= 4: overall[vcol] = robust_stats(vals)["median"]
        for summary in summaries:
            for vcol, s in summary["values"].items():
                base = overall.get(vcol)
                if base is None: continue
                shift, scale = s["median"] - base, s["mad"] or 1e-12
                if abs(shift) >= mad_z * scale:
                    shifts.append({"group_column": gcol, "group_value": summary["group_value"],
                                   "value_column": vcol, "group_median": s["median"],
                                   "overall_median": base, "shift": shift,
                                   "shift_in_group_mad": shift / scale, "locator": summary["locator"]})
        if shifts:
            out.append({"group_column": gcol, "shifts": shifts,
                        "locator": {"file": table["file"], "sheet": table.get("sheet"), "column": gcol}})
    return out


def paired_comparison(tables, mad_z):
    """Two grouping factors x one numeric measure: candidate signal, not verdict."""
    out = []
    for t in tables:
        rows = t["rows"]
        if not rows: continue
        group_cols = detect_group_columns(rows)
        if len(group_cols) < 2: continue
        value_cols = [k for k in rows[0] if not k.startswith("__") and k not in group_cols and
                      any(safe_num(r.get(k)) is not None for r in rows[:200])]
        fa, fb = group_cols[0], group_cols[1]
        for vcol in value_cols:
            strata = defaultdict(lambda: defaultdict(list))
            for r in rows:
                a, b, v = str(r.get(fa, "")).strip(), str(r.get(fb, "")).strip(), safe_num(r.get(vcol))
                if a and b and v is not None: strata[a][b].append(v)
            if len(strata) < 2: continue
            levels = sorted({b for per in strata.values() for b in per})
            if len(levels) != 2: continue
            hi, lo, diffs = levels[1], levels[0], []
            for a, per in sorted(strata.items()):
                if hi not in per or lo not in per: continue
                dh, dl = statistics.fmean(per[hi]), statistics.fmean(per[lo])
                diffs.append({"stratum": a, "high_level": hi, "low_level": lo, "high_mean": dh,
                              "low_mean": dl, "difference": dh - dl, "n_high": len(per[hi]),
                              "n_low": len(per[lo]),
                              "locator": {"file": t["file"], "sheet": t.get("sheet"),
                                          "column": vcol, fa: a}})
            if len(diffs) < 2: continue
            dvals = [d["difference"] for d in diffs]
            pos = sum(1 for d in dvals if d > 0)
            med = statistics.median(dvals)
            sigma = 1.4826 * statistics.median([abs(d - med) for d in dvals]) or 1e-12
            out.append({"measure": vcol, "factor_a": fa, "factor_b": fb, "levels": levels,
                        "n_strata": len(diffs), "median_difference": med,
                        "direction_consistency": max(pos, len(dvals) - pos) / len(dvals),
                        "direction": "consistent_positive" if pos == len(dvals) else
                                     ("consistent_negative" if pos == 0 else "mixed"),
                        "per_stratum": diffs,
                        "deviant_strata": [d["stratum"] for d in diffs
                                           if abs(d["difference"] - med) >= mad_z * sigma],
                        "threshold": thr(mad_z, "default_rule", "5"),
                        "locator": {"file": t["file"], "sheet": t.get("sheet"), "column": vcol}})
    return out


def build_cause_candidates(columns, group_shifts, thresholds):
    candidates = []
    def add(cid, label, strength, support, refute, testability, caveat, locator, rule, inputs, result):
        candidates.append({"id": cid, "label": label, "evidence_strength": strength,
                           "support_evidence": support,
                           "refuting_evidence": [{"claim": r, "status": "not_yet_excluded"}
                                                 if isinstance(r, str) else r for r in refute],
                           "testability": testability, "correlation_not_causation": caveat["confounder"],
                           "status": "candidate_needs_verification",
                           "evidence": ev_card(locator, rule=rule, inputs=inputs, result=result,
                                               threshold=thr(thresholds["mad_z"],
                                                             thresholds["source"], "3"), caveat=caveat)})
    for col in columns:
        anomalies = col.get("anomalies", [])
        if not anomalies: continue
        loc = col["locator"]
        if col.get("role") == "order" or any(h in str(col["column"]).lower()
                                             for h in ("time", "cycle", "step", "时间", "序号")):
            trend = col.get("trend", {})
            if trend.get("direction") in {"increasing", "decreasing"} and trend.get("r2", 0) >= 0.5:
                add("drift-%s" % col["column"], "顺序相关漂移", "moderate",
                    [{"claim": "指标随观测顺序单调变化", "locator": loc, "value": trend["slope_per_step"]}],
                    ["未核对预热、环境漂移或样本排列顺序"], "high",
                    {"confounder": "顺序相关不等于设备漂移；需时间配对对照排除样本排序混杂。",
                     "discriminating_test": "在相同时间点交换样本顺序后重测，检验斜率是否保持。"},
                    loc, "linear_fit(y~index)", clamp_inputs(loc["rows"], []),
                    {"slope": trend["slope_per_step"], "r2": trend["r2"]})
        sat = [a for a in anomalies if a["value"] in (col["stats"]["max"], col["stats"]["min"])]
        if len(sat) >= 2:
            add("saturation-%s" % col["column"], "量程饱和或截断", "moderate",
                [{"claim": "异常值位于列端点", "locator": loc, "rows": [a["row"] for a in sat]}],
                ["未取得仪器量程与原始未截断信号"], "high",
                {"confounder": "端点聚集也可能来自真实极值，需仪器日志确认。",
                 "discriminating_test": "调整量程后重测同一对象，观察端点聚集是否消失。"},
                loc, "count(value in {min,max})", clamp_inputs([a["row"] for a in sat], []),
                {"endpoint_count": len(sat)})
        def is_pow10(s):
            try:
                ratio = abs(s["group_median"]) / (abs(s["overall_median"]) or 1e-12)
                exponent = math.log10(ratio)
                return abs(exponent - round(exponent)) < 0.08 and abs(round(exponent)) >= 1
            except (ValueError, TypeError, KeyError, ZeroDivisionError, OverflowError): return False
        ratios = [s for gs in group_shifts for s in gs["shifts"]
                  if is_pow10(s) and s.get("value_column") == col["column"]]
        if ratios:
            add("scale-%s" % col["column"], "单位或换算因子不一致", "moderate",
                [{"claim": "组间中位数相差约 10 的整数次幂", "locator": loc,
                  "groups": [s.get("group_value") for s in ratios]}],
                ["尚未读取原始单位字段与单位换算记录"], "high",
                {"confounder": "比例关系提示单位问题，但不能替代单位字段核对。",
                 "discriminating_test": "读取原始单位字段并统一单位后重算组间差异。"},
                loc, "log10(abs(group_median)/abs(overall_median))",
                clamp_inputs([s.get("group_value") for s in ratios], []),
                {"shifts": [s["shift"] for s in ratios]})
        add("random-noise-%s" % col["column"], "正常波动被误判",
            "weak" if len(anomalies) < 3 else "moderate",
            [{"claim": "异常点数量与稳健阈值判定", "locator": loc, "count": len(anomalies),
              "threshold": col["threshold"]}], ["未确认技术重复数是否足够估计自然波动"], "medium",
            {"confounder": "稳健阈值只说明偏离程度，不能证明实验因素。",
             "discriminating_test": "增加平行重复估计自然波动后重算稳健 z。"},
            loc, "robust_z and IQR dual threshold", clamp_inputs(loc["rows"], []),
            {"anomaly_count": len(anomalies)})
    for gs in group_shifts:
        caveat = {"confounder": "分组相关不等于分组原因；需交叉分组或重跑验证。",
                  "discriminating_test": "交换批次或通道后重跑，检验偏移是否随分组标签移动。"}
        for shift in gs["shifts"]:
            add("group-%s-%s" % (gs["group_column"], shift["group_value"]),
                "%s=%s 组间偏移" % (gs["group_column"], shift["group_value"]), "moderate",
                [{"claim": "该组中位数偏离总体中位数", "locator": shift["locator"],
                  "shift": shift["shift"], "in_group_mad": shift["shift_in_group_mad"]}],
                ["未核对该组设备、试剂批号、操作者和时间点"], "high", caveat, shift["locator"],
                "median(group) - median(all)", clamp_inputs([shift["group_value"]], []),
                {"shift": shift["shift"], "in_group_mad": shift["shift_in_group_mad"]})
    rank = {"strong": 0, "moderate": 1, "weak": 2}
    test_rank = {"high": 0, "medium": 1, "low": 2}
    candidates.sort(key=lambda c: (rank.get(c["evidence_strength"], 9),
                                   test_rank.get(c["testability"], 9)))
    return candidates


def build_verification(candidates, columns):
    steps = []
    for cand in candidates[:8]:
        loc = (cand["support_evidence"][0] if cand["support_evidence"] else {}).get("locator", {})
        steps.append({"id": "verify-%s" % cand["id"],
                      "priority": "high" if cand["evidence_strength"] == "strong" else "medium",
                      "checks": [
                          {"action": "回查原始记录单元格", "target_file": loc.get("file"),
                           "sheet": loc.get("sheet"), "column": loc.get("column"), "rows": loc.get("rows"),
                           "expected": "确认数值与定位一致，未被预处理覆盖", "executable": True},
                          {"action": "核对批次、设备与通道元数据", "target_file": loc.get("file"),
                           "sheet": loc.get("sheet"), "column": loc.get("group_value") or loc.get("column"),
                           "expected": "确认异常对象归属到正确样本、批次与通道", "executable": True},
                          {"action": "按同一稳健规则重算偏离倍数", "target_file": loc.get("file"),
                           "column": loc.get("column"),
                           "expected": "复算结果与 result.json 中的 derivation.result 一致",
                           "executable": True}],
                      "purpose": "验证候选原因 %s" % cand["label"], "candidate_id": cand["id"],
                      "evidence": ev_card(loc, rule="locator_binding",
                                          inputs={"candidate_id": cand["id"]}, result={"checks": 3})})
    for col in columns:
        if col.get("missing_count"):
            steps.append({"id": "verify-missing-%s" % col["column"], "priority": "medium",
                          "checks": [{"action": "定位缺失单元格", "target_file": col["file"],
                                      "sheet": col["sheet"], "column": col["column"],
                                      "expected": "区分未测、漏记与仪器拒读，不得补造数值",
                                      "executable": True}],
                          "purpose": "交代未解释部分",
                          "evidence": ev_card(col["locator"], rule="count(missing cells)",
                                              result={"missing": col["missing_count"]})})
    if not steps:
        steps.append({"id": "verify-default", "priority": "medium",
                      "checks": [{"action": "人工复核原始文件清单与单位字段", "target_file": None,
                                  "expected": "确认输入材料齐备", "executable": True}],
                      "purpose": "材料不足时的最小复核动作",
                      "evidence": ev_card({}, basis="E4", rule="no_parsed_table", result={"steps": 1})})
    return steps


def build_followups(candidates, columns):
    out = []
    for prefix, fid, change, expected in (
        ("group-", "follow-cross-batch", "交叉批次并随机化样本顺序", "把批次效应与样本效应分离"),
        ("drift-", "follow-time-control", "插入时间配对参考对照并加密采样点", "区分时间漂移与真实趋势"),
        ("saturation-", "follow-range", "调整量程或稀释倍数后重测饱和点", "取得未截断信号"),
        ("scale-", "follow-units", "统一单位字段并保留原始单位", "消除换算因子混杂")):
        targets = [c["id"] for c in candidates if c["id"].startswith(prefix)]
        if targets:
            ev = next((c["evidence"] for c in candidates if c["id"].startswith(prefix)), {})
            out.append({"id": fid, "change": change, "addresses": targets, "expected": expected,
                        "priority": "high", "evidence": ev_card(ev.get("locator", {}), basis="E3",
                        rule="followup addresses cause ids", inputs={"causes": targets},
                        result={"n": len(targets)})})
    if candidates:
        ids = [c["id"] for c in candidates[:3]]
        out.append({"id": "follow-replicates", "change": "对异常对象增加平行重复并保留原始读数",
                    "addresses": ids, "expected": "估计自然波动，降低把噪声当异常的风险",
                    "priority": "medium", "evidence": ev_card({}, basis="E3", rule="replicate design",
                    inputs={"causes": ids}, result={"kind": "design_observation"})})
    return out[:6]


def detect_data_quality(tables, columns, group_shifts, unparsed, case):
    """Six flags in one place; control_missing tri-state; no fake conflicts."""
    flags = {"missing_values": [], "unit_conflict": [], "insufficient_replicates": [],
             "control_missing": "absent_schema", "saturation_or_range": [], "dimension_missing": []}
    for c in columns:
        if c.get("missing_count"):
            flags["missing_values"].append({"file": c["file"], "sheet": c["sheet"],
                "column": c["column"], "count": c["missing_count"], "locator": c["locator"],
                "handling": "缺值不补造；标 needs_confirmation 并定位原单元格"})
        if c.get("role") == "unknown":
            flags["dimension_missing"].append({"column": c["column"], "file": c["file"],
                "handling": "维度含义待人工确认，不据此推断样本归属"})
        sat = [a for a in c.get("anomalies", []) if a["value"] in (c["stats"]["max"], c["stats"]["min"])]
        if len(sat) >= 2:
            flags["saturation_or_range"].append({"file": c["file"], "sheet": c["sheet"],
                "column": c["column"], "rows": [a["row"] for a in sat],
                "handling": "端点聚集仅作饱和疑点，建议重测并查仪器日志"})
    for t in tables:
        rows = t["rows"]
        raw = " ".join(str(v) for r in rows[:40] for k, v in r.items()
                       if k not in ("__row",) and not k.startswith("__")).lower()
        units = sorted({w for w in re.findall(r"[a-z%]{1,8}", raw)
                        if w in {"mm", "um", "nm", "mg", "ml", "kpa", "mpa", "od", "cfu"}})
        has_unit_header = any(u in str(k).lower() for k in rows[0] for u in ("unit", "单位")) if rows else False
        if has_unit_header and len(units) > 1:
            flags["unit_conflict"].append({"file": t["file"], "sheet": t.get("sheet"),
                "tokens": units, "handling": "同表多种单位记号，不擅自换算；列待确认项"})
        for key in detect_group_columns(rows):
            blanks = [r.get("__row") for r in rows[:60] if str(r.get(key, "")).strip() == ""]
            if blanks:
                flags["dimension_missing"].append({"file": t["file"], "column": key, "rows": blanks,
                    "handling": "分组维度空值，异常对象归属可能不完整"})
    declared = case.get("controls") or case.get("required_controls")
    policy = str(case.get("control_policy", "")).lower()
    flags["control_missing"] = "declared" if declared else (
        "not_applicable" if policy in {"not_applicable", "none_required", "no_control"} else "absent_schema")
    counts = Counter()
    for t in tables:
        group_cols = detect_group_columns(t["rows"])
        for r in t["rows"][:200]:
            for k in group_cols:
                v = str(r.get(k, "")).strip()
                if v: counts[(t["file"], t.get("sheet"), k, v)] += 1
    for key, n in counts.items():
        if n < 3:
            flags["insufficient_replicates"].append({"file": key[0], "sheet": key[1],
                "column": key[2], "group": key[3], "n": n,
                "handling": "重复数不足 3；相关原因结论强度降级为 weak"})
    for u in unparsed:
        if u.get("reason") in ("pdf_needs_text_tool", "material_unreadable"):
            flags["dimension_missing"].append({"file": u["file"],
                                               "handling": "材料未解析，需专用工具读取"})
    return flags


def six_elements(case, columns, group_shifts, unparsed, thresholds):
    return {
        "hypothesis_and_variables": {
            "status": "bootstrap_from_case",
            "content": case.get("goal") or case.get("objective") or case.get("research_goal"),
            "variables": [{"name": c["column"], "role": c["role"],
                           "measurement": "original column; unit read from source", "locator": c["locator"]}
                          for c in columns[:20]],
            "evidence": ev_card(columns[0]["locator"] if columns else {}, basis="E1")},
        "controls": {"status": "pending_source_read",
                     "declared": case.get("controls") or case.get("required_controls"),
                     "note": "对照类型、水平与排除的混杂必须由真实材料确认，不得由标签推断。"},
        "equipment_and_material_batches": {
            "status": "partial",
            "group_dimensions": [{"column": g["group_column"], "locator": g["locator"]} for g in group_shifts],
            "unparsed_materials": [u["file"] for u in unparsed],
            "evidence": ev_card(group_shifts[0]["locator"] if group_shifts else {},
                                rule="group median shift")},
        "time_and_cost": {"status": "pending_source_read",
                          "declared": case.get("constraints") or case.get("budget"),
                          "note": "时间与成本以案例给定约束为准，未给定则写 not_provided。"},
        "parameter_ranges": {"status": "observed_only",
            "ranges": [{"column": c["column"], "min": c["stats"]["min"], "max": c["stats"]["max"],
                        "locator": c["locator"]} for c in columns[:20]]},
        "risk_and_anomaly": {"status": "computed",
            "anomaly_count": sum(len(c.get("anomalies", [])) for c in columns),
            "group_shift_count": sum(len(g["shifts"]) for g in group_shifts),
            "threshold": thr(thresholds["mad_z"], thresholds["source"], "2")}}


def contract_template(case):
    oc, fields = case.get("output_contract"), []
    if isinstance(oc, dict):
        fields = [str(f) for f in oc["fields"]] if isinstance(oc.get("fields"), list) else [str(k) for k in oc]
    elif isinstance(oc, list):
        fields = [str(f if not isinstance(f, dict) else f.get("name", "")) for f in oc]
    elif isinstance(oc, str): fields = [f.strip() for f in oc.split(",") if f.strip()]
    if not fields: fields = ["case_id", "status", "result", "evidence", "uncertainty"]
    base = {}
    for f in fields:
        base[f] = case.get("case_id") if f == "case_id" else ("partial" if f == "status" else
            ([] if f in {"uncertainty", "sources", "evidence", "validation", "changes"}
             else {"state": "pending_fill"}))
    return fields, base


# ---- reproducibility and summary ------------------------------------------

def _det_ev(card):
    return {k: card[k] for k in ("locator", "derivation", "threshold") if k in card} if isinstance(card, dict) else None


def canonical_payload(result):
    """Deterministic fields only; LLM semantic text deliberately excluded."""
    five = result.get("five_segments") or {}
    return {
        "trend": [{"id": s.get("id"), "interval": s.get("interval"), "baseline": s.get("baseline"),
                   "fit": s.get("fit"), "locator": s.get("locator"),
                   "evidence": _det_ev(s.get("evidence")), "paired_contrast": s.get("paired_contrast")}
                  for s in five.get("trend") or []],
        "anomaly_points": [{"id": s.get("id"), "object": s.get("object"), "degree": s.get("degree"),
                            "locator": s.get("locator"), "evidence": _det_ev(s.get("evidence"))}
                           for s in five.get("anomaly_points") or []],
        "possible_causes": [{"id": s.get("id"), "evidence": _det_ev(s.get("evidence"))}
                            for s in five.get("possible_causes") or []],
        "verification_steps": [{"id": s.get("id"), "evidence": _det_ev(s.get("evidence"))}
                               for s in five.get("verification_steps") or []],
        "followup_experiments": [{"id": s.get("id"), "evidence": _det_ev(s.get("evidence"))}
                                 for s in five.get("followup_experiments") or []],
        "thresholds": {k: (result.get("thresholds") or {}).get(k)
                       for k in ("source", "mad_z", "iqr_k", "applied_from")},
        "data_quality": (result.get("uncertainty") or {}).get("data_quality"),
        "metrics": result.get("metrics")}


def canonical_sha256_for_result(result):
    try:
        blob = json.dumps(canonical_payload(result), ensure_ascii=False, sort_keys=True,
                          separators=(",", ":"), default=str).encode("utf-8")
        return hashlib.sha256(blob).hexdigest()
    except (TypeError, ValueError): return None


def _brief_locator(item):
    loc = ((item.get("evidence") or {}).get("locator") or item.get("locator") or {}) if item else {}
    f = os.path.basename(str(loc.get("file", ""))) or "未解析材料"
    rows = loc.get("rows") or ([loc["row"]] if loc.get("row") else [])
    return "%s/%s/%s 行%s" % (f, loc.get("sheet") or "", loc.get("column") or "",
                              ",".join(str(r) for r in rows[:4]) or "-")


def build_summary(five, metrics):
    def first(key):
        items = five.get(key) or []
        return items[0] if items else None
    trend, anom = first("trend"), first("anomaly_points")
    cause, verify, follow = first("possible_causes"), first("verification_steps"), first("followup_experiments")
    return {
        "trend": "趋势：共 %d 条趋势结论，首条按观测中位数基线给出方向与幅度 [locator: %s]。" %
                 (metrics["trends"], _brief_locator(trend) if trend else "无可用材料"),
        "anomaly": "异常：共 %d 个异常点，由稳健双阈值判定并定位到行 [locator: %s]。" %
                   (metrics["anomalies"], _brief_locator(anom) if anom else "无可用材料"),
        "cause": "原因：共 %d 条候选按证据强度排序，首条为 %s [locator: %s]。" %
                 (metrics["causes"], (cause or {}).get("label", "无"),
                  _brief_locator(cause) if cause else "无可用材料"),
        "verification": "复核：共 %d 条可执行动作，首条回查原始记录 [locator: %s]。" %
                        (metrics["verification_steps"], _brief_locator(verify) if verify else "无可用材料"),
        "followup": "后续：共 %d 条建议，均指向具体原因编号 [locator: %s]。" %
                    (metrics["followup_experiments"], _brief_locator(follow) if follow else "无可用材料")}


# ---- main -------------------------------------------------------------------

def run(case_path, input_dir, work_dir, output_dir, cli_mad_z, cli_iqr_k):
    case = load_json(case_path)
    os.makedirs(work_dir, exist_ok=True); os.makedirs(output_dir, exist_ok=True)
    tables, unparsed = parse_data_files(input_dir, case)
    thresholds = resolve_thresholds(case, cli_mad_z, cli_iqr_k)
    thresholds["source"] = "case_provided" if thresholds["applied_from"] else "default_rule"
    mad_z = thresholds["mad_z"]
    columns, group_shifts = [], []
    for t in tables:
        rows = t["rows"]
        if not rows: continue
        names = [k for k in rows[0] if k != "__row" and not k.startswith("__") and
                 any(safe_num(r.get(k)) is not None for r in rows[:200])]
        group_cols = detect_group_columns(rows)
        for col in names:
            analysed = analyse_column(t, col, rows, mad_z, thresholds["iqr_k"])
            if analysed: columns.append(analysed)
        group_shifts.extend(group_analysis(t, rows, group_cols, names, mad_z))
    contrasts = paired_comparison(tables, mad_z)
    candidates = build_cause_candidates(columns, group_shifts, thresholds)
    verification = build_verification(candidates, columns)
    followups = build_followups(candidates, columns)
    elements = six_elements(case, columns, group_shifts, unparsed, thresholds)
    dq = detect_data_quality(tables, columns, group_shifts, unparsed, case)

    trend_segments = []
    for c in columns:
        matched = [x for x in contrasts if x["measure"] == c["column"] and
                   x["locator"].get("file") == c["file"]]
        if "trend" not in c and not matched: continue
        fit = c.get("trend") or {"method": "paired_contrast", "slope_per_step": None,
                                 "r2": None, "total_change": None}
        seg = {"id": "trend-%s" % re.sub(r"[^A-Za-z0-9_-]", "-", str(c["column"])),
               "claim": "%s %s，幅度 %.4g（%.2f×MAD）" % (c["column"],
                   fit.get("direction", "paired_contrast"), fit.get("total_change") or 0,
                   fit.get("magnitude_over_mad", 0)),
               "interval": {"start_row": c["locator"]["rows"][0],
                            "end_row": c["locator"]["rows"][-1]},
               "baseline": {"value": c["stats"]["median"],
                            "method": "statistical_baseline_not_experimental_control"},
               "fit": fit, "locator": c["locator"],
               "evidence": ev_card(c["locator"], rule="median baseline; sigma=1.4826*MAD; OLS slope/R2",
                   inputs={**clamp_inputs(c["locator"]["rows"], []), "median": c["stats"]["median"],
                           "sigma": c["stats"]["mad"]},
                   result={"slope": fit.get("slope_per_step"), "r2": fit.get("r2"),
                           "total_change": fit.get("total_change")},
                   threshold=thr(mad_z, thresholds["source"], "1"))}
        if matched: seg["paired_contrast"] = matched[0]
        trend_segments.append(seg)

    anomaly_segments = []
    for c in columns:
        for a in c["anomalies"]:
            loc = {"file": c["file"], "sheet": c["sheet"], "column": c["column"],
                   "row": a["row"], "rows": [a["row"]]}
            if c["locator"].get("column_letter"): loc["column_letter"] = c["locator"]["column_letter"]
            anomaly_segments.append({"id": "anom-%s-%s" % (c["column"], a["row"]),
                "object": {"file": c["file"], "sheet": c["sheet"], "column": c["column"],
                           "row": a["row"], "batch_or_channel": a["context"]},
                "degree": {"robust_z": a["robust_z"], "relative_deviation": a["relative_deviation"],
                           "absolute_deviation": a["deviation_from_median"]},
                "locator": loc, "context": a["context"], "flags": a["flags"],
                "interpretation": "该行偏离观测基线，所属批次或通道尚待真实材料确认。",
                "evidence": ev_card(loc, rule="median(all); sigma=1.4826*MAD; z=(x-median)/sigma",
                    inputs={**clamp_inputs(c["locator"]["rows"], []), "median": c["stats"]["median"],
                            "sigma": c["stats"]["mad"]}, result={"z": a["robust_z"], "row": a["row"]},
                    threshold=thr(mad_z, thresholds["source"], "2"))})

    five = {"trend": trend_segments, "anomaly_points": anomaly_segments,
            "possible_causes": candidates, "verification_steps": verification,
            "followup_experiments": followups}
    evidence = [{"source": c["file"], "locator": c["locator"],
                 "claim": "数值来自该列原始单元格（中位数、拟合与阈值可复算）",
                 "kind": "primary_data", "version": "as-provided"} for c in columns]
    evidence += [{"source": u["file"], "locator": {"reason": u["reason"]},
                  "claim": "材料存在但未解析，需人工或专用工具读取",
                  "kind": "unparsed_material", "version": "as-provided"} for u in unparsed]
    metrics = {"tables": len(tables), "columns": len(columns), "trends": len(trend_segments),
               "anomalies": len(anomaly_segments), "causes": len(candidates),
               "verification_steps": len(verification),
               "followup_experiments": len(followups),
               "group_dimensions": sorted({g["group_column"] for g in group_shifts})}
    main_result = dict(five)
    main_result.update({"summary": build_summary(five, metrics), "metrics": metrics})
    has_data = bool(columns)
    status = "partial" if has_data else "blocked"
    changes = [{"from": "default_rule", "to": thresholds["source"],
                "reason": "案例给定阈值已实际传入分析",
                "evidence": {"fields": thresholds["applied_from"]},
                "impact_on_scope": "异常与分组判定阈值改变，结论结构不变"}] if thresholds["applied_from"] else []

    fields, contract_base = contract_template(case)
    formula_issues = [u for u in unparsed if u.get("reason") == "formula_no_cached_value"]
    needs_confirmation = ["对照类型与水平", "单位字段与换算", "批次、设备与通道元数据",
                          "仪器量程与截断记录", "材料对机理的支持"]
    if formula_issues:
        needs_confirmation.append("公式单元格无缓存值（formula_no_cached_value），需用平台工具读取后确认")
    uncertainty = {"unresolved": ["%s (%s)" % (u["file"], u["reason"]) for u in unparsed],
        "assumptions": ["阈值采用稳健统计默认规则，可由案例给定阈值覆盖",
                        "无实验对照时以观测中位数为统计基线，不冒充实验空白对照",
                        "原因候选为待验证假设，不是已证实的实验机理"],
        "needs_confirmation": needs_confirmation, "data_quality": dq}
    result = dict(contract_base)
    result.update({"case_id": case.get("case_id"), "status": status, "valid": has_data,
        "input_summary": {"case_file": case_path, "task_file": os.path.join(input_dir, "task.md"),
                          "data_tables": len(tables), "numeric_columns": len(columns),
                          "unparsed_materials": unparsed},
        "result": main_result, "five_segments": five, "evidence": evidence, "sources": evidence,
        "six_elements": elements, "uncertainty": uncertainty, "thresholds": thresholds,
        "changes": changes,
        "reproducibility": {
            "command": "python3 /skills/weekly-skill/scripts/%s --case /input/case.json --input-dir /input --work /app/work --output /app/output" % SCRIPT_NAME,
            "deterministic_fields": ["derivation", "locator", "threshold", "anomaly_points",
                                     "paired_contrast", "data_quality"],
            "canonical_sha256": None, "generated_by": SCRIPT_NAME},
        "routing": {"status": status,
            "reason": "确定性判读完成：五段结论均由真实单元格计算并带行级定位；未决科学判断列在 uncertainty.needs_confirmation",
            "conflicts": [{"item": "control_missing",
                           "note": "输入未提供对照定义；结论按统计基线而非实验对照表述"}]
                        if dq["control_missing"] == "absent_schema" else [],
            "output_contract_fields": fields}})
    for f in fields:
        if f == "case_id": result[f] = case.get("case_id")
        elif f == "status": result[f] = status
        elif f in ("evidence", "sources"): result[f] = evidence
        elif f == "uncertainty": result[f] = uncertainty
        elif f == "changes": result[f] = changes
        elif f == "validation": result[f] = {"ok": has_data}
        else: result[f] = main_result
    result["reproducibility"]["canonical_sha256"] = canonical_sha256_for_result(result)
    analysis = {"case_id": case.get("case_id"),
        "tables": [{"file": t["file"], "sheet": t.get("sheet"), "rows": len(t["rows"]),
                    "format": t.get("format")} for t in tables],
        "columns": columns, "group_shifts": group_shifts, "paired_contrast": contrasts,
        "candidates": candidates, "verification": verification, "followups": followups,
        "six_elements": elements, "unparsed": unparsed, "status": status,
        "data_quality": dq, "thresholds": thresholds}
    write_json(os.path.join(work_dir, "analysis.json"), analysis)
    write_json(os.path.join(output_dir, "result.json"), result)
    return result


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--case", default="/input/case.json")
    ap.add_argument("--input-dir", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--mad-z", type=float, default=DEFAULT_MAD_Z)
    ap.add_argument("--iqr-k", type=float, default=DEFAULT_IQR_K)
    args = ap.parse_args()
    if not os.path.exists(args.case):
        print("case file not found: %s" % args.case, file=sys.stderr); return 1
    result = run(args.case, args.input_dir, args.work, args.output, args.mad_z, args.iqr_k)
    print(json.dumps({"status": result["status"],
                      "numeric_columns": result["input_summary"]["numeric_columns"],
                      "anomalies": len(result["five_segments"]["anomaly_points"]),
                      "causes": len(result["five_segments"]["possible_causes"]),
                      "canonical_sha256": result["reproducibility"]["canonical_sha256"]},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
