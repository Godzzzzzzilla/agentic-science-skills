#!/usr/bin/env python3
"""Standard-OOXML presentation builder with template preservation.

No python-pptx dependency: the package is written as OOXML parts. When the case
supplies a .pptx template, the template's master/layout/theme parts are retained
and content slides are appended to that package.
"""
import html
import re
import zipfile
from pathlib import Path

INK = "1F2937"
MUTED = "4B5563"
RULE = "CBD5E1"
PALE = "F1F5F9"
BLUE = "2F5D8A"
ORANGE = "B45309"
GREEN = "3F6B52"
FONT = "Arial"


def esc(s):
    return html.escape(str(s or ""), quote=True)


def clean(s):
    return re.sub(r"\s+", " ", str(s or "")).strip()


def _color(hexv, fallback):
    v = re.sub(r"[^0-9A-Fa-f]", "", str(hexv or ""))
    return v.upper()[:6] if len(v) == 6 else fallback


def profile_template(input_dir):
    """Read slide size, theme accents and slide count from the first real .pptx."""
    for p in sorted(Path(input_dir).rglob("*.pptx")):
        if p.name.startswith("~$") or p.name.startswith("presentation"):
            continue
        try:
            with zipfile.ZipFile(p) as z:
                names = z.namelist()
                pres = z.read("ppt/presentation.xml").decode("utf-8", "ignore")
                m = re.search(r'<p:sldSz[^>]*cx="(\d+)"[^>]*cy="(\d+)"', pres)
                w, h = (int(m.group(1)), int(m.group(2))) if m else (12192000, 6858000)
                theme = ""
                for n in names:
                    if re.match(r"ppt/theme/theme\d+\.xml$", n):
                        theme = z.read(n).decode("utf-8", "ignore")
                        break
                colors = {}
                for tag in ("accent1", "accent2", "accent3", "dk1", "lt1"):
                    mm = re.search(r"<a:%s>.*?<a:srgbClr val=\"([0-9A-Fa-f]{6})\"" % tag, theme, re.S)
                    if mm:
                        colors[tag] = mm.group(1)
                slides = [n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)]
                layouts = [n for n in names if re.match(r"ppt/slideLayouts/slideLayout\d+\.xml$", n)]
                return {"path": str(p), "name": p.name, "width": w, "height": h,
                        "slides": len(slides), "layouts": len(layouts), "colors": colors,
                        "parts": names}
        except Exception:
            continue
    return None


def _theme(template):
    if template:
        c = template.get("colors") or {}
        return {"accent": _color(c.get("accent1"), BLUE),
                "accent2": _color(c.get("accent2"), ORANGE),
                "ink": _color(c.get("dk1"), INK),
                "pale": PALE,
                "w": template.get("width") or 12192000,
                "h": template.get("height") or 6858000}
    return {"accent": BLUE, "accent2": ORANGE, "ink": INK, "pale": PALE,
            "w": 12192000, "h": 6858000}


def _tx(id_, name, x, y, cx, cy, paras, size=1800, bold=False, color=INK, fill=None,
        anchor="t", spacing=100, align="l"):
    body = []
    for p in paras:
        p = str(p)
        body.append('<a:p><a:pPr algn="%s"><a:lnSpc><a:spcPct val="%d"/></a:lnSpc></a:pPr>'
                    '<a:r><a:rPr lang="zh-CN" sz="%d" b="%d" dirty="0">'
                    '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>'
                    '<a:latin typeface="%s"/><a:ea typeface="Microsoft YaHei"/></a:rPr>'
                    '<a:t>%s</a:t></a:r></a:p>' % (align, spacing, size, 1 if bold else 0, color, FONT, esc(p)))
    sppr = '<a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>' \
           '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>' % (x, y, cx, cy)
    if fill:
        sppr += '<a:solidFill><a:srgbClr val="%s"/></a:solidFill>' % fill
    else:
        sppr += '<a:noFill/>'
    return ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>'
            '<p:spPr>%s</p:spPr><p:txBody><a:bodyPr wrap="square" lIns="91440" tIns="45720" '
            'rIns="91440" bIns="45720" anchor="%s"/><a:lstStyle/>%s</p:txBody></p:sp>' %
            (id_, esc(name), sppr, anchor, "".join(body)))


def _bar(id_, x, y, cx, cy, color):
    return ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="accent-bar"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>'
            '<p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm>'
            '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
            '<a:solidFill><a:srgbClr val="%s"/></a:solidFill><a:ln><a:noFill/></a:ln></p:spPr></p:sp>' %
            (id_, x, y, cx, cy, color))


