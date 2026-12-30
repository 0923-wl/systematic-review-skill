#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit.py - 论证与章节一致性审查 Skill 的确定性工具层。

设计原则
  * 脚本只做"事实层"：解析输入、建立锚点、校验记录、组装结果。判断（主张、证据、问题、严重度）由模型完成。
  * 契约从真实 /input/case.json 读取并逐字保留；脚本不假设字段名，只按名称/描述猜测角色，模型可覆盖。
  * validate / verify 只读模型记录，绝不改写结论；assemble 只收编通过校验的记录。
  * 仅依赖 Python 标准库；pymupdf / pypdf / pdftotext 可选，用于 PDF 文本层。

子命令
  bootstrap  解析 case.json + task.md -> contract.json / facets / materials，并写出诚实的 partial result.json
  extract    解析材料 -> manuscript.jsonl（带段落锚点）/ chunks / structure / numbers 报告
  packet     生成 evidence_packet.md（主张 x 证据对照、跨章节并排、数字候选）
  validate   校验 claims.jsonl / findings.jsonl / checks.jsonl（逐字摘录、枚举、严重度判据）
  assemble   合并记录 -> result.json（含全部契约字段）+ report.md + audit_trail.jsonl
  verify     只读终检 -> output-check.json

用法示例
  python audit.py bootstrap --input /input --work /app/work --output /app/output
  python audit.py extract   --input /input --work /app/work --output /app/output
  python audit.py validate  --input /input --work /app/work --output /app/output --stage findings
  python audit.py assemble  --input /input --work /app/work --output /app/output
  python audit.py verify    --input /input --work /app/work --output /app/output
