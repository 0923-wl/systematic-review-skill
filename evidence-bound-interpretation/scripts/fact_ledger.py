#!/usr/bin/env python3
"""fact_ledger.py - step 1 and 2 of the interpretation workflow.

Step 1: scan the real input directory, parse tabular material with the Python
standard library only, and write a FACT-ONLY ledger to /app/work/fact-ledger.json.
Step 2: write a contract-valid MINIMAL skeleton to /app/output/result.json.

Red line: this script never writes trend/anomaly_points/possible_causes/
verification_steps/followup_experiments claims or labels. It computes
measurements, exact locations and candidate signals only. The model owns all
interpretation. No timestamps or random values: repeated runs are byte-identical.
"""
import argparse
import csv
import json
import os
import re
import statistics
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from pathlib import Path

LEDGER_VERSION = "fact-ledger-v1"
SKELETON_VERSION = "ledger-v1"
NOTICE = "事实台账，非判读结论；方向/原因/真伪由模型判定"
DEFAULT_ROBUST_Z = 3.5
DEFAULT_IQR_K = 1.5
TAIL_SLOPE_MAD_FRACTION = 0.1
MAX_CANDIDATES_PER_COLUMN = 50
MAX_PAIRS = 200

DIM_TOKENS = (
    "batch", "channel", "estimator", "split", "replicate", "well", "sample",
    "time", "group", "run", "plate", "lot", "day", "operator", "method",
    "arm", "condition", "site", "position", "tech", "repeat", "cycle",
    "block", "cohort", "instance", "stratum", "holder",
)
REPLICATE_TOKENS = ("replicate", "tech", "repeat", "parallel", "duplicate")
DIM_RE = re.compile(
    r"(?:^|_|-)(" + "|".join(DIM_TOKENS) + r")(?:_|-|$|\d)"
)
REPLICATE_RE = re.compile(
    r"(?:^|_|-)(" + "|".join(REPLICATE_TOKENS) + r")(?:_|-|$|\d)"
)
CELL_RE = re.compile(r"^([A-Z]+)(\d+)$")
NS_MAIN = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
NS_PKG_REL = "{http://schemas.openxmlformats.org/package/2006/relationships}"


# ------------------------------------------------------------------ helpers --

def col_letters_to_index(letters):
    """Convert Excel-style column letters to a 1-based index (A=1, Z=26, AA=27)."""
    value = 0
    for char in letters.upper():
        value = value * 26 + (ord(char) - ord("A") + 1)
    return value


def index_to_col_letters(index):
    """Convert a 1-based index to Excel-style column letters (27 -> AA)."""
    if index < 1:
        raise ValueError("column index must be >= 1")
    chars = []
    rest = index
    while rest:
        rest, rem = divmod(rest - 1, 26)
        chars.append(chr(ord("A") + rem))
    return "".join(reversed(chars))


def rnd(value, digits=6):
    """Deterministic fixed-precision rounding for ledger numbers."""
    if value is None:
        return None
    return round(float(value), digits)


