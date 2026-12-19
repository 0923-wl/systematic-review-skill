#!/usr/bin/env python3
"""Regression tests for the interpretation skill. Run: python3 tests/test_interp.py"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BOOTSTRAP = os.path.join(ROOT, "scripts", "interp_bootstrap.py")
AUDIT = os.path.join(ROOT, "scripts", "interp_audit.py")


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)


class InterpretationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="interp-test-")
        self.input_dir = os.path.join(self.tmp, "input")
        self.work = os.path.join(self.tmp, "work")
        self.output = os.path.join(self.tmp, "output")
        os.makedirs(self.input_dir)
        write_json(os.path.join(self.input_dir, "case.json"), {
            "case_id": "test-case-001",
            "goal": "test trend and anomaly",
            "output_contract": {"fields": ["case_id", "status", "result", "evidence", "uncertainty"]},
        })
        with open(os.path.join(self.input_dir, "task.md"), "w", encoding="utf-8") as fh:
            fh.write("Interpret the readings.\n")
        with open(os.path.join(self.input_dir, "readings.csv"), "w", encoding="utf-8") as fh:
            fh.write("time,batch,OD600\n")
            for i in range(1, 13):
                val = 0.20 + 0.005 * i
                if i == 8:
                    val = 0.95
                fh.write("%d,%s,%.3f\n" % (i, "B1" if i % 2 else "B2", val))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_bootstrap(self):
        cmd = [sys.executable, BOOTSTRAP,
               "--case", os.path.join(self.input_dir, "case.json"),
               "--input-dir", self.input_dir,
               "--work", self.work, "--output", self.output]
        return subprocess.run(cmd, capture_output=True, text=True)

    def run_audit(self):
        cmd = [sys.executable, AUDIT, "audit",
               "--case", os.path.join(self.input_dir, "case.json"),
               "--result", os.path.join(self.output, "result.json"),
               "--work", self.work, "--output", self.output]
        return subprocess.run(cmd, capture_output=True, text=True)

    def test_01_bootstrap_creates_contract_complete_result(self):
        proc = self.run_bootstrap()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        result = json.load(open(os.path.join(self.output, "result.json"), encoding="utf-8"))
        self.assertEqual(result["case_id"], "test-case-001")
        self.assertEqual(result["status"], "partial")
        self.assertIn("result", result)
        self.assertIn("uncertainty", result)
        self.assertTrue(result["five_segments"]["trend"])
        self.assertTrue(result["five_segments"]["possible_causes"])

    def test_02_anomaly_is_detected_at_real_row(self):
        self.run_bootstrap()
        result = json.load(open(os.path.join(self.output, "result.json"), encoding="utf-8"))
        anomalies = result["five_segments"]["anomaly_points"]
        self.assertTrue(anomalies)
        self.assertTrue(any(a["object"]["row"] == 9 for a in anomalies),
                        "injected anomaly at CSV row 9 must be located")

    def test_03_audit_passes_bootstrap_output(self):
        self.run_bootstrap()
        proc = self.run_audit()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        validation = json.load(open(os.path.join(self.output, "validation.json"), encoding="utf-8"))
        self.assertTrue(validation["ok"], validation["issues"])

    def test_04_audit_rejects_placeholder_verification(self):
        self.run_bootstrap()
        result_path = os.path.join(self.output, "result.json")
        result = json.load(open(result_path, encoding="utf-8"))
        result["five_segments"]["verification_steps"][0]["checks"][0]["action"] = "检查数据质量"
        write_json(result_path, result)
        proc = self.run_audit()
        self.assertEqual(proc.returncode, 2)
        validation = json.load(open(os.path.join(self.output, "validation.json"), encoding="utf-8"))
        self.assertFalse(validation["ok"])
        self.assertTrue(any(c["check"] == "verification_steps_executable"
                            for c in validation["issues"]))

    def test_05_verify_output_checks_contract(self):
        self.run_bootstrap()
        cmd = [sys.executable, AUDIT, "verify-output",
               "--case", os.path.join(self.input_dir, "case.json"),
               "--output", self.output]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        check = json.load(open(os.path.join(self.output, "output-check.json"), encoding="utf-8"))
        self.assertTrue(check["ok"], check["issues"])

    def test_06_xlsx_is_read_without_external_dependency(self):
        # Minimal XLSX built with stdlib only, to prove no openpyxl dependency.
        import zipfile
        xlsx = os.path.join(self.input_dir, "book.xlsx")
        with zipfile.ZipFile(xlsx, "w") as zf:
            zf.writestr("[Content_Types].xml",
                        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
            zf.writestr("xl/workbook.xml",
                        '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
                        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
                        '<sheets><sheet name="S1" sheetId="1" r:id="rId1"/></sheets></workbook>')
            zf.writestr("xl/_rels/workbook.xml.rels",
                        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                        '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
            rows = "".join('<row r="%d"><c r="A%d" t="inlineStr"><is><t>v%d</t></is></c>'
                           '<c r="B%d"><v>%d</v></c></row>' % (i, i, i, i, i * 10)
                           for i in range(1, 9))
            zf.writestr("xl/worksheets/sheet1.xml",
                        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                        '<sheetData>%s</sheetData></worksheet>' % rows)
        proc = self.run_bootstrap()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        analysis = json.load(open(os.path.join(self.work, "analysis.json"), encoding="utf-8"))
        self.assertTrue(any(t["file"] == xlsx and t["sheet"] == "S1" for t in analysis["tables"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
