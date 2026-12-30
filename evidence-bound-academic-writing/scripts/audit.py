#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Mechanical audit for evidence-bound academic writing outputs.

Checks output-contract compliance, provenance quote fidelity, numeric grounding,
citation closure, section/figure/table completeness, abstract-results consistency
and honest uncertainty records. Writes audit_report.json and review_checklist.md.
Pure Python 3 standard library; no network access.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pipeline import normalize_contract  # noqa: E402

UNIT_RE = (
    r"(?:ng/mL|mg/mL|µg/mL|μg/mL|ug/mL|mg/kg|mL/min|cells/mL|"
    r"%|％|mg|mL|μl|µL|ul|μg|µg|ug|ng|pg|kg|g|μm|µm|um|nm|mm|cm|km|m|"
    r"min|ms|h|d|s|°C|℃|K|MPa|kPa|Pa|eV|keV|mol|mM|μM|µM|nM|M|pmol|nmol|"
    r"IU|U|L|bp|kb|Mb|Gb|Hz|kHz|MHz|GHz|V|mV|mA|A|mW|W|kJ|J|kcal|cal|rpm|"
    r"gf|N|SD|SEM|CI|fold|cells|mice|rats|patients|subjects|participants)"
)
NUM_PATTERNS = [
    re.compile(r"(?<![\w.])(\d+(?:\.\d+)?(?:[×xX]\s*10\^?[-−]?\d+)?\s*(?:±\s*\d+(?:\.\d+)?\s*)?" + UNIT_RE + r")\b"),
    re.compile(r"(?<![\w.])(\d+(?:\.\d+)?\s*(?:%|％))"),
    re.compile(r"(\bp\s*[<>=≤≥≠]\s*0?\.\d+(?:[×xX]\s*10\^?[-−]?\d+)?)", re.I),
    re.compile(r"\b([nN]\s*=\s*\d[\d,]*)"),
    re.compile(r"\b(10\.\d{4,9}/[-._;()/:A-Za-z0-9]+)"),
]
CITATION_KEY_RE = re.compile(r"\[@([A-Za-z0-9_:.\-]+)\]")
NUM_CITE_RE = re.compile(r"\[(\d+(?:\s*[,，\-–]\s*\d+)*)\]")
CITATION_AUTHOR_YEAR_RE = re.compile(r"\(([A-Z][A-Za-z\-]+(?:\s+(?:&|and|et\s+al\.?)\s*[A-Z][A-Za-z\-]*)?),\s*((?:19|20)\d{2}[a-z]?)\)")
MARKER_RE = re.compile(r"\[(?:MISSING_IN_MATERIALS|NEEDS_HUMAN_CONFIRMATION|UNVERIFIED)[^]]*\]")
CAUSAL_RE = re.compile(r"导致|证明(?:了)?|causes?|proves?|demonstrates?\s+that", re.I)


