"""Графические примитивы в духе Papers, Please (СССР 1986): бланки, папки, приборы, иконки и безопасный рендер текстур."""

from __future__ import annotations

import logging
import math

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.crisp_text import CrispText, measure_text_width
from ui.theme.tokens import line_step_for
from ui.widgets.palette import FONT_HEADER, FONT_MONO, PALETTE

_LOG = logging.getLogger(__name__)
_TEXTURE_DRAW_ERRORS_LOGGED: set[str] = set()
_TAG_TEXT_CACHE: dict[tuple, CrispText] = {}


def _get_tag_text(text, text_color, font_name, font_size, bold):
    font_key = tuple(font_name) if isinstance(font_name, list) else font_name
    key = (text, tuple(text_color), font_key, font_size, bold)
    txt = _TAG_TEXT_CACHE.get(key)
    if txt is None:
        if len(_TAG_TEXT_CACHE) >= 128:
            _TAG_TEXT_CACHE.pop(next(iter(_TAG_TEXT_CACHE)))
        txt = CrispText(
            text,
            0,
            0,
            text_color,
            font_size,
            anchor_x="center",
            anchor_y="center",
            bold=bold,
            font_name=font_name,
        )
        _TAG_TEXT_CACHE[key] = txt
    return txt


def draw_texture_safe(tex, cx: float, cy: float, w: float, h: float) -> bool:
    """Безопасная отрисовка текстуры в Arcade 2/3 без неподдерживаемых kwargs.

    Ошибки НЕ проглатываются молча — каждая уникальная ошибка логируется один раз.
    """
    if arcade is None or tex is None:
        return False
    iw = max(1.0, float(w))
    ih = max(1.0, float(h))
    try:
        arcade.draw_texture_rect(tex, arcade.XYWH(cx, cy, iw, ih))
        return True
    except Exception as exc:  # pragma: no cover
        sig = f"{type(exc).__name__}:{exc}"
        if sig not in _TEXTURE_DRAW_ERRORS_LOGGED:
            _TEXTURE_DRAW_ERRORS_LOGGED.add(sig)
            _LOG.warning("draw_texture_safe failed: %s", sig)
        return False


def draw_hairline(
    x0: float,
    y0: float,
    x1: float,
    y1: float,
    color: tuple | None = None,
    width: float = 1.0,
) -> None:
    """Тонкая разделительная черта вместо лишних рамок вокруг каждой строки."""
    if arcade is None:
        return
    col = color or PALETTE["paper_rule"]
    arcade.draw_line(round(x0), round(y0), round(x1), round(y1), col, width)


def draw_star(cx: float, cy: float, radius: float, color: tuple) -> None:
    if arcade is None:
        return
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rad = radius if i % 2 == 0 else radius * 0.42
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    arcade.draw_polygon_filled(pts, color)


def draw_icon_square(cx: float, cy: float, radius: float, color: tuple) -> None:
    if arcade is None:
        return
    r = max(2.0, float(radius))
    arcade.draw_lrbt_rectangle_filled(cx - r, cx + r, cy - r, cy + r, color)


def draw_icon_diamond(cx: float, cy: float, radius: float, color: tuple) -> None:
    if arcade is None:
        return
    r = max(2.0, float(radius))
    arcade.draw_polygon_filled([(cx, cy + r), (cx + r, cy), (cx, cy - r), (cx - r, cy)], color)


def draw_icon_circle(cx: float, cy: float, radius: float, color: tuple) -> None:
    if arcade is None:
        return
    arcade.draw_circle_filled(round(cx), round(cy), max(2.0, float(radius)), color)


def draw_icon_triangle(cx: float, cy: float, radius: float, color: tuple) -> None:
    if arcade is None:
        return
    r = max(2.0, float(radius))
    arcade.draw_polygon_filled(
        [(cx, cy + r), (cx + r * 0.95, cy - r * 0.8), (cx - r * 0.95, cy - r * 0.8)],
        color,
    )


def draw_icon_cross(cx: float, cy: float, radius: float, color: tuple, width: float = 2.0) -> None:
    if arcade is None:
        return
    r = max(2.0, float(radius))
    arcade.draw_line(cx - r, cy - r, cx + r, cy + r, color, width)
    arcade.draw_line(cx - r, cy + r, cx + r, cy - r, color, width)


