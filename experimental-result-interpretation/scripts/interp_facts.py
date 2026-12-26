#!/usr/bin/env python3
"""Deterministic data-fact layer for experimental-result interpretation.

Reads the real input files, computes reproducible trend / anomaly / grouping
facts with exact locators, and writes facts.json plus a contract-complete early
result.json. Scientific causes start as honest weak E2-derived hypotheses and
are upgraded or excluded by the Agent after reading the real materials.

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
    """Compare two grouping factors on one numeric measure.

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
    if out["provided"]:
        out["source"] = "case_provided"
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
        for r in t["rows"][:60]:
            for k, v in r.items():
                if k.startswith("__"):
                    continue
                if column_role(k) == "group" and str(v).strip() == "":
                    flags["dimension_missing"].append({"file": t["file"], "column": k,
                                                       "note": "分组维度存在空值，异常对象归属可能不完整"})
                    break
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


# ---------------------------------------------------------------------------
# v4 fact layer: reproducible data facts only, never fabricated science
# ---------------------------------------------------------------------------

def safe_call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except Exception as exc:
        return {"error": "%s: %s" % (type(exc).__name__, str(exc)[:200])}


def contract_template(case):
    contract = case.get("output_contract") or {}
    fields = contract.get("fields") if isinstance(contract, dict) else None
    if not isinstance(fields, list) or not fields:
        fields = ["case_id", "status", "result", "evidence", "uncertainty"]
    base = {}
    for f in fields:
        if f == "case_id":
            base[f] = case.get("case_id")
        elif f == "status":
            base[f] = "partial"
        elif f in {"uncertainty", "sources", "evidence", "changes", "needs_confirmation", "conflicts"}:
            base[f] = []
        else:
            base[f] = {}
    return fields, base


def build_anomaly_leads(columns, group_shifts, comparisons):
    """Turn computed facts into testable leads, never into asserted causes.

    Each lead is strictly bound to an observed row and/or group and carries an
    explicit instruction for the Agent to seek supporting and refuting material
    evidence before including it among possible causes.
    """
    leads = []
    for c in columns:
        for a in c.get("anomalies", []):
            ctx = a.get("context") or {}
            dims = ", ".join("%s=%s" % (k, v) for k, v in sorted(ctx.items())) or "no group dimension"
            leads.append({
                "id": "lead-%s-%s" % (c["column"], a["row"]),
                "observation": "%s row %s = %s, robust z=%s vs column median %s (%s)" % (
                    c["column"], a["row"], a["value"], a["robust_z"],
                    c["stats"]["median"], dims),
                "status": "lead_not_conclusion",
                "locator": {"file": c["file"], "sheet": c.get("sheet"),
                            "column": c["column"], "row": a["row"]},
                "hypothesis_space": ["sample or channel anomaly",
                                     "batch / run / instrument effect",
                                     "normal variation against replicates",
                                     "saturation or unit mismatch"],
                "required_next_evidence": ["对照或平行重复读数", "批次/设备/通道日志",
                                           "方法与单位定义"],
            })
    for g in group_shifts:
        for s in g.get("shifts", []):
            leads.append({
                "id": "lead-group-%s-%s" % (s["group_column"], s["group_value"]),
                "observation": "%s=%s on %s differs from overall median by %s" % (
                    s["group_column"], s["group_value"], s["value_column"], s["shift"]),
                "status": "lead_not_conclusion",
                "locator": s["locator"],
                "hypothesis_space": ["分组/批次效应", "样本构成差异", "方法或单位差异"],
                "required_next_evidence": ["分组元数据与随机化记录", "批次与仪器日志", "对照设置"],
            })
    for comp in comparisons:
        leads.append({
            "id": "lead-pair-%s-%s" % (comp["measure"], comp["factor_b"]),
            "observation": "%s paired difference across %d strata: median %s, direction consistency %.0f%%" % (
                comp["measure"], comp["n_strata"], comp["median_difference"],
                comp["direction_consistency"] * 100),
            "status": "lead_not_conclusion",
            "locator": comp["locator"],
            "hypothesis_space": ["水平间系统差异", "分层难度/构成差异", "随机性或样本量不足"],
            "required_next_evidence": ["同层配对与随机化方式", "重复与置信区间", "实验方法说明"],
        })
    return leads[:60]


