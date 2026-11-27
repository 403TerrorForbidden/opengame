"""Графические примитивы советских бланков, папок с ярлычками, календаря и шкал."""

import math

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.crisp_text import CrispText
from ui.widgets.palette import FONT_HEADER, FONT_MONO, PALETTE


def draw_star(cx: float, cy: float, radius: float, color: tuple) -> None:
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rad = radius if i % 2 == 0 else radius * 0.42
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    arcade.draw_polygon_filled(pts, color)


def draw_stamp_oval(cx: float, cy: float, rx: float, ry: float, color: tuple) -> None:
    arcade.draw_ellipse_outline(round(cx), round(cy), rx * 2, ry * 2, color, 2)
    arcade.draw_ellipse_outline(round(cx), round(cy), rx * 1.82, ry * 1.82, color, 1)


def draw_dossier_panel(
    x: float,
    y: float,
    w: float,
    h: float,
    title_bar: bool = False,
    ruled: bool = False,
    margin_line: bool = False,
    border_color: tuple | None = None,
) -> None:
    """Состаренный советский бланк / картонная папка 1986 г.: пожелтевшая бумага, тёмно-коричневая рамка и лёгкая тень."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    brd = border_color or PALETTE["folder_dark"]
    arcade.draw_lrbt_rectangle_filled(
        ix + 3, ix + iw + 3, iy - 3, iy + ih - 3, (*PALETTE["shadow"], 155)
    )
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (*PALETTE["paper"], 252))
    arcade.draw_lrbt_rectangle_outline(
        ix + 2, ix + iw - 2, iy + 2, iy + ih - 2, (*PALETTE["paper_dark"], 185), 3
    )
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, brd, 2)
    arcade.draw_lrbt_rectangle_outline(
        ix + 6, ix + iw - 6, iy + 6, iy + ih - 6, (*PALETTE["ink_soft"], 120), 1
    )
    if ruled and ih > 90:
        top_limit = iy + ih - (42 if title_bar else 18)
        ry = top_limit - 28
        while ry > iy + 18:
            arcade.draw_line(ix + 14, ry, ix + iw - 14, ry, (*PALETTE["paper_rule"], 78), 1)
            ry -= 28
    if margin_line and iw > 80:
        arcade.draw_line(
            ix + 26,
            iy + 8,
            ix + 26,
            iy + ih - (38 if title_bar else 8),
            (*PALETTE["margin_red"], 135),
            1,
        )
    if title_bar:
        arcade.draw_lrbt_rectangle_filled(
            ix + 2, ix + iw - 2, iy + ih - 34, iy + ih - 2, PALETTE["paper_dark"]
        )
        arcade.draw_line(ix + 8, iy + ih - 34, ix + iw - 8, iy + ih - 34, brd, 2)


def draw_folder_with_tabs(
    x: float,
    y: float,
    w: float,
    h: float,
    tabs: list[tuple[int, int, str, bool]],
    tab_h: int = 28,
    ruled: bool = True,
) -> None:
    """Бумажная папка-скоросшиватель с выступающими ярлычками вкладок сверху."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    brd = PALETTE["folder_dark"]
    top_y = iy + ih

    for tx, tw, _lbl, is_active in tabs:
        if is_active:
            continue
        rtx, rtw = round(tx), round(tw)
        poly = [
            (rtx, top_y - 1),
            (rtx + 6, top_y + tab_h),
            (rtx + rtw - 6, top_y + tab_h),
            (rtx + rtw, top_y - 1),
        ]
        arcade.draw_polygon_filled(poly, PALETTE["paper_dark"])
        arcade.draw_line(rtx, top_y, rtx + 6, top_y + tab_h, brd, 2)
        arcade.draw_line(rtx + 6, top_y + tab_h, rtx + rtw - 6, top_y + tab_h, brd, 2)
        arcade.draw_line(rtx + rtw - 6, top_y + tab_h, rtx + rtw, top_y, brd, 2)

    arcade.draw_lrbt_rectangle_filled(
        ix + 3, ix + iw + 3, iy - 3, top_y - 3, (*PALETTE["shadow"], 155)
    )
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, top_y, (*PALETTE["paper"], 254))
    arcade.draw_lrbt_rectangle_outline(
        ix + 2, ix + iw - 2, iy + 2, top_y - 2, (*PALETTE["paper_dark"], 180), 3
    )
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, top_y, brd, 2)
    arcade.draw_lrbt_rectangle_outline(
        ix + 7, ix + iw - 7, iy + 7, top_y - 7, (*PALETTE["ink_soft"], 115), 1
    )
    if ruled and ih > 90:
        ry = top_y - 30
        while ry > iy + 18:
            arcade.draw_line(ix + 16, ry, ix + iw - 16, ry, (*PALETTE["paper_rule"], 72), 1)
            ry -= 26

    for tx, tw, _lbl, is_active in tabs:
        if not is_active:
            continue
        rtx, rtw = round(tx), round(tw)
        poly = [
            (rtx, top_y - 3),
            (rtx + 6, top_y + tab_h + 2),
            (rtx + rtw - 6, top_y + tab_h + 2),
            (rtx + rtw, top_y - 3),
        ]
        arcade.draw_polygon_filled(poly, (*PALETTE["paper"], 254))
        arcade.draw_line(rtx, top_y, rtx + 6, top_y + tab_h + 2, brd, 2)
        arcade.draw_line(rtx + 6, top_y + tab_h + 2, rtx + rtw - 6, top_y + tab_h + 2, brd, 2)
        arcade.draw_line(rtx + rtw - 6, top_y + tab_h + 2, rtx + rtw, top_y, brd, 2)
        arcade.draw_line(
            rtx + 8, top_y + tab_h - 1, rtx + rtw - 8, top_y + tab_h - 1, PALETTE["stamp_red"], 2
        )


