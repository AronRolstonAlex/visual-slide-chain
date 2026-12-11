#!/usr/bin/env python3
"""
Stage 3 (visual-slide-chain v1.1.0):
High-fidelity native editable .pptx exporter powered by unmodified hugohe3/ppt-master
(when installed), with seamless fallback to the built-in python-pptx exporter.

Pipeline when --engine auto|ppt-master finds ppt-master:
  1. Parses Stage 2 HTML slides + theme tokens + SPEAKER_NOTES.
  2. Converts each slide into a compliant 1280x720 SVG (resolving CSS var() and
     Pele Mermaid styles into explicit #RRGGBB attributes) and writes notes/*.md.
  3. Embedded courseware slides (data-courseware) are rendered as Courseware
     Launch Cards (never flattening interactive HTML courseware).
  4. Runs ppt-master's svg_quality_checker.py (--stage final) and svg_to_pptx.py
     (--quick-generate --primary-language zh-CN --with-notes).
  5. Attaches clickable PowerPoint hyperlinks on Courseware Launch Cards.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from xml.sax.saxutils import escape as xml_escape

from lxml import etree, html as lxml_html
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt


SLIDE_W = 13.333
SLIDE_H = 7.5
SVG_W = 1280
SVG_H = 720
SVG_NS = "http://www.w3.org/2000/svg"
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
    return " ".join("".join(el.itertext()).split()).strip()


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
                "_bg": tokens["paper"],
                "mask": tokens["paper"],
                "paper": tokens["paper"],
                "paper-2": tokens["paper-2"],
                "surface": tokens["paper-2"],
                "text": tokens["ink"],
                "ink": tokens["ink"],
                "_fg": tokens["ink"],
                "text-muted": tokens["muted"],
                "text-dim": tokens["muted"],
                "muted": tokens["muted"],
                "_m": tokens["muted"],
                "_l": tokens["muted"],
                "arrow": tokens["muted"],
                "border-bright": tokens["line"],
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
        return default or tokens["muted"]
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


def find_ppt_master(explicit: str | None = None) -> Path | None:
    candidates = []
    if explicit:
        candidates.append(Path(explicit))
    if os.environ.get("PPT_MASTER_DIR"):
        candidates.append(Path(os.environ["PPT_MASTER_DIR"]))
    candidates.extend([
        Path("/root/.dsh/skill-registry/third-party/ppt-master"),
        Path.home() / ".dsh/skill-registry/third-party/ppt-master",
        Path.home() / ".dsh/skills/ppt-master",
    ])
    for c in candidates:
        if (c / "scripts/svg_to_pptx.py").is_file() and (c / "scripts/svg_quality_checker.py").is_file():
            return c
    return None


def bake_inline_svg_for_ppt_master(svg_el: Any, tokens: dict[str, str], target_x: float, target_y: float, target_w: float, target_h: float) -> str:
    """Flatten inline HTML <svg> into ppt-master compliant root-coordinate shapes inside <g id='diagram-layer'> (no nested scale())."""
    vb = svg_el.attrib.get("viewBox") or svg_el.attrib.get("viewbox") or ""
    parts = [float(x) for x in re.split(r"[\s,]+", vb.strip()) if re.match(r"^-?\d+(?:\.\d+)?$", x)]
    if len(parts) == 4:
        vx, vy, vw, vh = parts
    else:
        vx, vy = 0.0, 0.0
        vw = num_attr(svg_el, "width", 800.0)
        vh = num_attr(svg_el, "height", 450.0)
    if vw <= 0 or vh <= 0:
        return ""
    scale = min(target_w / vw, target_h / vh)
    ox = target_x + (target_w - vw * scale) / 2.0 - vx * scale
    oy = target_y + (target_h - vh * scale) / 2.0 - vy * scale

    tx = lambda x: ox + x * scale
    ty = lambda y: oy + y * scale

    emitted: list[str] = []

    def scale_path_d(d: str, dx: float, dy: float) -> str:
        # Convert M/L/C/Q/Z path tokens into scaled root coordinates
        tokens_p = re.findall(r"[A-Za-z]|-?\d+(?:\.\d+)?", d)
        out_p: list[str] = []
        cmd = ""
        i = 0
        while i < len(tokens_p):
            tk = tokens_p[i]
            if tk.isalpha():
                cmd = tk
                out_p.append(cmd.upper())
                i += 1
                continue
            if cmd in ("M", "L", "T") and i + 1 < len(tokens_p):
                x, y = float(tokens_p[i]), float(tokens_p[i + 1])
                out_p.append(f"{tx(x + dx):.1f} {ty(y + dy):.1f}")
                i += 2
            elif cmd == "H":
                out_p.append(f"{tx(float(tokens_p[i]) + dx):.1f}")
                i += 1
            elif cmd == "V":
                out_p.append(f"{ty(float(tokens_p[i]) + dy):.1f}")
                i += 1
            elif cmd in ("C",) and i + 5 < len(tokens_p):
                pts = [float(tokens_p[i + k]) for k in range(6)]
                out_p.append(
                    f"{tx(pts[0]+dx):.1f} {ty(pts[1]+dy):.1f} "
                    f"{tx(pts[2]+dx):.1f} {ty(pts[3]+dy):.1f} "
                    f"{tx(pts[4]+dx):.1f} {ty(pts[5]+dy):.1f}"
                )
                i += 6
            elif cmd in ("S", "Q") and i + 3 < len(tokens_p):
                pts = [float(tokens_p[i + k]) for k in range(4)]
                out_p.append(
                    f"{tx(pts[0]+dx):.1f} {ty(pts[1]+dy):.1f} "
                    f"{tx(pts[2]+dx):.1f} {ty(pts[3]+dy):.1f}"
                )
                i += 4
            else:
                out_p.append(tokens_p[i])
                i += 1
        return " ".join(out_p)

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
            rw = num_attr(node, "width")
            rh = num_attr(node, "height")
            if rw <= 0 or rh <= 0 or (rw >= vw * 0.96 and rh >= vh * 0.96 and fill_hex in ("", tokens["paper"])):
                return
            x = tx(num_attr(node, "x") + dx)
            y = ty(num_attr(node, "y") + dy)
            rx = num_attr(node, "rx", 0.0) * scale
            f_col = f"#{fill_hex}" if fill_hex else f"#{tokens['paper-2']}"
            s_col = f"#{stroke_hex}" if stroke_hex else f"#{tokens['accent']}"
            rx_attr = f' rx="{rx:.1f}"' if rx > 0 else ""
            emitted.append(f'    <rect x="{x:.1f}" y="{y:.1f}" width="{rw*scale:.1f}" height="{rh*scale:.1f}"{rx_attr} fill="{f_col}" stroke="{s_col}" stroke-width="2"/>')
        elif tag in ("circle", "ellipse"):
            cx = tx(num_attr(node, "cx") + dx)
            cy = ty(num_attr(node, "cy") + dy)
            rx = (num_attr(node, "r") if tag == "circle" else num_attr(node, "rx")) * scale
            ry = rx if tag == "circle" else num_attr(node, "ry") * scale
            if rx > 0 and ry > 0:
                f_col = f"#{fill_hex}" if fill_hex else f"#{tokens['paper-2']}"
                s_col = f"#{stroke_hex}" if stroke_hex else f"#{tokens['accent']}"
                emitted.append(f'    <ellipse cx="{cx:.1f}" cy="{cy:.1f}" rx="{rx:.1f}" ry="{ry:.1f}" fill="{f_col}" stroke="{s_col}" stroke-width="2"/>')
        elif tag == "line":
            x1, y1 = tx(num_attr(node, "x1") + dx), ty(num_attr(node, "y1") + dy)
            x2, y2 = tx(num_attr(node, "x2") + dx), ty(num_attr(node, "y2") + dy)
            s_col = f"#{stroke_hex}" if stroke_hex else f"#{tokens['muted']}"
            emitted.append(f'    <line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" stroke="{s_col}" stroke-width="2"/>')
        elif tag in ("polyline", "polygon"):
            if "pele-marker" in cls:
                return
            nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", node.attrib.get("points", ""))]
            pts = " ".join(f"{tx(nums[k]+dx):.1f},{ty(nums[k+1]+dy):.1f}" for k in range(0, len(nums) - 1, 2))
            if pts:
                s_col = f"#{stroke_hex}" if stroke_hex else f"#{tokens['muted']}"
                f_col = f"#{fill_hex}" if fill_hex else "none"
                emitted.append(f'    <{tag} points="{pts}" fill="{f_col}" stroke="{s_col}" stroke-width="2"/>')
        elif tag == "path":
            if "pele-marker" in cls:
                return
            d_scaled = scale_path_d(node.attrib.get("d", ""), dx, dy)
            if d_scaled:
                s_col = f"#{stroke_hex}" if stroke_hex else f"#{tokens['muted']}"
                emitted.append(f'    <path d="{d_scaled}" fill="none" stroke="{s_col}" stroke-width="2"/>')
        elif tag == "text":
            tspans = [ch for ch in node if ch.tag.split("}")[-1].lower() == "tspan"]
            lines = (
                [" ".join("".join(ts.itertext()).split()).strip() for ts in tspans if "".join(ts.itertext()).strip()]
                if tspans
                else [" ".join("".join(node.itertext()).split()).strip()]
            )
            lines = [ln for ln in lines if ln]
            if not lines:
                return
            fs_m = re.match(r"(\d+(?:\.\d+)?)", st.get("font-size") or node.attrib.get("font-size") or "14")
            fs_scaled = max(12.0, min(28.0, (float(fs_m.group(1)) if fs_m else 14.0) * scale))
            anchor = (st.get("text-anchor") or node.attrib.get("text-anchor") or "middle").lower()
            f_col = f"#{fill_hex}" if fill_hex else f"#{tokens['ink']}"
            base_x = tx(num_attr(node, "x") + dx)
            base_y = ty(num_attr(node, "y") + dy)
            if len(lines) == 1:
                emitted.append(f'    <text x="{base_x:.1f}" y="{base_y:.1f}" font-size="{fs_scaled:.1f}" text-anchor="{anchor}" fill="{f_col}">{xml_escape(lines[0])}</text>')
            else:
                start_y = base_y - (len(lines) - 1) * fs_scaled * 0.55
                spans = "".join(
                    f'<tspan x="{base_x:.1f}" dy="{"0" if li == 0 else f"{fs_scaled*1.25:.1f}"}">{xml_escape(ln)}</tspan>'
                    for li, ln in enumerate(lines)
                )
                emitted.append(f'    <text x="{base_x:.1f}" y="{start_y:.1f}" font-size="{fs_scaled:.1f}" text-anchor="{anchor}" fill="{f_col}">{spans}</text>')
            return

        for ch in list(node):
            walk(ch, dx, dy)

    walk(svg_el)
    return (
        f'  <g id="diagram-layer" data-pptx-bounds="{target_x} {target_y} {target_w} {target_h}">\n'
        + "\n".join(emitted)
        + "\n  </g>"
    )


def wrap_text_lines(text: str, max_chars: int = 40) -> list[str]:
    words_list = text.split()
    if len(words_list) <= 1 and len(text) > max_chars:
        return [text[i : i + max_chars] for i in range(0, len(text), max_chars)]
    lines: list[str] = []
    cur = ""
    for ch in text:
        cur += ch
        if len(cur) >= max_chars and ch in (" ", "，", "。", "、", "；", ",", "."):
            lines.append(cur.strip())
            cur = ""
    if cur.strip():
        lines.append(cur.strip())
    return lines or [text]


def build_compliant_svg_slide(
    sec: Any,
    idx: int,
    tokens: dict[str, str],
) -> tuple[str, dict[str, str] | None]:
    """Build a ppt-master quality-checker compliant 1280x720 SVG for one slide.
    Returns (svg_xml, courseware_info_or_None).
    """
    classes = (sec.attrib.get("class") or "").split()
    is_accent = "accent" in classes
    is_hero = "hero" in classes
    bg_hex = tokens["accent"] if is_accent else tokens["paper"]
    fg_hex = tokens["accent-on"] if is_accent else tokens["ink"]
    muted_hex = tokens["accent-on"] if is_accent else tokens["muted"]

    cw_src = sec.attrib.get("data-courseware")
    is_cw = bool(cw_src or "courseware-embed" in classes)

    parts = [
        f'<svg xmlns="{SVG_NS}" viewBox="0 0 {SVG_W} {SVG_H}" width="{SVG_W}" height="{SVG_H}" '
        f'lang="zh-CN" font-family="Noto Sans SC, Arial, sans-serif" '
        f'data-pptx-page-role="{"cover" if is_hero else "content"}">',
        f'  <rect id="bg-rect" data-pptx-role="background" x="0" y="0" width="{SVG_W}" height="{SVG_H}" fill="#{bg_hex}"/>',
    ]

    if is_cw:
        title_els = sec.xpath('.//*[contains(@class,"cw-title") or self::h1 or self::h2]')
        cw_title = xml_escape(clean_text(title_els[0]) if title_els else f"互动课件 #{idx}")
        iframe_els = sec.xpath(".//iframe")
        href = cw_src or (iframe_els[0].attrib.get("data-cw-rel") or iframe_els[0].attrib.get("src") if iframe_els else "")
        if not href:
            href = "./courseware/"
        marker = f"点击此处打开配套交互课件（{cw_title}）"
        parts.append('  <g id="courseware-card" data-pptx-bounds="72 48 1136 580">')
        parts.append(f'    <text x="72" y="76" font-size="18" font-weight="bold" fill="#{tokens["accent"]}">INTERACTIVE COURSEWARE · 无需转码，直接打开原互动课件</text>')
        parts.append(f'    <text x="72" y="132" font-size="36" font-weight="bold" fill="#{fg_hex}">{cw_title}</text>')
        parts.append(f'    <rect x="80" y="190" width="1120" height="430" rx="16" fill="#{tokens["paper-2"]}" stroke="#{tokens["accent"]}" stroke-width="3"/>')
        parts.append(f'    <text x="640" y="385" font-size="26" font-weight="bold" text-anchor="middle" fill="#{tokens["accent"]}">{xml_escape(marker)}</text>')
        parts.append(f'    <text x="640" y="438" font-size="18" text-anchor="middle" fill="#{tokens["muted"]}">相对路径：{xml_escape(href)}</text>')
        parts.append("  </g>")
        parts.append("</svg>")
        return "\n".join(parts), {"marker": marker, "href": href}

    h_els = sec.xpath(".//h1 | .//h2")
    title_txt = clean_text(h_els[0]) if h_els else f"Slide {idx}"

    if is_hero:
        parts.append('  <g id="hero-title" data-pptx-bounds="80 220 1120 220">')
        parts.append(f'    <text x="640" y="300" font-size="56" font-weight="bold" text-anchor="middle" fill="#{fg_hex}">{xml_escape(title_txt)}</text>')
        subs = sec.xpath(".//p")
        if subs:
            parts.append(f'    <text x="640" y="380" font-size="24" text-anchor="middle" fill="#{muted_hex}">{xml_escape(clean_text(subs[0]))}</text>')
        parts.append("  </g>")
        parts.append("</svg>")
        return "\n".join(parts), None

    parts.append('  <g id="slide-header" data-pptx-bounds="68 44 1144 72">')
    parts.append(f'    <text x="68" y="84" font-size="34" font-weight="bold" fill="#{fg_hex}">{xml_escape(title_txt)}</text>')
    parts.append(f'    <line x1="68" y1="108" x2="1212" y2="108" stroke="#{tokens["line"]}" stroke-width="1.5"/>')
    parts.append("  </g>")

    svgs = sec.xpath(".//svg[not(ancestor::svg)]")
    if svgs:
        baked = bake_inline_svg_for_ppt_master(svgs[0], tokens, 68, 130, 1144, 480)
        if baked:
            parts.append(baked)
        caps = sec.xpath(".//figcaption")
        if caps:
            parts.append('  <g id="caption-layer" data-pptx-bounds="68 635 1144 45">')
            parts.append(f'    <text x="640" y="665" font-size="18" text-anchor="middle" fill="#{muted_hex}">{xml_escape(clean_text(caps[0]))}</text>')
            parts.append("  </g>")
    else:
        tables = sec.xpath(".//table")
        if tables:
            rows = tables[0].xpath(".//tr")
            if rows:
                n_rows = len(rows)
                n_cols = max(len(r.xpath("./th|./td")) for r in rows)
                if n_cols > 0:
                    tbl_x, tbl_y, tbl_w = 68, 140, 1144
                    row_h = min(84, int(480 / max(n_rows, 1)))
                    col_w = tbl_w / n_cols
                    parts.append(f'  <g id="table-layer" data-pptx-bounds="{tbl_x} {tbl_y} {tbl_w} {row_h * n_rows}">')
                    for r_i, tr in enumerate(rows):
                        ry = tbl_y + r_i * row_h
                        row_fill = tokens["accent"] if r_i == 0 else (tokens["paper-2"] if r_i % 2 == 1 else tokens["paper"])
                        row_fg = tokens["accent-on"] if r_i == 0 else fg_hex
                        parts.append(f'    <rect x="{tbl_x}" y="{ry}" width="{tbl_w}" height="{row_h}" fill="#{row_fill}" stroke="#{tokens["line"]}" stroke-width="1"/>')
                        cells = tr.xpath("./th|./td")
                        for c_i in range(min(n_cols, len(cells))):
                            cx = tbl_x + c_i * col_w + 18
                            cy = ry + row_h * 0.62
                            fw = "bold" if r_i == 0 else "normal"
                            parts.append(f'    <text x="{cx:.1f}" y="{cy:.1f}" font-size="20" font-weight="{fw}" fill="#{row_fg}">{xml_escape(clean_text(cells[c_i]))}</text>')
                    parts.append("  </g>")
        else:
            items = []
            for node in sec.xpath(".//li | .//p[not(ancestor::figcaption)]"):
                t = clean_text(node)
                if t and t != title_txt and t not in items:
                    items.append(t)
            if items:
                parts.append('  <g id="content-layer" data-pptx-bounds="76 144 1128 500">')
                cy = 172
                for line in items[:6]:
                    for wline in wrap_text_lines(f"• {line}", 46):
                        parts.append(f'    <text x="76" y="{cy}" font-size="22" fill="#{fg_hex}">{xml_escape(wline)}</text>')
                        cy += 38
                    cy += 12
                parts.append("  </g>")

    parts.append("</svg>")
    return "\n".join(parts), None


def export_via_ppt_master(html_path: Path, out_pptx: Path, pm_dir: Path) -> dict[str, int]:
    raw_html = html_path.read_text(encoding="utf-8")
    tokens = extract_theme_tokens(raw_html)
    notes_map = extract_speaker_notes(raw_html)
    doc = lxml_html.fromstring(raw_html)
    sections = doc.xpath('//section[contains(concat(" ", normalize-space(@class), " "), " slide ")]')

    if not sections:
        raise RuntimeError("No <section class='slide'> elements found in HTML.")

    out_pptx.parent.mkdir(parents=True, exist_ok=True)
    tmp_dir = Path(tempfile.mkdtemp(prefix="vsc_pm_"))
    svg_dir = tmp_dir / "svg_output"
    notes_dir = tmp_dir / "notes"
    svg_dir.mkdir(parents=True, exist_ok=True)
    notes_dir.mkdir(parents=True, exist_ok=True)

    cw_cards: dict[int, dict[str, str]] = {}
    svg_diagrams = 0

    try:
        for idx, sec in enumerate(sections, 1):
            sid = re.sub(r"[^a-zA-Z0-9_-]", "_", sec.attrib.get("data-slide-id", f"slide_{idx}"))
            stem = f"{idx:02d}_{sid}"
            svg_xml, cw_info = build_compliant_svg_slide(sec, idx, tokens)
            (svg_dir / f"{stem}.svg").write_text(svg_xml, encoding="utf-8")
            if cw_info:
                cw_cards[idx] = cw_info
            if sec.xpath(".//svg[not(ancestor::svg)]"):
                svg_diagrams += 1
            if sid in notes_map or sec.attrib.get("data-slide-id", "") in notes_map:
                nt = notes_map.get(sec.attrib.get("data-slide-id", "")) or notes_map.get(sid, "")
                (notes_dir / f"{stem}.md").write_text(nt, encoding="utf-8")

        checker = pm_dir / "scripts/svg_quality_checker.py"
        exporter = pm_dir / "scripts/svg_to_pptx.py"

        chk_res = subprocess.run(
            [sys.executable, str(checker), str(tmp_dir), "--quick-generate", "--canonical-authoring", "--stage", "final", "--json"],
            capture_output=True,
            text=True,
        )
        if chk_res.returncode != 0:
            raise RuntimeError(f"ppt-master svg_quality_checker failed:\n{chk_res.stdout}\n{chk_res.stderr}")

        exp_res = subprocess.run(
            [sys.executable, str(exporter), str(tmp_dir), "--quick-generate", "--primary-language", "zh-CN", "--with-notes", "-o", str(out_pptx)],
            capture_output=True,
            text=True,
        )
        if exp_res.returncode != 0:
            raise RuntimeError(f"ppt-master svg_to_pptx failed:\n{exp_res.stdout}\n{exp_res.stderr}")

        # Attach clickable hyperlinks on courseware launch card slides (recursing into ppt-master GroupShapes)
        def walk_shapes(shapes: Any):
            for shp in shapes:
                yield shp
                if hasattr(shp, "shapes"):
                    yield from walk_shapes(shp.shapes)

        if cw_cards and out_pptx.is_file():
            prs = Presentation(str(out_pptx))
            for slide_idx, cw_info in cw_cards.items():
                if slide_idx <= len(prs.slides):
                    sl = prs.slides[slide_idx - 1]
                    for shp in walk_shapes(sl.shapes):
                        if shp.has_text_frame and cw_info["marker"][:10] in shp.text:
                            for para in shp.text_frame.paragraphs:
                                for run in para.runs:
                                    run.hyperlink.address = cw_info["href"]
            prs.save(str(out_pptx))

        return {"slides": len(sections), "svg_diagrams": svg_diagrams, "courseware_cards": len(cw_cards)}
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


# --- Built-in lightweight python-pptx fallback when ppt-master is absent ---

def render_svg_to_slide_builtin(slide: Any, svg_el: Any, box_x: float, box_y: float, box_w: float, box_h: float, tokens: dict[str, str]) -> None:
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
    ox = box_x + (box_w - vw * scale) / 2.0
    oy = box_y + (box_h - vh * scale) / 2.0
    tx = lambda x: ox + (x - vx) * scale
    ty = lambda y: oy + (y - vy) * scale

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
            w, h = num_attr(node, "width") * scale, num_attr(node, "height") * scale
            if w <= 0.02 or h <= 0.02 or (w >= vw * scale * 0.96 and h >= vh * scale * 0.96 and fill_hex in ("", tokens["paper"])):
                return
            if not fill_hex and not stroke_hex:
                fill_hex, stroke_hex = tokens["paper-2"], tokens["accent"]
            shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE if num_attr(node, "rx", 0.0) > 0 else MSO_SHAPE.RECTANGLE, Inches(tx(num_attr(node, "x") + dx)), Inches(ty(num_attr(node, "y") + dy)), Inches(w), Inches(h))
            if fill_hex:
                shp.fill.solid(); shp.fill.fore_color.rgb = rgb(fill_hex)
            else:
                shp.fill.background()
            if stroke_hex:
                shp.line.color.rgb = rgb(stroke_hex); shp.line.width = Pt(1.5)
            else:
                shp.line.fill.background()
        elif tag in ("circle", "ellipse"):
            rx = num_attr(node, "r") if tag == "circle" else num_attr(node, "rx")
            ry = rx if tag == "circle" else num_attr(node, "ry")
            if rx > 0 and ry > 0:
                shp = slide.shapes.add_shape(MSO_SHAPE.OVAL, Inches(tx(num_attr(node, "cx") + dx - rx)), Inches(ty(num_attr(node, "cy") + dy - ry)), Inches(rx * 2 * scale), Inches(ry * 2 * scale))
                if fill_hex:
                    shp.fill.solid(); shp.fill.fore_color.rgb = rgb(fill_hex)
                if stroke_hex:
                    shp.line.color.rgb = rgb(stroke_hex); shp.line.width = Pt(1.2)
        elif tag in ("line", "polyline", "polygon", "path"):
            if "pele-marker" in cls or "marker" in (node.attrib.get("id") or ""):
                return
            if tag == "line":
                pts = [(num_attr(node, "x1"), num_attr(node, "y1")), (num_attr(node, "x2"), num_attr(node, "y2"))]
            else:
                raw = node.attrib.get("d", "") if tag == "path" else node.attrib.get("points", "")
                nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", raw)]
                pts = [(nums[k], nums[k + 1]) for k in range(0, len(nums) - 1, 2)]
            for k in range(len(pts) - 1):
                c = slide.shapes.add_connector(1, Inches(tx(pts[k][0] + dx)), Inches(ty(pts[k][1] + dy)), Inches(tx(pts[k + 1][0] + dx)), Inches(ty(pts[k + 1][1] + dy)))
                c.line.color.rgb = rgb(stroke_hex or tokens["muted"]); c.line.width = Pt(1.5)
        elif tag == "text":
            tspans = [ch for ch in node if ch.tag.split("}")[-1].lower() == "tspan"]
            txt = "\n".join(" ".join("".join(ts.itertext()).split()).strip() for ts in tspans if "".join(ts.itertext()).strip()) if tspans else " ".join("".join(node.itertext()).split()).strip()
            if not txt:
                return
            fs_m = re.match(r"(\d+(?:\.\d+)?)", st.get("font-size") or node.attrib.get("font-size") or "14")
            pt_size = max(11.0, min(26.0, (float(fs_m.group(1)) if fs_m else 14.0) * scale * 72.0 * 0.95))
            anchor = (st.get("text-anchor") or node.attrib.get("text-anchor") or "middle").lower()
            lines = txt.split("\n")
            w_est = max(1.8, min(4.8, max(len(l) for l in lines) * pt_size / 72.0 * 1.1 + 0.35))
            h_est = max(0.36, len(lines) * pt_size / 72.0 * 1.45)
            x, y = tx(num_attr(node, "x") + dx), ty(num_attr(node, "y") + dy)
            bx = x - w_est / 2.0 if anchor == "middle" else (x - w_est if anchor == "end" else x)
            tb = slide.shapes.add_textbox(Inches(bx), Inches(y - h_est * 0.55), Inches(w_est), Inches(h_est))
            tf = tb.text_frame; tf.word_wrap = True
            tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
            for li, line in enumerate(lines):
                p = tf.paragraphs[0] if li == 0 else tf.add_paragraph()
                p.alignment = PP_ALIGN.CENTER if anchor == "middle" else (PP_ALIGN.RIGHT if anchor == "end" else PP_ALIGN.LEFT)
                r = p.add_run(); r.text = line; r.font.size = Pt(pt_size); r.font.color.rgb = rgb(fill_hex or tokens["ink"])
            return
        for ch in node:
            walk(ch, dx, dy)

    walk(svg_el)


def add_textbox(slide: Any, x: float, y: float, w: float, h: float, text: str, font_size: int, color_hex: str, bold: bool = False, align: PP_ALIGN = PP_ALIGN.LEFT) -> None:
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame; tf.word_wrap = True
    p = tf.paragraphs[0]; p.alignment = align
    r = p.add_run(); r.text = text; r.font.size = Pt(font_size); r.font.bold = bold; r.font.color.rgb = rgb(color_hex)


def export_builtin(html_path: Path, out_pptx: Path) -> dict[str, int]:
    raw_html = html_path.read_text(encoding="utf-8")
    tokens = extract_theme_tokens(raw_html)
    notes_map = extract_speaker_notes(raw_html)
    doc = lxml_html.fromstring(raw_html)
    sections = doc.xpath('//section[contains(concat(" ", normalize-space(@class), " "), " slide ")]')

    prs = Presentation()
    prs.slide_width = Inches(SLIDE_W); prs.slide_height = Inches(SLIDE_H)
    blank = prs.slide_layouts[6]
    counts = {"slides": 0, "courseware_cards": 0, "svg_diagrams": 0}

    for idx, sec in enumerate(sections, 1):
        counts["slides"] += 1
        slide = prs.slides.add_slide(blank)
        is_accent = "accent" in (sec.attrib.get("class") or "").split()
        bg = slide.background; bg.fill.solid()
        bg.fill.fore_color.rgb = rgb(tokens["accent"] if is_accent else tokens["paper"])
        fg_hex = tokens["accent-on"] if is_accent else tokens["ink"]
        muted_hex = tokens["accent-on"] if is_accent else tokens["muted"]
        sid = sec.attrib.get("data-slide-id", f"slide-{idx}")
        cw_src = sec.attrib.get("data-courseware")

        if cw_src or "courseware-embed" in (sec.attrib.get("class") or "").split():
            counts["courseware_cards"] += 1
            title_els = sec.xpath('.//*[contains(@class,"cw-title") or self::h1 or self::h2]')
            cw_title = clean_text(title_els[0]) if title_els else f"互动课件 #{idx}"
            iframe_els = sec.xpath(".//iframe")
            href = cw_src or (iframe_els[0].attrib.get("data-cw-rel") or iframe_els[0].attrib.get("src") if iframe_els else "./courseware/")
            add_textbox(slide, 0.75, 0.55, 11.8, 0.45, "INTERACTIVE COURSEWARE · 无需转码，直接打开原互动课件", 13, tokens["accent"], True)
            add_textbox(slide, 0.75, 1.05, 11.8, 0.8, cw_title, 30, fg_hex, True)
            card = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(0.85), Inches(2.15), Inches(11.6), Inches(4.2))
            card.fill.solid(); card.fill.fore_color.rgb = rgb(tokens["paper-2"])
            card.line.color.rgb = rgb(tokens["accent"]); card.line.width = Pt(2)
            tf = card.text_frame; tf.word_wrap = True; tf.vertical_anchor = MSO_ANCHOR.MIDDLE
            p1 = tf.paragraphs[0]; p1.alignment = PP_ALIGN.CENTER
            r1 = p1.add_run(); r1.text = "点击此处打开配套交互课件（HTML 原生运行）"; r1.font.size = Pt(22); r1.font.bold = True; r1.font.color.rgb = rgb(tokens["accent"]); r1.hyperlink.address = href
            p2 = tf.add_paragraph(); p2.alignment = PP_ALIGN.CENTER
            r2 = p2.add_run(); r2.text = f"\n相对路径：{href}"; r2.font.size = Pt(14); r2.font.color.rgb = rgb(tokens["muted"])
            if sid in notes_map:
                slide.notes_slide.notes_text_frame.text = notes_map[sid]
            continue

        h_els = sec.xpath(".//h1 | .//h2")
        title_txt = clean_text(h_els[0]) if h_els else f"Slide {idx}"
        if "hero" in (sec.attrib.get("class") or "").split():
            add_textbox(slide, 0.9, 2.1, 11.5, 1.4, title_txt, 40, fg_hex, True, PP_ALIGN.CENTER)
            subs = sec.xpath(".//p")
            if subs:
                add_textbox(slide, 1.4, 3.65, 10.5, 1.2, clean_text(subs[0]), 20, muted_hex, False, PP_ALIGN.CENTER)
        else:
            add_textbox(slide, 0.7, 0.45, 11.9, 0.85, title_txt, 28, fg_hex, True)
            svgs = sec.xpath(".//svg[not(ancestor::svg)]")
            if svgs:
                counts["svg_diagrams"] += 1
                render_svg_to_slide_builtin(slide, svgs[0], 0.7, 1.45, 11.9, 4.6, tokens)
                caps = sec.xpath(".//figcaption")
                if caps:
                    add_textbox(slide, 0.7, 6.25, 11.9, 0.6, clean_text(caps[0]), 15, muted_hex, False, PP_ALIGN.CENTER)
            else:
                tables = sec.xpath(".//table")
                if tables:
                    rows = tables[0].xpath(".//tr")
                    n_cols = max((len(r.xpath("./th|./td")) for r in rows), default=0)
                    if rows and n_cols > 0:
                        tbl = slide.shapes.add_table(len(rows), n_cols, Inches(0.75), Inches(1.45), Inches(11.8), Inches(min(5.0, len(rows) * 0.65))).table
                        for r_i, tr in enumerate(rows):
                            for c_i, cell_el in enumerate(tr.xpath("./th|./td")[:n_cols]):
                                cell = tbl.cell(r_i, c_i); cell.text = clean_text(cell_el)
                                for para in cell.text_frame.paragraphs:
                                    for run in para.runs:
                                        run.font.size = Pt(14); run.font.bold = r_i == 0
                else:
                    items = [t for node in sec.xpath(".//li | .//p[not(ancestor::figcaption)]") if (t := clean_text(node)) and t != title_txt]
                    if items:
                        tb = slide.shapes.add_textbox(Inches(0.8), Inches(1.45), Inches(11.7), Inches(5.3))
                        tf = tb.text_frame; tf.word_wrap = True
                        for b_i, line in enumerate(items[:8]):
                            p = tf.paragraphs[0] if b_i == 0 else tf.add_paragraph()
                            p.space_after = Pt(10)
                            r = p.add_run(); r.text = f"• {line}"; r.font.size = Pt(18); r.font.color.rgb = rgb(fg_hex)

        if sid in notes_map:
            slide.notes_slide.notes_text_frame.text = notes_map[sid]

    out_pptx.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_pptx))
    return counts


def main() -> int:
    ap = argparse.ArgumentParser(description="Export visual-slide-chain HTML deck to editable .pptx")
    ap.add_argument("input_html", help="Built HTML deck path")
    ap.add_argument("output_pptx", help="Destination .pptx path")
    ap.add_argument("--engine", choices=["auto", "ppt-master", "builtin"], default="auto", help="PPTX conversion backend")
    ap.add_argument("--ppt-master-dir", default=None, help="Explicit path to unmodified hugohe3/ppt-master directory")
    args = ap.parse_args()

    in_path = Path(args.input_html).resolve()
    out_path = Path(args.output_pptx).resolve()
    pm_dir = find_ppt_master(args.ppt_master_dir) if args.engine != "builtin" else None

    if args.engine == "ppt-master" and pm_dir is None:
        print("✗ --engine ppt-master requested, but ppt-master was not found.", file=sys.stderr)
        return 2

    if pm_dir is not None:
        counts = export_via_ppt_master(in_path, out_path, pm_dir)
        engine_used = f"ppt-master ({pm_dir})"
    else:
        counts = export_builtin(in_path, out_path)
        engine_used = "builtin (python-pptx fallback)"

    print(
        f"✓ Exported {out_path} via {engine_used} | slides={counts['slides']} "
        f"svg_diagrams={counts['svg_diagrams']} courseware_cards={counts['courseware_cards']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
