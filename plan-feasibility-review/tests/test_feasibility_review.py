#!/usr/bin/env python3
"""Regression tests for the feasibility-review Skill (stdlib unittest)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import feasibility_review as F  # noqa: E402


def sample_case():
    return {
        "case_id": "test-case",
        "goal": "Effect of temperature on conductivity",
        "constraints": {"max_cost": 5000, "max_time_h": 80},
        "resources": {
            "furnace": {"status": "已具备", "model": "F1", "duration_h": 4, "cost": 400},
            "microscope": {"status": "可外协", "duration_h": 3, "cost": 600},
            "new_device": {"status": "需采购", "duration_h": 2, "cost": 200},
            "broken_device": {"status": "不具备", "duration_h": 2, "cost": 200},
        },
        "parameter_domains": {
            "temp": {"unit": "C", "min": 80, "max": 150, "source": "手册", "allowed": [80, 100, 120, 150]},
        },
        "required_controls": ["blank", "positive"],
        "samples": {"source": "自建", "count": 15, "storage": "干燥"},
        "ethics": {"status": "not_applicable"},
        "confirmations": {"safety": {"status": "needs_confirmation"}},
        "candidate_plans": [
            {
                "id": "v-good",
                "hypothesis": "Higher temperature within domain increases conductivity.",
                "variables": [
                    {"name": "temp", "kind": "independent", "operational_definition": "炉温", "measurement": "热电偶"},
                    {"name": "conductivity", "kind": "dependent", "operational_definition": "电导率", "measurement": "四探针"},
                ],
                "controls": [
                    {"type": "blank", "purpose": "排除基线"},
                    {"type": "positive", "purpose": "验证链路"},
                ],
                "steps": [
                    {"name": "退火", "equipment_id": "furnace", "duration_h": 4, "cost": 400},
                    {"name": "表征", "equipment_id": "microscope", "duration_h": 3, "cost": 600},
                ],
                "parameters": [{"name": "temp", "value": 120, "unit": "C", "source": "手册"}],
                "risks": [
                    {"failure_mode": "批次差异", "criterion": "CV>15%", "action": "增加重复",
                     "downgrade_path": "合并分析", "alternative": "换供应商", "escalation": "转专家"},
                ],
                "samples": {"source": "自建", "count": 15, "storage": "干燥"},
                "ethics": {"status": "not_applicable"},
            },
            {
                "id": "v-bad",
                "hypothesis": "",
                "variables": [],
                "controls": [{"type": "blank"}],
                "steps": [
                    {"name": "退火", "equipment_id": "broken_device", "duration_h": 2, "cost": 200},
                    {"name": "无设备", "equipment_id": "", "duration_h": 100, "cost": 9000},
                ],
                "parameters": [{"name": "temp", "value": 200, "unit": "C", "source": ""}],
                "risks": [{"failure_mode": "无信号"}],
                "samples": {},
                "ethics": {"status": "needs_confirmation", "approval_level": "", "required_materials": "", "lead_time": ""},
            },
        ],
        "output_contract": {"fields": ["case_id", "status", "review", "verdict", "conditions", "evidence", "uncertainty"]},
    }


class FeasibilityReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.case_path = self.tmp / "case.json"
        self.case_path.write_text(json.dumps(sample_case(), ensure_ascii=False), encoding="utf-8")
        self.case = F.normalize_case(sample_case(), self.case_path)

    def run_all(self):
        work, out = self.tmp / "work", self.tmp / "out"
        F.cmd_all(type("A", (), {"case": str(self.case_path), "work": str(work),
                                 "output": str(out), "task": None, "plan": None})())
        return out

    def test_four_resource_states_distinguished(self):
        plan = F.all_plans(self.case)[0]
        # add steps that reference every resource state in the contract
        plan["steps"] = [
            {"name": "s1", "equipment_id": "furnace", "duration_h": 1, "cost": 1},
            {"name": "s2", "equipment_id": "microscope", "duration_h": 1, "cost": 1},
            {"name": "s3", "equipment_id": "new_device", "duration_h": 1, "cost": 1},
            {"name": "s4", "equipment_id": "broken_device", "duration_h": 1, "cost": 1},
        ]
        recon = {r["item"]: r["status"] for r in F.reconcile_resources(plan, self.case)}
        self.assertEqual(recon["furnace"], F.RES_AVAILABLE)
        self.assertEqual(recon["microscope"], F.RES_OUTSOURCE)
        self.assertEqual(recon["new_device"], F.RES_PROCURE)
        self.assertIn(recon["broken_device"], (F.RES_UNAVAILABLE, F.NEEDS_CONFIRM))

    def test_procure_is_condition_not_blocker(self):
        plan = F.all_plans(self.case)[0]
        review = F.review_plan(plan, self.case)
        e2 = next(i for i in review["checklist"] if i["id"] == "E2")
        self.assertNotEqual(e2["verdict"], F.NOT_SATISFIED,
                            "需采购 must not be reported as a hard blocker")

    def test_unavailable_is_blocker(self):
        plan = F.all_plans(self.case)[1]
        review = F.review_plan(plan, self.case)
        e2 = next(i for i in review["checklist"] if i["id"] == "E2")
        self.assertEqual(e2["verdict"], F.NOT_SATISFIED)

    def test_not_written_is_not_satisfied(self):
        plan = F.all_plans(self.case)[1]
        review = F.review_plan(plan, self.case)
        h1 = next(i for i in review["checklist"] if i["id"] == "H1")
        self.assertEqual(h1["verdict"], F.NOT_STATED, "empty hypothesis must be not_stated")
        p1 = next(i for i in review["checklist"] if i["id"] == "P1")
        self.assertEqual(p1["verdict"], F.NEEDS_CONFIRM, "parameter without source must not be satisfied")

    def test_domain_bound_check(self):
        plan = F.all_plans(self.case)[1]
        self.assertTrue(F._has_out_of_range(plan, self.case))
        self.assertIn("temp=200>max 150", F._domain_violations(plan, self.case))

    def test_arithmetic_recompute(self):
        plan = F.all_plans(self.case)[0]
        est = F.estimate_time_sample(plan, self.case)
        self.assertEqual(est["total_cost"], 1000.0)
        self.assertEqual(est["total_hours"], 7.0)
        self.assertTrue(est["arithmetic"]["consistent"])

    def test_arithmetic_mismatch_detected(self):
        plan = F.all_plans(self.case)[0]
        plan["declared_total_cost"] = 9999
        est = F.estimate_time_sample(plan, self.case)
        self.assertFalse(est["arithmetic"]["consistent"])

    def test_ethics_word_boundary_no_false_positive(self):
        plan = F.all_plans(self.case)[0]
        ep = F.ethics_path(plan, self.case)
        self.assertFalse(ep["indicators"]["animal"], "'rat' inside 'temperature' must not match animal")

    def test_ethics_regulated_object_detected(self):
        plan = F.all_plans(self.case)[0]
        plan["ethics"] = {"status": "pending", "approval_level": "IBC-II",
                          "required_materials": "申请表", "lead_time": "2周",
                          "note": "涉及人体样本"}
        ep = F.ethics_path(plan, self.case)
        self.assertTrue(ep["indicators"]["human_sample"])
        self.assertEqual(ep["verdict"], F.NEEDS_CONFIRM)

    def test_executable_verdict_has_conditions(self):
        plan = F.all_plans(self.case)[0]
        review = F.review_plan(plan, self.case)
        vd = F.decide_verdict(review)
        self.assertIn(vd["decision"], ("feasible", "conditional", "blocked"))
        self.assertTrue(vd["rationale"])
        if vd["decision"] == "conditional":
            self.assertTrue(len(vd["conditions"]) > 0)

    def test_plan_comparison_ranking(self):
        out = self.run_all()
        comp = json.loads((out / "comparison.json").read_text(encoding="utf-8"))["comparison"]
        order = {"feasible": 0, "conditional": 1, "blocked": 2, "infeasible": 3}
        decisions = [order[c["decision"]] for c in comp]
        self.assertEqual(decisions, sorted(decisions), "comparison must be ranked best-first")
        self.assertLess(order[comp[0]["decision"]], order[comp[-1]["decision"]])

    def run_all_work(self):
        return self.tmp / "work"

    def test_output_contract_preserved(self):
        out = self.run_all()
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(result["case_id"], "test-case")
        for f in ("case_id", "status", "review", "verdict", "conditions", "evidence", "uncertainty"):
            self.assertIn(f, result, f"output_contract field missing: {f}")
        self.assertTrue(json.loads((out / "output-check.json").read_text(encoding="utf-8"))["ok"])

    def test_all_deliverables_exist(self):
        out = self.run_all()
        for fname in ("result.json", "review.json", "verdict.json", "comparison.json",
                      "resource_reconciliation.json", "time_sample.json",
                      "risk_contingency.json", "ethics_safety.json", "output-check.json"):
            self.assertTrue((out / fname).exists(), f"missing deliverable: {fname}")

    # ---- v2 improvements: evidence grounding, executable conclusion, completeness ----
    def test_evidence_grounded_to_verbatim_source(self):
        plan = F.all_plans(self.case)[0]
        review = F.review_plan(plan, self.case)
        items = review["checklist"]
        # Most judgements must carry a verbatim quote from the actual input.
        self.assertGreater(sum(1 for i in items if i.get("evidence_quote")), len(items) // 2)
        h1 = next(i for i in items if i["id"] == "H1")
        self.assertIn("plan.hypothesis", h1["evidence_quote"])
        self.assertTrue(h1.get("verifiable"))
        self.assertTrue(h1.get("evidence_locator"))

    def test_evidence_coverage_reported(self):
        review = F.review_plan(F.all_plans(self.case)[0], self.case)
        cov = review["evidence_coverage"]
        self.assertEqual(cov["total"], len(review["checklist"]))
        self.assertGreater(cov["verifiable"], 0)

    def test_readout_criteria_check_present(self):
        plan = F.all_plans(self.case)[1]  # no readout criteria
        review = F.review_plan(plan, self.case)
        j1 = next(i for i in review["checklist"] if i["id"] == "J1")
        self.assertEqual(j1["verdict"], F.NOT_STATED, "missing readout must not be satisfied")

    def test_top_level_decision_and_recommendation(self):
        out = self.run_all()
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        self.assertIn("decision", result)
        self.assertEqual(result["decision"], result["verdict"]["decision"])
        self.assertEqual(result["feasibility"], result["verdict"]["decision"])
        self.assertTrue(result["recommended_plan"])
        self.assertTrue(result["plan_comparison"])
        self.assertTrue(len(result["rejection_reasons"]) >= 1)

    def test_change_records_are_honest(self):
        out = self.run_all()
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        changes = result["changes"]
        self.assertTrue(changes)
        self.assertTrue(all({"step", "action", "result"} <= set(c) for c in changes))

    def test_verify_rejects_missing_grounding(self):
        out = self.run_all()
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        result["decision"] = "WRONG"
        (out / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        F.cmd_verify_output(type("A", (), {"output": str(out), "case": str(self.case_path)})())
        check = json.loads((out / "output-check.json").read_text(encoding="utf-8"))
        self.assertFalse(check["ok"])

    # ---- v3 high-score pattern tests ----
    def test_hard_constraint_ledger_signed_margin(self):
        plan = F.all_plans(self.case)[0]
        led = F.constraint_ledger(plan, self.case)
        rows = {r["name"]: r for r in led["rows"]}
        self.assertIn("max_cost", rows)
        self.assertEqual(rows["max_cost"]["decision"], "pass")
        self.assertGreater(rows["max_cost"]["signed_margin"], 0)
        self.assertEqual(rows["max_cost"]["unit"], "currency")
        self.assertTrue(all({"computed_value", "limit", "unit", "signed_margin",
                             "decision", "source"} <= set(r) for r in led["rows"]))

    def test_hard_threshold_failure_blocks(self):
        c = sample_case()
        c["constraints"] = {"max_cost": 10}  # impossible budget
        case = F.normalize_case(c)
        plan = F.all_plans(case)[0]
        review = F.review_plan(plan, case)
        vd = F.decide_verdict(review)
        self.assertEqual(vd["decision"], "blocked")
        self.assertIn("max_cost", vd["failed_hard_thresholds"])
        self.assertIsNotNone(vd["infeasibility_witness"])
        self.assertIn("failed_constraints", vd["infeasibility_witness"])

    def test_sample_accounting_separates_readings(self):
        c = sample_case()
        c["candidate_plans"][0]["samples"] = {
            "source": "自建", "count": 18, "storage": "干燥",
            "groups": 2, "per_group": 8, "technical_readings": 3,
        }
        case = F.normalize_case(c)
        sa = F.sample_accounting(F.all_plans(case)[0], case)
        self.assertEqual(sa["groups"], 2)
        self.assertEqual(sa["independent_n"], 18)  # 2*8 + 2 controls
        self.assertEqual(sa["technical_readings"], 3)
        self.assertEqual(sa["total_readings"], 54)

    def test_confirmation_binding_to_steps(self):
        plan = F.all_plans(self.case)[0]
        cb = F.bind_confirmations(plan, self.case)
        self.assertIn("safety", cb["rows"][0]["id"] if cb["rows"] else "")
        self.assertTrue(all({"id", "status", "affected_steps", "clearance_condition",
                             "executable"} <= set(r) for r in cb["rows"]))

    def test_evidence_ledger_kinds(self):
        review = F.review_plan(F.all_plans(self.case)[0], self.case)
        el = F.evidence_ledger(F.all_plans(self.case)[0], self.case, review)
        kinds = {r["kind"] for r in el["rows"]}
        self.assertIn("source_fact", kinds)
        self.assertIn("calculation", kinds)
        self.assertTrue(all({"evidence_id", "source_id", "path_locator", "quote",
                             "kind", "extraction_uncertainty"} <= set(r) for r in el["rows"]))

    def test_v3_deliverables_and_contract(self):
        out = self.run_all()
        for fname in ("hard_constraint_ledger.json", "sample_accounting.json",
                      "confirmation_bindings.json", "evidence_ledger.json"):
            self.assertTrue((out / fname).exists(), f"missing {fname}")
        result = json.loads((out / "result.json").read_text(encoding="utf-8"))
        for key in ("hard_constraint_ledger", "sample_accounting",
                    "confirmation_bindings", "evidence_ledger", "infeasibility_witness",
                    "recommendation_rationale"):
            self.assertIn(key, result, f"missing result field {key}")


if __name__ == "__main__":
    unittest.main(verbosity=2)
