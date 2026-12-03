#!/usr/bin/env python3
"""Build Sleuth Cap assets from the approved optical drawings and Fredoka outlines."""

from __future__ import annotations

import base64
import json
import shutil
import subprocess
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from PIL import Image

BRAND = Path(__file__).resolve().parent
WEB = BRAND.parent / "apps" / "web"
PUBLIC = WEB / "public"
ASSETS = PUBLIC / "brand"
APP = WEB / "src" / "app"

NAME = "Shrinkflation Detective"
DESCRIPTION = "Explore grocery price history, package sizes and changes in unit prices."
LIGHT = ("#0B2824", "#129583", "#FFC398")
DARK = ("#E0FBF1", "#54E4BB", "#FF9E83")
MONO = ("#0B2824", "#0B2824", "#F7FCFA")
LIGHT_BG = "#F7FCFA"
DARK_BG = "#0B1515"

source = json.loads((BRAND / "sleuth-cap.json").read_text(encoding="utf-8"))
marks = source["marks"]
outlines = source["outlines"]
units_per_em = source["units_per_em"]

RASTERIZE = """
const sharp = require(process.argv[1]);
const fs = require("node:fs");
const images = JSON.parse(fs.readFileSync(0, "utf8"));
(async () => {
  const png = {};
  for (const [key, svg] of Object.entries(images)) {
    png[key] = (await sharp(Buffer.from(svg)).png().toBuffer()).toString("base64");
  }
  process.stdout.write(JSON.stringify(png));
})().catch((error) => { console.error(error); process.exitCode = 1; });
"""


def svg(width: int, height: int, contents: str, label: str = NAME) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" role="img" aria-label="{escape(label)}">\n'
        f"{contents}\n</svg>\n"
    )


def mark(size: int, palette: tuple[str, str, str]) -> str:
    shape = marks["16" if size <= 16 else "32" if size <= 32 else "full"]
    for token, color in zip(("body", "hat", "coral"), palette, strict=True):
        shape = shape.replace(f"var(--{token})", color)
    return shape


def placed_mark(size: int, palette: tuple[str, str, str], x: float, y: float) -> str:
    return f'<g transform="translate({x:g} {y:g}) scale({size / 64:g})">{mark(size, palette)}</g>'


def flat_icon(
    size: int,
    palette: tuple[str, str, str],
    background: str | None = None,
    inner_size: int | None = None,
) -> str:
    inner = inner_size or size
    offset = (size - inner) / 2
    board = f'<rect width="{size}" height="{size}" fill="{background}"/>' if background else ""
    return svg(size, size, board + placed_mark(inner, palette, offset, offset))


def word(text: str, size: int, x: float, y: int, color: str) -> str:
    scale = size / units_per_em
    paths = outlines[text]["paths"]
    return (
        f'<g fill="{color}" transform="translate({x:g} {y}) '
        f'scale({scale:.8f} {-scale:.8f})">{paths}</g>'
    )


def horizontal(palette: tuple[str, str, str]) -> str:
    return svg(168, 44, (
        placed_mark(42, palette, 2, 1)
        + word("Shrinkflation", 20, 50, 18, palette[0])
        + word("Detective", 20, 50, 38, palette[0])
    ))


def stacked(palette: tuple[str, str, str]) -> str:
    def centered(text: str, y: int) -> str:
        width = outlines[text]["advance"] * 30 / units_per_em
        return word(text, 30, (240 - width) / 2, y, palette[0])

    return svg(240, 158, (
        placed_mark(72, palette, 84, 4)
        + centered("Shrinkflation", 111)
        + centered("Detective", 142)
    ))


def pin_tab() -> str:
    # The eye is a cutout so it remains visible when Safari tints the silhouette.
    silhouette = marks["32"].split('<ellipse', 1)[0].replace(
        "var(--body)", "black"
    ).replace("var(--hat)", "black")
    return svg(64, 64, (
        '<mask id="eye"><rect width="64" height="64" fill="white"/>'
        '<ellipse cx="38" cy="35" rx="13" ry="9" fill="black"/>'
        '<ellipse cx="44" cy="35" rx="4.5" ry="5.9" fill="white"/></mask>'
        f'<g mask="url(#eye)">{silhouette}</g>'
    ))


def share_image(language: str) -> str:
    subtitle = (
        "Soi giá và khối lượng trên kệ hàng"
        if language == "vi"
        else "A closer look at grocery prices and package sizes"
    )
    return svg(1200, 630, (
        '<rect width="1200" height="630" fill="#EAF7F3"/>'
        '<rect x="38" y="38" width="1124" height="554" rx="22" fill="#F7FCFA" stroke="#A8CDC3" stroke-width="2"/>'
        + placed_mark(316, LIGHT, 86, 152)
        + word("Shrinkflation", 87, 455, 288, LIGHT[0])
        + word("Detective", 87, 455, 384, LIGHT[0])
        + f'<text x="458" y="450" font-family="Arial, sans-serif" font-size="30" fill="#345D53">{escape(subtitle)}</text>'
    ))