def draw_paper_slip(x: float, y: float, w: float, h: float, title_bar: bool = True) -> None:
    """Отрывная товарная квитанция / талон сельпо с зубчатым нижним краем."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(
        ix + 3, ix + iw + 3, iy - 3, iy + ih - 3, (*PALETTE["shadow"], 145)
    )
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy + 6, iy + ih, (*PALETTE["paper_aged"], 252))
    step = 12
    tx = ix
    while tx < ix + iw:
        nx = min(ix + iw, tx + step)
        mid = (tx + nx) // 2
        arcade.draw_triangle_filled(tx, iy + 6, nx, iy + 6, mid, iy, (*PALETTE["paper_aged"], 252))
        tx = nx
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy + 6, iy + ih, PALETTE["folder_dark"], 1)
    if title_bar:
        arcade.draw_lrbt_rectangle_filled(
            ix + 1, ix + iw - 1, iy + ih - 32, iy + ih - 1, PALETTE["paper_dark"]
        )
        arcade.draw_line(ix + 8, iy + ih - 32, ix + iw - 8, iy + ih - 32, PALETTE["red_dim"], 1)
        arcade.draw_line(ix + 8, iy + ih - 35, ix + iw - 8, iy + ih - 35, PALETTE["ink_soft"], 1)


def draw_bakelite_casing(x: float, y: float, w: float, h: float, screen_h: int = 0) -> None:
    """Тёмный корпус советской аппаратуры (бакелит, стальной кант, 4 латунных винта)."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(
        ix + 4, ix + iw + 4, iy - 4, iy + ih - 4, (*PALETTE["shadow"], 195)
    )
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, PALETTE["bakelite"])
    arcade.draw_line(ix, iy + ih, ix + iw, iy + ih, PALETTE["bakelite_hi"], 2)
    arcade.draw_line(ix, iy, ix, iy + ih, PALETTE["bakelite_hi"], 2)
    arcade.draw_line(ix, iy, ix + iw, iy, (14, 12, 10), 2)
    arcade.draw_line(ix + iw, iy, ix + iw, iy + ih, (14, 12, 10), 2)
    arcade.draw_lrbt_rectangle_outline(ix + 6, ix + iw - 6, iy + 6, iy + ih - 6, (72, 64, 52), 1)
    for rx, ry in (
        (ix + 14, iy + 14),
        (ix + iw - 14, iy + 14),
        (ix + 14, iy + ih - 14),
        (ix + iw - 14, iy + ih - 14),
    ):
        arcade.draw_circle_filled(rx, ry, 5, PALETTE["gold"])
        arcade.draw_circle_outline(rx, ry, 5, PALETTE["ink"], 1)
        arcade.draw_line(rx - 3, ry - 2, rx + 3, ry + 2, PALETTE["ink"], 1)
    if screen_h > 0:
        sy0 = iy + ih - 18 - screen_h
        sy1 = iy + ih - 18
        arcade.draw_lrbt_rectangle_filled(ix + 24, ix + iw - 24, sy0, sy1, PALETTE["vfd_bg"])
        arcade.draw_lrbt_rectangle_outline(
            ix + 24, ix + iw - 24, sy0, sy1, PALETTE["amber_dial"], 2
        )


