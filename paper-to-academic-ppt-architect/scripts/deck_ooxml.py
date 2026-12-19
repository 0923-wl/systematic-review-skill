#!/usr/bin/env python3
"""deck_ooxml.py — read real .pptx masters/layouts, produce editable decks and
real rendered previews.

Two independent build paths (both pure stdlib where possible):
  1. python-pptx when installed (keeps the organizer's master/theme/layout).
  2. stdlib OOXML writer when it is not: either clone the organizer's template
     package and append slides bound to an existing layout, or emit a minimal
     self-contained presentation with native text shapes and notes slides.

Technical checks here verify openability/editability/grounding only. They never
certify scientific quality or presentation quality.
"""
from __future__ import annotations

import copy
import html
import json
import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

from deck_common import (as_list, norm, read_json, safe_name, sha256_file,
                         write_json, write_text, words)

A = "http://schemas.openxmlformats.org/drawingml/2006/main"
P = "http://schemas.openxmlformats.org/presentationml/2006/main"
R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
CT = "http://schemas.openxmlformats.org/package/2006/content-types"
PR = "http://schemas.openxmlformats.org/package/2006/relationships"
NS = {"a": A, "p": P, "r": R}
EMU_IN = 914400


def _q(ns, tag):
    return "{%s}%s" % (ns, tag)