"""
from __future__ import annotations


import argparse
import ast
import datetime as _dt
import difflib
import glob
import hashlib
import json
import os
import re
import subprocess
import sys
import zipfile
from collections import OrderedDict, defaultdict

VERSION = "1.0.0"
TOOL_NAME = "paper-argument-consistency-audit"

# ---------------------------------------------------------------- 枚举（与 references/finding_schema.md 一致）
CATEGORIES = OrderedDict([
    ("fact_check", "事实核验"),
    ("citation_support", "引用支持"),
    ("method_design", "方法设计"),
    ("statistical_reporting", "统计报告"),
    ("argument_chain", "论证链"),
    ("academic_norm", "学术规范"),
    ("evidence_support", "证据支撑"),
    ("cross_section", "章节衔接与前后一致性"),
])
SIX_REQUIRED = ["fact_check", "citation_support", "method_design", "statistical_reporting", "argument_chain", "academic_norm"]
FINDING_TYPES = ["factual_error", "evidence_insufficient", "inconsistency", "logic_gap", "norm_issue", "suggestion"]
SEVERITIES = ["high", "medium", "low"]
VERDICTS = ["pass", "finding", "needs_review", "unchecked"]
SPEAKERS = ["author", "cited", "hypothetical", "control_or_assumption"]
STRENGTHS = ["causal", "predictive", "comparative", "correlational", "descriptive"]

# 契约字段的角色猜测关键词（名称 + 描述，中英文）
ROLE_KEYWORDS = OrderedDict([
    ("findings", ["finding", "issue", "problem", "defect", "report", "review", "问题", "缺陷", "清单", "报告", "审查"]),
    ("evidence", ["evidence", "basis", "quote", "excerpt", "location", "locator", "source", "依据", "证据", "摘录", "原文", "位置", "定位", "来源"]),
    ("status", ["status", "state", "结果状态", "状态", "通过情况"]),
    ("uncertainty", ["uncertain", "pending", "limit", "boundary", "needs_review", "todo", "不确定", "待复核", "限制", "边界", "未检查", "存疑"]),
    ("coverage", ["coverage", "checklist", "checks", "facet", "dimension", "覆盖", "检查项", "检查", "维度"]),
    ("revisions", ["revision", "suggestion", "recommendation", "action", "fix", "修改建议", "建议", "修订", "修改"]),
    ("claims", ["claim", "argument", "主张", "论点", "论点清单"]),
    ("summary", ["summary", "overview", "abstract", "conclusion", "概述", "总结", "摘要", "总览"]),
    ("full", []),
])
PENDING_MARK = "__PENDING__"

SECTION_GROUPS = OrderedDict([
    ("abstract", [r"\babstract\b", r"摘要", r" Highlights$"]),
    ("introduction", [r"\bintroduction\b", r"\bbackground\b", r"引言", r"绪论", r"前言", r"背景"]),
    ("methods", [r"\bmethods?\b", r"\bmaterials? and methods\b", r"\bexperimental(\s+section)?\b", r"\bmethodology\b", r"\bprocedure", r"\bdata collection\b", r"方法", r"实验", r"材料与方法", r"研究设计"]),
    ("results", [r"\bresults?\b", r"\bfindings\b", r"结果", r"发现"]),
    ("discussion", [r"\bdiscussion\b", r"\binterpretation\b", r"讨论", r"分析"]),
    ("conclusion", [r"\bconclusions?\b", r"\bsummary\b", r"\blimitations?\b", r"结论", r"总结", r"不足"]),
    ("acknowledgments", [r"\backnowledg", r"\bfunding\b", r"致谢", r"基金"]),
    ("references", [r"\breferences?\b", r"\bbibliography\b", r"\bworks cited\b", r"参考文献"]),
    ("supplementary", [r"\bsupplementary\b", r"\bappendix\b", r"\bappendices\b", r"\bsupporting information\b", r"附录", r"补充材料"]),
])
CORE_GROUPS = ["abstract", "introduction", "methods", "results", "discussion", "conclusion"]
HEADING_RE = re.compile(r"^(?:(\d+(?:\.\d+)*)\.?|[IVXLC]+\.|[A-Z]\.|第[一二三四五六七八九十\d]+[章节])\s+\S")
CAPTION_RE = re.compile(r"^(table|tab\.|fig(?:ure)?\.?|scheme|eq(?:uation)?\.?|表|图|式)\s*(S?\d+[A-Za-z]?)", re.I)
CITE_BRACKET_RE = re.compile(r"\[(\d{1,4}(?:\s*[,;–\-]\s*\d{1,4})*)\]")
CITE_AUTHOR_RE = re.compile(r"\(([A-Z][^()]{2,60}?(?:et al\.?|and|&|等)?,?\s*(?:19|20)\d{2}[a-z]?(?:;\s*[^()]{2,60}?(?:19|20)\d{2}[a-z]?)*)\)")
NUM_RE = re.compile(r"(?<![A-Za-z])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s*(?:%|％|±\s*\d+(?:\.\d+)?)?")
PLACEHOLDER_RE = re.compile(r"(待补充|待分析|待完善|TODO|TBD|placeholder|请填|待填写|lorem ipsum|\.\.\.\s*$)", re.I)
PLACEHOLDER_WORDS = {"n/a", "na", "none", "null", "占位", "待定", "暂无", "略", "-", "—"}


def is_placeholder(text) -> bool:
    """整段就是占位词，或含明确占位标记。"""
    if not isinstance(text, str):
        return False
    t = text.strip()
    return t.lower() in PLACEHOLDER_WORDS or bool(PLACEHOLDER_RE.search(t))
SECRET_RE = re.compile(r"(api[_-]?key|secret|password|token)\s*[:=]\s*\S{8,}", re.I)


# ---------------------------------------------------------------- 通用工具
def now_iso() -> str:
    return _dt.datetime.now(_dt.timezone.utc).replace(microsecond=0).isoformat()


def ensure_dir(p: str) -> str:
    os.makedirs(p, exist_ok=True)
    return p


def read_text(path: str) -> str:
    for enc in ("utf-8", "utf-8-sig", "utf-16", "gb18030", "latin-1"):
        try:
            with open(path, "r", encoding=enc) as fh:
                return fh.read()
        except (UnicodeDecodeError, UnicodeError):
            continue
    with open(path, "rb") as fh:
        return fh.read().decode("utf-8", errors="replace")


def write_text(path: str, text: str) -> None:
    ensure_dir(os.path.dirname(os.path.abspath(path)) or ".")
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.replace(tmp, path)


def write_json(path: str, obj) -> None:
    write_text(path, json.dumps(obj, ensure_ascii=False, indent=2))


def read_json(path: str, default=None):
    if not os.path.isfile(path):
        return default
    return json.loads(read_text(path))


def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def norm(s: str) -> str:
    """逐字比对用的归一化：小写、统一引号/破折号、去连字符换行、去全部空白。"""
    s = s.replace("\u00ad", "").replace("\ufb01", "fi").replace("\ufb02", "fl")
    s = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", s)
    table = {"“": '"', "”": '"', "‘": "'", "’": "'", "–": "-", "—": "-", "−": "-", "～": "~", "，": ",", "。": ".", "；": ";", "：": ":", "（": "(", "）": ")", "　": " "}
    for a, b in table.items():
        s = s.replace(a, b)
    return re.sub(r"\s+", "", s).lower()


def json_loads_lenient(raw: str):
    raw = raw.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```[a-zA-Z]*\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except Exception:
        pass
    try:
        return ast.literal_eval(raw)  # 允许单引号 / Python 风格布尔值
    except Exception:
        return None


def load_records(path: str):
    """读取 JSONL；若整个文件是 JSON 数组也接受。返回 (records, errors)。"""
    if not os.path.isfile(path):
        return [], []
    text = read_text(path)
    if not text.strip():
        return [], []
    errors = []
    stripped = text.strip()
    if stripped[0] == "[":
        obj = json_loads_lenient(stripped)
        if isinstance(obj, list):
            return [r for r in obj if isinstance(r, dict)], []
        return [], [{"file": os.path.basename(path), "error": "file_is_array_but_unparseable"}]
    records = []
    for i, line in enumerate(stripped.splitlines(), 1):
        line = line.strip()
        if not line or line.startswith("//"):
            continue
        obj = json_loads_lenient(line)
        if isinstance(obj, dict):
            records.append(obj)
        else:
            errors.append({"file": os.path.basename(path), "line": i, "error": "unparseable_json", "preview": line[:80]})
    return records, errors


_load_records_cache = {}


def load_records_glob(work: str, name: str):
    """读取 <name>.jsonl 以及 <name>_*.jsonl / <name>.*.jsonl（模型可分块、分轮次写独立文件，无需追加）。
    按 mtime 缓存：同一进程内重复读取不重复解析。"""
    key = (os.path.abspath(work), name)
    files = sorted(glob.glob(os.path.join(work, name + "*.jsonl")))
    sig = tuple((f, os.path.getmtime(f)) for f in files if os.path.isfile(f))
    if _load_records_cache.get(key, (None,))[0] == sig:
        return _load_records_cache[key][1]
    records, errors = [], []
    for f in files:
        base = os.path.basename(f)
        if not (base == name + ".jsonl" or base.startswith(name + "_") or base.startswith(name + ".")):
            continue
        r, e = load_records(f)
        for x in e:
            x["file"] = base
        records += r
        errors += e
    _load_records_cache[key] = (sig, (records, errors))
    return records, errors


def trail(work: str, stage: str, detail=None) -> None:
    ensure_dir(work)
    with open(os.path.join(work, "audit_trail.jsonl"), "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps({"time": now_iso(), "tool": TOOL_NAME, "version": VERSION, "stage": stage, "detail": detail or {}}, ensure_ascii=False) + "\n")


def load_manuscript(work: str):
    path = os.path.join(work, "manuscript.jsonl")
    recs, _ = load_records(path)
    return recs


# ---------------------------------------------------------------- 契约解析
def _dig(obj, names):
    if not isinstance(obj, dict):
        return None
    for n in names:
        if n in obj and obj[n] not in (None, "", [], {}):
            return obj[n]
    return None


def _as_field_list(contract) -> list:
    """把任意形状的 output_contract 归一为 [{name, desc, required, type}]。"""
    fields = []
    if contract is None:
        return fields
    if isinstance(contract, str):
        try:
            contract = json.loads(contract)
        except Exception:
            return [{"name": contract.strip(), "desc": "", "required": None, "type": None}]
    if isinstance(contract, dict):
        inner = _dig(contract, ["fields", "properties", "required", "keys", "outputs", "items", "schema", "result"])
        if isinstance(inner, (dict, list)):
            # 形如 {"fields": {...}} / {"required": [...]}：展开内层字段
            inner_fields = _as_field_list(inner)
            if inner_fields:
                return inner_fields
        for k, v in contract.items():
            if isinstance(v, dict):
                fields.append({"name": k, "desc": " ".join(str(x) for x in v.values() if isinstance(x, str) and x not in ("string", "object", "array", "number", "boolean", "integer")) or "",
                               "required": v.get("required") if "required" in v else (v.get("type") if isinstance(v.get("type"), str) else None),
                               "type": v.get("type") if isinstance(v.get("type"), str) else None, "raw": v})
            else:
                fields.append({"name": k, "desc": str(v), "required": None, "type": None, "raw": v})
        return fields
    if isinstance(contract, list):
        for item in contract:
            if isinstance(item, str):
                fields.append({"name": item, "desc": "", "required": None, "type": None})
            elif isinstance(item, dict):
                name = _dig(item, ["name", "key", "id", "field", "output"]) or _dig(item, ["path"])
                if name:
                    desc = " ".join(str(item.get(k)) for k in ("description", "desc", "requirement", "criteria", "spec", "note", "说明", "要求") if item.get(k))
                    fields.append({"name": name, "desc": desc, "required": item.get("required"), "type": item.get("type") if isinstance(item.get("type"), str) else None, "raw": item})
        return fields
    return fields


def guess_role(name: str, desc: str) -> str:
    """先按字段名匹配（名称权重最高），再按描述匹配；顺序即优先级。"""
    for hay in (name or "", desc or ""):
        hay = hay.lower()
        for role, kws in ROLE_KEYWORDS.items():
            for kw in kws:
                if kw.lower() in hay:
                    return role
    return "full"


def resolve_case_id(case) -> str:
    v = _dig(case, ["case_id", "caseId", "caseID", "id", "case", "instance_id", "taskId", "task_id"])
    if isinstance(v, (str, int)):
        return str(v)
    return "unknown_case_id"


def _facets_from_case(case):
    cands = _dig(case, ["review_facets", "facets", "checks", "check_items", "checklist", "review_items", "requirements", "review_dimensions", "dimensions", "audit_dimensions", "focus", "scope", "criteria", "items", "review_scope", "evidence_scope", "aspects", "angles"])
    out = []
    if isinstance(cands, list):
        for i, f in enumerate(cands, 1):
            if isinstance(f, str) and f.strip():
                out.append({"text": f.strip(), "source": "case.json"})
            elif isinstance(f, dict):
                txt = _dig(f, ["text", "facet", "name", "title", "description", "desc", "question", "requirement", "label", "内容", "要求"])
                if txt:
                    out.append({"text": str(txt).strip(), "source": "case.json", "meta": {k: v for k, v in f.items() if k not in ("text", "facet", "name", "title", "description", "desc", "question", "requirement", "label")}})
    elif isinstance(cands, str) and cands.strip():
        out.append({"text": cands.strip(), "source": "case.json"})
    elif isinstance(cands, dict):
        for k, v in cands.items():
            out.append({"text": f"{k}: {v}" if v else str(k), "source": "case.json"})
    return out


FACET_HEADING_RE = re.compile(r"(审查|检查|核查|review|check|facet|criterion|criteria|关注|要点|维度|aspect|dimension|范围|scope|要求|requirement)", re.I)


def _facets_from_task(task_md: str, fallback_all: bool = False):
    """优先取“审查/检查/维度”类标题下的列表项；fallback_all=True 时（case.json 未给出要点）取全部列表项。"""
    out, all_items = [], []
    if not task_md.strip():
        return out
    in_block = False
    for line in task_md.splitlines():
        s = line.strip()
        if s.startswith("#"):
            in_block = bool(FACET_HEADING_RE.search(s))
            continue
        m = re.match(r"^(?:[-*•]|\d+[.)]|（\d+）|\(\d+\))\s+(.*)$", s)
        if not m:
            continue
        item = {"text": m.group(1).strip(), "source": "task.md"}
        all_items.append(item)
        if in_block:
            out.append(item)
    return out if (out or not fallback_all) else all_items


MATERIAL_KEYS = ["materials", "files", "documents", "inputs", "input_files", "paper", "pdf", "papers", "sources", "artifacts", "attachments", "files_to_review", "manuscript", "input"]
TEXT_EXT = (".txt", ".md", ".markdown", ".rst", ".html", ".htm", ".xml", ".json", ".csv", ".tex", ".docx", ".pdf")
SKIP_NAMES = {"case.json", "task.md", "resources.yaml", "task.json", "instruction.md"}


def _material_paths(case, input_dir: str):
    found = []

    def add(p, role=None):
        if not p:
            return
        if not os.path.isfile(p) and not os.path.isabs(p):
            p = os.path.join(input_dir, p)
        p = os.path.normpath(p)
        if os.path.isfile(p) and p.lower().endswith(TEXT_EXT) and os.path.basename(p).lower() not in SKIP_NAMES:
            if not any(f["path"] == p for f in found):
                found.append({"path": p, "role": role, "declared_in": "case.json"})

    if isinstance(case, dict):
        for k in MATERIAL_KEYS:
            if k in case:
                v = case[k]
                items = v if isinstance(v, list) else [v]
                for it in items:
                    if isinstance(it, str):
                        add(it)
                    elif isinstance(it, dict):
                        add(_dig(it, ["path", "file", "filename", "name", "uri", "url", "location"]), _dig(it, ["role", "kind", "type", "purpose"]) or k)
    for root, dirs, files in os.walk(input_dir):
        depth = root[len(input_dir):].count(os.sep)
        if depth >= 4:
            dirs[:] = []
        for fn in sorted(files):
            if fn.lower() in SKIP_NAMES:
                continue
            if fn.lower().endswith(TEXT_EXT):
                add(os.path.join(root, fn), "scanned")
    return found


def cmd_bootstrap(ns) -> int:
    input_dir, work, out = ns.input, ns.work, ns.output
    ensure_dir(work)
    ensure_dir(out)
    case = read_json(os.path.join(input_dir, "case.json"), default=None)
    case_path = os.path.join(input_dir, "case.json")
    case_read_error = None
    if case is None:
        if os.path.isfile(case_path):
            try:
                case = json_loads_lenient(read_text(case_path))
                if not isinstance(case, dict):
                    case_read_error, case = "case.json is not a JSON object", None
            except Exception as e:  # pragma: no cover
                case_read_error = f"case.json unreadable: {e}"
        else:
            case_read_error = "case.json not found in /input"
    task_md = read_text(os.path.join(input_dir, "task.md")) if os.path.isfile(os.path.join(input_dir, "task.md")) else ""
    task_missing = not task_md.strip()

    contract_raw = _dig(case or {}, ["output_contract", "outputContract", "output_contract_fields", "contract", "required_outputs", "outputs", "output_schema", "result_schema", "expected_outputs", "schema", "output"])
    fields = _as_field_list(contract_raw)
    contract_source = "case.json"
    if not fields:
        # 题面规定的三块输出作为兜底，并显式标注来源
        fields = [
            {"name": "review_report", "desc": "审查报告：逐条问题、位置、严重度和修改建议", "required": True, "type": None},
            {"name": "evidence_and_boundaries", "desc": "依据与边界：稿件原文、引用/数据/方法证据及待复核项", "required": True, "type": None},
            {"name": "result_status", "desc": "结果状态：通过、问题、待复核和未检查项", "required": True, "type": None},
        ]
        contract_source = "default_from_challenge_statement"
    for f in fields:
        f["role"] = guess_role(f["name"], f.get("desc", ""))
    facets_from_case = _facets_from_case(case)
    facets = facets_from_case + _facets_from_task(task_md, fallback_all=not facets_from_case)
    for i, f in enumerate(facets, 1):
        f["id"] = f"R{i}"
    materials = _material_paths(case, input_dir)
    resources = {}
    res_path = os.path.join(input_dir, "resources.yaml")
    for cand in (res_path, os.path.join("/app", "environment", "resources.yaml"), os.path.join(input_dir, "environment", "resources.yaml"), "environment/resources.yaml"):
        if os.path.isfile(cand):
            resources = {"path": cand, "content": read_text(cand)[:6000]}
            break

    mapping_override = read_json(os.path.join(work, "mapping.json"), default={})
    if isinstance(mapping_override, dict):
        for f in fields:
            r = mapping_override.get(f["name"])
            if r in ROLE_KEYWORDS:
                f["role"] = r

    contract = OrderedDict([
        ("tool", TOOL_NAME), ("version", VERSION), ("generated_at", now_iso()),
        ("case_id", resolve_case_id(case) if case else "unknown_case_id"),
        ("case_read_error", case_read_error), ("task_md_missing", task_missing),
        ("contract_source", contract_source), ("contract_fields", fields),
        ("facets", facets), ("materials", materials), ("resources", resources),
        ("task_md", task_md[:20000]),
        ("case_top_level_keys", sorted(case.keys()) if isinstance(case, dict) else []),
    ])
    write_json(os.path.join(work, "contract.json"), contract)

    # 诚实的 partial 骨架：每个契约字段都在，但明确标注尚未填充
    skeleton = build_skeleton(contract)
    write_json(os.path.join(out, "result.json"), skeleton)
    write_text(os.path.join(out, "report.md"), f"# 论证与章节一致性审查报告（尚未完成）\n\ncase_id: {contract['case_id']}\n\n状态：partial —— 已解析输入契约，审查尚未开始。\n")
    trail(work, "bootstrap", {"case_id": contract["case_id"], "contract_source": contract_source, "n_fields": len(fields), "n_facets": len(facets), "materials": [m["path"] for m in materials]})

    print("== BOOTSTRAP ==")
    print(f"case_id: {contract['case_id']}   contract_source: {contract_source}   case_read_error: {case_read_error}")
    print(f"contract fields ({len(fields)}):")
    for f in fields:
        print(f"  - {f['name']}  [role={f['role']}]  {f.get('desc', '')[:90]}")
    print(f"review facets ({len(facets)}):")
    for f in facets:
        print(f"  - {f['id']}: {f['text'][:120]}  ({f['source']})")
    print(f"materials ({len(materials)}):")
    for m in materials:
        print(f"  - {m['path']}  ({m['role']})")
    if resources:
        print(f"resources.yaml: {resources['path']}")
    if case_read_error:
        print(f"WARNING: {case_read_error} —— 使用题面默认契约，并在 uncertainty 中记录。")
    return 0


def build_skeleton(contract) -> "OrderedDict[str, Any]":
    skel = OrderedDict()
    skel["case_id"] = contract["case_id"]
    for f in contract["contract_fields"]:
        skel[f["name"]] = {"status": PENDING_MARK, "note": "审计尚未进行到此步", "role": f["role"]}
    skel["audit"] = {"status": {"overall": "partial", "by_severity": {}, "by_type": {}, "confirmed_issues": [], "needs_review": [], "unchecked": [f["id"] for f in contract["facets"]], "rejected_records": [], "input_health": []},
                     "note": "仅完成输入契约解析", "findings": [], "claims": [], "facet_checks": [],
                     "coverage": {"six_categories": {}, "required_six_status": {}, "four_dimensions": {}, "facets": {"total": len(contract["facets"]), "checked": 0, "unchecked": [f["id"] for f in contract["facets"]]}, "paragraphs": {"total": None, "chunks": None, "chunk_ledger": [], "unprocessed": []}, "sections_detected": {}},
                     "uncertainty": [{"item": "审计尚未开始", "reason": "bootstrap only", "effect": "尚未抽取或审查任何段落", "scope": "全稿"}]}
    skel["run"] = {"tool": TOOL_NAME, "version": VERSION, "stage": "bootstrap", "model_calls_estimate": 0}
    return skel


# ---------------------------------------------------------------- 文本抽取
def _pdf_text_pymupdf(path: str):
    try:
        import pymupdf  # type: ignore
    except Exception:
        try:
            import fitz as pymupdf  # type: ignore
        except Exception:
            return None
    pages = []
    doc = pymupdf.open(path)
    for pno in range(len(doc)):
        page = doc[pno]
        blocks = []
        try:
            d = page.get_text("dict")
            for b in d.get("blocks", []):
                if b.get("type") != 0:
                    continue
                sizes = [round(sp.get("size", 0), 1) for ln in b.get("lines", []) for sp in ln.get("spans", []) if sp.get("text", "").strip()]
                text = "\n".join("".join(sp.get("text", "") for sp in ln.get("spans", [])) for ln in b.get("lines", []))
                if text.strip():
                    blocks.append({"text": text, "size": max(sizes) if sizes else 0.0})
        except Exception:
            t = page.get_text("text")
            blocks = [{"text": t, "size": 0.0}]
        pages.append({"page": pno + 1, "blocks": blocks})
    doc.close()
    return pages


def _pdf_text_pypdf(path: str):
    try:
        import pypdf  # type: ignore
    except Exception:
        return None
    reader = pypdf.PdfReader(path)
    pages = []
    for i, page in enumerate(reader.pages):
        try:
            t = page.extract_text() or ""
        except Exception:
            t = ""
        pages.append({"page": i + 1, "blocks": [{"text": b, "size": 0.0} for b in re.split(r"\n\s*\n", t) if b.strip()]})
    return pages


def _pdf_text_pdftotext(path: str):
    try:
        r = subprocess.run(["pdftotext", "-layout", path, "-"], capture_output=True, timeout=120)
    except Exception:
        return None
    if r.returncode != 0 or not r.stdout.strip():
        return None
    text = r.stdout.decode("utf-8", errors="replace")
    pages = []
    for i, chunk in enumerate(text.split("\f"), 1):
        blocks = [{"text": b, "size": 0.0} for b in re.split(r"\n\s*\n", chunk) if b.strip()]
        pages.append({"page": i, "blocks": blocks})
    return pages


def _docx_paragraphs(path: str):
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8", errors="replace")
    paras = []
    for m in re.finditer(r"<w:p[ >].*?</w:p>", xml, flags=re.S):
        texts = re.findall(r"<w:t[^>]*>(.*?)</w:t>", m.group(0), flags=re.S)
        style = re.search(r'<w:pStyle w:val="([^"]+)"', m.group(0))
        t = "".join(texts).strip()
        if t:
            paras.append({"text": t, "size": 1.2 if style and "eading" in style.group(1) else 1.0, "style": style.group(1) if style else ""})
    return [{"page": 1, "blocks": paras}]


def _html_to_text(raw: str) -> str:
    raw = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", raw, flags=re.S | re.I)
    raw = re.sub(r"</(p|div|h\d|li|tr|br|section|article)>", "\n\n", raw, flags=re.I)
    raw = re.sub(r"<h(\d)[^>]*>", lambda m: "\n\n" + "#" * int(m.group(1)) + " ", raw, flags=re.I)
    raw = re.sub(r"<[^>]+>", "", raw)
    import html as _html
    return _html.unescape(raw)


STANDALONE_HEADING_RE = re.compile(r"^(?:#{1,6}\s+\S.*|\d+(?:\.\d+)*\.?\s+\S.{0,90}|[IVXLC]+\.\s+\S.{0,90}|(?:abstract|introduction|background|methods?|materials and methods|results?|discussion|conclusions?|acknowledg(?:e)?ments?|references?|supplementary(?: information)?|appendix|highlights)\s*:?$|(?:摘要|引言|绪论|前言|背景|方法|实验方法|材料与方法|研究设计|结果|讨论|结论|总结|致谢|参考文献|附录|补充材料)\s*[：:]?)$", re.I)


def _plain_pages(text: str, chunk_chars: int = 6000):
    """纯文本/Markdown：空行分段；标题行（Markdown #、编号标题、独立章节词）独立成块并标记为标题字号。"""
    pages, page, size = [], [], 0
    buf = []

    def flush(heading=False):
        nonlocal buf, size
        if buf:
            body = "\n".join(buf).strip()
            if body:
                page.append({"text": body, "size": 1.2 if heading else 1.0})
                size += len(body)
            buf = []

    for ln in text.splitlines():
        s = ln.strip()
        if not s:
            flush()
            continue
        if STANDALONE_HEADING_RE.match(s):
            flush()
            buf = [s]
            flush(heading=True)
            continue
        buf.append(ln)
    flush()
    if page:
        pages.append({"page": len(pages) + 1, "blocks": page})
    return pages


