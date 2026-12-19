#!/usr/bin/env python3
"""deck_common.py — shared primitives for the paper-to-academic-PPT skill.

Pure Python 3.9+ standard library. No network, no credentials, no third-party
requirements. Every other script in this skill imports from here, so the whole
package can be loaded under /skills/weekly-skill without installation.

Design contract (from the challenge statement):
  * /input/case.json carries case_id verbatim and the original output_contract.
  * /app/output/result.json must keep every original output_contract field.
  * Every result must carry input id, main result, evidence/source locators,
    run status and uncertainty.
  * Technical file checks never certify scientific quality.
"""
from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sys
import unicodedata
from pathlib import Path

# --------------------------------------------------------------------------
# 1. Official scoring surface (mirrors the challenge guide, verbatim intent)
# --------------------------------------------------------------------------
ARTIFACT_FIELDS = [
    "case_id", "status", "editable_source", "export_artifact",
    "content_map", "compliance_checks", "exceptions",
]
STATUS_ENUM = ["ok", "partial", "unable", "input_error"]

# 16 scoring points of the 100-point rubric.  Each is wired to a gate and to a
# deliverable in references/scoring-map.md; nothing here is a claimed score.
SCORING_POINTS = [
    ("P01", "实际效果/任务完成度", 15, "G03,G04,G05,G19", "主线成立、页序可讲、模板内可交付"),
    ("P02", "实际效果/结果正确性", 15, "G08,G09,G10,G11", "数字单位方法名、图表编号、示意图与实验数据区分"),
    ("P03", "实际效果/结果完整性", 5, "G06,G13,G14,G16,G22", "主线必需页与六类要素齐全"),
    ("P04", "实际效果/结果可核验性", 5, "G01,G02,G12,G16,G24", "页级金标准、源文件与导出件、逐页回溯"),
    ("P05", "使用增益/质量增益", 15, "G04,G06,G12,G14,G23", "同输入同模板同版本下页级正确性与版面合规"),
    ("P06", "使用增益/效率增益", 5, "G05,G17,G19", "端到端步数/耗时与人工修改页数下降"),
    ("P07", "使用增益/增益可验证性", 5, "G17,G18,G20,G21", "公平对照条件与可复跑记录"),
    ("P08", "创新增益/新增能力", 5, "G10,G12,G13,G14,G19,G22,G23", "页级图表定位、占位符约束排版、备注分离生成"),
    ("P09", "创新增益/方法改进", 5, "G04,G07,G15,G19", "主线抽取、页结构映射、图表对齐、备注生成"),
    ("P10", "创新增益/创新证据", 5, "G18,G20,G21", "相对通用工具/手工流程/相邻课题的边界与消融"),
    ("P11", "可靠体验/调用与易用性", 3, "G01,G02,G24", "正确触发、按说明跑出可编辑 PPT"),
    ("P12", "可靠体验/运行稳定性", 4, "G16,G17,G23,G24", "不同论文/模板/重复运行不崩版"),
    ("P13", "可靠体验/异常处理", 3, "G17", "缺图/图片公式/加密/占位符不足/缺字体/超页"),
    ("P14", "生态贡献/文档完整性", 3, "G18", "说明、依赖、模板要求、示例、范围、限制、维护"),
    ("P15", "生态贡献/资源可复用性", 4, "G18", "Skill、模板、页级大纲、证据映射表、金标准"),
    ("P16", "生态贡献/分享推广价值", 3, "G18", "可分享案例、模板方法、实践经验"),
]

# Six official breakthrough directions.
BREAKTHROUGH = [
    ("B1", "论文主线提取", "G03,G04,G19", "storyline-rules.md / ESS role-ranked page plan"),
    ("B2", "页结构与信息分层", "G05,G06,G07,G20", "deck-spec.json slides[] + DED density descriptors"),
    ("B3", "图表引用与证据保留", "G08,G09,G10,G11,G12,G19", "slide-evidence-map.csv + 5-level quote snap"),
    ("B4", "讲解逻辑与备注", "G13,G22", "speaker-notes.md + Jaccard anti-echo + Q&A binding"),
    ("B5", "模板约束与版面适配", "G14,G15,G23", "template-inventory.json + master/layout reuse"),
    ("B6", "导出渲染与可编辑性", "G16,G24", "pptx + PDF/PNG previews + font/render + mirror"),
]

