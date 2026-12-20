#!/usr/bin/env python3
"""smoke_test.py - standard-library regression tests for the two scripts.

Run: python -B tests/smoke_test.py
All fixtures are generic synthetic tables. No case names, no prepared answers.
"""
import json
import os
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(SCRIPTS))
import fact_ledger  # noqa: E402
import verify_output  # noqa: E402

DIRECTION_RE = re.compile(r"上升|下降|异常|批次效应|平台期")


def write_case(directory, fields=None):
    fields = fields or ["case_id", "status", "result", "evidence", "uncertainty"]
    case = {
        "case_id": "generic-case-001",
        "goal": "generic synthetic interface",
        "output_contract": {"fields": fields},
    }
    path = Path(directory) / "case.json"
    path.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
    return path


def write_csv(directory, name, lines):
    path = Path(directory) / name
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def run_ledger(case, input_dir, work, output):
    return fact_ledger.main([
        "--case", str(case), "--input-dir", str(input_dir),
        "--work", str(work), "--output", str(output),
    ])


def run_verify(case, input_dir, work, output):
    return verify_output.main([
        "--case", str(case), "--input-dir", str(input_dir),
        "--work", str(work), "--output", str(output),
    ])


def make_full_result(case_id, file_path, fields):
    segments = {
        "trend": [{
            "claim": "ordered readings show a monotone pattern with converging tail",
            "interval": {"start_row": 2, "end_row": 9},
            "baseline": {"value": 0.21, "method": "robust_median", "kind": "statistical"},
            "fit": {"method": "OLS", "slope": 0.012, "r2": 0.72, "total_change": 0.096},
            "noise_estimate": {"method": "technical_replicate_pooled_mad", "value": 0.012, "source": "replicate_id"},
            "threshold": {"value": 3.5, "source": "default_robust"},
            "locator": {"file": file_path, "sheet": "table", "column": "signal_reading", "row": 2},
            "derivation": "rows 2 to 9; median 0.21; OLS slope 0.012; total change 0.096",
            "caveat": "last row near range limit",
        }],
        "anomaly_points": [{
            "object": {"file": file_path, "sheet": "table", "column": "signal_reading", "row": 7, "channel": "C2"},
            "degree": {"robust_z": 3.91, "relative_deviation": 0.19},
            "threshold": {"value": 3.5, "source": "default_robust"},
            "relation_to_control": "deviates from same-channel repeats",
            "locator": {"file": file_path, "sheet": "table", "column": "signal_reading", "row": 7},
            "derivation": "row 7 minus median divided by 1.4826 times MAD equals 3.91",
            "caveat": "statistical deviation is not an experimental anomaly",
        }],
        "possible_causes": [{
            "id": "cause-channel", "label": "channel group shift", "evidence_strength": "moderate",
            "support_evidence": [{"claim": "group median differs", "locator": {"file": file_path, "column": "channel"}, "value": 0.05}],
            "refuting_evidence": [
                {"claim": "instrument column checked", "locator": {"file": file_path, "column": "instrument"}},
                {"claim": "shift log not checked", "status": "not_yet_excluded"},
            ],
            "confounders": ["well layout"],
            "correlation_not_causation": "channel correlation is not causation",
            "discriminating_experiment": "cross-channel randomized rerun",
            "testability": "high", "status": "candidate_needs_verification",
            "caveat": "confounder well layout; correlation is not causation; cross-channel rerun",
        }],
        "verification_steps": [{
            "id": "verify-row", "priority": "high", "checks": [{
                "action": "read back the source cell", "target_file": file_path,
                "sheet": "table", "column": "signal_reading", "rows": [7],
                "expected": "value matches record", "executable": True,
                "confirm_criteria": "value and channel match",
                "refute_criteria": "mismatch requires recomputation",
            }],
        }],
        "followup_experiments": [{
            "id": "follow-cross", "change": "cross-channel randomized rerun",
            "addresses": ["cause-channel"], "expected": "separate channel and well effects",
            "priority": "high",
        }],
    }
    result = {
        "case_id": case_id, "status": "complete", "valid": True,
        "result": segments, "five_segments": json.loads(json.dumps(segments)),
        "six_elements": {
            "hypothesis_variables": {"status": "provided"},
            "controls": {"status": "not_provided"},
            "equipment_materials_batches": {"status": "provided"},
            "time_cost": {"status": "not_provided"},
            "parameter_ranges": {"status": "provided"},
            "risks_anomalies": {"status": "provided"},
        },
        "evidence": [{"source": file_path, "locator": {"file": file_path, "row": 7},
                      "claim": "reading from source", "kind": "primary_data", "version": "as-provided"}],
        "uncertainty": {"unresolved": [], "assumptions": [], "needs_confirmation": [],
                        "conflicts": [], "limitations": []},
        "routing": {"status": "complete", "reason": "all segments present", "output_contract_fields": fields},
        "change_record": [{"step": "model", "writer": "model", "version": "interpret-v1", "summary": "full result"}],
    }
    for field in fields:
        if field not in result:
            result[field] = {"_placeholder": "not applicable in synthetic fixture"}
    return result


