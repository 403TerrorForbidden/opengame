"""
Процедурная генерация статического фона топографической карты совхоза (PIL).

Слой данных: только изображение; превращение в GPU-текстуру выполняет ui/map_overlay.
"""

import math
from collections.abc import Mapping, Sequence

from PIL import Image, ImageDraw

_GROUP_SYMBOLS = {
    "intelligentsia": "intel",
    "moonshiners": "moonshine",
    "cult": "cult",
}


def resolve_map_symbol(obj: dict) -> str:
    """Приводит объект карты к символу отрисовки: legacy-тип или фракция из group."""
    otype = obj.get("type", "house")
    if otype in ("house", "station", "intel", "moonshine", "cult"):
        return otype
    return _GROUP_SYMBOLS.get(obj.get("group", ""), otype)


def encode_png_bytes(img: Image.Image) -> bytes:
    """Кодирует PIL-изображение в PNG-байты (для передачи в ui без PIL-импорта)."""
    import io

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _draw_terrain_base(draw: ImageDraw.ImageDraw, w: int, h: int) -> None:
    """Сетка, река и лесные массивы фона карты."""
    grid_color = (200, 180, 140, 80)
    for gx in range(0, w, 110):
        draw.line([(gx, 0), (gx, h)], fill=grid_color, width=1)
    for gy in range(0, h, 90):
        draw.line([(0, gy), (w, gy)], fill=grid_color, width=1)

    river_pts = [
        (78, 520),
        (220, 470),
        (390, 405),
        (570, 345),
        (750, 270),
        (920, 195),
        (1100, 105),
    ]
    for i in range(len(river_pts) - 1):
        draw.line([river_pts[i], river_pts[i + 1]], fill=(116, 148, 156, 175), width=5)

    for cx_r, cy_r, rad in ((135, 435, 52), (600, 545, 58), (1035, 255, 54)):
        draw.ellipse(
            [cx_r - rad * 2, cy_r - rad * 1.4, cx_r + rad * 2, cy_r + rad * 1.4],
            outline=(90, 84, 70, 95),
            width=1,
        )
        draw.ellipse(
            [cx_r - rad * 2.8, cy_r - rad * 1.9, cx_r + rad * 2.8, cy_r + rad * 1.9],
            outline=(90, 84, 70, 65),
            width=1,
        )


def _draw_hq_star(draw: ImageDraw.ImageDraw, map_data: Mapping) -> None:
    """Штаб совхоза: лучи связи и красная звезда НКВД."""
    hq_raw = map_data.get("hq_pos", [640, 320])
    hq_x, hq_y = round(float(hq_raw[0])) - 40, round(float(hq_raw[1])) - 40
    for tx, ty in ((135, 435), (600, 565), (1035, 255)):
        draw.line([(hq_x, hq_y), (tx, ty)], fill=(90, 84, 70, 110), width=1)

    star_pts = []
    for i in range(10):
        angle = math.pi / 2 + i * math.pi / 5
        r = 13 if i % 2 == 0 else 6
        star_pts.append((hq_x + r * math.cos(angle), hq_y + r * math.sin(angle)))
    draw.polygon(star_pts, fill=(180, 40, 40, 255))
    draw.ellipse(
        [hq_x - 16, hq_y - 16, hq_x + 16, hq_y + 16], outline=(20, 20, 20, 255), width=1
    )


def _draw_object_symbol(
    draw: ImageDraw.ImageDraw,
    obj: dict,
    *,
    house_resident_map: Mapping[int, object],
    proven_cult_ids: set[str],
    palette: Mapping[str, tuple],
) -> None:
    """Один объект карты: цвет дома зависит от статуса проживающего жителя."""
    ox, oy = round(float(obj.get("x", 0))) - 40, round(float(obj.get("y", 0))) - 40
    otype = resolve_map_symbol(obj)
    if otype == "house":
        res = house_resident_map.get(id(obj))
        col = palette["ink"]
        if res:
            if res.player_tag == "cult" or res.char_id in proven_cult_ids:
                col = palette["stamp_red"]
            elif res.cleared_by_alibi or res.player_tag == "cleared":
                col = palette["baize"]
        draw.rectangle(
            [ox - 8, oy - 8, ox + 8, oy + 8],
            fill=col,
            outline=(220, 210, 180, 255),
            width=1,
        )
    elif otype == "station":
        draw.rectangle(
            [ox - 12, oy - 12, ox + 12, oy + 12],
            fill=(42, 68, 105, 255),
            outline=(20, 20, 20, 255),
            width=2,
        )
        draw.ellipse([ox - 4, oy - 4, ox + 4, oy + 4], fill=(235, 200, 110, 255))
    elif otype == "intel":
        pts = [(ox, oy + 10), (ox + 10, oy), (ox, oy - 10), (ox - 10, oy)]
        draw.polygon(pts, fill=(46, 98, 122), outline=(20, 20, 20, 255))
    elif otype == "moonshine":
        draw.ellipse(
            [ox - 8, oy - 8, ox + 8, oy + 8],
            fill=palette["gold"],
            outline=(20, 20, 20, 255),
        )
    elif otype == "cult":
        pts = [(ox, oy + 11), (ox + 10, oy - 8), (ox - 10, oy - 8)]
        draw.polygon(pts, fill=palette["red_dim"], outline=palette["gold"])


def build_map_background_image(
    *,
    map_data: Mapping,
    objects: Sequence[dict],
    house_resident_map: Mapping[int, object],
    proven_cult_ids: set[str],
    screen_w: int,
    screen_h: int,
    palette: Mapping[str, tuple],
) -> Image.Image | None:
    """Рисует статический фон карты: сетка, река, леса, дороги, звезда НКВД и объекты.

    palette — словарь цветов UI (передаётся вызывающим, чтобы data не зависела от ui).
    """
    w, h = screen_w - 80, screen_h - 110
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    _draw_terrain_base(draw, w, h)
    _draw_hq_star(draw, map_data)

    for o in objects:
        _draw_object_symbol(
            draw,
            o,
            house_resident_map=house_resident_map,
            proven_cult_ids=proven_cult_ids,
            palette=palette,
        )

    return img
