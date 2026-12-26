#!/usr/bin/env python3
"""Regression tests for the topic & novelty assessment skill (standard library)."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACTS = os.path.join(ROOT, "scripts", "topic_facts.py")
AUDIT = os.path.join(ROOT, "scripts", "topic_validate.py")


def make_fixture(base, with_sources=True, with_conflict=False):
    inp = os.path.join(base, "input")
    work = os.path.join(base, "work")
    out = os.path.join(base, "output")
    os.makedirs(inp, exist_ok=True)
    case = {
        "case_id": "topic-test-001",
        "goal": "Assess whether a low-cost domain-adapted diagnostic pipeline is novel and feasible",
        "proposal": "We propose a low-cost domain-adapted diagnostic pipeline for scarce-label clinical data. "
                    "The key variables are adaptation budget and label noise. Compared with a standard baseline, "
                    "we expect improved accuracy; the claim is falsifiable if accuracy does not exceed the baseline by 5%. "
                    "Available data: 1200 labelled records; compute: 1 GPU, 24 hours; timeline: 8 weeks; team: two researchers.",
        "novelty_claims": ["A method innovation combining domain adaptation with noise-robust screening"],
        "search_query": "domain adaptation AND clinical screening AND label noise",
        "search_scope": "provided corpus only",
        "inclusion_criteria": "empirical studies on domain adaptation or clinical screening",
        "exclusion_criteria": "editorials without methods",
        "constraints": "1 GPU, 24 GPU hours, 8 weeks, 2 researchers, 1200 labelled records",
        "keywords": ["domain adaptation", "clinical screening", "label noise"],
        "output_contract": {"fields": ["case_id", "status", "result", "evidence", "uncertainty", "review_matrix"]},
    }
    with open(os.path.join(inp, "case.json"), "w", encoding="utf-8") as fh:
        json.dump(case, fh, ensure_ascii=False, indent=2)
    with open(os.path.join(inp, "task.md"), "w", encoding="utf-8") as fh:
        fh.write("Evaluate the research proposal against the provided literature corpus.\n")
    if with_sources:
        with open(os.path.join(inp, "s1.txt"), "w", encoding="utf-8") as fh:
            fh.write("Domain adaptation for clinical screening with scarce labels. "
                     "Method: feature alignment. Data: 900 records. Evaluation: accuracy and F1. "
                     "Conclusion: achieves 0.81 accuracy, significantly better than baseline.\n")
        with open(os.path.join(inp, "s2.md"), "w", encoding="utf-8") as fh:
            fh.write("# Noise-robust training\n\n"
                     "Label noise robustness in clinical datasets. Dataset: 1500 samples. "
                     "However, the proposed method failed to improve accuracy under high noise "
                     "and showed limited generalization across sites.\n")
        with open(os.path.join(inp, "s3.csv"), "w", encoding="utf-8") as fh:
            fh.write("study,method,data,metric,conclusion\n"
                     "A,domain adaptation,clinical records,accuracy,improved over baseline\n"
                     "B,noise robust,label noise dataset,F1,no significant gain\n")
        with open(os.path.join(inp, "s4.bib"), "w", encoding="utf-8") as fh:
            fh.write("@article{lee2023adapt, title={Domain Adaptation for Clinical Screening}, "
                     "author={Lee, A}, year={2023}, abstract={We evaluate accuracy on 600 records "
                     "and report a limited improvement under label noise.}}\n")
        with open(os.path.join(inp, "s5.json"), "w", encoding="utf-8") as fh:
            json.dump({"records": [{"title": "Clinical label noise benchmark",
                                    "abstract": "Benchmark dataset with 1200 records and accuracy results."}]}, fh)
        if with_conflict:
            with open(os.path.join(inp, "s6.txt"), "w", encoding="utf-8") as fh:
                fh.write("Contrary evidence: in contrast, domain adaptation was inferior to the "
                         "baseline when label noise exceeded 20%, contradicting earlier claims.\n")
    return inp, work, out, case


def run_cmd(script, *args):
    return subprocess.run([sys.executable, script] + list(args), capture_output=True, text=True)


class TopicTests(unittest.TestCase):
    def setUp(self):
        self.base = tempfile.mkdtemp(prefix="topic-test-")
        self.input_dir, self.work, self.output, self.case = make_fixture(self.base)

    def tearDown(self):
        shutil.rmtree(self.base, ignore_errors=True)

    def run_facts(self):
        return run_cmd(FACTS, "--case", os.path.join(self.input_dir, "case.json"),
                       "--input-dir", self.input_dir, "--work", self.work, "--output", self.output)

    def run_audit(self):
        return run_cmd(AUDIT, "audit", "--case", os.path.join(self.input_dir, "case.json"),
                       "--result", os.path.join(self.output, "result.json"),
                       "--work", self.work, "--output", self.output)

    def load_result(self):
        with open(os.path.join(self.output, "result.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def load_validation(self):
        with open(os.path.join(self.output, "validation.json"), encoding="utf-8") as fh:
            return json.load(fh)

    def test_01_honest_skeleton_passes_full_audit(self):
        p = self.run_facts()
        self.assertEqual(p.returncode, 0, p.stderr)
        a = self.run_audit()
        v = self.load_validation()
        self.assertEqual(a.returncode, 0, json.dumps(v["issues"], ensure_ascii=False))
        self.assertTrue(v["ok"])
        r = self.load_result()
        self.assertEqual(r["status"], "partial")
        self.assertEqual(r["case_id"], "topic-test-001")
        self.assertEqual(set(r["result"].keys()),
                         {"problem_definition", "prior_work_comparison", "novelty_assessment", "feasibility_assessment"})
        self.assertEqual(len(r["six_contents"]), 6)
        self.assertGreaterEqual(len(r["evidence_matrix"]), 5)
        self.assertGreater(len(r["evidence"]), 5)
        self.assertTrue(r["capability_trace"]["no_fabricated_scores"])

    def test_02_injected_conflict_must_be_located_in_real_file(self):
        with open(os.path.join(self.input_dir, "s2.md"), "a", encoding="utf-8") as fh:
            fh.write("\nHowever, accuracy failed to improve significantly and contradicts the claim.\n")
        self.run_facts()
        with open(os.path.join(self.output, "result.json"), encoding="utf-8") as fh:
            r = json.load(fh)
        hits = [c for c in r["conflicting_evidence"] if "contradicts" in c["claim"]]
        self.assertTrue(hits, "injected conflicting sentence must be detected")
        self.assertEqual(hits[0]["locator"]["file"], "s2.md")
        self.assertIn("line", hits[0]["locator"])

    def test_03_auditor_rejects_no_prior_work_claim(self):
        self.run_facts()
        r = self.load_result()
        r["result"]["problem_definition"]["testable_statement"] = "尚无人研究该问题"
        with open(os.path.join(self.output, "result.json"), "w", encoding="utf-8") as fh:
            json.dump(r, fh, ensure_ascii=False)
        self.assertEqual(self.run_audit().returncode, 2)
        checks = [i["check"] for i in self.load_validation()["issues"]]
        self.assertIn("banned_claims_absent", checks)

    def test_04_auditor_rejects_empty_feasibility_slogan(self):
        self.run_facts()
        r = self.load_result()
        r["result"]["feasibility_assessment"]["conditional_verdict"] = "技术路线可行"
        with open(os.path.join(self.output, "result.json"), "w", encoding="utf-8") as fh:
            json.dump(r, fh, ensure_ascii=False)
        self.assertEqual(self.run_audit().returncode, 2)
        checks = [i["check"] for i in self.load_validation()["issues"]]
        self.assertIn("banned_claims_absent", checks)

    def test_05_empty_corpus_stays_honest_partial(self):
        shutil.rmtree(self.input_dir)
        self.input_dir, self.work, self.output, self.case = make_fixture(self.base, with_sources=False)
        self.assertEqual(self.run_facts().returncode, 0)
        r = self.load_result()
        self.assertEqual(r["status"], "partial")
        self.assertTrue(r["data_quality"]["insufficient_corpus"])
        self.assertIn("insufficient", r["result"]["feasibility_assessment"]["conditional_verdict"])

    def test_06_auditor_rejects_fabricated_locator(self):
        self.run_facts()
        r = self.load_result()
        r["result"]["problem_definition"]["locator"] = {"file": "ghost_paper.pdf", "page": 3}
        with open(os.path.join(self.output, "result.json"), "w", encoding="utf-8") as fh:
            json.dump(r, fh, ensure_ascii=False)
        self.assertEqual(self.run_audit().returncode, 2)
        checks = [i["check"] for i in self.load_validation()["issues"]]
        self.assertIn("locators_point_to_real_files", checks)

    def test_07_missing_conflict_registration_is_reported(self):
        with open(os.path.join(self.input_dir, "s6.txt"), "w", encoding="utf-8") as fh:
            fh.write("However, the results failed to improve and contradict prior findings.\n")
        self.run_facts()
        r = self.load_result()
        r["conflicting_evidence"] = []
        r["six_contents"]["conflicting_evidence"]["items"] = []
        r["result"]["novelty_assessment"]["conflicting_evidence"] = []
        with open(os.path.join(self.output, "result.json"), "w", encoding="utf-8") as fh:
            json.dump(r, fh, ensure_ascii=False)
        self.assertEqual(self.run_audit().returncode, 2)
        checks = [i["check"] for i in self.load_validation()["issues"]]
        self.assertIn("conflicting_evidence_registered", checks)

    def test_08_pdf_and_xlsx_parsed_with_locators(self):
        import zlib
        content = b"BT /F1 12 Tf (Domain adaptation for clinical screening failed under label noise) Tj ET"
        pdf = (b"%PDF-1.4\n1 0 obj\n<< /Length " + str(len(content)).encode("ascii") +
               b" >>\nstream\n" + content + b"\nendstream\nendobj\n%%EOF\n")
        with open(os.path.join(self.input_dir, "paper.pdf"), "wb") as fh:
            fh.write(pdf)
        NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        with zipfile.ZipFile(os.path.join(self.input_dir, "book.xlsx"), "w") as zf:
            zf.writestr("[Content_Types].xml", "<Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\"/>")
            zf.writestr("xl/workbook.xml", "<workbook xmlns=\"%s\" xmlns:r=\"%s\"><sheets>"
                        "<sheet name=\"Results\" sheetId=\"1\" r:id=\"rId1\"/></sheets></workbook>" % (NS, R))
            zf.writestr("xl/_rels/workbook.xml.rels", "<Relationships xmlns=\"http://schemas.openxmlformats.org/package/2006/relationships\">"
                        "<Relationship Id=\"rId1\" Target=\"worksheets/sheet1.xml\"/></Relationships>")
            zf.writestr("xl/worksheets/sheet1.xml", "<worksheet xmlns=\"%s\"><sheetData><row r=\"2\">"
                        "<c r=\"A2\"><v>domain adaptation accuracy</v></c></row></sheetData></worksheet>" % NS)
        self.run_facts()
        with open(os.path.join(self.work, "facts.json"), encoding="utf-8") as fh:
            facts = json.load(fh)
        files = {s["file"]: s for s in facts["sources"]}
        self.assertIn("paper.pdf", files)
        self.assertIn("book.xlsx", files)
        self.assertIn("page", files["paper.pdf"]["records"][0]["locator"])
        self.assertEqual(files["book.xlsx"]["records"][0]["locator"]["sheet"], "Results")
        self.assertEqual(self.run_audit().returncode, 0)

    def test_09_custom_contract_fields_are_filled(self):
        self.run_facts()
        r = self.load_result()
        self.assertIn("review_matrix", r)
        self.assertIsInstance(r["review_matrix"], dict)
        self.assertTrue(r["review_matrix"])

    def test_10_problem_five_elements_and_locator(self):
        self.run_facts()
        p = self.load_result()["result"]["problem_definition"]
        for k in ("research_object", "key_variables", "comparison_baseline",
                  "expected_conclusion", "falsifiable_condition"):
            self.assertIn(k, p)
        self.assertTrue(hasattr(p, "get"))
        self.assertIn("file", p["locator"])

    def test_11_verify_output_check(self):
        self.run_facts()
        self.assertEqual(self.run_audit().returncode, 0)
        v = run_cmd(AUDIT, "verify-output", "--case", os.path.join(self.input_dir, "case.json"),
                    "--output", self.output)
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)

    def test_12_deterministic_rerun(self):
        self.run_facts()
        first = open(os.path.join(self.output, "result.json"), encoding="utf-8").read()
        self.run_facts()
        second = open(os.path.join(self.output, "result.json"), encoding="utf-8").read()
        self.assertEqual(first, second)


if __name__ == "__main__":
    unittest.main(verbosity=2)