def slide_xml(s, idx, total, theme):
    W, H = theme["w"], theme["h"]
    sx, sy = W / 12192000.0, H / 6858000.0
    def X(v): return int(v * sx)
    def Y(v): return int(v * sy)
    shapes = [
        _bar(2, X(0), Y(0), X(120000), Y(6858000), theme["accent"]),
        _tx(3, "title", X(430000), Y(260000), X(11100000), Y(760000),
            [s.get("title") or "未命名页"], size=2800, bold=True, color=theme["ink"]),
        _tx(4, "claim", X(430000), Y(1040000), X(11100000), Y(620000),
            [s.get("claim") or ""], size=1600, color=theme["accent"]),
    ]
    bullets = s.get("bullets") or ["来源未给出可复述要点；保留此页供人工补全"]
    shapes.append(_tx(5, "bullets", X(500000), Y(1760000), X(10900000), Y(3000000),
                      ["• " + b for b in bullets[:4]], size=1500, color=INK, spacing=120))
    ev = s.get("evidence") or {}
    if isinstance(ev, dict):
        ev_text = "证据：%s" % (ev.get("section") or "not_reported")
        if ev.get("quote"):
            ev_text += " · “%s”" % clean(ev["quote"])[:120]
        if ev.get("figure_refs"):
            ev_text += " · " + ", ".join(ev["figure_refs"][:3])
    else:
        ev_text = "证据：" + str(ev)
    shapes.append(_tx(6, "evidence", X(500000), Y(4920000), X(10900000), Y(520000),
                      [ev_text], size=1050, color=MUTED, fill="F8FAFC"))
    if s.get("note"):
        shapes.append(_tx(7, "speaker-note", X(500000), Y(5520000), X(10900000), Y(520000),
                          ["讲解备注：" + str(s["note"])[:220]], size=1050, color=MUTED))
    arc = s.get("arc") or "evidence"
    shapes.append(_tx(8, "arc", X(500000), Y(6160000), X(2000000), Y(300000),
                      [str(arc).upper()], size=950, color=theme["accent2"]))
    shapes.append(_tx(9, "footer", X(9200000), Y(6160000), X(2400000), Y(300000),
                      ["%d / %d · %s" % (idx, total, "p2")], size=900, color=MUTED, align="r"))
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
            'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
            '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
            '%s</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>' % "".join(shapes))


def _theme_xml(theme):
    a, b, ink = theme["accent"], theme["accent2"], theme["ink"]
    return ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="p2">'
            '<a:themeElements><a:clrScheme name="p2">'
            '<a:dk1><a:srgbClr val="%s"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
            '<a:dk2><a:srgbClr val="1F2937"/></a:dk2><a:lt2><a:srgbClr val="F1F5F9"/></a:lt2>'
            '<a:accent1><a:srgbClr val="%s"/></a:accent1><a:accent2><a:srgbClr val="%s"/></a:accent2>'
            '<a:accent3><a:srgbClr val="3F6B52"/></a:accent3><a:accent4><a:srgbClr val="6B7280"/></a:accent4>'
            '<a:accent5><a:srgbClr val="8B6BB1"/></a:accent5><a:accent6><a:srgbClr val="B58B2A"/></a:accent6>'
            '<a:hlink><a:srgbClr val="2F5D8A"/></a:hlink><a:folHlink><a:srgbClr val="6B7280"/></a:folHlink>'
            '</a:clrScheme><a:fontScheme name="p2">'
            '<a:majorFont><a:latin typeface="%s"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface=""/></a:majorFont>'
            '<a:minorFont><a:latin typeface="%s"/><a:ea typeface="Microsoft YaHei"/><a:cs typeface=""/></a:minorFont>'
            '</a:fontScheme><a:fmtScheme name="p2">'
            '<a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
            '<a:solidFill><a:schemeClr val="phClr"><a:tint val="50000"/></a:schemeClr></a:solidFill>'
            '<a:solidFill><a:schemeClr val="phClr"><a:shade val="50000"/></a:schemeClr></a:solidFill></a:fillStyleLst>'
            '<a:lnStyleLst><a:ln w="6350"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
            '<a:ln w="12700"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>'
            '<a:ln w="19050"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>'
            '<a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle>'
            '<a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>'
            '<a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
            '<a:solidFill><a:schemeClr val="phClr"><a:tint val="95000"/></a:schemeClr></a:solidFill>'
            '<a:solidFill><a:schemeClr val="phClr"><a:shade val="90000"/></a:schemeClr></a:solidFill></a:bgFillStyleLst>'
            '</a:fmtScheme></a:themeElements></a:theme>' % (ink, a, b, FONT, FONT))


