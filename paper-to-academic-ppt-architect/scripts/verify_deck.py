#!/usr/bin/env python3
"""Standalone reviewer entrypoint: re-check the delivered deck without editing it.

    python3 "$SKILL_ROOT/scripts/verify_deck.py" --output /app/output --case /input/case.json
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import deckstudio


def main():
    ap = argparse.ArgumentParser(description="Independent verification of a delivered deck")
    ap.add_argument("--output", default="/app/output")
    ap.add_argument("--case", default="/input/case.json")
    a = ap.parse_args()
    return deckstudio.cmd_verify(a)


if __name__ == "__main__":
    sys.exit(main())
