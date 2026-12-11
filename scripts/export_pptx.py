#!/usr/bin/env python3
"""
Stage 3 (ppt-master-inspired native editable PPTX exporter):
Converts a built visual-slide-chain HTML deck into an editable .pptx file
using python-pptx + lxml (zero external browser or proprietary dependencies).

Key behavior:
- Resolves active Magazine/Swiss theme colors from the HTML CSS tokens.
- Converts regular slides (headings, takeaways, cards, lists, tables, code)
  into native editable PowerPoint shapes, tables, and text boxes.
- Converts inline <svg> diagrams (<rect>, <circle>, <ellipse>, <line>,
  <polyline>, <polygon>, simple <path>, <text>) into native DrawingML shapes
  and editable text boxes.
- Preserves embedded interactive courseware ("无需转成 PPT"): emits a clean
  Courseware Launch Card slide with a clickable hyperlink to ./courseware/...
- Extracts SPEAKER_NOTES into PowerPoint slide speaker notes.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from lxml import html as lxml_html
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


SLIDE_W = 13.333
SLIDE_H = 7.5
DEFAULT_THEME = {
    "paper": "F1EFEA",
    "paper-2": "E8E5DE",
    "ink": "0A0A0B",
    "muted": "68625A",
    "accent": "2563EB",
    "accent-soft": "DBEAFE",
    "accent-on": "FFFFFF",
    "line": "CBD5E1",
}


def parse_hex(val: str | None, fallback: str = "111111") -> str:
    if not val:
        return fallback
    val = val.strip()
    m = re.match(r"^#?([0-9a-fA-F]{6})$", val)
    if m:
        return m.group(1).upper()
    m3 = re.match(r"^#?([0-9a-fA-F]{3})$", val)
    if m3:
        s = m3.group(1)
        return "".join(c * 2 for c in s).upper()
    rgba = re.match(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)", val)
    if rgba:
        r, g, b = (max(0, min(255, int(x))) for x in rgba.groups())
        return f"{r:02X}{g:02X}{b:02X}"
    return fallback


def rgb(hex6: str) -> RGBColor:
    return RGBColor.from_string(parse_hex(hex6))


def extract_theme_tokens(raw_html: str) -> dict[str, str]:
    tokens = dict(DEFAULT_THEME)
    m_theme = re.search(r'<html[^>]*\bdata-theme="([^"]+)"', raw_html, re.I)
    active = m_theme.group(1) if m_theme else ""
    blocks = []
    root_m = re.search(r":root\s*\{([^}]+)\}", raw_html)
    if root_m:
        blocks.append(root_m.group(1))
    if active:
        t_m = re.search(rf'\[data-theme="{re.escape(active)}"\]\s*\{{([^}}]+)\}}', raw_html)
        if t_m:
            blocks.append(t_m.group(1))
    for blk in blocks:
        for key in ("paper", "paper-2", "ink", "muted", "accent", "accent-soft", "accent-on", "line"):
            km = re.search(rf"--{re.escape(key)}\s*:\s*([^;]+);", blk)
            if km:
                parsed = parse_hex(km.group(1), "")
                if parsed:
                    tokens[key] = parsed
    return tokens


def extract_speaker_notes(raw_html: str) -> dict[str, str]:
    m = re.search(r"const\s+SPEAKER_NOTES\s*=\s*(\[[\s\S]*?\]);", raw_html)
    if not m or "/*" in m.group(1):
        return {}
    try:
        items = json.loads(m.group(1))
    except Exception:
        return {}
    out: dict[str, str] = {}
    for item in items:
        if not isinstance(item, dict):
            continue
        sid = str(item.get("id", ""))
        parts = []
        if item.get("purpose"):
            parts.append(f"目的：{item['purpose']}")
        for line in item.get("talk", []) or []:
            parts.append(f"- {line}")
        if item.get("transition"):
            parts.append(f"衔接：{item['transition']}")
        if sid and parts:
            out[sid] = "\n".join(parts)
    return out


def clean_text(el: Any) -> str:
    txt = " ".join("".join(el.itertext()).split())
    return txt.strip()


def resolve_svg_color(val: str | None, tokens: dict[str, str], default: str) -> str:
    if not val or val in ("none", "transparent"):
        return ""
    val = val.strip()
    if val.startswith("var("):
        var_m = re.search(r"--([a-zA-Z0-9_-]+)", val)
        if var_m:
            name = var_m.group(1)
            mapping = {
                "bg": tokens["paper"],
                "mask": tokens["paper"],
                "paper": tokens["paper"],
                "paper-2": tokens["paper-2"],
                "text": tokens["ink"],
                "ink": tokens["ink"],
                "text-muted": tokens["muted"],
                "muted": tokens["muted"],
                "arrow": tokens["muted"],
                "color-primary-fill": tokens["accent-soft"],
                "color-primary-stroke": tokens["accent"],
                "color-accent-fill": tokens["accent-soft"],
                "color-accent-stroke": tokens["accent"],
                "color-secondary-fill": tokens["paper-2"],
                "color-secondary-stroke": tokens["ink"],
                "color-neutral-fill": tokens["paper-2"],
                "color-neutral-stroke": tokens["line"],
                "accent": tokens["accent"],
                "accent-soft": tokens["accent-soft"],
            }
            if name in mapping:
                return mapping[name]
    if val.lower() == "white":
        return "FFFFFF"
    if val.lower() == "black":
        return "000000"
    return parse_hex(val, default)


def parse_style_attr(style: str) -> dict[str, str]:
    out = {}
    for part in style.split(";"):
        if ":" in part:
            k, v = part.split(":", 1)
            out[k.strip().lower()] = v.strip()
    return out


def num_attr(el: Any, name: str, default: float = 0.0) -> float:
    v = el.attrib.get(name)
    if v is None:
        return default
    m = re.match(r"^\s*(-?\d+(?:\.\d+)?)", str(v))
    return float(m.group(1)) if m else default


def render_svg_to_slide(
    slide: Any,
    svg_el: Any,
    box_x: float,
    box_y: float,
    box_w: float,
    box_h: float,
    tokens: dict[str, str],
) -> None:
    vb = svg_el.attrib.get("viewBox") or svg_el.attrib.get("viewbox") or ""
    parts = [float(x) for x in re.split(r"[\s,]+", vb.strip()) if re.match(r"^-?\d+(?:\.\d+)?$", x)]
    if len(parts) == 4:
        vx, vy, vw, vh = parts
    else:
        vx, vy = 0.0, 0.0
        vw = num_attr(svg_el, "width", 800.0)
        vh = num_attr(svg_el, "height", 450.0)
    if vw <= 0 or vh <= 0:
        return

    scale = min(box_w / vw, box_h / vh)
    render_w = vw * scale
    render_h = vh * scale
    ox = box_x + (box_w - render_w) / 2.0
    oy = box_y + (box_h - render_h) / 2.0

    def tx(x: float) -> float:
        return ox + (x - vx) * scale

    def ty(y: float) -> float:
        return oy + (y - vy) * scale

    def walk(node: Any, dx: float = 0.0, dy: float = 0.0) -> None:
        tag = node.tag.split("}")[-1].lower()
        if tag in ("defs", "style", "title", "desc", "marker"):
            return
        tr = node.attrib.get("transform", "")
        tm = re.search(r"translate\(\s*(-?\d+(?:\.\d+)?)\s*(?:[,\s]\s*(-?\d+(?:\.\d+)?))?\s*\)", tr)
        if tm:
            dx += float(tm.group(1))
            if tm.group(2):
                dy += float(tm.group(2))

        st = parse_style_attr(node.attrib.get("style", ""))
        cls = (node.attrib.get("class") or "").split()
        fill_raw = st.get("fill") or node.attrib.get("fill")
        stroke_raw = st.get("stroke") or node.attrib.get("stroke")
        fill_hex = resolve_svg_color(fill_raw, tokens, "") if fill_raw else ""
        stroke_hex = resolve_svg_color(stroke_raw, tokens, "") if stroke_raw else ""

        if tag == "rect":
            w = num_attr(node, "width") * scale
            h = num_attr(node, "height") * scale
            if w <= 0.02 or h <= 0.02:
                return
            # Skip full-canvas background rects that match paper
            if w >= render_w * 0.96 and h >= render_h * 0.96 and fill_hex in ("", tokens["paper"]):
                return
            if not fill_hex and not stroke_hex:
                fill_hex = tokens["paper-2"]
                stroke_hex = tokens["accent"]
            x = tx(num_attr(node, "x") + dx)
            y = ty(num_attr(node, "y") + dy)
            rx = num_attr(node, "rx", 0.0)
            shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if rx > 0 else MSO_SHAPE.RECTANGLE
            shp = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
            if fill_hex:
                shp.fill.solid()
                shp.fill.fore_color.rgb = rgb(fill_hex)
            else:
                shp.fill.background()
            if stroke_hex:
                shp.line.color.rgb = rgb(stroke_hex)
                shp.line.width = Pt(1.5)
            else:
                shp.line.fill.background()

        elif tag in ("circle", "ellipse"):
            cx = num_attr(node, "cx") + dx
            cy = num_attr(node, "cy") + dy
            rx = num_attr(node, "r") if tag == "circle" else num_attr(node, "rx")
            ry = rx if tag == "circle" else num_attr(node, "ry")
            if rx <= 0 or ry <= 0:
                return
            shp = slide.shapes.add_shape(
                MSO_SHAPE.OVAL,
                Inches(tx(cx - rx)),
                Inches(ty(cy - ry)),
                Inches(rx * 2 * scale),
                Inches(ry * 2 * scale),
            )
            if fill_hex:
                shp.fill.solid()
                shp.fill.fore_color.rgb = rgb(fill_hex)
            else:
                shp.fill.background()
            if stroke_hex:
                shp.line.color.rgb = rgb(stroke_hex)
                shp.line.width = Pt(1.2)
            else:
                shp.line.fill.background()

        elif tag == "line":
            x1 = tx(num_attr(node, "x1") + dx)
            y1 = ty(num_attr(node, "y1") + dy)
            x2 = tx(num_attr(node, "x2") + dx)
            y2 = ty(num_attr(node, "y2") + dy)
            conn = slide.shapes.add_connector(1, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
            conn.line.color.rgb = rgb(stroke_hex or tokens["muted"])
            conn.line.width = Pt(1.5)

        elif tag in ("polyline", "polygon", "path"):
            if "pele-marker" in cls or "marker" in (node.attrib.get("id") or ""):
                return
            pts_raw = node.attrib.get("points", "")
            if tag == "path":
                d = node.attrib.get("d", "")
                nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", d)]
                pts = [(nums[k], nums[k + 1]) for k in range(0, len(nums) - 1, 2)]
            else:
                nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", pts_raw)]
                pts = [(nums[k], nums[k + 1]) for k in range(0, len(nums) - 1, 2)]
            if len(pts) >= 2:
                for idx in range(len(pts) - 1):
                    x1, y1 = tx(pts[idx][0] + dx), ty(pts[idx][1] + dy)
                    x2, y2 = tx(pts[idx + 1][0] + dx), ty(pts[idx + 1][1] + dy)
                    conn = slide.shapes.add_connector(1, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
                    conn.line.color.rgb = rgb(stroke_hex or tokens["muted"])
                    conn.line.width = Pt(1.5)

        elif tag == "text":
            tspans = [ch for ch in node if ch.tag.split("}")[-1].lower() == "tspan"]
            if tspans:
                txt = "\n".join(" ".join("".join(ts.itertext()).split()).strip() for ts in tspans if "".join(ts.itertext()).strip())
            else:
                txt = " ".join("".join(node.itertext()).split()).strip()
            if not txt:
                return
            x = tx(num_attr(node, "x") + dx)
            y = ty(num_attr(node, "y") + dy)
            fs_raw = st.get("font-size") or node.attrib.get("font-size") or "14"
            fs_m = re.match(r"(\d+(?:\.\d+)?)", fs_raw)
            fs_px = float(fs_m.group(1)) if fs_m else 14.0
            pt_size = max(11.0, min(26.0, fs_px * scale * 72.0 * 0.95))
            anchor = (st.get("text-anchor") or node.attrib.get("text-anchor") or "middle").lower()
            lines = txt.split("\n")
            max_len = max(len(ln) for ln in lines)
            w_est = max(1.8, min(4.8, max_len * pt_size / 72.0 * 1.1 + 0.35))
            h_est = max(0.36, len(lines) * pt_size / 72.0 * 1.45)
            bx = x - w_est / 2.0 if anchor == "middle" else (x - w_est if anchor == "end" else x)
            by = y - h_est * 0.55
            tb = slide.shapes.add_textbox(Inches(bx), Inches(by), Inches(w_est), Inches(h_est))
            tf = tb.text_frame
            tf.word_wrap = True
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            for l_i, line in enumerate(lines):
                p = tf.paragraphs[0] if l_i == 0 else tf.add_paragraph()
                p.alignment = (
                    PP_ALIGN.CENTER if anchor == "middle" else (PP_ALIGN.RIGHT if anchor == "end" else PP_ALIGN.LEFT)
                )
                r = p.add_run()
                r.text = line
                r.font.size = Pt(pt_size)
                r.font.color.rgb = rgb(fill_hex or tokens["ink"])
            return

        for ch in node:
            walk(ch, dx, dy)

    walk(svg_el)


def add_textbox(
    slide: Any,
    x: float,
    y: float,
    w: float,
    h: float,
    text: str,
    font_size: int = 16,
    color_hex: str = "111111",
    bold: bool = False,
    align: PP_ALIGN = PP_ALIGN.LEFT,
) -> Any:
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.alignment = align
    run = p.add_run()
    run.text = text
    run.font.size = Pt(font_size)
    run.font.bold = bold
    run.font.color.rgb = rgb(color_hex)
    return tb


def export_html_to_pptx(html_path: Path, out_pptx: Path) -> dict[str, int]:
    raw_html = html_path.read_text(encoding="utf-8")
    tokens = extract_theme_tokens(raw_html)
    notes_map = extract_speaker_notes(raw_html)
    doc = lxml_html.fromstring(raw_html)
    sections = doc.xpath('//section[contains(concat(" ", normalize-space(@class), " "), " slide ")]')

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W)
    prs.slide_height = Inches(SLIDE_H)
    blank = prs.slide_layouts[6]

    counts = {"slides": 0, "courseware_cards": 0, "svg_diagrams": 0}

    for idx, sec in enumerate(sections, 1):
        counts["slides"] += 1
        slide = prs.slides.add_slide(blank)
        bg = slide.background
        bg.fill.solid()
        is_accent = "accent" in (sec.attrib.get("class") or "").split()
        bg.fill.fore_color.rgb = rgb(tokens["accent"] if is_accent else tokens["paper"])
        fg_hex = tokens["accent-on"] if is_accent else tokens["ink"]
        muted_hex = tokens["accent-on"] if is_accent else tokens["muted"]

        sid = sec.attrib.get("data-slide-id", f"slide-{idx}")
        cw_src = sec.attrib.get("data-courseware")

        # 1. Embedded courseware slide -> Launch Card (do NOT flatten courseware into PPT)
        if cw_src or "courseware-embed" in (sec.attrib.get("class") or "").split():
            counts["courseware_cards"] += 1
            title_els = sec.xpath('.//*[contains(@class,"cw-title") or self::h1 or self::h2]')
            cw_title = clean_text(title_els[0]) if title_els else f"互动课件 #{idx}"
            iframe_els = sec.xpath(".//iframe")
            href = cw_src or (iframe_els[0].attrib.get("data-cw-rel") or iframe_els[0].attrib.get("src") if iframe_els else "")
            if not href:
                href = f"./courseware/{Path(cw_src).name}" if cw_src else "./courseware/"

            add_textbox(slide, 0.75, 0.55, 11.8, 0.45, "INTERACTIVE COURSEWARE · 无需转码，直接打开原互动课件", 13, tokens["accent"], True)
            add_textbox(slide, 0.75, 1.05, 11.8, 0.8, cw_title, 30, fg_hex, True)

            card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.85), Inches(2.15), Inches(11.6), Inches(4.2))
            card.fill.solid()
            card.fill.fore_color.rgb = rgb(tokens["paper-2"])
            card.line.color.rgb = rgb(tokens["accent"])
            card.line.width = Pt(2)
            tf = card.text_frame
            tf.word_wrap = True
            tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            p1 = tf.paragraphs[0]
            p1.alignment = PP_ALIGN.CENTER
            r1 = p1.add_run()
            r1.text = "点击此处打开配套交互课件（HTML 原生运行）"
            r1.font.size = Pt(22)
            r1.font.bold = True
            r1.font.color.rgb = rgb(tokens["accent"])
            r1.hyperlink.address = href

            p2 = tf.add_paragraph()
            p2.alignment = PP_ALIGN.CENTER
            r2 = p2.add_run()
            r2.text = f"\n相对路径：{href}"
            r2.font.size = Pt(14)
            r2.font.color.rgb = rgb(tokens["muted"])

            if sid in notes_map:
                slide.notes_slide.notes_text_frame.text = notes_map[sid]
            continue

        # 2. Regular slide header
        h_els = sec.xpath(".//h1 | .//h2")
        title_txt = clean_text(h_els[0]) if h_els else f"Slide {idx}"
        is_hero = "hero" in (sec.attrib.get("class") or "").split()

        if is_hero:
            add_textbox(slide, 0.9, 2.1, 11.5, 1.4, title_txt, 40, fg_hex, True, PP_ALIGN.CENTER)
            subs = sec.xpath(".//p")
            if subs:
                add_textbox(slide, 1.4, 3.65, 10.5, 1.2, clean_text(subs[0]), 20, muted_hex, False, PP_ALIGN.CENTER)
        else:
            add_textbox(slide, 0.7, 0.45, 11.9, 0.85, title_txt, 28, fg_hex, True)

            y_cursor = 1.45
            svgs = sec.xpath(".//svg[not(ancestor::svg)]")
            if svgs:
                counts["svg_diagrams"] += 1
                render_svg_to_slide(slide, svgs[0], 0.7, y_cursor, 11.9, 4.6, tokens)
                caps = sec.xpath(".//figcaption")
                if caps:
                    add_textbox(slide, 0.7, 6.25, 11.9, 0.6, clean_text(caps[0]), 15, muted_hex, False, PP_ALIGN.CENTER)
            else:
                tables = sec.xpath(".//table")
                if tables:
                    rows = tables[0].xpath(".//tr")
                    if rows:
                        n_rows = len(rows)
                        n_cols = max(len(r.xpath("./th|./td")) for r in rows)
                        if n_cols > 0:
                            tbl_shape = slide.shapes.add_table(
                                n_rows, n_cols, Inches(0.75), Inches(y_cursor), Inches(11.8), Inches(min(5.0, n_rows * 0.65))
                            )
                            tbl = tbl_shape.table
                            for r_i, tr in enumerate(rows):
                                cells = tr.xpath("./th|./td")
                                for c_i in range(min(n_cols, len(cells))):
                                    cell = tbl.cell(r_i, c_i)
                                    cell.text = clean_text(cells[c_i])
                                    for para in cell.text_frame.paragraphs:
                                        for run in para.runs:
                                            run.font.size = Pt(14)
                                            run.font.bold = r_i == 0
                else:
                    # Collect concise bullet / card text (skip heading already placed)
                    items = []
                    for node in sec.xpath(".//li | .//p[not(ancestor::figcaption)]"):
                        t = clean_text(node)
                        if t and t != title_txt and t not in items:
                            items.append(t)
                    if items:
                        tb = slide.shapes.add_textbox(Inches(0.8), Inches(y_cursor), Inches(11.7), Inches(5.3))
                        tf = tb.text_frame
                        tf.word_wrap = True
                        for b_i, line in enumerate(items[:8]):
                            p = tf.paragraphs[0] if b_i == 0 else tf.add_paragraph()
                            p.space_after = Pt(10)
                            r = p.add_run()
                            r.text = f"• {line}"
                            r.font.size = Pt(18)
                            r.font.color.rgb = rgb(fg_hex)

        if sid in notes_map:
            slide.notes_slide.notes_text_frame.text = notes_map[sid]

    out_pptx.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_pptx))
    return counts


def main() -> int:
    ap = argparse.ArgumentParser(description="Export visual-slide-chain HTML deck to editable .pptx")
    ap.add_argument("input_html", help="Built HTML deck path")
    ap.add_argument("output_pptx", help="Destination .pptx path")
    args = ap.parse_args()

    counts = export_html_to_pptx(Path(args.input_html).resolve(), Path(args.output_pptx).resolve())
    print(
        f"✓ Exported {args.output_pptx} | slides={counts['slides']} "
        f"svg_diagrams={counts['svg_diagrams']} courseware_cards={counts['courseware_cards']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
