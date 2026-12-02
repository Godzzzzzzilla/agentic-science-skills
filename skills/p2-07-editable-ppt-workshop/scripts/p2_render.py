#!/usr/bin/env python3
"""Best-effort renders: native converters, Pillow fallback, minimal PDF last."""
import os
import re
import shutil
import subprocess
from pathlib import Path

FONT_CANDIDATES = [
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/msyh.ttc",
    "C:/Windows/Fonts/simhei.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def _font_path():
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return p
    return None


def _pil():
    try:
        from PIL import Image, ImageDraw, ImageFont
        return Image, ImageDraw, ImageFont
    except Exception:
        return None


def _run(cmd, timeout=90):
    try:
        r = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout)
        return r.returncode, r.stdout, r.stderr
    except Exception:
        return 1, b"", b""


def render_svg(src, facts, mode):
    out = []
    src = Path(src)
    # 1) exact converters
    attempts = [
        ("png", ["rsvg-convert", "-o", str(src.with_suffix(".png")), str(src)], src.with_suffix(".png")),
        ("pdf", ["rsvg-convert", "-f", "pdf", "-o", str(src.with_suffix(".pdf")), str(src)], src.with_suffix(".pdf")),
        ("png", ["inkscape", str(src), "--export-type=png", "--export-filename=" + str(src.with_suffix(".png"))], src.with_suffix(".png")),
        ("pdf", ["inkscape", str(src), "--export-type=pdf", "--export-filename=" + str(src.with_suffix(".pdf"))], src.with_suffix(".pdf")),
    ]
    for typ, cmd, target in attempts:
        if not shutil.which(cmd[0]):
            continue
        rc, _, _ = _run(cmd)
        if rc == 0 and target.exists() and target.stat().st_size > 500:
            out.append({"type": typ, "path": target.name, "renderer": cmd[0]})
            break
    # 2) cairosvg
    if not out:
        try:
            import cairosvg
            png = src.with_suffix(".png")
            cairosvg.svg2png(url=str(src), write_to=str(png), output_width=2000)
            if png.exists() and png.stat().st_size > 500:
                out.append({"type": "png", "path": png.name, "renderer": "cairosvg"})
        except Exception:
            pass
    # 3) Pillow companion render
    if not out:
        png = _render_figure_pil(facts, mode, src.with_suffix(".png"))
        if png:
            out.append({"type": "png", "path": png.name, "renderer": "pillow-fallback"})
    # 4) minimal PDF always
    if not any(x["type"] == "pdf" for x in out):
        pdf = src.with_suffix(".pdf")
        _minimal_pdf([facts.get("title", ""), "Editable vector figure: " + src.name,
                      "Open the SVG for full text and vector elements."], pdf)
        out.append({"type": "pdf", "path": pdf.name, "renderer": "minimal-pdf"})
    return out


def render_pptx(src, facts, prefix="presentation"):
    out = []
    src = Path(src)
    for cmd in (["libreoffice", "--headless", "--convert-to", "pdf", "--outdir", str(src.parent), str(src)],
                ["soffice", "--headless", "--convert-to", "pdf", "--outdir", str(src.parent), str(src)]):
        if shutil.which(cmd[0]):
            rc, _, _ = _run(cmd, timeout=120)
            pdf = src.with_suffix(".pdf")
            if rc == 0 and pdf.exists() and pdf.stat().st_size > 500:
                out.append({"type": "pdf", "path": pdf.name, "renderer": cmd[0]})
                break
    if not out:
        imgs = _render_slides_pil(facts, src.parent, prefix)
        if imgs:
            out.append({"type": "png", "path": imgs[0].name, "renderer": "pillow-fallback",
                        "count": len(imgs)})
            pdf = src.with_suffix(".pdf")
            try:
                from PIL import Image
                images = [Image.open(p).convert("RGB") for p in imgs[:6]]
                if images:
                    images[0].save(pdf, save_all=True, append_images=images[1:])
                    out.append({"type": "pdf", "path": pdf.name, "renderer": "pillow-pdf"})
            except Exception:
                pass
    if not any(x["type"] == "pdf" for x in out):
        pdf = src.with_suffix(".pdf")
        lines = [facts.get("title", "")] + ["%d. %s" % (i, s.get("title", "")) for i, s in enumerate(facts.get("slides", [])[:12], 1)]
        _minimal_pdf(lines, pdf)
        out.append({"type": "pdf", "path": pdf.name, "renderer": "minimal-pdf"})
    return out


def _get_font(size):
    pil = _pil()
    if not pil:
        return None
    _, _, ImageFont = pil
    fp = _font_path()
    try:
        return ImageFont.truetype(fp, size) if fp else ImageFont.load_default()
    except Exception:
        return ImageFont.load_default()