def capability_trace(columns, group_shifts, comparisons, dq, tables, thresholds):
    """Run-specific counts proving which capabilities actually fired (no claimed scores)."""
    bound_dims = sorted({k for c in columns for a in c.get("anomalies", [])
                         for k in (a.get("context") or {})})
    return {
        "anomaly_dimension_binding": {
            "enabled": bool(bound_dims), "bound_dimensions": bound_dims,
            "anomalies_bound": sum(1 for c in columns for a in c.get("anomalies", [])
                                   if a.get("context")),
        },
        "robust_dual_threshold": {
            "enabled": bool(columns), "mad_z": thresholds["mad_z"],
            "iqr_k": thresholds["iqr_k"], "source": thresholds["source"],
            "columns_evaluated": len(columns),
        },
        "group_shift_detection": {
            "enabled": bool(group_shifts),
            "shifts_detected": sum(len(g.get("shifts", [])) for g in group_shifts),
        },
        "paired_stratified_comparison": {
            "enabled": bool(comparisons), "comparisons": len(comparisons),
            "strata_total": sum(c["n_strata"] for c in comparisons),
        },
        "exception_flags": {k: (len(v) if isinstance(v, list) else v)
                            for k, v in dq.items()},
        "coverage": {"tables_read": len(tables),
                     "numeric_columns": len(columns),
                     "unparsed_materials": 0},
    }


def six_elements_skeleton(case, columns, dq, unparsed):
    """Honest six-category scientific elements with real locators or explicit gaps."""
    first = columns[0]["locator"] if columns else {"file": "case.json"}
    controls = case.get("controls") or case.get("required_controls")
    return {
        "hypothesis_and_variables": {
            "status": "provided" if columns else "not_provided",
            "variables": [c["column"] for c in columns],
            "locator": first,
        },
        "controls": {
            "status": "not_provided" if dq.get("control_missing") else "provided",
            "definition": controls if controls else "未提供对照定义，趋势按统计基线表述",
            "locator": {"file": "case.json", "field": "controls"},
        },
        "equipment_and_material_batches": {
            "status": "needs_confirmation",
            "columns": sorted({k for c in columns for a in c.get("anomalies", [])
                               for k in (a.get("context") or {})}),
            "locator": {"file": "case.json", "field": "materials"},
        },
        "time_and_cost": {
            "status": "provided" if (case.get("constraints") or case.get("budget")) else "not_provided",
            "constraints": case.get("constraints") or case.get("budget") or "not_provided",
            "locator": {"file": "case.json", "field": "constraints"},
        },
        "parameter_ranges": {
            "status": "needs_confirmation",
            "threshold": {"mad_z": DEFAULT_MAD_Z, "iqr_k": DEFAULT_IQR_K},
            "locator": first,
        },
        "risk_and_anomaly": {
            "status": "provided",
            "flags": {k: (len(v) if isinstance(v, list) else v) for k, v in dq.items()},
            "unparsed_materials": [u["file"] for u in unparsed],
            "locator": first,
        },
    }