def _clean_block(text: str) -> str:
    text = text.replace("\u00ad", "")
    text = re.sub(r"(\w)-\s*\n\s*(\w)", r"\1\2", text)  # 断词连字符
    lines = [ln.strip() for ln in text.split("\n")]
    lines = [ln for ln in lines if ln]
    # 亚洲文字直接拼接，拉丁文字以空格拼接
    out = ""
    for ln in lines:
        if not out:
            out = ln
        elif re.search(r"[\u4e00-\u9fff，。；：、（）]$", out) or re.search(r"^[\u4e00-\u9fff，。；：、（）]", ln):
            out += ln
        else:
            out += " " + ln
    return re.sub(r"\s+", " ", out).strip()


def _is_heading(text: str, size: float, body_size: float) -> bool:
    if len(text) > 160:
        return False
    if size and body_size and size >= body_size * 1.15 and len(text) < 100:
        return True
    if re.match(r"^#{1,6}\s", text):
        return True
    if HEADING_RE.match(text) and not text.endswith((".", "。")):
        return True
    if text.isupper() and 3 <= len(text) <= 60 and re.search(r"[A-Z]{3}", text):
        return True
    if re.match(r"^(abstract|introduction|background|methods?|materials and methods|results?|discussion|conclusions?|acknowledg(e)?ments?|references?|supplementary|appendix)\b", text, re.I) and len(text) < 80:
        return True
    if re.match(r"^(摘要|引言|绪论|前言|背景|方法|实验方法|材料与方法|研究设计|结果与讨论|结果|讨论|结论|总结|致谢|参考文献|附录|补充材料)\s*[：:．.]?\s*\S{0,30}$", text) and not re.search(r"[。，；！？]", text):
        return True
    return False


