import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "library_organizer.py"


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, encoding="utf-8")


class LibraryOrganizerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.lib = self.tmp / "library"
        self.lib.mkdir()
        # two identical copies (exact duplicate), one with DOI + journal, one CSV dataset
        a = b"%PDF-1.4\nVaswani et al 2017\n10.48550/arXiv.1706.03762\nAttention Is All You Need\n" + b"x" * 1500
        (self.lib / "attention_2017.pdf").write_bytes(a)
        (self.lib / "attention_2017_copy.pdf").write_bytes(a)
        (self.lib / "catalyst_2023.pdf").write_bytes(
            b"%PDF-1.4\nJournal of Catalysis 2023\nDOI 10.1016/j.jcat.2023.01.001\nCatalyst design\n" + b"y" * 1200
        )
        (self.lib / "raw_data.csv").write_text("a,b,c\n1,2,3\n", encoding="utf-8")
        self.case = self.tmp / "case.json"
        self.case.write_text(
            json.dumps({"case_id": "t1", "output_contract": {"fields": ["case_id", "status", "result", "files", "uncertainty", "sources"]}}),
            encoding="utf-8",
        )
        self.work = self.tmp / "work"
        self.out = self.tmp / "output"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def full(self, extra=None):
        args = ["all", "--case", str(self.case), "--work", str(self.work), "--output", str(self.out), "--root", str(self.lib)]
        if extra:
            args += extra
        p = run(*args)
        self.assertEqual(p.returncode, 0, p.stderr)
        return json.loads((self.out / "result.json").read_text(encoding="utf-8"))

    def test_inventory_hashes_all_files(self):
        res = self.full()
        inv = json.loads((self.out / "inventory.json").read_text(encoding="utf-8"))
        self.assertEqual(inv["summary"]["file_count"], 4)
        self.assertEqual(inv["summary"]["with_hash"], 4)
        self.assertTrue(all(f["sha256"] and len(f["sha256"]) == 64 for f in inv["files"]))

    def test_exact_duplicate_detected(self):
        res = self.full()
        groups = res["duplicate_groups"]
        self.assertTrue(any(g["type"] == "exact_duplicate" for g in groups))
        self.assertTrue(any(g["type"] == "same_doi" for g in groups))

    def test_metadata_from_raw_bytes(self):
        res = self.full()
        inv = json.loads((self.out / "inventory.json").read_text(encoding="utf-8"))
        dois = [f["metadata"].get("doi") for f in inv["files"]]
        self.assertTrue(any(d and d.startswith("10.48550/arxiv") for d in dois))
        self.assertTrue(any(d and d.startswith("10.1016/") for d in dois))

    def test_result_contract_fields_present(self):
        res = self.full()
        for key in ("case_id", "status", "result", "files", "uncertainty", "sources"):
            self.assertIn(key, res)
        self.assertEqual(res["case_id"], "t1")
        self.assertEqual(res["status"], "complete")

    def test_all_declared_deliverables_exist(self):
        res = self.full()
        for name in res["result_files"].values():
            self.assertTrue((self.out / name).exists(), name)

    def test_organized_directory_created(self):
        self.full()
        org = self.out / "organized"
        self.assertTrue(org.exists())
        files = [p for p in org.rglob("*") if p.is_file()]
        self.assertEqual(len(files), 4)

    def test_idempotent_second_run(self):
        self.full()
        res2 = self.full()
        summary = json.loads((self.work / "apply_summary.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(summary["skipped_idempotent"], 1)
        self.assertEqual(summary["conflicts"], 0)

    def test_undo_file_written(self):
        self.full()
        undo = json.loads((self.out / "undo.json").read_text(encoding="utf-8"))
        self.assertGreater(len(undo["undo"]), 0)
        self.assertTrue(all("src" in u and "dst" in u for u in undo["undo"]))

    def test_relations_aliases_and_version_notes(self):
        case = {"case_id": "t-rel", "documents": [
            {"path": str(self.lib / "catalyst_2023.pdf"),
             "aliases": ["Catalyst Design 2023", "jcat-2023-design"],
             "version_note": "v2 supersedes v1"},
        ]}
        self.case.write_text(json.dumps(case), encoding="utf-8")
        res = self.full()
        rel = json.loads((self.out / "relations.json").read_text(encoding="utf-8"))
        self.assertGreaterEqual(len(rel["alias_groups"]), 1)
        self.assertTrue(any("Catalyst Design 2023" in g["aliases"] for g in rel["alias_groups"]))
        self.assertTrue(any("supersedes" in str(v["value"]) for v in rel["version_notes"]))
        self.assertIn("alias_groups", res)
        self.assertIn("version_notes", res)

    def test_search_answers_query_with_evidence(self):
        case = {"case_id": "t-search", "queries": ["catalyst design"]}
        self.case.write_text(json.dumps(case), encoding="utf-8")
        res = self.full()
        sres = json.loads((self.out / "search_results.json").read_text(encoding="utf-8"))
        self.assertEqual(sres["query_count"], 1)
        self.assertTrue(any(a["status"] == "answered" for a in sres["answers"]))
        answered = next(a for a in sres["answers"] if a["matches"])
        self.assertTrue(all("evidence_refs" in m for m in answered["matches"]))
        self.assertIn("queries", res)

    def test_verification_passes_on_clean_run(self):
        res = self.full()
        ver = json.loads((self.out / "verification.json").read_text(encoding="utf-8"))
        self.assertTrue(ver["recovery_ok"])
        self.assertEqual(ver["failures"], 0)
        self.assertGreater(ver["check_count"], 0)
        self.assertTrue(res["recovery_ok"])


if __name__ == "__main__":
    unittest.main()
