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

The layout mirrors the landing page: the name and the headline on white, and a
block of colour with a line drawing for each page. Link unfurlers want
1200x630; LinkedIn, Slack, iMessage and X all read this size.
"""

from __future__ import annotations

import math
import tempfile
from pathlib import Path

from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
FRONTEND = ROOT / "frontend"
OUTPUT = FRONTEND / "share-card.png"
PORTRAIT = FRONTEND / "portrait.webp"
FONT_SERIF_WOFF2 = FRONTEND / "fonts" / "instrument-serif-400-latin.woff2"
FONT_SANS_WOFF2 = FRONTEND / "fonts" / "inter-100-900-latin.woff2"

WIDTH, HEIGHT = 1200, 630
PAD = 52
SCALE = 3  # everything is drawn larger, then scaled down

# styles.css tokens: --ink, --muted, --bg, --blue, --gold, --green and --brick.
INK = (11, 19, 40)
MUTED = (74, 81, 97)
WHITE = (255, 255, 255)
BLUE = (143, 203, 255)
GOLD = (255, 191, 46)
GREEN = (20, 80, 60)
BRICK = (161, 58, 38)

# Copy. Matches the landing page in index.html.
NAME = "Dakota Radigan"
ROLE = "Senior Product Manager, Applied AI Strategy"
HEADLINE = ("Ask me", "anything")
FOOTER = "dakotaradigan.io"

# The blocks: left, top, right, bottom, colour. Same order as on the landing page.
BLOCKS = {
    "work": (652, 52, 932, 218, GREEN),
    "fit": (942, 52, 1148, 218, BRICK),
    "career": (652, 228, 858, 394, BLUE),
    "agents": (868, 228, 1148, 394, GOLD),
    "projects": (652, 404, 932, 578, BRICK),
    "contact": (942, 404, 1148, 578, GREEN),
}


def unpack_font(woff2: Path, out_dir: Path) -> Path:
    """Write the TrueType form of a woff2 face; Pillow cannot open woff2."""
    font = TTFont(str(woff2))
    font.flavor = None
    out = out_dir / (woff2.stem + ".ttf")
    font.save(str(out))
    return out


def font_at(path: Path, size: float, weight: int | None = None) -> ImageFont.FreeTypeFont:
    font = ImageFont.truetype(str(path), round(size * SCALE))
    if weight:
        # Inter has an optical size axis as well, which stays at its default.
        font.set_variation_by_axes(
            [weight if axis["name"] in (b"Weight", "Weight") else axis["default"] for axis in font.get_variation_axes()]
        )
    return font


def mix(a: tuple[int, ...], b: tuple[int, ...], t: float) -> tuple[int, ...]:
    return tuple(round(p + (q - p) * t) for p, q in zip(a, b))


class Pen:
    """Draws in card pixels on the larger canvas."""

    def __init__(self, card: Image.Image) -> None:
        self.card = card
        self.draw = ImageDraw.Draw(card)

    def text(self, x: float, y: float, words: str, font: ImageFont.FreeTypeFont, fill: tuple[int, ...]) -> None:
        self.draw.text((x * SCALE, y * SCALE), words, font=font, fill=fill, anchor="ls")

    def block(self, left: float, top: float, right: float, bottom: float, fill: tuple[int, ...]) -> None:
        self.draw.rounded_rectangle([v * SCALE for v in (left, top, right, bottom)], radius=20 * SCALE, fill=fill)

    def line(self, points: list[tuple[float, float]], fill: tuple[int, ...], width: float) -> None:
        scaled = [(x * SCALE, y * SCALE) for x, y in points]
        self.draw.line(scaled, fill=fill, width=round(width * SCALE), joint="curve")

    def curve(self, a: tuple[float, float], b: tuple[float, float], fill: tuple[int, ...], width: float) -> None:
        """From a to b, level at both ends."""
        steps = [i / 60 for i in range(61)]
        self.line([(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t * t * (3 - 2 * t)) for t in steps], fill, width)

    def dot(self, x: float, y: float, r: float, fill: tuple[int, ...], ring: tuple[int, ...] | None = None) -> None:
        box = [v * SCALE for v in (x - r, y - r, x + r, y + r)]
        self.draw.ellipse(box, fill=fill, outline=ring, width=round(3 * SCALE) if ring else 0)

    def portrait(self, x: float, y: float, size: float, fill: tuple[int, ...]) -> None:
        """The portrait on a disc, x and y at its top left, cut by the disc's edge."""
        side = round(size * SCALE)
        disc = Image.new("RGBA", (side, side), (*fill, 255))
        face = Image.open(PORTRAIT).convert("RGBA").resize((round(side * 1.12),) * 2, Image.LANCZOS)
        disc.alpha_composite(face.crop((round(side * 0.06), 0, round(side * 1.06), round(side * 0.96))), (0, round(side * 0.04)))
        mask = Image.new("L", (side, side), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, side - 1, side - 1), fill=255)
        self.card.paste(disc, (round(x * SCALE), round(y * SCALE)), mask)


