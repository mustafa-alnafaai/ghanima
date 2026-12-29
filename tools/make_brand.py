"""Generate Ghanima's logo system: wordmarks, lockups and the GitHub banner.

Requires `arabic-reshaper` and `python-bidi` (see tools/requirements-brand.txt)
so Arabic text is shaped correctly with Pillow, plus the Windows fonts Dubai,
Segoe UI and Segoe UI Black. The generated files live in `docs/brand/`.
"""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

import base64
import io
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

try:
    import arabic_reshaper
    from bidi.algorithm import get_display
except ImportError as exc:  # pragma: no cover - developer tool only
    raise SystemExit(
        "Install the brand tool dependencies first: pip install -r tools/requirements-brand.txt"
    ) from exc

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "docs" / "brand"
ASSETS = ROOT / "assets"
FONTS = Path(r"C:\Windows\Fonts")
AR_BOLD = FONTS / "DUBAI-BOLD.TTF"
AR_MEDIUM = FONTS / "DUBAI-MEDIUM.TTF"
EN_BLACK = FONTS / "seguibl.ttf"
EN_BOLD = FONTS / "segoeuib.ttf"
EN_REGULAR = FONTS / "segoeui.ttf"
# The Dubai font in this Windows install lacks some Arabic presentation forms
# (Pillow without libraqm maps to presentation forms), so running text uses
# Segoe UI Bold, which renders them all. Dubai stays on the short wordmark.
AR_TAG = EN_BOLD

GOLD_TOP = "#ffe9ae"
GOLD_BOTTOM = "#ffb347"
DARK_GOLD_TOP = "#bb7a12"
DARK_GOLD_BOTTOM = "#86560a"
ICE_TOP = "#f7fbff"
ICE_BOTTOM = "#c7d9f0"
NAVY_TEXT_TOP = "#1d2c47"
NAVY_TEXT_BOTTOM = "#0c1628"
SLATE = "#8ea3bd"
DARK_SLATE = "#4a5a72"


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def gradient(width: int, height: int, top: str, bottom: str) -> Image.Image:
    y, x = np.mgrid[0:height, 0:width].astype(np.float32)
    t = (y / max(1, height - 1))
    a = np.array(hex_rgb(top), dtype=np.float32)
    b = np.array(hex_rgb(bottom), dtype=np.float32)
    arr = a[None, None, :] * (1 - t[..., None]) + b[None, None, :] * t[..., None]
    return Image.fromarray(np.uint8(np.clip(arr, 0, 255)), "RGB").convert("RGBA")


def shape_ar(text: str) -> str:
    return get_display(arabic_reshaper.reshape(text))


def load_font(path: Path, size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(path), size)


def render_text(
    text: str,
    font: ImageFont.FreeTypeFont,
    top: str,
    bottom: str,
    *,
    tracking: int = 0,
    pad: int = 22,
) -> Image.Image:
    """Render text into a transparent gradient-filled RGBA image."""
    if tracking:
        widths = [font.getlength(ch) for ch in text]
        ascent, descent = font.getmetrics()
        width = int(sum(widths) + tracking * max(0, len(text) - 1)) + pad * 2
        height = ascent + descent + pad * 2
        mask = Image.new("L", (max(1, width), max(1, height)), 0)
        draw = ImageDraw.Draw(mask)
        x = pad
        for ch, advance in zip(text, widths):
            draw.text((x, pad), ch, font=font, fill=255)
            x += advance + tracking
    else:
        bbox = font.getbbox(text)
        width = int(bbox[2] - bbox[0]) + pad * 2
        height = int(bbox[3] - bbox[1]) + pad * 2
        mask = Image.new("L", (max(1, width), max(1, height)), 0)
        ImageDraw.Draw(mask).text((pad - bbox[0], pad - bbox[1]), text, font=font, fill=255)
    fill = gradient(mask.width, mask.height, top, bottom)
    fill.putalpha(mask)
    return fill


def with_shadow(image: Image.Image, *, blur: int = 18, offset: tuple[int, int] = (0, 10), opacity: float = 0.45) -> Image.Image:
    canvas = Image.new("RGBA", (image.width + blur * 4 + abs(offset[0]), image.height + blur * 4 + abs(offset[1])), (0, 0, 0, 0))
    alpha = image.getchannel("A").point(lambda value: int(value * opacity))
    shadow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    shadow.putalpha(alpha)
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    canvas.paste(shadow, (blur * 2 + offset[0], blur * 2 + offset[1]), shadow)
    canvas.paste(image, (blur * 2, blur * 2), image)
    return canvas


def paste_right(canvas: Image.Image, image: Image.Image, right: int, center_y: int) -> None:
    canvas.paste(image, (int(right - image.width), int(center_y - image.height / 2)), image)


