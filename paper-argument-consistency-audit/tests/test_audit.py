#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""tests/test_audit.py — 纯标准库冒烟测试。

运行：python -m unittest tests.test_audit -v   （在 Skill 根目录）
或：  python tests/test_audit.py
所有输入均为合成占位文本，不代表任何真实论文或正式案例结果。
"""
import hashlib
import importlib.util
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(SKILL_ROOT, "scripts", "audit.py")

spec = importlib.util.spec_from_file_location("audit", SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

PAPER = """Abstract
【合成占位】本研究以占位样本为例，占位处理使占位指标提高了 12%，表明占位处理导致占位结果改善。

Introduction
本研究旨在检验占位处理对占位指标的影响。本文提出占位方法。

1. Methods
本研究采用横断面设计，在占位点收集占位数据，样本量 n = 40。统计分析使用占位检验。

Results
占位组与对照组的占位指标差异显著 (p < 0.05)。

Discussion
结果表明占位处理导致占位指标提升。然而本研究为横断面设计。

Conclusion
占位处理使占位指标提高了 15%。

References
[1] 占位作者. 占位文献标题. 占位期刊, 2020.
"""


def run(cmd, work, out, inp, extra=()):
    return audit.main([cmd, "--input", inp, "--work", work, "--output", out, *extra])


def write_jsonl(path, recs):
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        for r in recs:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="audit-test-")
        self.inp = os.path.join(self.tmp, "input")
        self.work = os.path.join(self.tmp, "work")
        self.out = os.path.join(self.tmp, "output")
        os.makedirs(self.inp)
        with open(os.path.join(self.inp, "paper.txt"), "w", encoding="utf-8") as fh:
            fh.write(PAPER)
        with open(os.path.join(self.inp, "task.md"), "w", encoding="utf-8") as fh:
            fh.write("# 审查任务（合成占位）\n\n## 检查项\n- 【合成占位】检查项一\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def case(self, obj):
        with open(os.path.join(self.inp, "case.json"), "w", encoding="utf-8") as fh:
            json.dump(obj, fh, ensure_ascii=False)

    def records(self):
        q1 = "占位处理使占位指标提高了 12%，表明占位处理导致占位结果改善。"
        q2 = "占位处理使占位指标提高了 15%。"
        q3 = "本研究采用横断面设计，在占位点收集占位数据，样本量 n = 40。"
        q4 = "[1] 占位作者. 占位文献标题. 占位期刊, 2020."
        pmap = {p["id"]: p for p in audit.load_manuscript(self.work)}
        def pid(q):
            for p in pmap.values():
                if q in p["text"]:
                    return p["id"]
            raise AssertionError("quote not in manuscript: " + q)
        claims = [
            {"id": "C1", "quote": q1, "para": pid(q1), "speaker": "author", "claim": "占位处理导致占位指标提高 12%", "strength": "causal", "evidence_ref": []},
            {"id": "C2", "quote": q2, "para": pid(q2), "speaker": "author", "claim": "结论称提高 15%", "strength": "causal", "evidence_ref": []},
            {"id": "C3", "quote": q3, "para": pid(q3), "speaker": "author", "claim": "设计为横断面", "strength": "descriptive", "evidence_ref": []},
        ]
        findings = [
            {"id": "F1", "category": "cross_section", "type": "inconsistency", "severity": "high", "status": "confirmed", "confidence": "high",
             "title": "摘要与结论的提升幅度不一致", "location": {"para": pid(q1), "quote": q1}, "related_location": {"para": pid(q2), "quote": q2},
             "basis": "摘要 12%，结论 15%，结果段无可复算的幅度", "impact": "主结论效应量不确定",
             "revision": "在结果段给出统一口径的计算公式，并把摘要与结论改为同一数值",
             "severity_rationale": {"affects_main_conclusion": True, "fixable": True, "affects_reproducibility": True, "rationale_note": "主结论数值矛盾"}},
            {"id": "F2", "category": "argument_chain", "type": "logic_gap", "severity": "high", "status": "confirmed", "confidence": "high",
             "title": "横断面设计使用因果表述", "location": {"para": pid(q1), "quote": q1}, "related_location": {"para": pid(q3), "quote": q3},
             "basis": "方法段明确为横断面设计，摘要使用“导致”", "impact": "主结论的因果性质不成立",
             "revision": "把“表明占位处理导致占位结果改善”改为“与占位结果改善相关”，并在讨论中列出未排除的替代解释",
             "severity_rationale": {"affects_main_conclusion": True, "fixable": True, "affects_reproducibility": False, "rationale_note": "因果强度超出设计"}},
            {"id": "F3", "category": "academic_norm", "type": "norm_issue", "severity": "low", "status": "confirmed", "confidence": "medium",
             "title": "参考文献条目未被正文引用", "location": {"para": pid(q4), "quote": q4},
             "basis": "全文未检出指向 [1] 的正文引用", "impact": "不影响结论",
             "revision": "删除该条目或在相应论断处补充引用 [1]",
             "severity_rationale": {"affects_main_conclusion": False, "fixable": True, "affects_reproducibility": False, "rationale_note": "规范问题"}},
        ]
        checks = [{"facet": "R1", "verdict": "finding", "finding_ids": ["F1"], "note": "核对摘要与结论"},
                  {"facet": "R2", "verdict": "pass", "finding_ids": [], "note": "核查 P0002–P0007，未发现该检查项下的问题"}]
        for cat in ("fact_check", "citation_support", "method_design", "statistical_reporting", "argument_chain", "academic_norm"):
            checks.append({"facet": cat, "verdict": "pass" if cat != "argument_chain" else "finding", "finding_ids": ["F2"] if cat == "argument_chain" else [], "note": "【合成占位】核查了全文段落"})
        write_jsonl(os.path.join(self.work, "claims.jsonl"), claims)
        write_jsonl(os.path.join(self.work, "findings.jsonl"), findings)
        write_jsonl(os.path.join(self.work, "checks.jsonl"), checks)


class TestContract(unittest.TestCase):
    def test_shapes(self):
        self.assertEqual([f["name"] for f in audit._as_field_list({"a": "x", "b": "y"})], ["a", "b"])
        self.assertEqual([f["name"] for f in audit._as_field_list({"fields": {"review_report": "报告", "status": "状态"}})], ["review_report", "status"])
        self.assertEqual([f["name"] for f in audit._as_field_list(["x", "y"])], ["x", "y"])
        self.assertEqual([f["name"] for f in audit._as_field_list([{"name": "issues", "description": "问题"}])], ["issues"])
        self.assertEqual(audit._as_field_list(None), [])

    def test_role_guess(self):
        self.assertEqual(audit.guess_role("review_report", ""), "findings")
        self.assertEqual(audit.guess_role("evidence_and_boundaries", ""), "evidence")
        self.assertEqual(audit.guess_role("result_status", ""), "status")
        self.assertEqual(audit.guess_role("pending_items", ""), "uncertainty")
        self.assertEqual(audit.guess_role("coverage", ""), "coverage")
        self.assertEqual(audit.guess_role("something_unusual", ""), "full")
        self.assertEqual(audit.guess_role("review_report", "逐条问题、位置、严重度和修改建议"), "findings")
        self.assertEqual(audit.guess_role("evidence_and_boundaries", "稿件原文、引用/数据/方法证据及待复核项"), "evidence")
        self.assertEqual(audit.guess_role("result_status", "通过、问题、待复核和未检查项"), "status")

    def test_facets_from_task(self):
        t = "# 任务\n\n## 审查要点\n- 要点A\n- 要点B\n\n## 其他\n- 不应取\n"
        self.assertEqual([f["text"] for f in audit._facets_from_task(t)], ["要点A", "要点B"])
        self.assertEqual(len(audit._facets_from_task(t, fallback_all=True)), 2)


class TestQuoteAndRubric(unittest.TestCase):
    def test_quote_check(self):
        paras = [{"id": "P0001", "text": "Alpha beta gamma delta epsilon."}, {"id": "P0002", "text": "Zeta eta theta iota kappa."}]
        pmap = {p["id"]: p for p in paras}
        self.assertEqual(audit._check_quote("beta gamma", "P0001", pmap, paras), [])
        bad = audit._check_quote("Zeta eta theta", "P0001", pmap, paras)
        self.assertTrue(bad and "P0002" in bad[0])
        self.assertTrue(audit._check_quote("this sentence does not exist anywhere", "P0001", pmap, paras))
        near = audit._check_quote("Alpha beta gamma delta epilon", "P0001", pmap, paras)
        self.assertTrue(near and "exact text" in near[0])

    def test_rubric(self):
        self.assertEqual(audit.rubric_level({"affects_main_conclusion": True, "fixable": True, "affects_reproducibility": False}), "high")
        self.assertEqual(audit.rubric_level({"affects_main_conclusion": False, "fixable": False, "affects_reproducibility": False}), "medium")
        self.assertEqual(audit.rubric_level({"affects_main_conclusion": False, "fixable": True, "affects_reproducibility": True}), "medium")
        self.assertEqual(audit.rubric_level({"affects_main_conclusion": False, "fixable": True, "affects_reproducibility": False}), "low")

    def test_placeholder(self):
        self.assertTrue(audit.is_placeholder("待补充"))
        self.assertTrue(audit.is_placeholder("N/A"))
        self.assertTrue(audit.is_placeholder("TODO"))
        self.assertFalse(audit.is_placeholder("把“导致”改为“相关”，并在讨论中列出替代解释"))


class TestFlow(Base):
    def test_full_flow_and_verify_readonly(self):
        self.case({"case_id": "SYNTH-001", "output_contract": {"fields": {"findings": "问题清单", "evidence": "依据", "status": "状态"}}, "review_facets": ["【合成占位】要点A", "【合成占位】要点B"]})
        self.assertEqual(run("bootstrap", self.work, self.out, self.inp), 0)
        c = audit.read_json(os.path.join(self.work, "contract.json"))
        self.assertEqual(c["case_id"], "SYNTH-001")
        self.assertEqual([f["role"] for f in c["contract_fields"]], ["findings", "evidence", "status"])
        skel = audit.read_json(os.path.join(self.out, "result.json"))
        self.assertIn(audit.PENDING_MARK, skel["findings"]["status"])  # 诚实的 partial 骨架
        self.assertEqual(run("verify", self.work, self.out, self.inp), 2)  # 骨架阶段终检必须失败
        self.assertEqual(run("extract", self.work, self.out, self.inp), 0)
        st = audit.read_json(os.path.join(self.work, "structure.json"))
        self.assertEqual(st["engine"], "text")
        self.assertIn("abstract", st["groups"])
        self.assertIn("references", st["groups"])
        self.records()
        self.assertEqual(run("validate", self.work, self.out, self.inp, ("--stage", "claims")), 0)
        self.assertEqual(run("packet", self.work, self.out, self.inp), 0)
        self.assertTrue(os.path.isfile(os.path.join(self.work, "evidence_packet.md")))
        self.assertEqual(run("assemble", self.work, self.out, self.inp), 0)
        before = hashlib.sha256(open(os.path.join(self.out, "result.json"), "rb").read()).hexdigest()
        self.assertEqual(run("verify", self.work, self.out, self.inp), 0)
        after = hashlib.sha256(open(os.path.join(self.out, "result.json"), "rb").read()).hexdigest()
        self.assertEqual(before, after)  # verify 只读
        chk = audit.read_json(os.path.join(self.out, "output-check.json"))
        self.assertTrue(chk["passed"])
        self.assertEqual(run("verify", self.work, self.out, self.inp), 0)  # 幂等
        self.assertEqual(hashlib.sha256(open(os.path.join(self.out, "result.json"), "rb").read()).hexdigest(), before)
        res = audit.read_json(os.path.join(self.out, "result.json"))
        for k in ("case_id", "findings", "evidence", "status", "audit"):
            self.assertIn(k, res)
        self.assertEqual(res["status"]["overall"], "issues_found")
        self.assertEqual([f["id"] for f in res["audit"]["findings"]], ["F2", "F1", "F3"])  # 高→低，同级按类别名排序
        self.assertEqual(res["audit"]["status"]["needs_review"], [])
        six = res["audit"]["coverage"]["six_categories"]
        self.assertEqual(six["argument_chain"]["status"], "finding")
        self.assertEqual(six["fact_check"]["status"], "pass")  # 查过且通过，与"未检查"区分
        self.assertEqual(res["audit"]["coverage"]["required_six_status"]["fact_check"], "pass")
        self.assertTrue(os.path.isfile(os.path.join(self.out, "report.md")))
        self.assertIn("摘要与结论的提升幅度不一致", open(os.path.join(self.out, "report.md"), encoding="utf-8").read())

    def test_default_contract_when_case_missing(self):
        self.assertEqual(run("bootstrap", self.work, self.out, self.inp), 0)
        c = audit.read_json(os.path.join(self.work, "contract.json"))
        self.assertEqual(c["contract_source"], "default_from_challenge_statement")
        self.assertEqual([f["name"] for f in c["contract_fields"]], ["review_report", "evidence_and_boundaries", "result_status"])
        self.assertIsNotNone(c["case_read_error"])
        self.assertEqual(run("extract", self.work, self.out, self.inp), 0)
        self.records()
        # 默认契约无 facets 时，checks 的 facet 必须来自 task.md 的检查项；这里 task.md 无要点标题，facets 为空
        os.remove(os.path.join(self.work, "checks.jsonl"))
        self.assertEqual(run("validate", self.work, self.out, self.inp, ("--stage", "final")), 0)
        self.assertEqual(run("assemble", self.work, self.out, self.inp), 0)
        self.assertEqual(run("verify", self.work, self.out, self.inp), 0)
        res = audit.read_json(os.path.join(self.out, "result.json"))
        self.assertTrue(any("contract_defaulted" in u["item"] for u in res["audit"]["uncertainty"]))

    def test_mapping_override(self):
        self.case({"case_id": "S", "output_contract": {"alpha": "", "beta": "问题"}})
        run("bootstrap", self.work, self.out, self.inp)
        audit.write_json(os.path.join(self.work, "mapping.json"), {"alpha": "status"})
        run("bootstrap", self.work, self.out, self.inp)
        c = audit.read_json(os.path.join(self.work, "contract.json"))
        self.assertEqual({f["name"]: f["role"] for f in c["contract_fields"]}, {"alpha": "status", "beta": "findings"})

    def test_fabricated_quote_rejected(self):
        self.case({"case_id": "S", "output_contract": ["report"]})
        run("bootstrap", self.work, self.out, self.inp)
        run("extract", self.work, self.out, self.inp)
        self.records()
        write_jsonl(os.path.join(self.work, "findings.jsonl"), [{"id": "FX", "category": "fact_check", "type": "factual_error", "severity": "low", "status": "confirmed", "title": "伪造", "location": {"para": "P0001", "quote": "这句话不在稿件里"}, "basis": "无", "revision": "删除", "severity_rationale": {}}])
        self.assertEqual(run("validate", self.work, self.out, self.inp, ("--stage", "final")), 2)
        v = audit.read_json(os.path.join(self.work, "validation.json"))
        self.assertTrue(any("quote_not_found" in e.get("error", "") for e in v["errors"]))


@unittest.skipUnless(importlib.util.find_spec("pymupdf") or importlib.util.find_spec("fitz") or importlib.util.find_spec("pypdf"), "no PDF library")
class TestPdfOptional(Base):
    def test_pdf_roundtrip(self):
        try:
            import pymupdf
        except Exception:
            try:
                import fitz as pymupdf
            except Exception:
                self.skipTest("pymupdf not available")
        pdf = os.path.join(self.inp, "paper.pdf")
        doc = pymupdf.open()
        page = doc.new_page()
        page.insert_text((72, 72), "Abstract", fontsize=14)
        page.insert_text((72, 100), "Placeholder abstract sentence for testing only.", fontsize=10)
        page.insert_text((72, 130), "1. Introduction", fontsize=12)
        page.insert_text((72, 160), "Placeholder introduction sentence for testing only.", fontsize=10)
        doc.save(pdf)
        doc.close()
        os.remove(os.path.join(self.inp, "paper.txt"))
        self.case({"case_id": "PDF-SYNTH", "output_contract": {"report": "报告"}})
        self.assertEqual(run("bootstrap", self.work, self.out, self.inp), 0)
        self.assertEqual(run("extract", self.work, self.out, self.inp), 0)
        st = audit.read_json(os.path.join(self.work, "structure.json"))
        self.assertIn(st["engine"], ("pymupdf", "pypdf", "pdftotext"))
        self.assertGreaterEqual(st["n_paragraphs"], 2)

    def test_scanned_pdf_flagged(self):
        try:
            import pymupdf
        except Exception:
            self.skipTest("pymupdf not available")
        pdf = os.path.join(self.inp, "paper.pdf")
        doc = pymupdf.open()
        for _ in range(2):
            doc.new_page()  # 无文本层
        doc.save(pdf)
        doc.close()
        os.remove(os.path.join(self.inp, "paper.txt"))
        self.case({"case_id": "SCAN-SYNTH", "output_contract": {"report": "报告"}})
        run("bootstrap", self.work, self.out, self.inp)
        run("extract", self.work, self.out, self.inp)
        st = audit.read_json(os.path.join(self.work, "structure.json"))
        self.assertTrue(any(h["issue"] in ("no_text_extracted", "possible_scanned_or_no_text_layer") for h in st["health"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
