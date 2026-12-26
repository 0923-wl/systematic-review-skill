#!/usr/bin/env python3
"""Deterministic evidence-fact layer for research topic & novelty assessment.

Reads the real case and every real material under /input, extracts verbatim
source records with exact locators, computes coverage / comparison / conflict
facts, and writes a contract-complete honest partial skeleton early.

Scientific judgement (novelty classification, conflict resolution, conditional
feasibility verdict) belongs to the Agent after reading the real materials.

Standard library only. No network, no external dependencies, no fabricated data.
"""

import argparse
import csv
import hashlib
import io
import json
import math
import os
import re
import sys
import zipfile
from collections import Counter, defaultdict
from xml.etree import ElementTree as ET

MAX_TEXT_CHARS = 1200000
MAX_QUOTE_CHARS = 280

EN_STOP = {
    "the", "and", "for", "with", "that", "this", "from", "are", "was", "were",
    "have", "has", "had", "not", "but", "via", "using", "used", "based", "can",
    "could", "should", "would", "into", "over", "between", "under", "their",
    "its", "our", "we", "they", "it", "of", "in", "on", "to", "a", "an", "by",
    "as", "at", "be", "is", "or", "if", "do", "does", "did", "such", "than",
    "then", "also", "more", "most", "some", "many", "new", "two", "three",
    "study", "studies", "paper", "propose", "proposed", "show", "shown",
    "results", "result", "method", "methods", "approach", "approaches",
    "however", "although", "though", "while", "which", "where", "when",
}
ZH_STOP = {
    "的", "了", "和", "与", "及", "在", "对", "为", "是", "以", "于", "中",
    "上", "下", "将", "把", "被", "从", "向", "并", "或", "而", "且", "这",
    "该", "其", "此", "不", "无", "有", "一个", "一种", "可以", "能够",
    "通过", "基于", "进行", "研究", "方法", "问题", "本文", "我们", "以及",
    "主要", "目前", "已有", "相关", "提出", "表明", "显示", "因此", "但是",
}
CONFLICT_MARKERS = [
    "however", "although", "nevertheless", "nonetheless", "in contrast",
    "conversely", "failed", "fails", "failure", "limited", "limitation",
    "limitations", "cannot", "can not", "no significant", "not significant",
    "not observed", "not confirmed", "contradict", "inconsistent", "inferior",
    "worse", "unresolved", "uncertain", "remains open", "drawback", "weakness",
    "caveat", "trade-off", "tradeoff", "not applicable", "insufficient",
    "未能", "无法", "不显著", "无显著", "未观察到", "未证实", "不一致",
    "相反", "局限", "限制", "不足", "失败", "劣于", "低于", "存疑", "尚未",
    "仍需", "风险", "偏差", "冲突", "不适用", "有待",
]
SUPPORT_MARKERS = [
    "achieve", "achieved", "improved", "improves", "outperform", "superior",
    "effective", "feasible", "significant", "confirmed", "demonstrate",
    "we show", "results show", "found that", "better than", "high accuracy",
    "有效", "显著", "优于", "可行", "证实", "表明", "提高", "改善", "成功",
    "达到", "实现", "准确率高",
]
METHOD_MARKERS = [
    "algorithm", "model", "framework", "pipeline", "architecture", "network",
    "transformer", "bayesian", "optimization", "solver", "protocol", "method",
    "approach", "procedure", "methodology", "implementation", "code",
    "算法", "模型", "框架", "流程", "网络", "优化", "求解", "协议", "方法",
    "实现", "代码", "策略", "机制",
]
DATA_MARKERS = [
    "dataset", "corpus", "benchmark", "cohort", "samples", "measurements",
    "records", "database", "annotations", "train", "test", "validation",
    "数据集", "语料", "基准", "样本", "测量", "记录", "数据库", "标注",
    "训练集", "测试集", "验证集", "病例",
]
EVAL_MARKERS = [
    "accuracy", "f1", "auc", "rmse", "mae", "p-value", "confidence interval",
    "baseline", "ablation", "metric", "evaluation", "benchmark", "error",
    "准确率", "精确率", "召回率", "显著性", "置信区间", "基线", "消融",
    "指标", "评价", "评估", "误差", "对比",
]
TASK_MARKERS = [
    "predict", "detect", "classify", "estimate", "reconstruct", "screen",
    "generate", "simulate", "diagnose", "segment", "forecast", "rank",
    "预测", "检测", "分类", "估计", "重建", "筛选", "生成", "模拟",
    "诊断", "分割", "预报", "排序", "识别",
]
BANNED_CLAIMS = [
    "尚无人研究", "无人研究", "前所未有的", "首次提出", "完全空白",
    "技术路线可行", "方案可行", "检查数据质量", "进一步分析", "待进一步研究",
    "no prior work", "first ever", "never been studied", "technically feasible",
]
FEASIBILITY_DIMS = [
    ("data", "数据", ["dataset", "data", "cohort", "sample", "annotation", "数据", "样本", "语料", "标注"]),
    ("compute", "算力", ["gpu", "cpu", "compute", "memory", "hour", "flops", "cluster", "算力", "显存", "内存", "计算资源", "小时"]),
    ("experimental_conditions", "实验条件", ["equipment", "instrument", "reagent", "protocol", "device", "lab", "设备", "仪器", "试剂", "平台", "实验条件", "场地"]),
    ("time_window", "时间窗口", ["deadline", "weeks", "months", "days", "timeline", "schedule", "周期", "时间", "截止", "周", "月", "天"]),
    ("personnel", "人员能力", ["team", "expertise", "skill", "staff", "personnel", "training", "人员", "团队", "经验", "能力", "培训"]),
]
NOVELTY_TYPES = [
    ("method", "方法创新", ["method", "algorithm", "model", "architecture", "framework", "算法", "模型", "方法", "框架", "机制"]),
    ("data", "数据创新", ["dataset", "corpus", "annotation", "data collection", "数据集", "语料", "标注", "数据来源"]),
    ("application_transfer", "场景迁移", ["apply", "transfer", "adapt", "domain", "scenario", "迁移", "应用", "场景", "跨领域"]),
    ("conclusion_revision", "结论修正", ["contradict", "revisit", "reassess", "correct", "refute", "revise", "修正", "反驳", "重新评估", "质疑"]),
]
TEXT_EXT = {".txt", ".md", ".markdown", ".rst", ".bib", ".ris", ".xml", ".yaml", ".yml", ".log", ".tex"}
YEAR_RE = re.compile(r"(?:19|20)\d{2}")


