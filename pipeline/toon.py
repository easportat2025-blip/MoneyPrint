"""2.5D toon renderer for story mode.

Không phải Roblox 3D thật, nhưng đủ gần để làm series kể chuyện:
- nhân vật đầu to, mắt biểu cảm, tóc/quần áo/màu riêng
- bối cảnh vector nhiều lớp, có chiều sâu giả
- prop, camera zoom/pan/shake, chữ SFX, location tag
- render thẳng frame RGB vào ffmpeg (không cần file ảnh trung gian)
"""
from __future__ import annotations

import math
import subprocess
import threading
import unicodedata
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import config

INK = (38, 32, 28, 255)
WHITE = (255, 255, 255, 255)
BLACK = (20, 18, 17, 255)
SKY_TOP = (108, 190, 245)
SKY_BOT = (235, 248, 255)
GRASS = (126, 205, 120)
ROAD = (92, 96, 105)
SIDEWALK = (208, 201, 190)
WOOD = (176, 118, 74)

CAST = {
    "mit": {
        "name": "Mít", "skin": (255, 213, 170), "hair": (70, 45, 35),
        "shirt": (255, 92, 92), "pants": (50, 96, 172), "shoe": (48, 44, 42),
        "style": "bowl", "accessory": "none",
    },
    "ti": {
        "name": "Tí", "skin": (255, 204, 158), "hair": (34, 30, 28),
        "shirt": (74, 190, 255), "pants": (58, 62, 76), "shoe": (40, 40, 40),
        "style": "spiky", "accessory": "none",
    },
    "hung": {
        "name": "Hùng", "skin": (238, 182, 140), "hair": (126, 54, 42),
        "shirt": (255, 181, 45), "pants": (44, 52, 82), "shoe": (40, 36, 34),
        "style": "short", "accessory": "chain",
    },
    "batu": {
        "name": "Bà Tư", "skin": (246, 201, 162), "hair": (224, 224, 224),
        "shirt": (182, 94, 162), "pants": (82, 54, 66), "shoe": (58, 46, 42),
        "style": "bun", "accessory": "glasses",
    },
    "co": {
        "name": "Cô Hạnh", "skin": (255, 211, 172), "hair": (42, 34, 32),
        "shirt": (118, 220, 150), "pants": (52, 74, 96), "shoe": (44, 40, 38),
        "style": "long", "accessory": "none",
    },
}

ALIASES = {
    "mit": "mit", "mít": "mit", "mi": "mit",
    "ti": "ti", "tí": "ti", "ti ": "ti",
    "hung": "hung", "hùng": "hung",
    "batu": "batu", "bà tư": "batu", "ba tu": "batu", "bà tư ": "batu",
    "co": "co", "cô": "co", "cô hạnh": "co", "co hanh": "co",
}

SETTING_LABELS = {
    "town_street": "THỊ TRẤN BÚN",
    "market": "CHỢ BÚN",
    "school": "TRƯỜNG HỌC",
    "classroom": "LỚP HỌC",
    "house": "NHÀ MÍT",
    "kitchen": "BẾP NHÀ MÍT",
    "bedroom": "PHÒNG MÍT",
    "shop": "TẠP HOÁ BÀ TƯ",
    "alley": "HẺM NHỎ",
    "park": "CÔNG VIÊN",
    "sky": "TRÊN TRỜI",
}

OUTDOOR = {"town_street", "market", "school", "park", "alley", "sky"}

SFX_LABELS = {
    "pop": "BỐP!", "whoosh": "VÙ!", "boom": "RẦM!", "ding": "TING!",
    "gasp": "HÍT!", "laugh": "HA HA!", "none": "",
}

EXPRESSIONS = {
    "neutral", "happy", "sad", "angry", "shock", "smug", "cry",
    "laugh", "confused", "scared", "tired", "thinking",
}
POSES = {
    "idle", "point", "run", "hold", "eat", "sleep", "shrug",
    "facepalm", "celebrate",
}
PROPS = {
    "banh_mi", "phone", "money", "bowl", "bed", "sign", "book",
    "ball", "cake", "coffee", "mirror", "clock", "none",
}

_BG_CACHE: dict = {}
_FONT_CACHE: dict = {}


def _norm_name(name: str) -> str:
    n = " ".join(str(name or "").strip().lower().split())
    if n in ALIASES:
        return ALIASES[n]
    plain = "".join(
        c for c in unicodedata.normalize("NFD", n)
        if unicodedata.category(c) != "Mn"
    )
    return ALIASES.get(plain, "mit")


def _dejavu(size: int) -> ImageFont.FreeTypeFont:
    key = (size, "dejavu")
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    for p in (
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ):
        try:
            if p.exists():
                f = ImageFont.truetype(str(p), size)
                _FONT_CACHE[key] = f
                return f
        except OSError:
            continue
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _font(size: int, display: bool = False) -> ImageFont.FreeTypeFont:
    key = (size, display)
    if key in _FONT_CACHE:
        return _FONT_CACHE[key]
    paths = []
    if display:
        paths.append(config.FONT_ANTON)
    paths += [config.FONT_POPPINS, config.FONT_POPPINS_MED]
    paths += [
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
    ]
    for p in paths:
        try:
            if Path(p).exists():
                f = ImageFont.truetype(str(p), size)
                _FONT_CACHE[key] = f
                return f
        except OSError:
            continue
    f = ImageFont.load_default()
    _FONT_CACHE[key] = f
    return f


def _font_for(text: str, size: int, display: bool = False) -> ImageFont.FreeTypeFont:
    """Poppins/Anton thiếu một số glyph tiếng Việt; DejaVu phủ đủ dấu."""
    if any(ord(c) > 127 for c in str(text or "")):
        return _dejavu(size)
    return _font(size, display)


def _shade(color, factor: float):
    return tuple(max(0, min(255, int(c * factor))) for c in color[:3]) + (255,)


