"""Generate the Ghanima app icon: a golden loot chest with mint sparkles."""
# Ghanima - automatic free-game claimer.
# Copyright (C) 2026 Mustafa Saad Mutashar Al-Nafaai. SPDX-License-Identifier: GPL-3.0-only

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
WEB = ROOT / "web"
SIZE = 1024


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return tuple(int(value[i : i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def rgba(value: str, alpha: int = 255) -> tuple[int, int, int, int]:
    return hex_rgb(value) + (alpha,)


def gradient_layer(start: str, end: str) -> Image.Image:
    y, x = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32)
    t = (x * 0.35 + y * 0.65) / (SIZE - 1)
    a = np.array(hex_rgb(start), dtype=np.float32)
    b = np.array(hex_rgb(end), dtype=np.float32)
    arr = a[None, None, :] * (1 - t[..., None]) + b[None, None, :] * t[..., None]
    return Image.fromarray(np.uint8(np.clip(arr, 0, 255)), "RGB").convert("RGBA")


def add_glow(image: Image.Image, cx: float, cy: float, radius: float, color: str, strength: float) -> Image.Image:
    arr = np.asarray(image.convert("RGB"), dtype=np.float32).copy()
    y, x = np.mgrid[0:SIZE, 0:SIZE].astype(np.float32)
    falloff = np.exp(-(((x - cx) ** 2 + (y - cy) ** 2) / (2 * radius**2)))
    color_arr = np.array(hex_rgb(color), dtype=np.float32)
    alpha = np.clip(falloff * strength, 0, 1)[..., None]
    arr = arr * (1 - alpha) + color_arr[None, None, :] * alpha
    return Image.fromarray(np.uint8(np.clip(arr, 0, 255)), "RGB").convert("RGBA")


def mask_rounded(box: tuple[int, int, int, int], radius: int) -> Image.Image:
    mask = Image.new("L", (SIZE, SIZE), 0)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=radius, fill=255)
    return mask


def paste_gradient(
    canvas: Image.Image,
    mask: Image.Image,
    start: str,
    end: str,
    opacity: float = 1.0,
) -> Image.Image:
    layer = gradient_layer(start, end)
    if opacity < 1.0:
        mask = mask.point(lambda value: int(value * opacity))
    layer.putalpha(mask)
    return Image.alpha_composite(canvas, layer)


def with_shadow(layer: Image.Image, blur: int, offset: tuple[int, int], opacity: float) -> Image.Image:
    alpha = layer.getchannel("A").point(lambda value: int(value * opacity))
    shadow = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    shadow.putalpha(alpha)
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur))
    shifted = Image.new("RGBA", layer.size, (0, 0, 0, 0))
    shifted.paste(shadow, offset)
    return shifted


def sparkle(draw: ImageDraw.ImageDraw, cx: float, cy: float, radius: float, fill: tuple[int, int, int, int]) -> None:
    inner = radius * 0.27
    points = []
    for i in range(8):
        angle = i * 3.141592653589793 / 4
        r = radius if i % 2 == 0 else inner
        points.append((cx + r * np.cos(angle), cy + r * np.sin(angle)))
    draw.polygon(points, fill=fill)


