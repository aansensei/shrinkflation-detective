#!/usr/bin/env python3
"""Generate all Shrinkflation Detective brand SVGs, favicons, manifest, and OG image.

Uses pure geometric vector construction (with wordmark letters rendered as vector paths,
not <text> elements) and 4x supersampled Pillow rasterization so the capital A remains
crisp at 16px, 32px, and all larger sizes.
"""

from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

from PIL import Image, ImageDraw

REPO_ROOT = Path(__file__).resolve().parent.parent
BRAND_DIR = REPO_ROOT / "brand"
CONCEPTS_DIR = BRAND_DIR / "concepts"
PUBLIC_BRAND_DIR = REPO_ROOT / "apps" / "web" / "public" / "brand"
PUBLIC_DIR = REPO_ROOT / "apps" / "web" / "public"
APP_DIR = REPO_ROOT / "apps" / "web" / "src" / "app"

BG_DARK = "#070B0C"
SURFACE_DARK = "#0E1517"
ACCENT = "#7FFFD4"
TEXT_LIGHT = "#F0FDF9"
INK_DARK = "#070B0C"
BG_LIGHT = "#F0FDF9"


def _hex_to_rgba(color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    c = color.lstrip("#")
    return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), alpha)


# Minimal geometric stroke-outline glyphs on a 6x8 grid for converting wordmark to SVG paths.
GLYPHS: dict[str, list[str]] = {
    "A": ["M0,8 L3,0 L6,8", "M1.2,5.4 L4.8,5.4"],
    "C": ["M5.6,1.2 A3,3.4 0 1,0 5.6,6.8"],
    "D": ["M0.6,0.4 L0.6,7.6 L3.2,7.6 A2.6,3.6 0 0,0 3.2,0.4 Z"],
    "E": ["M5.4,0.6 L0.8,0.6 L0.8,7.4 L5.4,7.4", "M0.8,4 L4.6,4"],
    "F": ["M5.4,0.6 L0.8,0.6 L0.8,7.6", "M0.8,4 L4.6,4"],
    "H": ["M0.8,0.4 L0.8,7.6", "M5.2,0.4 L5.2,7.6", "M0.8,4 L5.2,4"],
    "I": ["M3,0.4 L3,7.6", "M1.4,0.6 L4.6,0.6", "M1.4,7.4 L4.6,7.4"],
    "K": ["M0.8,0.4 L0.8,7.6", "M5.4,0.6 L1.0,4.2 L5.4,7.6"],
    "L": ["M0.8,0.4 L0.8,7.4 L5.4,7.4"],
    "N": ["M0.8,7.6 L0.8,0.6 L5.2,7.4 L5.2,0.4"],
    "O": ["M3,0.6 A2.4,3.4 0 1,0 3,7.4 A2.4,3.4 0 1,0 3,0.6"],
    "R": ["M0.8,7.6 L0.8,0.6 L3.6,0.6 A1.8,1.8 0 0,1 3.6,4.2 L0.8,4.2", "M3.2,4.2 L5.4,7.6"],
    "S": ["M5.2,1.6 C5.2,0.4 0.8,0.4 0.8,2.2 C0.8,4.0 5.2,3.8 5.2,5.8 C5.2,7.6 0.8,7.6 0.8,6.4"],
    "T": ["M0.4,0.6 L5.6,0.6", "M3,0.6 L3,7.6"],
    "V": ["M0.6,0.4 L3,7.6 L5.4,0.4"],
    " ": [],
}


def wordmark_paths(text: str, x: float, y: float, scale: float, color: str, stroke_w: float) -> str:
    """Render uppercase text purely as SVG <path> outlines with zero <text> nodes."""
    parts: list[str] = []
    cursor_x = x
    advance = 7.8 * scale
    for ch in text.upper():
        strokes = GLYPHS.get(ch, [])
        if strokes:
            group_cmds = " ".join(strokes)
            parts.append(
                f'<path d="{group_cmds}" transform="translate({cursor_x:.2f},{y:.2f}) '
                f'scale({scale:.3f})" fill="none" stroke="{color}" '
                f'stroke-width="{stroke_w / scale:.2f}" stroke-linecap="square" '
                f'stroke-linejoin="miter"/>'
            )
        cursor_x += advance * (0.65 if ch == "I" else 0.72 if ch == " " else 1.0)
    return "\n  ".join(parts)