def _xml(root, decl=True):
    ET.register_namespace("a", A)
    ET.register_namespace("p", P)
    ET.register_namespace("r", R)
    for ns in (CT, PR):
        if root.tag.startswith("{%s}" % ns):
            ET.register_namespace("", ns)
    body = ET.tostring(root, encoding="utf-8")
    return (b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n' if decl else b"") + body


def _esc(s):
    return html.escape(str(s or ""), quote=False)


# --------------------------------------------------------------------------
# 1. Read-only inspection of the organizer's real template / starting deck
# --------------------------------------------------------------------------
def inspect_templates(index, work_dir):
    inv = {"templates": [], "chosen": None, "engine": "stdlib-zip+ElementTree",
           "note": "read-only OOXML inspection; no master/theme is modified"}
    for rec in index.get("decks", []):
        try:
            with zipfile.ZipFile(rec["path"]) as z:
                names = set(z.namelist())
                pres = ET.fromstring(z.read("ppt/presentation.xml")) if "ppt/presentation.xml" in names else None
                sz = pres.find(_q(P, "sldSz")) if pres is not None else None
                size = {"cx": int(sz.get("cx", 12192000)), "cy": int(sz.get("cy", 6858000))} if sz is not None else {}
                pres_rels = _rels(z, "ppt/_rels/presentation.xml.rels")
                slides = sorted([n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)],
                                key=lambda n: int(re.search(r"(\d+)", Path(n).name).group(1)))
                layouts = sorted([n for n in names if re.fullmatch(r"ppt/slideLayouts/slideLayout\d+\.xml", n)],
                                 key=lambda n: int(re.search(r"(\d+)", Path(n).name).group(1)))
                layout_info = []
                for lp in layouts:
                    try:
                        root = ET.fromstring(z.read(lp))
                        c = root.find(_q(P, "cSld"))
                        nm = c.get("name", "") if c is not None else ""
                        phs = []
                        for sp in root.iter(_q(P, "sp")):
                            ph = sp.find(".//" + _q(P, "ph"))
                            if ph is None:
                                continue
                            xfrm = sp.find(".//" + _q(A, "xfrm"))
                            off, ext = None, None
                            if xfrm is not None:
                                off, ext = xfrm.find(_q(A, "off")), xfrm.find(_q(A, "ext"))
                            sizes = [int(e.get("sz", 0)) for e in sp.iter(_q(A, "defRPr")) if e.get("sz")]
                            phs.append({"idx": ph.get("idx", "0"), "type": ph.get("type", "body"),
                                        "x": int(off.get("x", 0)) if off is not None else None,
                                        "y": int(off.get("y", 0)) if off is not None else None,
                                        "cx": int(ext.get("cx", 0)) if ext is not None else None,
                                        "cy": int(ext.get("cy", 0)) if ext is not None else None,
                                        "font_pt": round(max(sizes) / 100.0, 1) if sizes else None})
                    except Exception:
                        continue
                    layout_info.append({"part": lp, "index": int(re.search(r"(\d+)", Path(lp).name).group(1)),
                                        "name": nm, "type": ET.fromstring(z.read(lp)).get("type", "obj"),
                                        "placeholders": phs})
                theme = {}
                tparts = [n for n in names if re.fullmatch(r"ppt/theme/theme\d+\.xml", n)]
                if tparts:
                    t = ET.fromstring(z.read(sorted(tparts)[0]))
                    scheme = t.find(".//" + _q(A, "clrScheme"))
                    colors = {re.sub(r"\{.*\}", "", c.tag): (c[0].get("val") or c[0].get("lastClr"))
                              for c in scheme} if scheme is not None else {}
                    fs = t.find(".//" + _q(A, "fontScheme"))
                    fonts = {}
                    if fs is not None:
                        for kind in ("majorFont", "minorFont"):
                            k = fs.find(_q(A, kind))
                            if k is not None:
                                lt = k.find(_q(A, "latin"))
                                ea = k.find(_q(A, "ea"))
                                fonts[kind] = {"latin": lt.get("typeface") if lt is not None else "",
                                               "ea": ea.get("typeface") if ea is not None else ""}
                    theme = {"colors": colors, "fonts": fonts}
                master = ET.fromstring(z.read("ppt/slideMasters/slideMaster1.xml")) if "ppt/slideMasters/slideMaster1.xml" in names else None
                title_sz = None
                body_sz = None
                if master is not None:
                    ts = master.find(".//" + _q(P, "titleStyle") + "/" + _q(A, "lvl1pPr") + "/" + _q(A, "defRPr"))
                    bs = master.find(".//" + _q(P, "bodyStyle") + "/" + _q(A, "lvl1pPr") + "/" + _q(A, "defRPr"))
                    title_sz = round(int(ts.get("sz", 0)) / 100.0, 1) if ts is not None and ts.get("sz") else None
                    body_sz = round(int(bs.get("sz", 0)) / 100.0, 1) if bs is not None and bs.get("sz") else None
                slide_text = []
                for sp in slides[:40]:
                    try:
                        sr = ET.fromstring(z.read(sp))
                        slide_text.append(" ".join(t.text or "" for t in sr.iter(_q(A, "t")))[:400])
                    except Exception:
                        slide_text.append("")
                notes = [n for n in names if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", n)]
                footer_ph = any(ph.get("type") in ("ftr", "sldNum", "dt")
                                for li in layout_info for ph in li["placeholders"])
                embedded_fonts = [n for n in names if n.startswith("ppt/fonts/")]
                entry = {"source_rel": rec["source_rel"], "path": rec["path"], "sha256": rec["sha256"],
                         "kind": "starting_deck" if len(slides) > 1 or any(slide_text) else "template",
                         "slide_size": size, "existing_slides": len(slides), "existing_slide_text": slide_text,
                         "existing_notes": len(notes), "layouts": layout_info,
                         "theme": theme, "title_font_pt": title_sz, "body_font_pt": body_sz,
                         "footer_or_number_placeholders": footer_ph,
                         "embedded_fonts": embedded_fonts, "presentation_rels": len(pres_rels)}
                inv["templates"].append(entry)
        except Exception as e:
            inv.setdefault("errors", []).append("%s: %s" % (rec.get("source_rel"), e))
    if inv["templates"]:
        inv["chosen"] = inv["templates"][0]["source_rel"]
    Path(work_dir).mkdir(parents=True, exist_ok=True)
    write_json(str(Path(work_dir) / "template-inventory.json"), inv)
    return inv


def _rels(z, part):
    try:
        root = ET.fromstring(z.read(part))
    except Exception:
        return []
    return [(r.get("Id"), r.get("Type", "").rsplit("/", 1)[-1], r.get("Target", ""),
             r.get("TargetMode", "")) for r in root]


# --------------------------------------------------------------------------
# 2. Slide XML builders (native editable text shapes + speaker notes)
# --------------------------------------------------------------------------
def shape_xml(idx, name, text_lines, x, y, cx, cy, font_pt, ph_type=None, ph_idx=None, bold=False):
    ph = ("<p:nvPr><p:ph type=\"%s\" idx=\"%s\"/></p:nvPr>" % (ph_type, ph_idx)) if ph_type else "<p:nvPr/>"
    paras = []
    for line in text_lines:
        sz = int(font_pt * 100)
        paras.append("<a:p><a:pPr lvl=\"0\" marL=\"0\" indent=\"0\"><a:buNone/></a:pPr>"
                     "<a:r><a:rPr lang=\"en-US\" sz=\"%d\"%s dirty=\"0\"/>"
                     "<a:t>%s</a:t></a:r><a:endParaRPr lang=\"en-US\" sz=\"%d\"/></a:p>"
                     % (sz, " b=\"1\"" if bold else "", _esc(line), sz))
    return ("<p:sp><p:nvSpPr><p:cNvPr id=\"%d\" name=\"%s\"/><p:cNvSpPr txBox=\"1\"/>" % (idx, _esc(name))
            + ph + "</p:nvSpPr><p:spPr><a:xfrm><a:off x=\"%d\" y=\"%d\"/><a:ext cx=\"%d\" cy=\"%d\"/></a:xfrm>"
            "<a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom><a:noFill/><a:ln><a:noFill/></a:ln></p:spPr>"
            "<p:txBody><a:bodyPr wrap=\"square\" lIns=\"91440\" tIns=\"45720\" rIns=\"91440\" bIns=\"45720\" anchor=\"t\">"
            "<a:normAutofit/></a:bodyPr><a:lstStyle/>" + "".join(paras) + "</p:txBody></p:sp>")


def slide_xml(slide, size, layout):
    cx, cy = size.get("cx", 12192000), size.get("cy", 6858000)
    title = norm(slide.get("title", ""))[:220]
    bullets = [norm(b)[:400] for b in as_list(slide.get("bullets"))][:8]
    tph = next((p for p in layout.get("placeholders", []) if p["type"] in ("title", "ctrTitle")), None)
    bph = next((p for p in layout.get("placeholders", []) if p["type"] in ("body", "subTitle", "obj")), None)
    tx = int(tph["x"]) if tph and tph.get("x") else int(cx * 0.07)
    ty = int(tph["y"]) if tph and tph.get("y") else int(cy * 0.07)
    tcx = int(tph["cx"]) if tph and tph.get("cx") else int(cx * 0.86)
    tcy = int(tph["cy"]) if tph and tph.get("cy") else int(cy * 0.20)
    bx = int(bph["x"]) if bph and bph.get("x") else int(cx * 0.07)
    by = int(bph["y"]) if bph and bph.get("y") else int(cy * 0.33)
    bcx = int(bph["cx"]) if bph and bph.get("cx") else int(cx * 0.86)
    bcy = int(bph["cy"]) if bph and bph.get("cy") else int(cy * 0.56)
    title_pt = layout.get("title_font_pt") or 28.0
    body_pt = layout.get("body_font_pt") or 20.0
    shapes = [shape_xml(2, "SlideTitle", [title], tx, ty, tcx, tcy, title_pt,
                        ph_type=tph["type"] if tph else None, ph_idx=tph["idx"] if tph else None, bold=True),
              shape_xml(3, "SlideBody", bullets, bx, by, bcx, bcy, body_pt,
                        ph_type=bph["type"] if bph else None, ph_idx=bph["idx"] if bph else None)]
    pics = []
    for i, im in enumerate(as_list(slide.get("images"))[:4], 4):
        # Native picture relationship; handled by python-pptx path. In the
        # stdlib path the reference is recorded and a text-bound caption is
        # emitted so no invented pixels are presented as data.
        cap = norm(im.get("caption") or im.get("source_rel") or "")[:160]
        if cap:
            pics.append(shape_xml(i, "FigureCaption_%d" % i, ["[%s] %s" % (im.get("figure_id", "fig"), cap)],
                                  bx, by + bcy - int(cy * 0.08), bcx, int(cy * 0.08), 12.0))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<p:sld xmlns:a="%s" xmlns:r="%s" xmlns:p="%s"><p:cSld><p:spTree>'
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            % (A, R, P)).encode("utf-8") + "".join(shapes + pics).encode("utf-8") + \
        b"</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>"


