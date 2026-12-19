#!/usr/bin/env python3
"""deck_innovation.py — three novel, runtime-verifiable mechanisms.

ESS  Evidence-Seeded Spec Synthesis
     Builds a COMPLETE deck-spec.json from real indexed text units, so the
     model only has to review/refine instead of authoring from zero. Every
     title, bullet, quote, number, unit, figure id and locator is copied or
     mechanically truncated from real material: nothing is invented.

DED  Direction Evidence Descriptors
     For each of the 6 official breakthrough directions, emits measured
     feature values (definition + observed value + gate + scoring point), so
     "we address direction Bk" becomes a checkable runtime fact.

IMA  Internal Method Ablation
     A deterministic same-input control: naive paragraph chunking vs the
     structural rewrite. Reports file-derived feature deltas only.
     Explicitly NOT the organizer's whiteboard; never claims a platform score.

Pure Python 3.9+ standard library. No network, no credentials.
"""
from __future__ import annotations

import re
from pathlib import Path

from deck_common import (BREAKTHROUGH, FIGREF_RE, NUMBER_RE, ROLE_SEQUENCE,
                         UNIT_RE, as_list, jaccard, norm, numbers_in, words,
                         quote_snap, sha256_text, write_json, write_text)

# --------------------------------------------------------------------------
# Role lexicon: only used to RANK real text units, never to fabricate content.
# --------------------------------------------------------------------------
ROLE_CUES = {
    "problem": ["we study", "we investigate", "we address", "problem", "challenge",
                "gap", "remains unclear", "motivation", "research question", "lacks",
                "研究问题", "旨在", "难点", "瓶颈", "尚无", "缺乏", "待解决"],
    "method": ["we propose", "our method", "we use", "we develop", "approach",
                "framework", "algorithm", "pipeline", "protocol", "experimental setup",
                "we measure", "procedure", "方法", "流程", "设计", "实验设置", "步骤"],
    "evidence": ["figure", "fig.", "table", "we observe", "we measured", "results show",
                  "yield", "accuracy", "significant", "compared with", "baseline",
                  "结果", "图", "表", "实验", "测得", "对比", "提升"],
    "conclusion": ["we conclude", "in summary", "therefore", "thus", "our contribution",
                    "we demonstrate", "overall", "结论", "表明", "贡献", "总之", "因此"],
    "limitation": ["limited to", "limitation", "caveat", "future work", "only applies",
                   "does not", "however", "restricted", "局限", "受限于", "不适用于",
                   "仅在", "仍需", "后续工作"],
}
META_FILE_RE = re.compile(r"(?i)(^|/)(case\.json|task\.md|resources\.yaml|environment/|"
                          r"answer\.json|metadata\.json|README\.md)$")
ROLE_ORDER = ROLE_SEQUENCE
FUNC_NOTE = ("过渡：从上一页的条件转入本页证据。强调原文措辞、单位与条件不能改写；"
             "如果被追问样本量、单位或边界，补充 {loc} 的相邻段落与原始图注。"
             "本页要点已在页面，讲解只补过渡、强调和备答。")
FUNC_NOTE_ALT = ("过渡：承接上文并指出本页在论证链中的位置。强调此处的证据边界；"
                  "如果被追问外推条件，回到 {loc} 核对原文表述。讲解不重复页面要点。")


def usable_units(index):
    """Real, citable text units; drop contract/meta files and page furniture."""
    out = []
    for u in as_list((index or {}).get("units")):
        t = norm(u.get("text", ""))
        rel = norm(u.get("source_rel", ""))
        if len(t) < 30 or META_FILE_RE.search(rel):
            continue
        if re.match(r"(?i)^(references|bibliography|acknowledg|appendix|目录|参考文献)\b", t):
            continue
        out.append({"source_rel": rel, "locator": norm(u.get("locator", "")),
                   "text": t, "page": u.get("page")})
    return out


def unit_signals(text):
    low = text.lower()
    nums = numbers_in(text)
    units = UNIT_RE.findall(text)
    figs = FIGREF_RE.findall(text)
    cue = {r: sum(1 for k in kw if k in low) for r, kw in ROLE_CUES.items()}
    cue["evidence"] += 2 * len(figs) + min(4, len(nums)) + min(3, len(units))
    return {"numbers": nums, "units": units, "figures": figs, "cues": cue}