def symbol_svg(
    *,
    bg: str | None,
    ring_color: str,
    letter_color: str,
    optical_size: int = 64,
) -> str:
    """Build Concept 2 (Magnifier Lens A) SVG with optical simplification for 16px and 32px."""
    bg_rect = (
        f'<rect width="64" height="64" rx="4" fill="{bg}"/>'
        if bg is not None
        else ""
    )
    if optical_size <= 16:
        # Simplified bold geometry for 16px legibility: thicker ring, bold capital A.
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="16" height="16" role="img" aria-label="Shrinkflation Detective mark">
  {bg_rect}
  <circle cx="27" cy="27" r="20" fill="none" stroke="{ring_color}" stroke-width="6"/>
  <line x1="42" y1="42" x2="57" y2="57" stroke="{ring_color}" stroke-width="7.5" stroke-linecap="square"/>
  <path d="M16 40 L27 12 L38 40" fill="none" stroke="{letter_color}" stroke-width="6" stroke-linecap="square" stroke-linejoin="miter"/>
  <line x1="19.5" y1="31" x2="34.5" y2="31" stroke="{ring_color}" stroke-width="5.5" stroke-linecap="square"/>
</svg>
"""
    if optical_size <= 32:
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="32" height="32" role="img" aria-label="Shrinkflation Detective mark">
  {bg_rect}
  <circle cx="27" cy="27" r="20" fill="none" stroke="{ring_color}" stroke-width="4.5"/>
  <line x1="41.5" y1="41.5" x2="57" y2="57" stroke="{ring_color}" stroke-width="6" stroke-linecap="square"/>
  <path d="M17 39 L27 13 L37 39" fill="none" stroke="{letter_color}" stroke-width="4.8" stroke-linecap="square" stroke-linejoin="miter"/>
  <line x1="20.5" y1="30.5" x2="33.5" y2="30.5" stroke="{ring_color}" stroke-width="4.2" stroke-linecap="square"/>
</svg>
"""
    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64" role="img" aria-label="Shrinkflation Detective mark">
  {bg_rect}
  <circle cx="27" cy="27" r="20" fill="none" stroke="{ring_color}" stroke-width="3.6"/>
  <line x1="41.5" y1="41.5" x2="57.5" y2="57.5" stroke="{ring_color}" stroke-width="5.2" stroke-linecap="square"/>
  <path d="M17.5 39 L27 13.5 L36.5 39" fill="none" stroke="{letter_color}" stroke-width="4.2" stroke-linecap="square" stroke-linejoin="miter"/>
  <line x1="20.8" y1="30.5" x2="33.2" y2="30.5" stroke="{ring_color}" stroke-width="3.6" stroke-linecap="square"/>
</svg>
"""


def write_concepts() -> None:
    CONCEPTS_DIR.mkdir(parents=True, exist_ok=True)
    # Concept 1: Geometric fedora brim perched over capital A.
    concept_1 = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64" role="img" aria-label="Concept 1 Fedora A">
  <rect width="64" height="64" rx="4" fill="{BG_DARK}"/>
  <path d="M10 24 L54 24" stroke="{ACCENT}" stroke-width="3.6" stroke-linecap="square"/>
  <path d="M19 24 L23 11 L32 14 L41 11 L45 24 Z" fill="none" stroke="{ACCENT}" stroke-width="3.2" stroke-linejoin="miter"/>
  <path d="M18 54 L32 28 L46 54" fill="none" stroke="{TEXT_LIGHT}" stroke-width="4.2" stroke-linecap="square" stroke-linejoin="miter"/>
  <line x1="23" y1="45" x2="41" y2="45" stroke="{ACCENT}" stroke-width="3.6" stroke-linecap="square"/>
</svg>
"""
    # Concept 2 (Selected): Magnifier lens framing capital A with glint crossbar.
    concept_2 = symbol_svg(bg=BG_DARK, ring_color=ACCENT, letter_color=TEXT_LIGHT, optical_size=64)

    # Concept 3: Upturned trench collar chevrons framing capital A.
    concept_3 = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64" role="img" aria-label="Concept 3 Collar A">
  <rect width="64" height="64" rx="4" fill="{BG_DARK}"/>
  <path d="M8 22 L18 54 L26 42" fill="none" stroke="{ACCENT}" stroke-width="3.4" stroke-linecap="square" stroke-linejoin="miter"/>
  <path d="M56 22 L46 54 L38 42" fill="none" stroke="{ACCENT}" stroke-width="3.4" stroke-linecap="square" stroke-linejoin="miter"/>
  <path d="M21 48 L32 14 L43 48" fill="none" stroke="{TEXT_LIGHT}" stroke-width="4.2" stroke-linecap="square" stroke-linejoin="miter"/>
  <line x1="25" y1="36" x2="39" y2="36" stroke="{ACCENT}" stroke-width="3.6" stroke-linecap="square"/>