# ---------------------------------------------------------------------------
# Generic IO
# ---------------------------------------------------------------------------
def read_text(path):
    raw = open(path, "rb").read()
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def sha256_short(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()[:12]


def relpath(path, input_dir):
    try:
        return os.path.relpath(path, input_dir).replace("\\", "/")
    except ValueError:
        return os.path.basename(path).replace("\\", "/")


def write_json(path, obj):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    os.replace(tmp, path)


def snippet(text, start, end, limit=MAX_QUOTE_CHARS):
    chunk = re.sub(r"\s+", " ", text[max(0, start):min(len(text), end)]).strip()
    if len(chunk) > limit:
        chunk = chunk[:limit].rstrip() + "…"
    return chunk


def iter_text_files(input_dir):
    out = []
    for root, dirs, files in os.walk(input_dir):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in ("__pycache__",))
        for fn in sorted(files):
            if fn.startswith("."):
                continue
            full = os.path.join(root, fn)
            if os.path.islink(full):
                continue
            out.append(full)
    return out


# ---------------------------------------------------------------------------
# Material parsers: each yields records with verbatim text + exact locator
# ---------------------------------------------------------------------------
def _pdf_decode_string(token):
    """Decode a PDF literal or hex string token (bytes)."""
    if token.startswith(b"<"):
        hx = re.sub(rb"\s+", b"", token[1:-1])
        if len(hx) % 2:
            hx += b"0"
        try:
            raw = bytes.fromhex(hx.decode("ascii"))
        except Exception:
            return ""
        if raw.startswith(b"\xfe\xff") or raw.startswith(b"\xff\xfe"):
            return raw[2:].decode("utf-16", errors="replace")
        return raw.decode("latin-1", errors="replace")
    body = token[1:-1]
    out = bytearray()
    i = 0
    escapes = {b"n": 10, b"r": 13, b"t": 9, b"b": 8, b"f": 12, b"(": 40, b")": 41, b"\\": 92}
    while i < len(body):
        c = body[i:i + 1]
        if c == b"\\" and i + 1 < len(body):
            nxt = body[i + 1:i + 2]
            if nxt in escapes:
                out.append(escapes[nxt])
                i += 2
                continue
            if nxt.isdigit():
                oct_digits = body[i + 1:i + 4]
                m = re.match(rb"[0-7]{1,3}", oct_digits)
                if m:
                    out.append(int(m.group(0), 8) & 0xFF)
                    i += 1 + len(m.group(0))
                    continue
            i += 1
            continue
        out.extend(c)
        i += 1
    b = bytes(out)
    if b.startswith(b"\xfe\xff") or b.startswith(b"\xff\xfe"):
        return b[2:].decode("utf-16", errors="replace")
    return b.decode("latin-1", errors="replace")


def _pdf_content_text(content):
    chunks = []
    for bt in re.finditer(rb"BT(.*?)ET", content, re.S):
        block = bt.group(1)
        parts = []
        for tok in re.finditer(rb"\((?:\\.|[^\\()])*\)|<[0-9A-Fa-f\s]+>", block):
            s = _pdf_decode_string(tok.group(0))
            if s:
                parts.append(s)
        if parts:
            chunks.append("".join(parts))
    if not chunks:
        for tok in re.finditer(rb"\((?:\\.|[^\\()])*\)", content):
            s = _pdf_decode_string(tok.group(0))
            if s and any(ch.isalnum() for ch in s):
                chunks.append(s)
    return "\n".join(chunks)


def _pdf_stdlib_pages(path):
    data = open(path, "rb").read()
    if data[:5] != b"%PDF-":
        return [], ["not a valid PDF header"]
    pages = []
    zlib_mod = __import__("zlib")
    for m in re.finditer(rb"stream\r?\n(.*?)\r?\n?endstream", data, re.S):
        raw = m.group(1)
        try:
            raw = zlib_mod.decompress(raw)
        except Exception:
            pass
        txt = _pdf_content_text(raw)
        if len(txt.strip()) >= 12:
            pages.append(txt)
    return pages, ["stdlib_pdf_stream"]


def extract_pdf(path):
    notes = []
    pages = []
    try:
        import pypdf  # optional
        reader = pypdf.PdfReader(path)
        pages = [p.extract_text() or "" for p in reader.pages]
        notes.append("pypdf")
    except Exception:
        pass
    if not any(len(p.strip()) >= 12 for p in pages):
        try:
            import warnings
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                try:
                    import pymupdf as fitz  # optional
                except ImportError:
                    import fitz  # legacy optional
            doc = fitz.open(path)
            pages = [p.get_text() or "" for p in doc]
            doc.close()
            notes.append("pymupdf")
        except Exception:
            pass
    if not any(len(p.strip()) >= 12 for p in pages):
        pages, std_notes = _pdf_stdlib_pages(path)
        notes.extend(std_notes)
    records = []
    for i, txt in enumerate(pages, 1):
        txt = txt.strip()
        if len(txt) >= 12:
            ym = YEAR_RE.search(txt)
            records.append({
                "locator": {"file": os.path.basename(path), "page": i, "kind": "E1"},
                "text": txt[:MAX_TEXT_CHARS], "title": "", "year": ym.group(0) if ym else "",
                "meta": {"extraction": ",".join(notes) or "unknown"},
            })
    return records, ([] if records else ["no_extractable_pdf_text"])


def _xlsx_col_to_index(ref):
    letters = re.match(r"([A-Za-z]+)", ref or "")
    if not letters:
        return 0
    idx = 0
    for ch in letters.group(1).upper():
        idx = idx * 26 + (ord(ch) - 64)
    return max(0, idx - 1)