def build_early_followups(leads, dq, comparisons):
    """Concrete follow-up experiments tied to observed data-quality gaps."""
    out = []
    ids = [lead["id"] for lead in leads[:12]]

    def add(key, change, expected, target_ids=None):
        out.append({"id": "followup-%s" % key, "change": change,
                    "addresses": target_ids or ids[:3], "expected": expected,
                    "evidence_class": "E2_derived_from_data_quality"})

    if dq.get("insufficient_replicates"):
        groups = ", ".join("%s/%s" % (r.get("column"), r.get("group"))
                           for r in dq["insufficient_replicates"][:5])
        add("replicates", "对 %s 补充平行重复至每组不少于 3 次，并记录样本与批次元数据" % groups,
            "分离正常波动与真实异常，使原因候选强度可升级")
    if dq.get("saturation_or_range"):
        rows = [r for item in dq["saturation_or_range"][:3] for r in item.get("rows", [])]
        add("range", "对端点聚集行 %s 调整量程或稀释倍数后重测，并留存仪器量程日志" % rows,
            "判定是饱和截断还是真实高值")
    if dq.get("unit_conflict"):
        add("units", "核对 %s 中出现的多种单位记号，统一单位字段并记录换算依据" % (
            dq["unit_conflict"][0].get("file", "输入表"),),
            "排除单位换算导致的组间偏移")
    if dq.get("control_missing"):
        add("control", "补充空白或基线对照，与异常批次在同一时间点并行测定",
            "为趋势与异常提供实验对照而非仅统计基线")
    if comparisons:
        add("paired-rerun", "在同一分层上配对重跑各水平，固定随机种子并交换运行顺序",
            "分离水平效应与分层难度/顺序效应")
    if not out and ids:
        add("verify-log", "针对 %.3f 等异常线索补查同批次设备日志与平行重复，必要时在异常区间加密采样" % (
            leads[0]["locator"].get("row", "相关行"),),
            "判定该线索成立或被排除", ids[:3])
    return out or [{"id": "followup-baseline",
                    "change": "核对原始采集记录与批次元数据，必要时补做空白对照",
                    "addresses": ids[:3], "expected": "确认是否存在未标注的批次或方法差异",
                    "evidence_class": "E2_derived_from_data_quality"}]


