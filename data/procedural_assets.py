import io
from pathlib import Path
from typing import Optional, Tuple
from PIL import Image, ImageDraw, ImageFont

from core.logging_config import get_logger

logger = get_logger(__name__)

SVG_SOVIET_EMBLEM = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
  <circle cx="60" cy="60" r="54" fill="#701814" stroke="#ba9442" stroke-width="3.5"/>
  <circle cx="60" cy="60" r="46" fill="none" stroke="#e6dabe" stroke-width="1.2" stroke-dasharray="3,2"/>
  <path d="M26 78 C20 55, 28 33, 45 24" fill="none" stroke="#ba9442" stroke-width="3" stroke-linecap="round"/>
  <path d="M94 78 C100 55, 92 33, 75 24" fill="none" stroke="#ba9442" stroke-width="3" stroke-linecap="round"/>
  <circle cx="30" cy="54" r="3" fill="#e0ac52"/>
  <circle cx="34" cy="41" r="3" fill="#e0ac52"/>
  <circle cx="90" cy="54" r="3" fill="#e0ac52"/>
  <circle cx="86" cy="41" r="3" fill="#e0ac52"/>
  <polygon points="60,26 67,46 88,46 71,58 77,78 60,66 43,78 49,58 32,46 53,46"
           fill="#e0ac52" stroke="#1c1611" stroke-width="1.8"/>
  <rect x="24" y="84" width="72" height="16" rx="2" fill="#9e221c" stroke="#ba9442" stroke-width="1.5"/>
  <text x="60" y="95" font-family="serif" font-size="9.5" font-weight="bold"
        fill="#e6dabe" text-anchor="middle" letter-spacing="1.2">МВД · 1986</text>
</svg>
"""

SVG_WAX_SEAL = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 140 140">
  <g transform="rotate(-9 70 70)">
    <circle cx="70" cy="70" r="62" fill="none" stroke="#8a201b" stroke-width="3.2" stroke-opacity="0.88"/>
    <circle cx="70" cy="70" r="55" fill="none" stroke="#8a201b" stroke-width="1.2" stroke-opacity="0.82"/>
    <circle cx="70" cy="70" r="38" fill="none" stroke="#8a201b" stroke-width="1.5" stroke-opacity="0.82"/>
    <text x="70" y="29" font-family="sans-serif" font-size="9" font-weight="bold"
          fill="#8a201b" fill-opacity="0.9" text-anchor="middle" letter-spacing="1">РОВД · ЗАРЯ-12</text>
    <text x="70" y="117" font-family="sans-serif" font-size="8.5" font-weight="bold"
          fill="#8a201b" fill-opacity="0.9" text-anchor="middle" letter-spacing="1">ДЕЛО № 14/86</text>
    <polygon points="70,48 75,61 89,61 78,69 82,82 70,74 58,82 62,69 51,61 65,61"
             fill="none" stroke="#8a201b" stroke-width="2" stroke-opacity="0.88"/>
    <text x="70" y="96" font-family="monospace" font-size="8.5" font-weight="bold"
          fill="#8a201b" fill-opacity="0.9" text-anchor="middle">УТВЕРЖДЕНО</text>
  </g>
</svg>
"""

SVG_DIVIDER = """
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 560 24">
  <line x1="10" y1="12" x2="255" y2="12" stroke="#801e19" stroke-width="2"/>
  <line x1="305" y1="12" x2="550" y2="12" stroke="#801e19" stroke-width="2"/>
  <line x1="30" y1="16" x2="245" y2="16" stroke="#584c3e" stroke-width="0.9"/>
  <line x1="315" y1="16" x2="530" y2="16" stroke="#584c3e" stroke-width="0.9"/>
  <polygon points="280,3 283,10 291,10 285,14 287,21 280,17 273,21 275,14 269,10 277,10"
           fill="#801e19"/>
</svg>
"""


