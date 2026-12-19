#!/usr/bin/env python3
"""Guardrail ablation: 12 deterministic probes, one per failure mode.

Run: python3 tests/run_ablation.py
Each probe starts from the same honest fixture, injects ONE defect, and asserts
that the corresponding gate flips to FAIL. This proves the guardrails are real
mechanisms, not descriptive claims. It is NOT a platform score or a whiteboard
comparison.
"""
from __future__ import annotations

import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import deck_common as C
import deck_audit as A

QUOTES = [
    "We study catalyst A under 25 °C and 3 MPa.",
    "Our method uses a controlled measurement at 3 MPa.",
    "Figure 1 shows the measured yield of 82% with n = 12 replicates at 25 °C.",
    "Table 1 lists the control condition at 3 MPa and the unit MPa.",
    "Our method improves on prior work and is limited to 25 °C.",
]
TITLES = [
    "在 25 °C 条件下催化剂 A 的产率需要受控评估",
    "我们用 3 MPa 下的可复现测量流程固定变量",
    "Figure 1 显示 82% 产率且 n = 12 次重复",
    "Table 1 的控制条件保持 3 MPa 与单位 MPa",
    "结论受限于 25 °C 条件且贡献是受控流程",
]
ROLES = ["problem", "method", "evidence", "conclusion", "limitation"]


def fixture():
    units = [{"source_rel": "paper.md", "locator": "L%d-L%d" % (i * 2 + 1, i * 2 + 2),
              "text": q, "unit_id": "u%05d" % i} for i, q in enumerate(QUOTES, 1)]
    index = {"units": units,
             "files": [{"source_rel": "paper.md", "sha256": "abc", "size": 100, "ext": ".md"}],
             "images": [{"source_rel": "fig1.png", "sha256": "def", "size": 100, "ext": ".png"}],
             "decks": [{"source_rel": "template.pptx", "sha256": "ghi", "size": 100, "ext": ".pptx"}],
             "pdf_state": {}}
    case = {"case_id": "ABLATION-EXAMPLE", "output_contract": C.ARTIFACT_FIELDS,
            "slide_count_target": 5, "time_budget_minutes": 10, "audience": "group_meeting"}
    inv = {"templates": [{"source_rel": "template.pptx", "kind": "template",
                          "layouts": [{"index": 0, "part": "ppt/slideLayouts/slideLayout1.xml",
                                       "name": "Title and Content", "placeholders": []}],
                          "title_font_pt": 28.0, "body_font_pt": 20.0,
                          "theme": {"colors": {"accent1": "1F3864"},
                                    "fonts": {"majorFont": {"latin": "Arial", "ea": "SimSun"}}},
                          "footer_or_number_placeholders": True}],
           "chosen": "template.pptx"}
    slides = []
    for i in range(5):
        slides.append({
            "slide_number": i + 1, "layout_index": 0, "narrative_role": ROLES[i],
            "title": TITLES[i], "claim": TITLES[i],
            "bullets": [QUOTES[i].replace(".", "").replace("We study ", ""), "单位与条件保持原文"],
            "images": [{"source_rel": "fig1.png", "figure_id": "Figure 1"}] if i == 2 else [],
            "figure_kind": "data" if i == 2 else "", "evidence_type": "experimental" if i == 2 else "",
            "speaker_notes": "过渡：从上页进入本页证据。强调本页数字必须回到原文；"
                             "如果被追问样本量，补充 Figure 1 的原始图注与 Table 1。",
            "duration_min": 2.0,
            "sources": [{"source_rel": "paper.md", "locator": "L%d-L%d" % (i * 2 + 1, i * 2 + 2),
                         "quote": QUOTES[i], "figure_id": "Figure 1" if i == 2 else "",
                         "unit": "°C" if i in (0, 2, 4) else "MPa",
                         "condition": "25 °C, 3 MPa", "evidence_strength": "direct"}],
            "uncertainty_note": "", "is_backup": False})
    spec = {"mode": "from_template", "template_rel": "template.pptx", "slides": slides,
            "presentation_meta": {"case_id": "ABLATION-EXAMPLE", "goal_statement": "ablation fixture",
                                  "audience_type": "group_meeting", "target_duration_min": 10,
                                  "target_slide_count": 5, "selection_rationale": "keep 5 main slides"},
            "qa_prep": [{"question": "样本量?", "answer": "n = 12", "ref_slide_no": 3,
                         "backup_slide_no": 6, "locator": "paper.md#L5-L6"}] * 3,
            "uncertainties": ["fixture only"], "limitations": ["not an official case"]}
    result = {k: [] for k in ("content_map", "compliance_checks", "exceptions")}
    result.update({"case_id": "ABLATION-EXAMPLE", "status": "ok",
                   "editable_source": {"path": "deck.pptx"}, "export_artifact": {"path": "deck.pdf"},
                   "limitations": ["not an official case"]})
    pptx_meta = {"editable": True, "engine": "python-pptx", "notes": 5,
                 "validation": {"problems": []}, "preserved_master": True,
                 "template_rel": "template.pptx"}
    render = {"office_render": True, "pdf": "deck.pdf", "png": ["p1.png"], "engine": "libreoffice+fitz",
              "font_risks": [], "notes": []}
    run_meta = {"repro_manifest": True, "docs": 12, "assets": 6, "probes": 18,
                "change_log": ["fixture"], "failure_modes": ["no_text_layer"], "model_steps": 2,
                "seed": {"status": "seeded", "units_available": 5, "units_selected": 5, "slides": 5},
                "innovation": {"directions": 6, "features": 24,
                               "direction_evidence": "direction-evidence.json",
                               "method_ablation": "method-ablation.json",
                               "method_notes": "METHOD-NOTES.md",
                               "ablation_status": "internal_deterministic_control_not_platform_baseline"},
                "mirror": {"path": "/app/outputs/result.json", "matches": True},
                "output_sha256": {"direction-evidence.json": "abc"}}
    return dict(case=case, spec=spec, index=index, inv=inv, pptx_meta=pptx_meta,
                render=render, result=result, run_meta=run_meta)


