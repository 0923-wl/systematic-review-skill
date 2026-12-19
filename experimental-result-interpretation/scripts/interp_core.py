#!/usr/bin/env python3
"""Pure parsing and robust-statistics core shared by the interpretation scripts.

Standard library only. Every reader records the real file / sheet / column /
row so downstream evidence cards can point at an auditable cell. No case names,
no fabricated values, no network access.
"""
import csv, json, math, os, re, statistics, zipfile
from xml.etree import ElementTree as ET

NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NS_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"
DEFAULT_MAD_Z, DEFAULT_IQR_K, MIN_POINTS = 3.5, 1.5, 5
RULES_REF = "references/interpretation-rules.md"
TEXT_EXTS = {".md", ".m", ".py", ".log", ".yaml", ".yml"}
GROUP_HINTS = ("batch", "channel", "well", "sample", "replicate", "rep", "group", "plate",
               "run", "day", "operator", "instrument", "condition", "site", "批次", "通道",
               "孔位", "样本", "重复", "分组", "仪器", "条件")
TIME_HINTS = ("time", "date", "cycle", "step", "index", " no", "id", "时间", "序号", "循环")
VALUE_HINTS = ("value", "reading", "signal", "response", "intensity", "absorbance", "force",
               "displacement", "accuracy", "score", "rate", "读数", "信号", "吸光度")


def load_json(path):
    with open(path, "r", encoding="utf-8-sig") as fh: return json.load(fh)


def write_json(path, obj):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2, default=str); fh.write("\n")


def safe_num(value):
    if value is None: return None
    if isinstance(value, bool): return float(value)
    if isinstance(value, (int, float)):
        return None if (isinstance(value, float) and math.isnan(value)) else float(value)
    text = str(value).strip().replace(",", "")
    if text == "" or text.lower() in {"na", "n/a", "nan", "none", "null", "-", "---", "missing"}: return None
    try: return float(text)
    except ValueError: return None


def column_role(name):
    lower = str(name).lower()
    if any(h.lower() in lower for h in GROUP_HINTS): return "group"
    if any(h.lower() in lower for h in TIME_HINTS): return "order"
    if any(h.lower() in lower for h in VALUE_HINTS): return "value"
    return "unknown"


def robust_stats(values):
    vals = [v for v in values if v is not None]
    if not vals: return None
    med = statistics.median(vals)
    sigma = 1.4826 * statistics.median([abs(v - med) for v in vals]) if len(vals) > 1 else 0.0
    if sigma <= 0: sigma = statistics.pstdev(vals) if len(vals) > 1 else 0.0
    return {"n": len(vals), "median": med, "mean": statistics.fmean(vals), "mad": sigma,
            "min": min(vals), "max": max(vals), "sd": statistics.pstdev(vals) if len(vals) > 1 else 0.0}


def linear_fit(values):
    pts = [(i, v) for i, v in enumerate(values) if v is not None]
    if len(pts) < 3: return None
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    mx, my = statistics.fmean(xs), statistics.fmean(ys)
    den = sum((x - mx) ** 2 for x in xs)
    if den == 0: return None
    slope = sum((x - mx) * (y - my) for x, y in pts) / den
    pred = [my - slope * mx + slope * x for x in xs]
    ss_tot = sum((y - my) ** 2 for y in ys)
    ss_res = sum((y - p) ** 2 for y, p in zip(ys, pred))
    return {"slope_per_step": slope, "intercept": my - slope * mx,
            "r2": 1 - ss_res / ss_tot if ss_tot > 0 else 1.0,
            "total_change": slope * (len(pts) - 1), "n": len(pts)}


def change_point(values):
    pts = [(i, v) for i, v in enumerate(values) if v is not None]
    if len(pts) < 6: return None
    ys, best = [p[1] for p in pts], None
    for cut in range(2, len(pts) - 1):
        left, right = ys[:cut], ys[cut:]
        diff = statistics.fmean(right) - statistics.fmean(left)
        pooled = math.sqrt((statistics.pvariance(left) + statistics.pvariance(right)) / 2) or 1e-12
        score = abs(diff) / pooled
        if best is None or score > best["score"]:
            best = {"index": cut, "left_mean": statistics.fmean(left),
                    "right_mean": statistics.fmean(right), "delta": diff, "score": score}
    return best