# Mechanical gates. "measured" is always a number or a literal finding, never
# the phrase "符合要求" (the guide explicitly forbids unmeasured compliance).
GATES = [
    ("G01", "输出契约字段齐全且形状正确", "P04,P11"),
    ("G02", "case_id 与 /input/case.json 逐字一致", "P04,P11"),
    ("G03", "主线骨架覆盖 问题/方法/证据/结论/限制 且顺序可讲", "P01"),
    ("G04", "主线与论文贡献一致（每页主张挂在真实证据单元上）", "P01,P05,P09"),
    ("G05", "页数不超上限、时长预算与逐页时长一致", "P01,P06"),
    ("G06", "每页唯一行动标题（结论句、全稿不重名）", "P03,P05"),
    ("G07", "单页信息密度（要点数/行数/词数）受控", "P09"),
    ("G08", "页面数值逐字可在材料索引命中", "P02"),
    ("G09", "单位、图注与必要条件说明保留", "P02"),
    ("G10", "图表编号与正文引用/真实图资产对齐", "P02,P08"),
    ("G11", "示意图不冒充实验数据、他人结果不冒充本文结果", "P02"),
    ("G12", "页级证据定位（5 级引语命中）与页级金标准", "P04,P08"),
    ("G13", "讲稿备注与页面文字分离（Jaccard）且含过渡/强调/补证", "P03,P08"),
    ("G14", "模板母版/布局/占位符/字号层级/配色/页脚未被覆盖", "P03,P05,P08"),
    ("G15", "长标题、多图并列、大表格的版面适配", "P09"),
    ("G16", "可编辑 PPTX + 真实渲染预览 + 字体/版本记录", "P03,P04,P12"),
    ("G17", "异常识别与诚实降级、运行效率记录", "P06,P07,P12,P13"),
    ("G18", "文档/可复用资源/复跑记录/创新消融边界", "P07,P10,P14,P15,P16"),
    ("G19", "ESS 证据种子：页面文字逐字接地且零写作可交付", "P01,P08,P09"),
    ("G20", "DED 六方向特征量运行时实测", "P07,P10"),
    ("G21", "IMA 同输入内部方法消融且标明非平台基线", "P07,P10"),
    ("G22", "追问预案绑定页号与证据定位", "P03,P08"),
    ("G23", "真实母版/布局/主题/页脚复用记录与字体风险", "P05,P08,P12"),
    ("G24", "契约镜像 /app/outputs/result.json 与复跑 sha 一致", "P04,P11,P12"),
]

ROLE_SEQUENCE = ["problem", "method", "evidence", "conclusion", "limitation"]
ROLE_ALIASES = {
    "问题": "problem", "研究问题": "problem", "motivation_gap": "problem",
    "title_and_thesis": "problem", "background": "problem", "gap": "problem",
    "方法": "method", "methods_pipeline": "method", "approach": "method",
    "证据": "evidence", "key_results": "evidence", "result": "evidence",
    "ablation_comparison": "evidence", "results": "evidence",
    "结论": "conclusion", "contribution": "conclusion", "discussion": "conclusion",
    "限制": "limitation", "limitations_conclusions": "limitation",
    "future_work": "limitation", "limitation": "limitation",
}

PLACEHOLDER = {"", "-", "n/a", "na", "none", "null", "tbd", "todo", "?",
               "unknown", "待补充", "未知", "无", "符合要求", "符合"}
TEXT_EXT = {".md", ".txt", ".tex", ".csv", ".json", ".html", ".htm",
            ".xml", ".bib", ".rst", ".tsv", ".yaml", ".yml"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".svg", ".tif", ".tiff", ".webp", ".eps", ".pdf"}
DECK_EXT = {".pptx", ".potx", ".pptm"}
NUMBER_RE = re.compile(r"(?<![A-Za-z0-9_])([+-]?\d{1,3}(?:,\d{3})*(?:\.\d+)?|\d+\.\d+|\d+)(?:\s*)(%|‰|mg|kg|g|ml|mL|L|mol|mmol|nM|µM|uM|M|K|°C|K|nm|µm|um|mm|cm|m|s|ms|h|eV|keV|MPa|Pa|Hz|kHz|GHz|dB|pF|Å|A|U|kJ|J|W|kW|×|x)?", re.I)
UNIT_RE = re.compile(r"(?i)\b(%|‰|mg|kg|g|ml|L|mol|mmol|nM|µM|uM|M|K|°C|nm|µm|um|mm|cm|m|s|ms|h|eV|keV|MPa|Pa|Hz|kHz|GHz|dB|pF|Å|U|kJ|J|W|kW)\b")
FIGREF_RE = re.compile(r"(?i)\b(figure|fig\.?|table|tab\.?|eq\.?|equation|scheme|supp(?:lementary)?\.?\s*fig\.?|图|表|公式|补充图)\s*[#:]?\s*([A-Za-z0-9]+(?:\.[A-Za-z0-9]+)?)")
ECHO_MARKERS = ["过渡", "接下来", "下面", "强调", "注意", "重点", "如果", "追问", "补充",
                "transition", "next", "emphas", "note that", "if asked", "because"]
