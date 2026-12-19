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


# --------------------------------------------------------------------------- #
# Regression tests for the repair round (P0/P1/P2). Fixtures are the SYNTHETIC
# case.example.json; they verify interface behaviour, never scientific results.
# --------------------------------------------------------------------------- #
def test_no_plan_never_completes_or_fabricates():
    """P0-2/P0-3: run without an Agent plan must not complete or invent a plan."""
    with tempfile.TemporaryDirectory() as td:
        work = Path(td) / "work"
        p, out = do_run(td=td)
        assert p.returncode == 0, p.stderr
        r = result_of(out)
        assert r["status"] == "partial"
        assert r["grounding_pending"] is True
        assert r["plan"] == {}
        assert "hypothesis" not in r["plan"]
        assert not (work / "plan.json").exists(), "engine must not fabricate plan.json"
        grounding = json.loads((work / "grounding_required.json").read_text(encoding="utf-8"))
        assert grounding["status"] == "partial" and grounding["required_fields"]


def test_empty_baseline_does_not_crash():
    """P0-6: no baseline candidate must not take min() of an empty generator."""
    with tempfile.TemporaryDirectory() as td:
        case = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        case["candidate_plans"] = []
        cp = Path(td) / "case.json"
        cp.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
        p, out = do_run(case=cp, td=td)
        assert p.returncode == 0, p.stderr
        r = result_of(out)
        assert r["optimization"]["best_minimal_change"] is None
        assert r["selected_point"] and r["selected_point"]["parameters"]


def test_schema_properties_contract_not_false_success():
    """P0-5: schema.properties output_contract must be read, empty must error."""
    with tempfile.TemporaryDirectory() as td:
        case = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        case["output_contract"] = {"schema": {"properties": {
            "case_id": {}, "status": {}, "plan": {}, "custom_metric": {}}}}
        cp = Path(td) / "schema.json"
        cp.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
        p = run("preflight", "--case", cp, "--work", Path(td) / "w")
        assert p.returncode == 0, p.stderr
        pf = json.loads((Path(td) / "w" / "preflight.json").read_text(encoding="utf-8"))
        assert "custom_metric" in pf["output_contract_fields"]
        # verify on a result missing custom_metric must fail, not silently pass
        _, out = do_run(td=td)
        v = run("verify", "--case", cp, "--result", out / "result.json")
        assert v.returncode != 0
        assert "custom_metric" in json.loads(v.stdout)["missing_contract_fields"]


def test_empty_contract_is_explicit_error():
    """P0-5: an empty field list must be an explicit error, never all([]) success."""
    with tempfile.TemporaryDirectory() as td:
        case = json.loads(EXAMPLE.read_text(encoding="utf-8"))
        case["output_contract"] = {"fields": []}
        cp = Path(td) / "case.json"
        cp.write_text(json.dumps(case, ensure_ascii=False), encoding="utf-8")
        p = run("preflight", "--case", cp, "--work", Path(td) / "w")
        assert p.returncode != 0
        pf = json.loads((Path(td) / "w" / "preflight.json").read_text(encoding="utf-8"))
        assert pf["status"] == "error"


def test_null_with_explanation_is_honest_placeholder():
    """P0-4: null+explanation passes; unexplained null fails."""
    with tempfile.TemporaryDirectory() as td:
        rp = Path(td) / "result.json"
        result = {"case_id": "x", "status": "partial", "plan": None,
                  "validation": {"valid": True},
                  "uncertainty": ["general note"], "changes": []}
        rp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        bad = run("verify", "--case", EXAMPLE, "--result", rp)
        bd = json.loads(bad.stdout)
        assert bad.returncode != 0 and "plan" in bd["unexplained_null_contract_fields"]
        result["uncertainty"].append("plan is null: material not readable yet")
        rp.write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
        good = run("verify", "--case", EXAMPLE, "--result", rp)
        gd = json.loads(good.stdout)
        assert good.returncode == 0
        assert "plan" in gd["explained_null_contract_fields"]


def test_rubric_empty_judgment_criteria_is_not_a_hit():
    """P2-13: an empty judgment_criteria={} must not be reported as present."""
    with tempfile.TemporaryDirectory() as td:
        _, out = do_run(td=td)
        v = run("verify", "--case", EXAMPLE, "--result", out / "result.json")
        assert v.returncode == 0
        data = json.loads(v.stdout)
        assert data["rubric_hints_advisory"]["判读标准_judgment_criteria"] is False


def test_real_rounds_are_recorded():
    """P1-9: staged emits coarse + per-axis refine rounds, not a fixed round 1."""
    with tempfile.TemporaryDirectory() as td:
        work = Path(td) / "work"
        p = run("optimize", "--case", EXAMPLE, "--work", work, "--strategy", "staged")
        assert p.returncode == 0, p.stderr
        rounds = json.loads((work / "optimization.json").read_text(encoding="utf-8"))["search"]["rounds"]
        assert len(rounds) >= 2
        assert rounds[0]["phase"] == "coarse"
        assert any(r["phase"] == "refine" and r["added_points"] for r in rounds[1:])


def test_run_is_byte_identical_on_repeat():
    """Idempotency: same case twice yields byte-identical result.json."""
    with tempfile.TemporaryDirectory() as td:
        work, out = Path(td) / "work", Path(td) / "out"
        p = run("run", "--case", EXAMPLE, "--work", work, "--output", out)
        assert p.returncode == 0, p.stderr
        first = (out / "result.json").read_bytes()
        p = run("run", "--case", EXAMPLE, "--work", work, "--output", out)
        assert p.returncode == 0, p.stderr
        assert (out / "result.json").read_bytes() == first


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