def to_float(value):
    """Parse a scalar into float, or return None when not numeric."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def read_text(path):
    """Read text with deterministic encoding fallbacks."""
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    raise UnicodeDecodeError("unknown", raw, 0, 1, "no usable encoding")


def write_json(path, obj):
    """Atomic, deterministic JSON write (no timestamps, sorted keys)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(obj, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    fd, tmp = tempfile.mkstemp(prefix=".ledger-", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def empty_table(file_path, sheet, header, rows):
    return {
        "file": str(file_path), "sheet": sheet, "header": header, "rows": rows,
        "column_letters": [index_to_col_letters(i + 1) for i in range(len(header))],
    }


def column_letter_for(table, name):
    """Return the real column letter for a header name, including sparse letters."""
    if name in table.get("header", []):
        return table.get("column_letters", [])[table["header"].index(name)]
    return index_to_col_letters(table["header"].index(name) + 1)


def detect_type(path):
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return "csv"
    if suffix in (".tsv", ".tab"):
        return "tsv"
    if suffix == ".json":
        return "json"
    if suffix in (".xlsx", ".xlsm"):
        return "xlsx"
    if suffix == ".pdf":
        return "pdf"
    if suffix in (".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp"):
        return "image"
    if suffix in (".txt", ".md", ".m", ".py", ".log", ".dat"):
        return "text"
    return "unknown"


# ------------------------------------------------------------------- parsers --

def parse_delimited(path, delimiter):
    """Parse a CSV/TSV file into one table. Header is physical row 1.

    Uses read_text so the documented encoding fallback chain
    (utf-8-sig, utf-8, gb18030, latin-1) applies to delimited files too;
    utf-8-sig also strips a leading BOM from the first header cell.
    """
    text_content = read_text(path)
    if not text_content.strip():
        raise ValueError("empty delimited file")
    dialect = csv.excel
    reader = csv.reader(text_content.splitlines(), delimiter=delimiter, quotechar=dialect.quotechar)
    all_rows = list(reader)
    header = [cell.strip() or "COL_" + index_to_col_letters(i + 1)
              for i, cell in enumerate(all_rows[0])]
    rows = []
    for offset, cells in enumerate(all_rows[1:], start=2):
        if not any(str(cell).strip() for cell in cells):
            continue
        values = {}
        for i, name in enumerate(header):
            values[name] = cells[i] if i < len(cells) else ""
        rows.append({"row": offset, "values": values})
    return [empty_table(path, "table", header, rows)]


def parse_json_text(path):
    """Parse a JSON file: use the first list of flat mappings as a table."""
    data = json.loads(read_text(path))
    candidates = []
    if isinstance(data, list) and data and isinstance(data[0], dict):
        candidates.append(data)
    elif isinstance(data, dict):
        for value in data.values():
            if isinstance(value, list) and value and isinstance(value[0], dict):
                candidates.append(value)
    if not candidates:
        return []
    records = candidates[0]
    header = []
    for record in records:
        for key in record:
            if key not in header:
                header.append(key)
    if not header:
        return []
    rows = []
    for offset, record in enumerate(records, start=2):
        values = {}
        for name in header:
            val = record.get(name, "")
            values[name] = val if isinstance(val, (str, int, float)) else json.dumps(
                val, ensure_ascii=False, sort_keys=True)
        rows.append({"row": offset, "values": values})
    return [empty_table(path, "json", header, rows)]


def _shared_strings(archive):
    """Read shared strings from an XLSX archive."""
    if "xl/sharedStrings.xml" not in archive.namelist():
        return []
    root = ET.fromstring(archive.read("xl/sharedStrings.xml"))
    strings = []
    for si in root.findall(NS_MAIN + "si"):
        pieces = [node.text or "" for node in si.iter(NS_MAIN + "t")]
        strings.append("".join(pieces))
    return strings


def _sheet_targets(archive):
    """Return ordered [(sheet_name, archive_member)] from workbook metadata."""
    workbook = ET.fromstring(archive.read("xl/workbook.xml"))
    rels = {}
    rel_root = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
    for rel in rel_root.findall(NS_PKG_REL + "Relationship"):
        rid = rel.get("Id")
        target = rel.get("Target", "")
        if target.startswith("/"):
            rels[rid] = target.lstrip("/")
        else:
            rels[rid] = "xl/" + target.replace("../", "")
    result = []
    for sheet in workbook.iter(NS_MAIN + "sheet"):
        rid = sheet.get(NS_REL + "id")
        target = rels.get(rid)
        if target and target in archive.namelist():
            result.append((sheet.get("name", "sheet"), target))
    return result


def parse_xlsx(path):
    """Parse all sheets of an XLSX with zipfile + xml.etree only."""
    with zipfile.ZipFile(path) as archive:
        strings = _shared_strings(archive)
        targets = _sheet_targets(archive)
        if not targets:
            raise ValueError("no sheets found in workbook")
        tables = []
        for sheet_name, member in targets:
            root = ET.fromstring(archive.read(member))
            raw_rows = {}
            for row_node in root.iter(NS_MAIN + "row"):
                row_num = int(row_node.get("r", "0"))
                cells = {}
                for cell in row_node.findall(NS_MAIN + "c"):
                    ref = cell.get("r", "")
                    match = CELL_RE.match(ref)
                    if not match:
                        continue
                    col_letters = match.group(1)
                    kind = cell.get("t", "n")
                    value_node = cell.find(NS_MAIN + "v")
                    inline = cell.find(NS_MAIN + "is")
                    if kind == "s" and value_node is not None:
                        idx = int(value_node.text or "0")
                        value = strings[idx] if idx < len(strings) else ""
                    elif kind == "inlineStr" and inline is not None:
                        value = "".join(node.text or "" for node in inline.iter(NS_MAIN + "t"))
                    elif value_node is not None:
                        value = value_node.text or ""
                    else:
                        value = ""
                    cells[col_letters] = value
                if cells:
                    raw_rows[row_num] = cells
            if not raw_rows:
                tables.append(empty_table(path, sheet_name, [], []))
                continue
            first_row_num = min(raw_rows)
            header_cells = raw_rows[first_row_num]
            header_letters = sorted(header_cells, key=col_letters_to_index)
            header = []
            for letters in header_letters:
                name = str(header_cells[letters]).strip()
                header.append(name or "COL_" + letters)
            rows = []
            for row_num in sorted(raw_rows):
                if row_num == first_row_num:
                    continue
                cells = raw_rows[row_num]
                values = {}
                for name, letters in zip(header, header_letters):
                    values[name] = cells.get(letters, "")
                rows.append({"row": row_num, "values": values})
            table = empty_table(path, sheet_name, header, rows)
            table["column_letters"] = header_letters
            tables.append(table)
        return tables


# -------------------------------------------------------------- calculations --

def ols_fit(xs, ys):
    """Return (slope, intercept, r2) for a simple OLS fit; r2=0 if flat."""
    n = len(xs)
    if n < 2:
        return None, None, None
    mean_x = sum(xs) / n
    mean_y = sum(ys) / n
    sxx = sum((x - mean_x) ** 2 for x in xs)
    if sxx == 0:
        return None, None, None
    slope = sum((x - mean_x) * (y - mean_y) for x, y in zip(xs, ys)) / sxx
    intercept = mean_y - slope * mean_x
    sst = sum((y - mean_y) ** 2 for y in ys)
    sse = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, ys))
    r2 = 0.0 if sst == 0 else max(0.0, 1.0 - sse / sst)
    return slope, intercept, r2