def _text(d: ImageDraw.ImageDraw, xy, text: str, font, fill=WHITE,
          anchor="mm", stroke=0, stroke_fill=INK):
    if not text:
        return
    d.text(xy, str(text), font=font, fill=fill, anchor=anchor,
           stroke_width=stroke, stroke_fill=stroke_fill)


def _wrap(d: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    words = str(text).split()
    lines, cur = [], ""
    for wd in words:
        cand = f"{cur} {wd}".strip()
        if d.textlength(cand, font=font) <= max_w or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def _gradient(w: int, h: int, top, bottom) -> Image.Image:
    img = Image.new("RGBA", (w, h))
    d = ImageDraw.Draw(img)
    for y in range(h):
        f = y / max(h - 1, 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * f) for i in range(3)) + (255,)
        d.line([(0, y), (w, y)], fill=c)
    return img


def _cloud(d, x, y, s, color=(255, 255, 255, 220)):
    for dx, dy, r in ((0, 0, 0.55), (0.55, -0.12, 0.45), (-0.55, -0.08, 0.42),
                      (0.25, 0.18, 0.38), (-0.25, 0.16, 0.35)):
        d.ellipse(
            [x + dx * s - r * s, y + dy * s - r * s,
             x + dx * s + r * s, y + dy * s + r * s],
            fill=color,
        )


def _window(d, x, y, w, h, lit=False):
    d.rectangle([x, y, x + w, y + h], fill=(255, 232, 150, 255) if lit else (150, 205, 235, 255), outline=INK, width=max(2, int(w * 0.06)))
    d.line([x + w / 2, y, x + w / 2, y + h], fill=INK, width=max(2, int(w * 0.05)))
    d.line([x, y + h / 2, x + w, y + h / 2], fill=INK, width=max(2, int(w * 0.05)))


def _building(d, x, y, w, h, color, windows=3, floors=3):
    d.rectangle([x, y, x + w, y + h], fill=color, outline=INK, width=max(3, int(w * 0.012)))
    ww = w / (windows * 2 + 1)
    wh = h / (floors * 2 + 1)
    for fy in range(floors):
        for fx in range(windows):
            wx = x + ww * (1 + fx * 2)
            wy = y + wh * (1 + fy * 2)
            _window(d, wx, wy, ww, wh, lit=(fx + fy) % 3 == 0)
    d.rectangle([x - w * 0.04, y - h * 0.04, x + w * 1.04, y], fill=_shade(color, 0.75), outline=INK, width=max(2, int(w * 0.01)))


def _tree(d, x, y, s):
    d.rectangle([x - s * 0.08, y - s * 0.6, x + s * 0.08, y], fill=(122, 80, 52, 255), outline=INK, width=max(2, int(s * 0.03)))
    for dx, dy, r in ((0, -0.75, 0.38), (-0.3, -0.55, 0.3), (0.3, -0.55, 0.3), (0, -0.95, 0.3)):
        d.ellipse([x + dx * s - r * s, y + dy * s - r * s,
                   x + dx * s + r * s, y + dy * s + r * s],
                  fill=(80, 175, 96, 255), outline=(48, 120, 66, 255), width=max(2, int(s * 0.02)))