def _section_group(heading: str) -> str:
    h = heading.lower()
    for grp, pats in SECTION_GROUPS.items():
        for p in pats:
            if re.search(p, h):
                return grp
    if re.match(r"^\d", h) and not re.search(r"\b(results?|discussion)\b", h):
        # 纯数字编号标题无法判断，沿用上一节
        pass
    return ""


def extract_text(path: str):
    """返回 (pages, engine)。pages = [{page, blocks:[{text,size}]}]"""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".pdf":
        for fn in (_pdf_text_pymupdf, _pdf_text_pypdf, _pdf_text_pdftotext):
            try:
                pages = fn(path)
            except Exception:
                pages = None
            if pages and any(b["text"].strip() for p in pages for b in p["blocks"]):
                return pages, fn.__name__.replace("_pdf_text_", "")
        return [], "none"
    if ext == ".docx":
        try:
            return _docx_paragraphs(path), "docx-xml"
        except Exception:
            return [], "none"
    raw = read_text(path)
    if ext in (".html", ".htm", ".xml"):
        raw = _html_to_text(raw)
    if ext == ".json":
        try:
            obj = json.loads(raw)
            if isinstance(obj, dict):
                obj = obj.get("text") or obj.get("content") or obj.get("body") or "\n\n".join(str(v) for v in obj.values() if isinstance(v, str))
            raw = str(obj)
        except Exception:
            pass
    return _plain_pages(raw), "text"


