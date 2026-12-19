#!/usr/bin/env python3
"""Regression tests for the bounded parameter optimization engine. Run: python3 tests/test_optimizer.py"""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ENGINE = ROOT / "scripts" / "optimizer.py"
EXAMPLE = ROOT / "examples" / "case.example.json"


def run(*args):
    return subprocess.run([sys.executable, str(ENGINE), *map(str, args)],
                          capture_output=True, text=True, encoding="utf-8")


def result_of(out):
    return json.loads((Path(out) / "result.json").read_text(encoding="utf-8"))


def test_run_end_to_end():
    with tempfile.TemporaryDirectory() as td:
        work, out = Path(td) / "work", Path(td) / "out"
        p = run("run", "--case", EXAMPLE, "--work", work, "--output", out)
        assert p.returncode == 0, p.stderr
        r = result_of(out)
        assert r["case_id"] == "example-opt-001"
        assert r["status"] == "complete"
        assert r["valid"] is True
        for f in ["case_id", "status", "plan", "validation", "uncertainty"]:
            assert f in r, f
        assert (Path(out) / "output-check.json").exists()


def test_selected_point_in_domain():
    with tempfile.TemporaryDirectory() as td:
        work, out = Path(td) / "work", Path(td) / "out"
        run("run", "--case", EXAMPLE, "--work", work, "--output", out)
        r = result_of(out)
        p = r["selected_point"]["parameters"]
        assert p["temperature"] in [80, 100, 120, 150]
        assert p["n"] in [3, 4, 5]


def test_arithmetic_recomputed():
    with tempfile.TemporaryDirectory() as td:
        work, out = Path(td) / "work", Path(td) / "out"
        run("run", "--case", EXAMPLE, "--work", work, "--output", out)
        r = result_of(out)
        assert r["total_duration_h"] == 6.0  # hours_per_batch(3) + n(3)
        assert r["total_cost"] == 700.0      # setup(400) + 3*100


def test_no_feasible_is_blocked():
    with tempfile.TemporaryDirectory() as td:
        case = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        case["domains"] = {"temperature": {"allowed": [200]}}
        case["parameter_domains"] = {"temperature": {"unit": "C", "min": 200, "max": 200}}
        cp = Path(td) / "case.json"
        cp.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
        work, out = Path(td) / "work", Path(td) / "out"
        run("run", "--case", cp, "--work", work, "--output", out)
        r = result_of(out)
        assert r["status"] == "blocked"
        assert r["conflicts"]


def test_safe_expr_rejects_code():
    sys.path.insert(0, str(ROOT / "scripts"))
    import optimizer
    assert optimizer.safe_eval("setup_cost + n*unit_cost", {"setup_cost": 400, "n": 3, "unit_cost": 100}) == 700
    assert optimizer.safe_eval("__import__('os').system('echo x')", {}) is None
    assert optimizer.safe_eval("(1).__class__", {}) is None


def test_pareto_and_comparison():
    with tempfile.TemporaryDirectory() as td:
        work, out = Path(td) / "work", Path(td) / "out"
        run("run", "--case", EXAMPLE, "--work", work, "--output", out)
        r = result_of(out)
        assert len(r["pareto_frontier"]) >= 1
        assert len(r["candidate_comparison"]) == 4  # 3 candidates + 1 baseline


def test_staged_strategy():
    with tempfile.TemporaryDirectory() as td:
        work, out = Path(td) / "work", Path(td) / "out"
        p = run("run", "--case", EXAMPLE, "--work", work, "--output", out, "--strategy", "staged")
        assert p.returncode == 0
        r = result_of(out)
        assert r["search"]["strategy"] == "staged"


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_") and callable(v)]
    failed = 0
    for t in tests:
        try:
            t()
            print("PASS", t.__name__)
        except Exception as e:
            failed += 1
            print("FAIL", t.__name__, repr(e))
    print("%d/%d passed" % (len(tests) - failed, len(tests)))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