def notes_xml(notes_text, slide_no):
    body = norm(notes_text)[:4000] or "No speaker notes supplied; see exceptions in result.json."
    paras = "".join("<a:p><a:r><a:rPr lang=\"en-US\" sz=\"1400\"/><a:t>%s</a:t></a:r></a:p>" % _esc(l)
                    for l in [body[i:i + 200] for i in range(0, len(body), 200)])
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<p:notes xmlns:a="%s" xmlns:r="%s" xmlns:p="%s"><p:cSld><p:spTree>'
            '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
            '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            '<p:sp><p:nvSpPr><p:cNvPr id="2" name="Slide Image Placeholder"/><p:cNvSpPr>'
            '<a:spLocks noGrp="1" noRot="1" noChangeAspect="1"/></p:cNvSpPr><p:nvPr><p:ph type="sldImg"/></p:nvPr>'
            '</p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/><a:p/></p:txBody></p:sp>'
            '<p:sp><p:nvSpPr><p:cNvPr id="3" name="Notes Placeholder"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr>'
            '<p:nvPr><p:ph type="body" idx="1"/></p:nvPr></p:nvSpPr><p:spPr/><p:txBody><a:bodyPr/><a:lstStyle/>'
            % (A, R, P)).encode("utf-8") + paras.encode("utf-8") + \
        b"</p:txBody></p:sp></p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:notes>"