def _background(setting: str, w: int, h: int) -> Image.Image:
    key = (setting, w, h)
    if key in _BG_CACHE:
        return _BG_CACHE[key].copy()
    setting = setting if setting in SETTING_LABELS else "town_street"
    img = _gradient(w, h, SKY_TOP, SKY_BOT)
    d = ImageDraw.Draw(img)
    horizon = int(h * 0.58)

    if setting in ("town_street", "market", "school", "park", "alley", "shop"):
        d.ellipse([w * 0.72, h * 0.08, w * 0.92, h * 0.20], fill=(255, 236, 140, 255))
        _cloud(d, w * 0.22, h * 0.14, w * 0.10)
        _cloud(d, w * 0.62, h * 0.09, w * 0.075)
        d.rectangle([0, horizon, w, h], fill=GRASS)
        d.rectangle([0, int(h * 0.78), w, h], fill=SIDEWALK)
        d.rectangle([0, int(h * 0.83), w, h], fill=ROAD)
        for i in range(7):
            d.rectangle([w * (0.04 + i * 0.14), h * 0.885, w * (0.11 + i * 0.14), h * 0.895], fill=(245, 235, 150, 255))

    if setting == "town_street":
        _building(d, w * 0.02, h * 0.34, w * 0.22, h * 0.30, (255, 190, 120, 255), 2, 3)
        _building(d, w * 0.28, h * 0.28, w * 0.26, h * 0.36, (150, 210, 255, 255), 3, 3)
        _building(d, w * 0.58, h * 0.33, w * 0.20, h * 0.31, (250, 160, 160, 255), 2, 2)
        _building(d, w * 0.80, h * 0.38, w * 0.18, h * 0.26, (190, 240, 180, 255), 2, 2)
        d.rectangle([w * 0.07, h * 0.68, w * 0.10, h * 0.80], fill=(80, 80, 90, 255))
        d.ellipse([w * 0.05, h * 0.64, w * 0.12, h * 0.70], fill=(255, 240, 170, 255), outline=INK, width=3)
    elif setting == "market":
        for i, col in enumerate(((240, 90, 80, 255), (255, 190, 70, 255), (110, 190, 240, 255))):
            x = w * (0.06 + i * 0.31)
            d.rectangle([x, h * 0.48, x + w * 0.24, h * 0.74], fill=(238, 222, 190, 255), outline=INK, width=4)
            d.polygon([(x - w * 0.02, h * 0.48), (x + w * 0.26, h * 0.48), (x + w * 0.20, h * 0.40), (x + w * 0.04, h * 0.40)], fill=col, outline=INK)
            for k in range(3):
                d.ellipse([x + w * 0.04 + k * w * 0.06, h * 0.55, x + w * 0.09 + k * w * 0.06, h * 0.60], fill=(255, 120, 70, 255), outline=INK, width=2)
    elif setting == "school":
        _building(d, w * 0.18, h * 0.30, w * 0.64, h * 0.34, (255, 225, 160, 255), 5, 2)
        d.rectangle([w * 0.42, h * 0.64, w * 0.58, h * 0.80], fill=(120, 80, 55, 255), outline=INK, width=4)
        d.rectangle([w * 0.46, h * 0.24, w * 0.54, h * 0.28], fill=(220, 60, 60, 255))
        d.line([w * 0.50, h * 0.28, w * 0.50, h * 0.36], fill=INK, width=4)
    elif setting == "park":
        for i in range(4):
            _tree(d, w * (0.10 + i * 0.26), h * (0.72 + (i % 2) * 0.05), w * 0.18)
        d.rectangle([w * 0.55, h * 0.72, w * 0.82, h * 0.77], fill=(190, 130, 80, 255), outline=INK, width=4)
        d.rectangle([w * 0.58, h * 0.77, w * 0.61, h * 0.84], fill=(90, 90, 90, 255))
        d.rectangle([w * 0.76, h * 0.77, w * 0.79, h * 0.84], fill=(90, 90, 90, 255))
    elif setting == "alley":
        d.rectangle([0, h * 0.30, w * 0.30, h * 0.80], fill=(180, 170, 160, 255), outline=INK, width=5)
        d.rectangle([w * 0.70, h * 0.30, w, h * 0.80], fill=(170, 160, 150, 255), outline=INK, width=5)
        d.rectangle([w * 0.30, h * 0.55, w * 0.70, h * 0.80], fill=(120, 120, 125, 255))
        d.line([w * 0.33, h * 0.30, w * 0.33, h * 0.80], fill=(80, 80, 90, 255), width=8)
        d.rectangle([w * 0.08, h * 0.68, w * 0.16, h * 0.76], fill=(90, 150, 90, 255), outline=INK, width=3)
    elif setting == "shop":
        d.rectangle([0, h * 0.28, w, h * 0.80], fill=(250, 235, 205, 255), outline=INK, width=5)
        for row in range(2):
            d.rectangle([w * 0.08, h * (0.40 + row * 0.16), w * 0.92, h * (0.43 + row * 0.16)], fill=(160, 110, 70, 255))
            for k in range(7):
                d.rectangle([w * (0.10 + k * 0.115), h * (0.34 + row * 0.16), w * (0.15 + k * 0.115), h * (0.40 + row * 0.16)], fill=((230, 90, 90, 255) if k % 2 else (90, 170, 230, 255)), outline=INK, width=2)
        d.rectangle([w * 0.30, h * 0.70, w * 0.70, h * 0.78], fill=(190, 130, 80, 255), outline=INK, width=4)
    elif setting == "classroom":
        d.rectangle([0, 0, w, h], fill=(246, 238, 220, 255))
        d.rectangle([w * 0.08, h * 0.10, w * 0.92, h * 0.34], fill=(44, 110, 82, 255), outline=INK, width=6)
        d.rectangle([w * 0.08, h * 0.36, w * 0.92, h * 0.38], fill=(170, 130, 80, 255))
        for i in range(3):
            x = w * (0.10 + i * 0.28)
            d.rectangle([x, h * 0.62, x + w * 0.18, h * 0.68], fill=(205, 150, 95, 255), outline=INK, width=4)
            d.rectangle([x + w * 0.02, h * 0.68, x + w * 0.04, h * 0.80], fill=(100, 100, 110, 255))
            d.rectangle([x + w * 0.14, h * 0.68, x + w * 0.16, h * 0.80], fill=(100, 100, 110, 255))
    elif setting == "house":
        d.rectangle([0, 0, w, h], fill=(250, 232, 205, 255))
        d.rectangle([0, h * 0.80, w, h], fill=(185, 130, 85, 255))
        d.rectangle([w * 0.08, h * 0.30, w * 0.32, h * 0.78], fill=(150, 95, 65, 255), outline=INK, width=6)
        d.ellipse([w * 0.29, h * 0.54, w * 0.31, h * 0.57], fill=(255, 210, 80, 255))
        d.rectangle([w * 0.55, h * 0.18, w * 0.86, h * 0.40], fill=(150, 205, 240, 255), outline=INK, width=5)
        d.rectangle([w * 0.46, h * 0.58, w * 0.94, h * 0.78], fill=(210, 90, 90, 255), outline=INK, width=5)
        d.rectangle([w * 0.50, h * 0.52, w * 0.90, h * 0.60], fill=(230, 120, 120, 255), outline=INK, width=5)
    elif setting == "kitchen":
        d.rectangle([0, 0, w, h], fill=(235, 245, 240, 255))
        for i in range(8):
            d.line([(i * w / 8, 0), (i * w / 8, h * 0.55)], fill=(210, 225, 220, 255), width=3)
        d.rectangle([0, h * 0.55, w, h * 0.80], fill=(200, 190, 175, 255), outline=INK, width=5)
        d.rectangle([w * 0.55, h * 0.48, w * 0.90, h * 0.58], fill=(80, 80, 88, 255), outline=INK, width=4)
        for x in (0.60, 0.72):
            d.ellipse([w * x, h * 0.44, w * (x + 0.08), h * 0.49], fill=(170, 170, 180, 255), outline=INK, width=3)
        d.rectangle([w * 0.10, h * 0.40, w * 0.34, h * 0.56], fill=(220, 100, 70, 255), outline=INK, width=4)
    elif setting == "bedroom":
        d.rectangle([0, 0, w, h], fill=(225, 220, 245, 255))
        d.rectangle([0, h * 0.82, w, h], fill=(175, 140, 110, 255))
        d.rectangle([w * 0.12, h * 0.52, w * 0.70, h * 0.84], fill=(120, 150, 210, 255), outline=INK, width=5)
        d.rectangle([w * 0.15, h * 0.55, w * 0.32, h * 0.65], fill=(250, 250, 250, 255), outline=INK, width=4)
        d.rectangle([w * 0.15, h * 0.66, w * 0.67, h * 0.80], fill=(90, 120, 180, 255), outline=INK, width=4)
        d.rectangle([w * 0.76, h * 0.18, w * 0.94, h * 0.38], fill=(150, 205, 240, 255), outline=INK, width=4)
        d.rectangle([w * 0.74, h * 0.40, w * 0.78, h * 0.62], fill=(120, 120, 130, 255))
        d.ellipse([w * 0.68, h * 0.34, w * 0.84, h * 0.44], fill=(255, 235, 150, 255), outline=INK, width=3)
    elif setting == "sky":
        _cloud(d, w * 0.25, h * 0.30, w * 0.14)
        _cloud(d, w * 0.70, h * 0.22, w * 0.11)

    _BG_CACHE[key] = img
    return img.copy()