def load_json(path: Path, default=None):
    if not path.is_file():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def norm(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


def strip_locators(text: str) -> str:
    return re.sub(r"^\[[^\]]+\]\s*", "", text, flags=re.M)


def load_sources(work_dir: Path) -> dict[str, str]:
    out = {}
    idx = work_dir / "extracted" / "index.json"
    for p in sorted((work_dir / "extracted").glob("*.txt")):
        if p.name == "index.json":
            continue
        rel = p.name.replace("__", "/")
        if rel.endswith(".txt"):
            rel = rel[:-4]
        out[rel] = strip_locators(p.read_text(encoding="utf-8", errors="replace"))
    if not out and idx.is_file():
        pass
    return out


def add(checks: list[dict], cid: str, level: str, category: str, message: str, details=None) -> None:
    checks.append({"id": cid, "level": level, "category": category,
                   "message": message, "details": details or []})


def read_case_contract(input_dir: Path, profile: dict) -> dict:
    """Read the authoritative output_contract directly from /input/case.json."""
    case_file = input_dir / "case.json"
    obj = load_json(case_file)
    if isinstance(obj, dict):
        norm = normalize_contract(obj.get("output_contract"))
        return {"case_id": obj.get("case_id") or obj.get("id") or obj.get("caseId"),
                "style": norm["style"], "fields": norm["fields"], "source": str(case_file)}
    cn = profile.get("contract_normalized") or {}
    return {"case_id": profile.get("case_id"), "style": cn.get("style", "absent"),
            "fields": cn.get("fields", {}), "source": "work/case_profile.json"}


def is_empty_value(v) -> bool:
    if v is None:
        return True
    if isinstance(v, str) and not v.strip():
        return True
    if isinstance(v, (list, dict, tuple, set)) and len(v) == 0:
        return True
    return False


def collect(result: dict, key: str):
    """Read a provenance field from top level or the three-block skeleton."""
    if not isinstance(result, dict):
        return None
    for container in (result, result.get("version_and_boundaries"),
                      result.get("evidence_and_sources"), result.get("deliverable")):
        if isinstance(container, dict) and container.get(key):
            return container[key]
    return None


RUBRIC_KEYWORDS = [
    "数值", "单位", "样本量", "统计显著性", "图注", "作者", "年份", "期刊", "DOI",
    "章节", "图表", "参考文献", "数据可得性声明", "章节层级", "引用格式",
    "来源定位", "修改记录", "人工复核点", "待核清单", "术语", "缩写",
    "对照组", "过度引用", "因果", "evidence_map", "uncertainties", "change_records",
]


def rubric_hints(artifact_text: str) -> dict:
    low = artifact_text.lower()
    present = [k for k in RUBRIC_KEYWORDS if k.lower() in low]
    missing = [k for k in RUBRIC_KEYWORDS if k.lower() not in low]
    return {"coverage": round(len(present) / len(RUBRIC_KEYWORDS), 3),
            "present": present, "missing": missing,
            "note": "Advisory hints tied to the task's scoring language; absence is not a mechanical failure."}


def main() -> int:
    ap = argparse.ArgumentParser(description="Audit evidence-bound academic writing outputs")
    ap.add_argument("mode", nargs="?", default="audit", choices=["audit", "contract"],
                    help="audit = full audit; contract = print the real output_contract fields")
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()

    work_dir, out_dir = Path(args.work), Path(args.output)
    profile = load_json(work_dir / "case_profile.json", {}) or {}
    case_contract = read_case_contract(Path(args.input), profile)
    if args.mode == "contract":
        print(json.dumps(case_contract, ensure_ascii=False, indent=2))
        result_now = load_json(out_dir / "result.json")
        if isinstance(result_now, dict):
            print(json.dumps({"result_present_fields": sorted(result_now.keys()),
                              "missing_required_fields": [
                                  k for k in ["case_id"] + list(case_contract["fields"])
                                  if k not in result_now]}, ensure_ascii=False, indent=2))
        return 0

    inventory = load_json(work_dir / "inventory.json", {}) or {}
    known_files = {f.get("path") for f in inventory.get("files", [])}
    sources = load_sources(work_dir)
    result = load_json(out_dir / "result.json")
    evidence = load_json(out_dir / "evidence_map.json", {}) or {}

    checks: list[dict] = []

    # 1. result.json presence, validity and case_id
    if not isinstance(result, dict):
        add(checks, "R01", "fail", "result", "result.json 缺失或非 JSON 对象")
        result = {}
    else:
        cid = profile.get("case_id")
        if cid and result.get("case_id") != cid:
            add(checks, "R02", "fail", "result", f"result.json 的 case_id 与输入不一致: {result.get('case_id')} != {cid}")
        else:
            add(checks, "R02", "pass", "result", "case_id 校验通过")
        status = result.get("status")
        if status in {"completed", "partial", "failed", "complete", "blocked"}:
            add(checks, "R03", "pass", "result", f"status={status}")
            if status not in {"completed", "complete"} and not (collect(result, "limitations") or collect(result, "uncertainties")):
                add(checks, "R03b", "fail", "result", "非 completed 状态必须写明 limitations/uncertainties")
        else:
            add(checks, "R03", "fail", "result", "status 必须为 completed/partial/failed 之一")

    # 2. output_contract completeness (normalized: handles nested fields/required/list)
    required_fields = ["case_id"] + list(case_contract["fields"].keys())
    if not case_contract["fields"] and profile.get("output_contract") is not None:
        add(checks, "C01", "warn", "contract",
            f"output_contract 形态未识别 ({case_contract['style']})，请人工核对 result.json 字段")
    else:
        missing = [k for k in required_fields if k not in result]
        if missing:
            add(checks, "C01", "fail", "contract",
                f"output_contract 字段缺失 ({case_contract['style']}): {missing}", missing)
        else:
            add(checks, "C01", "pass", "contract",
                f"output_contract 全部 {len(required_fields)} 个必需字段存在（含 case_id，形态={case_contract['style']}）")
        empty = [k for k in required_fields if k in result and is_empty_value(result[k])]
        if empty:
            unc_text = json.dumps(collect(result, "uncertainties") or [], ensure_ascii=False)
            unexplained = [k for k in empty if k not in unc_text and k != "case_id"]
            if unexplained:
                add(checks, "C01b", "fail", "contract",
                    "契约字段为空且未在 uncertainties 中说明（不得静默以 null 蒙混）", unexplained)
            else:
                add(checks, "C01b", "warn", "contract", "存在空契约字段但已在 uncertainties 说明", empty)
        else:
            add(checks, "C01b", "pass", "contract", "全部契约字段均已填值")

    # 3. provenance / change / uncertainty records
    for key, cid_ in [("uncertainties", "C02"), ("change_records", "C03")]:
        val = collect(result, key) or evidence.get(key)
        if not val:
            add(checks, cid_, "warn", "provenance", f"未记录 {key}（建议写入 result.json）")
        else:
            add(checks, cid_, "pass", "provenance", f"已记录 {key}")

    # 4. manuscript presence and substance
    ms_path = out_dir / "manuscript.md"
    rel_ms = result.get("manuscript_path")
    if not ms_path.is_file() and isinstance(rel_ms, str):
        cand = out_dir / rel_ms
        if cand.is_file():
            ms_path = cand
    manuscript = ms_path.read_text(encoding="utf-8") if ms_path.is_file() else ""
    if len(manuscript.strip()) < 150:
        add(checks, "M01", "fail", "manuscript", "主稿件缺失或过短（不是可进入修改环节的成品稿件）")
    else:
        n_markers = len(MARKER_RE.findall(manuscript))
        add(checks, "M01", "pass", "manuscript", f"主稿件存在（{len(manuscript)} 字符，显式标注 {n_markers} 处）")

    # 5. required sections
    secs = profile.get("detected_sections") or []
    if secs:
        missing_secs = []
        for heading in secs:
            label = re.sub(r"^#+\s*", "", heading)
            if not re.search(re.escape(label), manuscript, re.I):
                # try English/Chinese alias from SECTION_PATTERNS
                aliases = {"摘要": r"摘\s*要|abstract", "引言": r"引\s*言|introduction", "方法": r"方\s*法|method",
                           "结果": r"结\s*果|result", "讨论": r"讨\s*论|discussion", "结论": r"结\s*论|conclusion",
                           "参考文献": r"参考文献|reference", "数据可得性声明": r"数据可得性|data availability",
                           "伦理声明": r"伦理|ethics", "利益冲突声明": r"利益冲突|conflict of interest",
                           "基金声明": r"基金|funding", "致谢": r"致\s*谢|acknowledg"}
                pat = aliases.get(label)
                if not (pat and re.search(pat, manuscript, re.I)):
                    missing_secs.append(label)
        if missing_secs:
            add(checks, "M02", "warn", "structure", f"任务中出现的章节/声明在稿件中未检出: {missing_secs}", missing_secs)
        else:
            add(checks, "M02", "pass", "structure", "检出的章节/声明字段齐备")

    # 6. evidence map integrity & quote fidelity
    entries = evidence.get("evidence") or evidence.get("claims") or []
    if not isinstance(entries, list):
        entries = []
    if not entries:
        add(checks, "E01", "fail", "evidence", "evidence_map.json 无 evidence 条目，无法逐条回溯")
    else:
        required = ["claim_id", "claim_text", "source_file", "source_locator", "verbatim_quote", "verification"]
        bad_schema, bad_file, bad_quote, conflicts = [], [], [], []
        for e in entries:
            if not isinstance(e, dict):
                continue
            miss = [k for k in required if k not in e]
            if miss:
                bad_schema.append((e.get("claim_id"), miss))
            sf = e.get("source_file")
            if sf and known_files and sf not in known_files and sf not in sources:
                bad_file.append((e.get("claim_id"), sf))
            q = norm(e.get("verbatim_quote", ""))
            if q and sf in sources and len(q) >= 6:
                if q not in norm(sources[sf]) and not any(q in norm(s) for s in sources.values()):
                    bad_quote.append((e.get("claim_id"), sf, e.get("source_locator"), e.get("verbatim_quote", "")[:80]))
            if e.get("verification") == "conflict":
                conflicts.append(e.get("claim_id"))
        if bad_schema:
            add(checks, "E01", "fail", "evidence", "证据条目字段缺失", bad_schema[:20])
        else:
            add(checks, "E01", "pass", "evidence", f"证据台账 {len(entries)} 条，字段完整")
        if bad_file:
            add(checks, "E02", "fail", "evidence", "证据指向不存在的输入文件", bad_file[:20])
        else:
            add(checks, "E02", "pass", "evidence", "证据文件引用均存在")
        if bad_quote:
            add(checks, "E03", "fail", "evidence", "引文原文未在指定材料中找到（疑似伪造定位）", bad_quote[:20])
        else:
            add(checks, "E03", "pass", "evidence", "引文原文与抽取材料匹配")
        if conflicts:
            add(checks, "E04", "warn", "evidence", f"存在口径冲突条目，需人工确认: {conflicts[:20]}")

    # 7. numeric grounding: every number in manuscript must exist in sources or evidence quotes
    clean_ms = MARKER_RE.sub("", manuscript)
    all_source_text = norm("\n".join(sources.values()))
    evidence_text = norm(" ".join(str(e.get("verbatim_quote", "")) + " " + str(e.get("claim_text", "")) for e in entries))
    found_nums, ungrounded = set(), []
    for pat in NUM_PATTERNS:
        for m in pat.finditer(clean_ms):
            val = m.group(1).strip()
            nv = norm(val)
            if nv in found_nums:
                continue
            found_nums.add(nv)
            if nv not in all_source_text and nv not in evidence_text:
                ungrounded.append(val)
    if ungrounded:
        add(checks, "N01", "fail", "numerics", "稿件中出现材料中未检出的数值/DOI", ungrounded[:30])
    else:
        add(checks, "N01", "pass", "numerics", f"稿件 {len(found_nums)} 个数值/DOI 均可回溯到材料或证据台账")

    # 8. citation closure
    keys = set(CITATION_KEY_RE.findall(clean_ms))
    num_cites = set()
    for group in NUM_CITE_RE.findall(clean_ms):
        for part in re.split(r"[,，]", group):
            part = part.strip()
            if "-" in part or "–" in part:
                try:
                    a, b = [int(x) for x in re.split(r"[-–]", part)]
                    if 0 < b - a <= 50:
                        num_cites.update(str(x) for x in range(a, b + 1))
                except ValueError:
                    pass
            elif part.isdigit():
                num_cites.add(part)
    author_years = CITATION_AUTHOR_YEAR_RE.findall(clean_ms)
    bib = evidence.get("citations") or evidence.get("references") or []
    bib_keys = set()
    if isinstance(bib, list):
        for item in bib:
            if isinstance(item, dict):
                for k in ("key", "citation_key", "id", "number", "index"):
                    if item.get(k):
                        bib_keys.add(str(item[k]))
                for k in ("doi", "DOI"):
                    if item.get(k):
                        bib_keys.add(str(item[k]))
    elif isinstance(bib, dict):
        bib_keys = set(bib.keys())
    all_keys = keys | num_cites
    if all_keys and not bib_keys:
        add(checks, "F01", "warn", "citation", "稿件含引用但未在 evidence_map.json 中登记文献表，无法核验闭合")
    elif all_keys:
        orphan_keys = sorted(all_keys - bib_keys)
        if orphan_keys:
            add(checks, "F01", "fail", "citation", "正文引用键未在文献表/证据台账中登记", orphan_keys[:30])
        else:
            add(checks, "F01", "pass", "citation", f"引用闭合检查通过（{len(all_keys)} 个键，{len(author_years)} 处作者-年份）")
    elif author_years:
        add(checks, "F01", "pass", "citation", f"检出 {len(author_years)} 处作者-年份引用，请核对文献表")
    else:
        add(checks, "F01", "warn", "citation", "稿件未检出引用；若材料含文献请确认是否需要引用")

    # 8b. citation metadata completeness and decorative citations
    bib_items = [x for x in bib if isinstance(x, dict)] if isinstance(bib, list) else []
    if bib_items:
        meta_missing, decorative = [], []
        for idx, item in enumerate(bib_items, 1):
            key = str(item.get("key") or item.get("citation_key") or item.get("id") or idx)
            for field in ("authors", "year", "journal"):
                v = item.get(field)
                if is_empty_value(v) or (isinstance(v, str) and "UNVERIFIED" in v):
                    meta_missing.append(f"{key}.{field}")
            doi = item.get("doi") or item.get("DOI")
            if is_empty_value(doi) and not (isinstance(item.get("note"), str) and "UNVERIFIED" in item["note"]):
                meta_missing.append(f"{key}.doi")
            supported = item.get("supports_claim_ids") or []
            if key not in all_keys and not supported and not (item.get("doi") and str(item.get("doi")) in all_keys):
                decorative.append(key)
        if meta_missing:
            add(checks, "F02", "warn", "citation",
                "文献条目的作者/年份/期刊/DOI 缺失或未核验（禁止补造，应标 UNVERIFIED）", meta_missing[:30])
        else:
            add(checks, "F02", "pass", "citation", "文献条目元数据齐备且已核验")
        if decorative:
            add(checks, "F03", "warn", "citation", "文献表中存在正文未引用的条目（疑似装饰性引用）", decorative[:30])
        else:
            add(checks, "F03", "pass", "citation", "无装饰性引用")

    # 9. figure/table numbering
    fig_nums = [int(x) for x in re.findall(r"(?:图|Fig\.?|Figure)\s*(\d+)", clean_ms, re.I)]
    tab_nums = [int(x) for x in re.findall(r"(?:表|Table)\s*(\d+)", clean_ms, re.I)]
    for label, nums in [("图", fig_nums), ("表", tab_nums)]:
        if not nums:
            continue
        uniq = sorted(set(nums))
        if uniq != list(range(1, max(uniq) + 1)):
            add(checks, "G01", "warn", "numbering", f"{label}编号不连续: {uniq}")
        else:
            add(checks, "G01", "pass", "numbering", f"{label}编号连续（1..{max(uniq)}）")

    # 10. abstract vs results number consistency
    m_abs = re.search(r"(?:##\s*摘\s*要|##\s*Abstract)([\s\S]*?)(?=\n##\s|\Z)", manuscript, re.I)
    m_res = re.search(r"(?:##\s*结\s*果|##\s*Results?)([\s\S]*?)(?=\n##\s|\Z)", manuscript, re.I)
    if m_abs and m_res:
        abs_nums = {norm(m.group(1)) for p in NUM_PATTERNS for m in p.finditer(MARKER_RE.sub("", m_abs.group(1)))}
        res_nums = {norm(m.group(1)) for p in NUM_PATTERNS for m in p.finditer(MARKER_RE.sub("", m_res.group(1)))}
        diff = sorted(abs_nums - res_nums)
        if diff:
            add(checks, "X01", "warn", "consistency", "摘要中的数值未在结果段出现，请交叉核对", diff[:20])
        else:
            add(checks, "X01", "pass", "consistency", "摘要与结果段数值一致")

    # 11. untagged placeholders and marker-to-uncertainty linkage
    loose_placeholders = re.findall(r"\b(?:TODO|TBD|FIXME)\b|(?<!\[)待补(?!\])", clean_ms)
    if loose_placeholders:
        add(checks, "U01", "warn", "uncertainty", "存在未规范标注的占位文本", loose_placeholders[:20])
    markers = sorted(set(MARKER_RE.findall(manuscript)))
    unc_text = json.dumps(collect(result, "uncertainties") or evidence.get("uncertainties", []), ensure_ascii=False)
    unlisted = [m for m in markers if m not in unc_text]
    if unlisted:
        add(checks, "U02", "warn", "uncertainty", "稿件中的缺项标注未同步列入 uncertainties", unlisted[:20])
    elif markers:
        add(checks, "U02", "pass", "uncertainty", f"{len(markers)} 处缺项标注已同步到 uncertainties")

    # 12. causal language guard
    if CAUSAL_RE.search(clean_ms):
        add(checks, "X02", "warn", "interpretation", "稿件含因果性措辞，请核对材料是否支持因果推断；否则改为相关/伴随表述")

    # 12b. terminology / abbreviation consistency
    abbr_defs = re.findall(r"([\u4e00-\u9fffA-Za-z][\u4e00-\u9fffA-Za-z\s\-]{2,40})\s*[（(]\s*([A-Z]{2,10})\s*[）)]", clean_ms)
    abbr_issues = [a for _, a in abbr_defs if len(re.findall(r"\b" + re.escape(a) + r"\b", clean_ms)) < 2]
    if abbr_issues:
        add(checks, "X03", "warn", "terminology", "缩写首次定义后未在正文复用，请统一术语与缩写", abbr_issues[:20])
    else:
        add(checks, "X03", "pass", "terminology", f"术语/缩写一致性检查通过（{len(abbr_defs)} 项定义）")

    # 12c. methods vs results numeric consistency
    m_met = re.search(r"(?:##\s*方\s*法|##\s*Methods?)([\s\S]*?)(?=\n##\s|\Z)", manuscript, re.I)
    if m_met and m_res:
        met_nums = {norm(m.group(1)) for p in NUM_PATTERNS for m in p.finditer(MARKER_RE.sub("", m_met.group(1)))}
        res_nums = {norm(m.group(1)) for p in NUM_PATTERNS for m in p.finditer(MARKER_RE.sub("", m_res.group(1)))}
        met_only = sorted(met_nums - res_nums)
        if met_only:
            add(checks, "X04", "warn", "consistency", "方法段中的数值未在结果段出现，请核对方法与实际步骤是否一致", met_only[:20])
        else:
            add(checks, "X04", "pass", "consistency", "方法段与结果段数值一致")

    # 13. editable docx and real preview check
    docx_path = out_dir / "manuscript.docx"
    if docx_path.is_file() and docx_path.stat().st_size > 500:
        add(checks, "D01", "pass", "editable", "可编辑 manuscript.docx 已生成")
    else:
        add(checks, "D01", "warn", "editable", "未发现 manuscript.docx，建议运行 docx_export.py 导出可编辑 Word 稿件")
    prev_status = load_json(out_dir / "preview" / "preview_status.json", {}) or {}
    if prev_status.get("available"):
        add(checks, "D02", "pass", "preview", "真实 PDF/PNG 预览已生成")
    else:
        add(checks, "D02", "warn", "preview", f"未生成真实预览（诚实记录）：{prev_status.get('reason') or 'preview_status.json 缺失'}")

    counts = {lvl: sum(1 for c in checks if c["level"] == lvl) for lvl in ("fail", "warn", "pass")}
    hints = rubric_hints("\n".join([
        manuscript, json.dumps(evidence, ensure_ascii=False),
        json.dumps(result, ensure_ascii=False),
        (out_dir / "review_checklist.md").read_text(encoding="utf-8") if (out_dir / "review_checklist.md").is_file() else "",
    ]))
    report = {"case_id": profile.get("case_id"), "counts": counts, "checks": checks,
              "contract_fields": required_fields, "contract_style": case_contract["style"],
              "rubric_hints": hints}
    (out_dir / "audit_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# 人工复核清单", "", f"- 审计结果：{counts['fail']} 项 fail，{counts['warn']} 项 warn，{counts['pass']} 项 pass。",
             f"- 契约字段形态：{case_contract['style']}；评分关键词覆盖：{hints['coverage']:.0%}（缺失：{', '.join(hints['missing']) or '无'}）。", ""]
    lines += ["## 必须修复（fail）", ""]
    fails = [c for c in checks if c["level"] == "fail"]
    lines += [f"- **{c['id']} [{c['category']}]** {c['message']}" + (f"：{c['details'][:10]}" if c["details"] else "") for c in fails] or ["- 无。"]
    lines += ["", "## 需人工确认（warn）", ""]
    warns = [c for c in checks if c["level"] == "warn"]
    lines += [f"- **{c['id']} [{c['category']}]** {c['message']}" + (f"：{c['details'][:10]}" if c["details"] else "") for c in warns] or ["- 无。"]
    lines += ["", "## 证据台账中的冲突项", ""]
    conflicts = [e for e in entries if isinstance(e, dict) and e.get("verification") in ("conflict", "missing")]
    lines += [f"- `{e.get('claim_id')}` [{e.get('verification')}] {e.get('claim_text', '')[:140]} @ {e.get('source_file')}:{e.get('source_locator')}" for e in conflicts] or ["- 无。"]
    lines += ["", "## 稿件中的显式缺项标注", ""]
    lines += [f"- `{m}`" for m in markers] or ["- 无。"]
    lines += ["", "## 缺项与不确定性标注", ""]
    for u in (collect(result, "uncertainties") or evidence.get("uncertainties") or []):
        if isinstance(u, dict):
            lines.append(f"- `{u.get('id', 'U')}` [{u.get('type', 'unknown')}] {u.get('description', '')} — 建议：{u.get('suggested_human_action', '人工核对')}")
        else:
            lines.append(f"- {u}")
    (out_dir / "review_checklist.md").write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(json.dumps({"counts": counts, "fail_ids": [c["id"] for c in fails],
                      "warn_ids": [c["id"] for c in warns],
                      "contract_fields": required_fields,
                      "rubric_coverage": hints["coverage"],
                      "rubric_missing": hints["missing"]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