def paste_center(canvas: Image.Image, image: Image.Image, center_x: int, center_y: int) -> None:
    canvas.paste(image, (int(center_x - image.width / 2), int(center_y - image.height / 2)), image)


def radial_glow(canvas: Image.Image, cx: float, cy: float, radius: float, color: str, strength: float) -> Image.Image:
    arr = np.asarray(canvas.convert("RGB"), dtype=np.float32).copy()
    y, x = np.mgrid[0 : canvas.height, 0 : canvas.width].astype(np.float32)
    falloff = np.exp(-(((x - cx) ** 2 + (y - cy) ** 2) / (2 * radius**2)))
    tint = np.array(hex_rgb(color), dtype=np.float32)
    alpha = np.clip(falloff * strength, 0, 1)[..., None]
    arr = arr * (1 - alpha) + tint[None, None, :] * alpha
    return Image.fromarray(np.uint8(np.clip(arr, 0, 255)), "RGB").convert("RGBA")


def icon_master() -> Image.Image:
    path = ASSETS / "icon-1024.png"
    if not path.exists():
        raise SystemExit("Run tools/make_icon.py first (missing assets/icon-1024.png)")
    return Image.open(path).convert("RGBA")


def wordmarks(master: Image.Image) -> None:
    ar_gold = render_text(shape_ar("غنيمة"), load_font(AR_BOLD, 430), GOLD_TOP, GOLD_BOTTOM)
    ar_gold.save(BRAND / "wordmark-ar.png")
    ar_navy = render_text(shape_ar("غنيمة"), load_font(AR_BOLD, 430), DARK_GOLD_TOP, DARK_GOLD_BOTTOM)
    ar_navy.save(BRAND / "wordmark-ar-light.png")
    en_ice = render_text("GHANIMA", load_font(EN_BLACK, 210), ICE_TOP, ICE_BOTTOM, tracking=34)
    en_ice.save(BRAND / "wordmark-en.png")
    en_navy = render_text("GHANIMA", load_font(EN_BLACK, 210), NAVY_TEXT_TOP, NAVY_TEXT_BOTTOM, tracking=34)
    en_navy.save(BRAND / "wordmark-en-light.png")
    master.resize((512, 512), Image.Resampling.LANCZOS).save(BRAND / "logo-mark.png")


def horizontal_lockup(master: Image.Image, *, light: bool, filename: str) -> None:
    width, height = 1900, 600
    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    mark = master.resize((360, 360), Image.Resampling.LANCZOS)
    mark_x, mark_y = width - 360 - 80, (height - 360) // 2
    canvas.paste(mark, (mark_x, mark_y), mark)
    right = mark_x - 70
    if light:
        ar = render_text(shape_ar("غنيمة"), load_font(AR_BOLD, 250), DARK_GOLD_TOP, DARK_GOLD_BOTTOM)
        en = render_text("GHANIMA", load_font(EN_BLACK, 62), NAVY_TEXT_TOP, NAVY_TEXT_BOTTOM, tracking=26)
        tag = render_text(shape_ar("استلام تلقائي للألعاب المجانية"), load_font(AR_TAG, 42), DARK_SLATE, DARK_SLATE)
    else:
        ar = render_text(shape_ar("غنيمة"), load_font(AR_BOLD, 250), GOLD_TOP, GOLD_BOTTOM)
        en = render_text("GHANIMA", load_font(EN_BLACK, 62), ICE_TOP, ICE_BOTTOM, tracking=26)
        tag = render_text(shape_ar("استلام تلقائي للألعاب المجانية"), load_font(AR_TAG, 42), SLATE, SLATE)
    paste_right(canvas, ar, right, 245)
    paste_right(canvas, en, right, 415)
    paste_right(canvas, tag, right, 505)
    bbox = canvas.getbbox()
    if bbox:
        padding = 30
        cropped = Image.new("RGBA", (bbox[2] - bbox[0] + padding * 2, bbox[3] - bbox[1] + padding * 2), (0, 0, 0, 0))
        piece = canvas.crop(bbox)
        cropped.paste(piece, (padding, padding), piece)
        canvas = cropped
    canvas.save(BRAND / filename)