def gate(a, gid):
    return next(g for g in a["gates"] if g["id"] == gid)


def run(f, **kw):
    return A.audit(kw.get("case", f["case"]), kw.get("spec", f["spec"]),
                   kw.get("index", f["index"]), kw.get("inv", f["inv"]),
                   kw.get("pptx_meta", f["pptx_meta"]), kw.get("render", f["render"]),
                   kw.get("result", f["result"]), kw.get("run_meta", f["run_meta"]))


def main():
    f = fixture()
    base = run(f)
    base_failed = [g["id"] for g in base["gates"] if not g["pass"]]
    print("baseline gates: %s; failed=%s" % (base["summary"]["gates"] if "gates" in base["summary"]
                                             else "%d/%d" % (base["summary"]["passed"], base["summary"]["total"]),
                                             base_failed))
    results = []

    def probe(pid, desc, gid, mutate):
        g = copy.deepcopy(f)
        mutate(g)
        a = run(g)
        ok = not gate(a, gid)["pass"]
        results.append((pid, desc, gid, ok))
        print(("PASS " if ok else "FAIL ") + "%s %s -> %s FAIL" % (pid, desc, gid))

    probe("A1", "页数超上限", "G05", lambda g: g["case"].update({"slide_count_target": 3}))
    probe("A2", "单页密度超限", "G07",
          lambda g: g["spec"]["slides"][0].update({"bullets": ["要点 %d" % i for i in range(12)]}))
    probe("A3", "虚构数值 99.9%", "G08",
          lambda g: g["spec"]["slides"][2]["bullets"].append("虚构 99.9%"))
    probe("A4", "引用不存在图片", "G10",
          lambda g: g["spec"]["slides"][2]["images"].append({"source_rel": "ghost.png"}))
    probe("A5", "图号与正文错位", "G10",
          lambda g: g["spec"]["slides"][3]["bullets"].append("见 Figure 7"))
    probe("A6", "示意图冒充实验数据", "G11",
          lambda g: g["spec"]["slides"][2].update({"figure_kind": "schematic", "evidence_type": "experimental"}))
    probe("A7", "引语材料中找不到", "G12",
          lambda g: g["spec"]["slides"][1]["sources"][0].update({"quote": "no such quote at all"}))
    probe("A8", "备注复读页面文字", "G13",
          lambda g: g["spec"]["slides"][0].update({"speaker_notes": " ".join(g["spec"]["slides"][0]["bullets"])}))
    probe("A9", "非法布局索引", "G14",
          lambda g: g["spec"]["slides"][0].update({"layout_index": 999}))
    probe("A10", "超长标题", "G15",
          lambda g: g["spec"]["slides"][0].update({"title": "长标题" * 40}))
    probe("A11", "无可编辑 PPTX/预览", "G16",
          lambda g: (g["pptx_meta"].update({"editable": False}), g["render"].update({"png": []})))
    probe("A12", "技术检查认证科学质量（越界声明）", "G18",
          lambda g: g["result"].update({"claim": "技术检查认证科学质量"}))
    probe("A13", "ESS 种子缺失", "G19",
          lambda g: g["run_meta"].update({"seed": {"status": "no_usable_text_units", "units_selected": 0}}))
    probe("A14", "DED 方向特征量缺失", "G20",
          lambda g: g["run_meta"]["innovation"].update({"features": 0, "direction_evidence": ""}))
    probe("A15", "内部消融冒充平台基线", "G21",
          lambda g: g["run_meta"]["innovation"].update({"ablation_status": "platform_baseline"}))
    probe("A16", "Q&A 未绑定页号与定位", "G22",
          lambda g: g["spec"].update({"qa_prep": []}))
    probe("A17", "字体风险未记录", "G23",
          lambda g: g["render"].update({"font_risks": "unknown"}))
    probe("A18", "契约镜像不一致", "G24",
          lambda g: g["run_meta"]["mirror"].update({"matches": False}))

    ok = sum(1 for r in results if r[3])
    print("\n%d/%d probes blocked" % (ok, len(results)))
    print(json.dumps({"probes": len(results), "blocked": ok,
                      "note": "Ablation proves guardrails work; not a platform score or whiteboard comparison."},
                     ensure_ascii=False))
    return 0 if ok == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