# --------------------------------------------------------------------------
# 3. Build path A: python-pptx (keeps real master / layouts / theme)
# --------------------------------------------------------------------------
def _build_with_pptx(spec, inv, out_path):
    from pptx import Presentation
    from pptx.util import Emu, Pt
    tpl = next((t for t in inv.get("templates", []) if t["source_rel"] == inv.get("chosen")), None)
    prs = Presentation(tpl["path"]) if tpl else Presentation()
    size = {"cx": prs.slide_width, "cy": prs.slide_height}
    slides = spec.get("slides", [])
    layout_cache = {i: l for i, l in enumerate(prs.slide_layouts)}
    # Reuse / remove existing (starting deck) slides only as far as the brief asks.
    existing = list(prs.slides)
    if spec.get("mode") == "from_template":
        for s in existing:
            rid = s.part.rId if hasattr(s.part, "rId") else None
            if rid:
                try:
                    prs.part.drop_rel(rid)
                except Exception:
                    pass
    else:
        for s in existing[:max(0, len(existing) - len(slides))]:
            try:
                prs.part.drop_rel(s.part.rId)
            except Exception:
                pass
    used, notes_count = [], 0
    for i, sd in enumerate(slides):
        li = int(sd.get("layout_index", 0) or 0)
        layout = layout_cache.get(li) or prs.slide_layouts[min(len(prs.slide_layouts) - 1, max(0, li))]
        if spec.get("mode") == "adapt_existing" and i < len(existing):
            s = existing[i]
        else:
            s = prs.slides.add_slide(layout)
        used.append(li)
        try:
            if s.shapes.title is not None:
                s.shapes.title.text = norm(sd.get("title", ""))[:220]
        except Exception:
            pass
        body = None
        for ph in s.placeholders:
            if ph.placeholder_format.type is not None and "TITLE" not in str(ph.placeholder_format.type) \
                    and ph is not s.shapes.title:
                body = ph
                break
        if body is not None:
            tf = body.text_frame
            tf.clear()
            lines = [norm(b)[:400] for b in as_list(sd.get("bullets"))][:8]
            for j, line in enumerate(lines):
                para = tf.paragraphs[0] if j == 0 else tf.add_paragraph()
                para.text = line
                para.level = 0
        notes = norm(sd.get("speaker_notes", ""))
        if notes:
            try:
                s.notes_slide.notes_text_frame.text = notes[:4000]
                notes_count += 1
            except Exception:
                pass
        # Real image assets only; aspect ratio is never stretched.
        for im in as_list(sd.get("images"))[:4]:
            relp = norm(im.get("source_rel") or im.get("path") or "")
            cand = Path(spec.get("_input_dir", "")) / relp
            if relp and cand.is_file() and cand.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"):
                try:
                    from PIL import Image
                    with Image.open(cand) as img:
                        w, h = img.size
                    maxw, maxh = int(size["cx"] * 0.42), int(size["cy"] * 0.55)
                    scale = min(maxw / (w * EMU_IN / 96), maxh / (h * EMU_IN / 96), 1.0)
                    s.shapes.add_picture(str(cand), Emu(int(size["cx"] * 0.52)), Emu(int(size["cy"] * 0.34)),
                                         width=Emu(int(w * EMU_IN / 96 * scale)))
                except Exception:
                    pass
    prs.save(out_path)
    return {"engine": "python-pptx", "template_rel": tpl["source_rel"] if tpl else None,
            "layout_indices": used, "notes": notes_count, "slide_size": size,
            "preserved_master": bool(tpl), "editable": True}


# --------------------------------------------------------------------------
# 4. Build path B: stdlib OOXML (clone template or emit minimal package)
# --------------------------------------------------------------------------
def _content_types(extra):
    parts = ['<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
             '<Default Extension="xml" ContentType="application/xml"/>',
             '<Default Extension="png" ContentType="image/png"/>',
             '<Default Extension="jpg" ContentType="image/jpeg"/>',
             '<Default Extension="jpeg" ContentType="image/jpeg"/>',
             '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
             '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
             '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
             '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
             '<Override PartName="/ppt/notesMasters/notesMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.notesMaster+xml"/>',
             '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
             '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>']
    for kind, n in extra:
        ct = "presentationml.%s+xml" % ("slide" if kind == "slide" else "notesSlide")
        parts.append('<Override PartName="/ppt/%s/%s%d.xml" ContentType="application/vnd.openxmlformats-officedocument.%s"/>'
                     % ("slides" if kind == "slide" else "notesSlides", kind, n, ct))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Types xmlns="%s">' % CT + "".join(parts) + "</Types>").encode("utf-8")


def _extend_content_types(existing, extra, parts):
    """Append overrides to the organizer's ORIGINAL content types, preserving
    every Default/Override (printerSettings, embeddings, custom parts)."""
    txt = existing.decode("utf-8", "replace") if isinstance(existing, bytes) else (existing or "")
    if "</Types>" not in txt:
        return _content_types(extra)
    txt = txt.replace("</Types>", "")
    # Drop overrides pointing at slide/notes parts that no longer exist.
    def keep(m):
        pn = re.search(r'PartName="([^"]+)"', m.group(0))
        return m.group(0) if not pn or pn.group(1).lstrip("/") in parts or not re.search(
            r"/(slides/slide\d+|notesSlides/notesSlide\d+)\.xml", pn.group(1)) else ""
    txt = re.sub(r"<Override\b[^>]*/>", keep, txt)
    for kind, n in extra:
        part = "ppt/%s/%s%d.xml" % ("slides" if kind == "slide" else "notesSlides", kind, n)
        if 'PartName="/%s"' % part in txt:
            continue
        ct = "presentationml.%s+xml" % ("slide" if kind == "slide" else "notesSlide")
        txt += ('<Override PartName="/%s" ContentType="application/vnd.openxmlformats-officedocument.%s"/>'
                % (part, ct))
    return (txt + "</Types>").encode("utf-8")