</svg>
"""
    (CONCEPTS_DIR / "concept-1-fedora-a.svg").write_text(concept_1, encoding="utf-8")
    (CONCEPTS_DIR / "concept-2-lens-a.svg").write_text(concept_2, encoding="utf-8")
    (CONCEPTS_DIR / "concept-3-collar-a.svg").write_text(concept_3, encoding="utf-8")


def write_brand_svgs() -> None:
    BRAND_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_BRAND_DIR.mkdir(parents=True, exist_ok=True)
    APP_DIR.mkdir(parents=True, exist_ok=True)

    # Core symbols
    files: dict[str, str] = {
        "symbol-dark.svg": symbol_svg(bg=BG_DARK, ring_color=ACCENT, letter_color=TEXT_LIGHT, optical_size=64),
        "symbol-light.svg": symbol_svg(bg=BG_LIGHT, ring_color=INK_DARK, letter_color=INK_DARK, optical_size=64),
        "symbol-mono.svg": symbol_svg(bg=None, ring_color=INK_DARK, letter_color=INK_DARK, optical_size=64),
        "symbol-16.svg": symbol_svg(bg=BG_DARK, ring_color=ACCENT, letter_color=TEXT_LIGHT, optical_size=16),
        "symbol-32.svg": symbol_svg(bg=BG_DARK, ring_color=ACCENT, letter_color=TEXT_LIGHT, optical_size=32),
        "safari-pinned-tab.svg": symbol_svg(bg=None, ring_color="#000000", letter_color="#000000", optical_size=32),
    }

    # Scalable favicon with prefers-color-scheme
    files["icon.svg"] = f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64" width="64" height="64">
  <style>
    .bg {{ fill: {BG_DARK}; }}
    .ring {{ stroke: {ACCENT}; }}
    .letter {{ stroke: {TEXT_LIGHT}; }}
    @media (prefers-color-scheme: light) {{
      .bg {{ fill: {BG_LIGHT}; }}
      .ring {{ stroke: {INK_DARK}; }}
      .letter {{ stroke: {INK_DARK}; }}
    }}
  </style>
  <rect class="bg" width="64" height="64" rx="4"/>
  <circle class="ring" cx="27" cy="27" r="20" fill="none" stroke-width="4.5"/>
  <line class="ring" x1="41.5" y1="41.5" x2="57" y2="57" stroke-width="6" stroke-linecap="square"/>
  <path class="letter" d="M17 39 L27 13 L37 39" fill="none" stroke-width="4.8" stroke-linecap="square" stroke-linejoin="miter"/>
  <line class="ring" x1="20.5" y1="30.5" x2="33.5" y2="30.5" stroke-width="4.2" stroke-linecap="square"/>
</svg>
"""

    # Horizontal lockups (320x64 -> scales cleanly to 160x32 in header)
    def build_horizontal(bg: str | None, ring: str, text_col: str, sub_col: str) -> str:
        bg_el = f'<rect width="320" height="64" rx="4" fill="{bg}"/>' if bg else ""
        top_words = wordmark_paths("SHRINKFLATION", 76, 13, 2.0, text_col, 2.1)
        bot_words = wordmark_paths("DETECTIVE", 76, 37, 1.65, sub_col, 1.8)
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 320 64" width="320" height="64" role="img" aria-label="Shrinkflation Detective">
  {bg_el}
  <g transform="translate(4,0)">
    <circle cx="27" cy="27" r="19" fill="none" stroke="{ring}" stroke-width="3.6"/>
    <line x1="41" y1="41" x2="56" y2="56" stroke="{ring}" stroke-width="5" stroke-linecap="square"/>
    <path d="M17.5 38.5 L27 14 L36.5 38.5" fill="none" stroke="{text_col}" stroke-width="4.1" stroke-linecap="square" stroke-linejoin="miter"/>
    <line x1="20.8" y1="30.2" x2="33.2" y2="30.2" stroke="{ring}" stroke-width="3.5" stroke-linecap="square"/>
  </g>
  {top_words}
  {bot_words}
