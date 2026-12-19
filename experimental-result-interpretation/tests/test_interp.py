#!/usr/bin/env python3
"""Regression tests for the interpretation skill: python3 tests/test_interp.py."""
from __future__ import annotations
import hashlib, json, os, re, shutil, subprocess, sys, tempfile, unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
BOOTSTRAP = os.path.join(SCRIPTS, "interp_bootstrap.py")
AUDIT = os.path.join(SCRIPTS, "interp_audit.py")
EXPECTED_DESC_MD5 = "a22e7602ec9479a1d6fc691329852a59"

# Verbatim status semantics; must equal interp_audit.STATUS_RULE and the docs.
STATUS_RULE_LITERAL = (
    "status=complete：仅当①五段全部非空；②每条数值结论的 `locator` 指向真实存在的文件与行；"
    "③`derivation` 与 `threshold.source` 齐全；④原因候选均带 `caveat` 且强度有序；"
    "⑤`refinement.json` 中所有 `pending_source_read` 槽位已由真实材料补足；"
    "⑥审计 `issues=0` 且 `output-check.json.ok=true`。\n"
    "status=partial：确定性初稿默认值；或上述任一条件未满足。必须写清限制与未决项。\n"
    "status=blocked：输入目录下没有任何可解析的真实数据文件，也无替代数据源。\n"
    "模型只能在补丁中**请求** `complete`；最终状态由脚本闸门决定。")


def write_json(path, obj):
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(obj, fh, ensure_ascii=False, indent=2)