def draw_icon_check(cx: float, cy: float, radius: float, color: tuple, width: float = 2.0) -> None:
    if arcade is None:
        return
    r = max(3.0, float(radius))
    arcade.draw_line(cx - r, cy, cx - r * 0.25, cy - r * 0.72, color, width)
    arcade.draw_line(cx - r * 0.25, cy - r * 0.72, cx + r, cy + r * 0.75, color, width)


def draw_icon_arrow(
    cx: float,
    cy: float,
    radius: float,
    direction: str,
    color: tuple,
    width: float = 2.0,
) -> None:
    """Чёткая векторная стрелка без Unicode-глифов."""
    if arcade is None:
        return
    r = max(3.0, float(radius))
    if direction == "left":
        arcade.draw_line(cx + r * 0.65, cy, cx - r * 0.65, cy, color, width)
        arcade.draw_line(cx - r * 0.65, cy, cx - r * 0.05, cy + r * 0.55, color, width)
        arcade.draw_line(cx - r * 0.65, cy, cx - r * 0.05, cy - r * 0.55, color, width)
    elif direction == "right":
        arcade.draw_line(cx - r * 0.65, cy, cx + r * 0.65, cy, color, width)
        arcade.draw_line(cx + r * 0.65, cy, cx + r * 0.05, cy + r * 0.55, color, width)
        arcade.draw_line(cx + r * 0.65, cy, cx + r * 0.05, cy - r * 0.55, color, width)
    elif direction == "up":
        arcade.draw_line(cx, cy - r * 0.65, cx, cy + r * 0.65, color, width)
        arcade.draw_line(cx, cy + r * 0.65, cx - r * 0.55, cy + r * 0.05, color, width)
        arcade.draw_line(cx, cy + r * 0.65, cx + r * 0.55, cy + r * 0.05, color, width)
    else:
        arcade.draw_line(cx, cy + r * 0.65, cx, cy - r * 0.65, color, width)
        arcade.draw_line(cx, cy - r * 0.65, cx - r * 0.55, cy - r * 0.05, color, width)
        arcade.draw_line(cx, cy - r * 0.65, cx + r * 0.55, cy - r * 0.05, color, width)


def draw_stamp_oval(cx: float, cy: float, rx: float, ry: float, color: tuple) -> None:
    if arcade is None:
        return
    arcade.draw_ellipse_outline(round(cx), round(cy), rx * 2, ry * 2, color, 2)
    arcade.draw_ellipse_outline(round(cx), round(cy), rx * 1.82, ry * 1.82, color, 1)


def draw_stamp_rect(
    x: float,
    y: float,
    w: float,
    h: float,
    color: tuple,
    *,
    fill: tuple | None = None,
) -> None:
    """Двойная рамка советского резинового штампа."""
    if arcade is None:
        return
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    if fill is not None:
        arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, fill)
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, color, 2)
    arcade.draw_lrbt_rectangle_outline(ix + 3, ix + iw - 3, iy + 3, iy + ih - 3, color, 1)


def draw_measured_tag(
    text: str,
    right_x: float,
    center_y: float,
    *,
    bg_color: tuple,
    text_color: tuple,
    border_color: tuple | None = None,
    font_name: tuple = FONT_MONO,
    font_size: int = 10,
    pad_x: int = 8,
    height: int = 18,
    bold: bool = True,
) -> float:
    """Рисует компактную бумажную бирку шириной СТРОГО по measure_text_width.

    Возвращает вычисленную ширину бирки.
    """
    if not text or arcade is None:
        return 0.0
    tw = measure_text_width(text, font_name=font_name, font_size=font_size, bold=bold)
    pw = round(tw + pad_x * 2)
    x0 = round(right_x - pw)
    y0 = round(center_y - height / 2)
    arcade.draw_lrbt_rectangle_filled(x0, x0 + pw, y0, y0 + height, bg_color)
    if border_color is not None:
        arcade.draw_lrbt_rectangle_outline(x0, x0 + pw, y0, y0 + height, border_color, 1)
    tag_txt = _get_tag_text(text, text_color, font_name, font_size, bold)
    tag_txt.x = x0 + pw * 0.5
    tag_txt.y = center_y
    tag_txt.draw()
    return float(pw)


