#!/usr/bin/env python3
"""Regression tests for the v4 fact layer and evidence-chain validator."""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FACTS = os.path.join(ROOT, "scripts", "interp_facts.py")
VALIDATE = os.path.join(ROOT, "scripts", "interp_validate.py")


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)


def complete_result(case_id="test-case-001", file_name="readings.csv"):
    loc = {"file": file_name, "sheet": "table", "column": "OD600", "row": 9}
    cause = {
        "id": "cause-1", "label": "第 9 行对应批次通道漂移",
        "evidence_strength": "moderate",
        "support_evidence": [{"claim": "第 9 行稳健 z 超阈值", "locator": loc}],
        "refuting_evidence": [{"claim": "同批次其余行正常", "locator": loc}],
        "correlation_not_causation": "需核对当日通道日志方可判定因果",
        "testability": "high", "status": "candidate_needs_verification",
    }
    five = {
        "trend": [{"claim": "OD600 缓升", "interval": {"start_row": 2, "end_row": 13},
                   "baseline": {"median": 0.22, "method": "median"},
                   "fit": {"method": "OLS", "slope_per_step": 0.005, "r2": 0.9},
                   "threshold": {"robust_z": 3.5, "iqr_k": 1.5}, "locator": loc}],
        "anomaly_points": [{"object": dict(loc, batch_or_channel={"batch": "B1"}),
                            "degree": {"robust_z": 5.1, "relative_deviation": 3.2},
                            "threshold": {"robust_z": 3.5, "iqr_k": 1.5}, "locator": loc}],
        "possible_causes": [cause],
        "verification_steps": [{"id": "v1", "action": "回查 readings.csv 第 9 行原始采集记录并核对当日通道日志",
                                "target": loc, "expected": "若日志显示换液则支持该候选", "priority": "high"}],
        "followup_experiments": [{"id": "f1", "change": "同批次加做 3 个平行空白对照",
                                  "addresses": ["cause-1"], "expected": "分离通道漂移与样本效应"}],
    }
    return {
        "case_id": case_id, "status": "partial", "valid": True,
        "result": five, "interpretation": five, "five_segments": five,
        "evidence": [{"source": file_name, "locator": loc,
                      "claim": "原始读数与稳健统计", "kind": "E1+E2", "version": "as-provided"}],
        "six_elements": {k: {"status": "provided", "locator": loc} for k in (
            "hypothesis_and_variables", "controls", "equipment_and_material_batches",
            "time_and_cost", "parameter_ranges", "risk_and_anomaly")},
        "data_quality": {"missing_values": [], "unit_conflict": [],
                         "insufficient_replicates": [], "control_missing": False,
                         "saturation_or_range": [], "conflicts": []},
        "thresholds": {"source": "default_rule", "mad_z": 3.5, "iqr_k": 1.5},
        "uncertainty": {"unresolved": [], "assumptions": ["E1/E2/E3/E4 分级"],
                        "needs_confirmation": ["通道日志"], "conflicts": []},
        "changes": [], "routing": {"status": "partial", "reason": "需核对通道日志"},
    }


class InterpretationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="interp-v4-")
        self.input = os.path.join(self.tmp, "input")
        self.work = os.path.join(self.tmp, "work")
        self.output = os.path.join(self.tmp, "output")
        os.makedirs(self.input)
        self.case_path = os.path.join(self.input, "case.json")
        self.case = {
            "case_id": "test-case-001", "goal": "judge readings",
            "controls": {"type": "blank"},
            "output_contract": {"fields": ["case_id", "status", "result", "evidence", "uncertainty"]},
        }
        write_json(self.case_path, self.case)
        open(os.path.join(self.input, "task.md"), "w", encoding="utf-8").write("Interpret readings.\n")
        with open(os.path.join(self.input, "readings.csv"), "w", encoding="utf-8") as fh:
            fh.write("time,batch,OD600\n")
            for k in range(1, 13):
                val = 0.95 if k == 8 else 0.20 + 0.005 * k
                fh.write("%d,%s,%.3f\n" % (k, "B1" if k % 2 else "B2", val))
        open(os.path.join(self.input, "notes.txt"), "w", encoding="utf-8").write("channel log\n")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_facts(self):
        return subprocess.run(
            [sys.executable, FACTS, "--case", self.case_path, "--input-dir", self.input,
             "--work", self.work, "--output", self.output],
            capture_output=True, text=True)

    def run_audit(self):
        return subprocess.run(
            [sys.executable, VALIDATE, "audit", "--case", self.case_path,
             "--result", os.path.join(self.output, "result.json"),
             "--work", self.work, "--output", self.output],
            capture_output=True, text=True)

    def test_01_bootstrap_creates_contract_complete_partial_result(self):
        p = self.run_facts()
        self.assertEqual(p.returncode, 0, p.stderr)
        r = json.load(open(os.path.join(self.output, "result.json"), encoding="utf-8"))
        self.assertEqual(r["case_id"], "test-case-001")
        self.assertEqual(r["status"], "partial")
        for f in self.case["output_contract"]["fields"]:
            self.assertIn(f, r)
        self.assertTrue(r["result"])
        self.assertEqual(set(r["result"]), set(r["five_segments"]))

    def test_02_facts_contain_capability_trace_and_leads_not_conclusions(self):
        p = self.run_facts()
        self.assertEqual(p.returncode, 0, p.stderr)
        f = json.load(open(os.path.join(self.work, "facts.json"), encoding="utf-8"))
        self.assertTrue(f["capability_trace"]["robust_dual_threshold"]["enabled"])
        self.assertTrue(f["trend_facts"])
        self.assertTrue(f["testable_leads"])
        for lead in f["testable_leads"]:
            self.assertEqual(lead["status"], "lead_not_conclusion")
        self.assertTrue(any(u["file"].endswith("notes.txt")
                            for u in f["input_summary"]["unparsed_materials"]))

    def test_03_injected_anomaly_hits_real_csv_row_9(self):
        p = self.run_facts()
        self.assertEqual(p.returncode, 0, p.stderr)
        f = json.load(open(os.path.join(self.work, "facts.json"), encoding="utf-8"))
        rows = [a["row"] for c in f["anomaly_facts"] for a in c["anomalies"]]
        self.assertIn(9, rows)

    def test_04_complete_scientific_result_passes_audit_and_verify(self):
        self.run_facts()
        write_json(os.path.join(self.output, "result.json"), complete_result())
        a = self.run_audit()
        self.assertEqual(a.returncode, 0, a.stdout + a.stderr)
        v = subprocess.run([sys.executable, VALIDATE, "verify-output",
                            "--case", self.case_path, "--output", self.output],
                           capture_output=True, text=True)
        self.assertEqual(v.returncode, 0, v.stdout + v.stderr)
        ok = json.load(open(os.path.join(self.output, "output-check.json"), encoding="utf-8"))
        self.assertTrue(ok["ok"])

    def test_05_audit_rejects_placeholder_verification(self):
        self.run_facts()
        r = complete_result()
        r["five_segments"]["verification_steps"][0]["action"] = "检查数据质量"
        r["result"] = r["five_segments"]
        write_json(os.path.join(self.output, "result.json"), r)
        a = self.run_audit()
        self.assertNotEqual(a.returncode, 0)
        val = json.load(open(os.path.join(self.output, "validation.json"), encoding="utf-8"))
        self.assertIn("verification_executable", [i["check"] for i in val["issues"]])

    def test_06_audit_rejects_cause_without_refuting_evidence(self):
        self.run_facts()
        r = complete_result()
        r["five_segments"]["possible_causes"][0]["refuting_evidence"] = []
        r["result"] = r["five_segments"]
        write_json(os.path.join(self.output, "result.json"), r)
        a = self.run_audit()
        self.assertNotEqual(a.returncode, 0)
        val = json.load(open(os.path.join(self.output, "validation.json"), encoding="utf-8"))
        self.assertIn("causes_ranked_with_support_refute", [i["check"] for i in val["issues"]])

    def test_07_grouped_and_paired_data_do_not_crash(self):
        with open(os.path.join(self.input, "paired.csv"), "w", encoding="utf-8") as fh:
            fh.write("split,estimator,accuracy\n")
            for s in range(1, 6):
                fh.write("S%d,A,0.91\n" % s)
                fh.write("S%d,B,0.80\n" % s)
        p = self.run_facts()
        self.assertEqual(p.returncode, 0, p.stderr)
        f = json.load(open(os.path.join(self.work, "facts.json"), encoding="utf-8"))
        self.assertEqual(len(f["paired_comparisons"]), 1)
        c = f["paired_comparisons"][0]
        self.assertEqual(c["n_strata"], 5)
        self.assertEqual(c["direction_consistency"], 1.0)

    def test_08_data_quality_flags_missing_and_replicates(self):
        with open(os.path.join(self.input, "readings.csv"), "a", encoding="utf-8") as fh:
            fh.write("13,B1,\n")
            fh.write("14,SINGLE,0.30\n")
        p = self.run_facts()
        self.assertEqual(p.returncode, 0, p.stderr)
        f = json.load(open(os.path.join(self.work, "facts.json"), encoding="utf-8"))
        dq = f["data_quality"]
        self.assertTrue(dq["missing_values"])
        self.assertTrue(dq["insufficient_replicates"])

    def test_09_xlsx_multisheet_and_aa_column(self):
        ns = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
        path = os.path.join(self.input, "multi.xlsx")
        with zipfile.ZipFile(path, "w") as zf:
            zf.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
            sheets = "".join('<sheet name="S%d" sheetId="%d" r:id="rId%d"/>' % (n, n, n) for n in (1, 2))
            zf.writestr("xl/workbook.xml", '<workbook xmlns="%s" xmlns:r="%s"><sheets>%s</sheets></workbook>' % (ns, rel, sheets))
            rels = "".join('<Relationship Id="rId%d" Target="worksheets/sheet%d.xml"/>' % (n, n) for n in (1, 2))
            zf.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">%s</Relationships>' % rels)
            for n in (1, 2):
                rows = "".join(
                    '<row r="%d"><c r="A%d" t="inlineStr"><is><t>v%d</t></is></c><c r="AA%d"><v>%d</v></c></row>'
                    % (k, k, k, k, k * 3 + n) for k in range(1, 9))
                zf.writestr("xl/worksheets/sheet%d.xml" % n,
                            '<worksheet xmlns="%s"><sheetData>%s</sheetData></worksheet>' % (ns, rows))
        p = self.run_facts()
        self.assertEqual(p.returncode, 0, p.stderr)
        f = json.load(open(os.path.join(self.work, "facts.json"), encoding="utf-8"))
        sheets = {c["sheet"] for c in f["trend_facts"] if c["file"].endswith("multi.xlsx")}
        self.assertEqual(sheets, {"S1", "S2"})
        self.assertTrue(any(c["column"] == "AA" for c in f["trend_facts"]))

    def test_10_audit_rejects_pending_placeholders(self):
        self.run_facts()
        r = complete_result()
        r["five_segments"]["followup_experiments"][0]["status"] = "pending_scientific_judgement"
        r["result"] = r["five_segments"]
        write_json(os.path.join(self.output, "result.json"), r)
        a = self.run_audit()
        self.assertNotEqual(a.returncode, 0)
        val = json.load(open(os.path.join(self.output, "validation.json"), encoding="utf-8"))
        checks = [i["check"] for i in val["issues"]]
        self.assertIn("segment_followup_experiments", checks)


    def test_11_early_skeleton_passes_audit_with_honest_weak_causes(self):
        p = self.run_facts()
        self.assertEqual(p.returncode, 0, p.stderr)
        a = self.run_audit()
        self.assertEqual(a.returncode, 0, a.stdout + a.stderr)
        r = json.load(open(os.path.join(self.output, "result.json"), encoding="utf-8"))
        self.assertEqual(r["status"], "partial")
        self.assertTrue(r["result"]["possible_causes"])
        self.assertTrue(r["result"]["verification_steps"])
        self.assertTrue(r["result"]["followup_experiments"])
        for cause in r["result"]["possible_causes"]:
            self.assertEqual(cause["evidence_strength"], "weak")
            self.assertEqual(cause["status"], "candidate_needs_material_check")
            self.assertTrue(cause["refuting_evidence"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