def horizontal_svg(master: Image.Image) -> None:
    mark = master.resize((360, 360), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    mark.save(buffer, format="PNG", optimize=True)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1120" height="600" viewBox="730 0 1120 600" role="img" aria-label="Ghanima — غنيمة">
  <title>Ghanima — غنيمة</title>
  <defs>
    <linearGradient id="gold" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{GOLD_TOP}"/><stop offset="1" stop-color="{GOLD_BOTTOM}"/>
    </linearGradient>
    <linearGradient id="ice" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="{ICE_TOP}"/><stop offset="1" stop-color="{ICE_BOTTOM}"/>
    </linearGradient>
  </defs>
  <image x="1460" y="120" width="360" height="360" xlink:href="data:image/png;base64,{encoded}"/>
  <text x="1390" y="335" text-anchor="end" direction="rtl" font-family="Dubai, 'Segoe UI', Tahoma, sans-serif" font-weight="700" font-size="250" fill="url(#gold)">غنيمة</text>
  <text x="1390" y="450" text-anchor="end" font-family="'Segoe UI Black', 'Segoe UI', Arial, sans-serif" font-weight="900" font-size="62" letter-spacing="26" fill="url(#ice)">GHANIMA</text>
  <text x="1390" y="520" text-anchor="end" direction="rtl" font-family="'Segoe UI', Tahoma, sans-serif" font-weight="600" font-size="42" fill="{SLATE}">استلام تلقائي للألعاب المجانية</text>
</svg>
'''
    (BRAND / "logo-horizontal.svg").write_text(svg, encoding="utf-8")


def banner(master: Image.Image) -> None:
    width, height = 1280, 640
    background = gradient(width, height, "#171339", "#070d1f")
    background = radial_glow(background, 1010, 90, 280, "#35e0ad", 0.26)
    background = radial_glow(background, 210, 580, 300, "#ffb347", 0.24)
    decor = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    dd = ImageDraw.Draw(decor)
    dd.ellipse((390, -140, 890, 360), outline=(112, 234, 205, 30), width=4)
    dd.ellipse((150, 360, 1130, 1340), outline=(255, 209, 106, 26), width=4)
    background = Image.alpha_composite(background, decor)
    canvas = background

    mark = master.resize((186, 186), Image.Resampling.LANCZOS)
    paste_center(canvas, mark, width // 2, 102)

    ar = render_text(shape_ar("غنيمة"), load_font(AR_BOLD, 150), GOLD_TOP, GOLD_BOTTOM)
    paste_center(canvas, ar, width // 2, 278)
    en = render_text("GHANIMA", load_font(EN_BLACK, 46), ICE_TOP, ICE_BOTTOM, tracking=28)
    paste_center(canvas, en, width // 2, 382)
    tag = render_text(shape_ar("استلام تلقائي للألعاب المجانية"), load_font(AR_TAG, 31), "#a9bdd4", "#8ea3bd")
    paste_center(canvas, tag, width // 2, 446)

    stores = [
        ("Epic Games", "#b7a6ff"),
        ("Steam", "#70c5ff"),
        ("GOG", "#c084fc"),
        ("IndieGala", "#ff8a65"),
    ]
    chip_font = load_font(EN_BOLD, 22)
    chips_overlay = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    chip_draw = ImageDraw.Draw(chips_overlay)
    draw = ImageDraw.Draw(canvas)
    widths = []
    for name, _ in stores:
        widths.append(int(draw.textlength(name, font=chip_font)) + 54)
    gap = 14
    total = sum(widths) + gap * (len(stores) - 1)
    x = (width - total) // 2
    y = 506
    for chip_width in widths:
        chip_draw.rounded_rectangle((x, y, x + chip_width, y + 44), radius=22, fill=(255, 255, 255, 20), outline=(255, 255, 255, 48), width=1)
        x += chip_width + gap
    canvas = Image.alpha_composite(canvas, chips_overlay)
    draw = ImageDraw.Draw(canvas)
    x = (width - total) // 2
    for (name, color), chip_width in zip(stores, widths):
        draw.ellipse((x + 16, y + 18, x + 24, y + 26), fill=hex_rgb(color) + (255,))
        draw.text((x + 34, y + 21), name, font=chip_font, fill=(240, 247, 255, 255), anchor="lm")
        x += chip_width + gap

    footer = load_font(EN_REGULAR, 21)
    draw.text((width // 2, 608), "© 2026 Mustafa Saad Mutashar Al-Nafaai  ·  Iraq  ·  GPL-3.0", font=footer, fill=(134, 154, 180, 255), anchor="mm")
    canvas.convert("RGB").save(BRAND / "banner-github.png")


def main() -> None:
    BRAND.mkdir(parents=True, exist_ok=True)
    for path in (AR_BOLD, AR_MEDIUM, EN_BLACK, EN_BOLD, EN_REGULAR):
        if not path.exists():
            raise SystemExit(f"Missing font: {path}")
    master = icon_master()
    master.save(BRAND / "logo-mark-1024.png")
    wordmarks(master)
    horizontal_lockup(master, light=False, filename="logo-horizontal.png")
    horizontal_lockup(master, light=True, filename="logo-horizontal-light.png")
    horizontal_svg(master)
    banner(master)
    print("Wrote Ghanima brand assets to", BRAND)


if __name__ == "__main__":
    main()