def write_svg_assets() -> None:
    icon_css = (
        "<style>.light{display:none}@media(prefers-color-scheme:light)"
        "{.dark{display:none}.light{display:inline}}</style>"
    )
    favicon = svg(64, 64, (
        icon_css
        + f'<g class="dark">{mark(32, DARK)}</g>'
        + f'<g class="light">{mark(32, LIGHT)}</g>'
    ))
    assets = {
        "icon.svg": favicon,
        "symbol-light.svg": flat_icon(64, LIGHT),
        "symbol-dark.svg": flat_icon(64, DARK),
        "symbol-mono.svg": flat_icon(64, MONO),
        "symbol-16.svg": flat_icon(16, LIGHT),
        "symbol-32.svg": flat_icon(32, LIGHT),
        "safari-pinned-tab.svg": pin_tab(),
        "lockup-horizontal-light.svg": horizontal(LIGHT),
        "lockup-horizontal-dark.svg": horizontal(DARK),
        "lockup-horizontal-mono.svg": horizontal(MONO),
        "lockup-stacked-light.svg": stacked(LIGHT),
        "lockup-stacked-dark.svg": stacked(DARK),
    }
    for filename, contents in assets.items():
        for dest in (BRAND, ASSETS):
            (dest / filename).write_text(contents, encoding="utf-8")
    shutil.copyfile(BRAND / "icon.svg", APP / "icon.svg")


def save_rasters() -> None:
    originals = {
        f"favicon-{size}x{size}.png": flat_icon(size, DARK, DARK_BG)
        for size in (16, 32, 48, 96)
    }
    originals.update({
        "apple-touch-icon.png": flat_icon(180, DARK, DARK_BG, 144),
        "icon-192.png": flat_icon(192, DARK, DARK_BG, 154),
        "icon-512.png": flat_icon(512, DARK, DARK_BG, 410),
        "icon-maskable-512.png": flat_icon(512, DARK, DARK_BG, 318),
        "mstile-150x150.png": flat_icon(150, LIGHT, LIGHT_BG, 114),
        "og-image.png": share_image("en"),
        "og-image-vi.png": share_image("vi"),
    })
    result = subprocess.run(
        ["node", "-e", RASTERIZE, str(WEB / "node_modules" / "sharp")],
        input=json.dumps(originals, ensure_ascii=False),
        encoding="utf-8",
        capture_output=True,
        check=True,
    )
    rasters = {
        name: base64.b64decode(data) for name, data in json.loads(result.stdout).items()
    }
    opaque = {"apple-touch-icon.png", "icon-maskable-512.png", "og-image.png", "og-image-vi.png"}
    for name, data in rasters.items():
        path = ASSETS / name
        if name in opaque:
            with Image.open(BytesIO(data)) as image:
                image.convert("RGB").save(path)
        else:
            path.write_bytes(data)
    icons = {
        size: Image.open(BytesIO(rasters[f"favicon-{size}x{size}.png"]))
        for size in (16, 32, 48)
    }
    for path in (ASSETS / "favicon.ico", APP / "favicon.ico"):
        icons[48].save(path, append_images=[icons[16], icons[32]], sizes=[
            (16, 16), (32, 32), (48, 48),
        ])
    shutil.copyfile(ASSETS / "apple-touch-icon.png", APP / "apple-icon.png")
    shutil.copyfile(ASSETS / "og-image.png", APP / "opengraph-image.png")


def write_manifests() -> None:
    for directory, assets_prefix in ((PUBLIC, "./brand/"), (ASSETS, "./")):
        manifest = {
            "name": NAME,
            "short_name": "Shrinkflation",
            "description": DESCRIPTION,
            "start_url": "." if directory == PUBLIC else "..",
            "display": "standalone",
            "background_color": LIGHT_BG,
            "theme_color": LIGHT_BG,
            "icons": [
                {"src": assets_prefix + "icon-192.png", "sizes": "192x192", "type": "image/png"},
                {"src": assets_prefix + "icon-512.png", "sizes": "512x512", "type": "image/png"},
                {
                    "src": assets_prefix + "icon-maskable-512.png",
                    "sizes": "512x512", "type": "image/png", "purpose": "maskable",
                },
            ],
        }
        (directory / "site.webmanifest").write_text(
            json.dumps(manifest, indent=2) + "\n", encoding="utf-8",
        )
        (directory / "browserconfig.xml").write_text(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<browserconfig><msapplication><tile>'
            f'<square150x150logo src="{assets_prefix}mstile-150x150.png"/>'
            f'<TileColor>{LIGHT_BG}</TileColor>'
            '</tile></msapplication></browserconfig>\n',
            encoding="utf-8",
        )


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    write_svg_assets()
    save_rasters()
    write_manifests()
    print("Sleuth Cap SVGs, favicons, manifests and share images generated.")


if __name__ == "__main__":
    main()