def _render_figure_pil(facts, mode, path):
    pil = _pil()
    if not pil:
        return None
    Image, ImageDraw, _ = pil
    W, H = 1600, 1120
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    ink = (31, 41, 55)
    muted = (75, 85, 99)
    rule = (203, 213, 225)
    blue = (47, 93, 138)
    orange = (180, 83, 9)
    pale = (241, 245, 249)

    def font(sz, bold=False):
        return _get_font(sz)

    d.text((60, 46), (facts.get("title") or "")[:58], fill=ink, font=font(34, True))
    d.text((60, 92), "Source-bound editable figure · %s" % mode, fill=muted, font=font(18))
    d.line((60, 118, W - 60, 118), fill=rule, width=2)
    ents = facts.get("entities", [])[:9]
    # simple two-column graph
    bw, bh = 210, 68
    positions = {}
    for i, e in enumerate(ents):
        col, row = i % 3, i // 3
        x, y = 80 + col * 250, 160 + row * 100
        positions[e["name"]] = (x, y)
        d.rounded_rectangle((x, y, x + bw, y + bh), radius=8,
                            fill=(220, 231, 242) if e.get("type") in ("molecule", "biological") else pale,
                            outline=blue if e.get("type") in ("molecule", "biological") else rule, width=2)
        d.text((x + 10, y + 10), e["name"][:16], fill=ink, font=font(18, True))
        d.text((x + 10, y + 42), (e.get("type") or "")[:18], fill=muted, font=font(12))
    for r in facts.get("relations", [])[:10]:
        a, b = positions.get(r.get("from")), positions.get(r.get("to"))
        if not a or not b:
            continue
        d.line((a[0] + bw, a[1] + bh / 2, b[0], b[1] + bh / 2), fill=ink, width=2)
        d.text(((a[0] + bw + b[0]) / 2, (a[1] + b[1]) / 2 - 12), str(r.get("type"))[:12], fill=muted, font=font(12))
    # data bars
    flat = facts.get("data", {}).get("flat", [])[:6]
    d.text((80, 520), "Key values from source", fill=ink, font=font(20, True))
    if flat:
        maxv = max([abs(p["value"]) for p in flat] + [1])
        for i, p in enumerate(flat):
            x = 90 + i * 90
            h = max(4, int(abs(p["value"]) / maxv * 180))
            d.rectangle((x, 740 - h, x + 48, 740), fill=orange)
            d.text((x, 748), p["label"][:10], fill=muted, font=font(12))
            d.text((x, 720 - h), ("%g%s" % (p["value"], p.get("unit", "")))[:10], fill=ink, font=font(12))
    else:
        d.text((90, 550), "No numeric values reported — chart left empty (not fabricated).", fill=muted, font=font(18))
    # provenance
    d.text((80, 850), "Evidence trail", fill=ink, font=font(20, True))
    y = 886
    for e in ents[:4]:
        q = re.sub(r"\s+", " ", e.get("quote") or e.get("source") or "not_reported")[:80]
        d.text((90, y), "%s: %s" % (e.get("id", ""), q), fill=muted, font=font(14))
        y += 28
    img.save(path, "PNG")
    return path


def _render_slides_pil(facts, out_dir, prefix):
    pil = _pil()
    if not pil:
        return []
    Image, ImageDraw, _ = pil
    out = []
    slides = facts.get("slides", [])[:4]
    for i, s in enumerate(slides, 1):
        W, H = 1280, 720
        img = Image.new("RGB", (W, H), "white")
        d = ImageDraw.Draw(img)
        ink = (31, 41, 55)
        muted = (75, 85, 99)
        blue = (47, 93, 138)
        d.rectangle((0, 0, 10, H), fill=blue)
        d.text((50, 42), (s.get("title") or "")[:44], fill=ink, font=_get_font(38))
        d.text((50, 108), (s.get("claim") or "")[:70], fill=blue, font=_get_font(22))
        y = 180
        for b in (s.get("bullets") or [])[:4]:
            d.text((62, y), "• " + str(b)[:64], fill=ink, font=_get_font(22))
            y += 52
        ev = s.get("evidence") or {}
        if isinstance(ev, dict):
            ev = "证据：%s · %s" % (ev.get("section", ""), (ev.get("quote") or "")[:80])
        d.rectangle((50, 560, 1230, 632), fill=(248, 250, 252), outline=(226, 232, 240))
        d.text((62, 574), str(ev)[:120], fill=muted, font=_get_font(15))
        d.text((50, 660), "%d / %d" % (i, len(slides)), fill=muted, font=_get_font(14))
        p = out_dir / ("%s_slide_%02d.png" % (prefix, i))
        img.save(p, "PNG")
        out.append(p)
    return out


def _minimal_pdf(lines, path, width=842, height=595):
    def safe(s):
        return "".join(ch if 32 <= ord(ch) < 127 else "?" for ch in str(s))
    content = ["BT", "/F1 14 Tf", "50 %d Td" % (height - 60)]
    for line in lines[:40]:
        content.append("(%s) Tj" % safe(line)[:100])
        content.append("0 -20 Td")
    content.append("ET")
    stream = "\n".join(content).encode("latin-1", "replace")
    objs = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        ("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 %d %d] /Resources << /Font << /F1 5 0 R >> >> /Contents 4 0 R >>" % (width, height)).encode(),
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offs = []
    for i, o in enumerate(objs, 1):
        offs.append(len(out))
        out += ("%d 0 obj\n" % i).encode() + o + b"\nendobj\n"
    xref = len(out)
    out += ("xref\n0 %d\n" % (len(objs) + 1)).encode() + b"0000000000 65535 f \n"
    for off in offs:
        out += ("%010d 00000 n \n" % off).encode()
    out += ("trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n" % (len(objs) + 1, xref)).encode()
    path.write_bytes(bytes(out))
