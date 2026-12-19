#!/usr/bin/env python3
"""deck_audit.py — 18 deterministic gates wired to the challenge's 16 scoring
points and 6 breakthrough directions.

The audit is mechanical: it reports measured values and pass/fail, never an
invented benchmark score and never a scientific-quality certification.
"""
from __future__ import annotations

import json
from pathlib import Path

from deck_common import (ARTIFACT_FIELDS, BREAKTHROUGH, ECHO_MARKERS, FIGREF_RE,
                         GATES, MIN_FONT_PT, SCORING_POINTS, STATUS_ENUM,
                         UNIT_RE, as_list, find_first, is_empty, jaccard, norm,
                         numeric_grounding, numbers_in, quote_snap, role_of,
                         ROLE_SEQUENCE, to_int, words)

GATE_RULE = {g[0]: g[1] for g in GATES}
GATE_POINTS = {g[0]: g[2].split(",") for g in GATES}
POINT_BY_GATE = {}
for pid, dim, pts, gates, desc in SCORING_POINTS:
    for g in gates.split(","):
        POINT_BY_GATE.setdefault(g.strip(), []).append(pid)
BREAK_BY_GATE = {}
for bid, name, gates, impl in BREAKTHROUGH:
    for g in gates.split(","):
        BREAK_BY_GATE.setdefault(g.strip(), []).append(bid)


def _slides(spec):
    return [s for s in as_list(spec.get("slides")) if isinstance(s, dict)]


def _slide_text(s):
    return " ".join([norm(s.get("title", ""))] + [norm(b) for b in as_list(s.get("bullets"))])


def _point_text(s):
    return " ".join(norm(b) for b in as_list(s.get("bullets")))


def _evidence_rows(spec, index):
    rows = []
    for i, s in enumerate(_slides(spec), 1):
        srcs = as_list(s.get("sources")) or as_list(s.get("source_anchors"))
        if not srcs and s.get("locator"):
            srcs = [{"locator": s.get("locator"), "quote": s.get("quote", "")}]
        for j, src in enumerate(srcs, 1):
            if not isinstance(src, dict):
                src = {"quote": norm(src)}
            quote = norm(src.get("quote") or src.get("evidence") or s.get("claim") or "")
            snap = quote_snap(index, quote) if quote else {"level": "L0_missing", "matched": False,
                                                          "locator": "", "snapped": ""}
            locator = norm(src.get("locator") or src.get("location") or snap["locator"])
            rows.append({"slide_no": i, "claim": norm(s.get("title", "")),
                         "narrative_role": norm(s.get("narrative_role", "")),
                         "source_rel": norm(src.get("source_rel") or src.get("source_id") or ""),
                         "locator": locator, "quote": quote[:240], "snap_level": snap["level"],
                         "quote_matched": snap["matched"], "figure_id": norm(src.get("figure_id") or ""),
                         "unit": norm(src.get("unit") or ""), "condition": norm(src.get("condition") or ""),
                         "evidence_strength": norm(src.get("evidence_strength") or "direct"),
                         "evidence_index": j})
    return rows


def numeric_report(spec, index):
    texts = [_slide_text(s) for s in _slides(spec)]
    rep = numeric_grounding(index, texts)
    rep["slide_count"] = len(texts)
    rep["numbers_seen"] = sum(len(numbers_in(t)) for t in texts)
    return rep


def notes_report(spec):
    out = {"slides": 0, "with_notes": 0, "max_jaccard": 0.0, "over_threshold": [],
           "with_transition": 0, "with_emphasis": 0, "with_backup_evidence": 0,
           "threshold": 0.72}
    for i, s in enumerate(_slides(spec), 1):
        notes = norm(s.get("speaker_notes", ""))
        jac = jaccard(_point_text(s), notes)
        out["slides"] += 1
        out["max_jaccard"] = max(out["max_jaccard"], round(jac, 4))
        if notes:
            out["with_notes"] += 1
            low = notes.lower()
            if any(m in low for m in ["过渡", "接下来", "下面", "transition", "next", "承上", "转入"]):
                out["with_transition"] += 1
            if any(m in low for m in ["强调", "注意", "重点", "emphas", "关键", "值得"]):
                out["with_emphasis"] += 1
            if any(m in low for m in ["如果", "追问", "补充", "if asked", "备用", "q&a", "回答"]):
                out["with_backup_evidence"] += 1
        if jac > out["threshold"]:
            out["over_threshold"].append({"slide_no": i, "jaccard": round(jac, 4)})
    return out