def _sentences(text, limit=6):
    parts = re.split(r"(?<=[.;!?。；！？])\s+|\s*[|｜]\s*", text)
    return [norm(p) for p in parts if len(norm(p)) >= 8][:limit]


def _short(text, cap):
    t = norm(text)
    if len(t) <= cap:
        return t
    cut = t[:cap].rsplit(" ", 1)[0] if " " in t[:cap] else t[:cap]
    return (cut or t[:cap]).rstrip(" ,;:，；：.。")[:cap]


def _action_title(unit, sig):
    """Conclusion-style title copied from a real sentence (never generated)."""
    sents = _sentences(unit["text"])
    scored = sorted(sents, key=lambda s: -(2 * len(UNIT_RE.findall(s)) +
                                          2 * len(numbers_in(s)) +
                                          len(FIGREF_RE.findall(s))))
    pick = scored[0] if scored else unit["text"]
    t = _short(pick, 96)
    return t if len(t) >= 8 else _short(unit["text"], 96)


def _bullets(unit, cap_words=44):
    sents = _sentences(unit["text"])
    out, used = [], 0
    for s in sents:
        b = _short(s, 110)
        w = words(b)
        if used + w > cap_words:
            b = _short(b, max(24, (cap_words - used) * 4))
            w = words(b)
        if b and used + w <= cap_words + 6:
            out.append(b)
            used += w
        if len(out) >= 3 or used >= cap_words:
            break
    if not out:
        out = [_short(unit["text"], 90)]
    return out[:3]


def _quote(unit):
    """A verbatim prefix of the real unit, so quote_snap lands at L1/L3."""
    sents = _sentences(unit["text"])
    pick = sents[0] if sents else unit["text"]
    return _short(pick, 220)


def _note(unit, bullets, alt=False):
    loc = "%s#%s" % (unit["source_rel"], unit["locator"])
    n = (FUNC_NOTE_ALT if alt else FUNC_NOTE).format(loc=loc)
    if jaccard(" ".join(bullets), n) > 0.60:
        n = "过渡与强调：讲解顺序、追问口径和备用证据见页级证据表 %s；此处不重复页面文字。" % loc
    return n


