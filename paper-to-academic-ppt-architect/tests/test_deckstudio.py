#!/usr/bin/env python3
"""Regression tests for the skill package. Run: python3 tests/test_deckstudio.py"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import deck_common as C
import deck_audit as A
import deck_ooxml as O
import deck_innovation as I

PASSED, FAILED = [], []


def check(name, cond, detail=""):
    (PASSED if cond else FAILED).append(name)
    print(("PASS " if cond else "FAIL ") + name + ((" | " + str(detail)[:200]) if detail and not cond else ""))


def main():
    # --- registry / rubric coverage ---
    check("16 official scoring points declared", len(C.SCORING_POINTS) == 16)
    check("6 breakthrough directions declared", len(C.BREAKTHROUGH) == 6)
    check("24 mechanical gates declared", len(C.GATES) == 24)
    check("artifact contract has 7 fields", len(C.ARTIFACT_FIELDS) == 7)
    check("status enum honest", C.STATUS_ENUM == ["ok", "partial", "unable", "input_error"])

    # --- text / evidence primitives ---
    idx = {"units": [{"source_rel": "paper.md", "locator": "L1-L2",
                      "text": "Figure 1 shows a yield of 82% at 25 °C and 3 MPa with n = 12."}],
           "files": [], "images": [], "decks": [], "pdf_state": {}}
    snap = C.quote_snap(idx, "Figure 1 shows a yield of 82%")
    check("quote_snap L1 exact", snap["matched"] and snap["level"] == "L1_exact", snap)
    check("quote_snap unmatched is honest", not C.quote_snap(idx, "invented quote 999%")["matched"])
    ng = C.numeric_grounding(idx, ["82% at 25 °C and 3 MPa", "99.9% fabricated"])
    check("numeric grounding finds fabricated number", ng["coverage"] < 1 and "99.9%" in ng["missing"], ng)
    check("jaccard anti-echo works", C.jaccard("alpha beta gamma delta", "alpha beta gamma delta") > 0.7
          and C.jaccard("催化剂产率测量结果", "过渡与追问预案说明") == 0.0)
    check("placeholder is not an answer", C.is_empty("符合要求") and C.is_empty("tbd"))

    # --- contract checking ---
    case = {"case_id": "TEST-CASE", "output_contract": C.ARTIFACT_FIELDS}
    res = {k: {} for k in C.ARTIFACT_FIELDS}
    res.update({"case_id": "TEST-CASE", "status": "partial",
                "content_map": [{"element": "x", "locator": "paper.md#L1"}],
                "compliance_checks": [{"rule": "x", "measured": 1, "pass": True}]})
    con = A.contract_report(case, res)
    check("contract report clean on valid result", not con["missing"] and not con["bad_shape"] and con["status_valid"], con)
    res2 = dict(res); res2.pop("export_artifact")
    check("contract report catches missing field", "export_artifact" in A.contract_report(case, res2)["missing"])

    # --- gates wiring ---
    pts = {p[0] for p in C.SCORING_POINTS}
    wired = {x for g in C.GATES for x in g[2].split(",")}
    check("all 16 scoring points wired to gates", wired == pts, wired ^ pts)
    bid = {b[0] for b in C.BREAKTHROUGH}
    bwired = {x for b in C.BREAKTHROUGH for x in b[2].split(",")}
    check("all 6 directions wired to gates", bid == {"B%d" % i for i in range(1, 7)})
    check("direction gates are real gate ids", bwired <= {g[0] for g in C.GATES}, bwired)

    # --- ESS / DED / IMA mechanisms ---
    units = [
        "We study catalyst A under 25 °C and 3 MPa, a gap that remains unclear.",
        "We propose a controlled protocol with a fixed 3 MPa pressure step.",
        "Figure 1 shows the yield of 82% at 25 °C with n = 12 replicates.",
        "Table 1 lists the control condition at 3 MPa and the unit MPa.",
        "We conclude the method is reproducible and limited to 25 °C.",
    ]
    idx2 = {"units": [{"source_rel": "p.md", "locator": "L%d-L%d" % (2 * i + 1, 2 * i + 2),
                       "text": t} for i, t in enumerate(units)],
            "files": [], "images": [], "decks": [], "pdf_state": {}}
    st2 = {"mode": "from_scratch", "presentation_meta": {},
           "slides": [{"layout_index": 0} for _ in range(5)]}
    cons2 = {"case_id": "TEST-CASE", "duration_min": 10, "slide_limit": 5,
             "output_contract": C.ARTIFACT_FIELDS, "audience": "group_meeting"}
    seeded, sm = I.seed_spec(case, cons2, {"templates": [], "chosen": None}, idx2, st2)
    check("ESS seeds a complete spec", bool(seeded) and sm["status"] == "seeded" and
          len(seeded["slides"]) == 5, sm)
    check("ESS quotes are verbatim", all(C.quote_snap(idx2, s["sources"][0]["quote"])["matched"]
                                         for s in seeded["slides"]))
    check("ESS notes do not echo bullets", max(C.jaccard(" ".join(s["bullets"]),
                                                          s["speaker_notes"]) for s in seeded["slides"]) < 0.6)
    check("ESS declares role sequence", len(set(seeded["_seed"]["role_sequence"])) >= 4)
    au2 = A.audit(case, seeded, idx2, {"templates": [], "chosen": None},
                  {"editable": True, "validation": {"problems": []}, "engine": "python-pptx"},
                  {"office_render": False, "pdf": "", "png": ["a.png"], "engine": "fallback",
                   "font_risks": [], "notes": []},
                  {k: [] for k in ("content_map", "compliance_checks", "exceptions")},
                  {"repro_manifest": True, "docs": 8, "assets": 4})
    feats = I.direction_features(seeded, idx2, au2, {"editable": True},
                                  {"png": ["a.png"], "font_risks": []},
                                  {"templates": [], "chosen": None}, sm)
    check("DED measures 6 directions x 4 features",
          len(feats["directions"]) == 6 and feats["summary"]["features"] == 24, feats["summary"])
    ab = I.method_ablation(case, cons2, seeded, idx2, au2, {"templates": [], "chosen": None},
                           {"editable": True}, {"png": ["a.png"]}, sm)
    check("IMA is labelled internal, not whiteboard",
          ab["status"] == "internal_deterministic_control_not_platform_baseline" and
          len(ab["direction_delta"]) == 6)

    # --- OOXML minimal package is structurally valid ---
    import tempfile
    tmp = Path(tempfile.mkdtemp(prefix="deck-test-"))
    spec = {"mode": "from_scratch", "slides": [
        {"title": "Test conclusion title", "bullets": ["point one", "point two"],
         "speaker_notes": "过渡：强调重点；如果被追问，补充证据。", "layout_index": 0}]}
    meta, errs = O.build_pptx(spec, {"templates": [], "chosen": None}, str(tmp / "deck.pptx"))
    # force stdlib path to test the fallback package
    parts = O._minimal_parts()
    check("stdlib minimal package has master/layout/theme/notesMaster",
          all(k in parts for k in ["ppt/slideMasters/slideMaster1.xml", "ppt/slideLayouts/slideLayout1.xml",
                                   "ppt/theme/theme1.xml", "ppt/notesMasters/notesMaster1.xml"]))
    check("build_pptx produced a real file", (tmp / "deck.pptx").is_file(), errs)
    # Both stdlib fallback paths must yield structurally valid, openable decks.
    m1 = O._build_stdlib(spec, {"templates": [], "chosen": None}, str(tmp / "stdlib.pptx"))
    v1 = O.validate_pptx(str(tmp / "stdlib.pptx"), 1)
    check("stdlib from-scratch package valid", not v1["problems"], v1["problems"])
    try:
        from pptx import Presentation as _P
        _P().save(str(tmp / "template.pptx"))
        inv = {"templates": [{"source_rel": "template.pptx", "path": str(tmp / "template.pptx"),
                              "kind": "template", "slide_size": {"cx": 12192000, "cy": 6858000},
                              "layouts": [{"index": i, "part": "ppt/slideLayouts/slideLayout%d.xml" % i,
                                           "name": "L%d" % i, "placeholders": []} for i in range(1, 12)],
                              "theme": {}, "title_font_pt": None, "body_font_pt": None}],
               "chosen": "template.pptx"}
        m2 = O._build_stdlib(spec, inv, str(tmp / "cloned.pptx"))
        v2 = O.validate_pptx(str(tmp / "cloned.pptx"), 1)
        check("stdlib template clone preserves master and opens", not v2["problems"] and m2["preserved_master"],
              v2["problems"])
    except ImportError:
        pass

    # --- end-to-end loop via selftest ---
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "deckstudio.py"), "selftest"],
                       capture_output=True, text=True, timeout=300)
    check("selftest exit 0", r.returncode == 0, r.stdout[-800:] + r.stderr[-800:])
    lines = [l for l in r.stdout.splitlines() if l.startswith('{"selftest"')]
    if lines:
        s = json.loads(lines[-1])["selftest"]
        check("selftest contract fields", s["contract_fields"])
        check("selftest case_id", s["case_id"])
        check("selftest pptx + previews", s["pptx_exists"] and s["png_previews"])
        check("selftest evidence map + gold standard", s["evidence_map"] and s["gold_standard"])
        check("selftest honest status", s["status"] in C.STATUS_ENUM)
    else:
        check("selftest produced report", False, r.stdout[-500:])

    # --- zero-authoring end-to-end (ESS guarantee) ---
    r3 = subprocess.run([sys.executable, str(ROOT / "scripts" / "deckstudio.py"), "seedcheck"],
                        capture_output=True, text=True, timeout=300)
    check("seedcheck exit 0 (zero model authoring)", r3.returncode == 0,
          r3.stdout[-800:] + r3.stderr[-800:])
    sl = [l for l in r3.stdout.splitlines() if l.startswith('{"seedcheck"')]
    if sl:
        sc = json.loads(sl[-1])["seedcheck"]
        check("seedcheck 24/24 gates", sc["gates"] == "24/24" and not sc["failed_gates"], sc)
        check("seedcheck contract mirror matches", sc["mirror"])
        check("seedcheck direction evidence present", sc["direction_features"])
    else:
        check("seedcheck produced report", False, r3.stdout[-500:])

    # --- package-level preflight ---
    r2 = subprocess.run([sys.executable, str(ROOT / "scripts" / "preflight.py")],
                        capture_output=True, text=True, timeout=120)
    check("preflight exit 0", r2.returncode == 0, r2.stdout[-600:] + r2.stderr[-600:])

    print("\n%d passed, %d failed" % (len(PASSED), len(FAILED)))
    return 1 if FAILED else 0


if __name__ == "__main__":
    sys.exit(main())