</svg>
"""

    files["lockup-horizontal-dark.svg"] = build_horizontal(None, ACCENT, TEXT_LIGHT, ACCENT)
    files["lockup-horizontal-light.svg"] = build_horizontal(None, INK_DARK, INK_DARK, "#1E4E4A")
    files["lockup-horizontal-mono.svg"] = build_horizontal(None, INK_DARK, INK_DARK, INK_DARK)

    # Stacked lockups (240x140)
    def build_stacked(bg: str | None, ring: str, text_col: str, sub_col: str) -> str:
        bg_el = f'<rect width="240" height="140" rx="4" fill="{bg}"/>' if bg else ""
        top_words = wordmark_paths("SHRINKFLATION", 24, 86, 1.85, text_col, 1.95)
        bot_words = wordmark_paths("DETECTIVE", 58, 110, 1.55, sub_col, 1.7)
        return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 240 140" width="240" height="140" role="img" aria-label="Shrinkflation Detective">
  {bg_el}
  <g transform="translate(88,10)">
    <circle cx="27" cy="27" r="19" fill="none" stroke="{ring}" stroke-width="3.6"/>
    <line x1="41" y1="41" x2="56" y2="56" stroke="{ring}" stroke-width="5" stroke-linecap="square"/>
    <path d="M17.5 38.5 L27 14 L36.5 38.5" fill="none" stroke="{text_col}" stroke-width="4.1" stroke-linecap="square" stroke-linejoin="miter"/>
    <line x1="20.8" y1="30.2" x2="33.2" y2="30.2" stroke="{ring}" stroke-width="3.5" stroke-linecap="square"/>
  </g>
  {top_words}
  {bot_words}
</svg>
"""

    files["lockup-stacked-dark.svg"] = build_stacked(BG_DARK, ACCENT, TEXT_LIGHT, ACCENT)
    files["lockup-stacked-light.svg"] = build_stacked(BG_LIGHT, INK_DARK, INK_DARK, "#1E4E4A")

    for name, content in files.items():
        (BRAND_DIR / name).write_text(content, encoding="utf-8")
        (PUBLIC_BRAND_DIR / name).write_text(content, encoding="utf-8")

    # Wire Next.js app/icon.svg
    shutil.copyfile(BRAND_DIR / "icon.svg", APP_DIR / "icon.svg")


def render_mark_png(
    size: int,
    *,
    bg_hex: str | None = BG_DARK,
    ring_hex: str = ACCENT,
    letter_hex: str = TEXT_LIGHT,
    safe_zone_ratio: float = 1.0,
) -> Image.Image:
    """Render the Magnifier Lens A mark at 4x supersampling and downsample with Lanczos."""
    ss = 4
    canvas_size = size * ss
    bg_rgba = _hex_to_rgba(bg_hex, 255) if bg_hex else (0, 0, 0, 0)
    img = Image.new("RGBA", (canvas_size, canvas_size), bg_rgba)
    draw = ImageDraw.Draw(img)

    margin = (1.0 - safe_zone_ratio) * 0.5 * canvas_size
    inner = canvas_size * safe_zone_ratio
    scale = inner / 64.0

    def pt(x: float, y: float) -> tuple[float, float]:
        return (margin + x * scale, margin + y * scale)

    ring_rgba = _hex_to_rgba(ring_hex)
    letter_rgba = _hex_to_rgba(letter_hex)

    # Optical thickness boost for 16px and 32px icons
    if size <= 16:
        ring_w = max(2, int(round(6.0 * scale)))
        handle_w = max(2, int(round(7.5 * scale)))
        a_w = max(2, int(round(6.0 * scale)))
        bar_w = max(2, int(round(5.4 * scale)))
    elif size <= 32:
        ring_w = max(2, int(round(4.6 * scale)))
        handle_w = max(2, int(round(6.2 * scale)))
        a_w = max(2, int(round(4.8 * scale)))
        bar_w = max(2, int(round(4.2 * scale)))
    else:
        ring_w = max(2, int(round(3.8 * scale)))
        handle_w = max(2, int(round(5.2 * scale)))
        a_w = max(2, int(round(4.2 * scale)))
        bar_w = max(2, int(round(3.6 * scale)))

    # Magnifier ring
    cx, cy, r = 27.0, 27.0, 20.0
    bbox = [pt(cx - r, cy - r), pt(cx + r, cy + r)]
    draw.ellipse(bbox, outline=ring_rgba, width=ring_w)

    # Magnifier handle
    draw.line([pt(41.5, 41.5), pt(57.0, 57.0)], fill=ring_rgba, width=handle_w)

    # Bold capital A legs
    draw.line([pt(17.0, 39.0), pt(27.0, 13.0)], fill=letter_rgba, width=a_w)
    draw.line([pt(27.0, 13.0), pt(37.0, 39.0)], fill=letter_rgba, width=a_w)

    # Crossbar (lens glint)
    draw.line([pt(20.2, 30.5), pt(33.8, 30.5)], fill=ring_rgba, width=bar_w)

    return img.resize((size, size), Image.Resampling.LANCZOS)