def _standalone(facts, slides, path, theme):
    files = {}
    n = len(slides)
    ctypes = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
              '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">',
              '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>',
              '<Default Extension="xml" ContentType="application/xml"/>',
              '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>',
              '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>',
              '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>',
              '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>',
              '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>',
              '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/>']
    for i in range(1, n + 1):
        ctypes.append('<Override PartName="/ppt/slides/slide%d.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>' % i)
    ctypes.append('</Types>')
    files["[Content_Types].xml"] = "".join(ctypes)
    files["_rels/.rels"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
        '<Relationship Id="rId3" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/extended-properties" Target="docProps/app.xml"/>'
        '</Relationships>')
    sld_ids = "".join('<p:sldId id="%d" r:id="rId%d"/>' % (256 + i, i + 1) for i in range(n))
    files["ppt/presentation.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rIdM1"/></p:sldMasterIdLst>'
        '<p:sldIdLst>%s</p:sldIdLst>'
        '<p:sldSz cx="%d" cy="%d" type="screen16x9"/><p:notesSz cx="6858000" cy="9144000"/>'
        '</p:presentation>' % (sld_ids, theme["w"], theme["h"]))
    rels = ['<?xml version="1.0" encoding="UTF-8" standalone="yes"?>',
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">',
            '<Relationship Id="rIdM1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>']
    for i in range(1, n + 1):
        rels.append('<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide%d.xml"/>' % (i, i))
    rels.append('</Relationships>')
    files["ppt/_rels/presentation.xml.rels"] = "".join(rels)
    files["ppt/slideMasters/slideMaster1.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
        '<p:cSld><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '</p:spTree></p:cSld><p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
        '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rIdL1"/></p:sldLayoutIdLst>'
        '<p:txStyles><p:titleStyle/><p:bodyStyle/><p:otherStyle/></p:txStyles></p:sldMaster>')
    files["ppt/slideMasters/_rels/slideMaster1.xml.rels"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rIdL1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
        '<Relationship Id="rIdT1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>'
        '</Relationships>')
    files["ppt/slideLayouts/slideLayout1.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">'
        '<p:cSld name="Blank"><p:spTree><p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>'
        '</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>')
    files["ppt/slideLayouts/_rels/slideLayout1.xml.rels"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rIdM1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>'
        '</Relationships>')
    files["ppt/theme/theme1.xml"] = _theme_xml(theme)
    for i, s in enumerate(slides, 1):
        files["ppt/slides/slide%d.xml" % i] = slide_xml(s, i, n, theme)
        files["ppt/slides/_rels/slide%d.xml.rels" % i] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>'
            '</Relationships>')
    files["docProps/core.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
        'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"><dc:title>%s</dc:title>'
        '<dc:creator>agentic-science-skills</dc:creator><cp:revision>1</cp:revision></cp:coreProperties>' % esc(facts["title"]))
    files["docProps/app.xml"] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
        '<Application>agentic-science-skills p2</Application><Slides>%d</Slides></Properties>' % n)
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in files.items():
            z.writestr(name, data)