MIN_FONT_PT = 14.0


# --------------------------------------------------------------------------
# 2. Small IO / text helpers
# --------------------------------------------------------------------------
def read_json(path, default=None):
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def write_json(path, obj):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=1)
        f.write("\n")
    return path


def write_text(path, text):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text if text.endswith("\n") else text + "\n")
    return path


def write_csv(path, header, rows):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow(["" if v is None else (json.dumps(v, ensure_ascii=False)
                        if isinstance(v, (list, dict)) else v) for v in r])
    return path


def sha256_file(path):
    h = hashlib.sha256()
    try:
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return ""


def sha256_text(text):
    return hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()


def norm(text):
    if text is None:
        return ""
    s = unicodedata.normalize("NFKC", str(text))
    s = s.replace("\u00a0", " ").replace("\u2212", "-").replace("\u2013", "-")
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def loose(text):
    """Comparable form for verbatim checks: NFKC, lowercase, no punctuation noise."""
    s = norm(text).lower()
    s = re.sub(r"[\s,;:：，；、。\.（）()\[\]【】\"'`*_/\\-]", "", s)
    return s


def tokens(text):
    """Latin words + CJK bigrams, so Chinese note-echo detection is meaningful."""
    out = []
    for m in re.finditer(r"[\u4e00-\u9fff]+|[a-z0-9][a-z0-9'\-]*", norm(text).lower()):
        t = m.group(0)
        if re.match(r"[\u4e00-\u9fff]", t):
            out.extend([t] if len(t) == 1 else [t[i:i + 2] for i in range(len(t) - 1)])
        elif len(t) > 1:
            out.append(t)
    return out


def jaccard(a, b):
    sa, sb = set(tokens(a)), set(tokens(b))
    if not sa or not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)


def is_empty(v):
    if v is None:
        return True
    if isinstance(v, str):
        return norm(v).lower() in PLACEHOLDER
    if isinstance(v, (list, dict, tuple)):
        return len(v) == 0
    return False


def numbers_in(text):
    """Literal numeric tokens (with immediately attached units) in a string."""
    out = []
    for m in NUMBER_RE.finditer(norm(text)):
        out.append(norm(m.group(0)))
    return out


def words(text):
    """CJK-aware density measure: CJK chars count 1, latin words count 1."""
    s = norm(text)
    cjk = len(re.findall(r"[\u4e00-\u9fff]", s))
    latin = len(re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-]*", s))
    return cjk + latin


def as_list(v):
    if v is None:
        return []
    return v if isinstance(v, list) else [v]


def rel(path, root):
    try:
        return str(Path(path).resolve().relative_to(Path(root).resolve())).replace("\\", "/")
    except Exception:
        return str(path).replace("\\", "/")


def safe_name(s):
    return re.sub(r"[^A-Za-z0-9_.\-]", "_", str(s))[:120]


def find_first(d, keys, default=None):
    """Case/task files use aliases; read whichever key actually exists."""
    if not isinstance(d, dict):
        return default
    for k in keys:
        if k in d and not is_empty(d[k]):
            return d[k]
    # one level of nesting
    for holder in ("constraints", "task", "brief", "presentation_meta", "input_constraints"):
        sub = d.get(holder)
        if isinstance(sub, dict):
            for k in keys:
                if k in sub and not is_empty(sub[k]):
                    return sub[k]
    return default


def to_int(v, default=None):
    try:
        return int(float(str(v).strip()))
    except Exception:
        return default


def role_of(name):
    if not name:
        return ""
    key = norm(name).lower()
    if key in ROLE_SEQUENCE:
        return key
    if key in ROLE_ALIASES:
        return ROLE_ALIASES[key]
    for k, v in ROLE_ALIASES.items():
        if k in key:
            return v
    return ""


# --------------------------------------------------------------------------
# 3. Material index (real files, real locators, real SHA-256)
# --------------------------------------------------------------------------
def _pdf_units(path, relp, max_units=4000):
    """Optional PDF text layer. Never OCR-guess; absence is reported honestly."""
    units = []
    text = None
    try:
        import fitz  # PyMuPDF, optional
        doc = fitz.open(path)
        for pno, page in enumerate(doc, 1):
            t = page.get_text("text") or ""
            text = (text or "") + t
            blocks = [b.strip() for b in re.split(r"\n\s*\n", t) if b.strip()]
            for bno, b in enumerate(blocks, 1):
                units.append({"source_rel": relp, "locator": "p%db%d" % (pno, bno),
                              "text": norm(b)[:2000], "page": pno})
        doc.close()
    except Exception:
        try:
            from pypdf import PdfReader  # optional
            rd = PdfReader(path)
            for pno, page in enumerate(rd.pages, 1):
                t = page.extract_text() or ""
                for bno, b in enumerate([x.strip() for x in re.split(r"\n\s*\n", t) if x.strip()], 1):
                    units.append({"source_rel": relp, "locator": "p%db%d" % (pno, bno),
                                  "text": norm(b)[:2000], "page": pno})
        except Exception:
            return [], None
    return units[:max_units], ("text_layer" if text else None)


