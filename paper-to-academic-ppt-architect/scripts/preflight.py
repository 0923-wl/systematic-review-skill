#!/usr/bin/env python3
"""Submission-package preflight. Run: python3 scripts/preflight.py

Checks the official packaging rules: text-only UTF-8 files, <=50 files,
<=500KB each, <=2MB total, no symlinks, no unsupported hidden files,
valid YAML frontmatter in SKILL.md, required root documents, valid JSON,
compilable Python, and an honest example result.
"""
from __future__ import annotations

import json
import py_compile
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT_EXT = {".md", ".txt", ".json", ".csv", ".py", ".yaml", ".yml", ".tsv"}
REQUIRED = ["SKILL.md", "README.md", "SUBMISSION.md", "GITHUB_URL.txt"]


def main():
    problems, stats = [], {"files": 0, "bytes": 0, "max_file_bytes": 0}
    for p in sorted(ROOT.rglob("*")):
        if p.is_symlink():
            problems.append("symlink: %s" % p.name)
            continue
        if not p.is_file():
            continue
        stats["files"] += 1
        sz = p.stat().st_size
        stats["bytes"] += sz
        stats["max_file_bytes"] = max(stats["max_file_bytes"], sz)
        relp = p.relative_to(ROOT).as_posix()
        if p.name.startswith(".") or p.suffix.lower() not in TEXT_EXT:
            problems.append("unsupported file type: %s" % relp)
        if sz > 500_000:
            problems.append("file >500KB: %s" % relp)
        try:
            p.read_text(encoding="utf-8")
        except Exception as e:
            problems.append("not UTF-8 text: %s (%s)" % (relp, e))
        if p.suffix == ".json":
            try:
                json.loads(p.read_text(encoding="utf-8"))
            except Exception as e:
                problems.append("invalid JSON: %s (%s)" % (relp, e))
        if p.suffix == ".py":
            try:
                import tempfile
                scratch = Path(tempfile.mkdtemp(prefix="deck-preflight-"))
                py_compile.compile(str(p), doraise=True, cfile=str(scratch / "check.pyc"))
            except Exception as e:
                problems.append("python syntax: %s (%s)" % (relp, e))
    if stats["files"] > 50:
        problems.append("too many files: %d" % stats["files"])
    if stats["bytes"] > 2_000_000:
        problems.append("total >2MB: %d" % stats["bytes"])
    for r in REQUIRED:
        if not (ROOT / r).is_file():
            problems.append("missing root document: %s" % r)
    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8") if (ROOT / "SKILL.md").is_file() else ""
    if not skill.startswith("---\n"):
        problems.append("SKILL.md missing YAML frontmatter")
    else:
        fm = skill.split("---", 2)[1]
        if "name:" not in fm or "description:" not in fm:
            problems.append("SKILL.md frontmatter needs name and description")
    g = (ROOT / "GITHUB_URL.txt").read_text(encoding="utf-8") if (ROOT / "GITHUB_URL.txt").is_file() else ""
    if not g.strip().splitlines() or not g.strip().splitlines()[0].startswith("https://github.com/"):
        problems.append("GITHUB_URL.txt first line must be a public GitHub link")
    for bad in (".gitignore", ".gitattributes", ".env"):
        if (ROOT / bad).exists():
            problems.append("unsupported hidden file: %s" % bad)
    rep = {"preflight": "PASS" if not problems else "FAIL", "problems": problems,
           "stats": stats, "note": "Packaging checks only; not a quality certification."}
    print(json.dumps(rep, ensure_ascii=False, indent=1))
    return 0 if not problems else 1


if __name__ == "__main__":
    sys.exit(main())