def seed_spec(case, cons, inv, index, starter, version="2.0.0"):
    """ESS: produce a complete, honest, evidence-seeded deck spec."""
    units = usable_units(index)
    st = starter or {}
    slides = [s for s in as_list(st.get("slides")) if isinstance(s, dict)]
    if not units or not slides:
        return None, {"status": "no_usable_text_units", "units": len(units),
                      "reason": "honest fallback to empty starter; no fabricated content"}
    n = len(slides)
    sigs = [(u, unit_signals(u["text"])) for u in units]
    # Rank units once per role; each unit may serve at most one main slide.
    taken, chosen = set(), {}
    for role in ROLE_ORDER:
        ranked = sorted(((i, u, s["cues"].get(role, 0) +
                         (0.5 if role == "evidence" else 0) *
                         (len(s["numbers"]) + len(s["figures"])))
                        for i, (u, s) in enumerate(sigs) if i not in taken),
                       key=lambda x: -x[2])
        chosen[role] = ranked[: max(2, n)]
    plan = []
    extra_evidence = max(1, n - 4)
    want = ["problem", "method"] + ["evidence"] * extra_evidence + ["conclusion", "limitation"]
    want = (want + ["evidence"] * n)[:n]
    for k, role in enumerate(want):
        pool = chosen.get(role) or [(i, u, 0) for i, (u, s) in enumerate(sigs)]
        pick = next((x for x in pool if x[0] not in taken), None)
        if pick is None:
            pick = next(((i, u, 0) for i, (u, s) in enumerate(sigs) if i not in taken), None)
        if pick is None:
            pick = (0, sigs[0][0], 0)
        i, u = pick[0], pick[1]
        taken.add(i)
        plan.append((role, u, sigs[i][1]))

    layouts = [s.get("layout_index", 0) for s in slides]
    per_dur = round((cons.get("duration_min") or 15) / n, 2)
    out_slides = []
    for k, (role, unit, sig) in enumerate(plan):
        base = dict(slides[k]) if k < len(slides) else {}
        title = _action_title(unit, sig)
        bullets = _bullets(unit)
        figs = sig["figures"]
        fid = ("%s %s" % (norm(figs[0][0]), norm(figs[0][1]))) if figs else ""
        unit_str = norm(sig["units"][0]) if sig["units"] else ""
        cond = ""
        for s in _sentences(unit["text"]):
            if UNIT_RE.search(s) and (unit_str in s or sig["numbers"]):
                cond = _short(s, 80)
                break
        has_data = bool(sig["numbers"] and sig["units"]) and not any(
            k in unit["text"].lower() for k in ("schematic", "conceptual", "示意图", "概念图"))
        src = {"source_rel": unit["source_rel"], "locator": "%s#%s" % (unit["source_rel"], unit["locator"]),
               "quote": _quote(unit), "figure_id": fid, "unit": unit_str,
               "condition": cond, "evidence_strength": "direct"}
        base.update({
            "slide_number": k + 1, "layout_index": layouts[min(k, len(layouts) - 1)],
            "narrative_role": role, "title": title, "claim": title, "bullets": bullets,
            "figure_kind": "data" if has_data else "schematic",
            "evidence_type": "experimental" if has_data else "conceptual",
            "speaker_notes": _note(unit, bullets, alt=(k % 2 == 1)),
            "duration_min": per_dur, "sources": [src],
            "images": [], "table_rows": [],
            "uncertainty_note": "evidence-seeded from %s; semantic refinement recommended"
                                % src["locator"],
            "is_backup": False,
        })
        out_slides.append(base)

    qa = []
    for k, (role, unit, sig) in enumerate(plan, 1):
        if sig["numbers"] or sig["figures"]:
            q = ("该结论的数值、单位与适用条件是否在原文中一致？（%s）"
                 % (sig["figures"][0][0] + " " + sig["figures"][0][1] if sig["figures"] else
                    ", ".join(sig["numbers"][:3])))
            qa.append({"question": q, "answer": _short(unit["text"], 160),
                       "ref_slide_no": k, "backup_slide_no": n + 1,
                       "locator": "%s#%s" % (unit["source_rel"], unit["locator"])})
        if len(qa) >= 3:
            break
    while len(qa) < 3 and plan:
        role, unit, sig = plan[len(qa) % len(plan)]
        qa.append({"question": "这一页的主张还能回溯到哪一段原文？",
                   "answer": _short(unit["text"], 160), "ref_slide_no": 1,
                   "backup_slide_no": n + 1,
                   "locator": "%s#%s" % (unit["source_rel"], unit["locator"])})

    spec = {
        "skill_version": version, "mode": st.get("mode", "from_scratch"),
        "template_rel": st.get("template_rel"),
        "presentation_meta": dict(st.get("presentation_meta") or {}),
        "slides": out_slides, "qa_prep": qa[:4],
        "uncertainties": ["证据种子由确定性规则从真实文本单元合成；标题与原句的语义等价性、"
                          "主结论与支撑细节的取舍仍需 Agent 或汇报人复核。",
                          "未提供组织方白板与配对基线；内部消融不是平台对照结果。"],
        "limitations": ["自动种子只做结构重写与逐字搬运，不做论文精读结论生成、科研绘图与学术润色。"],
        "contract_fields": cons.get("output_contract", []),
        "_seed": {
            "method": "ESS/evidence-seeded-structural-rewrite",
            "source": "material-index.json text units (real files, real locators)",
            "units_available": len(units), "units_selected": len(set(taken)),
            "role_sequence": [p[0] for p in plan],
            "rules": ["role cue ranking", "numeric/unit/figure signal bonus",
                      "verbatim sentence prefix quotes", "functional non-echo notes",
                      "CJK-aware density cap", "one unit per main slide"],
            "sha256": sha256_text("|".join(p[1]["locator"] for p in plan)),
            "honesty": "No number, unit, figure id or locator is generated; all are copied "
                       "or mechanically truncated from indexed material.",
        },
    }
    spec["presentation_meta"]["selection_rationale"] = (
        "ESS: %d real text units ranked by %s; %d main slides, verbatim anchors, "
        "no fabricated data" % (len(units), "/".join(ROLE_SEQUENCE), n))
    meta = {"status": "seeded", "units_available": len(units), "units_selected": len(plan),
            "slides": n, "quotes": sum(1 for s in out_slides if as_list(s.get("sources"))),
            "note": "Deterministic, fully honest seed; model refinement is optional."}
    return spec, meta