def scan_input(input_dir, work_dir):
    """Index /input into real, greppable text units, figures and deck templates."""
    root = Path(input_dir)
    units, files, images, decks, pdf_state = [], [], [], [], {}
    if not root.is_dir():
        return {"units": [], "files": [], "images": [], "decks": [], "pdf_state": {},
                "index_path": "", "errors": ["input_dir_missing:%s" % input_dir]}
    for p in sorted(root.rglob("*")):
        if not p.is_file() or p.name.startswith("."):
            continue
        relp = rel(p, root)
        ext = p.suffix.lower()
        rec = {"path": str(p), "source_rel": relp, "ext": ext,
               "size": p.stat().st_size, "sha256": sha256_file(p)}
        files.append(rec)
        if ext in IMAGE_EXT:
            images.append(rec)
        if ext in DECK_EXT:
            decks.append(rec)
        if ext == ".pdf":
            pu, state = _pdf_units(p, relp)
            units.extend(pu)
            pdf_state[relp] = {"units": len(pu), "text_layer": bool(state),
                               "encrypted": False, "note": "no_text_layer" if not pu else "text_layer"}
        elif ext in TEXT_EXT and p.stat().st_size < 8_000_000:
            try:
                raw = p.read_text(encoding="utf-8", errors="replace")
            except Exception:
                continue
            chunks = [c for c in re.split(r"\n\s*\n", raw) if c.strip()]
            if not chunks and raw.strip():
                chunks = [raw]
            line_no = 1
            for c in chunks:
                n_lines = c.count("\n") + 1
                units.append({"source_rel": relp, "locator": "L%d-L%d" % (line_no, line_no + n_lines - 1),
                              "text": norm(c)[:4000], "page": None})
                line_no += n_lines + 1
            units = units[:12000]
    for i, u in enumerate(units, 1):
        u["unit_id"] = "u%05d" % i
        u["sha256"] = sha256_text(u["text"])
    index = {"units": units, "files": files, "images": images, "decks": decks,
             "pdf_state": pdf_state, "errors": []}
    Path(work_dir).mkdir(parents=True, exist_ok=True)
    index["index_path"] = str(Path(work_dir) / "material-index.json")
    write_json(index["index_path"], index)
    return index


def corpus_text(index):
    return "\n".join(u["text"] for u in index.get("units", []))


def quote_snap(index, quote):
    """5-level verbatim quote anchoring. Returns the best level and locator."""
    q = norm(quote)
    if not q:
        return {"level": "L0_missing", "matched": False, "locator": "", "snapped": ""}
    lq = loose(q)
    for lvl, test in (("L1_exact", lambda t: q in t),
                      ("L2_normalized", lambda t: norm(t) == q),
                      ("L3_loose", lambda t: lq and lq in loose(t))):
        for u in index.get("units", []):
            if test(u["text"]):
                return {"level": lvl, "matched": True, "locator": "%s#%s" % (u["source_rel"], u["locator"]),
                        "snapped": q[:240]}
    qt = set(tokens(q))
    if len(qt) >= 3:
        best, ratio = None, 0.0
        for u in index.get("units", []):
            ut = set(tokens(u["text"]))
            r = len(qt & ut) / max(1, len(qt))
            if r > ratio:
                best, ratio = u, r
        if ratio >= 0.8:
            return {"level": "L4_token_anchor", "matched": True,
                    "locator": "%s#%s" % (best["source_rel"], best["locator"]),
                    "snapped": q[:240]}
    sub = q[:40]
    for u in index.get("units", []):
        if sub and loose(sub) and loose(sub) in loose(u["text"]):
            return {"level": "L5_ellipsis_anchor", "matched": True,
                    "locator": "%s#%s" % (u["source_rel"], u["locator"]), "snapped": sub}
    return {"level": "L6_unmatched", "matched": False, "locator": "", "snapped": ""}


def numeric_grounding(index, texts):
    """Every numeric literal on the slides must be findable in the materials."""
    pool = loose(corpus_text(index))
    checked, missing = 0, []
    for t in texts:
        for n in numbers_in(t):
            checked += 1
            key = loose(n)
            if key and key not in pool:
                missing.append(n)
    return {"checked": checked, "missing": missing,
            "coverage": round(1.0 - len(missing) / max(1, checked), 4)}


def emit_banner(cmd):
    sys.stderr.write("[deckstudio] %s\n" % cmd)
