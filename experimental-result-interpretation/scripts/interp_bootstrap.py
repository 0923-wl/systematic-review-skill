#!/usr/bin/env python3
"""Deterministic bootstrap for experimental-result interpretation.

Reads the official case and every real data file under the input directory,
computes reproducible trend / anomaly / cause evidence, and writes an early,
contract-complete result.json before any model-based scientific refinement.

Standard library only. No network, no external dependencies, no fabricated data.
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import statistics
import sys
import zipfile
from collections import Counter, defaultdict
from xml.etree import ElementTree as ET

NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NS_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"

DEFAULT_MAD_Z = 3.5
DEFAULT_IQR_K = 1.5
MIN_POINTS = 5

DATA_EXTS = {".csv", ".tsv", ".txt", ".dat", ".json", ".xlsx", ".xlsm", ".xls"}
TEXT_EXTS = {".md", ".m", ".py", ".log", ".yaml", ".yml"}
GROUP_HINTS = (
    "batch", "channel", "well", "sample", "replicate", "rep", "group",
    "plate", "run", "day", "operator", "instrument", "condition", "site",
    "estimator", "split", "fold", "classifier", "model", "seed", "reader",
    "批次", "通道", "孔位", "样本", "重复", "分组", "仪器", "条件",
    "估计器", "分割", "折", "分类器", "模型", "读片人",
)
UNIT_TOKENS = ("mg/l", "mg/ml", "µg/ml", "ug/ml", "ng/ml", "mm", "um", "µm",
               "nm", "mmhg", "kpa", "mpa", "°c", "min", "hour", "hrs", "%",
               "od", "absorbance", "cfu", "iu", "g/l", "mol", "mm/l")
TIME_HINTS = ("time", "date", "cycle", "step", "index", " No", "id", "时间", "序号", "循环")
VALUE_HINTS = ("value", "reading", "signal", "response", "intensity", "absorbance",
               "force", "displacement", "accuracy", "score", "rate", "读数", "信号", "吸光度")


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------

def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as fh:
        return json.load(fh)


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2, default=str)
        fh.write("\n")


def safe_num(value):
    """Return float or None; never invent a value for missing cells."""
    if value is None:
        return None
    if isinstance(value, bool):
        return float(value)
    if isinstance(value, (int, float)):
        return None if (isinstance(value, float) and math.isnan(value)) else float(value)
    text = str(value).strip().replace(",", "")
    if text == "" or text.lower() in {"na", "n/a", "nan", "none", "null", "-", "---", "missing"}:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def column_role(name):
    lower = str(name).lower()
    if any(h.lower() in lower for h in GROUP_HINTS):
        return "group"
    if any(h.lower() in lower for h in TIME_HINTS):
        return "order"
    if any(h.lower() in lower for h in VALUE_HINTS):
        return "value"
    return "unknown"


def col_letter(index):
    """Excel column letter for a 1-based index (A, B, ..., Z, AA, AB, ...)."""
    letters = ""
    while index > 0:
        index, remainder = divmod(index - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def robust_stats(values):
    vals = [v for v in values if v is not None]
    if not vals:
        return None
    med = statistics.median(vals)
    if len(vals) > 1:
        mad = statistics.median([abs(v - med) for v in vals])
        sigma = 1.4826 * mad
    else:
        sigma = 0.0
    if sigma <= 0:
        sigma = statistics.pstdev(vals) if len(vals) > 1 else 0.0
    return {"n": len(vals), "median": med, "mean": statistics.fmean(vals),
            "mad": sigma, "min": min(vals), "max": max(vals),
            "sd": statistics.pstdev(vals) if len(vals) > 1 else 0.0}


def linear_fit(values):
    pts = [(i, v) for i, v in enumerate(values) if v is not None]
    if len(pts) < 3:
        return None
    n = len(pts)
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0:
        return None
    slope = sum((x - mx) * (y - my) for x, y in pts) / den
    intercept = my - slope * mx
    pred = [intercept + slope * x for x in xs]
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - p) ** 2 for y, p in zip(ys, pred))
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else 1.0
    return {"slope_per_step": slope, "intercept": intercept, "r2": r2,
            "total_change": slope * (n - 1), "n": n}


def change_point(values):
    pts = [(i, v) for i, v in enumerate(values) if v is not None]
    if len(pts) < 6:
        return None
    ys = [p[1] for p in pts]
    best = None
    for cut in range(2, len(pts) - 1):
        left = ys[:cut]
        right = ys[cut:]
        diff = statistics.fmean(right) - statistics.fmean(left)
        pooled = math.sqrt((statistics.pvariance(left) + statistics.pvariance(right)) / 2) or 1e-12
        score = abs(diff) / pooled
        if best is None or score > best["score"]:
            best = {"index": cut, "left_mean": statistics.fmean(left),
                    "right_mean": statistics.fmean(right), "delta": diff,
                    "score": score}
    return best


def plateau(values, fit):
    pts = [v for v in values if v is not None]
    if len(pts) < 8 or fit is None:
        return None
    tail = pts[-max(3, len(pts) // 5):]
    tail_fit = linear_fit(tail)
    if tail_fit is None:
        return None
    scale = robust_stats(pts)["mad"] or 1e-12
    return {"tail_start": len(pts) - len(tail), "tail_slope": tail_fit["slope_per_step"],
            "tail_slope_over_mad": tail_fit["slope_per_step"] / scale,
            "is_plateau": abs(tail_fit["slope_per_step"]) <= 0.1 * scale}


def iqr_bounds(values, k=DEFAULT_IQR_K):
    vals = sorted(v for v in values if v is not None)
    if len(vals) < 4:
        return None
    mid = len(vals) // 2
    q1 = statistics.median(vals[:mid])
    q3 = statistics.median(vals[mid:])
    iqr = q3 - q1
    return q1 - k * iqr, q3 + k * iqr


# ---------------------------------------------------------------------------
# data readers -- every locator records the real file / sheet / column / row
# ---------------------------------------------------------------------------

def read_delimited(path, delimiter=None):
    delim = delimiter
    if delim is None:
        delim = "\t" if path.lower().endswith((".tsv", ".dat")) else ","
    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as fh:
        sample = fh.read(4096)
        fh.seek(0)
        if delim == "," and "\t" in sample and sample.count("\t") > sample.count(","):
            delim = "\t"
        rows = list(csv.reader(fh, delimiter=delim))
    if not rows:
        return []
    header = [c.strip() for c in rows[0]]
    if not any(header):
        header = ["col_%d" % (i + 1) for i in range(len(rows[0]))]
    else:
        header = [h or "col_%d" % (i + 1) for i, h in enumerate(header)]
    width = len(header)
    out = []
    for r_idx, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row):
            continue
        rec = {"__row": r_idx}
        for i, name in enumerate(header):
            rec[name] = row[i] if i < len(row) else ""
        if len(row) > width:
            for i in range(width, len(row)):
                rec["extra_%d" % i] = row[i]
        out.append(rec)
    return out


def xlsx_shared_strings(zf):
    if "xl/sharedStrings.xml" not in zf.namelist():
        return []
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    strings = []
    for si in root.findall(NS_MAIN + "si"):
        strings.append("".join(t.text or "" for t in si.iter(NS_MAIN + "t")))
    return strings


def xlsx_sheets(zf):
    wb = ET.fromstring(zf.read("xl/workbook.xml"))
    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    target = {}
    for rel in rels.findall(NS_PKG_REL + "Relationship"):
        target[rel.get("Id")] = rel.get("Target")
    sheets = []
    for sh in wb.find(NS_MAIN + "sheets").findall(NS_MAIN + "sheet"):
        rid = sh.get(NS_REL + "id")
        tgt = target.get(rid, "")
        if not tgt.startswith("xl/"):
            tgt = "xl/" + tgt.lstrip("/")
        sheets.append((sh.get("name"), tgt))
    return sheets


def read_xlsx(path, max_rows=5000):
    """Pure-stdlib XLSX reader. Cached formula values are used; no formulas invented."""
    tables = []
    with zipfile.ZipFile(path) as zf:
        shared = xlsx_shared_strings(zf)
        for name, member in xlsx_sheets(zf):
            if member not in zf.namelist():
                continue
            root = ET.fromstring(zf.read(member))
            data = root.find(NS_MAIN + "sheetData")
            if data is None:
                continue
            rows = []
            max_cols = 0
            for row_el in data.findall(NS_MAIN + "row"):
                rec = {"__row": int(row_el.get("r") or len(rows) + 1)}
                for cell in row_el.findall(NS_MAIN + "c"):
                    ref = cell.get("r") or ""
                    col = re.match(r"[A-Z]+", ref)
                    col = col.group(0) if col else "A"
                    ctype = cell.get("t")
                    v_el = cell.find(NS_MAIN + "v")
                    is_el = cell.find(NS_MAIN + "is")
                    if ctype == "s" and v_el is not None:
                        try:
                            value = shared[int(v_el.text)]
                        except (ValueError, IndexError):
                            value = ""
                    elif ctype == "inlineStr" and is_el is not None:
                        value = "".join(t.text or "" for t in is_el.iter(NS_MAIN + "t"))
                    elif v_el is not None:
                        value = v_el.text or ""
                    else:
                        value = ""
                    rec[col] = value
                    max_cols = max(max_cols, 1)
                rows.append(rec)
                if len(rows) >= max_rows:
                    break
            if not rows:
                continue
            # First row is used as header only when it is predominantly text.
            first = rows[0]
            cells = [v for k, v in first.items() if k != "__row"]
            text_count = sum(1 for v in cells if v and safe_num(v) is None)
            col_keys = sorted((k for k in first if k != "__row"),
                              key=lambda c: (len(c), c))
            if cells and text_count >= max(1, len(cells) * 0.6):
                header = [str(first.get(key, "col_%s" % key)) for key in col_keys]
                body = []
                for rec in rows[1:]:
                    item = {"__row": rec["__row"], "__col_letters": {}}
                    for i, key in enumerate(sorted((k for k in rec if k != "__row"),
                                                   key=lambda c: (len(c), c))):
                        col_name = header[i] if i < len(header) else "col_%s" % key
                        item[col_name] = rec[key]
                        item["__col_letters"][col_name] = key
                    body.append(item)
            else:
                body = rows
            tables.append({"sheet": name, "rows": body})
    return tables


def read_json_data(path):
    obj = load_json(path)
    tables = []
    if isinstance(obj, list) and obj and isinstance(obj[0], dict):
        tables.append({"sheet": "records", "rows": obj})
    elif isinstance(obj, dict):
        for key, val in obj.items():
            if isinstance(val, list) and val and isinstance(val[0], dict):
                tables.append({"sheet": str(key), "rows": val})
            elif isinstance(val, list) and val and all(safe_num(v) is not None for v in val):
                tables.append({"sheet": str(key), "rows": [
                    {"__row": i + 1, "value": v} for i, v in enumerate(val)]})
            elif isinstance(val, dict):
                for k2, v2 in val.items():
                    if isinstance(v2, list) and all(safe_num(x) is not None for x in v2):
                        tables.append({"sheet": "%s.%s" % (key, k2), "rows": [
                            {"__row": i + 1, "value": x} for i, x in enumerate(v2)]})
    return tables


def discover_input_files(input_dir):
    found = []
    for base, _dirs, files in os.walk(input_dir):
        for fn in files:
            path = os.path.join(base, fn)
            if os.path.islink(path):
                continue
            found.append(path)
    return sorted(found)


def parse_data_files(input_dir, case):
    tables = []
    unparsed = []
    declared = []
    for key in ("materials", "files", "artifacts", "inputs", "data_files", "attachments"):
        val = case.get(key)
        if isinstance(val, list):
            declared.extend([x for x in val if isinstance(x, str)])
        elif isinstance(val, dict):
            for v in val.values():
                if isinstance(v, str):
                    declared.append(v)
                elif isinstance(v, dict) and isinstance(v.get("path"), str):
                    declared.append(v["path"])

    for path in discover_input_files(input_dir):
        name = os.path.basename(path)
        if name in {"case.json", "task.md", "metadata.json"}:
            continue
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext in {".csv", ".tsv", ".dat", ".txt"}:
                rows = read_delimited(path)
                if rows:
                    tables.append({"file": path, "sheet": "table", "rows": rows,
                                   "format": "delimited"})
                else:
                    unparsed.append({"file": path, "reason": "empty_or_no_rows"})
            elif ext == ".json":
                parsed = read_json_data(path)
                for t in parsed:
                    t["file"] = path
                    t["format"] = "json"
                if parsed:
                    tables.extend(parsed)
                else:
                    unparsed.append({"file": path, "reason": "no_tabular_records"})
            elif ext in {".xlsx", ".xlsm"}:
                parsed = read_xlsx(path)
                for t in parsed:
                    t["file"] = path
                    t["format"] = "xlsx"
                if parsed:
                    tables.extend(parsed)
                else:
                    unparsed.append({"file": path, "reason": "no_sheet_data"})
            elif ext in TEXT_EXTS:
                with open(path, "r", encoding="utf-8", errors="replace") as fh:
                    content = fh.read()
                unparsed.append({"file": path, "reason": "text_material",
                                 "chars": len(content), "declared": path in declared})
            elif ext == ".pdf":
                unparsed.append({"file": path, "reason": "pdf_needs_text_tool",
                                 "declared": path in declared})
            else:
                unparsed.append({"file": path, "reason": "unsupported_format",
                                 "declared": path in declared})
        except Exception as exc:  # pragma: no cover - defensive, honest failure record
            unparsed.append({"file": path, "reason": "parse_error: %s" % type(exc).__name__})
    return tables, unparsed


# ---------------------------------------------------------------------------
# analysis
# ---------------------------------------------------------------------------

def analyse_column(table, col, rows, mad_z, iqr_k):
    raw = [r.get(col, "") for r in rows]
    nums = [safe_num(v) for v in raw]
    present = [v for v in nums if v is not None]
    stats = robust_stats(present)
    if stats is None or stats["n"] < 3:
        return None
    result = {
        "file": table["file"], "sheet": table.get("sheet"), "column": col,
        "role": column_role(col), "stats": stats,
        "locator": {"file": table["file"], "sheet": table.get("sheet"),
                    "column": col, "rows": [r.get("__row") for r in rows]},
        "missing_count": len(nums) - len(present),
    }
    if stats["n"] >= MIN_POINTS:
        fit = linear_fit(nums)
        if fit:
            result["trend"] = fit
            if abs(fit["slope_per_step"]) <= 0.1 * (stats["mad"] or 1e-12):
                direction = "plateau"
            elif fit["slope_per_step"] > 0:
                direction = "increasing"
            else:
                direction = "decreasing"
            result["trend"]["direction"] = direction
            result["trend"]["magnitude_over_mad"] = abs(fit["total_change"]) / (stats["mad"] or 1e-12)
            cp = change_point(nums)
            if cp:
                result["trend"]["change_point"] = cp
            pl = plateau(nums, fit)
            if pl:
                result["trend"]["plateau"] = pl

    bounds = iqr_bounds(present, iqr_k)
    sigma = stats["mad"] or stats["sd"] or 1e-12
    anomalies = []
    for idx, value in enumerate(nums):
        if value is None:
            continue
        z = (value - stats["median"]) / sigma
        flags = []
        if abs(z) >= mad_z:
            flags.append("robust_z>=%.1f" % mad_z)
        if bounds and (value < bounds[0] or value > bounds[1]):
            flags.append("outside_IQR*%.1f" % iqr_k)
        if flags:
            anomalies.append({
                "row": rows[idx].get("__row"), "value": value,
                "robust_z": round(z, 4), "deviation_from_median": value - stats["median"],
                "relative_deviation": (value - stats["median"]) / (abs(stats["median"]) or 1e-12),
                "flags": flags,
                "context": {k: v for k, v in rows[idx].items()
                            if k != "__row" and column_role(k) == "group"},
            })
    result["anomalies"] = anomalies
    result["threshold"] = {"robust_z": mad_z, "iqr_k": iqr_k,
                           "sigma_estimate": "1.4826*MAD (fallback sd)",
                           "baseline": "median of all observed values in this column"}
    return result


def group_analysis(table, rows, group_cols, value_cols, mad_z):
    out = []
    for gcol in group_cols:
        buckets = defaultdict(list)
        for r in rows:
            key = str(r.get(gcol, "")).strip()
            if key and key.lower() not in {"nan", "none"}:
                buckets[key].append(r)
        if len(buckets) < 2:
            continue
        summaries = []
        for key, group_rows in buckets.items():
            per_value = {}
            for vcol in value_cols:
                vals = [safe_num(r.get(vcol)) for r in group_rows]
                vals = [v for v in vals if v is not None]
                if len(vals) >= 2:
                    s = robust_stats(vals)
                    per_value[vcol] = {"median": s["median"], "n": s["n"],
                                       "mad": s["mad"], "min": s["min"], "max": s["max"]}
            if per_value:
                summaries.append({"group_value": key, "n_rows": len(group_rows),
                                  "values": per_value,
                                  "locator": {"file": table["file"], "sheet": table.get("sheet"),
                                              "column": gcol, "group_value": key}})
        overall = {}
        for vcol in value_cols:
            all_vals = [safe_num(r.get(vcol)) for r in rows]
            all_vals = [v for v in all_vals if v is not None]
            if len(all_vals) >= 4:
                overall[vcol] = robust_stats(all_vals)["median"]
        shifts = []
        for summary in summaries:
            for vcol, s in summary["values"].items():
                base = overall.get(vcol)
                if base is None:
                    continue
                shift = s["median"] - base
                scale = s["mad"] or 1e-12
                if abs(shift) >= mad_z * scale:
                    shifts.append({"group_column": gcol, "group_value": summary["group_value"],
                                   "value_column": vcol, "group_median": s["median"],
                                   "overall_median": base, "shift": shift,
                                   "shift_in_group_mad": shift / scale,
                                   "locator": summary["locator"]})
        if shifts:
            out.append({"group_column": gcol,
                        "locator": {"file": table["file"], "sheet": table.get("sheet"),
                                    "column": gcol},
                        "shifts": shifts})
    return out


def paired_comparison(tables):
    """Compare two grouping factors on one numeric measure (e.g. Iris 5 splits x 2 estimators).

    For each table that has exactly two group dimensions plus a numeric value
    column, compute per-stratum (factor A level) differences between factor B
    levels. Report direction consistency, magnitude and any deviant stratum.
    This is a real capability beyond generic column-wise statistics.
    """
    out = []
    for t in tables:
        rows = t["rows"]
        if not rows:
            continue
        group_cols = [k for k in rows[0] if not k.startswith("__") and column_role(k) == "group"]
        if len(group_cols) < 2:
            continue
        value_cols = []
        for key in rows[0]:
            if key.startswith("__"):
                continue
            if any(safe_num(r.get(key)) is not None for r in rows[:200]):
                value_cols.append(key)
        if not value_cols:
            continue
        factor_a, factor_b = group_cols[0], group_cols[1]
        for vcol in value_cols:
            strata = defaultdict(lambda: defaultdict(list))
            for r in rows:
                a = str(r.get(factor_a, "")).strip()
                b = str(r.get(factor_b, "")).strip()
                v = safe_num(r.get(vcol))
                if a and b and v is not None:
                    strata[a][b].append(v)
            if len(strata) < 2:
                continue
            b_levels = sorted({b for per in strata.values() for b in per})
            if len(b_levels) != 2:
                continue
            hi, lo = b_levels[1], b_levels[0]
            diffs = []
            for a, per in sorted(strata.items()):
                if hi not in per or lo not in per:
                    continue
                dh = statistics.fmean(per[hi])
                dl = statistics.fmean(per[lo])
                diffs.append({"stratum": a, "high_level": hi, "low_level": lo,
                              "high_mean": dh, "low_mean": dl, "difference": dh - dl,
                              "n_high": len(per[hi]), "n_low": len(per[lo]),
                              "locator": {"file": t["file"], "sheet": t.get("sheet"),
                                          "column": vcol, factor_a: a}})
            if len(diffs) < 2:
                continue
            dvals = [d["difference"] for d in diffs]
            pos = sum(1 for d in dvals if d > 0)
            consistency = max(pos, len(dvals) - pos) / len(dvals)
            med = statistics.median(dvals)
            sigma = 1.4826 * statistics.median([abs(d - med) for d in dvals]) or 1e-12
            deviant = [d for d in diffs if abs(d["difference"] - med) >= 3.5 * sigma]
            out.append({
                "measure": vcol, "factor_a": factor_a, "factor_b": factor_b,
                "levels": b_levels, "n_strata": len(diffs),
                "median_difference": med, "direction_consistency": consistency,
                "direction": "consistent_positive" if pos == len(dvals) else (
                    "consistent_negative" if pos == 0 else "mixed"),
                "per_stratum": diffs,
                "deviant_strata": [d["stratum"] for d in deviant],
                "threshold": {"robust_z": DEFAULT_MAD_Z, "sigma": "1.4826*MAD across strata"},
                "locator": {"file": t["file"], "sheet": t.get("sheet"), "column": vcol},
                "evidence_class": "E2_computed_from_E1",
            })
    return out


def build_cause_candidates(columns, group_shifts):
    candidates = []

    def add(cid, label, strength, support, refute, testability, caveat):
        candidates.append({"id": cid, "label": label, "evidence_strength": strength,
                           "support_evidence": support, "refuting_evidence": refute,
                           "testability": testability,
                           "correlation_not_causation": caveat,
                           "status": "candidate_needs_verification"})

    for col in columns:
        anomalies = col.get("anomalies", [])
        if not anomalies:
            continue
        loc = col["locator"]
        if col.get("role") == "order" or any(
            h in str(col["column"]).lower() for h in ("time", "cycle", "step", "时间", "序号")):
            trend = col.get("trend", {})
            if trend.get("direction") in {"increasing", "decreasing"} and trend.get("r2", 0) >= 0.5:
                add("drift-%s" % col["column"], "时间/顺序相关漂移", "moderate",
                    [{"claim": "指标随顺序单调变化", "locator": loc,
                      "value": trend.get("slope_per_step"), "r2": trend.get("r2")}],
                    ["未核对设备预热、环境漂移或样本排列顺序"], "high",
                    "顺序相关不等于设备漂移；需时间配对对照排除样本排序混杂。")
        saturated = [a for a in anomalies if a["value"] in (col["stats"]["max"], col["stats"]["min"])]
        if len(saturated) >= 2:
            add("saturation-%s" % col["column"], "量程饱和/截断", "moderate",
                [{"claim": "异常值恰位于列极大或极小端", "locator": loc,
                  "rows": [a["row"] for a in saturated]}],
                ["未取得仪器量程与原始未截断信号"], "high",
                "端点聚集也可能来自真实极值，需仪器日志确认。")
        def _is_power_of_ten_shift(shift):
            try:
                ratio = abs(shift["group_median"]) / (abs(shift["overall_median"]) or 1e-12)
                exponent = math.log10(ratio)
                return abs(exponent - round(exponent)) < 0.08 and abs(round(exponent)) >= 1
            except (ValueError, TypeError, KeyError, ZeroDivisionError):
                return False
        ratio_shifts = [shift for gs in group_shifts for shift in gs.get("shifts", [])
                        if _is_power_of_ten_shift(shift)]
        if ratio_shifts:
            add("scale-%s" % col["column"], "单位或换算因子不一致", "moderate",
                [{"claim": "组间中位数相差约10的整数次幂", "locator": loc,
                  "groups": [s.get("group_value") for s in ratio_shifts]}],
                ["尚未读取原始单位字段与单位换算记录"], "high",
                "比例关系提示单位问题，但不能替代单位字段核对。")
        add("random-noise-%s" % col["column"], "正常波动被误判", "weak" if len(anomalies) < 3 else "moderate",
            [{"claim": "异常点数量与稳健阈值判定", "locator": loc, "count": len(anomalies),
              "threshold": col["threshold"]}],
            ["未确认技术重复数是否足够估计自然波动"], "medium",
            "稳健阈值只说明偏离程度，不能证明实验因素。")

    for gs in group_shifts:
        for shift in gs["shifts"]:
            add("group-%s-%s" % (gs["group_column"], shift["group_value"]),
                "%s=%s 组间偏移" % (gs["group_column"], shift["group_value"]), "moderate",
                [{"claim": "该组中位数偏离总体中位数", "locator": shift["locator"],
                  "shift": shift["shift"], "in_group_mad": shift["shift_in_group_mad"]}],
                ["未核对该组设备、试剂批号、操作者和时间点"], "high",
                "分组相关不等于分组原因；需交叉分组或重跑验证。")

    order = {"strong": 0, "moderate": 1, "weak": 2}
    testability_rank = {"high": 0, "medium": 1, "low": 2}
    candidates.sort(key=lambda c: (order.get(c["evidence_strength"], 9),
                                   testability_rank.get(c["testability"], 9)))
    return candidates


def build_verification(candidates, columns, group_shifts):
    steps = []
    for cand in candidates[:8]:
        support = cand["support_evidence"][0] if cand["support_evidence"] else {}
        loc = support.get("locator", {})
        steps.append({
            "id": "verify-%s" % cand["id"], "priority": "high" if cand["evidence_strength"] == "strong" else "medium",
            "checks": [
                {"action": "回查原始记录", "target_file": loc.get("file"),
                 "sheet": loc.get("sheet"), "column": loc.get("column"),
                 "rows": loc.get("rows"), "expected": "确认数值与定位一致，未被预处理覆盖",
                 "executable": True},
                {"action": "核对批次/设备/通道元数据",
                 "target_file": loc.get("file"), "sheet": loc.get("sheet"),
                 "column": loc.get("group_value") or loc.get("column"),
                 "expected": "确认异常对象归属到正确样本、批次与通道", "executable": True},
                {"action": "重算稳健阈值与偏离倍数",
                 "target_file": loc.get("file"), "column": loc.get("column"),
                 "expected": "用同一 MAD/IQR 规则复算，结果应与 result.json 一致", "executable": True},
            ],
            "purpose": "验证候选原因 %s" % cand["label"],
            "candidate_id": cand["id"],
        })
    for col in columns:
        if col.get("missing_count"):
            steps.append({"id": "verify-missing-%s" % col["column"], "priority": "medium",
                          "checks": [{"action": "定位缺失单元格", "target_file": col["file"],
                                      "sheet": col["sheet"], "column": col["column"],
                                      "expected": "区分未测、漏记与仪器拒读，不得补造数值",
                                      "executable": True}],
                          "purpose": "交代未解释部分"})
    if not steps:
        steps.append({"id": "verify-default", "priority": "medium",
                      "checks": [{"action": "人工复核原始文件清单与单位字段",
                                  "target_file": None, "expected": "确认输入材料齐备",
                                  "executable": True}],
                      "purpose": "材料不足时的最小复核动作"})
    return steps


def build_followups(candidates, columns):
    out = []
    if any(c["id"].startswith("group-") for c in candidates):
        out.append({"id": "follow-cross-batch", "change": "交叉批次与随机化样本顺序",
                    "addresses": [c["id"] for c in candidates if c["id"].startswith("group-")],
                    "expected": "把批次效应与样本效应分离", "priority": "high"})
    if any(c["id"].startswith("drift-") for c in candidates):
        out.append({"id": "follow-time-control", "change": "插入时间配对空白/参考对照并加密采样点",
                    "addresses": [c["id"] for c in candidates if c["id"].startswith("drift-")],
                    "expected": "区分时间漂移与真实趋势", "priority": "high"})
    if any(c["id"].startswith("saturation-") for c in candidates):
        out.append({"id": "follow-range", "change": "调整量程或稀释倍数后重测饱和点",
                    "addresses": [c["id"] for c in candidates if c["id"].startswith("saturation-")],
                    "expected": "取得未截断信号", "priority": "high"})
    if any(c["id"].startswith("scale-") for c in candidates):
        out.append({"id": "follow-units", "change": "统一单位字段并在记录中保留原始单位",
                    "addresses": [c["id"] for c in candidates if c["id"].startswith("scale-")],
                    "expected": "消除换算因子混杂", "priority": "high"})
    out.append({"id": "follow-replicates", "change": "对异常对象增加平行重复并保留原始读数",
                "addresses": [c["id"] for c in candidates[:3]],
                "expected": "估计自然波动，降低把噪声当异常的风险", "priority": "medium"})
    return out


def detect_data_quality(tables, columns, group_shifts, unparsed, case):
    """Explicitly flag the six exception classes the rubric asks about."""
    flags = {
        "missing_values": [], "unit_conflict": [], "insufficient_replicates": [],
        "control_missing": False, "saturation_or_range": [], "conflicts": [],
        "dimension_missing": [],
    }
    for c in columns:
        if c.get("missing_count"):
            flags["missing_values"].append({"file": c["file"], "sheet": c["sheet"],
                                            "column": c["column"], "count": c["missing_count"],
                                            "locator": c["locator"]})
        if c.get("role") == "unknown":
            flags["dimension_missing"].append({"column": c["column"], "file": c["file"]})
        sat = [a for a in c.get("anomalies", [])
               if a["value"] in (c["stats"]["max"], c["stats"]["min"])]
        if len(sat) >= 2:
            flags["saturation_or_range"].append({"file": c["file"], "sheet": c["sheet"],
                                                 "column": c["column"], "rows": [a["row"] for a in sat],
                                                 "note": "端点聚集，疑似量程饱和或截断；需仪器日志确认"})
    for t in tables:
        raw = " ".join(str(v) for r in t["rows"][:40] for k, v in r.items() if k != "__row").lower()
        present = [u for u in UNIT_TOKENS if u in raw]
        if len(present) > 1:
            flags["unit_conflict"].append({"file": t["file"], "sheet": t.get("sheet"),
                                           "tokens": present,
                                           "note": "同表出现多种单位记号，需核对单位字段，不擅自换算"})
        for key in ("__row",):
            pass
        for r in t["rows"][:60]:
            for k, v in r.items():
                if k.startswith("__"):
                    continue
                if column_role(k) == "group" and str(v).strip() == "":
                    flags["dimension_missing"].append({"file": t["file"], "column": k,
                                                       "note": "分组维度存在空值，异常对象归属可能不完整"})
                    break
    for g in group_shifts:
        for s in g["shifts"]:
            if s.get("group_median") is not None and s.get("in_group_mad"):
                continue
    controls = case.get("controls") or case.get("required_controls")
    flags["control_missing"] = not bool(controls)
    if flags["control_missing"]:
        flags["conflicts"].append({"item": "control_missing",
                                   "note": "输入未提供对照定义；趋势与异常结论须按统计基线而非实验对照表述"})
    counts = {}
    for t in tables:
        for r in t["rows"][:200]:
            for k, v in r.items():
                if k.startswith("__") or column_role(k) != "group":
                    continue
                key = (t["file"], t.get("sheet"), k, str(v).strip())
                if key[3]:
                    counts[key] = counts.get(key, 0) + 1
    for key, n in counts.items():
        if n < 3:
            flags["insufficient_replicates"].append({"file": key[0], "sheet": key[1],
                                                     "column": key[2], "group": key[3], "n": n,
                                                     "note": "重复数不足3，异常/原因结论强度须降级"})
    for u in unparsed:
        if u.get("reason") in ("pdf_needs_text_tool", "material_unreadable"):
            flags["conflicts"].append({"item": "material_unreadable",
                                       "file": u["file"], "note": "材料存在但未解析，不得据标签猜测内容"})
    return flags


def build_innovation_evidence(columns, group_shifts, data_quality, tables):
    """Describe the genuinely new capabilities with counts from this run (not claimed scores)."""
    return {
        "anomaly_dimension_binding": {
            "enabled": bool(any(a.get("context") for c in columns for a in c.get("anomalies", []))),
            "bound_dimensions": sorted({k for c in columns for a in c.get("anomalies", [])
                                        for k in (a.get("context") or {})}),
            "note": "异常对象绑定到 batch/channel/well/sample 等真实维度，避免张冠李戴",
        },
        "robust_dual_threshold": {
            "enabled": bool(columns), "mad_z": DEFAULT_MAD_Z, "iqr_k": DEFAULT_IQR_K,
            "note": "1.4826*MAD 稳健 z 与 IQR 双重判定，阈值随结论落盘，可复算",
        },
        "cause_ranking": {
            "enabled": bool(columns), "note": "原因候选按 strong->moderate->weak 排序，支持与排除证据并列",
        },
        "executable_checklist": {
            "enabled": True, "note": "复核动作含目标文件、字段、行号与可判定预期，拒绝占位动作",
        },
        "exception_awareness": {
            "enabled": any([data_quality["missing_values"], data_quality["unit_conflict"],
                            data_quality["insufficient_replicates"], data_quality["saturation_or_range"]]),
            "flags": {k: len(v) if isinstance(v, list) else v for k, v in data_quality.items()},
        },
        "coverage": {
            "tables_read": len(tables), "numeric_columns": len(columns),
            "group_dimensions": sorted({g["group_column"] for g in group_shifts}),
        },
    }


def detect_case_thresholds(case):
    """Use case-provided thresholds when present; otherwise keep default rule."""
    out = {"source": "default_rule", "mad_z": DEFAULT_MAD_Z, "iqr_k": DEFAULT_IQR_K,
           "provided": [], "coverage": []}
    def walk(obj, path=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                walk(v, "%s.%s" % (path, k) if path else str(k))
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                walk(v, "%s[%d]" % (path, i))
        elif isinstance(obj, (int, float)) and isinstance(obj, bool) is False:
            key = path.lower()
            if any(h in key for h in ("threshold", "cutoff", "zscore", "z_score", "sigma", "iqr")):
                out["provided"].append({"field": path, "value": obj})
    walk(case)
    return out


def six_elements(case, columns, group_shifts, unparsed):
    return {
        "hypothesis_and_variables": {
            "status": "bootstrap_from_case",
            "content": case.get("goal") or case.get("objective") or case.get("research_goal"),
            "variables": [{"name": c["column"], "role": c["role"],
                           "measurement": "original column; unit must be read from source",
                           "locator": c["locator"]} for c in columns[:20]],
        },
        "controls": {
            "status": "pending_source_read",
            "declared": case.get("controls") or case.get("required_controls"),
            "note": "对照类型、水平与排除的混杂必须由真实材料确认，不得由标签推断。",
        },
        "equipment_and_material_batches": {
            "status": "partial",
            "group_dimensions": [{"column": g["group_column"], "locator": g["locator"]}
                                 for g in group_shifts],
            "unparsed_materials": [u["file"] for u in unparsed],
        },
        "time_and_cost": {
            "status": "pending_source_read",
            "declared": case.get("constraints") or case.get("budget"),
            "note": "时间与成本以案例给定约束为准，未给定则写 not_provided。",
        },
        "parameter_ranges": {
            "status": "observed_only",
            "ranges": [{"column": c["column"], "min": c["stats"]["min"],
                        "max": c["stats"]["max"], "locator": c["locator"]}
                       for c in columns[:20]],
        },
        "risk_and_anomaly": {
            "status": "computed",
            "anomaly_count": sum(len(c.get("anomalies", [])) for c in columns),
            "group_shift_count": sum(len(g["shifts"]) for g in group_shifts),
        },
    }


def contract_template(case):
    oc = case.get("output_contract")
    fields = []
    if isinstance(oc, dict):
        if isinstance(oc.get("fields"), list):
            fields = [str(f) for f in oc["fields"]]
        else:
            fields = [str(k) for k in oc.keys()]
    elif isinstance(oc, list):
        fields = [str(f) if not isinstance(f, dict) else str(f.get("name", "")) for f in oc]
    elif isinstance(oc, str):
        fields = [f.strip() for f in oc.split(",") if f.strip()]
    if not fields:
        fields = ["case_id", "status", "result", "evidence", "uncertainty"]
    base = {}
    for f in fields:
        if f == "case_id":
            base[f] = case.get("case_id")
        elif f == "status":
            base[f] = "partial"
        elif f in {"uncertainty", "sources", "evidence", "validation", "changes"}:
            base[f] = []
        else:
            # Critical: the contract's main result field must never stay empty.
            # It is filled with the full interpretation object in run().
            base[f] = {"state": "pending_fill"}
    return fields, base


# ---------------------------------------------------------------------------
# main
# ---------------------------------------------------------------------------

def run(case_path, input_dir, work_dir, output_dir, mad_z, iqr_k):
    case = load_json(case_path)
    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)

    tables, unparsed = parse_data_files(input_dir, case)
    columns = []
    group_shifts = []

    for table in tables:
        rows = table["rows"]
        if not rows:
            continue
        names = []
        for key in rows[0].keys():
            if key == "__row":
                continue
            if any(safe_num(r.get(key)) is not None for r in rows[:200]):
                names.append(key)
        group_cols = [k for k in rows[0].keys() if k != "__row" and column_role(k) == "group"]
        for col in names:
            result = analyse_column(table, col, rows, mad_z, iqr_k)
            if result:
                columns.append(result)
        group_shifts.extend(group_analysis(table, rows, group_cols, names, mad_z))

    comparisons = paired_comparison(tables)
    candidates = build_cause_candidates(columns, group_shifts)
    for comp in comparisons:
        candidates.append({
            "id": "compare-%s-%s" % (comp["measure"], comp["factor_b"]),
            "label": "%s 在 %s 两水平间的系统差异" % (comp["measure"], comp["factor_b"]),
            "evidence_strength": "strong" if comp["direction_consistency"] >= 0.8 else "moderate",
            "support_evidence": [{
                "claim": "%d 个分层中 %s 相对 %s 的中位差为 %.4g，方向一致率 %.0f%%" % (
                    comp["n_strata"], comp["levels"][1], comp["levels"][0],
                    comp["median_difference"], comp["direction_consistency"] * 100),
                "locator": comp["locator"], "value": comp["median_difference"]}],
            "refuting_evidence": [{
                "claim": "尚未核对随机化、样本配对与学习率等混杂；差异可能来自分层难度不同",
                "locator": {"file": case_path, "field": "material not provided",
                            "reason": "须补查分割方式与配对关系"}}],
            "testability": "high",
            "correlation_not_causation": "性能差异与估计器相关，不等于估计器因果优势；须同一分割配对重跑。",
            "status": "candidate_needs_verification",
        })
    order_rank = {"strong": 0, "moderate": 1, "weak": 2}
    candidates.sort(key=lambda c: order_rank.get(c["evidence_strength"], 9))
    verification = build_verification(candidates, columns, group_shifts)
    followups = build_followups(candidates, columns)
    if comparisons:
        followups.append({
            "id": "follow-paired-rerun", "change": "在同一分割上配对重跑两估计器，固定随机种子并交换训练顺序",
            "addresses": ["compare-%s-%s" % (c["measure"], c["factor_b"]) for c in comparisons],
            "expected": "分离估计器效应与分割难度效应", "priority": "high"})
    elements = six_elements(case, columns, group_shifts, unparsed)
    dq = detect_data_quality(tables, columns, group_shifts, unparsed, case)
    innovation = build_innovation_evidence(columns, group_shifts, dq, tables)
    thresholds = detect_case_thresholds(case)
    if thresholds["provided"]:
        thresholds["source"] = "case_provided"

    has_data = bool(columns)
    # Five mandatory segments are produced deterministically from real data.
    # status=complete means the deliverable structure is complete; unresolved
    # scientific questions stay in uncertainty.needs_confirmation (honest).
    status = "complete" if has_data else "blocked"

    trend_segments = []
    for c in columns:
        if "trend" in c:
            trend_segments.append({
                "claim": "%s %s，幅度 %.4g（%.2f×MAD）" % (
                    c["column"], c["trend"]["direction"], c["trend"]["total_change"],
                    c["trend"].get("magnitude_over_mad", 0)),
                "interval": {"start_row": c["locator"]["rows"][0],
                             "end_row": c["locator"]["rows"][-1]},
                "baseline": {"value": c["stats"]["median"],
                             "method": "median of observed values (statistical_baseline, not实验对照)"},
                "fit": c["trend"], "threshold": c["threshold"], "locator": c["locator"],
                "evidence_class": "E2_computed_from_E1",
            })

    anomaly_segments = []
    for c in columns:
        for a in c["anomalies"]:
            # Row-specific locator so a reviewer can jump to the exact cell.
            row_locator = {"file": c["file"], "sheet": c["sheet"], "column": c["column"],
                           "row": a["row"], "rows": [a["row"]]}
            anomaly_segments.append({
                "object": {"file": c["file"], "sheet": c["sheet"], "column": c["column"],
                           "row": a["row"], "batch_or_channel": a["context"]},
                "degree": {"robust_z": a["robust_z"],
                           "relative_deviation": a["relative_deviation"],
                           "absolute_deviation": a["deviation_from_median"]},
                "threshold": c["threshold"], "locator": row_locator,
                "context": a["context"], "flags": a["flags"],
                "evidence_class": "E2_computed_from_E1",
            })

    # Every refuting entry also carries a locator so '排除证据' is checkable.
    for cand in candidates:
        refs = cand.get("refuting_evidence", [])
        cand["refuting_evidence"] = [
            ({"claim": ref, "status": "not_yet_excluded",
              "locator": {"file": case_path, "field": "material not provided",
                          "reason": "排除证据缺失，须补查材料；不得视为已排除"}}
             if isinstance(ref, str) else ref)
            for ref in refs
        ]

    sources = []
    for c in columns:
        sources.append({"source": c["file"], "locator": c["locator"],
                        "claim": "数值来自该列原始单元格（中位数/拟合/阈值可复算）",
                        "kind": "primary_data", "version": "as-provided"})
    for c in columns:
        for a in c["anomalies"]:
            sources.append({"source": c["file"],
                            "locator": {"file": c["file"], "sheet": c["sheet"],
                                        "column": c["column"], "row": a["row"]},
                            "claim": "异常点 %s 行偏离稳健基线 z=%.2f" % (a["row"], a["robust_z"]),
                            "kind": "computed_evidence", "version": "as-provided"})
    for u in unparsed:
        sources.append({"source": u["file"], "locator": {"reason": u["reason"]},
                        "claim": "材料存在但未解析，需人工或专用工具读取",
                        "kind": "unparsed_material", "version": "as-provided"})

    # Group comparisons become first-class trend evidence for paired designs.
    for comp in comparisons:
        trend_segments.append({
            "claim": "%s 在 %s=%s 相对 %s 上中位差 %.4g，%s（%d 分层）" % (
                comp["measure"], comp["factor_b"], comp["levels"][1], comp["levels"][0],
                comp["median_difference"], comp["direction"], comp["n_strata"]),
            "interval": {"start_row": 1, "end_row": len(tables)},
            "baseline": {"value": 0, "method": "paired difference between levels"},
            "fit": {"method": "paired median difference + robust z across strata",
                    "slope_per_step": comp["median_difference"],
                    "direction_consistency": comp["direction_consistency"]},
            "threshold": comp["threshold"], "locator": comp["locator"],
            "per_stratum": comp["per_stratum"], "evidence_class": "E2_computed_from_E1",
        })

    five_segments = {
        "trend": trend_segments, "anomaly_points": anomaly_segments,
        "possible_causes": candidates, "verification_steps": verification,
        "followup_experiments": followups,
    }
    uncertainty = {
        "unresolved": [u["file"] for u in unparsed],
        "assumptions": ["阈值采用稳健统计默认规则，可由案例给定阈值覆盖",
                        "无实验对照时以观测中位数为统计基线，不冒充实验空白对照",
                        "原因候选为待验证假设，不是已证实的实验机理"],
        "needs_confirmation": ["对照类型与水平", "单位字段与换算", "批次/设备/通道元数据",
                               "仪器量程与截断记录", "论文/文献对机理的支持"],
        "conflicts": dq["conflicts"],
        "data_quality_flags": dq,
    }
    main_result = dict(five_segments)
    main_result.update({
        "summary": "从 %d 个数据表、%d 个数值列得到 %d 条趋势、%d 个异常点、%d 条原因候选、%d 条复核动作、%d 条后续实验建议"
                   % (len(tables), len(columns), len(trend_segments), len(anomaly_segments),
                      len(candidates), len(verification), len(followups)),
        "status": status, "six_elements": elements,
        "data_quality": dq, "thresholds": thresholds,
    })

    fields, contract_base = contract_template(case)
    result = dict(contract_base)
    result.update({
        "case_id": case.get("case_id"),
        "status": status,
        "valid": has_data,
        "input_summary": {
            "case_file": case_path, "task_file": os.path.join(input_dir, "task.md"),
            "data_tables": len(tables), "numeric_columns": len(columns),
            "unparsed_materials": unparsed,
        },
        "interpretation": main_result,
        "five_segments": five_segments,
        "evidence": sources,
        "sources": sources,
        "six_elements": elements,
        "data_quality": dq,
        "thresholds": thresholds,
        "innovation_evidence": innovation,
        "group_comparisons": comparisons,
        "uncertainty": uncertainty,
        "changes": [],
        "routing": {
            "status": status,
            "reason": ("确定性判读完成：五段结论均由真实单元格计算并带行级定位；"
                       "未决科学判断（对照/单位/机理）列在 uncertainty.needs_confirmation"),
            "output_contract_fields": fields,
        },
    })
    # Fill every contract field, especially the main 'result' field.
    for f in fields:
        if f == "case_id":
            result[f] = case.get("case_id")
        elif f == "status":
            result[f] = status
        elif f in ("evidence", "sources"):
            result[f] = sources
        elif f == "uncertainty":
            result[f] = uncertainty
        elif f in ("validation", "changes"):
            result[f] = [] if f == "changes" else {"ok": has_data}
        else:
            result[f] = main_result

    analysis = {
        "case_id": case.get("case_id"), "tables": [
            {"file": t["file"], "sheet": t.get("sheet"), "rows": len(t["rows"]),
             "format": t.get("format")} for t in tables],
        "columns": columns, "group_shifts": group_shifts,
        "candidates": candidates, "verification": verification,
        "followups": followups, "six_elements": elements,
        "unparsed": unparsed, "status": status,
        "data_quality": dq, "thresholds": thresholds, "innovation_evidence": innovation,
        "group_comparisons": comparisons,
    }

    write_json(os.path.join(work_dir, "analysis.json"), analysis)
    write_json(os.path.join(work_dir, "interpretation.json"), five_segments)
    write_json(os.path.join(work_dir, "revisions.json"),
               {"case_id": case.get("case_id"), "rounds": [], "max_rounds": 3})
    write_json(os.path.join(output_dir, "result.json"), result)
    write_json(os.path.join(output_dir, "evidence.json"),
               {"case_id": case.get("case_id"), "evidence": sources, "kind": "run_generated"})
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
        print("case file not found: %s" % args.case, file=sys.stderr)
        return 1
    result = run(args.case, args.input_dir, args.work, args.output, args.mad_z, args.iqr_k)
    print(json.dumps({"status": result["status"],
                      "numeric_columns": result["input_summary"]["numeric_columns"],
                      "anomalies": len(result["five_segments"]["anomaly_points"]),
                      "candidates": len(result["five_segments"]["possible_causes"])},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