def render_og_image() -> Image.Image:
    """Render 1200x630 Open Graph social share image on deep obsidian background."""
    img = Image.new("RGB", (1200, 630), _hex_to_rgba(BG_DARK)[:3])
    draw = ImageDraw.Draw(img)

    # Crisp 1px terminal grid frame
    border_col = (34, 62, 58)
    draw.rectangle([40, 40, 1160, 590], outline=border_col, width=2)
    draw.line([40, 120, 1160, 120], fill=border_col, width=1)
    draw.line([40, 510, 1160, 510], fill=border_col, width=1)

    # Paste large mark on left
    mark = render_mark_png(220, bg_hex=BG_DARK)
    img.paste(mark.convert("RGB"), (92, 205))

    # Geometric vector wordmark on right (no system font dependency)
    accent_rgb = _hex_to_rgba(ACCENT)[:3]
    text_rgb = _hex_to_rgba(TEXT_LIGHT)[:3]
    muted_rgb = (140, 163, 158)

    def draw_stroke_text(label: str, start_x: float, start_y: float, sc: float, col: tuple[int, int, int], width: int) -> None:
        cx = start_x
        for ch in label.upper():
            if ch == "A":
                draw.line([(cx, start_y + 8 * sc), (cx + 3 * sc, start_y), (cx + 6 * sc, start_y + 8 * sc)], fill=col, width=width)
                draw.line([(cx + 1.2 * sc, start_y + 5.4 * sc), (cx + 4.8 * sc, start_y + 5.4 * sc)], fill=col, width=width)
            elif ch == "S":
                pts = [(cx + 5.2 * sc, start_y + 1.2 * sc), (cx + 1.0 * sc, start_y + 1.2 * sc), (cx + 1.0 * sc, start_y + 4.0 * sc), (cx + 5.2 * sc, start_y + 4.0 * sc), (cx + 5.2 * sc, start_y + 7.2 * sc), (cx + 0.8 * sc, start_y + 7.2 * sc)]
                draw.line(pts, fill=col, width=width)
            elif ch == "H":
                draw.line([(cx + 0.8 * sc, start_y), (cx + 0.8 * sc, start_y + 8 * sc)], fill=col, width=width)
                draw.line([(cx + 5.2 * sc, start_y), (cx + 5.2 * sc, start_y + 8 * sc)], fill=col, width=width)
                draw.line([(cx + 0.8 * sc, start_y + 4 * sc), (cx + 5.2 * sc, start_y + 4 * sc)], fill=col, width=width)
            elif ch == "R":
                draw.line([(cx + 0.8 * sc, start_y + 8 * sc), (cx + 0.8 * sc, start_y), (cx + 5.0 * sc, start_y), (cx + 5.0 * sc, start_y + 4 * sc), (cx + 0.8 * sc, start_y + 4 * sc)], fill=col, width=width)
                draw.line([(cx + 3.0 * sc, start_y + 4 * sc), (cx + 5.2 * sc, start_y + 8 * sc)], fill=col, width=width)
            elif ch == "I":
                draw.line([(cx + 3 * sc, start_y), (cx + 3 * sc, start_y + 8 * sc)], fill=col, width=width)
            elif ch == "N":
                draw.line([(cx + 0.8 * sc, start_y + 8 * sc), (cx + 0.8 * sc, start_y), (cx + 5.2 * sc, start_y + 8 * sc), (cx + 5.2 * sc, start_y)], fill=col, width=width)
            elif ch == "K":
                draw.line([(cx + 0.8 * sc, start_y), (cx + 0.8 * sc, start_y + 8 * sc)], fill=col, width=width)
                draw.line([(cx + 5.2 * sc, start_y), (cx + 1.0 * sc, start_y + 4 * sc), (cx + 5.2 * sc, start_y + 8 * sc)], fill=col, width=width)
            elif ch == "F":
                draw.line([(cx + 5.2 * sc, start_y), (cx + 0.8 * sc, start_y), (cx + 0.8 * sc, start_y + 8 * sc)], fill=col, width=width)
                draw.line([(cx + 0.8 * sc, start_y + 4 * sc), (cx + 4.4 * sc, start_y + 4 * sc)], fill=col, width=width)
            elif ch == "L":
                draw.line([(cx + 0.8 * sc, start_y), (cx + 0.8 * sc, start_y + 7.6 * sc), (cx + 5.2 * sc, start_y + 7.6 * sc)], fill=col, width=width)
            elif ch == "T":
                draw.line([(cx + 0.4 * sc, start_y + 0.4 * sc), (cx + 5.6 * sc, start_y + 0.4 * sc)], fill=col, width=width)
                draw.line([(cx + 3.0 * sc, start_y + 0.4 * sc), (cx + 3.0 * sc, start_y + 8 * sc)], fill=col, width=width)
            elif ch == "O":
                draw.rectangle([cx + 0.8 * sc, start_y + 0.4 * sc, cx + 5.2 * sc, start_y + 7.6 * sc], outline=col, width=width)
            elif ch == "D":
                draw.line([(cx + 0.8 * sc, start_y), (cx + 0.8 * sc, start_y + 8 * sc), (cx + 4.2 * sc, start_y + 8 * sc), (cx + 5.4 * sc, start_y + 6 * sc), (cx + 5.4 * sc, start_y + 2 * sc), (cx + 4.2 * sc, start_y), (cx + 0.8 * sc, start_y)], fill=col, width=width)
            elif ch == "E":
                draw.line([(cx + 5.2 * sc, start_y + 0.4 * sc), (cx + 0.8 * sc, start_y + 0.4 * sc), (cx + 0.8 * sc, start_y + 7.6 * sc), (cx + 5.2 * sc, start_y + 7.6 * sc)], fill=col, width=width)
                draw.line([(cx + 0.8 * sc, start_y + 4 * sc), (cx + 4.4 * sc, start_y + 4 * sc)], fill=col, width=width)
            elif ch == "C":
                draw.line([(cx + 5.2 * sc, start_y + 0.4 * sc), (cx + 0.8 * sc, start_y + 0.4 * sc), (cx + 0.8 * sc, start_y + 7.6 * sc), (cx + 5.2 * sc, start_y + 7.6 * sc)], fill=col, width=width)
            elif ch == "V":
                draw.line([(cx + 0.6 * sc, start_y), (cx + 3.0 * sc, start_y + 8 * sc), (cx + 5.4 * sc, start_y)], fill=col, width=width)
            cx += (5.2 if ch == "I" else 7.6) * sc

    draw_stroke_text("SHRINKFLATION", 356, 232, 7.6, text_rgb, 6)
    draw_stroke_text("DETECTIVE", 356, 326, 6.2, accent_rgb, 5)

    # Decorative quantile ribbon indicator on lower right
    pts_p90 = [(356 + i * 70, 465 - int(18 * math.sin(i * 0.6))) for i in range(11)]
    pts_p50 = [(x, y + 18) for x, y in pts_p90]
    pts_p10 = [(x, y + 36) for x, y in pts_p90]
    draw.line(pts_p90, fill=muted_rgb, width=2)
    draw.line(pts_p50, fill=accent_rgb, width=3)
    draw.line(pts_p10, fill=muted_rgb, width=2)

    return img