def _append_to_template(template, slides, path, theme, max_total=None):
    src = Path(template["path"])
    with zipfile.ZipFile(src) as z:
        parts = {n: z.read(n) for n in z.namelist()}
    names = list(parts)
    slide_parts = sorted([n for n in names if re.match(r"ppt/slides/slide\d+\.xml$", n)],
                         key=lambda x: int(re.search(r"(\d+)", x).group(1)))
    layouts = sorted([n for n in names if re.match(r"ppt/slideLayouts/slideLayout\d+\.xml$", n)])
    layout = layouts[0] if layouts else "ppt/slideLayouts/slideLayout1.xml"
    layout_rel = "../slideLayouts/" + Path(layout).name
    pres = parts["ppt/presentation.xml"].decode("utf-8", "ignore")
    pres_rels = parts["ppt/_rels/presentation.xml.rels"].decode("utf-8", "ignore")
    ctypes = parts["[Content_Types].xml"].decode("utf-8", "ignore")
    # unique slide number, sldId and rId
    next_num = max([int(re.search(r"(\d+)", n).group(1)) for n in slide_parts] + [0]) + 1
    ids = [int(x) for x in re.findall(r'<p:sldId[^>]*id="(\d+)"', pres)]
    next_id = max(ids + [255]) + 1
    rids = [int(x) for x in re.findall(r'Id="rId(\d+)"', pres_rels)]
    next_rid = max(rids + [0]) + 1
    # Adapt existing slides in place: title and body placeholders only.
    for i, part in enumerate(slide_parts[:len(slides)]):
        xml = parts[part].decode("utf-8", "ignore")
        xml2 = _replace_placeholders(xml, slides[i].get("title") or "",
                                     slides[i].get("bullets") or [])
        if xml2 != xml:
            parts[part] = xml2.encode("utf-8")
    cap = max_total if isinstance(max_total, int) and max_total > 0 else len(slides)
    remaining = max(0, cap - len(slide_parts))
    append = slides[len(slide_parts):len(slide_parts) + remaining] if slide_parts else slides[:cap]
    for off, s in enumerate(append):
        num = next_num + off
        part = "ppt/slides/slide%d.xml" % num
        rel = "ppt/slides/_rels/slide%d.xml.rels" % num
        parts[part] = slide_xml(s, len(slide_parts) + off + 1, len(slide_parts) + len(append), theme).encode("utf-8")
        parts[rel] = ('<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="%s"/>'
            '</Relationships>' % layout_rel).encode("utf-8")
        ctypes = ctypes.replace("</Types>",
            '<Override PartName="/%s" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/></Types>' % part)
        new_id = '<p:sldId id="%d" r:id="rId%d"/>' % (next_id + off, next_rid + off)
        if "</p:sldIdLst>" in pres:
            pres = pres.replace("</p:sldIdLst>", new_id + "</p:sldIdLst>")
        elif "<p:sldIdLst/>" in pres:
            pres = pres.replace("<p:sldIdLst/>", "<p:sldIdLst>" + new_id + "</p:sldIdLst>")
        else:
            pres = pres.replace("</p:presentation>", "<p:sldIdLst>" + new_id + "</p:sldIdLst></p:presentation>")
        pres_rels = pres_rels.replace("</Relationships>",
            '<Relationship Id="rId%d" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide%d.xml"/></Relationships>' % (next_rid + off, num))
    parts["ppt/presentation.xml"] = pres.encode("utf-8")
    parts["ppt/_rels/presentation.xml.rels"] = pres_rels.encode("utf-8")
    parts["[Content_Types].xml"] = ctypes.encode("utf-8")
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for n, data in parts.items():
            z.writestr(n, data)


def _replace_placeholders(xml, title, bullets):
    """Replace only title/body placeholder text; keep every other template shape."""
    out, last, chunks = xml, 0, []
    for m in re.finditer(r"<p:sp>.*?</p:sp>", xml, re.S):
        block = m.group(0)
        if "<p:ph" not in block:
            continue
        if re.search(r'type="(title|ctrTitle)"', block):
            new_text = title
        elif re.search(r'type="(body|obj|subTitle)"', block) or "idx=" in block:
            new_text = " • ".join(str(b) for b in bullets[:4])
        else:
            continue
        if not new_text:
            continue
        new = re.sub(r"<a:t>.*?</a:t>", "<a:t>%s</a:t>" % esc(new_text), block, count=1)
        chunks.append(xml[last:m.start()])
        chunks.append(new)
        last = m.end()
    chunks.append(xml[last:])
    return "".join(chunks)


def _replace_title(xml, title):
    return _replace_placeholders(xml, title, [])


def build_pptx(facts, path, template=None):
    theme = _theme(template)
    slides = facts.get("slides") or []
    if template and template.get("slides", 0) > 0:
        _append_to_template(template, slides, path, theme, max_total=len(slides))
        mode = "template_preserved_append"
    else:
        _standalone(facts, slides, path, theme)
        mode = "standalone_theme"
    notes = ["# 讲解备注", ""]
    for i, s in enumerate(slides, 1):
        notes.append("## %d. %s" % (i, s.get("title")))
        notes.append("")
        notes.append("- 主张：%s" % (s.get("claim") or "not_reported"))
        notes.append("- 证据：%s" % (s.get("evidence") or "not_reported"))
        notes.append("- 备注：%s" % (s.get("note") or "not_reported"))
        notes.append("")
    (path.parent / "speaker_notes.md").write_text("\n".join(notes), encoding="utf-8")
    return {"mode": mode, "theme": theme, "template": template,
            "slide_count": len(slides)}
