#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Real diff and change records for revise/proofread academic writing tasks.

Usage: python diff.py <before.md> <after.md> <diff_out.md> [change_records.json]

Produces a unified diff, structured change records, and structural preservation
checks (heading hierarchy, figure/table numbering, citation format).
Pure Python 3 standard library; no network access.
"""
from __future__ import annotations

import difflib
import json
import re
import sys
from pathlib import Path

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$", re.M)
FIG_RE = re.compile(r"(?:图|Fig\.?|Figure)\s*(\d+)", re.I)
TAB_RE = re.compile(r"(?:表|Table)\s*(\d+)", re.I)
CITE_STYLE_RES = {
    "numeric_bracket": re.compile(r"(?<!\[@)\[\d+(?:\s*[,，\-–]\s*\d+)*\]"),
    "author_year": re.compile(r"\([A-Z][A-Za-z\-]+(?:,\s*(?:19|20)\d{2}[a-z]?)\)"),
    "pandoc_key": re.compile(r"\[@[A-Za-z0-9_:.\-]+\]"),
}


def structure_summary(text: str) -> dict:
    headings = [(len(m.group(1)), m.group(2).strip()) for m in HEADING_RE.finditer(text)]
    return {
        "headings": headings,
        "heading_levels": [lvl for lvl, _ in headings],
        "figure_numbers": sorted({int(x) for x in FIG_RE.findall(text)}),
        "table_numbers": sorted({int(x) for x in TAB_RE.findall(text)}),
        "citation_styles": sorted(k for k, pat in CITE_STYLE_RES.items() if pat.search(text)),
    }


def main() -> int:
    if len(sys.argv) not in (4, 5):
        print("Usage: python diff.py <before.md> <after.md> <diff_out.md> [change_records.json]", file=sys.stderr)
        return 2
    before_p, after_p, diff_p = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
    records_p = Path(sys.argv[4]) if len(sys.argv) == 5 else None
    before = before_p.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    after = after_p.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")

    diff_lines = list(difflib.unified_diff(
        before.splitlines(), after.splitlines(),
        fromfile=before_p.name, tofile=after_p.name, lineterm="", n=3,
    ))
    diff_p.write_text("\n".join(diff_lines) + ("\n" if diff_lines else ""), encoding="utf-8")

    blocks = []
    cur = None
    for line in diff_lines[2:]:
        if line.startswith("@@"):
            if cur:
                blocks.append(cur)
            cur = {"hunk": line, "removed": [], "added": []}
        elif cur is not None:
            if line.startswith("-"):
                cur["removed"].append(line[1:])
            elif line.startswith("+"):
                cur["added"].append(line[1:])
    if cur:
        blocks.append(cur)

    records = []
    for i, b in enumerate(blocks, 1):
        if not b["removed"] and not b["added"]:
            continue
        action = "revise" if b["removed"] and b["added"] else ("delete" if b["removed"] else "create")
        records.append({
            "order": i,
            "target": f"{after_p.name}:{b['hunk']}",
            "action": action,
            "before": "\n".join(b["removed"])[:2000] or None,
            "after": "\n".join(b["added"])[:2000] or None,
            "basis": "unified_diff between provided draft and revised manuscript",
        })

    sb, sa = structure_summary(before), structure_summary(after)
    preservation = {
        "heading_hierarchy_preserved": sb["heading_levels"] == sa["heading_levels"],
        "figure_numbering_preserved": sb["figure_numbers"] == sa["figure_numbers"],
        "table_numbering_preserved": sb["table_numbers"] == sa["table_numbers"],
        "citation_format_preserved": sb["citation_styles"] == sa["citation_styles"],
        "before": {k: v for k, v in sb.items() if k != "headings"},
        "after": {k: v for k, v in sa.items() if k != "headings"},
        "note": "If any preservation flag is False, verify the change is explicitly required by task.md and record it in change_records.",
    }
    payload = {"diff_path": diff_p.name, "change_count": len(records),
               "change_records": records, "preservation": preservation}
    if records_p:
        records_p.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"diff_lines": len(diff_lines), "change_count": len(records),
                      "preservation": {k: v for k, v in preservation.items()
                                       if k.endswith("_preserved")}}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