def draw_dossier_panel(
    x: float,
    y: float,
    w: float,
    h: float,
    title_bar: bool = False,
    ruled: bool = False,
    margin_line: bool = False,
    border_color: tuple | None = None,
    rule_font_size: int = 13,
) -> None:
    """Архивный бланк 1986 года: плотная тёплая бумага, чёткая тень, без лишнего шума."""
    if arcade is None:
        return
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    brd = border_color or PALETTE["folder_dark"]
    arcade.draw_lrbt_rectangle_filled(
        ix + 3, ix + iw + 3, iy - 3, iy + ih - 3, (*PALETTE["shadow"], 150)
    )
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (*PALETTE["paper"], 254))
    arcade.draw_lrbt_rectangle_outline(
        ix + 1, ix + iw - 1, iy + 1, iy + ih - 1, (*PALETTE["paper_dark"], 180), 1
    )
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, brd, 2)
    if ruled and ih > 96:
        step = line_step_for(rule_font_size)
        top_limit = iy + ih - (42 if title_bar else 18)
        ry = top_limit - step
        while ry > iy + 18:
            arcade.draw_line(ix + 16, ry, ix + iw - 16, ry, (*PALETTE["paper_rule"], 72), 1)
            ry -= step
    if margin_line and iw > 100:
        arcade.draw_line(
            ix + 24,
            iy + 8,
            ix + 24,
            iy + ih - (38 if title_bar else 8),
            (*PALETTE["margin_red"], 115),
            1,
        )
    if title_bar:
        arcade.draw_lrbt_rectangle_filled(
            ix + 2, ix + iw - 2, iy + ih - 36, iy + ih - 2, PALETTE["paper_dark"]
        )
        arcade.draw_line(ix + 2, iy + ih - 36, ix + iw - 2, iy + ih - 36, brd, 1)


def draw_binder_spread(
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    spine_ratio: float = 0.44,
    header_h: int = 44,
    show_rings: bool = True,
) -> tuple[int, int, int]:
    """Раскрытая папка-скоросшиватель (Papers, Please): левая и правая страницы без вложенных коробок.

    Возвращает `(spine_x, page_bottom, page_top)`.
    """
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    spine_x = ix + round(iw * spine_ratio)
    page_top = iy + ih - header_h
    page_bottom = iy + 14

    if arcade is None:
        return spine_x, page_bottom, page_top

    # Картонная обложка и тень на столе
    arcade.draw_lrbt_rectangle_filled(
        ix + 5, ix + iw + 5, iy - 5, iy + ih - 5, (*PALETTE["shadow"], 180)
    )
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, PALETTE["folder"])
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["folder_dark"], 2)

    # Левая чуть более старая страница и правая более светлая страница
    px0, px1 = ix + 12, ix + iw - 12
    arcade.draw_lrbt_rectangle_filled(px0, spine_x, page_bottom, page_top, PALETTE["paper_aged"])
    arcade.draw_lrbt_rectangle_filled(spine_x, px1, page_bottom, page_top, PALETTE["paper_soft"])
    arcade.draw_lrbt_rectangle_outline(px0, px1, page_bottom, page_top, PALETTE["folder_dark"], 1)

    # Тень и шов корешка
    arcade.draw_lrbt_rectangle_filled(
        spine_x - 10, spine_x, page_bottom, page_top, (*PALETTE["folder_dark"], 34)
    )
    arcade.draw_lrbt_rectangle_filled(
        spine_x, spine_x + 8, page_bottom, page_top, (*PALETTE["shadow"], 22)
    )
    arcade.draw_line(spine_x, page_bottom, spine_x, page_top, PALETTE["folder_dark"], 2)

    # Металлические скобы/кольца переплёта
    if show_rings and (page_top - page_bottom) > 220:
        for frac in (0.18, 0.40, 0.62, 0.84):
            ry = round(page_bottom + (page_top - page_bottom) * frac)
            arcade.draw_circle_filled(spine_x - 12, ry, 4, PALETTE["bakelite"])
            arcade.draw_circle_filled(spine_x + 12, ry, 4, PALETTE["bakelite"])
            arcade.draw_line(spine_x - 12, ry, spine_x + 12, ry, PALETTE["slate_border"], 2)

    return spine_x, page_bottom, page_top