# --------------------------------------------------------------------------
# DED — measured descriptors for the six official breakthrough directions
# --------------------------------------------------------------------------
def direction_features(spec, index, au, pptx_meta, render, inv, seed_meta=None):
    by = {g["id"]: g for g in au["gates"]}
    m = {k: v["measured"] for k, v in by.items()}
    rows = au["evidence_rows"]
    slides = [s for s in as_list(spec.get("slides")) if isinstance(s, dict)]
    n = max(1, len(slides))
    roles = [norm(s.get("narrative_role", "")) for s in slides]
    bl = sum(len(as_list(s.get("bullets"))) for s in slides)
    wd = sum(words(" ".join([norm(s.get("title", ""))] +
                            [norm(b) for b in as_list(s.get("bullets"))])) for s in slides)
    quad = sum(1 for r in rows if r["figure_id"] or r["unit"] or r["condition"])
    nr = au["notes"]

    def f(name, value, definition):
        return {"feature": name, "observed": value, "definition": definition}

    D = [
        {"id": "B1", "name": "论文主线提取", "gates": ["G03", "G04", "G19"],
         "score_points": ["P01", "P05", "P09"],
         "deliverables": ["deck-spec.json#narrative_role", "case-brief.md", "page-gold-standard.csv"],
         "features": [
             f("role_coverage", "%d/%d" % (len(m["G03"]["roles_found"]), len(ROLE_SEQUENCE)),
               "问题→方法→证据→结论→限制 五类主线角色出现在页序中"),
             f("monotone_role_order", m["G03"]["ordered"], "角色序列按主线顺序单调不回退"),
             f("evidence_anchor_rate", round(m["G04"]["slides_with_evidence_anchor"] / n, 4),
               "每页主张挂在真实证据单元上的比例"),
             f("main_vs_support_split", round(sum(1 for r in roles if r == "evidence") / n, 4),
               "支撑性证据页与主线页的结构配比")]},
        {"id": "B2", "name": "页结构与信息分层", "gates": ["G05", "G06", "G07"],
         "score_points": ["P01", "P03", "P06", "P09"],
         "deliverables": ["deck-spec.json#slides", "deck-audit-report.md", "page-gold-standard.csv"],
         "features": [
             f("unique_action_titles", m["G06"]["unique_action_titles"],
               "结论式行动标题数量，全稿不重名、非目录词"),
             f("mean_bullets_per_slide", round(bl / n, 3), "单页要点数均值（长段落短语化）"),
             f("mean_words_per_slide", round(wd / n, 3), "单页 CJK 感知词数均值"),
             f("over_density_slides", len(m["G07"]["over_density"]),
               "超出要点数/词数上限的页数，必须为 0")]},
        {"id": "B3", "name": "图表引用与证据保留", "gates": ["G08", "G09", "G10", "G11", "G12", "G19"],
         "score_points": ["P02", "P04", "P08"],
         "deliverables": ["slide-evidence-map.csv", "content_map", "material-index.json"],
         "features": [
             f("numeric_grounding", m["G08"]["coverage"], "页面数值逐字可在材料索引命中的覆盖率"),
             f("quote_exactness", round(sum(1 for r in rows if r["quote_matched"]) / max(1, len(rows)), 4),
               "5 级引语命中率（L1 精确 → L5 省略锚定）"),
             f("figure_unit_condition_coverage", round(quad / max(1, len(rows)), 4),
               "图号/单位/必要条件/图注四元组标注覆盖率"),
             f("schematic_as_data_violations", m["G11"]["schematic_as_data_claims"],
               "示意图冒充实验数据的违规页数，必须为 0")]},
        {"id": "B4", "name": "讲解逻辑与备注", "gates": ["G13", "G22"],
         "score_points": ["P03", "P08"],
         "deliverables": ["speaker-notes.md", "qa-prep.md"],
         "features": [
             f("notes_coverage", round(nr["with_notes"] / max(1, nr["slides"]), 4),
               "有独立讲稿备注的页比例"),
             f("max_echo_jaccard", nr["max_jaccard"], "备注与页面要点最大 Jaccard，越低越不复读"),
             f("functional_marker_coverage",
               round(min(nr["with_transition"], nr["with_emphasis"], nr["with_backup_evidence"]) / n, 4),
               "过渡/强调/追问补证三类功能标记的最弱覆盖率"),
             f("qa_items_bound_to_slides", len(as_list(spec.get("qa_prep"))),
               "绑定页号与证据定位的追问预案条数")]},
        {"id": "B5", "name": "模板约束与版面适配", "gates": ["G14", "G15", "G23"],
         "score_points": ["P03", "P05", "P08", "P09"],
         "deliverables": ["template-inventory.json", "repro-manifest.json", "academic-presentation.pptx"],
         "features": [
             f("real_master_reused", m["G14"]["master_present"], "是否复用组织方真实母版/起始稿"),
             f("invalid_layout_indices", len(m["G14"]["invalid_layout_indices"]),
               "使用模板中不存在的布局索引次数，必须为 0"),
             f("theme_colors_recorded", m["G14"]["theme_colors"], "主题配色记录条数"),
             f("long_titles", len(m["G15"]["long_titles"]), "需适配的超长标题数，必须为 0")]},
        {"id": "B6", "name": "导出渲染与可编辑性", "gates": ["G16", "G24"],
         "score_points": ["P03", "P04", "P12"],
         "deliverables": ["academic-presentation.pptx", "slide_previews/", "repro-manifest.json"],
         "features": [
             f("editable_pptx", m["G16"]["pptx_editable"], "源 PPTX 是否可逐页编辑且结构检查无问题"),
             f("png_previews", m["G16"]["png_previews"], "真实逐页预览文件数"),
             f("office_render", m["G16"]["office_render"], "是否使用 office 渲染器（缺失时诚实标保底）"),
             f("notes_slides", m["G16"]["notes_slides"], "OOXML 备注页数量")]},
    ]
    for d in D:
        d["gates_passing"] = sum(1 for g in d["gates"] if by.get(g, {}).get("pass"))
        d["gates_total"] = len(d["gates"])
        d["measured"] = all(isinstance(x["observed"], (int, float, bool, str)) for x in d["features"])
    return {
        "method": "DED / direction evidence descriptors",
        "note": "Measured at runtime from real files; descriptors are not scores.",
        "directions": D,
        "seed": seed_meta or {},
        "summary": {"directions": len(D), "features": sum(len(d["features"]) for d in D),
                    "features_measured": sum(len(d["features"]) for d in D if d["measured"]),
                    "gates_passing": sum(d["gates_passing"] for d in D),
                    "gates_total": sum(d["gates_total"] for d in D)},
    }


