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

The layout mirrors the landing page: a sheet of engraved lines that rises
under the headline, the portrait and name at the top left, and the address at
the bottom. Link unfurlers want 1200x630; LinkedIn, Slack, iMessage and X all
read this size.
"""

from __future__ import annotations

import math
import tempfile
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
OUTPUT = FRONTEND / "share-card.png"
PORTRAIT_POSES = FRONTEND / "portrait-poses.webp"
FONT_SERIF_WOFF2 = FRONTEND / "fonts" / "instrument-serif-400-latin.woff2"
FONT_SANS_WOFF2 = FRONTEND / "fonts" / "archivo-100-900-latin.woff2"

WIDTH, HEIGHT = 1200, 630
PAD_X, PAD_Y = 64, 56
SCALE = 3  # lines and the portrait's circle are drawn larger, then scaled down

# styles.css tokens: --ink, --muted, --accent and --bg.
INK = (23, 35, 63)
MUTED = (91, 100, 120)
COBALT = (12, 58, 158)
PAPER = (242, 240, 235)

# Copy. Matches the landing page in index.html.
NAME = "Dakota Radigan"
ROLE = "Senior Product Manager, Applied AI Strategy"
HEADLINE = "Ask me anything"
TAGLINE = "A resume you can talk to"
FOOTER = "dakotaradigan.io"

LINE_GAP = 10
# The hills under the sheet: centre x, centre y, width, depth, height, in pixels.
HILLS = (
    (735, 330, 175, 95, 62),
    (120, 560, 190, 120, 40),
    (1090, 120, 170, 110, 34),
    (380, 90, 230, 80, 18),
)


def unpack_font(woff2: Path, out_dir: Path) -> Path:
    """Write the TrueType form of a woff2 face; Pillow cannot open woff2."""
    font = TTFont(str(woff2))
    font.flavor = None
    out = out_dir / (woff2.stem + ".ttf")
    font.save(str(out))
    return out


def sans_at(path: Path, size: int, weight: int, width: int = 92) -> ImageFont.FreeTypeFont:
    """Archivo at ``size``, with its weight and width axes set as the site sets them."""
    font = ImageFont.truetype(str(path), size)
    wanted = {"weight": weight, "width": width}
    values = []
    for axis in font.get_variation_axes():
        name = axis["name"]
        name = name.decode("latin-1") if isinstance(name, bytes) else str(name)
        value = wanted.get(name.lower(), axis["default"])
        values.append(max(axis["minimum"], min(axis["maximum"], value)))
    font.set_variation_by_axes(values)
    return font


def lift(x: float, y: float) -> float:
    """How far the sheet rises at a point: slow waves, plus the hills."""
    waves = 9 * math.sin(x / 170 + y / 120) + 6 * math.sin(x / 95 - y / 75)
    hills = sum(
        height * math.exp(-(((x - cx) / wide) ** 2) - ((y - cy) / deep) ** 2)
        for cx, cy, wide, deep, height in HILLS
    )
    return waves + hills


def mix(a: tuple[int, ...], b: tuple[int, ...], t: float) -> tuple[int, ...]:
    return tuple(round(p + (q - p) * t) for p, q in zip(a, b))


def engraved_sheet() -> Image.Image:
    """Thin lines across the card, bent by ``lift``; they turn cobalt as they rise."""
    big = Image.new("RGB", (WIDTH * SCALE, HEIGHT * SCALE), PAPER)
    draw = ImageDraw.Draw(big)
    step = 6
    quiet = mix(PAPER, INK, 0.3)
    for row in range(-2, HEIGHT // LINE_GAP + 10):
        base = row * LINE_GAP
        points = [(x, base - lift(x, base)) for x in range(-step, WIDTH + 2 * step, step)]
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            rise = max(0.0, min(1.0, (base - y0 - 14) / 44))
            colour = mix(quiet, mix(PAPER, COBALT, 0.72), rise)
            draw.line(
                (x0 * SCALE, y0 * SCALE, x1 * SCALE, y1 * SCALE),
                fill=colour, width=round((1.0 + 0.5 * rise) * SCALE),
            )
    return big.resize((WIDTH, HEIGHT), Image.LANCZOS)


def portrait(size: int) -> Image.Image:
    """The portrait that looks straight ahead (the middle of the nine), in a white circle."""
    poses = Image.open(PORTRAIT_POSES).convert("RGBA")
    cell = poses.width // 3
    face = poses.crop((cell, cell, 2 * cell, 2 * cell)).resize((round(size * 1.12),) * 2, Image.LANCZOS)
    disc = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    disc.alpha_composite(face.crop((round(size * 0.06), 0, round(size * 1.06), round(size * 0.96))), (0, round(size * 0.04)))
    mask = Image.new("L", (size * SCALE, size * SCALE), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * SCALE - 1, size * SCALE - 1), fill=255)
    disc.putalpha(mask.resize((size, size), Image.LANCZOS))
    return disc


def clear_behind(card: Image.Image, box: tuple[float, float, float, float]) -> None:
    """Fade the lines out behind small text, so they never run into the letters."""
    soft = Image.new("L", (WIDTH // 4, HEIGHT // 4), 0)
    ImageDraw.Draw(soft).rounded_rectangle([v / 4 for v in box], radius=8, fill=235)
    soft = soft.filter(ImageFilter.GaussianBlur(5)).resize((WIDTH, HEIGHT), Image.BICUBIC)
    card.paste(PAPER, (0, 0, WIDTH, HEIGHT), soft)


def build_card(serif_ttf: Path, sans_ttf: Path) -> Image.Image:
    card = engraved_sheet()
    draw = ImageDraw.Draw(card)

    # The portrait, with the name and role beside it.
    face = 96
    text_x = PAD_X + face + 24
    name_font = sans_at(sans_ttf, 30, 500)
    role_font = sans_at(sans_ttf, 24, 450)
    clear_behind(card, (PAD_X - 10, PAD_Y - 6, text_x + role_font.getlength(ROLE) + 10, PAD_Y + face + 6))
    photo = portrait(face)
    card.paste(photo, (PAD_X, PAD_Y), photo)
    draw.text((text_x, PAD_Y + 14), NAME, font=name_font, fill=INK)
    draw.text((text_x, PAD_Y + 54), ROLE, font=role_font, fill=MUTED)

    # The headline, centred on the hill.
    headline_font = ImageFont.truetype(str(serif_ttf), 188)
    draw.text((WIDTH / 2, 392), HEADLINE, font=headline_font, fill=INK, anchor="ms")

    # The tagline on the left, the address on the right.
    foot_font = ImageFont.truetype(str(serif_ttf), 38)
    y = HEIGHT - PAD_Y
    clear_behind(card, (PAD_X - 10, y - 40, PAD_X + foot_font.getlength(TAGLINE) + 10, y + 14))
    clear_behind(card, (WIDTH - PAD_X - foot_font.getlength(FOOTER) - 10, y - 40, WIDTH - PAD_X + 10, y + 14))
    draw.text((PAD_X, y), TAGLINE, font=foot_font, fill=INK, anchor="ls")
    draw.text((WIDTH - PAD_X, y), FOOTER, font=foot_font, fill=INK, anchor="rs")
    return card


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        card = build_card(unpack_font(FONT_SERIF_WOFF2, tmp_dir), unpack_font(FONT_SANS_WOFF2, tmp_dir))
    card.save(OUTPUT, format="PNG", optimize=True)
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({OUTPUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
