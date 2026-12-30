#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Material inventory, locator-preserving extraction, fact-candidate harvesting,
task-contract parsing and manuscript skeleton generation.

Pure Python 3 standard library; optional upgrades when pymupdf/fitz, pypdf,
pdfplumber, python-docx, openpyxl or PIL are installed. No network access.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

TEXT_EXTS = {".md", ".txt", ".tex", ".rst", ".yaml", ".yml", ".json", ".jsonl",
             ".csv", ".tsv", ".bib", ".ris", ".xml", ".html", ".htm", ".log",
             ".py", ".r", ".ipynb", ".acl", ".org"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp", ".webp", ".gif"}

SECTION_PATTERNS = [
    ("abstract", r"摘\s*要|\babstract\b", "## 摘要"),
    ("introduction", r"引\s*言|前\s*言|\bintroduction\b|\bbackground\b", "## 引言"),
    ("methods", r"方\s*法|材料与方法|实验方法|\bmethods?\b|\bmaterials?\s+and\s+methods\b", "## 方法"),
    ("results", r"结\s*果|\bresults?\b|\bfindings\b", "## 结果"),
    ("discussion", r"讨\s*论|\bdiscussion\b", "## 讨论"),
    ("conclusion", r"结\s*论|结\s*语|\bconclusions?\b", "## 结论"),
    ("references", r"参考文献|\breferences?\b|\bbibliography\b", "## 参考文献"),
    ("data_availability", r"数据可得性|数据可用性|\bdata\s+availability\b", "## 数据可得性声明"),
    ("ethics", r"伦理|知情同意|\bethics\b|\binformed\s+consent\b", "## 伦理声明"),
    ("conflict_of_interest", r"利益冲突|\bconflict\s+of\s+interest\b|\bcompeting\s+interests\b", "## 利益冲突声明"),
    ("funding", r"基金|资助|\bfunding\b|\bgrant\b", "## 基金声明"),
    ("acknowledgements", r"致\s*谢|\backnowledg(e)?ments?\b", "## 致谢"),
    ("figure_captions", r"图注|图版说明|\bfigure\s+captions?\b", "## 图注"),
    ("table_captions", r"表注|\btable\s+captions?\b", "## 表注"),
    ("supplementary", r"补充材料|附录|\bsupplementary\b|\bappendix\b", "## 补充材料"),
]

CITATION_STYLES = [
    ("GB/T 7714", r"GB/T\s*7714|国标引用|中文引文格式"),
    ("APA", r"\bAPA\b|American Psychological Association"),
    ("Vancouver", r"\bVancouver\b|温哥华格式|\[\d+\]\s*作者"),
    ("IEEE", r"\bIEEE\s*style\b|IEEE\s*格式"),
    ("Nature", r"\bNature\s*style\b|Nature\s*格式"),
    ("ACS", r"\bACS\s*style\b|ACS\s*格式"),
    ("Chicago", r"\bChicago\b"),
]

UNIT_RE = (
    r"(?:ng/mL|mg/mL|µg/mL|μg/mL|ug/mL|mg/kg|mL/min|cells/mL|"
    r"%|％|mg|mL|μl|µL|ul|μg|µg|ug|ng|pg|kg|g|μm|µm|um|nm|mm|cm|km|m|"
    r"min|ms|h|d|s|°C|℃|K|MPa|kPa|Pa|eV|keV|mol|mM|μM|µM|nM|M|pmol|nmol|"
    r"IU|U|L|bp|kb|Mb|Gb|Hz|kHz|MHz|GHz|V|mV|mA|A|mW|W|kJ|J|kcal|cal|rpm|"
    r"gf|N|SD|SEM|CI|fold|cells|mice|rats|patients|subjects|participants)"
)
FACT_PATTERNS = [
    ("number_unit", re.compile(r"(?<![\w.])(\d+(?:\.\d+)?(?:[×xX]\s*10\^?[-−]?\d+)?\s*(?:±\s*\d+(?:\.\d+)?\s*)?" + UNIT_RE + r")\b")),
    ("percentage", re.compile(r"(?<![\w.])(\d+(?:\.\d+)?\s*(?:%|％)(?:\s*\(?\s*[±]\s*\d+(?:\.\d+)?\s*\)?)?)")),
    ("p_value", re.compile(r"(\bp\s*[<>=≤≥≠]\s*0?\.\d+(?:[×xX]\s*10\^?[-−]?\d+)?|\bp\s*<\s*0?\.00\d+)", re.I)),
    ("sample_size", re.compile(r"\b([nN]\s*=\s*\d[\d,]*(?:\s*[±(]\s*[^)\n]{0,30}\)?)?)")),
    ("ci", re.compile(r"(\d+\s*%\s*CI\b[^;\n.,]{0,40})", re.I)),
    ("doi", re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)")),
    ("author_year", re.compile(r"\b([A-Z][A-Za-z\-]{2,}(?:\s+(?:&|and|et\s+al\.?)|\s+[A-Z][A-Za-z\-]{2,})?\s*[, (]?(?:19|20)\d{2}[a-z]?)\b")),
    ("figure_table", re.compile(r"^((?:图|表|Fig\.?|Figure|Table)\s*\d+[^\n]{0,120})", re.I | re.M)),
    ("stat_test", re.compile(r"\b(ANOVA|t-test|chi-square|Pearson|Spearman|Mann-Whitney|Kaplan-Meier|log-rank|regression|显著(?:性)?|significant(?:ly)?)\b", re.I)),
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def decode_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def inventory_files(input_dir: Path) -> list[dict]:
    items = []
    for p in sorted(input_dir.rglob("*")):
        if not p.is_file():
            continue
        rel = p.relative_to(input_dir).as_posix()
        ext = p.suffix.lower()
        if ext in TEXT_EXTS:
            kind = "text"
        elif ext == ".pdf":
            kind = "pdf"
        elif ext in {".docx", ".doc"}:
            kind = "word"
        elif ext in {".xlsx", ".xls", ".xlsm"}:
            kind = "spreadsheet"
        elif ext in IMAGE_EXTS:
            kind = "image"
        else:
            kind = "other"
        items.append({
            "path": rel,
            "abs_path": str(p),
            "size_bytes": p.stat().st_size,
            "sha256": sha256(p),
            "extension": ext,
            "kind": kind,
        })
    return items


def _pdf_blocks(path: Path) -> tuple[list[dict], str]:
    # Prefer PyMuPDF for page-accurate text; fall back to pdfplumber, then pypdf.
    try:
        import pymupdf  # type: ignore
    except ImportError:
        try:
            import fitz as pymupdf  # type: ignore
        except ImportError:
            pymupdf = None

    if pymupdf is not None:
        try:
            doc = pymupdf.open(str(path))
            blocks = []
            for i, page in enumerate(doc, 1):
                txt = page.get_text("text") or ""
                for ln, line in enumerate(txt.splitlines(), 1):
                    if line.strip():
                        blocks.append({"locator": f"p.{i}.L{ln}", "text": line.strip()})
            doc.close()
            if blocks:
                return blocks, "pymupdf"
        except Exception:
            pass

    try:
        import pdfplumber  # type: ignore
        blocks = []
        with pdfplumber.open(str(path)) as pdf:
            for i, page in enumerate(pdf.pages, 1):
                txt = page.extract_text() or ""
                for ln, line in enumerate(txt.splitlines(), 1):
                    if line.strip():
                        blocks.append({"locator": f"p.{i}.L{ln}", "text": line.strip()})
                try:
                    for ti, tbl in enumerate(page.extract_tables() or [], 1):
                        for ri, row in enumerate(tbl or [], 1):
                            cells = " | ".join((c or "").replace("\n", " ") for c in row)
                            if cells.strip(" |"):
                                blocks.append({"locator": f"p.{i}.table.{ti}.row.{ri}", "text": cells})
                except Exception:
                    pass
        if blocks:
            return blocks, "pdfplumber"
    except Exception:
        pass

    try:
        from pypdf import PdfReader  # type: ignore
        reader = PdfReader(str(path))
        blocks = []
        for i, page in enumerate(reader.pages, 1):
            txt = page.extract_text() or ""
            for ln, line in enumerate(txt.splitlines(), 1):
                if line.strip():
                    blocks.append({"locator": f"p.{i}.L{ln}", "text": line.strip()})
        if blocks:
            return blocks, "pypdf"
    except Exception:
        pass
    return [], "pdf_no_text_extractor"


def _docx_blocks(path: Path) -> tuple[list[dict], str]:
    try:
        import docx  # type: ignore
        d = docx.Document(str(path))
        blocks = []
        for i, p in enumerate(d.paragraphs, 1):
            if p.text.strip():
                style = getattr(getattr(p, "style", None), "name", "")
                blocks.append({"locator": f"P{i}", "text": f"[{style}] {p.text.strip()}" if style else p.text.strip()})
        for ti, tbl in enumerate(d.tables, 1):
            for ri, row in enumerate(tbl.rows, 1):
                cells = " | ".join(c.text.strip().replace("\n", " ") for c in row.cells)
                if cells.strip(" |"):
                    blocks.append({"locator": f"T{ti}.R{ri}", "text": cells})
        if blocks:
            return blocks, "python-docx"
    except Exception:
        pass
    # stdlib fallback: OOXML word/document.xml
    try:
        with zipfile.ZipFile(path) as z:
            root = ET.fromstring(z.read("word/document.xml"))
        ns = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
        body = root.find("w:body", ns)
        blocks = []
        if body is not None:
            pidx = 0
            tidx = 0
            for child in body:
                tag = child.tag.split("}")[-1]
                if tag == "p":
                    pidx += 1
                    text = "".join(t.text or "" for t in child.findall(".//w:t", ns)).strip()
                    if text:
                        blocks.append({"locator": f"P{pidx}", "text": text})
                elif tag == "tbl":
                    tidx += 1
                    for ri, tr in enumerate(child.findall("w:tr", ns), 1):
                        cells = []
                        for tc in tr.findall("w:tc", ns):
                            cells.append("".join(t.text or "" for t in tc.findall(".//w:t", ns)).strip())
                        line = " | ".join(cells)
                        if line.strip(" |"):
                            blocks.append({"locator": f"T{tidx}.R{ri}", "text": line})
        return blocks, "ooxml-stdlib"
    except Exception as exc:
        return [], f"docx_failed:{type(exc).__name__}"


def _xlsx_blocks(path: Path) -> tuple[list[dict], str]:
    try:
        import openpyxl  # type: ignore
        wb = openpyxl.load_workbook(str(path), data_only=True, read_only=True)
        blocks = []
        for ws in wb.worksheets:
            for ri, row in enumerate(ws.iter_rows(values_only=True), 1):
                vals = ["" if v is None else str(v) for v in row]
                line = " | ".join(vals)
                if line.strip(" |"):
                    blocks.append({"locator": f"{ws.title}!row.{ri}", "text": line})
        wb.close()
        return blocks, "openpyxl"
    except Exception as exc:
        return [], f"xlsx_failed:{type(exc).__name__}"


def _csv_blocks(path: Path, delimiter: str = ",") -> tuple[list[dict], str]:
    blocks = []
    with path.open("r", encoding="utf-8-sig", errors="replace", newline="") as f:
        for ri, row in enumerate(csv.reader(f, delimiter=delimiter), 1):
            line = " | ".join(c.strip() for c in row)
            if line.strip(" |"):
                blocks.append({"locator": f"row.{ri}", "text": line})
    return blocks, "csv"


def _text_blocks(path: Path) -> tuple[list[dict], str]:
    text = decode_bytes(path.read_bytes())
    blocks = []
    for ln, line in enumerate(text.splitlines(), 1):
        if line.strip():
            blocks.append({"locator": f"L{ln}", "text": line.rstrip()})
    return blocks, "plain-text"


def _image_blocks(path: Path) -> tuple[list[dict], str]:
    meta = []
    try:
        from PIL import Image  # type: ignore
        with Image.open(path) as im:
            meta.append(f"image format={im.format} size={im.size} mode={im.mode}")
    except Exception:
        meta.append("image metadata unavailable")
    try:
        import pytesseract  # type: ignore
        from PIL import Image  # type: ignore
        ocr = pytesseract.image_to_string(Image.open(path))
        for ln, line in enumerate(ocr.splitlines(), 1):
            if line.strip():
                meta.append(f"OCR.L{ln}: {line.strip()}")
        return [{"locator": f"OCR.L{ln}", "text": line.strip()} for ln, line in enumerate(ocr.splitlines(), 1) if line.strip()], "ocr"
    except Exception:
        return [{"locator": "metadata", "text": m} for m in meta], "image_metadata_only"


def extract_file(path: Path, rel: str) -> tuple[list[dict], str]:
    ext = path.suffix.lower()
    if ext == ".pdf":
        return _pdf_blocks(path)
    if ext in {".docx", ".doc"}:
        if ext == ".docx":
            return _docx_blocks(path)
        return [], "legacy_doc_unsupported"
    if ext in {".xlsx", ".xlsm", ".xls"}:
        return _xlsx_blocks(path)
    if ext == ".csv":
        return _csv_blocks(path, ",")
    if ext == ".tsv":
        return _csv_blocks(path, "\t")
    if ext in IMAGE_EXTS:
        return _image_blocks(path)
    if ext in TEXT_EXTS or ext == "":
        return _text_blocks(path)
    return [], f"unsupported_extension:{ext or 'none'}"


def normalize_contract(contract) -> dict:
    """Normalise every supported output_contract shape without inventing field names.

    Supported shapes:
      {"manuscript": "string", "evidence_map": "object", ...}
      {"fields": {"manuscript": "string", ...}}
      {"fields": [{"name": "manuscript", "type": "string"}, ...]}
      {"required": ["manuscript", ...]} / {"required_fields": [...]}
      ["manuscript", "evidence_map", ...]
    """
    if contract is None:
        return {"style": "absent", "fields": {}, "raw": None,
                "note": "No output_contract found; preserve all case_id and task-required fields honestly."}
    fields: dict[str, object] = {}
    style = "direct_dict"
    if isinstance(contract, dict):
        for key in ("fields", "required_fields", "required", "keys", "schema", "output_fields"):
            val = contract.get(key)
            if isinstance(val, dict):
                fields = dict(val)
                style = f"nested:{key}:dict"
                break
            if isinstance(val, list):
                for item in val:
                    if isinstance(item, dict) and item.get("name"):
                        fields[str(item["name"])] = item.get("type", "unspecified")
                    elif isinstance(item, str):
                        fields[item] = "unspecified"
                style = f"nested:{key}:list"
                break
        if not fields:
            fields = {str(k): v for k, v in contract.items()}
            style = "direct_dict"
    elif isinstance(contract, list):
        for item in contract:
            if isinstance(item, dict) and item.get("name"):
                fields[str(item["name"])] = item.get("type", "unspecified")
            elif isinstance(item, str):
                fields[item] = "unspecified"
        style = "list"
    else:
        style = f"unrecognised:{type(contract).__name__}"
    return {"style": style, "fields": fields, "raw": contract,
            "note": "Preserve every field name verbatim in /app/output/result.json; never invent or rename contract fields."}


def detect_action(task_text: str, case_obj: dict) -> str:
    blob = (task_text or "") + " " + json.dumps(case_obj, ensure_ascii=False)
    if re.search(r"双语|中英对照|bilingual|translate|翻译", blob, re.I):
        return "bilingual"
    if re.search(r"改写|修订|改稿|润色|revise|rewrite|edit\s+the\s+draft", blob, re.I):
        return "revise"
    if re.search(r"校对|核查|核验|校对稿|proofread|fact[- ]?check|audit", blob, re.I):
        return "proofread"
    if re.search(r"统一.*格式|格式化|引用格式|format|reference\s+style", blob, re.I):
        return "format"
    if re.search(r"结构化|字段|JSON|table|清单", blob, re.I) and not re.search(r"章节稿|论文正文", blob, re.I):
        return "structured"
    return "generate"


def parse_case_profile(input_dir: Path, extracted: dict[str, list[dict]]) -> dict:
    case_file = None
    candidates = [input_dir / "case.json"]
    candidates += sorted(input_dir.rglob("case.json"))
    candidates += sorted(input_dir.rglob("*.json"))
    for c in candidates:
        if c.is_file():
            try:
                obj = json.loads(decode_bytes(c.read_bytes()))
                if isinstance(obj, dict) and ("case_id" in obj or "output_contract" in obj or "task" in obj):
                    case_file = c
                    break
            except Exception:
                continue

    case_obj = {}
    if case_file:
        try:
            case_obj = json.loads(decode_bytes(case_file.read_bytes()))
        except Exception:
            case_obj = {}

    task_file = None
    for name in ("task.md", "instruction.md", "TASK.md", "README.md"):
        p = input_dir / name
        if p.is_file():
            task_file = p
            break
    if task_file is None:
        for p in sorted(input_dir.rglob("*.md")):
            if "task" in p.name.lower() or "instruction" in p.name.lower():
                task_file = p
                break
    task_text = ""
    if task_file:
        for b in extracted.get(task_file.relative_to(input_dir).as_posix(), []):
            task_text += b["text"] + "\n"

    flat_text = task_text
    for rel, blocks in extracted.items():
        if len(flat_text) < 20000:
            flat_text += "\n" + "\n".join(b["text"] for b in blocks[:400])

    sections = [heading for key, pat, heading in SECTION_PATTERNS if re.search(pat, task_text, re.I)]
    styles = [name for name, pat in CITATION_STYLES if re.search(pat, flat_text, re.I)]
    word_match = re.search(r"(\d[\d,]*)\s*(?:[-–~至到]\s*(\d[\d,]*)?)?\s*(?:字|words?|词|characters?)", task_text, re.I)
    bilingual = bool(re.search(r"双语|中英|bilingual|English\s+and\s+Chinese|中英文对照", task_text, re.I))

    return {
        "case_id": case_obj.get("case_id") or case_obj.get("id") or case_obj.get("caseId"),
        "case_file": case_file.relative_to(input_dir).as_posix() if case_file else None,
        "task_file": task_file.relative_to(input_dir).as_posix() if task_file else None,
        "output_contract": case_obj.get("output_contract"),
        "contract_normalized": normalize_contract(case_obj.get("output_contract")),
        "case_top_level_keys": sorted(case_obj.keys()) if isinstance(case_obj, dict) else [],
        "task_text": task_text[:30000],
        "detected_action": detect_action(task_text, case_obj),
        "detected_sections": sections,
        "detected_citation_styles": styles,
        "detected_word_range": word_match.group(0) if word_match else None,
        "detected_bilingual": bilingual,
        "note": "Detected requirements are heuristic hints; task.md and case.json are authoritative.",
    }


def harvest_fact_candidates(extracted: dict[str, list[dict]], max_items: int = 2500) -> list[dict]:
    out = []
    seen = set()
    for rel, blocks in extracted.items():
        for b in blocks:
            txt = b["text"]
            for ftype, pat in FACT_PATTERNS:
                for m in pat.finditer(txt):
                    val = m.group(1).strip() if m.lastindex else m.group(0).strip()
                    key = (ftype, val.lower(), rel, b["locator"])
                    if key in seen:
                        continue
                    seen.add(key)
                    start = max(0, m.start() - 80)
                    end = min(len(txt), m.end() + 120)
                    out.append({
                        "id": f"FC-{len(out)+1:04d}",
                        "type": ftype,
                        "value": val,
                        "source_file": rel,
                        "source_locator": b["locator"],
                        "context": txt[start:end].replace("\n", " "),
                        "verification": "candidate",
                    })
                    if len(out) >= max_items:
                        return out
    return out


def make_skeleton(profile: dict) -> str:
    cid = profile.get("case_id") or "<CASE_ID>"
    title = "学术论文草稿（证据绑定式）"
    sections = profile.get("detected_sections") or ["## 摘要", "## 引言", "## 方法", "## 结果", "## 讨论", "## 结论", "## 参考文献"]
    lines = [
        f"# {title}",
        "",
        f"> 案例标识：{cid}；本文件为待填充骨架，不是成品稿件。",
        "> 写作时逐条替换为台账已核验的正文；任何材料未给出的信息保留 [MISSING_IN_MATERIALS: ...] 标记。",
        "",
    ]
    for sec in sections:
        lines += [sec, "", "[MISSING_IN_MATERIALS: 依据 /app/output/evidence_map.json 写入经核验的内容]", ""]
    lines += [
        "## 修改与复核记录",
        "",
        "- 证据映射见 `evidence_map.json`；人工复核点见 `review_checklist.md`。",
        "",
    ]
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser(description="Evidence-bound academic writing: material pipeline")
    ap.add_argument("--input", default="/input", help="input case directory")
    ap.add_argument("--work", default="/app/work", help="working directory")
    ap.add_argument("--output", default="/app/output", help="final output directory")
    ap.add_argument("--max-candidates", type=int, default=2500)
    args = ap.parse_args()

    input_dir = Path(args.input)
    work_dir = Path(args.work)
    out_dir = Path(args.output)
    if not input_dir.is_dir():
        print(json.dumps({"error": f"input directory not found: {input_dir}"}, ensure_ascii=False))
        return 2
    (work_dir / "extracted").mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    inv = inventory_files(input_dir)
    extracted: dict[str, list[dict]] = {}
    extractors: dict[str, str] = {}
    for item in inv:
        rel = item["path"]
        src = Path(item["abs_path"])
        blocks, method = extract_file(src, rel)
        extracted[rel] = blocks
        extractors[rel] = method
        target = work_dir / "extracted" / (rel.replace("/", "__") + ".txt")
        with target.open("w", encoding="utf-8") as f:
            for b in blocks:
                f.write(f"[{b['locator']}] {b['text']}\n")

    profile = parse_case_profile(input_dir, extracted)
    facts = harvest_fact_candidates(extracted, args.max_candidates)

    def dump(path: Path, obj) -> None:
        with path.open("w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)

    dump(work_dir / "inventory.json", {"input_dir": str(input_dir), "files": inv, "extractors": extractors})
    dump(work_dir / "extracted" / "index.json", {
        rel: {"block_count": len(blocks), "method": extractors.get(rel),
              "first_locator": blocks[0]["locator"] if blocks else None,
              "last_locator": blocks[-1]["locator"] if blocks else None}
        for rel, blocks in extracted.items()
    })
    dump(work_dir / "case_profile.json", profile)
    norm_contract = profile["contract_normalized"]
    dump(work_dir / "contract_fields.json", {
        "case_id": profile.get("case_id"),
        "style": norm_contract["style"],
        "required_fields": list(norm_contract["fields"].keys()),
        "field_specs": norm_contract["fields"],
        "required_result_keys": ["case_id"] + list(norm_contract["fields"].keys()),
        "note": norm_contract["note"],
    })
    dump(work_dir / "fact_candidates.json", {"count": len(facts), "candidates": facts})
    (work_dir / "manuscript_skeleton.md").write_text(make_skeleton(profile), encoding="utf-8")

    template_path = Path(__file__).resolve().parent.parent / "templates" / "evidence_map.template.json"
    if template_path.is_file():
        tpl = json.loads(template_path.read_text(encoding="utf-8"))
        tpl["case_id"] = profile.get("case_id")
        tpl["fact_candidates_seed"] = facts[:200]
        dump(work_dir / "evidence_map.template.json", tpl)

    summary = {
        "case_id": profile.get("case_id"),
        "case_file": profile.get("case_file"),
        "task_file": profile.get("task_file"),
        "output_contract_style": norm_contract["style"],
        "output_contract_keys": list(norm_contract["fields"].keys()),
        "files": len(inv),
        "extracted_blocks": sum(len(v) for v in extracted.values()),
        "fact_candidates": len(facts),
        "detected_action": profile.get("detected_action"),
        "detected_sections": profile.get("detected_sections"),
        "detected_citation_styles": profile.get("detected_citation_styles"),
        "detected_word_range": profile.get("detected_word_range"),
        "detected_bilingual": profile.get("detected_bilingual"),
        "unreadable_files": [rel for rel, m in extractors.items() if m.startswith(("unsupported", "legacy", "pdf_no", "docx_failed", "xlsx_failed"))],
        "outputs": ["case_profile.json", "contract_fields.json", "inventory.json",
                    "extracted/index.json", "fact_candidates.json",
                    "manuscript_skeleton.md", "evidence_map.template.json"],
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
