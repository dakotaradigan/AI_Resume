#!/usr/bin/env python3
"""Render frontend/share-card.png, the image behind the Open Graph and
Twitter tags in index.html and how-it-works.html.

Run from the repository root after changing the copy constants below:

    pip install pillow fonttools brotli
    python scripts/build_share_card.py

Pillow renders the card. fontTools and brotli unpack the site's own woff2
faces (frontend/fonts) into TrueType files Pillow can read, in a temporary
directory. None of the three is a runtime dependency of the app; the PNG is
committed and served as a static file.

The layout mirrors the hero: the ski-slope painting under a cream wash
from the left (so the type sits on calm paint and the skiers show on the
right), the name in spaced Jost capitals, the six palette dots, navy type,
80px side and 72px top/bottom padding. Link unfurlers want 1200x630;
LinkedIn, Slack, iMessage and X all read this size.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
OUTPUT = FRONTEND / "share-card.png"
SLOPE_PAINTING = FRONTEND / "ski-slope.webp"
FONT_DISPLAY_WOFF2 = FRONTEND / "fonts" / "jost-100-900-latin.woff2"
FONT_BODY_WOFF2 = FRONTEND / "fonts" / "inter-100-900-latin.woff2"

WIDTH, HEIGHT = 1200, 630
PAD_X, PAD_Y = 80, 72

# styles.css tokens: --ink, --bg and the six --pc-* palette dots.
INK = (27, 43, 69)
CREAM = (246, 241, 233)
PALETTE = (
    (47, 69, 131), (19, 119, 195), (109, 182, 220),
    (42, 207, 213), (57, 93, 54), (211, 195, 169),
)
# Cream wash over the painting, by horizontal position: solid behind the
# type, clear by two thirds across so the skiers on the right show.
WASH_STOPS = ((0.0, 0.97), (0.46, 0.95), (0.7, 0.0), (1.0, 0.0))

# Copy. Matches the hero in index.html.
KICKER = "A resume you can talk to"
NAME_LINES = ("Dakota", "Radigan")
ROLE = "Applied AI Strategy  ·  Morgan Stanley"
# Two set lines, like the hero (a greedy wrap ignores letter spacing).
TAGLINE_LINES = ("Turning emerging AI capabilities", "into solutions and systems")
FOOTER = "dakotaradigan.io"

def unpack_font(woff2: Path, out_dir: Path) -> Path:
    """Write the TrueType form of a woff2 face; Pillow cannot open woff2."""
    font = TTFont(str(woff2))
    font.flavor = None
    out = out_dir / (woff2.stem + ".ttf")
    font.save(str(out))
    return out


def font_at(path: Path, size: int, weight: int) -> ImageFont.FreeTypeFont:
    """A variable font at ``size`` with its weight axis set. Inter also has an
    optical-size axis, which follows the point size."""
    font = ImageFont.truetype(str(path), size)
    values = []
    for axis in font.get_variation_axes():
        name = axis["name"]
        name = name.decode("latin-1") if isinstance(name, bytes) else str(name)
        wanted = weight if name.lower() == "weight" else size
        values.append(max(axis["minimum"], min(axis["maximum"], wanted)))
    if values:
        font.set_variation_by_axes(values)
    return font


def draw_tracked(
    draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str,
    font: ImageFont.FreeTypeFont, fill: tuple[int, ...], tracking: float,
) -> None:
    """Draw ``text`` glyph by glyph with ``tracking`` pixels added between
    glyphs (negative tightens, like CSS letter-spacing)."""
    x, y = xy
    for char in text:
        draw.text((x, y), char, font=font, fill=fill)
        x += draw.textlength(char, font=font) + tracking


def cover(photo: Image.Image, size: tuple[int, int]) -> Image.Image:
    """Scale to fill ``size`` and crop the centre, like background-size: cover."""
    width, height = size
    scale = max(width / photo.width, height / photo.height)
    scaled = photo.resize(
        (round(photo.width * scale), round(photo.height * scale)), Image.LANCZOS
    )
    left = (scaled.width - width) // 2
    top = (scaled.height - height) // 2
    return scaled.crop((left, top, left + width, top + height))


def wash(size: tuple[int, int]) -> Image.Image:
    """A left-to-right cream gradient as an RGBA layer (see WASH_STOPS)."""
    width, height = size
    alphas = bytearray()
    for x in range(width):
        position = x / (width - 1)
        for (p0, a0), (p1, a1) in zip(WASH_STOPS, WASH_STOPS[1:]):
            if position <= p1:
                t = (position - p0) / (p1 - p0)
                alpha = a0 + (a1 - a0) * t
                break
        alphas.append(round(alpha * 255))
    mask = Image.frombytes("L", (width, 1), bytes(alphas)).resize((width, height))
    layer = Image.new("RGBA", size, CREAM + (255,))
    layer.putalpha(mask)
    return layer


def star(size: int, fill: tuple[int, int, int]) -> Image.Image:
    """The favicon's four-point star, from the same cubic curves as its SVG
    path, drawn at 4x and downsampled for smooth edges."""
    scale = 4 * size / 32
    # (start, control 1, control 2, end) per curve, in the SVG's 32px box.
    curves = (
        ((16, 6), (16.8, 12), (20, 15.2), (26, 16)),
        ((26, 16), (20, 16.8), (16.8, 20), (16, 26)),
        ((16, 26), (15.2, 20), (12, 16.8), (6, 16)),
        ((6, 16), (12, 15.2), (15.2, 12), (16, 6)),
    )
    points = []
    for p0, p1, p2, p3 in curves:
        for step in range(24):
            t = step / 24
            u = 1 - t
            x = u**3 * p0[0] + 3 * u**2 * t * p1[0] + 3 * u * t**2 * p2[0] + t**3 * p3[0]
            y = u**3 * p0[1] + 3 * u**2 * t * p1[1] + 3 * u * t**2 * p2[1] + t**3 * p3[1]
            points.append((x * scale, y * scale))
    big = Image.new("RGBA", (4 * size, 4 * size), (0, 0, 0, 0))
    ImageDraw.Draw(big).polygon(points, fill=fill + (255,))
    return big.resize((size, size), Image.LANCZOS)


def build_card(display_ttf: Path, body_ttf: Path) -> Image.Image:
    card = cover(Image.open(SLOPE_PAINTING).convert("RGB"), (WIDTH, HEIGHT)).convert("RGBA")
    card = Image.alpha_composite(card, wash((WIDTH, HEIGHT)))
    draw = ImageDraw.Draw(card)

    # Kicker: the hero's small spaced capitals.
    kicker_size = 19
    kicker_font = font_at(display_ttf, kicker_size, 600)
    y = PAD_Y
    draw_tracked(draw, (PAD_X, y), KICKER.upper(), kicker_font, INK + (255,), 0.26 * kicker_size)
    y += kicker_size + 34

    # Name: Jost 700 in spaced capitals, two lines like the hero.
    name_size = 86
    name_font = font_at(display_ttf, name_size, 700)
    for line in NAME_LINES:
        draw_tracked(draw, (PAD_X - 4, y), line.upper(), name_font, INK + (255,), 0.3 * name_size)
        y += round(name_size * 1.08)
    y += 26

    # The palette key: six dots, the painting's colours.
    dot, gap = 22, 10
    for i, colour in enumerate(PALETTE):
        x = PAD_X + i * (dot + gap)
        draw.ellipse((x, y, x + dot, y + dot), fill=colour + (255,))
    y += dot + 24

    # Role, then the tagline, in smaller spaced capitals.
    role_size = 22
    role_font = font_at(display_ttf, role_size, 600)
    draw_tracked(draw, (PAD_X, y), ROLE.upper(), role_font, INK + (255,), 0.24 * role_size)
    y += role_size + 30

    tagline_size = 16
    tagline_font = font_at(display_ttf, tagline_size, 600)
    tracking = 0.2 * tagline_size
    for line in TAGLINE_LINES:
        draw_tracked(draw, (PAD_X, y), line.upper(), tagline_font, INK + (225,), tracking)
        y += 28

    # Footer: the star mark and the address, on the bottom padding line.
    footer_font = font_at(body_ttf, 20, 500)
    mark = star(22, INK)
    footer_y = HEIGHT - PAD_Y - 22
    card.alpha_composite(mark, (PAD_X, footer_y))
    draw.text((PAD_X + 22 + 12, footer_y - 1), FOOTER, font=footer_font, fill=INK + (215,))
    return card.convert("RGB")

def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        display_ttf = unpack_font(FONT_DISPLAY_WOFF2, tmp_dir)
        body_ttf = unpack_font(FONT_BODY_WOFF2, tmp_dir)
        card = build_card(display_ttf, body_ttf)
    card.save(OUTPUT, format="PNG", optimize=True)
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({OUTPUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