def build_all_rasters_and_manifests() -> None:
    PUBLIC_BRAND_DIR.mkdir(parents=True, exist_ok=True)
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    APP_DIR.mkdir(parents=True, exist_ok=True)

    # Classic PNG favicons
    for sz in (16, 32, 48, 96):
        png = render_mark_png(sz, bg_hex=BG_DARK)
        png.save(PUBLIC_BRAND_DIR / f"favicon-{sz}x{sz}.png", format="PNG")

    # Multi-resolution favicon.ico (16, 32, 48)
    ico_base = render_mark_png(48, bg_hex=BG_DARK)
    ico_16 = render_mark_png(16, bg_hex=BG_DARK)
    ico_32 = render_mark_png(32, bg_hex=BG_DARK)
    for target in (PUBLIC_BRAND_DIR / "favicon.ico", APP_DIR / "favicon.ico"):
        ico_base.save(target, format="ICO", append_images=[ico_32, ico_16], sizes=[(48, 48), (32, 32), (16, 16)])

    # Apple touch icon (180x180 opaque RGB, no transparency)
    apple_icon = render_mark_png(180, bg_hex=BG_DARK).convert("RGB")
    apple_icon.save(PUBLIC_BRAND_DIR / "apple-touch-icon.png", format="PNG")
    apple_icon.save(APP_DIR / "apple-icon.png", format="PNG")

    # Web app manifest icons (192, 512, maskable 512 inside 80% safe zone)
    render_mark_png(192, bg_hex=BG_DARK).save(PUBLIC_BRAND_DIR / "icon-192.png", format="PNG")
    render_mark_png(512, bg_hex=BG_DARK).save(PUBLIC_BRAND_DIR / "icon-512.png", format="PNG")
    render_mark_png(512, bg_hex=BG_DARK, safe_zone_ratio=0.80).convert("RGB").save(
        PUBLIC_BRAND_DIR / "icon-maskable-512.png", format="PNG"
    )

    # Windows tile
    render_mark_png(150, bg_hex=BG_DARK).save(PUBLIC_BRAND_DIR / "mstile-150x150.png", format="PNG")

    # browserconfig.xml
    browserconfig = f"""<?xml version="1.0" encoding="utf-8"?>
<browserconfig>
  <msapplication>
    <tile>
      <square150x150logo src="/brand/mstile-150x150.png"/>
      <TileColor>{BG_DARK}</TileColor>
    </tile>
  </msapplication>
</browserconfig>
"""
    (PUBLIC_BRAND_DIR / "browserconfig.xml").write_text(browserconfig, encoding="utf-8")
    (PUBLIC_DIR / "browserconfig.xml").write_text(browserconfig, encoding="utf-8")

    # site.webmanifest
    manifest = {
        "name": "Shrinkflation Detective",
        "short_name": "Shrinkflation",
        "description": "Real-Time Retail Price Integrity and Unit-Economics Engine.",
        "start_url": "/",
        "display": "standalone",
        "background_color": BG_DARK,
        "theme_color": BG_DARK,
        "icons": [
            {"src": "/brand/icon-192.png", "sizes": "192x192", "type": "image/png"},
            {"src": "/brand/icon-512.png", "sizes": "512x512", "type": "image/png"},
            {
                "src": "/brand/icon-maskable-512.png",
                "sizes": "512x512",
                "type": "image/png",
                "purpose": "maskable",
            },
        ],
    }
    manifest_text = json.dumps(manifest, indent=2) + "\n"
    (PUBLIC_BRAND_DIR / "site.webmanifest").write_text(manifest_text, encoding="utf-8")
    (PUBLIC_DIR / "site.webmanifest").write_text(manifest_text, encoding="utf-8")

    # OG image (1200x630)
    og = render_og_image()
    og.save(PUBLIC_BRAND_DIR / "og-image.png", format="PNG")
    og.save(APP_DIR / "opengraph-image.png", format="PNG")


def main() -> None:
    write_concepts()
    write_brand_svgs()
    build_all_rasters_and_manifests()
    print("Brand SVGs, favicons, manifests, and OG image generated successfully.")


if __name__ == "__main__":
    main()