def figure_report(spec, index):
    """Figure/table numbering vs real assets and vs in-text references."""
    assets = {f["source_rel"] for f in index.get("images", [])}
    real = {Path(a).stem.lower(): a for a in assets}
    refs, missing_assets, unmatched = [], [], []
    for i, s in enumerate(_slides(spec), 1):
        for m in FIGREF_RE.finditer(_slide_text(s)):
            refs.append({"slide_no": i, "kind": norm(m.group(1)), "number": norm(m.group(2))})
        for im in as_list(s.get("images")):
            rp = norm(im.get("source_rel") or im.get("path") or "") if isinstance(im, dict) else norm(im)
            if rp and rp not in assets:
                missing_assets.append({"slide_no": i, "source_rel": rp})
    corpus = " ".join(u["text"] for u in index.get("units", []))
    corpus_refs = set((norm(m.group(1)).lower(), norm(m.group(2))) for m in FIGREF_RE.finditer(corpus))
    for r in refs:
        if (r["kind"].lower(), r["number"]) not in corpus_refs:
            unmatched.append(r)
    return {"slide_references": len(refs), "corpus_references": len(corpus_refs),
            "missing_assets": missing_assets, "unmatched_references": unmatched[:40],
            "real_image_assets": len(assets), "asset_names": sorted(real)[:60],
            "figure_kinds": {i: norm(s.get("figure_kind") or "") for i, s in enumerate(_slides(spec), 1)
                             if s.get("figure_kind")}}


def template_report(spec, inv, case):
    tpl = next((t for t in inv.get("templates", []) if t["source_rel"] == inv.get("chosen")), None)
    req = find_first(case, ["template", "template_rel", "pptx_template", "slide_template", "master"], None)
    declared = norm(req) if isinstance(req, str) else ""
    declared_mode = norm(spec.get("mode", ""))
    layouts = [t["index"] for t in (tpl or {}).get("layouts", [])]
    used = [to_int(s.get("layout_index"), 0) or 0 for s in _slides(spec)]
    bad_layout = [u for u in used if layouts and u not in layouts]
    return {"template_required": bool(declared or tpl), "template_rel": (tpl or {}).get("source_rel", declared),
            "template_kind": (tpl or {}).get("kind"), "mode": declared_mode,
            "master_present": bool(tpl), "layout_indices_available": layouts[:40],
            "layout_indices_used": used, "invalid_layout_indices": bad_layout,
            "title_font_pt": (tpl or {}).get("title_font_pt"),
            "body_font_pt": (tpl or {}).get("body_font_pt"),
            "theme_colors": ((tpl or {}).get("theme") or {}).get("colors", {}),
            "theme_fonts": ((tpl or {}).get("theme") or {}).get("fonts", {}),
            "footer_placeholders": (tpl or {}).get("footer_or_number_placeholders", False),
            "embedded_fonts": (tpl or {}).get("embedded_fonts", [])}


def density_report(spec, case):
    limit = to_int(find_first(case, ["max_bullets", "bullet_limit", "bullets_per_slide"]), 5) or 5
    words_limit = to_int(find_first(case, ["max_words_per_slide", "word_limit"]), 80) or 80
    rows = []
    for i, s in enumerate(_slides(spec), 1):
        bl = [norm(b) for b in as_list(s.get("bullets"))]
        rows.append({"slide_no": i, "bullets": len(bl), "words": words(_slide_text(s)),
                     "title_chars": len(norm(s.get("title", ""))),
                     "long_bullet_chars": max([len(b) for b in bl] or [0]),
                     "images": len(as_list(s.get("images"))),
                     "table_rows": len(as_list(s.get("table_rows")))})
    return {"limit_bullets": limit, "limit_words": words_limit, "rows": rows,
            "over_density": [r for r in rows if r["bullets"] > limit or r["words"] > words_limit],
            "long_titles": [r for r in rows if r["title_chars"] > 100],
            "multi_image_slides": [r["slide_no"] for r in rows if r["images"] > 1],
            "large_tables": [r["slide_no"] for r in rows if r["table_rows"] > 8]}