def _face(d, x, head_cy, r, expression, t, speaking):
    ex = r * 0.36
    ey = head_cy - r * 0.06
    ew = r * 0.25
    eh = r * 0.31
    lw = max(3, int(r * 0.07))
    blink = int(t * 1.7) % 9 == 0

    if expression in ("happy", "laugh"):
        for sx in (-1, 1):
            cx = x + sx * ex
            d.arc([cx - ew, ey - eh * 0.7, cx + ew, ey + eh * 0.7],
                  200, 340, fill=INK, width=lw)
    else:
        for sx in (-1, 1):
            cx = x + sx * ex
            d.ellipse([cx - ew, ey - eh, cx + ew, ey + eh],
                      fill=WHITE, outline=INK, width=lw)
            if blink:
                d.line([cx - ew, ey, cx + ew, ey], fill=INK, width=lw)
                continue
            if expression in ("tired", "smug"):
                d.rectangle([cx - ew, ey - eh, cx + ew, ey], fill=(255, 235, 210, 255))
                d.line([cx - ew, ey, cx + ew, ey], fill=INK, width=lw)
            if expression == "thinking":
                ir = r * 0.075
                d.ellipse([cx + sx * r * 0.05 - ir, ey - r * 0.13 - ir,
                           cx + sx * r * 0.05 + ir, ey - r * 0.13 + ir], fill=INK)
            else:
                ir = r * (0.07 if expression == "shock" else 0.095)
                d.ellipse([cx - ir, ey - ir, cx + ir, ey + ir], fill=(58, 42, 34, 255))
                d.ellipse([cx - ir * 0.45, ey - ir * 0.55, cx + ir * 0.2, ey + ir * 0.1], fill=WHITE)

    # eyebrows
    for sx in (-1, 1):
        cx = x + sx * ex
        if expression == "angry":
            d.line([cx - ew, ey - eh * 1.45, cx + ew, ey - eh * 1.15], fill=INK, width=lw)
        elif expression in ("sad", "cry"):
            d.line([cx - ew, ey - eh * 1.15, cx + ew, ey - eh * 1.55], fill=INK, width=lw)
        elif expression == "confused" and sx > 0:
            d.line([cx - ew, ey - eh * 1.55, cx + ew, ey - eh * 1.25], fill=INK, width=lw)
        elif expression == "shock":
            d.line([cx - ew, ey - eh * 1.6, cx + ew, ey - eh * 1.45], fill=INK, width=lw)
        else:
            d.line([cx - ew, ey - eh * 1.4, cx + ew, ey - eh * 1.35], fill=INK, width=lw)

    # mouth
    mx, my = x, head_cy + r * 0.46
    mw = r * 0.30
    if speaking:
        h = r * (0.07 + 0.06 * abs(math.sin(t * 16)))
        d.ellipse([mx - mw * 0.7, my - h, mx + mw * 0.7, my + h], fill=(110, 45, 45, 255), outline=INK, width=lw)
        d.ellipse([mx - mw * 0.35, my + h * 0.1, mx + mw * 0.35, my + h * 0.8], fill=(240, 130, 130, 255))
    elif expression in ("shock", "scared", "laugh"):
        h = r * (0.18 if expression != "laugh" else 0.14)
        d.ellipse([mx - mw * 0.7, my - h, mx + mw * 0.7, my + h], fill=(110, 45, 45, 255), outline=INK, width=lw)
        if expression == "laugh":
            d.arc([mx - mw * 0.5, my - h * 0.1, mx + mw * 0.5, my + h * 0.9], 0, 180, fill=(240, 130, 130, 255), width=max(3, lw // 2))
    elif expression in ("sad", "cry", "angry"):
        d.arc([mx - mw, my - mw * 0.45, mx + mw, my + mw * 0.55], 200, 340, fill=INK, width=lw)
    elif expression == "smug":
        d.line([mx - mw * 0.8, my, mx + mw * 0.5, my - mw * 0.18], fill=INK, width=lw)
    elif expression == "happy":
        d.arc([mx - mw, my - mw * 0.6, mx + mw, my + mw * 0.6], 200, 340, fill=INK, width=lw)
    else:
        d.line([mx - mw * 0.55, my, mx + mw * 0.55, my], fill=INK, width=lw)

    if expression in ("cry", "sad"):
        for sx in (-1, 1):
            cx = x + sx * ex
            d.ellipse([cx - r * 0.03, ey + eh * 0.9, cx + r * 0.03, ey + eh * 1.35], fill=(90, 180, 255, 255))
    if expression in ("happy", "laugh"):
        for sx in (-1, 1):
            d.ellipse([x + sx * ex - r * 0.14, head_cy + r * 0.22, x + sx * ex + r * 0.14, head_cy + r * 0.34], fill=(255, 150, 150, 80))


def _hair(d, x, head_cy, r, style, color):
    lw = max(3, int(r * 0.08))
    if style == "bowl":
        d.ellipse([x - r * 1.05, head_cy - r * 1.10, x + r * 1.05, head_cy + r * 0.18], fill=color, outline=INK, width=lw)
        d.rectangle([x - r * 0.92, head_cy - r * 0.55, x + r * 0.92, head_cy - r * 0.12], fill=color)
    elif style == "spiky":
        d.ellipse([x - r * 1.02, head_cy - r * 0.95, x + r * 1.02, head_cy + r * 0.12], fill=color, outline=INK, width=lw)
        for i in range(5):
            xx = x + (i - 2) * r * 0.36
            d.polygon([(xx - r * 0.18, head_cy - r * 0.82), (xx, head_cy - r * 1.35), (xx + r * 0.18, head_cy - r * 0.82)], fill=color, outline=INK)
    elif style == "bun":
        d.ellipse([x - r * 1.0, head_cy - r * 0.95, x + r * 1.0, head_cy + r * 0.12], fill=color, outline=INK, width=lw)
        d.ellipse([x - r * 0.32, head_cy - r * 1.35, x + r * 0.32, head_cy - r * 0.82], fill=color, outline=INK, width=lw)
    elif style == "long":
        d.rectangle([x - r * 1.05, head_cy - r * 0.85, x - r * 0.70, head_cy + r * 1.05], fill=color, outline=INK, width=lw)
        d.rectangle([x + r * 0.70, head_cy - r * 0.85, x + r * 1.05, head_cy + r * 1.05], fill=color, outline=INK, width=lw)
        d.ellipse([x - r * 1.05, head_cy - r * 1.05, x + r * 1.05, head_cy + r * 0.10], fill=color, outline=INK, width=lw)
    else:
        d.ellipse([x - r * 1.02, head_cy - r * 0.95, x + r * 1.02, head_cy + r * 0.10], fill=color, outline=INK, width=lw)


def _draw_character(img, name, x, y, scale, expression, pose, facing, t, speaking):
    d = ImageDraw.Draw(img)
    c = CAST.get(name, CAST["mit"])
    lw = max(3, int(scale * 0.008))
    head_r = scale * 0.17
    head_cy = y - scale * 0.80
    body_w = scale * 0.28
    body_top = y - scale * 0.64
    body_bot = y - scale * 0.34
    hip_y = y - scale * 0.38

    d.ellipse([x - scale * 0.18, y - scale * 0.035, x + scale * 0.18, y + scale * 0.035], fill=(0, 0, 0, 55))

    leg_w = scale * 0.075
    if pose == "run":
        feet = [(x - scale * 0.16, y - scale * 0.02), (x + scale * 0.20, y - scale * 0.10)]
    else:
        feet = [(x - scale * 0.08, y), (x + scale * 0.08, y)]
    for fx, fy in feet:
        d.line([(x, hip_y), (fx, fy)], fill=INK, width=int(leg_w + 5))
        d.line([(x, hip_y), (fx, fy)], fill=c["pants"], width=int(leg_w))
        d.ellipse([fx - leg_w * 0.8, fy - leg_w * 0.35, fx + leg_w * 0.8, fy + leg_w * 0.35], fill=c["shoe"], outline=INK, width=lw)

    d.rounded_rectangle([x - body_w / 2, body_top, x + body_w / 2, body_bot], radius=body_w * 0.22, fill=c["shirt"], outline=INK, width=lw)
    d.rounded_rectangle(
        [x - body_w * 0.22, body_top + body_w * 0.05, x + body_w * 0.22, body_bot - body_w * 0.10],
        radius=body_w * 0.10, fill=_shade(c["shirt"], 1.12),
    )

    neck_w = scale * 0.10
    d.rectangle([x - neck_w / 2, head_cy + head_r * 0.72, x + neck_w / 2, body_top + scale * 0.02], fill=c["skin"], outline=INK, width=lw)

    sh_l = (x - body_w * 0.52, body_top + scale * 0.06)
    sh_r = (x + body_w * 0.52, body_top + scale * 0.06)
    if pose == "point":
        hands = [(x - scale * 0.22, y - scale * 0.42), (x + facing * scale * 0.34, y - scale * 0.56)]
    elif pose == "run":
        hands = [(x - facing * scale * 0.26, y - scale * 0.44), (x + facing * scale * 0.30, y - scale * 0.58)]
    elif pose == "hold":
        hands = [(x - scale * 0.10, y - scale * 0.46), (x + scale * 0.10, y - scale * 0.46)]
    elif pose == "eat":
        hands = [(x - scale * 0.18, y - scale * 0.44), (x + facing * scale * 0.10, head_cy + head_r * 0.45)]
    elif pose == "shrug":
        hands = [(x - scale * 0.26, y - scale * 0.66), (x + scale * 0.26, y - scale * 0.66)]
    elif pose == "facepalm":
        hands = [(x - scale * 0.22, y - scale * 0.42), (x + head_r * 0.35, head_cy + head_r * 0.15)]
    elif pose == "celebrate":
        hands = [(x - scale * 0.24, y - scale * 0.74), (x + scale * 0.24, y - scale * 0.74)]
    else:
        hands = [(x - scale * 0.20, y - scale * 0.38), (x + scale * 0.20, y - scale * 0.38)]

    arm_w = int(scale * 0.045)
    for sh, hand in ((sh_l, hands[0]), (sh_r, hands[1])):
        elbow = ((sh[0] + hand[0]) / 2 + facing * scale * 0.03, (sh[1] + hand[1]) / 2 + scale * 0.03)
        d.line([sh, elbow, hand], fill=INK, width=arm_w + 5, joint="curve")
        d.line([sh, elbow, hand], fill=c["shirt"], width=arm_w, joint="curve")
        d.ellipse([hand[0] - arm_w * 0.75, hand[1] - arm_w * 0.75, hand[0] + arm_w * 0.75, hand[1] + arm_w * 0.75], fill=c["skin"], outline=INK, width=lw)

    d.ellipse([x - head_r, head_cy - head_r, x + head_r, head_cy + head_r], fill=c["skin"], outline=INK, width=lw)
    for sx in (-1, 1):
        d.ellipse([x + sx * head_r * 0.98 - head_r * 0.12, head_cy - head_r * 0.10, x + sx * head_r * 0.98 + head_r * 0.12, head_cy + head_r * 0.20], fill=c["skin"], outline=INK, width=lw)
    _hair(d, x, head_cy, head_r, c["style"], c["hair"])
    _face(d, x, head_cy, head_r, expression, t, speaking)
    nose_x0 = x + facing * head_r * 0.05
    nose_x1 = x + facing * head_r * 0.17
    if nose_x1 < nose_x0:
        nose_x0, nose_x1 = nose_x1, nose_x0
    d.ellipse(
        [nose_x0, head_cy + head_r * 0.18, nose_x1, head_cy + head_r * 0.28],
        fill=_shade(c["skin"], 0.90), outline=INK, width=max(1, lw - 2),
    )
    d.ellipse([x - head_r * 0.75, head_cy - head_r * 0.85, x - head_r * 0.35, head_cy - head_r * 0.55], fill=(255, 255, 255, 40))

    if c["accessory"] == "glasses":
        for sx in (-1, 1):
            d.ellipse([x + sx * head_r * 0.38 - head_r * 0.22, head_cy - head_r * 0.20, x + sx * head_r * 0.38 + head_r * 0.22, head_cy + head_r * 0.16], outline=INK, width=lw)
        d.line([x - head_r * 0.16, head_cy - head_r * 0.02, x + head_r * 0.16, head_cy - head_r * 0.02], fill=INK, width=lw)
    elif c["accessory"] == "chain":
        d.arc([x - head_r * 0.45, head_cy + head_r * 0.65, x + head_r * 0.45, head_cy + head_r * 1.35], 20, 160, fill=(255, 205, 50, 255), width=max(3, lw))
        d.ellipse([x - head_r * 0.08, head_cy + head_r * 1.05, x + head_r * 0.08, head_cy + head_r * 1.25], fill=(255, 205, 50, 255), outline=INK, width=2)


def _draw_prop(d, prop, x, y, s):
    if not prop or prop == "none" or prop not in PROPS:
        return
    if prop == "banh_mi":
        d.rounded_rectangle([x - s * 0.34, y - s * 0.15, x + s * 0.34, y + s * 0.15], radius=s * 0.14, fill=(230, 165, 90, 255), outline=INK, width=max(3, int(s * 0.03)))
        d.line([x - s * 0.24, y - s * 0.02, x + s * 0.24, y - s * 0.02], fill=(255, 245, 220, 255), width=max(3, int(s * 0.04)))
        d.line([x - s * 0.20, y + s * 0.06, x + s * 0.20, y + s * 0.06], fill=(90, 180, 90, 255), width=max(3, int(s * 0.03)))
    elif prop == "phone":
        d.rounded_rectangle([x - s * 0.12, y - s * 0.22, x + s * 0.12, y + s * 0.22], radius=s * 0.04, fill=(40, 44, 52, 255), outline=INK, width=max(3, int(s * 0.02)))
        d.rounded_rectangle([x - s * 0.09, y - s * 0.18, x + s * 0.09, y + s * 0.16], radius=s * 0.02, fill=(90, 190, 255, 255))
    elif prop == "money":
        for i in range(3):
            d.rounded_rectangle([x - s * 0.22 + i * s * 0.04, y - s * 0.10 - i * s * 0.03, x + s * 0.18 + i * s * 0.04, y + s * 0.10 - i * s * 0.03], radius=s * 0.02, fill=(120, 200, 120, 255), outline=INK, width=max(2, int(s * 0.02)))
        _text(d, (x, y), "$", _font(int(s * 0.16)), WHITE, "mm", 2, INK)
    elif prop == "bowl":
        d.arc([x - s * 0.30, y - s * 0.10, x + s * 0.30, y + s * 0.30], 0, 180, fill=INK, width=max(3, int(s * 0.035)))
        d.line([x - s * 0.32, y, x + s * 0.32, y], fill=INK, width=max(3, int(s * 0.035)))
        for i in range(4):
            d.arc([x - s * 0.22 + i * s * 0.10, y - s * 0.12, x - s * 0.10 + i * s * 0.10, y + s * 0.10], 200, 340, fill=(240, 190, 90, 255), width=max(2, int(s * 0.025)))
    elif prop == "bed":
        d.rectangle([x - s * 0.42, y - s * 0.05, x + s * 0.42, y + s * 0.12], fill=(120, 150, 210, 255), outline=INK, width=max(3, int(s * 0.025)))
        d.rectangle([x - s * 0.40, y - s * 0.18, x - s * 0.20, y - s * 0.02], fill=(250, 250, 250, 255), outline=INK, width=max(3, int(s * 0.02)))
        d.rectangle([x - s * 0.44, y + s * 0.10, x - s * 0.40, y + s * 0.22], fill=(100, 100, 110, 255))
        d.rectangle([x + s * 0.40, y + s * 0.10, x + s * 0.44, y + s * 0.22], fill=(100, 100, 110, 255))
    elif prop == "sign":
        d.rectangle([x - s * 0.30, y - s * 0.20, x + s * 0.30, y + s * 0.02], fill=(180, 110, 70, 255), outline=INK, width=max(3, int(s * 0.025)))
        d.line([x, y + s * 0.02, x, y + s * 0.24], fill=INK, width=max(3, int(s * 0.03)))
        _text(d, (x, y - s * 0.09), "TẠP HOÁ", _font_for("TẠP HOÁ", int(s * 0.07)), WHITE, "mm", 2, INK)
    elif prop == "book":
        d.rectangle([x - s * 0.22, y - s * 0.14, x + s * 0.22, y + s * 0.14], fill=(80, 150, 230, 255), outline=INK, width=max(3, int(s * 0.025)))
        d.line([x, y - s * 0.14, x, y + s * 0.14], fill=INK, width=max(3, int(s * 0.02)))
    elif prop == "ball":
        d.ellipse([x - s * 0.18, y - s * 0.18, x + s * 0.18, y + s * 0.18], fill=(255, 120, 80, 255), outline=INK, width=max(3, int(s * 0.025)))
        d.arc([x - s * 0.18, y - s * 0.18, x + s * 0.18, y + s * 0.18], 30, 210, fill=WHITE, width=max(3, int(s * 0.025)))
    elif prop == "cake":
        d.rectangle([x - s * 0.22, y - s * 0.10, x + s * 0.22, y + s * 0.16], fill=(255, 190, 210, 255), outline=INK, width=max(3, int(s * 0.025)))
        d.line([x, y - s * 0.10, x, y - s * 0.24], fill=INK, width=max(3, int(s * 0.02)))
        d.ellipse([x - s * 0.03, y - s * 0.30, x + s * 0.03, y - s * 0.24], fill=(255, 220, 80, 255))
    elif prop == "coffee":
        d.rounded_rectangle([x - s * 0.12, y - s * 0.14, x + s * 0.12, y + s * 0.14], radius=s * 0.03, fill=(240, 240, 240, 255), outline=INK, width=max(3, int(s * 0.025)))
        d.arc([x + s * 0.10, y - s * 0.06, x + s * 0.24, y + s * 0.06], 270, 90, fill=INK, width=max(3, int(s * 0.02)))
    elif prop == "mirror":
        d.ellipse([x - s * 0.14, y - s * 0.18, x + s * 0.14, y + s * 0.10], fill=(180, 225, 250, 255), outline=INK, width=max(3, int(s * 0.025)))
        d.line([x, y + s * 0.10, x, y + s * 0.24], fill=INK, width=max(3, int(s * 0.025)))
    elif prop == "clock":
        d.ellipse([x - s * 0.18, y - s * 0.18, x + s * 0.18, y + s * 0.18], fill=WHITE, outline=INK, width=max(3, int(s * 0.025)))
        d.line([x, y, x, y - s * 0.10], fill=INK, width=max(3, int(s * 0.02)))
        d.line([x, y, x + s * 0.08, y + s * 0.03], fill=(230, 70, 70, 255), width=max(3, int(s * 0.02)))


def _scene_duration_weights(scenes: list) -> list[float]:
    out = []
    for s in scenes:
        try:
            d = float(s.get("duration") or 0)
        except (TypeError, ValueError):
            d = 0
        if d <= 0:
            d = max(2.5, min(6.0, len(str(s.get("narration") or s.get("caption") or "")) / 12.0))
        out.append(d)
    return out


def _camera(img: Image.Image, camera: str, local: float, w: int, h: int) -> Image.Image:
    camera = str(camera or "static").lower()
    zoom = 1.0
    if camera == "zoom_in":
        zoom = 1.0 + 0.10 * local
    elif camera == "zoom_out":
        zoom = 1.10 - 0.10 * local
    elif camera == "close":
        zoom = 1.28
    elif camera == "shake":
        zoom = 1.05
    if zoom <= 1.001:
        return img
    cw, ch = int(w / zoom), int(h / zoom)
    cx = (w - cw) // 2
    cy = (h - ch) // 2
    if camera == "pan_left":
        cx = int((w - cw) * (1.0 - local))
    elif camera == "pan_right":
        cx = int((w - cw) * local)
    elif camera == "close":
        cy = int((h - ch) * 0.08)
    if camera == "shake":
        cx += int(math.sin(local * 42) * 7)
        cy += int(math.cos(local * 35) * 5)
    cx = max(0, min(w - cw, cx))
    cy = max(0, min(h - ch, cy))
    return img.crop((cx, cy, cx + cw, cy + ch)).resize((w, h), Image.LANCZOS)


def _compose(scene: dict, w: int, h: int, t: float, scene_t: float,
             scene_dur: float, draw_captions: bool, draw_hook: bool,
             hook: str, title: str, watermark: str) -> Image.Image:
    setting = str(scene.get("setting") or "town_street").lower()
    img = _background(setting, w, h)
    d = ImageDraw.Draw(img)

    if setting in OUTDOOR:
        for i in range(3):
            _cloud(d, (w * (0.15 + i * 0.38) + t * 14 * (1 if i % 2 == 0 else -1)) % (w * 1.2) - w * 0.1,
                   h * (0.10 + i * 0.045), w * (0.07 + i * 0.015))

    speaker = _norm_name(scene.get("speaker"))
    shot = str(scene.get("shot") or "medium").lower()
    expression = str(scene.get("expression") or "neutral").lower()
    pose = str(scene.get("pose") or "idle").lower()
    prop = str(scene.get("prop") or "none").lower()
    speaking = bool(scene.get("dialogue")) or bool(scene.get("narration"))
    facing = 1

    if shot == "close":
        scale, feet_y = h * 0.74, h * 1.02
    elif shot == "wide":
        scale, feet_y = h * 0.42, h * 0.88
    elif shot == "two_shot":
        scale, feet_y = h * 0.42, h * 0.88
    elif shot == "pov":
        scale, feet_y = h * 0.55, h * 0.92
    else:
        scale, feet_y = h * 0.56, h * 0.96

    if shot == "pov":
        _draw_prop(d, prop if prop != "none" else "banh_mi", w * 0.50, h * 0.52, w * 0.55)
        d.ellipse([w * 0.02, h * 0.78, w * 0.20, h * 0.88], fill=CAST["mit"]["skin"], outline=INK, width=5)
        d.ellipse([w * 0.78, h * 0.78, w * 0.98, h * 0.90], fill=CAST["mit"]["skin"], outline=INK, width=5)
    elif shot == "two_shot":
        other = "ti" if speaker != "ti" else "mit"
        _draw_character(img, other, w * 0.30, feet_y, scale, "neutral", "idle", -1, t, False)
        _draw_character(img, speaker, w * 0.70, feet_y, scale, expression, pose, 1, t, speaking)
        if prop not in ("none", ""):
            _draw_prop(d, prop, w * 0.50, h * 0.52, w * 0.20)
    else:
        if prop not in ("none", ""):
            px = w * (0.78 if speaker != "hung" else 0.22)
            _draw_prop(d, prop, px, h * (0.50 if shot != "close" else 0.42), w * (0.22 if shot != "close" else 0.26))
        _draw_character(img, speaker, w * 0.50, feet_y, scale, expression, pose, facing, t, speaking)
        if shot == "wide":
            d.ellipse([w * 0.10, h * 0.86, w * 0.24, h * 0.89], fill=(0, 0, 0, 35))
            d.ellipse([w * 0.76, h * 0.86, w * 0.90, h * 0.89], fill=(0, 0, 0, 35))

    local = min(1.0, max(0.0, scene_t / max(scene_dur, 0.1)))
    img = _camera(img, str(scene.get("camera") or "static"), local, w, h)
    d = ImageDraw.Draw(img)

    # location tag
    if scene_t < 2.4:
        label = SETTING_LABELS.get(setting, "THỊ TRẤN BÚN")
        f = _font_for(label, max(20, int(w * 0.025)))
        tw = d.textlength(label, font=f)
        d.rounded_rectangle([w * 0.035, h * 0.028, w * 0.035 + tw + w * 0.035, h * 0.028 + h * 0.045], radius=w * 0.012, fill=(0, 0, 0, 120))
        _text(d, (w * 0.035 + w * 0.017, h * 0.028 + h * 0.0225), label, f, WHITE, "lm", 2, INK)

    # SFX
    sfx = str(scene.get("sfx") or "none").lower()
    if sfx in SFX_LABELS and SFX_LABELS[sfx] and scene_t < 0.9:
        sf = _font_for(SFX_LABELS[sfx], max(42, int(w * 0.075)), display=True)
        sx = w * (0.68 if int(scene_t * 10) % 2 == 0 else 0.30)
        sy = h * (0.30 if shot != "close" else 0.22)
        _text(d, (sx, sy), SFX_LABELS[sfx], sf, (255, 224, 60, 255), "mm", max(5, int(w * 0.008)), (180, 40, 40, 255))

    # captions
    if draw_captions:
        cap = str(scene.get("caption") or "").strip()
        if cap:
            cf = _font_for(cap.upper(), max(34, int(w * 0.043)))
            lines = _wrap(d, cap.upper(), cf, int(w * 0.82))
            line_h = int(w * 0.055)
            block_h = line_h * len(lines) + int(w * 0.03)
            top = int(h * 0.80 - block_h / 2)
            d.rounded_rectangle([w * 0.07, top, w * 0.93, top + block_h], radius=w * 0.02, fill=(0, 0, 0, 145))
            for i, line in enumerate(lines):
                _text(d, (w * 0.50, top + int(w * 0.018) + line_h * i + line_h / 2), line, cf, (255, 245, 150, 255), "mm", 4, INK)

    # hook
    if draw_hook and hook and t < 3.0:
        hf = _font_for(hook.upper(), max(46, int(w * 0.062)), display=True)
        lines = _wrap(d, hook.upper(), hf, int(w * 0.86))
        y = h * 0.10
        for line in lines[:3]:
            _text(d, (w * 0.50, y), line, hf, WHITE, "mm", max(5, int(w * 0.008)), INK)
            y += int(w * 0.075)

    if watermark:
        wf = _font_for(watermark, max(22, int(w * 0.023)))
        _text(d, (w * 0.97, h * 0.025), watermark, wf, (255, 255, 255, 210), "rt", 2, INK)

    # scene transition flash
    if scene_t < 0.07:
        a = int(255 * (1 - scene_t / 0.07) * 0.55)
        overlay = Image.new("RGBA", (w, h), (255, 255, 255, a))
        img = Image.alpha_composite(img, overlay)

    return img


def _drain(stream) -> None:
    try:
        for _ in stream:
            pass
    except Exception:
        pass


def render(scenes: list, out_path: Path, total_sec: float, w: int = None, h: int = None,
           fps: int = None, watermark: str = "", title: str = "", hook: str = "",
           draw_captions: bool = True, draw_hook: bool = True) -> Path:
    w = int(w or config.TOON_W)
    h = int(h or config.TOON_H)
    fps = int(fps or config.TOON_FPS)
    scenes = [s for s in (scenes or []) if isinstance(s, dict)]
    if not scenes:
        scenes = [{"setting": "town_street", "shot": "medium", "camera": "static",
                   "speaker": "Mít", "expression": "neutral", "pose": "idle",
                   "action": "", "dialogue": "", "caption": "", "sfx": "none",
                   "prop": "none", "narration": "", "duration": 4.0}]
    total_sec = max(float(total_sec or 0), 2.0)
    weights = _scene_duration_weights(scenes)
    scale = total_sec / max(sum(weights), 0.01)
    durs = [max(1.2, x * scale) for x in weights]
    total_sec = sum(durs)
    starts, acc = [], 0.0
    for d in durs:
        starts.append(acc)
        acc += d

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        "ffmpeg", "-y",
        "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps),
        "-i", "-",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        str(out_path),
    ]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
    threading.Thread(target=_drain, args=(proc.stderr,), daemon=True).start()
    frame_count = max(int(total_sec * fps), fps)
    try:
        for i in range(frame_count):
            t = i / fps
            idx = 0
            for j, start in enumerate(starts):
                if t >= start:
                    idx = j
                else:
                    break
            scene_t = t - starts[idx]
            img = _compose(scenes[idx], w, h, t, scene_t, durs[idx],
                           draw_captions, draw_hook, hook, title, watermark)
            proc.stdin.write(img.convert("RGB").tobytes())
        proc.stdin.close()
    except BrokenPipeError:
        pass
    proc.wait()
    if proc.returncode != 0 or not out_path.exists():
        raise RuntimeError(f"toon render failed (ffmpeg rc={proc.returncode})")
    return out_path