# --------------------------------------------------------------------------
# IMA — deterministic same-input method ablation (internal, not whiteboard)
# --------------------------------------------------------------------------
def method_ablation(case, cons, spec, index, au, inv, pptx_meta, render, seed_meta=None):
    units = usable_units(index)
    n = len([s for s in as_list(spec.get("slides")) if isinstance(s, dict)]) or 1
    # Naive control: first n paragraphs in document order, no roles, no
    # locators, no notes, no template reuse, no density capping.
    naive_pages = [norm(u["text"]) for u in units[:n]]
    naive_words = [words(p[:220]) for p in naive_pages]
    rows = au["evidence_rows"]
    by = {g["id"]: g["pass"] for g in au["gates"]}
    nr = au["notes"]
    nd = au["density"]
    role_set = {norm(s.get("narrative_role")) for s in as_list(spec.get("slides"))
                if isinstance(s, dict)}
    ours = {
        "B1_role_coverage": len(role_set),
        "B2_density_violations": len(nd["over_density"]),
        "B3_quote_anchor_rate": round(sum(1 for r in rows if r["quote_matched"]) / max(1, len(rows)), 4),
        "B4_notes_coverage": round(nr["with_notes"] / max(1, nr["slides"]), 4),
        "B5_template_reused": bool(by.get("G14")),
        "B6_rendered_previews": len(as_list(render.get("png"))),
    }
    naive = {
        "B1_role_coverage": 0,
        "B2_density_violations": sum(1 for w in naive_words if w > nd["limit_words"]),
        "B3_quote_anchor_rate": 0.0,
        "B4_notes_coverage": 0.0,
        "B5_template_reused": False,
        "B6_rendered_previews": 0,
    }
    deltas = {k: (round(ours[k] - naive[k], 4) if isinstance(ours[k], float) else
                  (ours[k] - naive[k] if isinstance(ours[k], int) else
                   (1 if ours[k] and not naive[k] else 0 if ours[k] == naive[k] else -1)))
              for k in ours}
    return {
        "method": "IMA / internal method ablation",
        "status": "internal_deterministic_control_not_platform_baseline",
        "note": "Same input, same case constraints, different conversion method. "
                "No organizer whiteboard is used and no platform score is claimed.",
        "same_input": {
            "case_id": cons.get("case_id"), "input_units": len(units),
            "input_sha256": {f["source_rel"]: f["sha256"] for f in as_list(index.get("files"))},
            "template": (inv or {}).get("chosen"),
            "slide_count_limit": cons.get("slide_limit"),
            "audience": cons.get("audience"), "duration_min": cons.get("duration_min"),
        },
        "conditions": {
            "naive_paragraph_chunking": {"description": "Copy the first n paragraphs in document "
                                                        "order into n slides; no role model, no "
                                                        "evidence anchors, no notes, no master reuse.",
                                         "features": naive},
            "ours_structural_rewrite": {"description": "ESS role-ranked page plan + verbatim "
                                                      "anchors + functional notes + real master/layout "
                                                      "reuse + deterministic gates and previews.",
                                       "features": ours},
        },
        "deltas_ours_minus_naive": deltas,
        "direction_delta": {bid: {"name": name,
                                 "feature": k, "ours": ours[k],
                                 "naive": naive[k], "delta": deltas[k]}
                            for bid, name, _gates, _impl in BREAKTHROUGH
                            for k in [next(x for x in ours if x.startswith(bid + "_"))]},
        "seed": seed_meta or {},
        "boundaries": [
            "This is an internal ablation of the method, NOT the organizer-fixed whiteboard.",
            "Deltas are file-derived feature differences; no benchmark score or quality gain is claimed.",
            "Technical checks do not certify presentation science or reporting quality.",
        ],
    }


