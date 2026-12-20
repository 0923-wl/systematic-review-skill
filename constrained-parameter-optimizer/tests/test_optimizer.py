#!/usr/bin/env python3
"""Regression tests. Run: python3 tests/test_optimizer.py

The example input is a SYNTHETIC placeholder: tests check interface behaviour,
not scientific results. The core invariant tested is that the engine reads the
REAL contract fields from whatever case.json is given and preserves them.
"""
import json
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


def do_run(case=EXAMPLE, strategy=None, td=None):
    work, out = Path(td) / "work", Path(td) / "out"
    args = ["run", "--case", case, "--work", work, "--output", out]
    if strategy:
        args += ["--strategy", strategy]
    return run(*args), out


def test_run_end_to_end():
    with tempfile.TemporaryDirectory() as td:
        p, out = do_run(td=td)
        assert p.returncode == 0, p.stderr
        r = result_of(out)
        case = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        assert r["case_id"] == case["case_id"]
        assert r["status"] in ("complete", "partial", "blocked")
        for f in case["output_contract"]["fields"]:
            assert f in r, f
        assert (Path(out) / "output-check.json").exists()


def test_contract_fields_preserved_from_arbitrary_case():
    """Core invariant: whatever output_contract the real case declares is kept verbatim."""
    with tempfile.TemporaryDirectory() as td:
        case = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        custom = ["case_id", "status", "my_custom_field_alpha", "my_custom_field_beta", "uncertainty"]
        case["output_contract"] = {"fields": custom}
        cp = Path(td) / "case.json"
        cp.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
        _, out = do_run(case=cp, td=td)
        r = result_of(out)
        for f in custom:
            assert f in r, "missing declared field: " + f


def test_selected_point_in_domain():
    with tempfile.TemporaryDirectory() as td:
        _, out = do_run(td=td)
        r = result_of(out)
        p = r["selected_point"]["parameters"]
        assert p["PARAM_A"] in [1, 2, 3]
        assert p["PARAM_B"] in [1, 2, 3]


def test_arithmetic_recomputed():
    with tempfile.TemporaryDirectory() as td:
        _, out = do_run(td=td)
        r = result_of(out)
        # cost/duration are recomputed from the resource contract (RESOURCE_X: 1, 1)
        assert isinstance(r["total_cost"], (int, float)) and r["total_cost"] >= 0
        assert isinstance(r["total_duration_h"], (int, float)) and r["total_duration_h"] >= 0
        audit = json.loads((Path(out) / "audit.json").read_text(encoding="utf-8"))
        assert "arithmetic" in audit


def test_no_feasible_is_blocked():
    with tempfile.TemporaryDirectory() as td:
        case = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        case["parameter_domains"] = {"PARAM_A": {"unit": "x", "allowed": [1]},
                                     "PARAM_B": {"unit": "x", "min": 1, "max": 1}}
        case["constants"]["SYNTH_BUDGET"] = 0  # every cost >= 2 exceeds budget
        cp = Path(td) / "case.json"
        cp.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
        _, out = do_run(case=cp, td=td)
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
        _, out = do_run(td=td)
        r = result_of(out)
        assert len(r["pareto_frontier"]) >= 1
        assert len(r["candidate_comparison"]) == 2  # 2 synthetic candidates


def test_staged_strategy():
    with tempfile.TemporaryDirectory() as td:
        p, out = do_run(strategy="staged", td=td)
        assert p.returncode == 0
        r = result_of(out)
        assert r["search"]["strategy"] == "staged"


def test_inspect_reads_real_fields():
    p = run("inspect", "--case", EXAMPLE)
    assert p.returncode == 0, p.stderr
    data = json.loads(p.stdout)
    assert "PARAM_A" in data["detected"]["parameter_domains"]
    assert "case_id" in data["output_contract_fields"]
    assert "case_id" in data["top_level_fields"]
    assert "output_contract" in data["top_level_fields"]


def test_verify_checks_contract_presence():
    with tempfile.TemporaryDirectory() as td:
        _, out = do_run(td=td)
        rp = Path(out) / "result.json"
        good = run("verify", "--case", EXAMPLE, "--result", rp)
        assert good.returncode == 0, good.stdout
        data = json.loads(good.stdout)
        assert data["ok"] is True
        # remove a declared field -> verify must fail and name it
        broken = json.loads(rp.read_text(encoding="utf-8"))
        broken.pop("uncertainty", None)
        bp = Path(td) / "broken.json"
        bp.write_text(json.dumps(broken, ensure_ascii=False), encoding="utf-8")
        bad = run("verify", "--case", EXAMPLE, "--result", bp)
        assert bad.returncode != 0
        bdata = json.loads(bad.stdout)
        assert "uncertainty" in bdata["missing_contract_fields"]


def test_run_scaffold_is_partial_not_fabricated():
    """run with no plan.json must produce a partial scaffold, never a fabricated complete plan."""
    with tempfile.TemporaryDirectory() as td:
        p, out = do_run(td=td)
        assert p.returncode == 0, p.stderr
        r = result_of(out)
        plan = r.get("experiment_plan") or {}
        # judgment fields stay empty/unconfirmed; status must not claim complete
        assert r["status"] == "partial", r["status"]
        assert not plan.get("hypothesis"), "hypothesis must not be fabricated from goal"
        variables = plan.get("variables") or []
        assert all(not v.get("measurement") for v in variables), "measurement must not be fabricated"
        controls = plan.get("controls") or []
        assert all(not c.get("purpose") for c in controls), "control purpose must not be fabricated"
        assert plan.get("_bootstrap_scaffold") is True


def test_no_candidates_does_not_crash():
    """optimize with no candidate/baseline plans must degrade gracefully, not crash on min()."""
    with tempfile.TemporaryDirectory() as td:
        case = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        case.pop("candidate_plans", None)
        case.pop("baseline", None)
        cp = Path(td) / "case.json"
        cp.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
        p = run("optimize", "--case", cp, "--work", Path(td) / "work")
        assert p.returncode == 0, p.stderr
        data = json.loads(p.stdout)
        assert data["status"] == "complete" and data["feasible"] > 0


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
