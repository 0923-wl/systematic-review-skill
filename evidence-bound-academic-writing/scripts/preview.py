#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate a REAL rendered PDF/PNG preview of an editable manuscript.

Preference order:
1. LibreOffice/soffice headless conversion of the actual .docx -> PDF, then
   PyMuPDF renders real PNG page images (true Office layout preview).
2. PyMuPDF direct rendering of the Markdown manuscript with a discovered CJK font.
3. Honest preview_status.json explaining why no preview could be produced.
Never fabricates a preview file.

Usage: python preview.py <manuscript.md> <preview_dir> [manuscript.docx]
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

FONT_CANDIDATES = [
    "C:/Windows/Fonts/msyh.ttc", "C:/Windows/Fonts/simsun.ttc",
    "C:/Windows/Fonts/simhei.ttf", "C:/Windows/Fonts/msyhbd.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/System/Library/Fonts/PingFang.ttc",
]


def find_font() -> str | None:
    for p in FONT_CANDIDATES:
        if Path(p).is_file():
            return p
    return None


def wrap(text: str, font, max_width: float, size: float) -> list[str]:
    lines = []
    cur = ""
    for ch in text:
        trial = cur + ch
        if cur and font.text_length(trial, fontsize=size) > max_width:
            lines.append(cur)
            cur = ch
        else:
            cur = trial
    if cur:
        lines.append(cur)
    return lines or [""]


def try_office_render(docx_path: Path, out_dir: Path, pymupdf) -> dict | None:
    """Render the real .docx through LibreOffice when available."""
    if not docx_path.is_file():
        return None
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        return None
    try:
        proc = subprocess.run(
            [exe, "--headless", "--convert-to", "pdf", "--outdir", str(out_dir), str(docx_path)],
            capture_output=True, text=True, timeout=90, check=False,
        )
        pdf = out_dir / (docx_path.stem + ".pdf")
        if proc.returncode != 0 or not pdf.is_file() or pdf.stat().st_size < 100:
            return None
        target = out_dir / "preview.pdf"
        if pdf.resolve() != target.resolve():
            pdf.replace(target)
        files = [str(target)]
        doc = pymupdf.open(str(target))
        for i, pg in enumerate(doc, 1):
            png = out_dir / f"preview_p{i}.png"
            pg.get_pixmap(dpi=110).save(str(png))
            files.append(str(png))
        pages = len(doc)
        doc.close()
        return {"available": True, "method": "libreoffice_docx_to_pdf", "pages": pages, "files": files}
    except Exception:
        return None


def main() -> int:
    if len(sys.argv) not in (3, 4):
        print("Usage: python preview.py <manuscript.md> <preview_dir> [manuscript.docx]", file=sys.stderr)
        return 2
    src, out_dir = Path(sys.argv[1]), Path(sys.argv[2])
    docx_path = Path(sys.argv[3]) if len(sys.argv) == 4 else src.with_suffix(".docx")
    out_dir.mkdir(parents=True, exist_ok=True)
    status = {"available": False, "source": str(src), "docx": str(docx_path),
              "reason": None, "method": None, "files": []}

    try:
        import pymupdf  # type: ignore
    except ImportError:
        try:
            import fitz as pymupdf  # type: ignore
        except ImportError:
            pymupdf = None

    if pymupdf is not None:
        office = try_office_render(docx_path, out_dir, pymupdf)
        if office:
            status.update(office)
            status["reason"] = None
            (out_dir / "preview_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
            print(json.dumps({"available": True, "method": status["method"], "files": status["files"]}, ensure_ascii=False))
            return 0

    if pymupdf is None:
        status["reason"] = "PyMuPDF not installed; no rendered preview generated"
        (out_dir / "preview_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(status, ensure_ascii=False))
        return 0

    font_path = find_font()
    if not font_path:
        status["reason"] = "no usable font file discovered; no rendered preview generated"
        (out_dir / "preview_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps(status, ensure_ascii=False))
        return 0

    try:
        font = pymupdf.Font(fontfile=font_path)
        doc = pymupdf.open()
        page_w, page_h = 595, 842
        left, top, right, bottom = 56, 56, 56, 56
        max_w = page_w - left - right
        page = doc.new_page(width=page_w, height=page_h)
        y = top
        text = src.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        for raw in text.split("\n"):
            line = raw.rstrip()
            size = 10.5
            if line.startswith("# "):
                size = 16
                line = line[2:].strip()
            elif line.startswith("## "):
                size = 13
                line = line[3:].strip()
            elif line.startswith("### "):
                size = 11.5
                line = line[4:].strip()
            elif re.match(r"^(图|表|Fig\.?|Figure|Table)\s*\d+", line.strip(), re.I):
                size = 9.5
            elif not line.strip():
                y += 5
                continue
            for seg in wrap(line, font, max_w, size):
                if y + size + 4 > page_h - bottom:
                    page = doc.new_page(width=page_w, height=page_h)
                    y = top
                page.insert_text((left, y + size), seg, fontsize=size, fontfile=font_path)
                y += size + 5
        pdf_path = out_dir / "preview.pdf"
        doc.save(str(pdf_path))
        for i, pg in enumerate(doc, 1):
            png = out_dir / f"preview_p{i}.png"
            pg.get_pixmap(dpi=110).save(str(png))
            status["files"].append(str(png))
        doc.close()
        status["available"] = True
        status["method"] = "pymupdf_markdown_render"
        status["font"] = font_path
        status["reason"] = None
        status["files"].insert(0, str(pdf_path))
    except Exception as exc:
        status["reason"] = f"preview rendering failed: {type(exc).__name__}: {exc}"

    (out_dir / "preview_status.json").write_text(json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({"available": status["available"], "files": status["files"], "reason": status["reason"]}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