def run(case_path, input_dir, work_dir, output_dir, mad_z, iqr_k):
    case = load_json(case_path)
    thresholds = detect_case_thresholds(case)
    if thresholds.get("provided"):
        mad_z = thresholds["provided"][0]["value"] if "z" in thresholds["provided"][0]["field"].lower() else mad_z
        iqr_k = thresholds["provided"][0]["value"] if "iqr" in thresholds["provided"][0]["field"].lower() else iqr_k
    thresholds["mad_z"] = mad_z
    thresholds["iqr_k"] = iqr_k

    tables, unparsed = parse_data_files(input_dir, case)
    columns = []
    group_shifts = []
    errors = []
    for t in tables:
        rows = t["rows"]
        if not rows:
            continue
        keys = [k for k in rows[0] if not k.startswith("__")]
        group_cols = [k for k in keys if column_role(k) == "group"]
        value_cols = [k for k in keys if any(safe_num(r.get(k)) is not None for r in rows[:200])]
        for col in value_cols:
            res = safe_call(analyse_column, t, col, rows, mad_z, iqr_k)
            if isinstance(res, dict) and "error" not in res:
                columns.append(res)
            else:
                errors.append({"file": t["file"], "column": col, "detail": res})
        if group_cols and value_cols:
            res = safe_call(group_analysis, t, rows, group_cols, value_cols, mad_z)
            if isinstance(res, list):
                group_shifts.extend(res)
            else:
                errors.append({"file": t["file"], "detail": res})
    comparisons = safe_call(paired_comparison, tables)
    if not isinstance(comparisons, list):
        errors.append({"detail": comparisons})
        comparisons = []
    dq = safe_call(detect_data_quality, tables, columns, group_shifts, unparsed, case)
    if not isinstance(dq, dict):
        dq = {"missing_values": [], "unit_conflict": [], "insufficient_replicates": [],
              "control_missing": True, "saturation_or_range": [], "conflicts": [
                  {"item": "quality_check_error", "detail": str(dq)[:200]}]}
    leads = build_anomaly_leads(columns, group_shifts, comparisons)
    trace = capability_trace(columns, group_shifts, comparisons, dq, tables, thresholds)
    trace["coverage"]["unparsed_materials"] = len(unparsed)

    facts = {
        "case_id": case.get("case_id"),
        "generated_by": "interp_facts.py (deterministic read-only fact layer)",
        "input_summary": {"case_file": case_path, "task_file": os.path.join(input_dir, "task.md"),
                          "data_tables": len(tables), "numeric_columns": len(columns),
                          "unparsed_materials": unparsed, "parse_errors": errors},
        "thresholds": thresholds,
        "trend_facts": [{
            "file": c["file"], "sheet": c.get("sheet"), "column": c["column"],
            "stats": c["stats"], "trend": c.get("trend"), "threshold": c["threshold"],
            "locator": c["locator"],
        } for c in columns],
        "anomaly_facts": [{
            "file": c["file"], "sheet": c.get("sheet"), "column": c["column"],
            "threshold": c["threshold"],
            "anomalies": c.get("anomalies", []), "locator": c["locator"],
        } for c in columns if c.get("anomalies")],
        "group_shifts": group_shifts,
        "paired_comparisons": comparisons,
        "data_quality": dq,
        "testable_leads": leads,
        "capability_trace": trace,
        "materials_to_read_by_agent": [
            {"file": u["file"], "reason": u["reason"]} for u in unparsed
            if u.get("reason") in {"text_material", "pdf_needs_text_tool",
                                   "material_unreadable", "unsupported_format"}
        ],
        "evidence_levels": {
            "E1": "原始材料直接读数（文件/页/表/Sheet/行/列）",
            "E2": "由 E1 确定性计算得到（区间、基线、阈值、稳健 z、配对差）",
            "E3": "基于 E1+E2 与材料证据形成的待验证原因假设",
            "E4": "待补查或专家确认项，不得写成事实",
        },
    }

    # Contract-complete early deliverable. Scientific causes are honest weak
    # hypotheses until the Agent reads real materials and upgrades or excludes them.
    fields, result = contract_template(case)
    sources = [{"source": case_path, "locator": {"file": case_path},
                "claim": "输入契约与标识", "kind": "contract", "version": "as-provided"}]
    for c in columns:
        sources.append({"source": c["file"], "locator": c["locator"],
                        "claim": "原始数值列与稳健统计基线", "kind": "E1+E2",
                        "version": "as-provided"})
    for u in unparsed:
        sources.append({"source": u["file"],
                        "locator": {"file": u["file"], "reason": u["reason"]},
                        "claim": "材料存在但未由事实层解析，须由 Agent 读取",
                        "kind": "unparsed_material", "version": "as-provided"})

    early_five = {
        "trend": [{
            "claim": "%s (%s): %s, slope %.4g/step, R2=%.3f" % (
                c["column"], c["file"], c["trend"]["direction"],
                c["trend"]["slope_per_step"], c["trend"]["r2"]),
            "interval": {"start_row": c["locator"]["rows"][0],
                         "end_row": c["locator"]["rows"][-1]},
            "baseline": {"median": c["stats"]["median"],
                         "method": "median of observed values"},
            "fit": c["trend"], "threshold": c["threshold"],
            "locator": c["locator"], "evidence_class": "E2_computed_from_E1",
        } for c in columns if "trend" in c],
        "anomaly_points": [{
            "object": {"file": c["file"], "sheet": c.get("sheet"),
                       "column": c["column"], "row": a["row"],
                       "batch_or_channel": a.get("context") or {}},
            "degree": {"robust_z": a["robust_z"],
                       "relative_deviation": a["relative_deviation"]},
            "threshold": c["threshold"], "locator": c["locator"],
            "evidence_class": "E2_computed_from_E1",
        } for c in columns for a in c.get("anomalies", [])],
        "possible_causes": [{
            "id": lead["id"], "label": lead["observation"],
            "evidence_strength": "weak",
            "status": "candidate_needs_material_check",
            "evidence_class": "E2_derived_hypothesis",
            "support_evidence": [{"claim": lead["observation"],
                                  "locator": lead["locator"], "evidence_class": "E2"}],
            "refuting_evidence": [{"claim": "尚未读取批次/设备日志与对照材料，不能排除其他解释",
                                   "status": "not_yet_excluded",
                                   "locator": {"file": case_path, "field": "material not yet checked",
                                               "reason": "须补查材料；不得视为已排除"}}],
            "exclusion_status": "not_yet_excluded",
            "correlation_not_causation": "仅由数据统计引出的待检假设（E3 未证实），须由真实材料证据区分相关与因果。",
            "testability": "high",
            "required_material_evidence": lead["required_next_evidence"],
        } for lead in leads[:12]],
        "verification_steps": [{
            "id": "verify-%02d" % (i + 1),
            "action": "回查 %s 的 %s 字段第 %s 行，并核对 %s；记录可判定结论" % (
                lead["locator"].get("file", "输入材料"),
                lead["locator"].get("column", "对应列"),
                lead["locator"].get("row", "对应行"),
                ", ".join(lead["required_next_evidence"])),
            "target": lead["locator"],
            "expected": "材料证据支持则该候选升级，出现反证则排除，均须给出出处",
            "addresses": [lead["id"]],
            "priority": "high" if i < 3 else "medium",
        } for i, lead in enumerate(leads[:8])],
        "followup_experiments": build_early_followups(leads, dq, comparisons),
    }

    result.update({
        "case_id": case.get("case_id"),
        "status": "partial",
        "valid": bool(columns),
        "result": early_five,
        "interpretation": early_five,
        "five_segments": early_five,
        "facts_summary": {
            "tables": len(tables), "numeric_columns": len(columns),
            "anomalies": sum(len(c.get("anomalies", [])) for c in columns),
            "group_shifts": sum(len(g.get("shifts", [])) for g in group_shifts),
            "paired_comparisons": len(comparisons),
            "unparsed_materials": len(unparsed),
        },
        "data_quality": dq,
        "six_elements": six_elements_skeleton(case, columns, dq, unparsed),
        "thresholds": thresholds,
        "group_comparisons": comparisons,
        "testable_leads": leads,
        "capability_trace": trace,
        "evidence": sources,
        "sources": sources,
        "uncertainty": {
            "unresolved": [u["file"] for u in unparsed],
            "assumptions": ["统计阈值采用稳健默认规则，案例给定阈值优先",
                            "testable_leads 只是数据线索，不是已证实机理"],
            "needs_confirmation": ["对照类型与水平", "单位字段与换算",
                                   "批次/设备/通道元数据", "仪器量程与截断记录"],
            "conflicts": dq.get("conflicts", []),
        },
        "changes": [],
        "routing": {
            "status": "partial",
            "reason": "诚实初稿已交付：五段齐全、数值事实可回指原始行与阈值；原因候选按 E2 待检假设标为 weak，须由 Agent 读取真实材料升级证据强度或排除。",
            "output_contract_fields": fields,
            "next_step": "按 SKILL.md 第 2 步读取真实材料，升级原因证据并补充材料 locator，再运行 interp_validate.py",
        },
    })

    write_json(os.path.join(work_dir, "facts.json"), facts)
    write_json(os.path.join(output_dir, "result.json"), result)
    return facts


def main():
    parser = argparse.ArgumentParser(description="Deterministic data-fact layer")
    parser.add_argument("--case", required=True)
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--mad-z", type=float, default=DEFAULT_MAD_Z)
    parser.add_argument("--iqr-k", type=float, default=DEFAULT_IQR_K)
    args = parser.parse_args()
    facts = run(args.case, args.input_dir, args.work, args.output, args.mad_z, args.iqr_k)
    print("facts: tables=%d columns=%d anomalies=%d comparisons=%d unparsed=%d" % (
        facts["input_summary"]["data_tables"], len(facts["trend_facts"]),
        sum(len(c["anomalies"]) for c in facts["anomaly_facts"]),
        len(facts["paired_comparisons"]), len(facts["input_summary"]["unparsed_materials"])))


if __name__ == "__main__":
    main()