def contract_report(case, result):
    contract = as_list(find_first(case, ["output_contract", "output_fields", "required_fields"], ARTIFACT_FIELDS))
    if contract and isinstance(contract[0], dict):
        contract = [c.get("name") or c.get("field") for c in contract if isinstance(c, dict)]
    contract = [str(c) for c in contract if c]
    missing = [k for k in contract if k not in (result or {})]
    bad_shape = []
    for k in ("content_map", "compliance_checks"):
        if k in (result or {}) and not isinstance(result[k], list):
            bad_shape.append(k)
    return {"contract": contract, "missing": missing, "bad_shape": bad_shape,
            "status": (result or {}).get("status"), "status_valid": (result or {}).get("status") in STATUS_ENUM,
            "case_id": (result or {}).get("case_id")}


def audit(case, spec, index, inv, pptx_meta, render, result, run_meta=None):
    """Return the full audit object. `measured` is always a value, not prose."""
    slides = _slides(spec)
    rows = _evidence_rows(spec, index)
    nums = numeric_report(spec, index)
    notes = notes_report(spec)
    figs = figure_report(spec, index)
    tmpl = template_report(spec, inv, case)
    dens = density_report(spec, case)
    con = contract_report(case, result)
    run_meta = run_meta or {}

    case_id = norm(find_first(case, ["case_id", "id"], ""))
    target = to_int(find_first(case, ["slide_count", "slide_count_target", "max_slides", "max_slide_count",
                                     "slide_limit", "page_limit"]), None)
    duration = to_int(find_first(case, ["time_budget_minutes", "target_duration_min", "duration_min",
                                        "talk_minutes", "minutes"]), None)
    roles = [role_of(s.get("narrative_role")) or role_of(s.get("role")) for s in slides]
    role_hits = [r for r in ROLE_SEQUENCE if r in roles]
    role_order = [ROLE_SEQUENCE.index(r) for r in [x for x in roles if x in ROLE_SEQUENCE]]
    ordered = role_order == sorted(role_order)
    titles = [norm(s.get("title", "")) for s in slides]
    unique_titles = len(set(t for t in titles if t)) == len([t for t in titles if t])
    action_titles = sum(1 for t in titles if len(t) >= 8 and not t.lower().startswith(
        ("introduction", "method", "results", "conclusion", "outline", "目录", "方法", "结果", "结论")))
    per_slide_dur = [float(s.get("duration_min") or 0) for s in slides]
    dur_sum = round(sum(per_slide_dur), 2)
    anchored = sum(1 for i, s in enumerate(slides, 1)
                   if any(r["slide_no"] == i and (r["locator"] or r["quote_matched"]) for r in rows))
    quote_hits = sum(1 for r in rows if r["quote_matched"])
    grounded_pages = sum(1 for s in slides if norm(s.get("claim")) or s.get("sources") or s.get("source_anchors"))
    exceptions = as_list((result or {}).get("exceptions"))
    uncertainties = (result or {}).get("uncertainties") or (result or {}).get("limitations") or []
    declared_fonts = [f for v in tmpl["theme_fonts"].values() for f in v.values() if f]

    measured = {
        "G01": {"contract_fields": len(con["contract"]), "missing_fields": con["missing"],
                "bad_shape": con["bad_shape"]},
        "G02": {"case_id_in_result": con["case_id"], "case_id_in_case": case_id,
                "verbatim": con["case_id"] == case_id and bool(case_id)},
        "G03": {"roles_found": role_hits, "roles_needed": ROLE_SEQUENCE,
                "ordered": ordered, "slides": len(slides)},
        "G04": {"slides_with_evidence_anchor": anchored, "slides_total": len(slides),
                "claims_stated": grounded_pages, "quote_levels": sorted(set(r["snap_level"] for r in rows))},
        "G05": {"slide_count": len(slides), "slide_limit": target,
                "duration_budget_min": duration, "duration_sum_min": dur_sum,
                "duration_ratio": round(dur_sum / duration, 3) if duration else None},
        "G06": {"unique_action_titles": action_titles, "unique_titles": unique_titles,
                "slides": len(slides)},
        "G07": {"over_density": dens["over_density"], "limit_bullets": dens["limit_bullets"],
                "limit_words": dens["limit_words"]},
        "G08": {"numbers_checked": nums["checked"], "numbers_missing": nums["missing"][:40],
                "coverage": nums["coverage"]},
        "G09": {"units_on_slides": sum(len(UNIT_RE.findall(_slide_text(s))) for s in slides),
                "rows_with_unit": sum(1 for r in rows if r["unit"]),
                "rows_with_condition": sum(1 for r in rows if r["condition"]),
                "rows_with_strength": sum(1 for r in rows if r["evidence_strength"])},
        "G10": {"slide_references": figs["slide_references"], "corpus_references": figs["corpus_references"],
                "unmatched_references": len(figs["unmatched_references"]),
                "missing_assets": len(figs["missing_assets"]), "real_assets": figs["real_image_assets"]},
        "G11": {"figure_kinds_declared": sum(1 for v in figs["figure_kinds"].values() if v),
                "slides_with_images": sum(1 for s in slides if s.get("images")),
                "schematic_as_data_claims": sum(1 for s in slides
                                                if (norm(s.get("figure_kind")).lower() in ("schematic", "concept", "示意")
                                                    and norm(s.get("evidence_type")).lower() in ("data", "experimental", "实验数据")))},
        "G12": {"evidence_rows": len(rows), "quote_matched": quote_hits,
                "snap_levels": sorted(set(r["snap_level"] for r in rows)),
                "pages_with_locator": len(set(r["slide_no"] for r in rows if r["locator"]))},
        "G13": {"with_notes": notes["with_notes"], "slides": notes["slides"],
                "max_jaccard": notes["max_jaccard"], "over_threshold": notes["over_threshold"],
                "with_transition": notes["with_transition"], "with_emphasis": notes["with_emphasis"],
                "with_backup_evidence": notes["with_backup_evidence"]},
        "G14": {"template_required": tmpl["template_required"], "master_present": tmpl["master_present"],
                "mode": tmpl["mode"], "invalid_layout_indices": tmpl["invalid_layout_indices"],
                "title_font_pt": tmpl["title_font_pt"], "body_font_pt": tmpl["body_font_pt"],
                "footer_placeholders": tmpl["footer_placeholders"], "theme_colors": len(tmpl["theme_colors"]),
                "declared_fonts": declared_fonts},
        "G15": {"long_titles": dens["long_titles"], "multi_image_slides": dens["multi_image_slides"],
                "large_tables": dens["large_tables"], "max_bullet_chars": max(
                    [r["long_bullet_chars"] for r in dens["rows"]] or [0])},
        "G16": {"pptx_editable": bool(pptx_meta.get("editable")), "pptx_engine": pptx_meta.get("engine"),
                "pptx_structure_problems": len(pptx_meta.get("validation", {}).get("problems", [])),
                "office_render": bool(render.get("office_render")), "pdf": bool(render.get("pdf")),
                "png_previews": len(render.get("png", [])), "render_engine": render.get("engine"),
                "font_risks": render.get("font_risks", []), "notes_slides": pptx_meta.get("notes")},
        "G17": {"exceptions": len(exceptions), "uncertainties": len(as_list(uncertainties)),
                "model_steps": run_meta.get("model_steps"), "wall_time_s": run_meta.get("wall_time_s"),
                "runtime_blocked": "runtime_blocked" in " ".join(render.get("notes", [])),
                "known_failure_modes_declared": len(run_meta.get("failure_modes", []))},
        "G18": {"repro_manifest": bool(run_meta.get("repro_manifest")), "documentation_files": run_meta.get("docs", 0),
                "reusable_assets": run_meta.get("assets", 0), "ablation_probes": run_meta.get("probes", 0),
                "change_log": len(run_meta.get("change_log", [])), "qa_items": len(as_list(spec.get("qa_prep"))),
                "boundary_violations": boundary_guard(result, spec)},
        "G19": {"seed_units_selected": (run_meta.get("seed") or {}).get("units_selected", 0),
                "seed_status": (run_meta.get("seed") or {}).get("status"),
                "pages_with_verbatim_quote": len(set(r["slide_no"] for r in rows if r["quote_matched"])),
                "slides": len(slides), "numeric_coverage": nums["coverage"],
                "model_authoring_steps_required": run_meta.get("model_steps", 3)},
        "G20": {"directions_described": (run_meta.get("innovation") or {}).get("directions", 0),
                "features_measured": (run_meta.get("innovation") or {}).get("features", 0),
                "direction_evidence_file": (run_meta.get("innovation") or {}).get("direction_evidence", ""),
                "method_notes": (run_meta.get("innovation") or {}).get("method_notes", "")},
        "G21": {"ablation_status": (run_meta.get("innovation") or {}).get("ablation_status", ""),
                "ablation_file": (run_meta.get("innovation") or {}).get("method_ablation", ""),
                "same_input_fields": len((run_meta.get("innovation") or {}).get("same_input", {})),
                "boundary_violations": boundary_guard(result, spec)},
        "G22": {"qa_items": len(as_list(spec.get("qa_prep"))),
                "bound_to_slide": sum(1 for q in as_list(spec.get("qa_prep"))
                                      if isinstance(q, dict) and q.get("ref_slide_no")),
                "bound_to_locator": sum(1 for q in as_list(spec.get("qa_prep"))
                                        if isinstance(q, dict) and norm(q.get("locator", "")))},
        "G23": {"master_present": tmpl["master_present"], "layouts_available": len(tmpl["layout_indices_available"]),
                "layouts_used": len(tmpl["layout_indices_used"]), "theme_colors": len(tmpl["theme_colors"]),
                "declared_fonts": len(declared_fonts), "footer_placeholders": tmpl["footer_placeholders"],
                "font_risks_recorded": isinstance(render.get("font_risks", []), list),
                "font_risks": len(as_list(render.get("font_risks")))},
        "G24": {"mirror_path": (run_meta.get("mirror") or {}).get("path", ""),
                "mirror_matches": (run_meta.get("mirror") or {}).get("matches", False),
                "output_sha256_recorded": len(run_meta.get("output_sha256") or {}),
                "repro_manifest": bool(run_meta.get("repro_manifest"))},
    }

    checks = {
        "G01": not con["missing"] and not con["bad_shape"] and con["status_valid"],
        "G02": bool(measured["G02"]["verbatim"]),
        "G03": len(role_hits) >= 4 and ordered,
        "G04": len(slides) > 0 and anchored >= max(1, int(len(slides) * 0.8)),
        "G05": (target is None or len(slides) <= target) and (duration is None or not per_slide_dur or abs(dur_sum / duration - 1) <= 0.25),
        "G06": unique_titles and action_titles >= max(1, int(len(slides) * 0.8)),
        "G07": not dens["over_density"],
        "G08": nums["coverage"] >= 0.99,
        "G09": measured["G09"]["rows_with_strength"] >= max(1, len(rows)) or not rows,
        "G10": not figs["missing_assets"] and not figs["unmatched_references"],
        "G11": not measured["G11"]["schematic_as_data_claims"],
        "G12": len(rows) >= len(slides) and quote_hits >= len(rows) and rows,
        "G13": notes["with_notes"] == notes["slides"] and not notes["over_threshold"]
               and notes["with_transition"] > 0 and notes["with_emphasis"] > 0,
        "G14": (not tmpl["template_required"] or tmpl["master_present"])
               and not tmpl["invalid_layout_indices"]
               and (tmpl["title_font_pt"] is None or tmpl["title_font_pt"] >= MIN_FONT_PT),
        "G15": not dens["long_titles"] and measured["G15"]["max_bullet_chars"] <= 400,
        "G16": bool(pptx_meta.get("editable")) and not pptx_meta.get("validation", {}).get("problems")
               and len(render.get("png", [])) > 0,
        "G17": len(as_list(uncertainties)) > 0 or len(exceptions) > 0,
        "G18": bool(run_meta.get("repro_manifest")) and run_meta.get("docs", 0) >= 5
               and run_meta.get("assets", 0) >= 3 and not boundary_guard(result, spec),
        "G19": (run_meta.get("seed") or {}).get("units_selected", 0) > 0
               and bool(rows) and sum(1 for r in rows if r["quote_matched"]) >= len(slides)
               and nums["coverage"] >= 0.99,
        "G20": (run_meta.get("innovation") or {}).get("directions", 0) >= 6
               and (run_meta.get("innovation") or {}).get("features", 0) >= 24
               and bool((run_meta.get("innovation") or {}).get("direction_evidence")),
        "G21": (run_meta.get("innovation") or {}).get("ablation_status") ==
               "internal_deterministic_control_not_platform_baseline"
               and bool((run_meta.get("innovation") or {}).get("method_ablation"))
               and not boundary_guard(result, spec),
        "G22": len(as_list(spec.get("qa_prep"))) >= 3
               and measured["G22"]["bound_to_slide"] >= 3
               and measured["G22"]["bound_to_locator"] >= 3,
        "G23": not tmpl["invalid_layout_indices"] and isinstance(render.get("font_risks", []), list)
               and (tmpl["master_present"] or not tmpl["template_required"]),
        "G24": bool((run_meta.get("mirror") or {}).get("matches"))
               and (run_meta.get("output_sha256") or {}) != {}
               and bool(run_meta.get("repro_manifest")),
    }

    gates = []
    for gid, rule, _pts in GATES:
        gates.append({"id": gid, "rule": rule, "measured": measured[gid],
                      "pass": bool(checks.get(gid)), "score_points": POINT_BY_GATE.get(gid, []),
                      "breakthrough": BREAK_BY_GATE.get(gid, [])})
    passed = sum(1 for g in gates if g["pass"])
    return {
        "note": "Mechanical gates only; no score is invented and no scientific quality is certified.",
        "gates": gates,
        "summary": {"passed": passed, "total": len(gates),
                    "pass_rate": round(passed / len(gates), 4),
                    "scoring_points_covered": len(SCORING_POINTS),
                    "breakthrough_directions_covered": len(BREAKTHROUGH)},
        "evidence_rows": rows, "numeric": nums, "notes": notes, "figures": figs,
        "template": tmpl, "density": dens, "contract": con,
        "case_constraints": {"case_id": case_id, "slide_limit": target, "duration_min": duration,
                             "audience": find_first(case, ["audience", "audience_type", "target_audience"], None)},
    }


