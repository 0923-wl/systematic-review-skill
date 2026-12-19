#!/usr/bin/env python3
"""run_case.py — single-command entrypoint for the whole case.

    python3 "$SKILL_ROOT/scripts/run_case.py"

Runs init -> build -> verify with the official default paths. Because ESS has
already written a complete, verbatim-grounded /app/work/deck-spec.json in init,
this command needs **no model authoring at all**; an agent may refine the spec
before calling build, but is not required to.

Pure standard library; no network, no credentials, no current-directory
dependency. Returns 0 only when the mechanical verification passes.
"""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULTS = {"case": "/input/case.json", "input": "/input",
           "work": "/app/work", "output": "/app/output"}


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    opts = dict(DEFAULTS)
    for i in range(0, len(argv) - 1, 2):
        k = argv[i].lstrip("-")
        if k in opts:
            opts[k] = argv[i + 1]
    steps = [
        ("init", ["init", "--case", opts["case"], "--input", opts["input"],
                  "--work", opts["work"], "--output", opts["output"]]),
        ("build", ["build", "--case", opts["case"], "--input", opts["input"],
                   "--work", opts["work"], "--output", opts["output"],
                   "--spec", str(Path(opts["work"]) / "deck-spec.json")]),
        ("verify", ["verify", "--output", opts["output"], "--case", opts["case"]]),
    ]
    report = {"entrypoint": "run_case.py", "model_authoring_steps_required": 0,
              "steps": [], "note": "Mechanical verification only; not a quality certification."}
    rc = 0
    for name, args in steps:
        p = subprocess.run([sys.executable, str(HERE / "deckstudio.py")] + args,
                           capture_output=True, text=True)
        tail = p.stdout.strip().splitlines()[-1] if p.stdout.strip() else ""
        report["steps"].append({"name": name, "returncode": p.returncode, "last_line": tail[:600]})
        if p.returncode != 0:
            rc = p.returncode
            report["failure"] = name
            if p.stderr.strip():
                report["stderr"] = p.stderr.strip()[-600:]
            break
    out = Path(opts["output"])
    for f in ("result.json", "compliance-audit.json", "validation.json",
              "direction-evidence.json", "method-ablation.json"):
        p = out / f
        if p.is_file():
            try:
                d = json.loads(p.read_text(encoding="utf-8"))
                sm = d.get("summary") or {}
                report.setdefault("summary", {})[f] = (
                    d.get("status") or d.get("verification") or
                    ("%d/%d" % (sm.get("passed", 0), sm.get("total", 0)) if "passed" in sm else
                     ("%d direction features" % sm["features"] if "features" in sm else
                      str(sm.get("gates_passing", "measured")))))
            except Exception:
                pass
    print(json.dumps(report, ensure_ascii=False, indent=1))
    return rc


if __name__ == "__main__":
    sys.exit(main())