def extract_xlsx(path, input_dir):
    NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
          "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships"}
    records = []
    try:
        with zipfile.ZipFile(path) as zf:
            shared = []
            if "xl/sharedStrings.xml" in zf.namelist():
                root = ET.fromstring(zf.read("xl/sharedStrings.xml"))
                for si in root.findall("s:si", NS):
                    shared.append("".join(t.text or "" for t in si.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t")))
            wb = ET.fromstring(zf.read("xl/workbook.xml"))
            rels = {}
            if "xl/_rels/workbook.xml.rels" in zf.namelist():
                rr = ET.fromstring(zf.read("xl/_rels/workbook.xml.rels"))
                for rel in rr:
                    rels[rel.get("Id")] = rel.get("Target", "").lstrip("/")
            sheets = wb.find("s:sheets", NS)
            for sh in (sheets if sheets is not None else []):
                name = sh.get("name", "sheet")
                rid = sh.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id")
                target = rels.get(rid, "")
                if not target:
                    continue
                member = target if target.startswith("xl/") else "xl/" + target
                if member not in zf.namelist():
                    continue
                sroot = ET.fromstring(zf.read(member))
                for row in sroot.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row"):
                    rnum = int(row.get("r") or (len(records) + 1))
                    cells = []
                    for cell in row.findall("s:c", NS):
                        ref = cell.get("r", "")
                        ctype = cell.get("t", "")
                        v = cell.find("s:v", NS)
                        is_node = cell.find("s:is", NS)
                        val = ""
                        if ctype == "s" and v is not None and v.text is not None:
                            try:
                                val = shared[int(v.text)]
                            except (ValueError, IndexError):
                                val = ""
                        elif ctype == "inlineStr" and is_node is not None:
                            val = "".join(t.text or "" for t in is_node.iter("{http://schemas.openxmlformats.org/spreadsheetml/2006/main}t"))
                        elif v is not None and v.text is not None:
                            val = v.text
                        if val.strip():
                            cells.append("%s=%s" % (ref, val.strip()))
                    if cells:
                        records.append({
                            "locator": {"file": relpath(path, input_dir), "sheet": name, "row": rnum, "kind": "E1"},
                            "text": " | ".join(cells), "title": "", "year": "",
                            "meta": {"columns": [c.split("=", 1)[0] for c in cells]},
                        })
    except Exception as exc:
        return [], ["xlsx_parse_error: %s" % exc]
    return records, ([] if records else ["empty_xlsx"])


def extract_csv(path, input_dir):
    text = read_text(path)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",\t;|")
    except Exception:
        dialect = csv.excel if "," in text[:2048] else csv.excel_tab
    reader = csv.reader(io.StringIO(text), dialect)
    records = []
    header = []
    for idx, row in enumerate(reader, 1):
        if idx == 1:
            header = [c.strip() for c in row]
        cells = ["%s=%s" % (header[i], c.strip()) if i < len(header) and header[i] else c.strip()
                 for i, c in enumerate(row) if c and c.strip()]
        if cells:
            records.append({
                "locator": {"file": relpath(path, input_dir), "row": idx, "kind": "E1"},
                "text": " | ".join(cells), "title": "", "year": "",
                "meta": {"header": header},
            })
    return records, ([] if records else ["empty_csv"])


def extract_bib(path, input_dir):
    text = read_text(path)
    lines = text.splitlines()
    records = []
    for m in re.finditer(r"@(\w+)\s*\{\s*([^,\s]+)\s*,", text):
        start = m.start()
        line_no = text.count("\n", 0, start) + 1
        end = text.find("\n@", start + 1)
        chunk = text[start:end if end > 0 else len(text)]
        fields = {}
        for fm in re.finditer(r"(\w+)\s*=\s*(?:\{((?:[^{}]|\{[^{}]*\})*)\}|\"([^\"]*)\"|([^,\s]+))", chunk):
            val = fm.group(2) or fm.group(3) or fm.group(4) or ""
            fields[fm.group(1).lower()] = re.sub(r"\s+", " ", val).strip()
        body = " ".join("%s: %s" % (k, v) for k, v in fields.items() if v)
        if body:
            ym = YEAR_RE.search(fields.get("year", ""))
            records.append({
                "locator": {"file": relpath(path, input_dir), "line": line_no,
                            "field": m.group(2), "kind": "E1"},
                "text": body, "title": fields.get("title", ""),
                "year": ym.group(0) if ym else "",
                "meta": {"bib_type": m.group(1), "key": m.group(2), "doi": fields.get("doi", "")},
            })
    return records, ([] if records else ["no_bib_entries"])


def _json_text_nodes(obj, path=()):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.extend(_json_text_nodes(v, path + (str(k),)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.extend(_json_text_nodes(v, path + (str(i),)))
    elif isinstance(obj, str) and len(obj.strip()) >= 12:
        out.append((".".join(path) or "root", obj.strip()))
    return out


def extract_json(path, input_dir):
    text = read_text(path)
    notes = []
    objs = []
    stripped = text.strip()
    if stripped.startswith("{"):
        try:
            objs.append(("root", json.loads(stripped)))
        except Exception:
            pass
    if not objs:
        for idx, line in enumerate(stripped.splitlines(), 1):
            if not line.strip():
                continue
            try:
                objs.append(("line%d" % idx, json.loads(line)))
            except Exception:
                continue
    if not objs:
        return [], ["invalid_json"]
    records = []
    for label, obj in objs:
        for field_path, val in _json_text_nodes(obj):
            ym = YEAR_RE.search(val)
            records.append({
                "locator": {"file": relpath(path, input_dir), "field": "%s.%s" % (label, field_path), "kind": "E1"},
                "text": val[:MAX_TEXT_CHARS], "title": "", "year": ym.group(0) if ym else "",
                "meta": {"json_path": "%s.%s" % (label, field_path)},
            })
    return records, ([] if records else ["no_text_fields_in_json"])


def extract_plain(path, input_dir):
    text = read_text(path)
    lines = text.splitlines()
    ext = os.path.splitext(path)[1].lower()
    records = []
    if ext in (".xml", ".ris"):
        # tag/line level records preserve verbatim content
        for i, line in enumerate(lines, 1):
            s = line.strip()
            if len(s) >= 12:
                records.append({
                    "locator": {"file": relpath(path, input_dir), "line": i, "kind": "E1"},
                    "text": s, "title": "", "year": (YEAR_RE.search(s).group(0) if YEAR_RE.search(s) else ""),
                    "meta": {"format": ext.lstrip(".")},
                })
        return records, ([] if records else ["empty_markup"])
    buf, start = [], 1
    section = ""
    for i, line in enumerate(lines, 1):
        if ext in (".md", ".markdown", ".rst", ".tex") and re.match(r"^#{1,6}\s+", line):
            section = line.strip("# ").strip()
        if not line.strip():
            if buf:
                chunk = " ".join(buf).strip()
                ym = YEAR_RE.search(chunk)
                records.append({
                    "locator": {"file": relpath(path, input_dir), "line": start,
                                "section": section or None, "kind": "E1"},
                    "text": chunk, "title": section, "year": ym.group(0) if ym else "",
                    "meta": {"format": ext.lstrip(".")},
                })
                buf, start = [], i + 1
            else:
                start = i + 1
        else:
            if not buf:
                start = i
            buf.append(line.strip())
    if buf:
        chunk = " ".join(buf).strip()
        ym = YEAR_RE.search(chunk)
        records.append({
            "locator": {"file": relpath(path, input_dir), "line": start,
                        "section": section or None, "kind": "E1"},
            "text": chunk, "title": section, "year": ym.group(0) if ym else "",
            "meta": {"format": ext.lstrip(".")},
        })
    return records, ([] if records else ["empty_text"])


def parse_material(path, input_dir):
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".pdf":
            recs, notes = extract_pdf(path)
        elif ext in (".xlsx", ".xlsm"):
            recs, notes = extract_xlsx(path, input_dir)
        elif ext in (".csv", ".tsv"):
            recs, notes = extract_csv(path, input_dir)
        elif ext == ".bib":
            recs, notes = extract_bib(path, input_dir)
        elif ext in (".json", ".jsonl"):
            recs, notes = extract_json(path, input_dir)
        else:
            recs, notes = extract_plain(path, input_dir)
    except Exception as exc:
        recs, notes = [], ["parse_exception: %s" % exc]
    return recs, notes


# ---------------------------------------------------------------------------
# Case context parsing
# ---------------------------------------------------------------------------
def walk_case(obj, path=()):
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            out.append((path + (str(k),), k, v))
            out.extend(walk_case(v, path + (str(k),)))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.extend(walk_case(v, path + (str(i),)))
    return out


def find_case_text(case, keys):
    hits = []
    for path, k, v in walk_case(case):
        if any(key in k.lower() for key in keys) and isinstance(v, str) and len(v.strip()) >= 6:
            hits.append({"field": ".".join(path), "text": v.strip()})
    return hits


def extract_terms(text, extra=None):
    terms = []
    for w in re.findall(r"[A-Za-z][A-Za-z0-9\-_]{2,}", text.lower()):
        if w not in EN_STOP and len(w) >= 3:
            terms.append(w)
    for w in re.findall(r"[\u4e00-\u9fff]{2,6}", text):
        for n in (2, 3, 4):
            for i in range(0, max(0, len(w) - n + 1)):
                gram = w[i:i + n]
                if gram not in ZH_STOP:
                    terms.append(gram)
    if extra:
        if isinstance(extra, str):
            extra = [extra]
        for e in extra:
            if isinstance(e, str) and e.strip():
                terms.append(e.strip())
    counts = Counter(terms)
    # prefer specific longer terms, cap at 40
    ranked = sorted(counts.items(), key=lambda kv: (-len(kv[0]) * min(kv[1], 5), -kv[1], kv[0]))
    return [t for t, _ in ranked[:40]]


def collect_materials(input_dir, case):
    sources = []
    unparsed = []
    for path in iter_text_files(input_dir):
        base = os.path.basename(path)
        if base in ("case.json", "task.md"):
            continue
        recs, notes = parse_material(path, input_dir)
        recs = [r for r in recs if len(r["text"].strip()) >= 12]
        for r in recs:
            r["locator"]["file"] = relpath(path, input_dir)
        sid = "S%02d" % (len(sources) + 1)
        sources.append({
            "source_id": sid, "file": relpath(path, input_dir),
            "format": os.path.splitext(path)[1].lower().lstrip("."),
            "sha256_12": sha256_short(path), "records": recs,
            "parse_notes": notes,
        })
        if not recs:
            unparsed.append({"file": relpath(path, input_dir), "reasons": notes})
    # case.json structured literature records (if supplied inline)
    inline = find_case_text(case, ["literature", "sources", "records", "corpus"])
    for idx, hit in enumerate(inline, 1):
        if isinstance(hit["text"], str) and len(hit["text"]) >= 40:
            sid = "S%02d-CASE" % idx
            sources.append({
                "source_id": sid, "file": "case.json",
                "format": "case_inline", "sha256_12": "",
                "records": [{"locator": {"file": "case.json", "field": hit["field"], "kind": "E1"},
                             "text": hit["text"], "title": "", "year": "",
                             "meta": {"case_field": hit["field"]}}],
                "parse_notes": [],
            })
    return sources, unparsed


def split_sentences(text):
    parts = re.split(r"(?<=[.!?。；;！？])\s*|\n+", text)
    return [p.strip() for p in parts if len(p.strip()) >= 18]


def score_markers(text):
    low = text.lower()
    return {
        "method": sum(1 for m in METHOD_MARKERS if m in low),
        "data": sum(1 for m in DATA_MARKERS if m in low),
        "evaluation": sum(1 for m in EVAL_MARKERS if m in low),
        "task": sum(1 for m in TASK_MARKERS if m in low),
        "conflict": sum(1 for m in CONFLICT_MARKERS if m in low),
        "support": sum(1 for m in SUPPORT_MARKERS if m in low),
    }


def guess_field_value(text, markers, limit=200):
    low = text.lower()
    best = ""
    for m in markers:
        pos = low.find(m)
        if pos >= 0:
            cand = snippet(text, max(0, pos - 60), min(len(text), pos + 140), limit)
            if len(cand) > len(best):
                best = cand
    return best or None


def compute_overlaps(context_terms, sources):
    overlaps = []
    for src in sources:
        hits = []
        for rec in src["records"]:
            low = rec["text"].lower()
            matched = [t for t in context_terms if t in low]
            if matched:
                hits.append({"matched_terms": matched[:12], "score": len(matched),
                             "locator": rec["locator"], "quote": snippet(rec["text"], 0, MAX_QUOTE_CHARS)})
        score = sum(h["score"] for h in hits)
        overlaps.append({
            "source_id": src["source_id"], "file": src["file"],
            "overlap_score": score, "hit_record_count": len(hits),
            "top_hits": sorted(hits, key=lambda h: -h["score"])[:3],
            "evidence_strength": "strong" if score >= 6 else ("moderate" if score >= 2 else "weak"),
            "evidence_class": "E2_computed_from_E1",
            "basis": "verbatim term overlap between case context and provided material text",
        })
    overlaps.sort(key=lambda o: (-o["overlap_score"], o["source_id"]))
    return overlaps


def build_comparison_matrix(sources, rules):
    rows = []
    for src in sources:
        combined = " ".join(r["text"] for r in src["records"])[:MAX_TEXT_CHARS]
        marks = score_markers(combined)
        base_loc = src["records"][0]["locator"] if src["records"] else {"file": src["file"]}
        years = sorted(set(YEAR_RE.findall(combined)))
        fields = {
            "task": guess_field_value(combined, TASK_MARKERS),
            "method": guess_field_value(combined, METHOD_MARKERS),
            "data": guess_field_value(combined, DATA_MARKERS),
            "evaluation": guess_field_value(combined, EVAL_MARKERS),
            "conclusion": guess_field_value(combined, SUPPORT_MARKERS + CONFLICT_MARKERS),
            "limitation": guess_field_value(combined, CONFLICT_MARKERS),
        }
        missing = [k for k, v in fields.items() if v is None]
        reason = "材料未提供可逐字定位的该维度表述"
        if rules.get("inclusion_rule"):
            reason += "；纳排规则：" + snippet(rules["inclusion_rule"], 0, 160)
        rows.append({
            "source_id": src["source_id"], "file": src["file"],
            "format": src["format"], "sha256_12": src["sha256_12"],
            "title": next((r["title"] for r in src["records"] if r["title"]), ""),
            "year": years[0] if years else "not_stated_in_materials",
            "fields": {k: (v if v else "not_stated_in_materials") for k, v in fields.items()},
            "marker_counts": marks,
            "locator": base_loc,
            "inclusion_decision": "included_provisionally",
            "inclusion_reason": reason,
            "inclusion_status": "E3_agent_must_confirm_against_rules",
            "comparability": "direct" if len(missing) <= 1 else ("partial" if len(missing) <= 3 else "not_comparable"),
            "not_comparable_reason": ("缺少维度：" + ", ".join(missing)) if missing else "",
            "verbatim_quote": snippet(combined, 0, MAX_QUOTE_CHARS) if combined else "",
        })
    return rows


def detect_conflicts(sources, context_terms):
    conflicting, supporting = [], []
    for src in sources:
        for rec in src["records"]:
            for sent in split_sentences(rec["text"]):
                low = sent.lower()
                c = sum(1 for m in CONFLICT_MARKERS if m in low)
                s = sum(1 for m in SUPPORT_MARKERS if m in low)
                overlap = [t for t in context_terms if t in low]
                if c > 0:
                    conflicting.append({
                        "claim": snippet(sent, 0, 220), "direction": "contrary_or_limitation",
                        "marker_hits": c, "matched_context_terms": overlap[:8],
                        "locator": dict(rec["locator"], quote=snippet(sent, 0, 220)),
                        "evidence_class": "E1_source_fact",
                        "resolution": "not_yet_resolved_by_agent",
                        "agent_action": "对照该项与支持性证据的任务、数据、评价口径，写明取舍理由",
                    })
                if s > 0:
                    supporting.append({
                        "claim": snippet(sent, 0, 220), "direction": "supporting",
                        "marker_hits": s, "matched_context_terms": overlap[:8],
                        "locator": dict(rec["locator"], quote=snippet(sent, 0, 220)),
                        "evidence_class": "E1_source_fact",
                    })
    conflicting.sort(key=lambda x: (-x["marker_hits"], -len(x["matched_context_terms"])))
    supporting.sort(key=lambda x: (-x["marker_hits"], -len(x["matched_context_terms"])))
    return conflicting[:24], supporting[:24]


def classify_novelty(text):
    low = text.lower()
    scores = [(k, sum(1 for m in marks if m in low)) for k, _, marks in NOVELTY_TYPES]
    scores.sort(key=lambda kv: -kv[1])
    if scores[0][1] == 0:
        return "undetermined", "材料不足以从逐字表述判定创新类型"
    return scores[0][0], "依据提案原文中的逐词命中（%s=%d）" % (scores[0][0], scores[0][1])


def build_four_deliverables(context, matrix, overlaps, conflicts, supporting, rules, dq):
    prop = context["proposal"]
    prop_loc = context["proposal_locator"]
    claims = context["novelty_claims"] or (["待从任务说明中抽取明确创新声明"] if prop else [])
    problem = {
        "testable_statement": (snippet(prop, 0, 320) if prop else "not_stated_in_materials"),
        "research_object": guess_field_value(prop or "", ["object", "subject", "dataset", "对象", "数据集", "样本"]) or "needs_confirmation",
        "key_variables": guess_field_value(prop or "", ["variable", "factor", "parameter", "变量", "因素", "参数"]) or "needs_confirmation",
        "comparison_baseline": guess_field_value(prop or "", ["baseline", "control", "compare", "基线", "对照", "比较"]) or "needs_confirmation",
        "expected_conclusion": guess_field_value(prop or "", ["expect", "hypothesis", "improve", "预期", "假设", "提高"]) or "needs_confirmation",
        "falsifiable_condition": guess_field_value(prop or "", ["falsif", "fail", "threshold", "criterion", "证伪", "失败", "阈值", "判据"]) or "needs_confirmation",
        "locator": prop_loc, "evidence_class": "E1_source_fact" if prop else "E4_unconfirmed",
        "evidence_strength": "weak", "status": "E3_agent_must_refine_to_testable_form",
        "agent_action": "把模糊设想改写为对象/变量/基线/预期/可证伪五要素齐全的可检验问题，逐项回指材料",
    }
    nearest = [{"source_id": o["source_id"], "file": o["file"], "overlap_score": o["overlap_score"],
                "locator": o["top_hits"][0]["locator"] if o["top_hits"] else {"file": o["file"]},
                "basis": "E2 词项重叠", "comparability": next(
                    (r["comparability"] for r in matrix if r["source_id"] == o["source_id"]), "not_comparable")}
               for o in overlaps[:3]]
    not_direct = [{"source_id": r["source_id"], "reason": r["not_comparable_reason"],
                   "locator": r["locator"]} for r in matrix if r["not_comparable_reason"]]
    prior_work = {
        "search_scope": rules.get("search_scope") or "not_stated_in_materials",
        "search_query": rules.get("search_query") or "not_stated_in_materials",
        "inclusion_criteria": rules.get("inclusion_rule") or "not_stated_in_materials",
        "exclusion_criteria": rules.get("exclusion_rule") or "not_stated_in_materials",
        "source_count": len(matrix), "record_count": sum(len(s["records"]) for s in []) or None,
        "comparison_matrix": matrix,
        "nearest_prior_work": nearest,
        "not_directly_comparable": not_direct,
        "evidence_class": "E1_source_fact + E2_computed_from_E1",
        "status": "E3_agent_must_verify_inclusion_and_comparability",
    }
    novelty_items = []
    for idx, claim in enumerate(claims, 1):
        ntype, nreason = classify_novelty(claim)
        covered_by = [{"source_id": o["source_id"], "file": o["file"],
                       "locator": o["top_hits"][0]["locator"] if o["top_hits"] else {"file": o["file"]},
                       "quote": o["top_hits"][0]["quote"] if o["top_hits"] else ""}
                      for o in overlaps[:2] if o["overlap_score"] >= 2]
        status = ("possibly_covered_by_provided_material" if covered_by
                  else "not_covered_in_provided_corpus_only")
        novelty_items.append({
            "id": "N%02d" % idx, "claim": claim, "novelty_type": ntype,
            "type_basis": nreason, "coverage_status": status,
            "covered_by": covered_by,
            "support_evidence": covered_by[:1],
            "refuting_evidence": [{"claim": "尚未核对所有冲突/局限证据与近邻工作全文",
                                   "status": "not_yet_excluded",
                                   "locator": {"file": "case.json", "field": "material not fully checked",
                                               "reason": "须 Agent 读真实材料补全"}}],
            "locator": context.get("proposal_locator") or {"file": "case.json", "field": "novelty_claims", "kind": "E1"},
            "scope_qualifier": "结论仅限所提供的材料范围；不得据此推断全局首创性",
            "evidence_strength": "weak", "status": "E3_agent_must_adjudicate",
            "evidence_class": "E2_computed_from_E1 + E3_hypothesis",
        })
    novelty = {
        "claims": novelty_items,
        "type_taxonomy": ["method", "data", "application_transfer", "conclusion_revision"],
        "conflicting_evidence": conflicts[:8],
        "supporting_evidence": supporting[:8],
        "status": "E3_agent_must_adjudicate_each_claim",
    }
    feasibility = []
    for dim, zh, marks in FEASIBILITY_DIMS:
        hits = []
        for src in _current_sources_cache[0]:
            for rec in src["records"]:
                low = rec["text"].lower()
                if any(m in low for m in marks):
                    hits.append({"source_id": src["source_id"], "locator": rec["locator"],
                                 "quote": guess_field_value(rec["text"], marks, 200) or snippet(rec["text"], 0, 200)})
        stated = rules.get("constraints", "") or ""
        if any(m in stated.lower() for m in marks):
            hits.append({"source_id": "CASE", "locator": rules.get("constraints_locator") or {"file": "case.json"},
                         "quote": snippet(stated, 0, 200)})
        status = "stated_with_source" if hits else "not_stated_in_materials"
        feasibility.append({
            "dimension": dim, "dimension_zh": zh, "status": status,
            "evidence": hits[:3], "locator": hits[0]["locator"] if hits else {"file": "case.json", "field": "dimension absent"},
            "assumption": "" if hits else "未提供该前提的来源与数值，不得视为已满足",
            "failure_risk": "前提未证实即推进会导致可行性结论失真" if not hits else "须核对来源是否适用于本提案约束",
            "evidence_class": "E1_source_fact" if hits else "E4_unconfirmed",
        })
    verdict = {
        "conditional_verdict": "insufficient_evidence_in_provided_corpus" if dq["insufficient_corpus"] else "provisional_conditional_continue",
        "conditions": ["逐项核对五类前提的来源与适用条件", "核对冲突证据并写明取舍"],
        "failure_risks": [f["failure_risk"] for f in feasibility if f["failure_risk"]],
        "premises": feasibility,
        "status": "E3_agent_must_issue_conditional_verdict",
        "prohibition": "不得只给笼统的可行性口号；每个前提必须有来源或明确标为假设",
    }
    return problem, prior_work, novelty, verdict


_current_sources_cache = [[]]


def build_six_contents(problem, prior_work, novelty, verdict, conflicts, supporting, overlaps, dq):
    return {
        "problem_decomposition": {
            "five_elements": {k: problem[k] for k in ("research_object", "key_variables", "comparison_baseline",
                                                      "expected_conclusion", "falsifiable_condition")},
            "testable_statement": problem["testable_statement"], "locator": problem["locator"],
            "status": problem["status"],
        },
        "search_coverage": {
            "query": prior_work["search_query"], "scope": prior_work["search_scope"],
            "inclusion_criteria": prior_work["inclusion_criteria"],
            "exclusion_criteria": prior_work["exclusion_criteria"],
            "source_count": prior_work["source_count"], "data_quality": dq,
            "status": "E3_agent_must_confirm_protocol_adherence",
        },
        "evidence_linking": {
            "comparison_matrix_rows": len(prior_work["comparison_matrix"]),
            "nearest_prior_work": prior_work["nearest_prior_work"],
            "evidence_ledger": [{"claim": "逐字来源", "evidence_class": "E1_source_fact",
                                 "locator": r["locator"]} for r in prior_work["comparison_matrix"][:10]],
            "status": "E3_agent_must_verify_all_locators",
        },
        "conflicting_evidence": {
            "items": conflicts[:12], "supporting_items": supporting[:6],
            "resolution_status": "not_yet_resolved_by_agent",
            "rule": "登记结论相反的文献并说明取舍，禁止只报支持性证据",
        },
        "synthesized_conclusion": {
            "statement": "待 Agent 基于四项交付与冲突证据形成有范围的综合判断",
            "scope_boundary": "仅限所提供材料与检索范围，不宣称全局完备或全局首创",
            "status": "E3_agent_must_write_bounded_conclusion",
        },
        "research_gaps": {
            "items": [{"gap": "需 Agent 在核对近邻工作与冲突证据后填写真正空白",
                       "basis": "not_stated_in_materials", "locator": {"file": "case.json"}}],
            "scope_boundary": "空白仅指本材料范围内未被覆盖的点，不等于全局首创性",
            "status": "E3_agent_must_identify_bounded_gaps",
        },
    }


def detect_data_quality(sources, unparsed, context, matrix):
    years = [y for row in matrix for y in YEAR_RE.findall(str(row.get("year", "")))]
    return {
        "empty_corpus": len(sources) == 0,
        "insufficient_corpus": len(sources) < 3,
        "unparsed_materials": unparsed,
        "missing_metadata_fields": ["year" if "not_stated" in str(r["year"]) else None for r in matrix],
        "conflicting_evidence_present": False,  # updated by caller
        "time_window_years": sorted(set(years)),
        "banned_claim_guard": "检索未命中仅代表本语料未命中，不得据此推断全局首创性",
        "source_count": len(sources),
        "record_count": sum(len(s["records"]) for s in sources),
    }


def contract_template(case):
    oc = case.get("output_contract") or {}
    fields = oc.get("fields") if isinstance(oc, dict) else oc
    if not isinstance(fields, list) or not fields:
        fields = ["case_id", "status", "result", "evidence", "uncertainty"]
    base = {}
    for f in fields:
        if f == "case_id":
            base[f] = case.get("case_id")
        elif f == "status":
            base[f] = "partial"
        elif f in ("uncertainty", "evidence", "sources", "changes", "conflicts"):
            base[f] = []
        else:
            base[f] = {}
    return fields, base


def run(case_path, input_dir, work_dir, output_dir):
    case = json.load(open(case_path, encoding="utf-8"))
    task_path = os.path.join(input_dir, "task.md")
    task_text = read_text(task_path) if os.path.isfile(task_path) else ""

    sources, unparsed = collect_materials(input_dir, case)
    _current_sources_cache[0] = sources

    prop_hits = find_case_text(case, ["proposal", "idea", "research_question", "hypothesis", "goal", "aim", "topic"])
    prop = prop_hits[0]["text"] if prop_hits else (task_text.strip()[:1500] if task_text.strip() else "")
    prop_loc = ({"file": "case.json", "field": prop_hits[0]["field"], "kind": "E1"} if prop_hits
                else ({"file": "task.md", "line": 1, "kind": "E1"} if task_text.strip() else {"file": "case.json", "reason": "proposal absent"}))
    claim_hits = find_case_text(case, ["novelty_claim", "innovation", "claim", "contribution"])
    claims = [h["text"] for h in claim_hits]
    scope_hits = find_case_text(case, ["search_scope", "scope", "query", "search_strategy"])
    inc_hits = find_case_text(case, ["inclusion", "include", "eligibility"])
    exc_hits = find_case_text(case, ["exclusion", "exclude", "reject"])
    con_hits = find_case_text(case, ["constraint", "budget", "timeline", "resource", "limitation_of_proposal"])
    rules = {
        "search_scope": scope_hits[0]["text"] if scope_hits else "",
        "search_query": scope_hits[0]["text"] if scope_hits else "",
        "inclusion_rule": inc_hits[0]["text"] if inc_hits else "",
        "exclusion_rule": exc_hits[0]["text"] if exc_hits else "",
        "constraints": con_hits[0]["text"] if con_hits else "",
        "constraints_locator": {"file": "case.json", "field": con_hits[0]["field"]} if con_hits else None,
    }
    extra_terms = case.get("keywords") or case.get("terms") or []
    context_terms = extract_terms(prop + " " + task_text, extra_terms)

    overlaps = compute_overlaps(context_terms, sources)
    matrix = build_comparison_matrix(sources, rules)
    conflicts, supporting = detect_conflicts(sources, context_terms)
    dq = detect_data_quality(sources, unparsed, {"proposal": prop}, matrix)
    dq["conflicting_evidence_present"] = bool(conflicts)
    dq["missing_metadata_fields"] = [x for x in dq["missing_metadata_fields"] if x]

    problem, prior_work, novelty, verdict = build_four_deliverables(
        {"proposal": prop, "proposal_locator": prop_loc, "novelty_claims": claims},
        matrix, overlaps, conflicts, supporting, rules, dq)
    prior_work["record_count"] = dq["record_count"]
    six = build_six_contents(problem, prior_work, novelty, verdict, conflicts, supporting, overlaps, dq)

    evidence = []
    for row in matrix:
        evidence.append({
            "source": row["file"], "source_id": row["source_id"],
            "locator": row["locator"], "claim": "逐字来源与比较字段",
            "quote": row["verbatim_quote"], "kind": "E1_source_fact", "version": row["sha256_12"] or "case-inline",
        })
        for field_name, val in row["fields"].items():
            if val != "not_stated_in_materials":
                evidence.append({
                    "source": row["file"], "source_id": row["source_id"],
                    "locator": dict(row["locator"], field=field_name, quote=val),
                    "claim": "%s: %s" % (field_name, val), "quote": val,
                    "kind": "E1_source_fact", "version": row["sha256_12"] or "case-inline",
                })
    for c in conflicts[:12]:
        evidence.append({"source": c["locator"]["file"], "locator": c["locator"],
                         "claim": c["claim"], "quote": c["claim"],
                         "kind": "E1_source_fact", "version": "as-provided"})
    for u in unparsed:
        evidence.append({"source": u["file"], "locator": {"reason": ", ".join(u["reasons"])},
                         "claim": "材料存在但未由事实层解析，须 Agent 亲自读取",
                         "kind": "E4_unconfirmed", "version": "as-provided"})

    uncertainty = {
        "unresolved": [u["file"] for u in unparsed],
        "assumptions": [
            "事实层只做逐字抽取与词项重叠计算，不做全局新颖性或完备性断言",
            "检索未命中只代表本材料范围内未命中，不得据此推断全局首创性",
        ],
        "needs_confirmation": [
            "研究问题的五要素是否齐全且可证伪", "纳排规则是否真正应用于每篇来源",
            "创新声明的四分类与覆盖判定", "冲突证据的取舍理由",
            "五类可行性前提是否有来源或需标为假设",
        ],
        "conflicts": conflicts[:12],
        "scope_boundary": "本结果仅覆盖 /input 内真实提供的材料与检索范围",
    }
    capability_trace = {
        "materials_parsed": len(sources), "records_extracted": dq["record_count"],
        "comparison_rows": len(matrix), "nearest_prior_work": len(prior_work["nearest_prior_work"]),
        "conflicting_evidence_detected": len(conflicts), "supporting_evidence_detected": len(supporting),
        "evidence_locators": len(evidence), "unparsed_materials": len(unparsed),
        "scope_guard": "corpus_bounded_only", "no_fabricated_scores": True,
    }
    four = {
        "problem_definition": problem, "prior_work_comparison": prior_work,
        "novelty_assessment": novelty, "feasibility_assessment": verdict,
    }
    fields, contract_base = contract_template(case)
    result = dict(contract_base)
    result.update({
        "case_id": case.get("case_id"),
        "status": "partial",
        "valid": True,
        "result": four,
        "five_deliverables": four,
        "six_contents": six,
        "interpretation": four,
        "evidence_matrix": matrix,
        "evidence": evidence,
        "sources": [{"source_id": s["source_id"], "file": s["file"], "format": s["format"],
                     "sha256_12": s["sha256_12"], "records": len(s["records"]),
                     "parse_notes": s["parse_notes"]} for s in sources],
        "conflicting_evidence": conflicts[:12],
        "uncertainty": uncertainty,
        "changes": [],
        "data_quality": dq,
        "capability_trace": capability_trace,
        "routing": {
            "status": "partial",
            "reason": "事实层已完成逐字定位与词项覆盖；四项交付须由 Agent 读真实材料后裁决并升级证据等级",
            "output_contract_fields": fields,
            "next_step": "按 SKILL.md 第 2 步读真实材料，裁决近邻工作、创新覆盖、冲突取舍与条件可行性",
        },
    })
    # Fill any unknown original contract fields with honest structured facts
    for f in fields:
        if f not in result or result[f] in ({}, [], None):
            if f in ("research_product", "product", "assessment", "review"):
                result[f] = four
            elif f in ("result_summary", "summary"):
                result[f] = {"conditional_verdict": verdict["conditional_verdict"],
                             "source_count": len(sources), "conflict_count": len(conflicts)}
            elif f == "status":
                result[f] = "partial"
            elif f == "case_id":
                result[f] = case.get("case_id")
            elif f in ("uncertainty", "evidence", "sources", "changes", "conflicts"):
                result[f] = conflicts[:12] if f == "conflicts" else (evidence if f == "evidence" else [])
            else:
                result[f] = {"status": "not_stated_in_materials", "evidence_class": "E4_unconfirmed"}

    os.makedirs(work_dir, exist_ok=True)
    os.makedirs(output_dir, exist_ok=True)
    facts = {
        "case_id": case.get("case_id"), "context_terms": context_terms,
        "proposal": prop, "proposal_locator": prop_loc, "rules": rules,
        "sources": sources, "comparison_matrix": matrix, "overlaps": overlaps,
        "conflicting_evidence": conflicts, "supporting_evidence": supporting,
        "data_quality": dq, "capability_trace": capability_trace,
        "input_summary": {"case_file": case_path, "task_file": task_path,
                          "source_count": len(sources), "record_count": dq["record_count"],
                          "unparsed_materials": unparsed},
        "materials_to_read_by_agent": [s["file"] for s in sources],
    }
    write_json(os.path.join(work_dir, "facts.json"), facts)
    write_json(os.path.join(work_dir, "analysis.json"), facts)
    write_json(os.path.join(output_dir, "result.json"), result)
    write_json(os.path.join(output_dir, "evidence.json"), evidence)
    return result


def main():
    ap = argparse.ArgumentParser(description="Deterministic evidence-fact layer")
    ap.add_argument("--case", required=True)
    ap.add_argument("--input-dir", required=True)
    ap.add_argument("--work", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    r = run(args.case, args.input_dir, args.work, args.output)
    print("facts ok: sources=%d, evidence=%d, status=%s" % (
        len(r["sources"]), len(r["evidence"]), r["status"]))


if __name__ == "__main__":
    main()