BOUNDARY_VIOLATIONS = [
    "技术检查认证科学", "文件检查证明汇报质量", "机检证明科学结论正确",
    "technical checks certify scientific quality", "xml checks certify presentation quality",
]


def boundary_guard(result, spec=None):
    """Catch claims that technical file checks certify scientific/presentation quality."""
    blob = json.dumps(result or {}, ensure_ascii=False) + json.dumps(spec or {}, ensure_ascii=False)
    low = blob.lower()
    return [v for v in BOUNDARY_VIOLATIONS if v.lower() in low]


def gain_metrics(a, spec):
    """Absolute, file-derived indicators. The platform owns the baseline;
    this function never invents a comparative number."""
    g = a["gates"]
    by = {x["id"]: x for x in g}
    rows = a["evidence_rows"]
    return {
        "condition": "skill_loaded_only",
        "baseline_owner": "organizer_fixed_whiteboard (platform provides the paired baseline)",
        "fair_comparison_fields": ["case_id", "paper_input_sha256", "template_sha256", "software_version",
                                   "slide_count_limit", "audience", "time_budget_minutes"],
        "abs_contract_problems": len(a["contract"]["missing"]) + len(a["contract"]["bad_shape"]),
        "abs_locator_coverage": round(len(set(r["slide_no"] for r in rows if r["locator"])) /
                                      max(1, len(_slides(spec))), 4),
        "abs_evidence_exactness": round(sum(1 for r in rows if r["quote_matched"]) / max(1, len(rows)), 4),
        "abs_numeric_grounding": a["numeric"]["coverage"],
        "abs_notes_nonredundancy": round(1 - a["notes"]["max_jaccard"], 4),
        "abs_honesty_labelling": min(1.0, (len(as_list(spec.get("uncertainties"))) +
                                           len(as_list(spec.get("limitations")))) / 3.0),
        "abs_gate_pass_rate": a["summary"]["pass_rate"],
        "abs_model_steps_budget": 3,
        "abs_manual_edit_slides_claimed": None,
        "claim": "No comparative delta is claimed here; the paired baseline is generated by the platform.",
    }