def plateau(values, fit):
    pts = [v for v in values if v is not None]
    if len(pts) < 8 or fit is None: return None
    tail = pts[-max(3, len(pts) // 5):]
    tail_fit = linear_fit(tail)
    if tail_fit is None: return None
    scale = robust_stats(pts)["mad"] or 1e-12
    return {"tail_start": len(pts) - len(tail), "tail_slope": tail_fit["slope_per_step"],
            "tail_slope_over_mad": tail_fit["slope_per_step"] / scale,
            "is_plateau": abs(tail_fit["slope_per_step"]) <= 0.1 * scale}


def iqr_bounds(values, k=DEFAULT_IQR_K):
    vals = sorted(v for v in values if v is not None)
    if len(vals) < 4: return None
    mid = len(vals) // 2
    q1, q3 = statistics.median(vals[:mid]), statistics.median(vals[mid:])
    return q1 - k * (q3 - q1), q3 + k * (q3 - q1)


def clamp_inputs(rows, values, limit=20):
    return {"rows": list(rows)[:limit], "values": list(values)[:limit]}


def thr(threshold_value, source, anchor):
    return {"value": threshold_value, "source": source, "reference": "%s#%s" % (RULES_REF, anchor)}


def ev_card(locator, basis="E2", rule=None, inputs=None, result=None, threshold=None, caveat=None):
    """Unified evidence card: locator + derivation + threshold + basis + caveat."""
    card = {"locator": locator or {}, "basis": basis}
    if rule is not None: card["derivation"] = {"rule": rule, "inputs": inputs or {}, "result": result or {}}
    if threshold is not None: card["threshold"] = threshold
    if caveat is not None: card["caveat"] = caveat
    return card


def read_delimited(path, delimiter=None):
    delim = delimiter or ("\t" if path.lower().endswith((".tsv", ".dat")) else ",")
    with open(path, "r", encoding="utf-8-sig", errors="replace", newline="") as fh:
        sample = fh.read(4096); fh.seek(0)
        if delim == "," and "\t" in sample and sample.count("\t") > sample.count(","): delim = "\t"
        rows = list(csv.reader(fh, delimiter=delim))
    if not rows: return []
    header = [c.strip() for c in rows[0]]
    header = [h or "col_%d" % (i + 1) for i, h in enumerate(header)] if any(header) else \
             ["col_%d" % (i + 1) for i in range(len(rows[0]))]
    out = []
    for r_idx, row in enumerate(rows[1:], start=2):
        if not any(cell.strip() for cell in row): continue
        rec = {"__row": r_idx}
        for i, name in enumerate(header): rec[name] = row[i] if i < len(row) else ""
        for i in range(len(header), len(row)): rec["extra_%d" % i] = row[i]
        out.append(rec)
    return out


def xlsx_shared_strings(zf):
    if "xl/sharedStrings.xml" not in zf.namelist(): return []
    root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
    return ["".join(t.text or "" for t in si.iter(NS_MAIN + "t")) for si in root.findall(NS_MAIN + "si")]


def xlsx_sheets(zf):
    wb = ET.fromstring(zf.read("xl/workbook.xml"))
    rels = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
    targets = {r.get("Id"): r.get("Target") for r in rels.findall(NS_PKG_REL + "Relationship")}
    out = []
    for sh in wb.find(NS_MAIN + "sheets").findall(NS_MAIN + "sheet"):
        tgt = targets.get(sh.get(NS_REL + "id"), "")
        out.append((sh.get("name"), tgt if tgt.startswith("xl/") else "xl/" + tgt.lstrip("/")))
    return out


def read_xlsx(path, max_rows=5000, issues=None):
    """Pure-stdlib XLSX reader; cached values only, multi-letter columns kept.

    A formula cell without a cached value is reported via `issues` as
    formula_no_cached_value; no value is ever invented for it.
    """
    tables = []
    with zipfile.ZipFile(path) as zf:
        shared = xlsx_shared_strings(zf)
        for name, member in xlsx_sheets(zf):
            if member not in zf.namelist(): continue
            data = ET.fromstring(zf.read(member)).find(NS_MAIN + "sheetData")
            if data is None: continue
            rows, formula_cells = [], []
            for row_el in data.findall(NS_MAIN + "row"):
                rec = {"__row": int(row_el.get("r") or len(rows) + 1)}
                for cell in row_el.findall(NS_MAIN + "c"):
                    m = re.match(r"[A-Z]+", cell.get("r") or "")
                    col = m.group(0) if m else "A"
                    ref = cell.get("r") or "%s%d" % (col, rec["__row"])
                    v_el, is_el = cell.find(NS_MAIN + "v"), cell.find(NS_MAIN + "is")
                    if cell.find(NS_MAIN + "f") is not None and not ((v_el.text or "").strip() if v_el is not None else ""):
                        formula_cells.append(ref)
                    if cell.get("t") == "s" and v_el is not None:
                        try: value = shared[int(v_el.text)]
                        except (ValueError, IndexError): value = ""
                    elif cell.get("t") == "inlineStr" and is_el is not None:
                        value = "".join(t.text or "" for t in is_el.iter(NS_MAIN + "t"))
                    else: value = (v_el.text or "") if v_el is not None else ""
                    rec[col] = value
                rows.append(rec)
                if len(rows) >= max_rows: break
            if not rows: continue
            first = rows[0]
            cells = [v for k, v in first.items() if k != "__row"]
            text_count = sum(1 for v in cells if v and safe_num(v) is None)
            keys = sorted((k for k in first if k != "__row"), key=lambda c: (len(c), c))
            if cells and text_count >= max(1, len(cells) * 0.6):
                header = [str(first.get(k, "col_%s" % k)) for k in keys]
                body = []
                for rec in rows[1:]:
                    item, letters = {"__row": rec["__row"]}, {}
                    for i, key in enumerate(sorted((k for k in rec if k != "__row"), key=lambda c: (len(c), c))):
                        col_name = header[i] if i < len(header) else "col_%s" % key
                        item[col_name], letters[col_name] = rec[key], key
                    item["__col_letters"] = letters; body.append(item)
            else: body = rows
            tables.append({"sheet": name, "rows": body})
            if formula_cells and issues is not None:
                issues.append({"file": path, "sheet": name,
                               "reason": "formula_no_cached_value",
                               "cells": formula_cells[:20], "count": len(formula_cells),
                               "handling": "公式单元格无缓存值，不自行计算；需用平台工具读取后确认"})
    return tables


def read_json_data(path):
    obj, tables = load_json(path), []
    if isinstance(obj, list) and obj and isinstance(obj[0], dict):
        tables.append({"sheet": "records", "rows": obj})
    elif isinstance(obj, dict):
        for key, val in obj.items():
            if isinstance(val, list) and val and isinstance(val[0], dict):
                tables.append({"sheet": str(key), "rows": val})
            elif isinstance(val, list) and val and all(safe_num(v) is not None for v in val):
                tables.append({"sheet": str(key), "rows": [{"__row": i + 1, "value": v}
                                                            for i, v in enumerate(val)]})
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
            if not os.path.islink(path): found.append(path)
    return sorted(found)


def parse_data_files(input_dir, case):
    tables, unparsed, declared = [], [], []
    for key in ("materials", "files", "artifacts", "inputs", "data_files", "attachments"):
        val = case.get(key)
        if isinstance(val, list): declared.extend([x for x in val if isinstance(x, str)])
        elif isinstance(val, dict):
            for v in val.values():
                if isinstance(v, str): declared.append(v)
                elif isinstance(v, dict) and isinstance(v.get("path"), str): declared.append(v["path"])
    for path in discover_input_files(input_dir):
        name = os.path.basename(path)
        if name in {"case.json", "task.md", "metadata.json", "refinement.json"}: continue
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext in {".csv", ".tsv", ".dat", ".txt"}:
                rows = read_delimited(path)
                if rows: tables.append({"file": path, "sheet": "table", "rows": rows, "format": "delimited"})
                else: unparsed.append({"file": path, "reason": "empty_or_no_rows"})
            elif ext == ".json":
                parsed = read_json_data(path)
                for t in parsed: t.update({"file": path, "format": "json"})
                tables.extend(parsed) if parsed else unparsed.append({"file": path, "reason": "no_tabular_records"})
            elif ext in {".xlsx", ".xlsm"}:
                parsed = read_xlsx(path, issues=unparsed)
                for t in parsed: t.update({"file": path, "format": "xlsx"})
                tables.extend(parsed) if parsed else unparsed.append({"file": path, "reason": "no_sheet_data"})
            elif ext in TEXT_EXTS:
                with open(path, "r", encoding="utf-8", errors="replace") as fh: content = fh.read()
                unparsed.append({"file": path, "reason": "text_material", "chars": len(content),
                                 "declared": path in declared})
            elif ext == ".pdf":
                unparsed.append({"file": path, "reason": "pdf_needs_text_tool", "declared": path in declared})
            else:
                unparsed.append({"file": path, "reason": "unsupported_format", "declared": path in declared})
        except Exception as exc:
            unparsed.append({"file": path, "reason": "parse_error: %s" % type(exc).__name__})
    return tables, unparsed