def make_xlsx(path, sheets):
    """Build a minimal valid XLSX with inline strings and numeric cells."""
    ns_main = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
    ns_rel = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
    sheet_entries = "".join(
        '<sheet name="' + name + '" sheetId="' + str(i + 1) + '" r:id="rId' + str(i + 1) + '"/>'
        for i, (name, _rows) in enumerate(sheets)
    )
    rel_entries = "".join(
        '<Relationship Id="rId' + str(i + 1) + '" Type="http://schemas.openxmlformats.org/'
        'officeDocument/2006/relationships/worksheet" Target="worksheets/sheet' + str(i + 1) + '.xml"/>'
        for i in range(len(sheets))
    )
    workbook = ('<?xml version="1.0" encoding="UTF-8"?>'
                '<workbook xmlns="' + ns_main + '" xmlns:r="' + ns_rel + '">'
                '<sheets>' + sheet_entries + '</sheets></workbook>')
    rels = ('<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            + rel_entries + '</Relationships>')
    content_types = ('<?xml version="1.0" encoding="UTF-8"?>'
                     '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Default Extension="xml" ContentType="application/xml"/>'
                     '</Types>')
    root_rels = ('<?xml version="1.0" encoding="UTF-8"?>'
                 '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                 '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/'
                 'relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>')
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("[Content_Types].xml", content_types)
        archive.writestr("_rels/.rels", root_rels)
        archive.writestr("xl/workbook.xml", workbook)
        archive.writestr("xl/_rels/workbook.xml.rels", rels)
        for i, (_name, rows) in enumerate(sheets):
            row_xml = []
            for r_num, cells in rows:
                pieces = []
                for letter, value in cells:
                    if isinstance(value, str):
                        pieces.append('<c r="' + letter + str(r_num) + '" t="inlineStr"><is><t>'
                                      + value + '</t></is></c>')
                    else:
                        pieces.append('<c r="' + letter + str(r_num) + '"><v>' + str(value) + '</v></c>')
                row_xml.append('<row r="' + str(r_num) + '">' + "".join(pieces) + '</row>')
            sheet_xml = ('<?xml version="1.0" encoding="UTF-8"?>'
                         '<worksheet xmlns="' + ns_main + '"><sheetData>'
                         + "".join(row_xml) + '</sheetData></worksheet>')
            archive.writestr("xl/worksheets/sheet" + str(i + 1) + ".xml", sheet_xml)


class FactLedgerTests(unittest.TestCase):
    def test_column_letter_conversion(self):
        self.assertEqual(fact_ledger.col_letters_to_index("A"), 1)
        self.assertEqual(fact_ledger.col_letters_to_index("Z"), 26)
        self.assertEqual(fact_ledger.col_letters_to_index("AA"), 27)
        self.assertEqual(fact_ledger.col_letters_to_index("AB"), 28)
        self.assertEqual(fact_ledger.index_to_col_letters(26), "Z")
        self.assertEqual(fact_ledger.index_to_col_letters(27), "AA")
        self.assertEqual(fact_ledger.index_to_col_letters(702), "ZZ")

    def test_multi_letter_columns_and_multi_sheet(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            for d in (inp, work, out):
                d.mkdir()
            case = write_case(root)
            rows_a = [
                (1, [("A", "signal_reading"), ("AA", "metric_aa")]),
            ] + [(i + 2, [("A", 1.0 + i), ("AA", 10.0 + i)]) for i in range(8)]
            rows_b = [(1, [("A", "other_value")])] + [(i + 2, [("A", 2.0 + i)]) for i in range(5)]
            make_xlsx(inp / "readout.xlsx", [("First", rows_a), ("Second", rows_b)])
            self.assertEqual(run_ledger(case, inp, work, out), 0)
            ledger = json.loads((work / "fact-ledger.json").read_text(encoding="utf-8"))
            names = [c["name"] for c in ledger["columns"]]
            self.assertIn("metric_aa", names)
            self.assertIn("other_value", names)
            aa = next(c for c in ledger["columns"] if c["name"] == "metric_aa")
            self.assertEqual(aa["location"]["column_letter"], "AA")
            self.assertEqual(aa["location"]["sheet"], "First")
            self.assertEqual(len(aa["location"]["row_span"]), 2)
            self.assertIn("Second", ledger["sources"][0]["sheet_names"])

    def test_dimension_discovery_and_paired_diffs(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            for d in (inp, work, out):
                d.mkdir()
            case = write_case(root)
            lines = ["signal_reading,channel_id,estimator_id"]
            for i in range(8):
                lines.append(str(1.0 + i * 0.1) + ",C" + str(i + 1) + ",e1")
                lines.append(str(1.3 + i * 0.1) + ",C" + str(i + 1) + ",e2")
            write_csv(inp, "compare.csv", lines)
            self.assertEqual(run_ledger(case, inp, work, out), 0)
            ledger = json.loads((work / "fact-ledger.json").read_text(encoding="utf-8"))
            dim_names = {d["name"] for d in ledger["dimensions"]}
            self.assertIn("channel_id", dim_names)
            self.assertIn("estimator_id", dim_names)
            self.assertEqual(len(next(d for d in ledger["dimensions"]
                                      if d["name"] == "estimator_id")["distinct_values"]), 2)
            comparison = next(c for c in ledger["comparisons"]
                              if c["dimension"]["name"] == "estimator_id")
            self.assertTrue(comparison["paired_diffs"])
            self.assertIn("diff", comparison["paired_diffs"][0])
            self.assertIn("row_a", comparison["paired_diffs"][0])

    def test_robust_stats_and_exact_row_location(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            for d in (inp, work, out):
                d.mkdir()
            case = write_case(root)
            values = [1, 2, 3, 4, 5, 6, 7, 8, 9, 20]
            lines = ["signal_reading,well"] + [str(v) + ",W" + str(i + 1)
                                               for i, v in enumerate(values)]
            write_csv(inp, "readings.csv", lines)
            self.assertEqual(run_ledger(case, inp, work, out), 0)
            ledger = json.loads((work / "fact-ledger.json").read_text(encoding="utf-8"))
            col = ledger["columns"][0]
            self.assertEqual(col["n"], 10)
            self.assertEqual(col["median"], 5.5)
            self.assertEqual(col["mad"], 2.5)
            self.assertEqual(col["range"], 19)
            self.assertEqual(col["location"]["row_span"], [2, 11])
            candidates = [c for c in ledger["anomaly_candidates"]
                          if c["location"]["row"] == 11]
            self.assertTrue(candidates)
            self.assertIn("robust_z_abs", candidates[0]["reason"])
            self.assertFalse(DIRECTION_RE.search(candidates[0]["reason"]))

    def test_ledger_has_zero_interpretation_fields(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            for d in (inp, work, out):
                d.mkdir()
            case = write_case(root)
            write_csv(inp, "readings.tsv", ["signal_reading\treplicate_id"] +
                      [str(1.0 + i * 0.2) + "\tR" + str(i % 2 + 1) for i in range(10)])
            self.assertEqual(run_ledger(case, inp, work, out), 0)
            ledger = json.loads((work / "fact-ledger.json").read_text(encoding="utf-8"))
            for key in ("trend", "anomaly_points", "possible_causes",
                        "verification_steps", "followup_experiments", "claim", "label"):
                self.assertNotIn(key, ledger)
            text = (work / "fact-ledger.json").read_text(encoding="utf-8")
            self.assertIsNone(DIRECTION_RE.search(text))
            self.assertIn("事实台账", ledger["_notice"])
            self.assertEqual(ledger["thresholds_default"]["source"], "default_robust")

    def test_csv_utf8_bom_does_not_pollute_header(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            for d in (inp, work, out):
                d.mkdir()
            case = write_case(root)
            payload = "信号值,批次\n" + "".join(
                str(i + 1) + "," + ("B1" if i % 2 == 0 else "B2") + "\n" for i in range(6))
            (inp / "bom.csv").write_bytes(payload.encode("utf-8-sig"))
            self.assertEqual(run_ledger(case, inp, work, out), 0)
            ledger = json.loads((work / "fact-ledger.json").read_text(encoding="utf-8"))
            names = [c["name"] for c in ledger["columns"]]
            self.assertIn("信号值", names)
            self.assertFalse(any("\ufeff" in name for name in names))
            self.assertIn("批次", {d["name"] for d in ledger["dimensions"]})

    def test_csv_gb18030_encoding_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            for d in (inp, work, out):
                d.mkdir()
            case = write_case(root)
            payload = "读数,通道\n" + "".join(str(i + 2) + ",C1\n" for i in range(6))
            (inp / "local.csv").write_bytes(payload.encode("gb18030"))
            self.assertEqual(run_ledger(case, inp, work, out), 0)
            ledger = json.loads((work / "fact-ledger.json").read_text(encoding="utf-8"))
            names = [c["name"] for c in ledger["columns"]]
            self.assertIn("读数", names)
            self.assertEqual(len(ledger["columns"]), 1)
            self.assertEqual(ledger["columns"][0]["n"], 6)
            self.assertFalse((work / "input-errors.json").exists())

    def test_skeleton_status_partial_and_contract_fields(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            inp, work, out = root / "in", root / "work", root / "out"
            for d in (inp, work, out):
                d.mkdir()
            fields = ["case_id", "status", "result", "evidence", "uncertainty", "six_elements"]
            case = write_case(root, fields)
            write_csv(inp, "readings.csv", ["signal_reading"] +
                      [str(i + 1) for i in range(6)])
            self.assertEqual(run_ledger(case, inp, work, out), 0)
            skeleton = json.loads((out / "result.json").read_text(encoding="utf-8"))
            for field in fields:
                self.assertIn(field, skeleton)
            self.assertEqual(skeleton["status"], "partial")
            self.assertEqual(skeleton["routing"]["status"], "partial")
            self.assertNotIn("trend", skeleton["result"])
            self.assertEqual(skeleton["evidence"][0]["kind"], "primary_data")
            self.assertEqual(skeleton["change_record"][0]["writer"], "script")


class VerifyAndIdempotenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.inp = self.root / "in"
        self.work = self.root / "work"
        self.out = self.root / "out"
        for d in (self.inp, self.work, self.out):
            d.mkdir()
        self.case = write_case(self.root)
        self.data = write_csv(self.inp, "readings.csv", ["signal_reading,channel_id,estimator_id"] +
                              [str(1.0 + i * 0.1) + ",C" + str(i % 2 + 1) + ",e" + str(i % 2 + 1)
                               for i in range(10)])
        self.assertEqual(run_ledger(self.case, self.inp, self.work, self.out), 0)
        full = make_full_result("generic-case-001", str(self.data.resolve()),
                                ["case_id", "status", "result", "evidence", "uncertainty"])
        (self.out / "result.json").write_text(
            json.dumps(full, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def test_verify_is_read_only_and_preserves_status(self):
        before = (self.out / "result.json").read_bytes()
        status_before = json.loads(before)["status"]
        code = run_verify(self.case, self.inp, self.work, self.out)
        after = (self.out / "result.json").read_bytes()
        self.assertEqual(before, after)
        self.assertEqual(json.loads(after)["status"], status_before)
        check = json.loads((self.out / "output-check.json").read_text(encoding="utf-8"))
        self.assertTrue(check["status_preserved"])
        self.assertEqual(check["stats"]["status_before"], status_before)
        self.assertEqual(check["stats"]["status_after"], status_before)
        self.assertTrue(check["ok"], check["issues"])
        self.assertEqual(code, 0)

    def test_verify_twice_is_byte_identical(self):
        run_verify(self.case, self.inp, self.work, self.out)
        first = (self.out / "output-check.json").read_bytes()
        run_verify(self.case, self.inp, self.work, self.out)
        second = (self.out / "output-check.json").read_bytes()
        self.assertEqual(first, second)

    def test_ledger_run_twice_is_byte_identical(self):
        work2 = self.root / "work2"
        out2 = self.root / "out2"
        work2.mkdir()
        out2.mkdir()
        run_ledger(self.case, self.inp, work2, out2)
        self.assertEqual((self.work / "fact-ledger.json").read_bytes(),
                         (work2 / "fact-ledger.json").read_bytes())
        skeleton_bytes = (out2 / "result.json").read_bytes()
        run_ledger(self.case, self.inp, work2, out2)
        self.assertEqual(skeleton_bytes, (out2 / "result.json").read_bytes())

    def test_end_to_end_pipeline(self):
        ledger = json.loads((self.work / "fact-ledger.json").read_text(encoding="utf-8"))
        self.assertTrue(ledger["columns"])
        self.assertIsNone(DIRECTION_RE.search(
            (self.work / "fact-ledger.json").read_text(encoding="utf-8")))
        skeleton = json.loads((self.out / "result.json").read_text(encoding="utf-8"))
        self.assertEqual(skeleton["status"], "complete")  # overwritten by simulated model step
        code = run_verify(self.case, self.inp, self.work, self.out)
        self.assertEqual(code, 0)
        check = json.loads((self.out / "output-check.json").read_text(encoding="utf-8"))
        self.assertTrue(check["status_preserved"])
        self.assertEqual(len(check["stats"]["segments_found"]), 5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