def build_master() -> Image.Image:
    background = gradient_layer("#221a52", "#070d1f")
    background = add_glow(background, 742, 182, 330, "#35e0ad", 0.34)
    background = add_glow(background, 206, 840, 360, "#ffb347", 0.34)
    icon_mask = mask_rounded((44, 44, 980, 980), 264)
    master = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    master.paste(background, (0, 0), icon_mask)

    draw = ImageDraw.Draw(master)
    draw.rounded_rectangle((62, 62, 962, 962), radius=246, outline=rgba("#ffd16a", 220), width=14)
    draw.rounded_rectangle((84, 84, 940, 940), radius=226, outline=(255, 255, 255, 22), width=4)

    # Decorative orbit rings behind the chest.
    decor = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    dd = ImageDraw.Draw(decor)
    dd.ellipse((136, 136, 888, 888), outline=(112, 234, 205, 28), width=9)
    dd.arc((104, 104, 920, 920), start=202, end=310, fill=(255, 209, 106, 60), width=11)
    master = Image.alpha_composite(master, decor)

    # The chest silhouette: base + domed lid + trim.
    base_mask = mask_rounded((214, 500, 810, 814), 88)
    lid_mask = mask_rounded((214, 300, 810, 584), 152)
    trim_mask = mask_rounded((200, 482, 824, 562), 38)
    chest_mask = ImageChops.lighter(ImageChops.lighter(base_mask, lid_mask), trim_mask)
    chest_shape = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    chest_shape.paste(gradient_layer("#ffe391", "#f0a02e"), (0, 0), chest_mask)
    master = Image.alpha_composite(master, with_shadow(chest_shape, 30, (8, 34), 0.46))

    # Base is a little deeper in colour than the lid.
    master = paste_gradient(master, base_mask, "#ffc95c", "#e08b22")
    master = paste_gradient(master, lid_mask, "#ffecab", "#ffc54b")

    # Matte navy straps clipped to the chest outline.
    straps_mask = Image.new("L", (SIZE, SIZE), 0)
    strap_draw = ImageDraw.Draw(straps_mask)
    strap_draw.rounded_rectangle((282, 280, 350, 840), radius=26, fill=255)
    strap_draw.rounded_rectangle((674, 280, 742, 840), radius=26, fill=255)
    straps_mask = ImageChops.multiply(straps_mask, chest_mask)
    master = paste_gradient(master, straps_mask, "#1b3b57", "#071421")

    # Bright gold trim between lid and base.
    master = paste_gradient(master, trim_mask, "#fff3b4", "#ffc244")
    trim_lines = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    tl = ImageDraw.Draw(trim_lines)
    tl.rounded_rectangle((200, 480, 824, 562), radius=38, outline=rgba("#b86e10", 130), width=6)
    tl.line((238, 491, 786, 491), fill=(255, 255, 255, 90), width=6)
    master = Image.alpha_composite(master, trim_lines)

    # Rivets on the straps.
    rivet_layer = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    rd = ImageDraw.Draw(rivet_layer)
    for x in (316, 708):
        for y, radius in ((458, 11), (650, 11), (776, 11)):
            rd.ellipse((x - radius - 4, y - radius - 4, x + radius + 4, y + radius + 4), fill=rgba("#071421", 180))
            rd.ellipse((x - radius, y - radius, x + radius, y + radius), fill=rgba("#6ff2c8", 235))
            rd.ellipse((x - 4, y - 4, x + 4, y + 4), fill=(255, 255, 255, 190))
    master = Image.alpha_composite(master, rivet_layer)

    # Central lock plate with a mint keyhole.
    lock_mask = mask_rounded((450, 452, 574, 622), 38)
    master = Image.alpha_composite(master, with_shadow((lambda m: (lambda l: (l.putalpha(m), l)[1])(gradient_layer("#193853", "#071522")))(lock_mask), 14, (0, 10), 0.38))
    master = paste_gradient(master, lock_mask, "#1a3a56", "#071522")
    lock_decor = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    ld = ImageDraw.Draw(lock_decor)
    ld.rounded_rectangle((450, 452, 574, 622), radius=38, outline=rgba("#ffdd86", 235), width=9)
    ld.rounded_rectangle((466, 468, 558, 606), radius=28, outline=(255, 255, 255, 26), width=3)
    # Keyhole
    ld.ellipse((488, 496, 536, 544), fill=rgba("#62f1c5"))
    ld.polygon([(503, 530), (521, 530), (529, 584), (495, 584)], fill=rgba("#62f1c5"))
    ld.ellipse((498, 505, 511, 519), fill=(255, 255, 255, 150))
    master = Image.alpha_composite(master, lock_decor)

    # Soft highlight along the top of the lid.
    lid_light = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    ll = ImageDraw.Draw(lid_light)
    ll.arc((250, 320, 774, 670), start=203, end=293, fill=(255, 255, 255, 64), width=9)
    lid_light.putalpha(ImageChops.multiply(lid_light.getchannel("A"), lid_mask))
    master = Image.alpha_composite(master, lid_light)

    # Embossed Ghanima "G" crest on the lid, clipped to the lid shape.
    try:
        crest_font = ImageFont.truetype(r"C:\Windows\Fonts\seguibl.ttf", 132)
    except OSError:
        crest_font = ImageFont.load_default()
    crest = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    crest_draw = ImageDraw.Draw(crest)
    crest_draw.text((514, 390), "G", font=crest_font, fill=(126, 72, 10, 150), anchor="mm")
    crest_draw.text((511, 386), "G", font=crest_font, fill=(255, 242, 196, 130), anchor="mm")
    crest.putalpha(ImageChops.multiply(crest.getchannel("A"), lid_mask))
    master = Image.alpha_composite(master, crest)

    # Gifts of light: a large gold star plus mint and white sparkles.
    stars = Image.new("RGBA", (SIZE, SIZE), (0, 0, 0, 0))
    sd = ImageDraw.Draw(stars)
    sparkle(sd, 748, 228, 64, (255, 241, 184, 240))
    sparkle(sd, 224, 332, 38, (112, 244, 211, 235))
    sparkle(sd, 838, 390, 28, (255, 214, 122, 225))
    sparkle(sd, 184, 560, 24, (255, 255, 255, 200))
    sd.ellipse((810, 724, 852, 766), fill=(112, 243, 210, 200))
    sd.ellipse((178, 742, 206, 770), fill=(255, 214, 122, 180))
    sd.ellipse((610, 200, 632, 222), fill=(255, 255, 255, 170))
    master = Image.alpha_composite(master, stars)
    return master


def main() -> None:
    ASSETS.mkdir(parents=True, exist_ok=True)
    WEB.mkdir(parents=True, exist_ok=True)
    master = build_master()
    icon_256 = master.resize((256, 256), Image.Resampling.LANCZOS)
    icon_256.save(ASSETS / "icon.png")
    icon_256.save(WEB / "logo.png")
    master.resize((512, 512), Image.Resampling.LANCZOS).save(ASSETS / "icon-512.png")
    master.save(ASSETS / "icon-1024.png")
    sizes = [(16, 16), (20, 20), (24, 24), (32, 32), (40, 40), (48, 48), (64, 64), (128, 128), (256, 256)]
    icon_256.save(ASSETS / "icon.ico", format="ICO", sizes=sizes)
    for size in (16, 32, 48, 96, 128):
        master.resize((size, size), Image.Resampling.LANCZOS).save(WEB / f"extension-icon-{size}.png")
    print("Wrote Ghanima icon assets")


if __name__ == "__main__":
    main()