def draw_blocks(pen: Pen) -> None:
    for left, top, right, bottom, colour in BLOCKS.values():
        pen.block(left, top, right, bottom, colour)

    # AI at work: one step after the other.
    left, top, right, bottom, _ = BLOCKS["work"]
    heights = (0.56, 0.7, 0.42, 0.28, 0.5, 0.68)
    steps = [(left + 40 + i * (right - left - 80) / 5, top + h * (bottom - top)) for i, h in enumerate(heights)]
    for a, b in zip(steps, steps[1:]):
        pen.curve(a, b, WHITE, 2.5)
    for x, y in steps[1:]:
        pen.dot(x, y, 6, WHITE)
    pen.dot(*steps[0], 12, GOLD, WHITE)

    # My fit: what a role asks for, tied to the work that answers it.
    left, top, right, bottom, colour = BLOCKS["fit"]
    asks = [(left + 36, top + h * (bottom - top)) for h in (0.26, 0.5, 0.74)]
    work = [(right - 36, top + h * (bottom - top)) for h in (0.2, 0.4, 0.6, 0.8)]
    for a, b in ((1, 1), (1, 3), (2, 2), (2, 3)):
        pen.curve(asks[a], work[b], mix(colour, WHITE, 0.5), 2)
    for b in (0, 1):
        pen.curve(asks[0], work[b], GOLD, 3)
    for spot in asks[1:] + work[2:]:
        pen.dot(*spot, 5, WHITE)
    for spot in (asks[0], *work[:2]):
        pen.dot(*spot, 8, GOLD, WHITE)

    # My career: a ruler of years, with the mark at today.
    left, top, right, bottom, _ = BLOCKS["career"]
    foot, today = bottom - 34, right - 40
    for i in range(16):
        x = left + 36 + i * (today - left - 36) / 15
        rise = 24 + 34 * math.exp(-(((x - today) / 18) ** 2))
        pen.line([(x, foot), (x, foot - rise)], INK, 2.2)
    pen.line([(today, foot), (today, top + 44)], INK, 4)
    pen.dot(today, top + 44, 12, GOLD, INK)

    # Connect your AI: a cord.
    left, top, right, bottom, _ = BLOCKS["agents"]
    ends = (left + 44, top + 50), (right - 44, bottom - 50)
    pen.curve(*ends, INK, 4)
    for end in ends:
        pen.dot(*end, 11, GOLD, INK)

    # Side projects: a cube of lines.
    left, top, right, bottom, colour = BLOCKS["projects"]
    cx, cy, yaw, pitch = (left + right) / 2, (top + bottom) / 2, 0.62, 0.5
    corners = []
    for x, y, z in ((x, y, z) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)):
        across, away = x * math.cos(yaw) - z * math.sin(yaw), x * math.sin(yaw) + z * math.cos(yaw)
        corners.append((cx + 40 * across, cy + 40 * (y * math.cos(pitch) - away * math.sin(pitch)), y * math.sin(pitch) + away * math.cos(pitch)))
    furthest = max(range(8), key=lambda i: corners[i][2])
    edges = [(i, i | bit) for i in range(8) for bit in (1, 2, 4) if not i & bit]
    for a, b in sorted(edges, key=lambda edge: furthest not in edge):
        pen.line([corners[a][:2], corners[b][:2]], mix(colour, WHITE, 0.5) if furthest in (a, b) else WHITE, 2.5)

    # Contact.
    left, top, right, bottom, _ = BLOCKS["contact"]
    cx, cy = (left + right) / 2, (top + bottom) / 2
    pen.portrait(cx - 46, cy - 46, 92, GOLD)
    ring = [(cx + 60 * math.cos(a), cy + 60 * math.sin(a)) for a in (math.radians(d) for d in range(-55, 206, 3))]
    pen.line(ring, WHITE, 2.5)
    pen.dot(*ring[-1], 5, GOLD)


def build_card(serif_ttf: Path, sans_ttf: Path) -> Image.Image:
    card = Image.new("RGB", (WIDTH * SCALE, HEIGHT * SCALE), WHITE)
    pen = Pen(card)
    pen.portrait(PAD, PAD, 76, BLUE)
    pen.text(PAD + 94, PAD + 33, NAME, font_at(sans_ttf, 27, 600), INK)
    pen.text(PAD + 94, PAD + 62, ROLE, font_at(sans_ttf, 19, 400), MUTED)
    headline = font_at(serif_ttf, 184)
    pen.text(PAD - 6, 320, HEADLINE[0], headline, INK)
    pen.text(PAD - 6, 480, HEADLINE[1], headline, INK)
    pen.text(PAD, HEIGHT - PAD, FOOTER, font_at(sans_ttf, 24, 600), INK)
    draw_blocks(pen)
    return card.resize((WIDTH, HEIGHT), Image.LANCZOS)


def main() -> None:
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        card = build_card(unpack_font(FONT_SERIF_WOFF2, tmp_dir), unpack_font(FONT_SANS_WOFF2, tmp_dir))
    card.save(OUTPUT, format="PNG", optimize=True)
    print(f"wrote {OUTPUT.relative_to(ROOT)} ({OUTPUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main()