def draw_card(
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: tuple | None = None,
    border: tuple | None = None,
    border_width: int = 1,
    shadow: bool = True,
) -> None:
    """Бумажная или суконная карточка."""
    if arcade is None:
        return
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    bg = fill or PALETTE["paper_soft"]
    brd = border or PALETTE["photo_border"]
    if shadow:
        arcade.draw_lrbt_rectangle_filled(
            ix + 2, ix + iw + 2, iy - 2, iy + ih - 2, (*PALETTE["shadow"], 100)
        )
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, bg)
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, brd, border_width)


def draw_badge(
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    fill: tuple,
    border: tuple | None = None,
) -> None:
    """Компактная бумажная метка."""
    if arcade is None:
        return
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, fill)
    if border is not None:
        arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, border, 1)


def draw_folder_with_tabs(
    x: float,
    y: float,
    w: float,
    h: float,
    tabs: list[tuple[int, int, str, bool]],
    tab_h: int = 28,
    ruled: bool = False,
    rule_font_size: int = 13,
) -> None:
    """Картонная папка-скоросшиватель с выступающими ярлыками сверху."""
    if arcade is None:
        return
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    brd = PALETTE["folder_dark"]
    top_y = iy + ih

    for tx, tw, _lbl, is_active in tabs:
        if is_active:
            continue
        rtx, rtw = round(tx), round(tw)
        poly = [
            (rtx, top_y - 1),
            (rtx + 5, top_y + tab_h),
            (rtx + rtw - 5, top_y + tab_h),
            (rtx + rtw, top_y - 1),
        ]
        arcade.draw_polygon_filled(poly, PALETTE["paper_dark"])
        arcade.draw_line(rtx, top_y, rtx + 5, top_y + tab_h, brd, 1)
        arcade.draw_line(rtx + 5, top_y + tab_h, rtx + rtw - 5, top_y + tab_h, brd, 1)
        arcade.draw_line(rtx + rtw - 5, top_y + tab_h, rtx + rtw, top_y, brd, 1)

    arcade.draw_lrbt_rectangle_filled(
        ix + 3, ix + iw + 3, iy - 3, top_y - 3, (*PALETTE["shadow"], 150)
    )
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, top_y, (*PALETTE["paper"], 254))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, top_y, brd, 2)
    if ruled and ih > 96:
        step = line_step_for(rule_font_size)
        ry = top_y - step - 6
        while ry > iy + 18:
            arcade.draw_line(ix + 16, ry, ix + iw - 16, ry, (*PALETTE["paper_rule"], 60), 1)
            ry -= step

    for tx, tw, _lbl, is_active in tabs:
        if not is_active:
            continue
        rtx, rtw = round(tx), round(tw)
        poly = [
            (rtx, top_y - 2),
            (rtx + 5, top_y + tab_h + 2),
            (rtx + rtw - 5, top_y + tab_h + 2),
            (rtx + rtw, top_y - 2),
        ]
        arcade.draw_polygon_filled(poly, (*PALETTE["paper"], 254))
        arcade.draw_line(rtx, top_y, rtx + 5, top_y + tab_h + 2, brd, 2)
        arcade.draw_line(rtx + 5, top_y + tab_h + 2, rtx + rtw - 5, top_y + tab_h + 2, brd, 2)
        arcade.draw_line(rtx + rtw - 5, top_y + tab_h + 2, rtx + rtw, top_y, brd, 2)
        arcade.draw_line(
            rtx + 8, top_y + tab_h - 1, rtx + rtw - 8, top_y + tab_h - 1, PALETTE["stamp_red"], 2
        )


