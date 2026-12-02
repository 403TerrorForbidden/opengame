import io
import textwrap
from pathlib import Path

try:
    from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont
except ImportError:  # pragma: no cover
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore
    ImageEnhance = None  # type: ignore
    ImageFilter = None  # type: ignore
    ImageFont = None  # type: ignore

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


def _encode_png(img: "Image.Image") -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def build_soviet_paper_image(width: int = 920, height: int = 580, tone: str = "paper") -> "Image.Image":
    """Архивная бумага/картон с волокном, лёгкой линейкой и старением краёв."""
    import numpy as np

    base = (
        np.array([234, 224, 184], dtype=np.float32)
        if tone == "paper"
        else np.array([204, 182, 136], dtype=np.float32)
    )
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
    return Image.fromarray(rgba, mode="RGBA")


def build_oak_desk_image(width: int = 1280, height: int = 720) -> "Image.Image":
    """Тёмный лакированный дуб стола дежурного/Совета с текстурой древесных волокон."""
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
    return Image.fromarray(rgba, mode="RGBA")


def build_baize_image(width: int = 1280, height: int = 240) -> "Image.Image":
    """Советское зелёное сукно столов заседаний и контуров."""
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
    return Image.fromarray(rgba, mode="RGBA")


def build_lamp_vignette_image(width: int = 1280, height: int = 720) -> "Image.Image":
    """Тёплый свет зелёно-янтарной настольной лампы по центру + глубокие тени по углам."""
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
    return Image.fromarray(rgba, mode="RGBA")