def cmd_extract(ns) -> int:
    input_dir, work, out = ns.input, ns.work, ns.output
    contract = read_json(os.path.join(work, "contract.json")) or {}
    materials = contract.get("materials") or []
    if getattr(ns, "text_file", None):
        pages, engine = _plain_pages(read_text(ns.text_file)), f"external-text:{os.path.basename(ns.text_file)}"
        materials = [{"path": ns.text_file, "role": "external_text"}]
    else:
        pages, engine = [], "none"
        for m in materials:
            pgs, eng = extract_text(m["path"])
            if pgs and sum(len(b["text"]) for p in pgs for b in p["blocks"]) > sum(len(b["text"]) for p in pages for b in p["blocks"]):
                pages, engine = pgs, eng
                ns.primary_material = m["path"]
    ensure_dir(work)
    primary = getattr(ns, "primary_material", None) or (materials[0]["path"] if materials else None)

    paras, struct = [], []
    sizes = [b["size"] for p in pages for b in p["blocks"] if b["size"]]
    body = sorted(sizes)[len(sizes) // 2] if sizes else 0.0
    section, group, n_pages = "", "", max([p["page"] for p in pages], default=0)
    buf, buf_page, buf_size = [], 0, 0.0

    def flush():
        nonlocal buf
        if not buf:
            return
        text = _clean_block("\n".join(buf))
        if text:
            paras.append({"page": buf_page, "section": section, "section_group": group, "text": text, "size": buf_size})
        buf = []

    for p in pages:
        for b in p["blocks"]:
            raw = b["text"].strip()
            if not raw:
                continue
            text = _clean_block(raw)
            if not text:
                continue
            if _is_heading(text, b.get("size", 0.0), body):
                flush()
                section = text
                group = _section_group(text) or group
                struct.append({"heading": text, "page": p["page"], "group": group})
                continue
            buf.append(raw)
            buf_page, buf_size = p["page"], b.get("size", 0.0)
        # 页末不强制切段（跨页段落），仅在遇到标题时切
    flush()
    for i, para in enumerate(paras, 1):
        para["id"] = f"P{i:04d}"
        para["kind"] = "caption" if CAPTION_RE.match(para["text"]) else ("reference" if para["section_group"] == "references" else "body")
        para["citations"] = sorted({c for c in CITE_BRACKET_RE.findall(para["text"])}) + [c[0] if isinstance(c, tuple) else c for c in CITE_AUTHOR_RE.findall(para["text"])]
        para["n_chars"] = len(para["text"])
    # 太长的段落（> 1800 字符）按句切分，保持锚点粒度
    split = []
    for para in paras:
        if para["n_chars"] <= 1800:
            split.append(para)
            continue
        sents = split_sentences(para["text"])
        cur = ""
        for s in sents:
            if cur and len(cur) + len(s) > 1400:
                split.append({**para, "text": cur, "n_chars": len(cur), "split_from": para["id"]})
                cur = ""
            cur += s
        if cur:
            split.append({**para, "text": cur, "n_chars": len(cur), "split_from": para["id"]})
    for i, para in enumerate(split, 1):
        para["id"] = f"P{i:04d}"
    paras = split

    with open(os.path.join(work, "manuscript.jsonl"), "w", encoding="utf-8", newline="\n") as fh:
        for para in paras:
            fh.write(json.dumps(para, ensure_ascii=False) + "\n")
    write_text(os.path.join(work, "manuscript.txt"), "\n\n".join(f"[{p['id']} | p.{p['page']} | {p['section'] or '无标题'}]\n{p['text']}" for p in paras))

    total_chars = sum(p["n_chars"] for p in paras)
    groups = defaultdict(lambda: {"paragraphs": 0, "chars": 0})
    for p in paras:
        groups[p["section_group"] or "unsectioned"]["paragraphs"] += 1
        groups[p["section_group"] or "unsectioned"]["chars"] += p["n_chars"]
    captions = [p["id"] for p in paras if p["kind"] == "caption"]
    refs = [p for p in paras if p["kind"] == "reference"]
    structure = {
        "primary_material": primary, "engine": engine, "n_pages": n_pages, "n_paragraphs": len(paras), "total_chars": total_chars,
        "chars_per_page": round(total_chars / n_pages, 1) if n_pages else 0,
        "headings": struct, "groups": dict(groups),
        "missing_core_groups": [g for g in CORE_GROUPS if g not in groups],
        "captions": captions, "n_references": len(refs),
        "unsectioned_share": round(groups["unsectioned"]["chars"] / total_chars, 3) if total_chars else 1.0,
        "health": [],
    }
    if n_pages and structure["chars_per_page"] < 150:
        structure["health"].append({"issue": "possible_scanned_or_no_text_layer", "detail": f"每页仅约 {structure['chars_per_page']} 字符，可能是扫描版或无文本层", "action": "按 resources.yaml 使用 ocr-tool 识别，输出保存为文本后用 extract --text-file 重新抽取；OCR 不可用则如实标记未检查"})
    if total_chars == 0:
        structure["health"].append({"issue": "no_text_extracted", "detail": "未能从材料中抽取到任何文本", "action": "如实标记 blocked，不补造内容"})
    if structure["unsectioned_share"] > 0.5:
        structure["health"].append({"issue": "headings_not_detected", "detail": f"{structure['unsectioned_share']:.0%} 的文本无法归入章节，定位将退化为页码+段落号", "action": "定位字段仍给 page+para，并在 uncertainty 中说明章节名不可靠"})
    if structure["missing_core_groups"]:
        structure["health"].append({"issue": "missing_sections", "detail": "未检测到章节: " + ", ".join(structure["missing_core_groups"]), "action": "相关检查项标 needs_review 并说明缺失，不凭空补齐"})
    write_json(os.path.join(work, "structure.json"), structure)

    # 数字候选报告（仅供模型核对，不是结论）
    numbers = {"by_group": defaultdict(list), "abstract_or_conclusion_only": []}
    for p in paras:
        vals = NUM_RE.findall(p["text"])
        if vals:
            for v in vals:
                numbers["by_group"][p["section_group"] or "unsectioned"].append({"value": v.replace(" ", ""), "para": p["id"]})
    core_vals = set()
    for g in ("results", "methods", "discussion", "caption"):
        for v in numbers["by_group"].get(g, []):
            core_vals.add(v["value"])
    cap_vals = {v["value"] for p in paras if p["kind"] == "caption" for v in NUM_RE.findall(p["text"])}
    for g in ("abstract", "conclusion"):
        for v in numbers["by_group"].get(g, []):
            if v["value"] not in core_vals and v["value"] not in cap_vals and not re.fullmatch(r"\d{4}", v["value"]):  # 排除年份
                numbers["abstract_or_conclusion_only"].append({**v, "note": "该数字未在结果/方法/讨论/图表标题中找到相同字符串，可能为口径不一致或仅在摘要出现，需人工核对"})
    write_json(os.path.join(work, "numbers_report.json"), numbers)

    # 分块（覆盖台账）
    chunk_dir = ensure_dir(os.path.join(work, "chunks"))
    for fn in os.listdir(chunk_dir):
        os.remove(os.path.join(chunk_dir, fn))
    chunk_size, max_chunks = 9000, 12
    order = [p for p in paras if p["kind"] != "reference"]
    total = sum(p["n_chars"] for p in order)
    if total > chunk_size * max_chunks:
        chunk_size = min(16000, -(-total // max_chunks))
    chunks, cur, cur_ids, csize = [], [], [], 0
    for p in order:
        line = f"[{p['id']} | p.{p['page']} | {p['section'] or '无标题'} | {p['section_group'] or '-'}]\n{p['text']}\n"
        if cur and csize + len(line) > chunk_size:
            chunks.append(cur)
            cur, cur_ids, csize = [], [], 0
        cur.append(line)
        cur_ids.append(p["id"])
        csize += len(line)
        p["chunk"] = f"c{len(chunks) + 1:02d}"
    if cur:
        chunks.append(cur)
    coverage_chunks = []
    for i, lines in enumerate(chunks, 1):
        cid = f"c{i:02d}"
        ids = [re.match(r"\[(P\d+)", ln).group(1) for ln in lines]
        write_text(os.path.join(work, "chunks", f"{cid}.md"), f"# Chunk {cid} / {len(chunks)}\n\n" + "\n".join(lines))
        coverage_chunks.append({"chunk": cid, "paragraphs": ids, "chars": sum(len(l) for l in lines)})
    write_json(os.path.join(work, "coverage.json"), {"chunks": coverage_chunks, "n_paragraphs": len(order), "n_chunks": len(chunks), "unprocessed": []})
    trail(work, "extract", {"engine": engine, "n_paragraphs": len(paras), "total_chars": total_chars, "n_chunks": len(chunks), "health": structure["health"]})
    print("== EXTRACT ==")
    print(f"primary_material: {primary}")
    print(f"engine: {engine}   pages: {n_pages}   paragraphs: {len(paras)}   chars: {total_chars}")
    print(f"sections: {json.dumps(structure['groups'], ensure_ascii=False)}")
    print(f"captions: {len(captions)}   references: {len(refs)}   chunks: {len(chunks)}")
    for h in structure["health"]:
        print(f"HEALTH-WARN {h['issue']}: {h['detail']} -> {h['action']}")
    return 0


def split_sentences(text: str) -> list:
    parts = re.split(r"(?<=[.!?。！？；;])\s+(?=[A-Z0-9(\"'“‘\[\u4e00-\u9fff])", text)
    return [p.strip() for p in parts if p.strip()]


# ---------------------------------------------------------------- 证据包
CLAIM_VERB_RE = re.compile(r"(?:\b(?:we|this study|this paper|this work|our)\b|本文|本研究|本工作|我们)[^.。]{0,80}?(?:\b(?:aim|aims|investigate|investigated|examine|propose|evaluate|assess|address|test|hypothesi[sz]e)\b|旨在|研究|探讨|分析|评估|考察|提出|假设|检验)", re.I)
AIM_RE = re.compile(r"\b(aim|aims|goal|objective|purpose|question|questions|hypothes[ei]s)\b|we (?:aim|seek|set out)|旨在|目的|研究问题|假设", re.I)
EVIDENCE_RE = re.compile(r"\b(show|shown|demonstrat|reveal|indicat|suggest|confirm|prove|significan|increase|decrease|improve|reduc|higher|lower|correlat|caus|because|therefore|thus|due to|lead to|result in)|表明|说明|证实|提示|揭示|显著|提高|降低|相关|导致|因此|由于|因果", re.I)
CAUSAL_RE = re.compile(r"\b(caus(?:e|es|ed|al|ality)|because|due to|lead(?:s)? to|result(?:s)? in|driv(?:e|es|en)|therefore|thus|hence|consequently|effect of|impact of|influence of)\b|导致|造成|引起|因而|因此|使得", re.I)
HEDGE_RE = re.compile(r"\b(may|might|could|possibly|potentially|suggest|appear|seem|likely|probabl|tend to)\b|或许|可能|似乎|倾向于|有待", re.I)


def _para_map(work):
    return {p["id"]: p for p in load_manuscript(work)}


def _ctx(pmap, pid, radius=0):
    p = pmap.get(pid)
    return p["text"] if p else ""


def _resolve_evidence_ref(ref: str, pmap, paras):
    """把 evidence_ref（如 'Table 2' / 'Fig. 3' / '[12]' / 'P0100' / 'T?'）解析为可读证据片段。"""
    if not isinstance(ref, str):
        return None
    r = ref.strip()
    if re.fullmatch(r"P\d+", r):
        return {"ref": r, "kind": "paragraph", "text": _ctx(pmap, r)[:800]}
    m = re.match(r"(?i)(table|tab\.?|fig(?:ure)?\.?|scheme|eq(?:uation)?\.?|表|图|式)\s*(S?\d+)", r)
    if m:
        label = m.group(2)
        for p in paras:
            if p["kind"] == "caption" and re.match(rf"(?i)(table|tab\.?|fig(?:ure)?\.?|scheme|eq(?:uation)?\.?|表|图|式)\s*{re.escape(label)}(?!\d)", p["text"]):
                return {"ref": r, "kind": "caption", "para": p["id"], "text": p["text"][:800]}
        return {"ref": r, "kind": "caption", "para": None, "text": "", "missing": True}
    m = re.match(r"\[(\d+)\]", r)
    if m:
        for p in paras:
            if p["kind"] == "reference" and re.match(rf"^\s*\[{m.group(1)}\]", p["text"]):
                return {"ref": r, "kind": "reference", "para": p["id"], "text": p["text"][:400]}
        return {"ref": r, "kind": "reference", "para": None, "text": "", "missing": True}
    return None


def cmd_packet(ns) -> int:
    work = ns.work
    pmap = _para_map(work)
    paras = list(pmap.values())
    claims, _ = load_records_glob(work, "claims")
    structure = read_json(os.path.join(work, "structure.json"), default={})
    numbers = read_json(os.path.join(work, "numbers_report.json"), default={})
    out = [f"# 证据包（供证据/推理链/跨章节核查）", f"材料: {structure.get('primary_material')}  段落数: {len(paras)}  章节: {json.dumps(structure.get('groups'), ensure_ascii=False)}", ""]
    out.append("## A. 主张清单 x 证据指针（逐条对齐）")
    for c in claims:
        out.append(f"\n### {c.get('id')} [{c.get('speaker')} | {c.get('strength')}] @{c.get('para')}  ({(pmap.get(c.get('para')) or {}).get('section', '?')})")
        out.append(f"- 原句: {c.get('quote')}")
        out.append(f"- 主张: {c.get('claim')}")
        if c.get("scope"):
            out.append(f"- 限定: {c.get('scope')}")
        refs = c.get("evidence_ref") or []
        if isinstance(refs, str):
            refs = [refs]
        if not refs or all(isinstance(r, str) and r.lower() in ("none", "n/a", "none_found_in_chunk", "") for r in refs):
            out.append("- 证据指针: 无（需在结果/方法/图表/文献中寻找支撑；找不到则判为 evidence_insufficient 候选）")
        for r in refs:
            if not isinstance(r, str):
                continue
            if r.lower() in ("none", "n/a", "none_found_in_chunk", ""):
                continue
            res = _resolve_evidence_ref(r, pmap, paras)
            if res is None:
                continue
            if res.get("missing"):
                out.append(f"- 证据 {r}: 未在稿件中找到对应图表/文献条目（如引用文献全文不在材料内，引用支持只能标 needs_review）")
            else:
                loc = f" {res['para']}" if res.get("para") else ""
                out.append(f"- 证据 {r}{loc}: {res['text']}")
        p = pmap.get(c.get("para")) or {}
        text = p.get("text", "")
        flags = []
        if CAUSAL_RE.search(c.get("claim", "") + " " + text) and (c.get("strength") == "correlational" or "correlat" in c.get("claim", "").lower()):
            flags.append("含因果措辞但主张被标为相关性 -> 核对研究设计是否支持因果")
        if not HEDGE_RE.search(text) and c.get("strength") in ("causal",):
            flags.append("因果表述且无任何限定词 -> 核对证据强度是否匹配")
        if flags:
            out.append("- 自动提示（需你核实，不是结论）: " + "；".join(flags))

    out.append("\n## B. 跨章节并排（章节衔接核查）")
    by = defaultdict(list)
    for p in paras:
        by[p["section_group"] or "unsectioned"].append(p)
    out.append("\n### B1 摘要（全部）")
    for p in by.get("abstract", [])[:6]:
        out.append(f"[{p['id']}] {p['text'][:700]}")
    out.append("\n### B2 引言中的目标/承诺/问题")
    for p in by.get("introduction", []):
        if AIM_RE.search(p["text"]) or CLAIM_VERB_RE.search(p["text"]) or "?" in p["text"] or "？" in p["text"]:
            sents = [s for s in split_sentences(p["text"]) if AIM_RE.search(s) or CLAIM_VERB_RE.search(s) or "?" in s or "？" in s]
            out.append(f"[{p['id']}] " + " ".join(sents)[:700])
    out.append("\n### B3 方法要点（设计/样本/测量/分析）")
    for p in by.get("methods", [])[:14]:
        out.append(f"[{p['id']}] {p['text'][:450]}")
    out.append("\n### B4 结果标题与图表标题")
    for h in structure.get("headings", []):
        if h.get("group") == "results":
            out.append(f"- 结果标题: {h['heading']} (p.{h['page']})")
    for p in paras:
        if p["kind"] == "caption":
            out.append(f"[{p['id']}] {p['text'][:300]}")
    out.append("\n### B5 讨论/结论中的结论性表述")
    for p in by.get("discussion", []) + by.get("conclusion", []):
        sents = [s for s in split_sentences(p["text"]) if EVIDENCE_RE.search(s)]
        if sents:
            out.append(f"[{p['id']}] " + " ".join(sents)[:700])
    out.append("\n### B6 数字一致性候选（自动提取，仅供核对；不是结论）")
    cands = numbers.get("abstract_or_conclusion_only", [])
    if cands:
        for c in cands[:40]:
            out.append(f"- 摘要/结论中的 {c['value']} (@{c['para']}) 未在结果/图表标题中出现相同字符串")
    else:
        out.append("- 未发现只在摘要/结论出现的数字")
    write_text(os.path.join(work, "evidence_packet.md"), "\n".join(out))
    trail(work, "packet", {"n_claims": len(claims), "number_candidates": len(cands)})
    print(f"== PACKET == claims={len(claims)} -> {os.path.join(work, 'evidence_packet.md')} ({len(out)} lines)")
    return 0


# ---------------------------------------------------------------- 校验
def _check_quote(quote, pid, pmap, paras):
    q = norm(quote or "")
    if len(q) < 6:
        return ["quote_too_short (<6 chars after normalization)"]
    if pid and pid in pmap:
        if q in norm(pmap[pid]["text"]):
            return []
        # 段落相邻拼接或跨段：允许在全文中找
        for p in paras:
            if q in norm(p["text"]):
                return [f"quote_not_in_stated_para: 原句实际位于 {p['id']}，请把 para 改为 {p['id']}"]
        best, best_r, best_s = None, 0.0, ""
        for p in paras:
            for s in split_sentences(p["text"]):
                r = difflib.SequenceMatcher(None, q, norm(s)).ratio()
                if r > best_r:
                    best, best_r, best_s = p, r, s
        if best_r >= 0.85:
            return [f"quote_not_verbatim (best match {best['id']} ratio={best_r:.2f}); use exact text: {best_s[:300]}"]
        return ["quote_not_found: 稿件中找不到该原句，不得凭记忆改写；请回到 manuscript.txt 复制原句或删除该条"]
    return ["para_id_missing_or_unknown: " + str(pid)]


def rubric_level(rationale) -> str:
    r = rationale or {}
    a = bool(r.get("affects_main_conclusion"))
    f = r.get("fixable")
    rep = bool(r.get("affects_reproducibility"))
    if a:
        return "high"
    if f is False or rep:
        return "medium"
    return "low"


def _enum(v, allowed, name):
    if v in allowed:
        return None
    return f"{name} '{v}' 不在允许值 {allowed} 内"


def cmd_validate(ns) -> int:
    work = ns.work
    pmap = _para_map(work)
    paras = list(pmap.values())
    contract = read_json(os.path.join(work, "contract.json"), default={}) or {}
    facet_ids = {f["id"] for f in contract.get("facets", [])}
    errors, warnings = [], []
    claims, e1 = load_records_glob(work, "claims")
    findings, e2 = load_records_glob(work, "findings")
    checks, e3 = load_records_glob(work, "checks")
    errors += e1 + e2 + e3

    def dup(ids, label):
        seen = set()
        for i in ids:
            if i in seen:
                errors.append({"record": label, "error": f"duplicate_id {i}"})
            seen.add(i)

    dup([c.get("id") for c in claims], "claims")
    dup([f.get("id") for f in findings], "findings")
    for c in claims:
        cid = c.get("id") or "(no id)"
        for k in ("id", "quote", "para", "speaker", "claim"):
            if not c.get(k):
                errors.append({"record": f"claim {cid}", "error": f"missing_field {k}"})
        for k, allowed in (("speaker", SPEAKERS), ("strength", STRENGTHS)):
            if c.get(k) and (m := _enum(c.get(k), allowed, k)):
                errors.append({"record": f"claim {cid}", "error": m})
        if c.get("strength") is None:
            warnings.append({"record": f"claim {cid}", "warning": "strength missing; default descriptive"})
        for m in _check_quote(c.get("quote"), c.get("para"), pmap, paras):
            errors.append({"record": f"claim {cid}", "error": m})
    if claims and not findings:
        warnings.append({"record": "workflow", "warning": "claims 已写但 findings.jsonl 为空：请继续证据/推理链/跨章节核查"})

    fids = set()
    for f in findings:
        fid = f.get("id") or "(no id)"
        fids.add(f.get("id"))
        for k in ("id", "category", "type", "severity", "title", "location", "basis", "revision"):
            if not f.get(k):
                errors.append({"record": f"finding {fid}", "error": f"missing_field {k}"})
        for k, allowed in (("category", list(CATEGORIES)), ("type", FINDING_TYPES), ("severity", SEVERITIES), ("status", ["confirmed", "needs_review"]), ("confidence", ["high", "medium", "low"])):
            if f.get(k) and (m := _enum(f.get(k), allowed, k)):
                errors.append({"record": f"finding {fid}", "error": m})
        if not f.get("status"):
            errors.append({"record": f"finding {fid}", "error": "missing_field status (confirmed|needs_review)"})
        loc = f.get("location") or {}
        if not isinstance(loc, dict) or not loc.get("quote") or not loc.get("para"):
            errors.append({"record": f"finding {fid}", "error": "location 必须含 para 与 quote（逐字原句）"})
        else:
            for m in _check_quote(loc.get("quote"), loc.get("para"), pmap, paras):
                errors.append({"record": f"finding {fid}", "error": "location." + m})
        rel = f.get("related_location")
        if rel and isinstance(rel, dict) and rel.get("quote"):
            for m in _check_quote(rel.get("quote"), rel.get("para"), pmap, paras):
                errors.append({"record": f"finding {fid}", "error": "related_location." + m})
        for k in ("basis", "revision", "title"):
            v = f.get(k)
            if isinstance(v, str) and is_placeholder(v):
                errors.append({"record": f"finding {fid}", "error": f"{k} 含占位或空泛表述 '{v[:40]}'"})
        if isinstance(f.get("revision"), str) and len(f["revision"]) < 12:
            errors.append({"record": f"finding {fid}", "error": "revision 过短：须给出可执行修改（改哪句、补什么证据、降到什么强度）"})
        if f.get("type") == "suggestion" and f.get("severity") == "high":
            warnings.append({"record": f"finding {fid}", "warning": "suggestion 不应为 high；请确认类型或严重度"})
        rat = f.get("severity_rationale")
        if not isinstance(rat, dict):
            errors.append({"record": f"finding {fid}", "error": "missing severity_rationale {affects_main_conclusion, fixable, affects_reproducibility}"})
        else:
            lv = rubric_level(rat)
            if f.get("severity") and lv != f["severity"]:
                errors.append({"record": f"finding {fid}", "error": f"severity '{f['severity']}' 与判据推导值 '{lv}' 不一致（判据：影响主结论->high；不可用现有材料修正或影响可复现性->medium；否则->low）。请修改三个布尔值或严重度，使二者一致"})
            if not rat.get("rationale_note"):
                warnings.append({"record": f"finding {fid}", "warning": "severity_rationale.rationale_note 建议写一句理由"})
    if findings:
        sev = [f.get("severity") for f in findings if f.get("severity") in SEVERITIES]
        if len(sev) >= 4 and len(set(sev)) == 1:
            warnings.append({"record": "findings", "warning": f"全部 {len(sev)} 条问题严重度均为 {sev[0]}：请按判据重新区分，避免严重度失真"})
        # 同段同类型去重提示
        keys = defaultdict(list)
        for f in findings:
            keys[(json.dumps(f.get("location", {}).get("para")), f.get("type"), f.get("category"))].append(f.get("id"))
        for k, v in keys.items():
            if len(v) > 1:
                warnings.append({"record": "findings", "warning": f"可能重复: {v} 位于同一段落且类型相同，请合并或说明差异"})

    for ch in checks:
        fid = ch.get("facet") or "(no facet)"
        if ch.get("facet") not in facet_ids and ch.get("facet") not in CATEGORIES:
            errors.append({"record": f"check {fid}", "error": f"facet 必须是 facets 的 id {sorted(facet_ids)} 或六类检查项键 {list(CATEGORIES)}"})
        if (m := _enum(ch.get("verdict"), VERDICTS, "verdict")):
            errors.append({"record": f"check {fid}", "error": m})
        if not (ch.get("note") or "").strip():
            errors.append({"record": f"check {fid}", "error": "note 不能为空：pass 也要写出依据（核查了哪些段落/图表）"})
        for x in ch.get("finding_ids") or []:
            if x not in fids:
                errors.append({"record": f"check {fid}", "error": f"finding_ids 含未知 id {x}"})
    covered = {ch.get("facet") for ch in checks}
    for f in contract.get("facets", []):
        if f["id"] not in covered:
            warnings.append({"record": "checks", "warning": f"facet {f['id']} 尚无检查记录: {f['text'][:60]}"})
    for c in CATEGORIES:
        if c not in covered:
            warnings.append({"record": "checks", "warning": f"六类检查项 {c} ({CATEGORIES[c]}) 尚无判定记录：请写一条 facet={c} 的记录（pass 也要写依据），确实无法核查则 verdict=needs_review 或 unchecked"})

    result = {"time": now_iso(), "stage": ns.stage, "counts": {"claims": len(claims), "findings": len(findings), "checks": len(checks)}, "errors": errors, "warnings": warnings, "ok": not errors}
    write_json(os.path.join(work, "validation.json"), result)
    trail(work, f"validate:{ns.stage}", {"errors": len(errors), "warnings": len(warnings), **result["counts"]})
    print(f"== VALIDATE ({ns.stage}) == claims={len(claims)} findings={len(findings)} checks={len(checks)} errors={len(errors)} warnings={len(warnings)}")
    for e in errors[:60]:
        print("ERROR", json.dumps(e, ensure_ascii=False))
    for w in warnings[:20]:
        print("WARN ", json.dumps(w, ensure_ascii=False))
    if not errors:
        print("OK: 记录全部通过校验")
    return 0 if not errors else 2


# ---------------------------------------------------------------- 组装
def _fill_by_role(role, audit, findings, contract):
    cats = audit["coverage"]["six_categories"]
    if role == "findings":
        return {"n_findings": len(findings), "by_severity": audit["status"]["by_severity"], "findings": findings, "severity_rubric": audit["severity_rubric"]}
    if role == "evidence":
        return {"evidence_index": audit["evidence_index"], "claims_ledger": audit["claims"], "evidence_basis": "每条问题的 location/related_location 为稿件逐字原句（已由脚本校验），basis 引用结果/方法/图表/文献条目", "boundaries": audit["uncertainty"]}
    if role == "status":
        return audit["status"]
    if role == "uncertainty":
        return {"uncertainty": audit["uncertainty"], "needs_review": audit["status"]["needs_review"], "unchecked": audit["status"]["unchecked"]}
    if role == "coverage":
        return audit["coverage"]
    if role == "revisions":
        return [{"finding_id": f["id"], "severity": f["severity"], "action": f["revision"]} for f in findings]
    if role == "claims":
        return audit["claims"]
    if role == "summary":
        return audit["summary"]
    if role == "full":
        return audit
    return audit


def cmd_assemble(ns) -> int:
    work, out = ns.work, ns.output
    contract = read_json(os.path.join(work, "contract.json"), default={}) or {}
    pmap = _para_map(work)
    paras = list(pmap.values())
    structure = read_json(os.path.join(work, "structure.json"), default={}) or {}
    cov = read_json(os.path.join(work, "coverage.json"), default={}) or {}
    validation = read_json(os.path.join(work, "validation.json"), default={}) or {}
    claims, _ = load_records_glob(work, "claims")
    findings, _ = load_records_glob(work, "findings")
    checks, _ = load_records_glob(work, "checks")
    mapping_override = read_json(os.path.join(work, "mapping.json"), default={})
    if isinstance(mapping_override, dict):
        for f in contract.get("contract_fields", []):
            if mapping_override.get(f["name"]) in ROLE_KEYWORDS:
                f["role"] = mapping_override[f["name"]]

    # 只收编通过校验的记录（校验器复用，但不写 validation.json）
    valid_findings, rejected = [], []
    seen = set()
    for f in findings:
        if f.get("id") in seen:
            continue
        seen.add(f.get("id"))
        ok = True
        loc = f.get("location") or {}
        if _check_quote(loc.get("quote"), loc.get("para"), pmap, paras):
            ok = False
        if f.get("severity") and rubric_level(f.get("severity_rationale")) != f["severity"]:
            ok = False
        if ok:
            valid_findings.append(f)
        else:
            rejected.append({"id": f.get("id"), "reason": "未通过逐字/严重度校验，见 validate 输出"})
    order = {"high": 0, "medium": 1, "low": 2}
    valid_findings.sort(key=lambda f: (order.get(f.get("severity"), 3), f.get("category", ""), str(f.get("id"))))
    for f in valid_findings:
        p = pmap.get((f.get("location") or {}).get("para")) or {}
        f["location"]["page"] = p.get("page")
        f["location"]["section"] = p.get("section")
        if f.get("related_location") and isinstance(f["related_location"], dict):
            rp = pmap.get(f["related_location"].get("para")) or {}
            f["related_location"]["page"] = rp.get("page")
            f["related_location"]["section"] = rp.get("section")

    six = OrderedDict()
    cat_checks = {}
    for ch in checks:
        if ch.get("facet") in CATEGORIES:
            cat_checks.setdefault(ch["facet"], []).append(ch.get("verdict"))
    for c, label in CATEGORIES.items():
        fs = [f["id"] for f in valid_findings if f.get("category") == c]
        vs = cat_checks.get(c, [])
        if fs:
            status = "finding"
        elif vs and all(v == "pass" for v in vs):
            status = "pass"
        elif "unchecked" in vs or not vs:
            status = "unchecked" if "unchecked" in vs else "not_checked"
        elif "needs_review" in vs:
            status = "needs_review"
        else:
            status = "pass"
        six[c] = {"label": label, "n_findings": len(fs), "finding_ids": fs, "status": status, "check_verdicts": vs}
    facet_checks = checks
    covered = {c.get("facet") for c in checks}
    unchecked_facets = [f["id"] for f in contract.get("facets", []) if f["id"] not in covered]
    unchecked_facets += [c.get("facet") for c in checks if c.get("verdict") == "unchecked"]
    by_sev = {s: sum(1 for f in valid_findings if f.get("severity") == s) for s in SEVERITIES}
    needs_review = [f["id"] for f in valid_findings if f.get("status") == "needs_review"]
    type_counts = {t: sum(1 for f in valid_findings if f.get("type") == t) for t in FINDING_TYPES}
    overall = "issues_found" if valid_findings else "no_issue_found"
    if structure.get("health") or unchecked_facets or not claims:
        overall = "partial" if not valid_findings else overall
    if not paras:
        overall = "blocked"
    audit = OrderedDict()
    audit["case_id"] = contract.get("case_id")
    audit["input_identity"] = {"case_id": contract.get("case_id"), "materials": [{"path": m["path"], "sha256": sha256_file(m["path"]) if os.path.isfile(m["path"]) else None} for m in contract.get("materials", [])],
                               "primary_material": structure.get("primary_material"), "engine": structure.get("engine"), "n_paragraphs": len(paras), "n_chunks": cov.get("n_chunks")}
    audit["summary"] = {"overall": overall, "n_claims": len(claims), "n_findings": len(valid_findings), "by_severity": by_sev, "by_type": type_counts,
                        "one_line": (f"抽取 {len(claims)} 条主张，确认 {len(valid_findings) - len(needs_review)} 条问题、{len(needs_review)} 条待复核；最严重: " + (valid_findings[0]["title"] if valid_findings else "无")) }
    audit["claims"] = claims
    audit["findings"] = valid_findings
    audit["facet_checks"] = facet_checks
    audit["coverage"] = OrderedDict([
        ("six_categories", six),
        ("required_six_status", {c: six[c]["status"] for c in SIX_REQUIRED}),
        ("four_dimensions", {"claims_extracted": len(claims), "claims_with_evidence_pointer": sum(1 for c in claims if c.get("evidence_ref")), "evidence_or_reasoning_findings": sum(1 for f in valid_findings if f.get("category") in ("evidence_support", "argument_chain", "citation_support")), "cross_section_findings": sum(1 for f in valid_findings if f.get("category") == "cross_section")}),
        ("facets", {"total": len(contract.get("facets", [])), "checked": len(covered), "unchecked": sorted(set(unchecked_facets))}),
        ("paragraphs", {"total": cov.get("n_paragraphs"), "chunks": cov.get("n_chunks"), "chunk_ledger": cov.get("chunks", []), "unprocessed": cov.get("unprocessed", [])}),
        ("sections_detected", structure.get("groups")),
    ])
    audit["status"] = OrderedDict([
        ("overall", overall), ("by_severity", by_sev), ("by_type", type_counts),
        ("confirmed_issues", [f["id"] for f in valid_findings if f.get("status") == "confirmed"]),
        ("needs_review", needs_review), ("unchecked", sorted(set(unchecked_facets))), ("rejected_records", rejected),
        ("input_health", structure.get("health", [])),
    ])
    audit["uncertainty"] = _collect_uncertainty(contract, structure, cov, valid_findings, claims, unchecked_facets)
    audit["evidence_index"] = [{"finding_id": f["id"], "quote": f["location"]["quote"], "para": f["location"]["para"], "page": f["location"].get("page"), "section": f["location"].get("section"),
                                "related": f.get("related_location")} for f in valid_findings]
    audit["severity_rubric"] = {"rule": "影响主结论 -> high；不可用现有材料修正或影响可复现性 -> medium；其余 -> low（详见 references/severity_rubric.md）",
                                "per_finding": {f["id"]: f.get("severity_rationale") for f in valid_findings}}
    audit["run"] = {"tool": TOOL_NAME, "version": VERSION, "assembled_at": now_iso(), "stage": "assembled", "model_calls_estimate": None,
                    "validation": {"errors_at_last_validate": len(validation.get("errors", [])), "warnings_at_last_validate": len(validation.get("warnings", []))}}
    trail(work, "assemble", {"n_findings": len(valid_findings), "n_claims": len(claims), "overall": overall})

    result = OrderedDict()
    result["case_id"] = audit["case_id"]
    for f in contract.get("contract_fields", []):
        result[f["name"]] = _fill_by_role(f["role"], audit, valid_findings, contract)
    result["audit"] = audit
    write_json(os.path.join(out, "result.json"), result)
    hist = read_json(os.path.join(work, "assemble_history.json"), default=[])
    hist.append({"time": now_iso(), "n_findings": len(valid_findings), "n_claims": len(claims), "overall": overall})
    write_json(os.path.join(work, "assemble_history.json"), hist)
    audit["change_log"] = hist
    result["audit"] = audit
    write_json(os.path.join(out, "result.json"), result)
    write_text(os.path.join(out, "report.md"), render_report(result))
    print(f"== ASSEMBLE == case_id={audit['case_id']} claims={len(claims)} findings={len(valid_findings)} (rejected {len(rejected)}) overall={overall} unchecked_facets={sorted(set(unchecked_facets))}")
    return 0


def _collect_uncertainty(contract, structure, cov, findings, claims, unchecked):
    unc = []
    for h in structure.get("health", []):
        unc.append({"item": h["issue"], "reason": h["detail"], "effect": h["action"], "scope": "全稿" if h["issue"] != "missing_sections" else ", ".join(structure.get("missing_core_groups", []))})
    if contract.get("case_read_error"):
        unc.append({"item": "case_json_unreadable", "reason": contract["case_read_error"], "effect": "使用题面默认契约字段", "scope": "输出契约"})
    if contract.get("contract_source") == "default_from_challenge_statement":
        unc.append({"item": "contract_defaulted", "reason": "case.json 未声明 output_contract", "effect": "按题面三块输出（审查报告/依据与边界/结果状态）填充", "scope": "输出契约"})
    if not claims:
        unc.append({"item": "no_claims_extracted", "reason": "主张清单为空", "effect": "证据/推理链核查无锚点，相关结论不可靠", "scope": "全稿"})
    for u in cov.get("unprocessed", []):
        unc.append({"item": "unprocessed_paragraphs", "reason": f"以下段落因篇幅/预算未进入任何 chunk: {u}", "effect": "这些段落未被审查，不得声称全文覆盖", "scope": u})
    if not any(p for p in findings if p.get("status") == "needs_review"):
        pass
    for f in findings:
        if f.get("status") == "needs_review":
            unc.append({"item": f"needs_review:{f['id']}", "reason": f.get("review_reason") or "证据不足以确认，标记待复核", "effect": f.get("revision", "")[:200], "scope": f["location"]["para"]})
    for fid in unchecked:
        fac = next((x for x in contract.get("facets", []) if x["id"] == fid), None)
        unc.append({"item": f"unchecked_facet:{fid}", "reason": fac["text"] if fac else "该检查维度未被检查", "effect": "未检查项不补结论", "scope": "检查覆盖"})
    return unc


def render_report(result) -> str:
    a = result.get("audit", {})
    st, fs, claims = a.get("status", {}), a.get("findings", []), a.get("claims", [])
    L = [f"# 论证与章节一致性审查报告", "", f"- case_id: {a.get('case_id')}", f"- 总体状态: {st.get('overall')}",
         f"- 主张: {len(claims)} 条；问题: {len(fs)} 条（高 {st.get('by_severity', {}).get('high', 0)} / 中 {st.get('by_severity', {}).get('medium', 0)} / 低 {st.get('by_severity', {}).get('low', 0)}）；待复核: {len(st.get('needs_review', []))}；未检查项: {len(st.get('unchecked', []))}",
         f"- 材料与引擎: {a.get('input_identity', {}).get('primary_material')} ({a.get('input_identity', {}).get('engine')})", ""]
    L += ["## 一、问题清单（按严重度排序）", ""]
    for f in fs:
        loc = f.get("location", {})
        rel = f.get("related_location")
        L += [f"### {f['id']} [{f.get('severity')}/{f.get('category')}/{f.get('type')}/{f.get('status')}] {f.get('title')}",
              f"- 位置: {loc.get('section') or '无章节'} p.{loc.get('page')} {loc.get('para')}",
              f"- 原句: “{loc.get('quote')}”"]
        if rel and isinstance(rel, dict):
            L += [f"- 关联位置: {rel.get('section') or '无章节'} p.{rel.get('page')} {rel.get('para')}  “{rel.get('quote')}”"]
        L += [f"- 依据: {f.get('basis')}", f"- 对主结论的影响: {f.get('impact')}",
              f"- 严重度理由: {json.dumps(f.get('severity_rationale'), ensure_ascii=False)}", f"- 修改建议: {f.get('revision')}", ""]
    L += ["## 二、检查覆盖", "", "| 类别 | 问题数 | 状态 |", "|---|---|---|"]
    for c, v in a.get("coverage", {}).get("six_categories", {}).items():
        L.append(f"| {v.get('label')} ({c}) | {v.get('n_findings')} | {v.get('status')} |")
    L += ["", "| 检查维度 | 判定 | 关联问题 | 说明 |", "|---|---|---|---|"]
    for c in a.get("facet_checks", []):
        L.append(f"| {c.get('facet')} | {c.get('verdict')} | {', '.join(c.get('finding_ids') or []) or '-'} | {(c.get('note') or '').replace('|', '/')} |")
    L += ["", "## 三、依据与边界", "", "### 待复核 / 不确定 / 未检查", ""]
    for u in a.get("uncertainty", []):
        L.append(f"- [{u.get('item')}] 范围: {u.get('scope')}；原因: {u.get('reason')}；处置: {u.get('effect')}")
    L += ["", "### 主张清单（已区分作者主张 / 引用他人 / 假设情形 / 对照与假设条件）", ""]
    for c in claims:
        L.append(f"- {c.get('id')} [{c.get('speaker')}/{c.get('strength')}] @{c.get('para')}: {c.get('claim')}  ← {', '.join(c.get('evidence_ref') or []) or '无证据指针'}")
    L += ["", "## 四、运行记录", "", f"- 工具: {a.get('run', {}).get('tool')} v{a.get('run', {}).get('version')}；组装时间: {a.get('run', {}).get('assembled_at')}",
          f"- 分块数: {a.get('coverage', {}).get('paragraphs', {}).get('chunks')}；未处理段落: {a.get('coverage', {}).get('paragraphs', {}).get('unprocessed') or '无'}",
          f"- 被拒绝的记录: {[r['id'] for r in st.get('rejected_records', [])] or '无'}", f"- 变更记录: {json.dumps(a.get('change_log'), ensure_ascii=False)}"]
    return "\n".join(L) + "\n"


# ---------------------------------------------------------------- 终检
def cmd_verify(ns) -> int:
    work, out = ns.work, ns.output
    contract = read_json(os.path.join(work, "contract.json"), default={}) or {}
    rp = os.path.join(out, "result.json")
    if not os.path.isfile(rp):
        print("FAIL: result.json 不存在"); return 2
    with open(rp, "rb") as fh:
        raw_before = fh.read()
    result = json.loads(raw_before.decode("utf-8"))
    pmap = _para_map(work)
    paras = list(pmap.values())
    errors, warnings = [], []

    def walk_pending(o, path="$"):
        if isinstance(o, dict):
            for k, v in o.items():
                walk_pending(v, f"{path}.{k}")
        elif isinstance(o, list):
            for i, v in enumerate(o):
                walk_pending(v, f"{path}[{i}]")
        elif isinstance(o, str) and PENDING_MARK in o:
            errors.append(f"占位符未替换: {path}")

    walk_pending(result)
    if result.get("case_id") != contract.get("case_id"):
        errors.append(f"case_id 不匹配: result={result.get('case_id')} contract={contract.get('case_id')}")
    for f in contract.get("contract_fields", []):
        v = result.get(f["name"])
        if v is None:
            errors.append(f"契约字段缺失: {f['name']}")
        elif v in ({}, [], "") or (isinstance(v, dict) and v.get("status") == PENDING_MARK):
            errors.append(f"契约字段为空或仍为占位: {f['name']}")
        elif isinstance(v, (dict, list)):
            s = json.dumps(v, ensure_ascii=False)
            if PENDING_MARK in s:
                errors.append(f"契约字段仍含占位符: {f['name']}")
    audit = result.get("audit", {})
    findings = audit.get("findings", [])
    for f in findings:
        loc = f.get("location") or {}
        for m in _check_quote(loc.get("quote"), loc.get("para"), pmap, paras):
            errors.append(f"{f.get('id')}: location.{m}")
        for k in ("category", "type", "severity", "basis", "revision"):
            if not f.get(k):
                errors.append(f"{f.get('id')}: 缺少 {k}")
        if rubric_level(f.get("severity_rationale")) != f.get("severity"):
            errors.append(f"{f.get('id')}: 严重度与判据不一致")
    required = audit.get("coverage", {}).get("required_six_status", {})
    for c in SIX_REQUIRED:
        if required.get(c) not in ("finding", "pass", "needs_review"):
            warnings.append(f"六类检查项 {c} 未被明确判定（{required.get(c)}）：请补一条 facet={c} 的判定记录")
    if findings and audit.get("status", {}).get("overall") == "no_issue_found":
        errors.append("存在已确认问题但 overall=no_issue_found")
    if not findings and audit.get("status", {}).get("overall") == "issues_found":
        errors.append("无问题却标记 issues_found")
    if findings and all(f.get("severity") == "medium" for f in findings) and len(findings) >= 4:
        warnings.append("全部问题均为 medium，严重度可能失真")
    unchecked = audit.get("status", {}).get("unchecked", [])
    if unchecked:
        warnings.append(f"存在未检查的检查维度: {unchecked}")
    cov = audit.get("coverage", {}).get("paragraphs", {})
    if cov.get("unprocessed"):
        warnings.append(f"有 {len(cov['unprocessed'])} 段未处理，确认 report 已说明")
    report_ok = os.path.isfile(os.path.join(out, "report.md"))
    if not report_ok:
        errors.append("report.md 缺失")
    for sec in _secret_scan(out):
        errors.append(f"输出含疑似凭证: {sec}")
    with open(rp, "rb") as fh:
        raw_after = fh.read()
    if raw_before != raw_after:
        errors.append("verify 期间 result.json 被修改（verify 必须只读）")
    check = {"time": now_iso(), "passed": not errors, "errors": errors, "warnings": warnings, "n_findings": len(findings), "n_contract_fields": len(contract.get("contract_fields", []))}
    write_json(os.path.join(out, "output-check.json"), check)
    trail(work, "verify", {"passed": not errors, "n_errors": len(errors)})
    print(f"== VERIFY == {'PASS' if not errors else 'FAIL'} errors={len(errors)} warnings={len(warnings)}")
    for e in errors:
        print("ERROR", e)
    for w in warnings:
        print("WARN ", w)
    return 0 if not errors else 2


def _secret_scan(out: str):
    hits = []
    for fn in os.listdir(out):
        p = os.path.join(out, fn)
        if os.path.isfile(p) and fn != "output-check.json":
            try:
                txt = read_text(p)
            except Exception:
                continue
            if SECRET_RE.search(txt):
                hits.append(fn)
    return hits


def cmd_log(ns) -> int:
    trail(ns.work, ns.stage, {"note": ns.note})
    return 0


# ---------------------------------------------------------------- 入口
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="论证与章节一致性审查 - 确定性工具层")
    ap.add_argument("--version", action="version", version=f"{TOOL_NAME} {VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, fn in (("bootstrap", cmd_bootstrap), ("extract", cmd_extract), ("packet", cmd_packet), ("validate", cmd_validate), ("assemble", cmd_assemble), ("verify", cmd_verify), ("log", cmd_log)):
        sp = sub.add_parser(name)
        sp.add_argument("--input", default="/input")
        sp.add_argument("--work", default="/app/work")
        sp.add_argument("--output", default="/app/output")
        if name == "extract":
            sp.add_argument("--text-file", default=None, help="外部文本（如 OCR 输出）替代 PDF 文本层")
            sp.add_argument("--primary", default=None, help="指定主材料路径")
        if name == "validate":
            sp.add_argument("--stage", default="records", help="claims|findings|checks|final")
        if name == "log":
            sp.add_argument("--stage", required=True)
            sp.add_argument("--note", default="")
        sp.set_defaults(func=fn)
    ns = ap.parse_args(argv)
    try:
        return ns.func(ns)
    except Exception as e:  # 顶层兜底：不让异常吞掉已落盘的诚实部分结果
        print(f"ERROR: {type(e).__name__}: {e}", file=sys.stderr)
        try:
            trail(ns.work, "error", {"cmd": ns.cmd, "error": f"{type(e).__name__}: {e}"})
        except Exception:
            pass
        return 3


if __name__ == "__main__":
    sys.exit(main())