def build_soviet_paper_bytes(width: int = 920, height: int = 580, tone: str = "paper") -> bytes:
    import numpy as np

    base = np.array([232, 217, 185], dtype=np.float32) if tone == "paper" else np.array([194, 170, 130], dtype=np.float32)
    rng = np.random.default_rng(1986 if tone == "paper" else 1934)
    grain = rng.integers(-6, 7, size=(height, width, 1), dtype=np.int16).astype(np.float32)

    yy = np.minimum(np.arange(height), height - 1 - np.arange(height))[:, None] / 52.0
    xx = np.minimum(np.arange(width), width - 1 - np.arange(width))[None, :] / 52.0
    vign = np.minimum(1.0, np.minimum(yy, xx))[:, :, None]
    darken = (1.0 - vign) * 26.0

    arr = np.empty((height, width, 4), dtype=np.float32)
    arr[:, :, :3] = base + grain - darken
    arr[:, :, 2] -= darken[:, :, 0] * 0.15
    arr[:, :, 3] = 255.0

    if tone == "paper":
        arr[68::34, 24:-24, 0] -= 10
        arr[68::34, 24:-24, 1] -= 8
        arr[68::34, 24:-24, 2] -= 4

    rgba = np.clip(arr, 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def build_oak_desk_bytes(width: int = 1280, height: int = 720) -> bytes:
    import numpy as np

    rng = np.random.default_rng(1979)
    y = np.linspace(0.0, 22.0, height)[:, None]
    x = np.linspace(0.0, 6.0, width)[None, :]
    ring = np.sin(y * 1.4 + np.sin(x * 1.9 + y * 0.12) * 2.1) * 5.5
    fine = rng.integers(-3, 4, size=(height, width), dtype=np.int16).astype(np.float32)

    arr = np.empty((height, width, 4), dtype=np.float32)
    arr[:, :, 0] = 44.0 + ring + fine
    arr[:, :, 1] = 31.0 + ring * 0.75 + fine * 0.8
    arr[:, :, 2] = 21.0 + ring * 0.45 + fine * 0.6
    arr[:, :, 3] = 255.0
    rgba = np.clip(arr, 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def build_baize_bytes(width: int = 1280, height: int = 240) -> bytes:
    import numpy as np

    rng = np.random.default_rng(1986)
    weave = rng.integers(-6, 7, size=(height, width), dtype=np.int16).astype(np.float32)
    yy = (np.arange(height) / max(1, height - 1))[:, None]
    shade = 0.85 + 0.20 * np.sin(yy * 3.14159)

    arr = np.empty((height, width, 4), dtype=np.float32)
    arr[:, :, 0] = (28.0 + weave * 0.6) * shade
    arr[:, :, 1] = (58.0 + weave) * shade
    arr[:, :, 2] = (40.0 + weave * 0.7) * shade
    arr[:, :, 3] = 255.0
    rgba = np.clip(arr, 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def build_lamp_vignette_bytes(width: int = 1280, height: int = 720) -> bytes:
    import numpy as np

    yy = (np.arange(height, dtype=np.float32)[:, None] - height * 0.44) / (height * 0.68)
    xx = (np.arange(width, dtype=np.float32)[None, :] - width * 0.48) / (width * 0.64)
    dist = np.sqrt(xx * xx + yy * yy)
    warmth = np.clip(1.0 - dist, 0.0, 1.0) ** 1.35

    arr = np.empty((height, width, 4), dtype=np.float32)
    arr[:, :, 0] = 15.0 + 48.0 * warmth
    arr[:, :, 1] = 15.0 + 42.0 * warmth
    arr[:, :, 2] = 11.0 + 21.0 * warmth
    arr[:, :, 3] = 255.0
    rgba = np.clip(arr, 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(rgba, mode="RGBA").save(buf, format="PNG")
    return buf.getvalue()


def build_window_fallback_bytes(width: int = 1280, height: int = 720) -> bytes:
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    wall = (48, 44, 36, 255)
    frame = (84, 58, 36, 255)
    trim = (128, 96, 56, 255)
    wx0, wy0, wx1, wy1 = 420, 175, 860, 565
    draw.rectangle((0, 0, width, wy0), fill=wall)
    draw.rectangle((0, wy1, width, height), fill=wall)
    draw.rectangle((0, wy0, wx0, wy1), fill=wall)
    draw.rectangle((wx1, wy0, width, wy1), fill=wall)
    draw.rectangle((wx0 - 16, wy0 - 16, wx1 + 16, wy1 + 16), outline=frame, width=16)
    draw.rectangle((wx0, wy0, wx1, wy1), outline=trim, width=3)
    draw.rectangle((wx0 - 34, wy1 - 6, wx1 + 34, wy1 + 22), fill=(72, 48, 30, 255), outline=trim, width=2)
    for gx in range(wx0 + 72, wx1, 72):
        draw.line((gx, wy0 + 18, gx, wy1 - 12), fill=(32, 30, 28, 210), width=4)
    draw.line((wx0 + 16, (wy0 + wy1) // 2 + 60, wx1 - 16, (wy0 + wy1) // 2 + 60), fill=(32, 30, 28, 210), width=4)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def build_fallback_card_bytes(
    font_dir: Path,
    width: int,
    height: int,
    fill_rgba: Tuple[int, int, int, int],
    border_rgba: Tuple[int, int, int, int] = (28, 22, 17, 255),
    label: str = "",
) -> bytes:
    img = Image.new("RGBA", (width, height), fill_rgba)
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, width - 1, height - 1), outline=border_rgba, width=4)
    draw.rectangle((6, 6, width - 7, height - 7), outline=(186, 148, 66, 180), width=2)
    if label:
        font = None
        for fname in ("PTSans-Bold.ttf", "PTSerif-Bold.ttf", "PTSansNarrow-Bold.ttf"):
            fpath = font_dir / fname
            if fpath.exists():
                try:
                    font = ImageFont.truetype(str(fpath), size=max(14, min(26, height // 8)))
                    break
                except Exception:
                    pass
        if font is None:
            font = ImageFont.load_default()
        luma = 0.299 * fill_rgba[0] + 0.587 * fill_rgba[1] + 0.114 * fill_rgba[2]
        text_col = (28, 22, 17, 255) if luma > 140 else (230, 218, 190, 255)
        draw.multiline_text((width // 2, height // 2), label, fill=text_col, font=font, anchor="mm", align="center")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def render_svg_to_png_bytes(svg_xml: str, out_w: int, out_h: int) -> Optional[bytes]:
    try:
        import cairosvg
        png_bytes = cairosvg.svg2png(
            bytestring=svg_xml.encode("utf-8"),
            output_width=out_w * 2,
            output_height=out_h * 2,
        )
        with Image.open(io.BytesIO(png_bytes)) as im:
            down = im.convert("RGBA").resize((out_w, out_h), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            down.save(buf, format="PNG")
            return buf.getvalue()
    except Exception as exc:
        logger.warning("SVG render fallback: %s", exc)
        return None
