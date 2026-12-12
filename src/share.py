"""The shareable "taste territory" image (1080 x 1350 PNG), drawn with Pillow.

Pixel fonts are downloaded once from the Google Fonts repository into data/fonts/;
without internet a built-in font is used. The link at the bottom comes from
APP_URL in .env, so every shared image points back to the app.
"""
from __future__ import annotations

import io
import os
import textwrap
from pathlib import Path

import numpy as np
from dotenv import load_dotenv
from PIL import Image, ImageDraw, ImageFont

from .catalogue import DATA

load_dotenv()
W, H = 1080, 1350
FONT_URLS = {
    "pixel": "https://github.com/google/fonts/raw/main/ofl/pressstart2p/PressStart2P-Regular.ttf",
    "term": "https://github.com/google/fonts/raw/main/ofl/vt323/VT323-Regular.ttf",
}
STYLES = {   # bg top, bg bottom, text, muted, accent (title/territory), accent2 (shadow/link), dots, box
    "Vaporwave": dict(top="#1a0b2e", bottom="#5a1660", text="#f5e9ff", muted="#c9a7ff", accent="#05ffa1",
                      title_shadow=("#01cdfe", "#b967ff"), link="#01cdfe", cta="#ff71ce", dots="#b967ff",
                      box="#b967ff", bar="#12061f", scan=True),
    "Terminal": dict(top="#07140a", bottom="#020503", text="#7dff9b", muted="#3fae5c", accent="#b6ffc6",
                     title_shadow=("#1f7a37", "#0b3d1a"), link="#33ff66", cta="#33ff66", dots="#1f7a37",
                     box="#33ff66", bar="#020503", scan=True),
    "Plain": dict(top="#1b1e26", bottom="#101217", text="#e8e6e3", muted="#9aa0a8", accent="#3ccf6e",
                  title_shadow=None, link="#f28c28", cta="#f28c28", dots="#5b616b", box="#3a3f4a",
                  bar="#0c0d11", scan=False),
}


def _font(kind: str, size: int):
    path = DATA / "fonts" / FONT_URLS[kind].rsplit("/", 1)[-1]
    if not path.exists():
        try:
            import requests
            r = requests.get(FONT_URLS[kind], timeout=10)
            r.raise_for_status()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(r.content)
        except Exception:
            pass
    try:
        return ImageFont.truetype(str(path), size)
    except Exception:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:                       # very old Pillow
            return ImageFont.load_default()


def _fit(d: ImageDraw.ImageDraw, items: list[str], sep: str, font, max_w: float, prefix: str = "") -> str:
    """Join as many items as fit on one line."""
    out = []
    for it in items:
        cand = prefix + sep.join(out + [it])
        if d.textlength(cand, font=font) > max_w and out:
            break
        out.append(it)
    return prefix + sep.join(out)


def _rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _gradient(top: str, bottom: str) -> Image.Image:
    a, b = np.array(_rgb(top), float), np.array(_rgb(bottom), float)
    t = np.linspace(0, 1, H)[:, None]
    rows = (a * (1 - t) + b * t).astype(np.uint8)
    return Image.fromarray(np.repeat(rows[:, None, :], W, axis=1), "RGB").convert("RGBA")