def draw_ledger_panel(x: float, y: float, w: float, h: float, title_bar: bool = True) -> None:
    """Тёмная строгая панель дежурного стола (металл/сукно/бакелит) с фаской."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (*PALETTE["slate_dark"], 244))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["slate_border"], 1)
    arcade.draw_line(ix + 1, iy + ih - 1, ix + iw - 1, iy + ih - 1, (74, 78, 68), 1)
    if title_bar:
        arcade.draw_lrbt_rectangle_filled(
            ix + 1, ix + iw - 1, iy + ih - 30, iy + ih - 1, (36, 38, 33, 248)
        )
        arcade.draw_line(ix + 1, iy + ih - 30, ix + iw - 1, iy + ih - 30, PALETTE["red_dim"], 1)


_CALENDAR_CACHE: dict[tuple[int, int, int], tuple[CrispText, CrispText, CrispText]] = {}


def draw_soviet_calendar(x: float, y: float, day: int) -> None:
    """Классический советский отрывной календарь (ОКТЯБРЬ 1986)."""
    ix, iy = round(x), round(y)
    w, h = 92, 92
    arcade.draw_lrbt_rectangle_filled(
        ix + 2, ix + w + 2, iy - 2, iy + h - 2, (*PALETTE["shadow"], 180)
    )
    arcade.draw_lrbt_rectangle_filled(ix, ix + w, iy, iy + h, PALETTE["paper"])
    arcade.draw_lrbt_rectangle_filled(ix, ix + w, iy + h - 24, iy + h, PALETTE["banner_red"])
    arcade.draw_lrbt_rectangle_outline(ix, ix + w, iy, iy + h, PALETTE["ink"], 1)
    arcade.draw_circle_filled(ix + 18, iy + h - 6, 3, PALETTE["gold"])
    arcade.draw_circle_filled(ix + w - 18, iy + h - 6, 3, PALETTE["gold"])

    key = (ix, iy, int(day))
    cached = _CALENDAR_CACHE.get(key)
    if cached is None:
        date_num = min(31, 11 + max(1, day))
        t_month = CrispText(
            "ОКТЯБРЬ",
            ix + w // 2,
            iy + h - 13,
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
            iy + 37,
            PALETTE["ink"],
            26,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        t_sub = CrispText(
            "1986 · ЧТ" if day % 2 else "1986 · СР",
            ix + w // 2,
            iy + 11,
            PALETTE["ink_soft"],
            12,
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
    """Советский приборный индикатор тревоги со шкалой и делениями."""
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
    for mark in (0.25, 0.50, 0.75):
        mx = ix + round(iw * mark)
        arcade.draw_line(mx, iy, mx, iy + ih, (*PALETTE["paper_dark"], 170), 1)


def draw_trust_bar(x: float, y: float, w: float, h: float, relation: int) -> None:
    """Наглядная шкала доверия жителя (-100..+100)."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (48, 38, 28))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["folder_dark"], 1)
    norm = max(0.0, min(1.0, (relation + 100.0) / 200.0))
    fill_col = (
        PALETTE["stamp_red"]
        if relation < -10
        else (PALETTE["gold"] if relation < 35 else PALETTE["baize_hover"])
    )
    arcade.draw_lrbt_rectangle_filled(
        ix + 2, ix + 2 + round((iw - 4) * norm), iy + 2, iy + ih - 2, fill_col
    )
    mid_x = ix + iw // 2
    arcade.draw_line(mid_x, iy, mid_x, iy + ih, PALETTE["paper"], 1)


def draw_composure_bar(
    x: float, y: float, w: float, h: float, composure: int, nerve_state: str = "calm"
) -> None:
    """Индикатор выдержки / нервного напряжения жителя (0..100)."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (48, 38, 28))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["folder_dark"], 1)
    norm = max(0.0, min(1.0, composure / 100.0))
    if nerve_state == "cracked" or composure < 25:
        fill_col = PALETTE["stamp_red"]
    elif nerve_state == "shaken" or composure < 50:
        fill_col = (214, 118, 44)
    elif nerve_state == "tense" or composure < 75:
        fill_col = PALETTE["gold"]
    else:
        fill_col = PALETTE["baize_hover"]
    if norm > 0:
        arcade.draw_lrbt_rectangle_filled(
            ix + 2, ix + 2 + round((iw - 4) * norm), iy + 2, iy + ih - 2, fill_col
        )
    for mark in (0.25, 0.50, 0.75):
        mx = ix + round(iw * mark)
        arcade.draw_line(mx, iy, mx, iy + ih, (*PALETTE["shadow"], 180), 1)