def read_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def read_text(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def read_bytes(path):
    with open(path, "rb") as fh:
        return fh.read()


class InterpretationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="interp-test-")
        self.input_dir = os.path.join(self.tmp, "input")
        self.work = os.path.join(self.tmp, "work")
        self.output = os.path.join(self.tmp, "output")
        os.makedirs(self.input_dir)
        write_json(os.path.join(self.input_dir, "case.json"), {
            "case_id": "test-case-001", "goal": "check trend and anomaly",
            "output_contract": {"fields": ["case_id", "status", "result", "evidence", "uncertainty"]}})
        with open(os.path.join(self.input_dir, "task.md"), "w", encoding="utf-8") as fh:
            fh.write("Interpret the readings.\n")
        with open(os.path.join(self.input_dir, "readings.csv"), "w", encoding="utf-8") as fh:
            fh.write("time,batch,channel,value\n")
            for i in range(1, 13):
                val = 0.20 + 0.005 * i
                if i == 8: val = 0.95
                fh.write("%d,%s,%s,%.3f\n" % (i, "B1" if i % 2 else "B2",
                                              "C1" if i % 3 else "C2", val))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def cmd(self, script, *args):
        return subprocess.run([sys.executable, script] + list(args),
                              capture_output=True, text=True)

    def run_bootstrap(self, output=None):
        return self.cmd(BOOTSTRAP, "--case", os.path.join(self.input_dir, "case.json"),
                        "--input-dir", self.input_dir, "--work", self.work,
                        "--output", output or self.output)

    def run_audit(self):
        return self.cmd(AUDIT, "audit", "--case", os.path.join(self.input_dir, "case.json"),
                        "--result", os.path.join(self.output, "result.json"),
                        "--work", self.work, "--output", self.output)

    def run_refine(self):
        return self.cmd(AUDIT, "refine", "--case", os.path.join(self.input_dir, "case.json"),
                        "--work", self.work, "--output", self.output)

    def full_patch(self, request_complete=False):
        case = os.path.join(self.input_dir, "case.json")
        patch = {}
        if request_complete: patch["status_request"] = "complete"
        patch["six_elements"] = {
            "controls": {"status": "confirmed", "declared": "reference control",
                         "note": "confirmed from real material",
                         "evidence": {"locator": {"file": case, "field": "controls"}, "basis": "E1"}},
            "time_and_cost": {"status": "confirmed", "declared": "single run",
                              "evidence": {"locator": {"file": case, "field": "constraints"},
                                           "basis": "E1"}}}
        return patch

    def test_01_contract_main_field_and_five_segments(self):
        proc = self.run_bootstrap()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        d = read_json(os.path.join(self.output, "result.json"))
        self.assertEqual(d["case_id"], "test-case-001")
        self.assertEqual(d["status"], "partial")
        keys = ("trend", "anomaly_points", "possible_causes", "verification_steps", "followup_experiments")
        self.assertTrue(all(d["result"].get(k) for k in keys))
        self.assertTrue(all(d["five_segments"].get(k) for k in keys))
        self.assertEqual(set(d["result"]["summary"]), {"trend", "anomaly", "cause", "verification", "followup"})
        self.assertTrue(all("[locator:" in v for v in d["result"]["summary"].values()))
        for removed in ("interpretation", "innovation_evidence", "group_comparisons", "data_quality"):
            self.assertNotIn(removed, d)
        self.assertEqual(list(d["uncertainty"]["data_quality"]),
                         ["missing_values", "unit_conflict", "insufficient_replicates",
                          "control_missing", "saturation_or_range", "dimension_missing"])
        self.assertTrue(d["reproducibility"]["canonical_sha256"])

    def test_02_anomaly_located_at_real_row(self):
        self.run_bootstrap()
        d = read_json(os.path.join(self.output, "result.json"))
        anomalies = d["five_segments"]["anomaly_points"]
        self.assertTrue(any(a["object"]["row"] == 9 for a in anomalies))
        for a in anomalies:
            self.assertEqual(a["locator"]["row"], a["object"]["row"])
            self.assertEqual(a["locator"]["rows"], [a["object"]["row"]])
            self.assertTrue(a["evidence"]["derivation"]["rule"])
            self.assertTrue(a["evidence"]["threshold"]["source"])

    def test_03_audit_passes_bootstrap_output(self):
        self.run_bootstrap()
        proc = self.run_audit()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertTrue(read_json(os.path.join(self.output, "validation.json"))["ok"])

    def test_04_audit_rejects_placeholder_verification(self):
        self.run_bootstrap()
        path = os.path.join(self.output, "result.json")
        d = read_json(path)
        d["five_segments"]["verification_steps"][0]["checks"][0]["action"] = "检查数据质量"
        write_json(path, d)
        proc = self.run_audit()
        self.assertEqual(proc.returncode, 2)
        v = read_json(os.path.join(self.output, "validation.json"))
        self.assertFalse(v["ok"])
        self.assertTrue(any(c["check"] == "verification_steps_executable" for c in v["issues"]))

    def test_05_verify_output_checks_contract(self):
        self.run_bootstrap()
        proc = self.cmd(AUDIT, "verify-output", "--case",
                        os.path.join(self.input_dir, "case.json"), "--output", self.output)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(read_json(os.path.join(self.output, "output-check.json"))["ok"])

    def test_06_xlsx_read_with_stdlib_and_multi_letter_column(self):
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
            rows = ('<row r="1"><c r="A1" t="inlineStr"><is><t>index</t></is></c>'
                    '<c r="AA1" t="inlineStr"><is><t>value</t></is></c></row>')
            rows += "".join('<row r="%d"><c r="A%d"><v>%d</v></c><c r="AA%d"><v>%d</v></c></row>'
                            % (i, i, i, i, i * 10) for i in range(2, 10))
            zf.writestr("xl/worksheets/sheet1.xml",
                        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                        '<sheetData>%s</sheetData></worksheet>' % rows)
        proc = self.run_bootstrap()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        analysis = read_json(os.path.join(self.work, "analysis.json"))
        self.assertTrue(any(t["file"] == xlsx and t["sheet"] == "S1" for t in analysis["tables"]))
        cols = [c for c in analysis["columns"] if c["file"] == xlsx and c["column"] == "value"]
        self.assertTrue(cols and cols[0]["locator"]["column_letter"] == "AA")

    def test_07_data_quality_flags_and_control_tristate(self):
        with open(os.path.join(self.input_dir, "readings.csv"), "a", encoding="utf-8") as fh:
            fh.write("13,B1,C1,\n")
            fh.write("14,B3,C1,0.50\n")
        self.run_bootstrap()
        d = read_json(os.path.join(self.output, "result.json"))
        dq = d["uncertainty"]["data_quality"]
        self.assertTrue(dq["missing_values"])
        self.assertTrue(dq["insufficient_replicates"])
        self.assertEqual(dq["control_missing"], "absent_schema")
        self.assertTrue(any(x["item"] == "control_missing" for x in d["routing"]["conflicts"]))
        write_json(os.path.join(self.input_dir, "case.json"), {
            "case_id": "test-case-001", "controls": {"type": "blank"},
            "output_contract": {"fields": ["case_id", "status", "result", "evidence", "uncertainty"]}})
        self.run_bootstrap()
        d2 = read_json(os.path.join(self.output, "result.json"))
        self.assertEqual(d2["uncertainty"]["data_quality"]["control_missing"], "declared")
        self.assertEqual(d2["routing"]["conflicts"], [])

    def test_08_refuting_evidence_is_honest(self):
        self.run_bootstrap()
        d = read_json(os.path.join(self.output, "result.json"))
        for c in d["five_segments"]["possible_causes"]:
            for ref in c["refuting_evidence"]:
                self.assertIsInstance(ref, dict)
                self.assertEqual(ref["status"], "not_yet_excluded")
                self.assertNotIn("locator", ref)
        self.assertEqual(self.run_audit().returncode, 0)
        path = os.path.join(self.output, "result.json")
        d = read_json(path)
        d["five_segments"]["possible_causes"][0]["refuting_evidence"][0]["locator"] = {
            "file": os.path.join(self.input_dir, "case.json"), "field": "material not provided"}
        write_json(path, d)
        self.assertEqual(self.run_audit().returncode, 2)

    def test_09_patch_merge_and_invalid_patch_safety(self):
        self.run_bootstrap()
        path = os.path.join(self.output, "result.json")
        before = read_bytes(path)
        patch = {"possible_causes": [{"id": read_json(path)["five_segments"]["possible_causes"][0]["id"],
                                      "correlation_not_causation": "修订后的具体混杂说明"}],
                 "unexpected_key": 1}
        write_json(os.path.join(self.work, "refinement.json"), patch)
        proc = self.run_refine()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        merged = read_json(path)
        self.assertTrue(any(c["correlation_not_causation"] == "修订后的具体混杂说明"
                            for c in merged["five_segments"]["possible_causes"]))
        self.assertTrue(any(x["to"] == "ignored" for x in merged["changes"]))
        preserved = read_bytes(path)
        with open(os.path.join(self.work, "refinement.json"), "w", encoding="utf-8") as fh:
            fh.write("{not json")
        proc = self.run_refine()
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(read_bytes(path), preserved)
        err = read_json(os.path.join(self.output, "patch-error.json"))
        self.assertFalse(err["ok"])
        self.assertEqual(before != preserved, True)

    def test_10_complete_status_gate(self):
        self.run_bootstrap()
        write_json(os.path.join(self.work, "refinement.json"), {"status_request": "complete"})
        proc = self.run_refine()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        d = read_json(os.path.join(self.output, "result.json"))
        self.assertEqual(d["status"], "partial")
        self.assertIn("pending_source_read_resolved", d["routing"]["reason"])
        write_json(os.path.join(self.work, "refinement.json"), self.full_patch(True))
        proc = self.run_refine()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        d = read_json(os.path.join(self.output, "result.json"))
        self.assertEqual(d["status"], "complete")
        self.assertEqual(d["routing"]["status"], "complete")
        self.assertEqual(self.cmd(AUDIT, "verify-output", "--case",
                        os.path.join(self.input_dir, "case.json"), "--output", self.output).returncode, 0)

    def test_11_package_compliance_and_status_rule_consistency(self):
        sys.path.insert(0, SCRIPTS)
        import interp_audit
        self.assertEqual(STATUS_RULE_LITERAL, interp_audit.STATUS_RULE)
        for rel in ("SKILL.md", "references/execution-contract.md", "references/output-contract.md"):
            self.assertIn(STATUS_RULE_LITERAL,
                          read_text(os.path.join(ROOT, rel)), rel)
        skill_md = read_text(os.path.join(ROOT, "SKILL.md"))
        m = re.search(r'^description: "(.*)"$', skill_md, re.M)
        self.assertEqual(hashlib.md5(m.group(1).encode("utf-8")).hexdigest(), EXPECTED_DESC_MD5)
        self.assertLessEqual(os.path.getsize(os.path.join(ROOT, "SKILL.md")), 6 * 1024)
        files = []
        for base, dirs, names in os.walk(ROOT):
            for name in names:
                path = os.path.join(base, name)
                self.assertFalse(os.path.islink(path))
                files.append(path)
        self.assertLessEqual(len(files), 50)
        self.assertLessEqual(sum(os.path.getsize(p) for p in files), 2 * 1024 * 1024)
        for p in files:
            self.assertLessEqual(os.path.getsize(p), 500 * 1024)
            with open(p, "rb") as fh: fh.read().decode("utf-8")
        banned = re.compile("|".join(["I" + "ris", "Ce" + "fixime", "1" + "97",
                                      "质量" + "提升", "优于" + "基础", "benchmark" + " score"]))
        for p in files:
            self.assertIsNone(banned.search(read_text(p)), p)

    def test_12_determinism_and_paired_contrast(self):
        other = os.path.join(self.tmp, "output2")
        self.assertEqual(self.run_bootstrap().returncode, 0)
        self.assertEqual(self.run_bootstrap(other).returncode, 0)
        a = read_bytes(os.path.join(self.output, "result.json"))
        b = read_bytes(os.path.join(other, "result.json"))
        self.assertEqual(a, b)
        d = read_json(os.path.join(self.output, "result.json"))
        self.assertEqual(d["reproducibility"]["canonical_sha256"],
                         read_json(os.path.join(other, "result.json"))["reproducibility"]["canonical_sha256"])
        with open(os.path.join(self.input_dir, "paired_table.csv"), "w", encoding="utf-8") as fh:
            fh.write("stratum,factor,measure\n")
            for s in range(1, 6):
                fh.write("S%d,A,0.90\nS%d,B,0.80\n" % (s, s))
        self.assertEqual(self.run_bootstrap().returncode, 0)
        d = read_json(os.path.join(self.output, "result.json"))
        contrasts = [t["paired_contrast"] for t in d["five_segments"]["trend"] if "paired_contrast" in t]
        self.assertTrue(contrasts, "two grouping dimensions x one numeric column must yield a contrast")
        c = contrasts[0]
        self.assertEqual(c["direction_consistency"], 1.0)
        self.assertAlmostEqual(abs(c["median_difference"]), 0.10, places=3)
        self.assertEqual(c["n_strata"], 5)
        self.assertIn(c["direction"], ("consistent_positive", "consistent_negative"))


    def test_13_semantic_patch_rejects_new_numbers_and_redlines(self):
        self.run_bootstrap()
        path = os.path.join(self.output, "result.json")
        original_claim = read_json(path)["five_segments"]["trend"][0]["claim"]
        tid = read_json(path)["five_segments"]["trend"][0]["id"]
        # A decimal percentage the deterministic layer never produced.
        write_json(os.path.join(self.work, "refinement.json"),
                   {"trend": [{"id": tid, "claim": "qa趋势：读数提升99.9%，远超基线"}]})
        proc = self.run_refine()
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(read_json(path)["five_segments"]["trend"][0]["claim"], original_claim)
        err = read_json(os.path.join(self.output, "patch-error.json"))
        self.assertFalse(err["ok"])
        self.assertTrue(err["rejected_fields"])
        v = read_json(os.path.join(self.output, "validation.json"))
        self.assertFalse(v["ok"])
        # Redline prose variants must be rejected even when paired with a number.
        redline = "质量" + "提升30%，优于" + "基础对照" + "分数"
        write_json(os.path.join(self.work, "refinement.json"),
                   {"trend": [{"id": tid, "claim": redline}]})
        proc = self.run_refine()
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(read_json(path)["five_segments"]["trend"][0]["claim"], original_claim)
        v = read_json(os.path.join(self.output, "validation.json"))
        self.assertTrue(any(c["check"] == "no_fabricated_scores_or_secrets" for c in v["issues"]))

    def test_14_output_check_gate_blocks_and_demotes_complete(self):
        self.run_bootstrap()
        # (a) a stale ok=false blocks promotion to complete.
        write_json(os.path.join(self.output, "output-check.json"),
                   {"ok": False, "issues": [], "checks": []})
        write_json(os.path.join(self.work, "refinement.json"), self.full_patch(True))
        proc = self.run_refine()
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(read_json(os.path.join(self.output, "result.json"))["status"], "partial")
        self.assertEqual(read_json(os.path.join(self.output, "patch-error.json"))["gates"]
                         ["audit_clean_and_output_ok"], False)
        # (b) a failed final verification demotes an existing complete status.
        os.remove(os.path.join(self.output, "output-check.json"))
        write_json(os.path.join(self.work, "refinement.json"), self.full_patch(True))
        self.assertEqual(self.run_refine().returncode, 0)
        path = os.path.join(self.output, "result.json")
        self.assertEqual(read_json(path)["status"], "complete")
        d = read_json(path); d.pop("case_id", None); write_json(path, d)
        proc = self.cmd(AUDIT, "verify-output", "--case",
                        os.path.join(self.input_dir, "case.json"), "--output", self.output)
        self.assertEqual(proc.returncode, 2)
        self.assertFalse(read_json(os.path.join(self.output, "output-check.json"))["ok"])
        after = read_json(path)
        self.assertEqual(after["status"], "partial")
        self.assertIn("output-check.ok=false", after["routing"]["reason"])
        self.assertTrue(any(c["from"] == "complete" and c["to"] == "partial"
                            for c in after["changes"]))

    def test_15_xlsx_formula_without_cache_is_declared(self):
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
            rows = ('<row r="1"><c r="A1" t="inlineStr"><is><t>value</t></is></c>'
                    '<c r="B1" t="inlineStr"><is><t>derived</t></is></c></row>')
            rows += "".join('<row r="%d"><c r="A%d"><v>%d</v></c><c r="B%d"><f>A%d*2</f></c></row>'
                            % (i, i, i, i, i) for i in range(2, 12))
            zf.writestr("xl/worksheets/sheet1.xml",
                        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                        '<sheetData>%s</sheetData></worksheet>' % rows)
        proc = self.run_bootstrap()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        analysis = read_json(os.path.join(self.work, "analysis.json"))
        formula = [u for u in analysis["unparsed"] if u.get("reason") == "formula_no_cached_value"]
        self.assertTrue(formula)
        self.assertIn("B2", formula[0]["cells"])
        d = read_json(os.path.join(self.output, "result.json"))
        self.assertIn("formula_no_cached_value", read_text(os.path.join(self.output, "result.json")))
        self.assertTrue(any("formula_no_cached_value" in x for x in d["uncertainty"]["needs_confirmation"]))
        self.assertEqual(d["status"], "partial")


if __name__ == "__main__":
    unittest.main(verbosity=2)