def draw_paper_slip(x: float, y: float, w: float, h: float, title_bar: bool = True) -> None:
    """Отрывной талон / листок с зубчатым нижним краем."""
    if arcade is None:
        return
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(
        ix + 2, ix + iw + 2, iy - 2, iy + ih - 2, (*PALETTE["shadow"], 125)
    )
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy + 6, iy + ih, (*PALETTE["paper_soft"], 254))
    step = 12
    tx = ix
    while tx < ix + iw:
        nx = min(ix + iw, tx + step)
        mid = (tx + nx) // 2
        arcade.draw_triangle_filled(tx, iy + 6, nx, iy + 6, mid, iy, (*PALETTE["paper_soft"], 254))
        tx = nx
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy + 6, iy + ih, PALETTE["folder_dark"], 1)
    if title_bar:
        arcade.draw_lrbt_rectangle_filled(
            ix + 1, ix + iw - 1, iy + ih - 32, iy + ih - 1, PALETTE["paper_dark"]
        )
        arcade.draw_line(ix + 1, iy + ih - 32, ix + iw - 1, iy + ih - 32, PALETTE["red_dim"], 1)


def draw_bakelite_casing(x: float, y: float, w: float, h: float, screen_h: int = 0) -> None:
    """Тяжёлый бакелитовый корпус советского прибора с латунными винтами."""
    if arcade is None:
        return
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(
        ix + 5, ix + iw + 5, iy - 5, iy + ih - 5, (*PALETTE["shadow"], 190)
    )
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, PALETTE["bakelite"])
    arcade.draw_line(ix, iy + ih, ix + iw, iy + ih, PALETTE["bakelite_hi"], 2)
    arcade.draw_line(ix, iy, ix, iy + ih, PALETTE["bakelite_hi"], 2)
    arcade.draw_line(ix, iy, ix + iw, iy, (12, 10, 8), 2)
    arcade.draw_line(ix + iw, iy, ix + iw, iy + ih, (12, 10, 8), 2)
    arcade.draw_lrbt_rectangle_outline(ix + 6, ix + iw - 6, iy + 6, iy + ih - 6, (74, 66, 54), 1)
    for rx, ry in (
        (ix + 16, iy + 16),
        (ix + iw - 16, iy + 16),
        (ix + 16, iy + ih - 16),
        (ix + iw - 16, iy + ih - 16),
    ):
        arcade.draw_circle_filled(rx, ry, 5, PALETTE["gold"])
        arcade.draw_circle_outline(rx, ry, 5, PALETTE["ink"], 1)
        arcade.draw_line(rx - 3, ry, rx + 3, ry, PALETTE["ink"], 1)
    if screen_h > 0:
        sy0 = iy + ih - 16 - screen_h
        sy1 = iy + ih - 16
        arcade.draw_lrbt_rectangle_filled(ix + 24, ix + iw - 24, sy0, sy1, PALETTE["vfd_bg"])
        arcade.draw_lrbt_rectangle_outline(
            ix + 24, ix + iw - 24, sy0, sy1, PALETTE["amber_dial"], 1
        )


def draw_ledger_panel(x: float, y: float, w: float, h: float, title_bar: bool = True) -> None:
    """Тёмная приборная панель дежурного поста (оливковый металл и латунь)."""
    if arcade is None:
        return
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (*PALETTE["slate_dark"], 244))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["slate_border"], 1)
    if title_bar:
        arcade.draw_lrbt_rectangle_filled(
            ix + 1, ix + iw - 1, iy + ih - 30, iy + ih - 1, (36, 38, 33, 248)
        )
        arcade.draw_line(ix + 1, iy + ih - 30, ix + iw - 1, iy + ih - 30, PALETTE["red_dim"], 1)


def draw_token_dots(
    x: float,
    y: float,
    count: int,
    max_count: int,
    *,
    radius: float = 5.0,
    gap: float = 16.0,
    filled_color: tuple | None = None,
    empty_color: tuple | None = None,
) -> None:
    """Ряд сургучных жетонов оставшихся вопросов."""
    if arcade is None:
        return
    fc = filled_color or PALETTE["stamp_red"]
    ec = empty_color or PALETTE["folder_dark"]
    for i in range(max(0, int(max_count))):
        cx = round(x + i * gap)
        cy = round(y)
        if i < count:
            arcade.draw_circle_filled(cx, cy, radius, fc)
            arcade.draw_circle_outline(cx, cy, radius, PALETTE["ink"], 1)
        else:
            arcade.draw_circle_outline(cx, cy, radius, ec, 1.5)


_CALENDAR_CACHE: dict[tuple[int, int, int], tuple[CrispText, CrispText, CrispText]] = {}