def build_window_fallback_image(width: int = 1280, height: int = 720) -> "Image.Image":
    """Процедурное окно дежурной части 1986 года, если props_ready/*.png отсутствуют."""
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
    draw.rectangle(
        (wx0 - 34, wy1 - 6, wx1 + 34, wy1 + 22), fill=(72, 48, 30, 255), outline=trim, width=2
    )
    for gx in range(wx0 + 72, wx1, 72):
        draw.line((gx, wy0 + 18, gx, wy1 - 12), fill=(32, 30, 28, 210), width=4)
    draw.line(
        (wx0 + 16, (wy0 + wy1) // 2 + 60, wx1 - 16, (wy0 + wy1) // 2 + 60),
        fill=(32, 30, 28, 210),
        width=4,
    )
    return img


def build_fallback_card_image(
    font_dir: Path,
    width: int,
    height: int,
    fill_rgba: tuple[int, int, int, int],
    border_rgba: tuple[int, int, int, int] = (28, 22, 17, 255),
    label: str = "",
) -> "Image.Image":
    """Заглушка для предметов стола или силуэта жителя при запуске без PNG-пака."""
    img = Image.new("RGBA", (width, height), fill_rgba)
    draw = ImageDraw.Draw(img)
    draw.rectangle((0, 0, width - 1, height - 1), outline=border_rgba, width=4)
    draw.rectangle((6, 6, width - 7, height - 7), outline=(186, 148, 66, 180), width=2)
    if label:
        font = None
        for fname in ("PTSans-Bold.ttf", "PTSerif-Bold.ttf", "PTSans-Regular.ttf"):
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
        draw.multiline_text(
            (width // 2, height // 2), label, fill=text_col, font=font, anchor="mm", align="center"
        )
    return img


def build_bullets_prop_image(
    count: int,
    font_dir: Path | None = None,
    width: int = 168,
    height: int = 112,
) -> "Image.Image":
    """Процедурная коробочка патронов 7.62 Наган + латунные патроны на столе."""
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    bx0, by0, bx1, by1 = 10, 16, 98, 92
    draw.rounded_rectangle((bx0 + 3, by0 + 4, bx1 + 3, by1 + 4), radius=4, fill=(14, 12, 10, 145))
    draw.rounded_rectangle(
        (bx0, by0, bx1, by1), radius=4, fill=(96, 98, 66, 255), outline=(42, 40, 28, 255), width=2
    )
    draw.rectangle(
        (bx0 + 6, by0 + 10, bx1 - 6, by1 - 10),
        fill=(224, 212, 168, 255),
        outline=(128, 30, 25, 255),
        width=1,
    )
    draw.rectangle((bx0 + 6, by0 + 10, bx1 - 6, by0 + 24), fill=(128, 30, 25, 255))

    font_sm = None
    font_lg = None
    if font_dir:
        for fname in ("PTSerif-Bold.ttf", "PTSans-Bold.ttf"):
            fp = font_dir / fname
            if fp.exists():
                try:
                    font_sm = ImageFont.truetype(str(fp), size=11)
                    font_lg = ImageFont.truetype(str(fp), size=16)
                    break
                except Exception:
                    pass
    if font_sm is None:
        font_sm = ImageFont.load_default()
        font_lg = font_sm

    draw.text(
        ((bx0 + bx1) // 2, by0 + 17),
        "7.62 НАГАН",
        fill=(234, 224, 184, 255),
        font=font_sm,
        anchor="mm",
    )
    draw.text(
        ((bx0 + bx1) // 2, by0 + 44),
        f"{max(0, int(count))} ШТ.",
        fill=(28, 22, 17, 255),
        font=font_lg,
        anchor="mm",
    )

    visible_shells = max(0, min(7, int(count)))
    for i in range(visible_shells):
        sx = 108 + (i % 4) * 14
        sy = 24 + (i // 4) * 40
        draw.rounded_rectangle((sx + 2, sy + 2, sx + 11, sy + 34), radius=2, fill=(14, 12, 10, 120))
        draw.rectangle(
            (sx, sy + 7, sx + 9, sy + 32),
            fill=(198, 158, 66, 255),
            outline=(88, 66, 26, 255),
            width=1,
        )
        draw.line((sx + 3, sy + 9, sx + 3, sy + 30), fill=(242, 214, 126, 220), width=1)
        draw.polygon([(sx + 1, sy + 7), (sx + 4.5, sy), (sx + 8, sy + 7)], fill=(156, 86, 48, 255))
        draw.rectangle(
            (sx - 1, sy + 30, sx + 10, sy + 33),
            fill=(172, 134, 52, 255),
            outline=(64, 48, 20, 255),
            width=1,
        )
    return img


def build_gunsmoke_puff_image(size: int = 128) -> "Image.Image":
    """Объёмный рваный клуб порохового дыма с зернистыми завитками."""
    import numpy as np

    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32)
    cx = (xx - size * 0.5) / (size * 0.44)
    cy = (yy - size * 0.5) / (size * 0.44)

    lobes = (
        (0.0, 0.0, 1.0, 0.92),
        (-0.26, -0.18, 0.68, 0.72),
        (0.28, -0.12, 0.64, 0.65),
        (-0.18, 0.28, 0.62, 0.60),
        (0.24, 0.24, 0.56, 0.55),
    )
    density = np.zeros((size, size), dtype=np.float32)
    for lx, ly, rad, weight in lobes:
        d = np.sqrt(((cx - lx) / rad) ** 2 + ((cy - ly) / rad) ** 2)
        density += np.clip(1.0 - d, 0.0, 1.0) ** 1.75 * weight

    ang = np.arctan2(cy, cx)
    curl = 0.84 + 0.16 * np.sin(ang * 5.0 + np.sqrt(cx * cx + cy * cy) * 4.5)
    rng = np.random.default_rng(198604)
    wisps = rng.uniform(0.86, 1.10, size=(size, size)).astype(np.float32)

    alpha = np.clip(density * curl * wisps * 195.0, 0, 225).astype(np.uint8)
    arr = np.empty((size, size, 4), dtype=np.uint8)
    arr[:, :, 0] = 224
    arr[:, :, 1] = 219
    arr[:, :, 2] = 208
    arr[:, :, 3] = alpha

    return Image.fromarray(arr, mode="RGBA").filter(ImageFilter.GaussianBlur(radius=2.2))


def build_gunsmoke_puff_bytes(size: int = 128) -> bytes:
    return _encode_png(build_gunsmoke_puff_image(size))


def _load_pt_font(font_dir: Path | None, size: int, monospace: bool = False):
    """TTF-шрифт высокого качества: печатная машина (PTMono) либо книжная серия PT."""
    if font_dir is not None:
        candidates = (
            ("PTMono-Regular.ttf", "PTSerif-Regular.ttf", "PTSans-Regular.ttf")
            if monospace
            else ("PTSerif-Regular.ttf", "PTMono-Regular.ttf", "PTSans-Regular.ttf")
        )
        for fname in candidates:
            fpath = Path(font_dir) / fname
            if fpath.exists():
                try:
                    return ImageFont.truetype(str(fpath), size=max(12, int(size)))
                except Exception:
                    pass
    try:
        return ImageFont.load_default(size=max(12, int(size)))
    except TypeError:
        return ImageFont.load_default()


def build_folded_note_image(size: int = 84) -> "Image.Image":
    """Сложенная вчетверо пожелтевшая записка — квадратик на столе следователя."""
    w = max(44, int(size))
    h = max(36, int(w * 0.84))
    img = Image.new("RGBA", (w + 10, h + 10), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle((7, 8, w + 6, h + 7), fill=(0, 0, 0, 60))
    body = (219, 199, 150, 255)
    edge = (122, 97, 58, 255)
    draw.rectangle((4, 4, w + 3, h + 3), fill=body, outline=edge, width=2)
    fold = (157, 130, 84, 190)
    draw.line((4 + (w + 3) // 2, 6, 4 + (w + 3) // 2, h + 1), fill=fold, width=2)
    draw.line((6, 4 + (h + 3) // 2, w + 1, 4 + (h + 3) // 2), fill=fold, width=2)
    draw.line((7, 4 + (h + 3) // 2, w, 4 + (h + 3) // 2), fill=(238, 223, 178, 180), width=1)
    corner = 15
    draw.polygon(
        [(w + 3, 4), (w + 3, 4 + corner), (w + 3 - corner, 4)],
        fill=(234, 218, 170, 255),
        outline=edge,
    )
    return img


def build_unfolded_note_image(
    text: str,
    font_dir: Path | None = None,
    width: int = 560,
    height: int = 430,
    scale: int = 2,
) -> "Image.Image":
    """Развёрнутая пожелтевшая записка с заломами сгибов и печатным текстом задачи.

    Рендерится в scale-кратном разрешении (суперсэмплинг), чтобы при выводе в size
    scale:1 текст оставался чётким при любом pixel ratio окна.
    """
    scale = max(1, min(4, int(scale)))
    W, H = width * scale, height * scale
    margin = 12 * scale
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle(
        (margin, margin, W - margin, H - margin),
        fill=(225, 205, 154, 255),
        outline=(118, 93, 56, 255),
        width=3 * scale,
    )
    for i in range(8):
        a = max(0, 34 - i * 4)
        draw.rectangle(
            (margin + i * scale, margin + i * scale, W - margin - i * scale, H - margin - i * scale),
            outline=(176, 146, 90, a),
            width=1,
        )
    cx, cy = W // 2, H // 2
    fold = (158, 132, 86, 150)
    draw.line((cx, margin + 3 * scale, cx, H - margin - 3 * scale), fill=fold, width=2 * scale)
    draw.line((margin + 3 * scale, cy, W - margin - 3 * scale, cy), fill=fold, width=2 * scale)
    draw.line(
        (cx + scale, margin + 3 * scale, cx + scale, H - margin - 3 * scale),
        fill=(240, 226, 182, 130),
        width=scale,
    )
    draw.line(
        (margin + 3 * scale, cy + scale, W - margin - 3 * scale, cy + scale),
        fill=(240, 226, 182, 130),
        width=scale,
    )

    if text:
        base_size = 21 * scale
        inner_w = W - 2 * margin - 64 * scale
        inner_h = H - 2 * margin - 48 * scale
        font = None
        wrapped = ""
        size = base_size
        while size >= 13 * scale:
            font = _load_pt_font(font_dir, size, monospace=True)
            avg_char_w = max(6, int(font.size * 0.6))
            chars_per_line = max(16, inner_w // avg_char_w)
            wrapped = "\n".join(textwrap.wrap(text, width=chars_per_line))
            n_lines = wrapped.count("\n") + 1
            line_h = int(font.size * 1.45)
            if n_lines * line_h <= inner_h:
                break
            size -= 2 * scale
        draw.multiline_text(
            (W // 2, cy),
            wrapped,
            fill=(54, 38, 25, 235),
            font=font,
            anchor="mm",
            align="center",
            spacing=int(font.size * 0.45),
        )
    if scale > 1:
        img = img.resize((width, height), Image.LANCZOS)
    return img


def build_contour_outline_image(
    pil_img: "Image.Image",
    color: tuple[int, int, int, int] = (232, 178, 84, 240),
    width: int = 4,
) -> "Image.Image":
    """Строит контурную обводку строго по альфа-силуэту предмета (без квадратной рамки)."""
    rgba = pil_img.convert("RGBA")
    pad = max(2, int(width) + 2)
    canvas_w = rgba.width + pad * 2
    canvas_h = rgba.height + pad * 2

    alpha_padded = Image.new("L", (canvas_w, canvas_h), 0)
    alpha_padded.paste(rgba.getchannel("A"), (pad, pad))

    mask = alpha_padded.point(lambda a: 255 if a > 20 else 0)
    ksize = max(3, int(width) * 2 + 1)
    if ksize % 2 == 0:
        ksize += 1
    outer = mask.filter(ImageFilter.MaxFilter(ksize))
    inner = mask.filter(ImageFilter.MaxFilter(3)) if width >= 4 else mask

    import numpy as np

    out_arr = np.asarray(outer, dtype=np.int16)
    in_arr = np.asarray(inner, dtype=np.int16)
    ring = np.clip(out_arr - in_arr, 0, 255).astype(np.uint8)
    ring_img = Image.fromarray(ring, mode="L").filter(ImageFilter.GaussianBlur(radius=0.8))

    ring_alpha = (
        (np.asarray(ring_img, dtype=np.float32) * (color[3] / 255.0)).clip(0, 255).astype(np.uint8)
    )
    out_rgba = Image.new("RGBA", (canvas_w, canvas_h), (color[0], color[1], color[2], 0))
    out_rgba.putalpha(Image.fromarray(ring_alpha, mode="L"))
    return out_rgba


def process_portrait_image(
    pil_img: "Image.Image",
    crop_bottom: float = 0.0,
    flip_x: bool = False,
    brightness: float = 1.0,
) -> "Image.Image":
    """Кадрирование снизу, зеркалирование и коррекция яркости портрета жителя для зала суда."""
    img = pil_img.convert("RGBA")
    w, h = img.size
    if crop_bottom > 0.01:
        img = img.crop((0, 0, w, max(20, int(h * (1.0 - crop_bottom)))))
    if flip_x:
        img = img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    if abs(brightness - 1.0) > 0.02:
        r, g, b, a = img.split()
        rgb = ImageEnhance.Brightness(Image.merge("RGB", (r, g, b))).enhance(brightness)
        rr, gg, bb = rgb.split()
        img = Image.merge("RGBA", (rr, gg, bb, a))
    return img


def render_svg_image(svg_xml: str, out_w: int, out_h: int) -> "Image.Image | None":
    """Рендер SVG в PIL-изображение (resvg, 2x DPI с последующим даунскейлом)."""
    try:
        import resvg_py

        png_bytes = resvg_py.svg_to_bytes(
            svg_string=svg_xml,
            width=out_w * 2,
            height=out_h * 2,
        )
        with Image.open(io.BytesIO(png_bytes)) as im:
            return im.convert("RGBA").resize((out_w, out_h), Image.Resampling.LANCZOS)
    except Exception as exc:
        logger.warning("SVG render fallback: %s", exc)
        return None