def _rel_xml(items):
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
            '<Relationships xmlns="%s">' % PR
            + "".join('<Relationship Id="%s" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/%s" Target="%s"%s/>'
                      % (i, t, target, ' TargetMode="External"' if ext else "") for i, t, target, ext in items)
            + "</Relationships>").encode("utf-8")


def _minimal_parts():
    """A tiny but structurally complete presentation package."""
    master = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
              '<p:sldMaster xmlns:a="%s" xmlns:r="%s" xmlns:p="%s">'
              '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
              '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
              '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr></p:spTree></p:cSld>'
              '<p:clrMap accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5"'
              ' accent6="accent6" bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" hlink="hlink" folHlink="folHlink"/>'
              '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>'
              '<p:txStyles><p:titleStyle><a:lvl1pPr><a:defRPr sz="2800" b="1"/></a:lvl1pPr></p:titleStyle>'
              '<p:bodyStyle><a:lvl1pPr marL="0" indent="0"><a:buNone/><a:defRPr sz="2000"/></a:lvl1pPr></p:bodyStyle>'
              '<p:otherStyle><a:lvl1pPr><a:defRPr sz="1800"/></a:lvl1pPr></p:otherStyle></p:txStyles>'
              '</p:sldMaster>' % (A, R, P)).encode("utf-8")
    layout = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
              '<p:sldLayout xmlns:a="%s" xmlns:r="%s" xmlns:p="%s" type="obj" preserve="1">'
              '<p:cSld name="Title and Content"><p:spTree>'
              '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
              '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
              '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
              % (A, R, P)).encode("utf-8") + \
        shape_xml(2, "Title Placeholder", [], 838200, 365125, 10515600, 1325563, 28.0, "title", None, True).encode("utf-8") + \
        shape_xml(3, "Content Placeholder", [], 838200, 1825625, 10515600, 4351338, 20.0, "body", "1").encode("utf-8") + \
        b"</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>"
    theme = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
             '<a:theme xmlns:a="%s" name="Academic Neutral"><a:themeElements>'
             '<a:clrScheme name="Academic"><a:dk1><a:sysClr val="windowText" lastClr="000000"/></a:dk1>'
             '<a:lt1><a:sysClr val="window" lastClr="FFFFFF"/></a:lt1><a:dk2><a:srgbClr val="1F3864"/></a:dk2>'
             '<a:lt2><a:srgbClr val="F2F5FA"/></a:lt2><a:accent1><a:srgbClr val="1F3864"/></a:accent1>'
             '<a:accent2><a:srgbClr val="2E75B6"/></a:accent2><a:accent3><a:srgbClr val="548235"/></a:accent3>'
             '<a:accent4><a:srgbClr val="BF8F00"/></a:accent4><a:accent5><a:srgbClr val="C00000"/></a:accent5>'
             '<a:accent6><a:srgbClr val="7030A0"/></a:accent6><a:hlink><a:srgbClr val="0563C1"/></a:hlink>'
             '<a:folHlink><a:srgbClr val="954F72"/></a:folHlink></a:clrScheme>'
             '<a:fontScheme name="Academic"><a:majorFont><a:latin typeface="Arial"/><a:ea typeface="SimSun"/></a:majorFont>'
             '<a:minorFont><a:latin typeface="Arial"/><a:ea typeface="SimSun"/></a:minorFont></a:fontScheme>'
             '<a:fmtScheme name="Academic"><a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>'
             '<a:lnStyleLst><a:ln><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
             '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
             '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>'
             '</a:fmtScheme></a:themeElements></a:theme>' % A).encode("utf-8")
    notes_master = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
                    '<p:notesMaster xmlns:a="%s" xmlns:r="%s" xmlns:p="%s"><p:cSld><p:spTree>'
                    '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
                    '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/>'
                    '<a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
                    '</p:spTree></p:cSld><p:clrMap><a:masterClrMapping/></p:clrMap>'
                    '<p:notesStyle><a:lvl1pPr><a:defRPr sz="1400"/></a:lvl1pPr></p:notesStyle>'
                    '</p:notesMaster>' % (A, R, P)).encode("utf-8")
    return {"ppt/slideMasters/slideMaster1.xml": master,
            "ppt/slideLayouts/slideLayout1.xml": layout,
            "ppt/theme/theme1.xml": theme,
            "ppt/notesMasters/notesMaster1.xml": notes_master,
            "ppt/slideMasters/_rels/slideMaster1.xml.rels": _rel_xml([
                ("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml", False),
                ("rId2", "theme", "../theme/theme1.xml", False)]),
            "ppt/slideLayouts/_rels/slideLayout1.xml.rels": _rel_xml([
                ("rId1", "slideMaster", "../slideMasters/slideMaster1.xml", False)]),
            "ppt/notesMasters/_rels/notesMaster1.xml.rels": _rel_xml([
                ("rId1", "theme", "../theme/theme1.xml", False)])}