def draw_soviet_calendar(x: float, y: float, day: int) -> None:
    """Советский отрывной календарь (ОКТЯБРЬ 1986)."""
    if arcade is None:
        return
    ix, iy = round(x), round(y)
    w, h = 88, 88
    arcade.draw_lrbt_rectangle_filled(
        ix + 2, ix + w + 2, iy - 2, iy + h - 2, (*PALETTE["shadow"], 150)
    )
    arcade.draw_lrbt_rectangle_filled(ix, ix + w, iy, iy + h, PALETTE["paper_soft"])
    arcade.draw_lrbt_rectangle_filled(ix, ix + w, iy + h - 22, iy + h, PALETTE["banner_red"])
    arcade.draw_lrbt_rectangle_outline(ix, ix + w, iy, iy + h, PALETTE["ink"], 1)
    arcade.draw_circle_filled(ix + 18, iy + h - 6, 3, PALETTE["gold"])
    arcade.draw_circle_filled(ix + w - 18, iy + h - 6, 3, PALETTE["gold"])

    key = (ix, iy, int(day))
    cached = _CALENDAR_CACHE.get(key)
    if cached is None:
        date_num = min(31, 11 + max(1, day))
        weekday = ("воскресенье", "понедельник", "вторник", "среда", "четверг", "пятница", "суббота")[
            (date_num + 2) % 7
        ]
        t_month = CrispText(
            "ОКТЯБРЬ",
            ix + w // 2,
            iy + h - 11,
            PALETTE["paper"],
            12,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        t_num = CrispText(
            str(date_num),
            ix + w // 2,
            iy + 40,
            PALETTE["ink"],
            26,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        t_sub = CrispText(
            weekday,
            ix + w // 2,
            iy + 12,
            PALETTE["ink_soft"],
            9,
            width=w - 6,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        cached = (t_month, t_num, t_sub)
        _CALENDAR_CACHE[key] = cached
    for t in cached:
        t.draw()


def draw_ritual_gauge(
    x: float, y: float, w: float, h: float, progress: int, max_val: int = 100
) -> None:
    if arcade is None:
        return
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (26, 22, 18))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["gold"], 1)
    frac = max(0.0, min(1.0, progress / max(1, max_val)))
    fill_col = (
        PALETTE["baize_hover"]
        if progress < 35
        else (PALETTE["gold"] if progress < 70 else PALETTE["stamp_red"])
    )
    if frac > 0:
        arcade.draw_lrbt_rectangle_filled(
            ix + 2, ix + 2 + round((iw - 4) * frac), iy + 2, iy + ih - 2, fill_col
        )


def draw_trust_bar(x: float, y: float, w: float, h: float, relation: int) -> None:
    """Шкала доверия (-100..+100)."""
    if arcade is None:
        return
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (206, 194, 162))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["folder_dark"], 1)
    norm = max(0.0, min(1.0, (relation + 100.0) / 200.0))
    fill_col = (
        PALETTE["stamp_red"]
        if relation < -10
        else (PALETTE["warn_amber"] if relation < 35 else PALETTE["ok_green"])
    )
    arcade.draw_lrbt_rectangle_filled(
        ix + 1, ix + 1 + round((iw - 2) * norm), iy + 1, iy + ih - 1, fill_col
    )
    mid_x = ix + iw // 2
    arcade.draw_line(mid_x, iy, mid_x, iy + ih, PALETTE["ink_soft"], 1)


def draw_composure_bar(
    x: float, y: float, w: float, h: float, composure: int, nerve_state: str = "calm"
) -> None:
    """Шкала самообладания (0..100)."""
    if arcade is None:
        return
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (206, 194, 162))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["folder_dark"], 1)
    norm = max(0.0, min(1.0, composure / 100.0))
    if nerve_state == "cracked" or composure < 25:
        fill_col = PALETTE["stamp_red"]
    elif nerve_state == "shaken" or composure < 50:
        fill_col = (204, 112, 42)
    elif nerve_state == "tense" or composure < 75:
        fill_col = PALETTE["warn_amber"]
    else:
        fill_col = PALETTE["ok_green"]
    if norm > 0:
        arcade.draw_lrbt_rectangle_filled(
            ix + 1, ix + 1 + round((iw - 2) * norm), iy + 1, iy + ih - 1, fill_col
        )