def render(*, title: str, scores: list[tuple[str, str]], tags: list[str], top_artists: list[str],
           map_xy: np.ndarray, liked_xy: np.ndarray, area_labels: list[tuple[str, float, float]],
           look: str = "Vaporwave", url: str | None = None) -> bytes:
    s = STYLES.get(look, STYLES["Vaporwave"])
    img = _gradient(s["top"], s["bottom"])
    d = ImageDraw.Draw(img)
    px, term = (lambda n: _font("pixel", n)), (lambda n: _font("term", n))

    # --- heading
    d.text((60, 60), "MY TASTE TERRITORY", font=px(26), fill=s["link"])
    y = 120
    for line in textwrap.wrap(title, 18)[:3]:
        if s["title_shadow"]:
            d.text((66, y + 6), line, font=px(46), fill=s["title_shadow"][1])
            d.text((63, y + 3), line, font=px(46), fill=s["title_shadow"][0])
        d.text((60, y), line, font=px(46), fill="#ffffff" if look != "Terminal" else s["accent"])
        y += 68

    # --- mini map
    mx0, my0, mx1, my1 = 40, max(y + 20, 300), W - 40, max(y + 20, 300) + 560
    lo, hi = map_xy.min(axis=0), map_xy.max(axis=0)
    to_px = lambda p: (mx0 + (p[0] - lo[0]) / (hi[0] - lo[0] + 1e-9) * (mx1 - mx0),  # noqa: E731
                       my1 - (p[1] - lo[1]) / (hi[1] - lo[1] + 1e-9) * (my1 - my0))
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    dot = _rgb(s["dots"])
    for p in map_xy:
        x, yy = to_px(p)
        ld.ellipse((x - 3, yy - 3, x + 3, yy + 3), fill=dot + (110,))
    acc = _rgb(s["accent"])
    for p in liked_xy:                                  # the territory: soft glow around each like
        x, yy = to_px(p)
        for r, a in ((70, 26), (45, 34), (26, 46)):
            ld.ellipse((x - r, yy - r, x + r, yy + r), fill=acc + (a,))
    img = Image.alpha_composite(img, layer)
    d = ImageDraw.Draw(img)
    for p in liked_xy:
        x, yy = to_px(p)
        d.ellipse((x - 14, yy - 14, x + 14, yy + 14), fill=s["accent"], outline=s["top"], width=3)
    taken = []
    f = term(34)
    for name, ax, ay in area_labels:                    # (x, y) = centre of the area
        x, yy = to_px((ax, ay))
        w = d.textlength(name, font=f)
        box = (max(mx0, min(x - w / 2, mx1 - w)), yy - 18)
        rect = (box[0] - 6, box[1], box[0] + w + 6, box[1] + 36)
        if any(not (rect[2] < r[0] or rect[0] > r[2] or rect[3] < r[1] or rect[1] > r[3]) for r in taken):
            continue                                    # would overlap another label
        taken.append(rect)
        d.text(box, name, font=f, fill=s["text"], stroke_width=4, stroke_fill=s["bottom"])

    # --- scores
    by = my1 + 30
    bw = (W - 120 - 20 * (len(scores) - 1)) / max(1, len(scores))
    for k, (label, value) in enumerate(scores):
        x = 60 + k * (bw + 20)
        d.rectangle((x, by, x + bw, by + 120), outline=s["box"], width=3)
        d.text((x + 18, by + 12), label, font=term(36), fill=s["muted"])
        d.text((x + 18, by + 48), value, font=term(72), fill=s["accent"])

    # --- tags and artists
    ty = by + 150
    d.text((60, ty), _fit(d, tags[:5], "  ·  ", term(40), W - 120), font=term(40), fill=s["accent"])
    if top_artists:
        d.text((60, ty + 50), _fit(d, top_artists[:3], ", ", term(38), W - 120, "Top artists: "),
               font=term(38), fill=s["muted"])

    # --- footer pointing back to the app
    d.rectangle((0, H - 90, W, H), fill=s["bar"])
    d.line((0, H - 90, W, H - 90), fill=s["box"], width=2)
    link = url or os.getenv("APP_URL") or "Made with Artist Recommender"
    f = term(40)
    lw = d.textlength(link, font=f)
    for cta in ("Map your taste ->", "Map yours ->", ""):
        if d.textlength(cta, font=term(44)) + lw + 140 <= W:
            break
    if cta:
        d.text((50, H - 68), cta, font=term(44), fill=s["cta"])
    d.text((W - 50 - lw, H - 64) if cta else ((W - lw) / 2, H - 64), link, font=f, fill=s["link"])

    if s["scan"]:                                       # CRT scanlines
        lines = Image.new("RGBA", img.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(lines)
        for yy in range(0, H, 4):
            sd.line((0, yy, W, yy), fill=(0, 0, 0, 55))
        img = Image.alpha_composite(img, lines)

    buf = io.BytesIO()
    img.convert("RGB").save(buf, "PNG")
    return buf.getvalue()