def quantile_sorted(values, fraction):
    """Deterministic linear-interpolation quantile over a sorted sequence."""
    if not values:
        return None
    if len(values) == 1:
        return values[0]
    pos = (len(values) - 1) * fraction
    low = int(pos)
    high = min(low + 1, len(values) - 1)
    return values[low] + (values[high] - values[low]) * (pos - low)


def normalized_header(name):
    return re.sub(r"[^a-z0-9]+", "_", str(name).lower()).strip("_")


def dimension_candidates(table):
    """Discover low-cardinality / dimension-token columns. No case-specific names."""
    found = {}
    for name in table["header"]:
        values = [str(row["values"].get(name, "")).strip()
                  for row in table["rows"]
                  if str(row["values"].get(name, "")).strip()]
        if not values:
            continue
        distinct = sorted(set(values))
        norm = normalized_header(name)
        token_hit = bool(DIM_RE.search(norm))
        low_card = 2 <= len(distinct) <= min(max(1, len(values) // 2), 20)
        if not (token_hit or low_card):
            continue
        rows = [row["row"] for row in table["rows"]
                if str(row["values"].get(name, "")).strip()]
        basis = "both" if token_hit and low_card else ("token_match" if token_hit else "low_cardinality")
        found[name] = {
            "name": name,
            "distinct_values": distinct[:20],
            "location": {
                "file": table["file"],
                "sheet": table["sheet"],
                "column": name,
                "column_letter": column_letter_for(table, name),
                "row_span": [min(rows), max(rows)],
            },
            "detection_basis": basis,
            "n_rows": len(values),
        }
    return found


def numeric_series(table, name):
    """Return [(row_number, value)] for the numeric entries of one column."""
    out = []
    for row in table["rows"]:
        value = to_float(row["values"].get(name))
        if value is not None:
            out.append((row["row"], value))
    return out


def noise_for_column(table, name, values, dims):
    """Technical-replicate pooled MAD when available, else column MAD."""
    median = statistics.median(values)
    mad = statistics.median([abs(v - median) for v in values])
    for dim_name, dim in dims.items():
        if not REPLICATE_RE.search(normalized_header(dim_name)):
            continue
        if dim["n_rows"] < 4 or len(dim["distinct_values"]) < 2:
            continue
        groups = {}
        for row in table["rows"]:
            key = str(row["values"].get(dim_name, "")).strip()
            value = to_float(row["values"].get(name))
            if key and value is not None:
                groups.setdefault(key, []).append(value)
        usable = [g for g in groups.values() if len(g) >= 2]
        if len(usable) < 2:
            continue
        deviations = []
        for group in usable:
            group_median = statistics.median(group)
            deviations.extend(abs(v - group_median) for v in group)
        pooled = statistics.median(deviations)
        if pooled > 0:
            return {
                "method": "technical_replicate_pooled_mad",
                "value": rnd(pooled),
                "source": dim_name,
                "groups": len(usable),
            }
    method = "mad_of_column"
    value = mad
    if value <= 0:
        span = max(values) - min(values)
        if span > 0:
            method = "range_divided_by_four_fallback"
            value = span / 4.0
    return {
        "method": method,
        "value": rnd(value),
        "source": "default_robust",
        "groups": 0,
    }


def build_series(table, name, points, location):
    """OLS trend statistics and purely statistical change-point candidates."""
    values = [v for _, v in points]
    n = len(values)
    xs = list(range(1, n + 1))
    slope, _intercept, r2 = ols_fit(xs, values)
    full_sse = None
    if slope is not None:
        intercept = statistics.mean(values) - slope * statistics.mean(xs)
        full_sse = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, values))
    candidates = []
    if n >= 6 and full_sse is not None:
        scored = []
        for split in range(3, n - 2):
            left_s, _li, _lr = ols_fit(xs[:split], values[:split])
            right_s, _ri, _rr = ols_fit(xs[split:], values[split:])
            if left_s is None or right_s is None:
                continue
            left_mean = statistics.mean(values[:split])
            right_mean = statistics.mean(values[split:])
            sse = 0.0
            for i in range(split):
                sse += (values[i] - (left_s * xs[i] + (left_mean - left_s * statistics.mean(xs[:split])))) ** 2
            for i in range(split, n):
                sse += (values[i] - (right_s * xs[i] + (right_mean - right_s * statistics.mean(xs[split:])))) ** 2
            scored.append((full_sse - sse, split, left_s, right_s))
        scored.sort(key=lambda item: (-item[0], item[1]))
        for reduction, split, left_s, right_s in scored[:2]:
            candidates.append({
                "observation_index": split + 1,
                "row": points[split][0],
                "left_slope": rnd(left_s),
                "right_slope": rnd(right_s),
                "sse_reduction": rnd(reduction),
            })
    tail_n = min(5, max(2, n // 2))
    tail_slope, _ti, _tr = ols_fit(list(range(1, tail_n + 1)), values[-tail_n:])
    return {
        "file": location["file"],
        "sheet": location["sheet"],
        "column": name,
        "n": n,
        "ols_slope": rnd(slope),
        "r2": rnd(r2),
        "total_change": rnd(values[-1] - values[0]),
        "change_points_candidates": candidates,
        "tail_slope": rnd(tail_slope),
        "tail_window": tail_n,
        "x_basis": "ordered_observation_index",
        "low_n": n < 6,
        "location": location,
    }


def build_comparisons(table, dims):
    """Group shifts and row-paired differences for discovered dimensions."""
    out = []
    numeric_cols = {}
    for name in table["header"]:
        points = numeric_series(table, name)
        if len(points) >= 2:
            numeric_cols[name] = points
    if not numeric_cols:
        return out
    for dim_name, dim in dims.items():
        if not 2 <= len(dim["distinct_values"]) <= 20:
            continue
        for col_name, points in numeric_cols.items():
            by_row = dict(points)
            groups = {}
            for row in table["rows"]:
                key = str(row["values"].get(dim_name, "")).strip()
                value = to_float(row["values"].get(col_name))
                if key and value is not None:
                    groups.setdefault(key, []).append(value)
            overall = statistics.median([v for _, v in points])
            shifts = []
            for key in sorted(groups):
                vals = groups[key]
                shifts.append({
                    "group": key,
                    "n": len(vals),
                    "median": rnd(statistics.median(vals)),
                    "shift_vs_overall_median": rnd(statistics.median(vals) - overall),
                    "min": rnd(min(vals)),
                    "max": rnd(max(vals)),
                })
            paired = []
            other_dims = [d for d in dims if d != dim_name]
            if len(dim["distinct_values"]) == 2:
                buckets = {}
                for row in table["rows"]:
                    key_tuple = tuple(str(row["values"].get(d, "")).strip() for d in other_dims)
                    dim_value = str(row["values"].get(dim_name, "")).strip()
                    if dim_value in dim["distinct_values"] and row["row"] in by_row:
                        buckets.setdefault(key_tuple, []).append((row["row"], dim_value, by_row[row["row"]]))
                first, second = dim["distinct_values"]
                for bucket_key in sorted(buckets, key=lambda t: tuple(map(str, t))):
                    ordered = sorted(buckets[bucket_key])
                    for idx in range(len(ordered) - 1):
                        row_a, dim_a, val_a = ordered[idx]
                        row_b, dim_b, val_b = ordered[idx + 1]
                        if dim_a == first and dim_b == second:
                            paired.append({
                                "pair_key": list(bucket_key),
                                "row_a": row_a,
                                "row_b": row_b,
                                "value_a": rnd(val_a),
                                "value_b": rnd(val_b),
                                "diff": rnd(val_b - val_a),
                            })
                        if len(paired) >= MAX_PAIRS:
                            break
                    if len(paired) >= MAX_PAIRS:
                        break
            out.append({
                "file": table["file"],
                "sheet": table["sheet"],
                "dimension": {"name": dim_name, "distinct_values": dim["distinct_values"],
                              "location": dim["location"]},
                "column": {"name": col_name, "location": {
                    "file": table["file"], "sheet": table["sheet"], "column": col_name}},
                "group_median_shift": shifts,
                "paired_diffs": paired,
                "per_stratum": shifts,
            })
    return out


def build_anomaly_candidates(table, name, points, median, scale, noise):
    """Pure statistical candidate signals; reason strings contain no verdict words."""
    values = sorted(v for _, v in points)
    q1 = quantile_sorted(values, 0.25)
    q3 = quantile_sorted(values, 0.75)
    iqr = (q3 - q1) if (q1 is not None and q3 is not None) else 0.0
    low = q1 - DEFAULT_IQR_K * iqr
    high = q3 + DEFAULT_IQR_K * iqr
    out = []
    for row_num, value in points:
        z = (value - median) / scale if scale and scale > 0 else None
        z_flag = z is not None and abs(z) >= DEFAULT_ROBUST_Z
        iqr_flag = iqr > 0 and (value < low or value > high)
        if not (z_flag or iqr_flag):
            continue
        reason = []
        if z_flag:
            reason.append("robust_z_abs " + str(rnd(abs(z), 4)) + " > " + str(DEFAULT_ROBUST_Z))
        if iqr_flag:
            reason.append("iqr_flag outside [" + str(rnd(low, 4)) + ", " + str(rnd(high, 4)) + "] k=" + str(DEFAULT_IQR_K))
        out.append({
            "location": {"file": table["file"], "sheet": table["sheet"],
                         "column": name, "row": row_num},
            "value": rnd(value),
            "robust_z": rnd(z, 4),
            "iqr_flag": bool(iqr_flag),
            "noise_method": noise["method"],
            "reason": "; ".join(reason),
        })
        if len(out) >= MAX_CANDIDATES_PER_COLUMN:
            break
    return out


# ---------------------------------------------------------------- orchestration --

def scan_sources(input_dir):
    """List every input file with type and parse status; parse tabular ones."""
    sources = []
    tables = []
    errors = []
    for path in sorted(input_dir.iterdir(), key=lambda p: p.name):
        if not path.is_file():
            continue
        kind = detect_type(path)
        entry = {
            "path": str(path.resolve()),
            "name": path.name,
            "size_bytes": path.stat().st_size,
            "detected_type": kind,
            "parse_status": "unparsed",
            "sheet_names": [],
        }
        try:
            if kind in ("csv", "tsv"):
                parsed = parse_delimited(path, "\t" if kind == "tsv" else ",")
            elif kind == "json":
                parsed = parse_json_text(path)
            elif kind == "xlsx":
                parsed = parse_xlsx(path)
                entry["sheet_names"] = [t["sheet"] for t in parsed]
            elif kind in ("pdf", "image"):
                entry["parse_status"] = "needs_platform_tool"
                parsed = []
            else:
                read_text(path)
                entry["parse_status"] = "parsed"
                parsed = []
            if kind in ("csv", "tsv", "json", "xlsx"):
                entry["parse_status"] = "parsed"
            tables.extend(parsed)
        except Exception as exc:
            errors.append({"file": str(path.resolve()), "stage": "parse",
                           "message": type(exc).__name__ + ": " + str(exc)})
        sources.append(entry)
    return sources, tables, errors


def build_ledger(sources, tables, errors):
    """Compute all fact-only measurements from parsed tables."""
    columns, series, comparisons, anomalies, dimensions = [], [], [], [], []
    seen_dims = set()
    for table in tables:
        dims = dimension_candidates(table)
        for dim_name, dim in dims.items():
            key = (dim["location"]["file"], dim["location"]["sheet"], dim_name)
            if key not in seen_dims:
                seen_dims.add(key)
                dimensions.append(dim)
        for name in table["header"]:
            points = numeric_series(table, name)
            if len(points) < 2:
                continue
            values = [v for _, v in points]
            median = statistics.median(values)
            mad = statistics.median([abs(v - median) for v in values])
            noise = noise_for_column(table, name, values, dims)
            scale = 1.4826 * noise["value"] if noise["value"] and noise["value"] > 0 else None
            location = {
                "file": table["file"],
                "sheet": table["sheet"],
                "column": name,
                "column_letter": column_letter_for(table, name),
                "row_span": [min(r for r, _ in points), max(r for r, _ in points)],
            }
            columns.append({
                "name": name,
                "n": len(values),
                "missing": len(table["rows"]) - len(values),
                "median": rnd(median),
                "mad": rnd(mad),
                "range": rnd(max(values) - min(values)),
                "min": rnd(min(values)),
                "max": rnd(max(values)),
                "location": location,
                "noise_estimate": noise,
                "scale_for_z": rnd(scale),
            })
            series.append(build_series(table, name, points, location))
            anomalies.extend(build_anomaly_candidates(table, name, points, median, scale, noise))
        comparisons.extend(build_comparisons(table, dims))
    if errors:
        errors.append({"file": "", "stage": "scan", "message": "material parse errors; see entries above"})
    return {
        "_notice": NOTICE,
        "schema_version": LEDGER_VERSION,
        "sources": sources,
        "columns": columns,
        "series": series,
        "comparisons": comparisons,
        "anomaly_candidates": anomalies,
        "dimensions": dimensions,
        "thresholds_default": {
            "robust_z": DEFAULT_ROBUST_Z,
            "iqr_k": DEFAULT_IQR_K,
            "tail_slope_mad_fraction": TAIL_SLOPE_MAD_FRACTION,
            "source": "default_robust",
            "note": "案例给定阈值可覆盖，本台账不判定阈值适用性",
        },
    }


def build_skeleton(case_id, fields, sources):
    """Contract-valid minimal skeleton; status is always partial."""
    evidence = [{
        "source": src["path"],
        "locator": {"file": src["path"]},
        "claim": "原始材料文件，parse_status=" + src["parse_status"],
        "kind": "primary_data",
        "version": "as-provided",
    } for src in sources]
    result = {}
    for field in fields:
        if field == "case_id":
            result[field] = case_id
        elif field == "status":
            result[field] = "partial"
        elif field == "evidence":
            result[field] = evidence
        elif field == "uncertainty":
            result[field] = {"unresolved": [], "assumptions": [], "needs_confirmation": [],
                             "conflicts": [], "limitations": []}
        else:
            result[field] = {"_placeholder": "步骤③由模型原子覆盖写整份；脚本不生成判读结论"}
    result["routing"] = {
        "status": "partial",
        "reason": "确定性事实层产物，待模型判读",
        "output_contract_fields": fields,
    }
    result["change_record"] = [{
        "step": "fact_ledger",
        "writer": "script",
        "version": SKELETON_VERSION,
        "summary": "事实台账与契约最小骨架；未生成判读结论",
    }]
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description="Write fact ledger and minimal result skeleton.")
    parser.add_argument("--case", required=True)
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--work", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args(argv)

    case_path = Path(args.case)
    input_dir = Path(args.input_dir)
    work_dir = Path(args.work)
    output_dir = Path(args.output)
    errors = []
    case_id = "unknown_case"
    fields = []
    try:
        case_data = json.loads(read_text(case_path))
        case_id = case_data.get("case_id", case_id)
        fields = list(case_data.get("output_contract", {}).get("fields", []))
        if not fields:
            raise ValueError("case.json output_contract.fields is empty")
    except Exception as exc:
        errors.append({"file": str(case_path), "stage": "case",
                       "message": type(exc).__name__ + ": " + str(exc)})
        fields = ["case_id", "status", "result", "evidence", "uncertainty"]

    if not input_dir.is_dir():
        errors.append({"file": str(input_dir), "stage": "input_dir", "message": "input directory not found"})
        sources, tables = [], []
    else:
        sources, tables, parse_errors = scan_sources(input_dir)
        errors.extend(parse_errors)

    ledger = build_ledger(sources, tables, errors)
    if not ledger["columns"]:
        errors.append({"file": "", "stage": "numeric", "message": "no numeric columns found in any parsed material"})
    write_json(work_dir / "fact-ledger.json", ledger)
    write_json(output_dir / "result.json", build_skeleton(case_id, fields, sources))

    if errors:
        write_json(work_dir / "input-errors.json", {"errors": errors})
        for item in errors:
            sys.stderr.write("fact_ledger error [" + item["stage"] + "] " + item["message"] + "\n")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