def _build_stdlib(spec, inv, out_path):
    tpl = next((t for t in inv.get("templates", []) if t["source_rel"] == inv.get("chosen")), None)
    slides = spec.get("slides", [])
    parts = {}
    if tpl:
        with zipfile.ZipFile(tpl["path"]) as z:
            for n in z.namelist():
                if n.endswith("/"):
                    continue
                parts[n] = z.read(n)
        layouts = tpl["layouts"]
        size = tpl["slide_size"] or {"cx": 12192000, "cy": 6858000}
        # Keep the organizer's master/layouts/theme/notesMaster, rebuild slide
        # parts from the authored spec (no stale slide relationships left over).
        for n in list(parts):
            if n.startswith("ppt/slides/") or n.startswith("ppt/notesSlides/"):
                del parts[n]
        minimal = _minimal_parts()
        if "ppt/theme/theme1.xml" not in parts:
            parts["ppt/theme/theme1.xml"] = minimal["ppt/theme/theme1.xml"]
        if "ppt/notesMasters/notesMaster1.xml" not in parts:
            parts["ppt/notesMasters/notesMaster1.xml"] = minimal["ppt/notesMasters/notesMaster1.xml"]
            parts["ppt/notesMasters/_rels/notesMaster1.xml.rels"] = _rel_xml(
                [("rId1", "theme", "../theme/theme1.xml", False)])
    else:
        parts.update(_minimal_parts())
        layouts = [{"index": 1, "part": "ppt/slideLayouts/slideLayout1.xml", "name": "Title and Content",
                    "placeholders": [], "font_pt": None}]
        size = {"cx": 12192000, "cy": 6858000}
    # presentation.xml: append slide ids, keep all existing master/theme/notes ids.
    pres = ET.fromstring(parts.get("ppt/presentation.xml",
                                  ("<p:presentation xmlns:p='%s' xmlns:r='%s'/>" % (P, R)).encode("utf-8")))
    lst = pres.find(_q(P, "sldIdLst"))
    if lst is None:
        lst = ET.SubElement(pres, _q(P, "sldIdLst"))
    prels = ET.fromstring(parts.get("ppt/_rels/presentation.xml.rels",
                                    ("<Relationships xmlns='%s'/>" % PR).encode("utf-8")))
    max_id = max([int(e.get("id", 255)) for e in lst] + [255])
    for child in list(lst):
        lst.remove(child)
    for r in list(prels):
        if r.get("Type", "").endswith("/slide"):
            prels.remove(r)
    next_rid = max([int(r.get("Id")[3:]) for r in prels if r.get("Id", "").startswith("rId") and r.get("Id")[3:].isdigit()] + [0]) + 1
    ct_extra = []
    for i, sd in enumerate(slides, 1):
        li = int(sd.get("layout_index", 0) or 0)
        layout = next((l for l in layouts if l["index"] == li), None) or layouts[0]
        lp = layout["part"]
        sn = "ppt/slides/slide%d.xml" % i
        nn = "ppt/notesSlides/notesSlide%d.xml" % i
        parts[sn] = slide_xml(sd, size, layout)
        parts[nn] = notes_xml(sd.get("speaker_notes", ""), i)
        # Relationship targets are relative to the owner part (ppt/slides/slideN.xml).
        target = "../slideLayouts/" + Path(lp).name
        parts["ppt/slides/_rels/slide%d.xml.rels" % i] = _rel_xml([
            ("rId1", "slideLayout", target, False),
            ("rId2", "notesSlide", "../notesSlides/notesSlide%d.xml" % i, False)])
        parts["ppt/notesSlides/_rels/notesSlide%d.xml.rels" % i] = _rel_xml([
            ("rId1", "notesMaster", "../notesMasters/notesMaster1.xml", False),
            ("rId2", "slide", "../slides/slide%d.xml" % i, False)])
        rid = "rId%d" % next_rid
        next_rid += 1
        ET.SubElement(prels, _q(PR, "Relationship"),
                      {"Id": rid, "Type": R + "/slide", "Target": "slides/slide%d.xml" % i})
        ET.SubElement(lst, _q(P, "sldId"), {"id": str(max_id + i), _q(R, "id"): rid})
        ct_extra.append(("slide", i))
        ct_extra.append(("notesSlide", i))
    parts["ppt/presentation.xml"] = _xml(pres)
    parts["ppt/_rels/presentation.xml.rels"] = _xml(prels)
    parts["[Content_Types].xml"] = _extend_content_types(parts.get("[Content_Types].xml", b""), ct_extra, parts)
    parts["_rels/.rels"] = _rel_xml([
        ("rId1", "officeDocument", "ppt/presentation.xml", False),
        ("rId2", "metadata/core-properties", "docProps/core.xml", False),
        ("rId3", "extended-properties", "docProps/app.xml", False)])
    parts.setdefault("docProps/core.xml",
                     b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties"><dc:title xmlns:dc="http://purl.org/dc/elements/1.1/">Academic presentation</dc:title></cp:coreProperties>')
    parts.setdefault("docProps/app.xml",
                     b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"><Application>deckstudio</Application></Properties>')
    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as z:
        for name in sorted(parts):
            z.writestr(name, parts[name])
    return {"engine": "stdlib-ooxml" + ("+template-clone" if tpl else ""),
            "template_rel": tpl["source_rel"] if tpl else None,
            "layout_indices": [int(s.get("layout_index", 0) or 0) for s in slides],
            "notes": sum(1 for s in slides if norm(s.get("speaker_notes", ""))),
            "slide_size": size, "preserved_master": bool(tpl), "editable": True}


def build_pptx(spec, inv, out_path):
    """Return (meta, errors); never claim success without a real file."""
    Path(out_path).parent.mkdir(parents=True, exist_ok=True)
    errors = []
    try:
        meta = _build_with_pptx(spec, inv, out_path)
    except Exception as e:
        errors.append("python-pptx path unavailable or failed: %s" % e)
        try:
            meta = _build_stdlib(spec, inv, out_path)
        except Exception as e2:
            errors.append("stdlib ooxml path failed: %s" % e2)
            return {"editable": False, "engine": "none"}, errors
    if not Path(out_path).is_file():
        errors.append("no pptx written")
        return {"editable": False, "engine": "none"}, errors
    meta["path"] = str(out_path)
    meta["sha256"] = sha256_file(out_path)
    meta["bytes"] = Path(out_path).stat().st_size
    return meta, errors


def validate_pptx(path, expected_slides=None):
    """Structure-only check: openability of the package, not scientific quality."""
    out = {"exists": Path(path).is_file(), "zip_ok": False, "slides": 0, "notes": 0,
           "rels_resolved": True, "problems": [], "engine": "stdlib-zip"}
    if not out["exists"]:
        out["problems"].append("pptx missing")
        return out
    try:
        with zipfile.ZipFile(path) as z:
            names = set(z.namelist())
            bad = z.testzip()
            out["zip_ok"] = bad is None
            out["slides"] = len([n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)])
            out["notes"] = len([n for n in names if re.fullmatch(r"ppt/notesSlides/notesSlide\d+\.xml", n)])
            for n in names:
                if not n.endswith(".rels"):
                    continue
                root = ET.fromstring(z.read(n))
                import posixpath
                base = posixpath.dirname(posixpath.dirname(n))
                for rel in root:
                    if rel.get("TargetMode") == "External":
                        continue
                    tgt = posixpath.normpath(posixpath.join(base, rel.get("Target", ""))).lstrip("/")
                    if tgt.startswith("/"):
                        tgt = tgt.lstrip("/")
                    if tgt not in names:
                        out["rels_resolved"] = False
                        out["problems"].append("dangling rel %s -> %s" % (n, tgt))
            for n in names:
                if n.endswith(".xml") or n.endswith(".rels"):
                    try:
                        ET.fromstring(z.read(n))
                    except Exception as e:
                        out["problems"].append("bad xml %s: %s" % (n, e))
            if expected_slides is not None and out["slides"] != expected_slides:
                out["problems"].append("slide count %d != %d" % (out["slides"], expected_slides))
    except Exception as e:
        out["problems"].append("unreadable pptx: %s" % e)
    try:
        from pptx import Presentation
        prs = Presentation(path)
        out["python_pptx_open"] = True
        out["slides"] = len(prs.slides)
    except Exception as e:
        out["python_pptx_open"] = False
        out["problems"].append("python-pptx could not open: %s" % e)
    return out


# --------------------------------------------------------------------------
# 5. Real rendering + honest fallback
# --------------------------------------------------------------------------
def _tool(name):
    return shutil.which(name)


def html_preview(spec, path):
    slides = spec.get("slides", [])
    cards = []
    for i, s in enumerate(slides, 1):
        bl = "".join("<li>%s</li>" % _esc(b) for b in as_list(s.get("bullets")))
        cards.append('<section class="slide"><h2>%s</h2><ul>%s</ul>'
                     '<div class="notes">%s</div><footer>%d / %d · %s</footer></section>'
                     % (_esc(s.get("title", "")), bl, _esc(s.get("speaker_notes", ""))[:600], i, len(slides),
                        _esc(s.get("narrative_role", ""))))
    doc = ("<!doctype html><html lang=\"zh-CN\"><meta charset=\"utf-8\"><title>Offline deck preview</title>"
           "<style>body{font-family:Arial,'Microsoft YaHei',sans-serif;background:#eef1f6;margin:0;padding:24px}"
           ".slide{width:960px;height:540px;box-sizing:border-box;background:#fff;margin:0 auto 24px;padding:44px 52px;"
           "box-shadow:0 2px 12px #0002;position:relative;overflow:hidden}"
           ".slide h2{font-size:28px;color:#1F3864;margin:0 0 22px}.slide li{font-size:19px;line-height:1.6;margin:8px 0}"
           ".notes{display:none}footer{position:absolute;bottom:14px;right:24px;font-size:12px;color:#889}"
           "@media print{.slide{page-break-after:always;box-shadow:none}}</style>"
           + "".join(cards) + "</html>")
    return write_text(path, doc)


def render_previews(pptx_path, spec, output_dir, deck_stem="academic-presentation"):
    out = {"pdf": None, "png": [], "html": None, "engine": "none", "notes": [],
           "office_render": False, "font_risks": []}
    previews = Path(output_dir) / "slide_previews"
    previews.mkdir(parents=True, exist_ok=True)
    out["html"] = html_preview(spec, str(Path(output_dir) / (deck_stem + "-preview.html")))
    soffice = _tool("soffice") or _tool("libreoffice")
    if soffice and Path(pptx_path).is_file():
        try:
            cmd = [soffice, "--headless", "--norestore", "--convert-to", "pdf",
                   "--outdir", str(output_dir), str(pptx_path)]
            r = subprocess.run(cmd, capture_output=True, timeout=180)
            pdf = Path(output_dir) / (Path(pptx_path).stem + ".pdf")
            if pdf.is_file():
                out["pdf"] = str(pdf)
                out["engine"] = "libreoffice"
                out["office_render"] = True
                try:
                    import fitz
                    doc = fitz.open(str(pdf))
                    for i, page in enumerate(doc, 1):
                        pix = page.get_pixmap(dpi=110)
                        p = previews / ("slide-%02d.png" % i)
                        pix.save(str(p))
                        out["png"].append(str(p))
                    doc.close()
                    out["engine"] = "libreoffice+fitz"
                except Exception:
                    pp = _tool("pdftoppm")
                    if pp:
                        subprocess.run([pp, "-png", "-r", "110", str(pdf), str(previews / "slide")],
                                       capture_output=True, timeout=180)
                        out["png"] = sorted(str(p) for p in previews.glob("slide-*.png"))
                        out["engine"] = "libreoffice+pdftoppm"
            else:
                out["notes"].append("libreoffice returned %d without a PDF" % r.returncode)
        except Exception as e:
            out["notes"].append("office render failed: %s" % e)
    if not out["office_render"]:
        # Honest raster fallback: a real PNG per slide produced from the same
        # spec, explicitly NOT an office/PDF render. Never claim otherwise.
        out["notes"].append("runtime_blocked: office_renderer unavailable; office-rendered PDF/PNG not produced")
        try:
            from PIL import Image, ImageDraw, ImageFont
            for i, s in enumerate(spec.get("slides", []), 1):
                img = Image.new("RGB", (1280, 720), "white")
                d = ImageDraw.Draw(img)
                font_t = ImageFont.truetype("arial.ttf", 34) if _tool("fc-list") else ImageFont.load_default()
                font_b = ImageFont.load_default()
                try:
                    font_b = ImageFont.truetype("arial.ttf", 22)
                except Exception:
                    pass
                d.text((60, 50), norm(s.get("title", ""))[:90], fill=(31, 56, 100), font=font_t)
                y = 150
                for b in as_list(s.get("bullets"))[:8]:
                    d.text((80, y), "• " + norm(b)[:110], fill=(30, 30, 30), font=font_b)
                    y += 48
                p = previews / ("fallback-slide-%02d.png" % i)
                img.save(str(p))
                out["png"].append(str(p))
            out["engine"] = "fallback_raster_not_office"
        except Exception as e:
            out["notes"].append("fallback raster unavailable: %s" % e)
    # Font substitution risk: theme fonts vs fonts actually discoverable.
    declared = set()
    for t in (spec.get("_template_inventory") or {}).get("templates", []):
        for v in (t.get("theme") or {}).get("fonts", {}).values():
            declared.update([v.get("latin", ""), v.get("ea", "")])
    try:
        from matplotlib import font_manager
        available = {f.name.lower() for f in font_manager.fontManager.ttflist}
        for f in sorted(x for x in declared if x):
            if f.lower() not in available:
                out["font_risks"].append(f)
    except Exception:
        out["notes"].append("font discovery unavailable; font substitution not certified")
    return out