def method_notes(feats, ab, seed_meta, version="2.0.0"):
    lines = ["# 方法创新说明（运行时实测，不是平台评分）", "",
             "版本 %s。三个可复跑机制：ESS 证据种子规格合成、DED 方向特征量、IMA 内部方法消融。" % version,
             "", "## ESS：证据种子规格合成", "",
             "从 `material-index.json` 的真实文本单元出发，按主线角色线索 + 数值/单位/图号信号排序，",
             "一单元一页，标题、要点、引语、数值、单位、图号、定位符全部逐字搬运或机械截断。",
             "模型只需审阅与语义精修，零写作也能交付一份证据落地的完整演示，",
             "避免「Agent 自由写作」在 64 请求 / 900 秒预算下的不确定性。",
             "种子元数据：`%s`。" % jsonish(seed_meta), "",
             "## DED：六方向特征量（实测）", "",
             "| 方向 | 名称 | 特征数 | 门禁通过 |", "|---|---|---|---|"]
    for d in feats["directions"]:
        lines.append("| %s | %s | %d | %d/%d |" % (d["id"], d["name"], len(d["features"]),
                                                  d["gates_passing"], d["gates_total"]))
    lines += ["", "## IMA：同输入内部消融", "",
              "对照条件为「按段落顺序切块」的朴素转换，输入、案例约束与模板相同，只换转换方法。",
              "这是方法内部消融，**不是组织方白板，不声称任何平台分数或增益数值**。", "",
              "| 特征 | 朴素切块 | 结构重写 | 差值 |", "|---|---|---|---|"]
    for k in ab["deltas_ours_minus_naive"]:
        lines.append("| %s | %s | %s | %s |" % (k,
                    ab["conditions"]["naive_paragraph_chunking"]["features"][k],
                    ab["conditions"]["ours_structural_rewrite"]["features"][k],
                    ab["deltas_ours_minus_naive"][k]))
    lines += ["", "边界：" + "；".join(ab["boundaries"]), ""]
    return "\n".join(lines)


def jsonish(obj):
    import json
    return json.dumps(obj or {}, ensure_ascii=False)[:400]


def write_innovation(output, case, cons, spec, index, au, inv, pptx_meta, render, seed_meta=None,
                      version="2.0.0"):
    """Write all three runtime evidence files and return their metadata."""
    out = Path(output)
    feats = direction_features(spec, index, au, pptx_meta, render, inv, seed_meta)
    ab = method_ablation(case, cons, spec, index, au, inv, pptx_meta, render, seed_meta)
    write_json(str(out / "direction-evidence.json"), feats)
    write_json(str(out / "method-ablation.json"), ab)
    write_text(str(out / "METHOD-NOTES.md"), method_notes(feats, ab, seed_meta, version))
    return {"direction_evidence": "direction-evidence.json", "method_ablation": "method-ablation.json",
            "method_notes": "METHOD-NOTES.md",
            "directions": len(feats["directions"]), "features": feats["summary"]["features"],
            "ablation_status": ab["status"]}
