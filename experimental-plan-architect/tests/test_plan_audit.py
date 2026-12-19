#!/usr/bin/env python3
"""Regression tests for plan_audit.py. Run with unittest discovery."""

from __future__ import annotations

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "plan_audit.py"
BOOTSTRAP = ROOT / "scripts" / "plan_bootstrap.py"
EXAMPLES = ROOT / "examples"


class AuditTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.work = self.root / "work"
        self.output = self.root / "output"
        self.work.mkdir()
        self.case = json.loads((EXAMPLES / "case.example.json").read_text(encoding="utf-8"))
        self.plan = json.loads((EXAMPLES / "plan.example.json").read_text(encoding="utf-8"))
        self.evidence = json.loads((EXAMPLES / "evidence.json").read_text(encoding="utf-8"))
        (self.work / "evidence.json").write_text(json.dumps(self.evidence, ensure_ascii=False), encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write_inputs(self, case=None, plan=None):
        case_path = self.root / "case.json"
        plan_path = self.root / "plan.json"
        case_path.write_text(json.dumps(case or self.case, ensure_ascii=False), encoding="utf-8")
        plan_path.write_text(json.dumps(plan or self.plan, ensure_ascii=False), encoding="utf-8")
        return case_path, plan_path

    def run_cmd(self, *args):
        return subprocess.run(
            [sys.executable, str(SCRIPT), *map(str, args)],
            capture_output=True, text=True, encoding="utf-8",
        )

    def audit(self, case=None, plan=None):
        case_path, plan_path = self.write_inputs(case, plan)
        proc = self.run_cmd(
            "audit", "--case", case_path, "--plan", plan_path,
            "--work", self.work, "--output", self.output,
        )
        audit = json.loads((self.output / "audit.json").read_text(encoding="utf-8"))
        return proc, audit

    def issues(self, audit):
        return [i["check"] for i in audit["generated"]["issues"]]

    def test_valid_example_passes(self):
        proc, audit = self.audit()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(audit["summary"]["issues"], 0)
        result = json.loads((self.output / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(result["status"], "complete")
        self.assertEqual(result["case_id"], "example-plan-001")
        self.assertIn("uncertainty", result)

    def test_cost_arithmetic_is_detected(self):
        plan = copy.deepcopy(self.plan)
        plan["total_cost"] = 99999
        proc, audit = self.audit(plan=plan)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("cost_arithmetic", self.issues(audit))

    def test_out_of_domain_parameter_is_detected(self):
        plan = copy.deepcopy(self.plan)
        plan["parameters"][0]["value"] = 200
        _, audit = self.audit(plan=plan)
        self.assertIn("domain", self.issues(audit))

    def test_missing_required_control_is_detected(self):
        plan = copy.deepcopy(self.plan)
        plan["controls"] = [c for c in plan["controls"] if control_type(c) != "positive"]
        _, audit = self.audit(plan=plan)
        self.assertIn("control", self.issues(audit))

    def test_capacity_conflict_is_detected(self):
        plan = copy.deepcopy(self.plan)
        plan["schedule"][3]["start_h"] = 7
        plan["schedule"][3]["end_h"] = 8
        plan["schedule"][3]["resource_id"] = "sem"
        _, audit = self.audit(plan=plan)
        self.assertIn("capacity", self.issues(audit))

    def test_verify_output_contract(self):
        self.audit()
        case_path = self.root / "case.json"
        case_path.write_text(json.dumps(self.case, ensure_ascii=False), encoding="utf-8")
        proc = self.run_cmd("verify-output", "--output", self.output, "--case", case_path)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        report = json.loads((self.output / "output-check.json").read_text(encoding="utf-8"))
        self.assertTrue(report["ok"])

    def test_bootstrap_creates_resource_bound_plan(self):
        case_path = self.root / "case.json"
        case_path.write_text(json.dumps(self.case, ensure_ascii=False), encoding="utf-8")
        proc = subprocess.run(
            [sys.executable, str(BOOTSTRAP), "--case", str(case_path), "--work", str(self.work)],
            capture_output=True, text=True, encoding="utf-8",
        )
        self.assertEqual(proc.returncode, 0, proc.stderr)
        plan = json.loads((self.work / "plan.json").read_text(encoding="utf-8"))
        self.assertEqual(len(plan["steps"]), 5)
        self.assertEqual(plan["total_cost"], 2000)
        self.assertEqual(plan["total_duration_h"], 14)
        self.assertTrue(plan["hard_threshold_report"])
        self.assertTrue(plan["quality_gates"])

    def test_finite_domain_revision(self):
        case_path = self.root / "case.json"
        case_path.write_text(json.dumps(self.case, ensure_ascii=False), encoding="utf-8")
        proc = self.run_cmd("revise", "--case", case_path, "--work", self.work)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        report = json.loads((self.work / "revisions.json").read_text(encoding="utf-8"))
        self.assertGreater(report["feasible_count"], 0)
        revised = report["revisions"][0]
        self.assertEqual(revised["status"], "revised")
        self.assertLessEqual(float(revised["parameters"]["temperature"]), 150)


def control_type(control):
    return str(control.get("type", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)
