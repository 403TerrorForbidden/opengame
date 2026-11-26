import math
from pathlib import Path

try:
    import arcade
except ImportError:  # pragma: no cover - допускаем headless unit-тесты
    arcade = None  # type: ignore

from core.logging_config import get_logger
from ui.crisp_text import (
    CrispText,
    clip_text_to_width,
    estimate_line_step,
    measure_text_width,
    wrap_text_by_pixel_width,
)

logger = get_logger(__name__)

# Палитра позднего СССР (1986): пожелтевшая архивная бумага, тёмно-коричневый картон, сургуч, бакелит, сукно
PALETTE = {
    "paper":        (234, 224, 184),  # #EAE0B8 тёплая пожелтевшая бумага
    "paper_dark":   (216, 199, 148),  # #D8C794 состаренный картон / неактивный ярлычок
    "paper_aged":   (226, 213, 170),  # промежуточный архивный лист
    "paper_rule":   (174, 158, 124),  # тонкая линовка бланка
    "margin_red":   (166, 62, 50),    # красное поле скоросшивателя
    "folder":       (188, 164, 118),  # тёплый переплётный картон
    "folder_dark":  (102, 74, 48),    # тёмно-коричневая рамка папки
    "ink":          (28, 22, 17),     # чернила (глубокий коричнево-чёрный)
    "ink_soft":     (82, 68, 52),     # выцветшие чернила / карандаш
    "stamp_red":    (158, 34, 28),    # канцелярская сургучная / мастичная печать
    "red_dim":      (124, 30, 24),
    "gold":         (192, 152, 68),
    "shadow":       (14, 12, 10),
    "banner_red":   (112, 24, 20),
    "panel_dark":   (20, 20, 18),
    "slate_dark":   (26, 28, 25),
    "slate_btn":    (44, 48, 41),
    "slate_hover":  (64, 70, 58),
    "slate_border": (102, 96, 80),
    "baize":        (36, 64, 47),
    "baize_hover":  (50, 86, 64),
    "bakelite":     (34, 29, 25),
    "bakelite_hi":  (58, 50, 42),
    "amber_dial":   (232, 178, 84),
    "vfd_green":    (138, 214, 148),  # люминофор шкалы и индикатора советской рации
    "vfd_bg":       (18, 28, 22),
}

# Советские ретро-шрифты с засечками и машинописный моноширинный
FONT_POSTER    = ("Russo One", "PT Serif", "DejaVu Serif")
FONT_DISPLAY   = ("Oranienbaum", "PT Serif", "Georgia", "DejaVu Serif")
FONT_BOOK      = ("PT Serif", "Oranienbaum", "Georgia", "DejaVu Serif")
FONT_HAND      = ("Marck Script", "PT Serif", "Georgia", "DejaVu Serif")
FONT_CONDENSED = ("PT Sans Narrow", "Russo One", "PT Serif", "DejaVu Serif")
FONT_SANS      = ("PT Serif", "Oranienbaum", "Georgia", "DejaVu Serif")
FONT_HEADER    = ("PT Serif", "Oranienbaum", "Russo One", "DejaVu Serif")
FONT_BODY      = ("PT Serif", "Georgia", "Liberation Serif", "DejaVu Serif")
FONT_MONO      = ("PT Mono", "Courier Prime", "Courier New", "Liberation Mono", "DejaVu Sans Mono")


def clip_text(text: str, max_chars: int) -> str:
    """Аккуратная обрезка текста с многоточием по целым символам."""
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max_chars]
    return text[: max_chars - 1].rstrip() + "…"


def _clamp_rgb(r: float, g: float, b: float) -> tuple[int, int, int]:
    return (max(0, min(255, round(r))), max(0, min(255, round(g))), max(0, min(255, round(b))))


def color_luminance(rgb: tuple[int, ...]) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def compute_disabled_button_colors(bg_color: tuple[int, ...]) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    """Подбирает контрастные (bg, border, text) для неактивной кнопки в зависимости от её светлоты."""
    base_luma = color_luminance(bg_color)
    if base_luma >= 135:
        bg = _clamp_rgb(bg_color[0] * 0.80, bg_color[1] * 0.79, bg_color[2] * 0.76)
        border = (118, 108, 88)
        text = (58, 50, 40)
    else:
        bg = _clamp_rgb(bg_color[0] * 0.68 + 14, bg_color[1] * 0.68 + 14, bg_color[2] * 0.68 + 12)
        border = (86, 82, 72)
        text = (196, 188, 166)
    return bg, border, text


def register_soviet_fonts(font_dir: Path) -> None:
    """Подгружает локальные TTF-шрифты из assets/fonts/, чтобы типографика не плавала."""
    if arcade is None or not font_dir.exists():
        return
    loaded = []
    for ttf in sorted(font_dir.glob("*.ttf")):
        try:
            arcade.load_font(str(ttf))
            loaded.append(ttf.name)
        except Exception as exc:
            logger.warning("Ошибка загрузки %s: %s", ttf.name, exc)
    if loaded:
        logger.info("Загружены советские шрифты: %s", ", ".join(loaded))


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
    arcade.draw_lrbt_rectangle_filled(ix + 3, ix + iw + 3, iy - 3, iy + ih - 3, (*PALETTE["shadow"], 155))
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (*PALETTE["paper"], 252))
    arcade.draw_lrbt_rectangle_outline(ix + 2, ix + iw - 2, iy + 2, iy + ih - 2, (*PALETTE["paper_dark"], 185), 3)
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, brd, 2)
    arcade.draw_lrbt_rectangle_outline(ix + 6, ix + iw - 6, iy + 6, iy + ih - 6, (*PALETTE["ink_soft"], 120), 1)
    if ruled and ih > 90:
        top_limit = iy + ih - (42 if title_bar else 18)
        ry = top_limit - 28
        while ry > iy + 18:
            arcade.draw_line(ix + 14, ry, ix + iw - 14, ry, (*PALETTE["paper_rule"], 78), 1)
            ry -= 28
    if margin_line and iw > 80:
        arcade.draw_line(ix + 26, iy + 8, ix + 26, iy + ih - (38 if title_bar else 8), (*PALETTE["margin_red"], 135), 1)
    if title_bar:
        arcade.draw_lrbt_rectangle_filled(ix + 2, ix + iw - 2, iy + ih - 34, iy + ih - 2, PALETTE["paper_dark"])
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
    """Бумажная папка-скоросшиватель с выступающими ярлычками вкладок сверху (без таблиц и грубых кнопок)."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    brd = PALETTE["folder_dark"]
    top_y = iy + ih

    # Сначала рисуем неактивные выступающие ярлычки на заднем плане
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

    # Тело картонной папки (пожелтевшая бумага, тёмно-коричневая рамка)
    arcade.draw_lrbt_rectangle_filled(ix + 3, ix + iw + 3, iy - 3, top_y - 3, (*PALETTE["shadow"], 155))
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, top_y, (*PALETTE["paper"], 254))
    arcade.draw_lrbt_rectangle_outline(ix + 2, ix + iw - 2, iy + 2, top_y - 2, (*PALETTE["paper_dark"], 180), 3)
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, top_y, brd, 2)
    arcade.draw_lrbt_rectangle_outline(ix + 7, ix + iw - 7, iy + 7, top_y - 7, (*PALETTE["ink_soft"], 115), 1)
    if ruled and ih > 90:
        ry = top_y - 30
        while ry > iy + 18:
            arcade.draw_line(ix + 16, ry, ix + iw - 16, ry, (*PALETTE["paper_rule"], 72), 1)
            ry -= 26

    # Активный выступающий ярлычок сливается с листом папки (без нижней границы)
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
        # Красная маркерная полоска по верхнему обрезу активного ярлычка
        arcade.draw_line(rtx + 8, top_y + tab_h - 1, rtx + rtw - 8, top_y + tab_h - 1, PALETTE["stamp_red"], 2)


def draw_paper_slip(x: float, y: float, w: float, h: float, title_bar: bool = True) -> None:
    """Отрывная товарная квитанция / талон сельпо с зубчатым нижним краем."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix + 3, ix + iw + 3, iy - 3, iy + ih - 3, (*PALETTE["shadow"], 145))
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
        arcade.draw_lrbt_rectangle_filled(ix + 1, ix + iw - 1, iy + ih - 32, iy + ih - 1, PALETTE["paper_dark"])
        arcade.draw_line(ix + 8, iy + ih - 32, ix + iw - 8, iy + ih - 32, PALETTE["red_dim"], 1)
        arcade.draw_line(ix + 8, iy + ih - 35, ix + iw - 8, iy + ih - 35, PALETTE["ink_soft"], 1)


def draw_bakelite_casing(x: float, y: float, w: float, h: float, screen_h: int = 0) -> None:
    """Тёмный корпус советской аппаратуры (бакелит, стальной кант, 4 латунных винта)."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix + 4, ix + iw + 4, iy - 4, iy + ih - 4, (*PALETTE["shadow"], 195))
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, PALETTE["bakelite"])
    arcade.draw_line(ix, iy + ih, ix + iw, iy + ih, PALETTE["bakelite_hi"], 2)
    arcade.draw_line(ix, iy, ix, iy + ih, PALETTE["bakelite_hi"], 2)
    arcade.draw_line(ix, iy, ix + iw, iy, (14, 12, 10), 2)
    arcade.draw_line(ix + iw, iy, ix + iw, iy + ih, (14, 12, 10), 2)
    arcade.draw_lrbt_rectangle_outline(ix + 6, ix + iw - 6, iy + 6, iy + ih - 6, (72, 64, 52), 1)
    for rx, ry in ((ix + 14, iy + 14), (ix + iw - 14, iy + 14), (ix + 14, iy + ih - 14), (ix + iw - 14, iy + ih - 14)):
        arcade.draw_circle_filled(rx, ry, 5, PALETTE["gold"])
        arcade.draw_circle_outline(rx, ry, 5, PALETTE["ink"], 1)
        arcade.draw_line(rx - 3, ry - 2, rx + 3, ry + 2, PALETTE["ink"], 1)
    if screen_h > 0:
        sy0 = iy + ih - 18 - screen_h
        sy1 = iy + ih - 18
        arcade.draw_lrbt_rectangle_filled(ix + 24, ix + iw - 24, sy0, sy1, PALETTE["vfd_bg"])
        arcade.draw_lrbt_rectangle_outline(ix + 24, ix + iw - 24, sy0, sy1, PALETTE["amber_dial"], 2)


def draw_ledger_panel(x: float, y: float, w: float, h: float, title_bar: bool = True) -> None:
    """Тёмная строгая панель дежурного стола (металл/сукно/бакелит) с фаской."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (*PALETTE["slate_dark"], 244))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["slate_border"], 1)
    arcade.draw_line(ix + 1, iy + ih - 1, ix + iw - 1, iy + ih - 1, (74, 78, 68), 1)
    if title_bar:
        arcade.draw_lrbt_rectangle_filled(ix + 1, ix + iw - 1, iy + ih - 30, iy + ih - 1, (36, 38, 33, 248))
        arcade.draw_line(ix + 1, iy + ih - 30, ix + iw - 1, iy + ih - 30, PALETTE["red_dim"], 1)


class HoverTooltip:
    """Всплывающая архивная подсказка для полного текста обрезанных строк, кнопок и улик."""

    def __init__(self, screen_w: int = 1280, screen_h: int = 720):
        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self.visible = False
        self.mouse_x = 0.0
        self.mouse_y = 0.0
        self.max_w = 430
        self.title_txt = CrispText(
            "", 0, 0, PALETTE["red_dim"], 12,
            width=self.max_w - 24, bold=True, anchor_y="top", font_name=FONT_HEADER,
        )
        self.body_txt = CrispText(
            "", 0, 0, PALETTE["ink"], 12,
            width=self.max_w - 24, multiline=True, max_lines=7, anchor_y="top", font_name=FONT_BODY,
        )

    def clear(self) -> None:
        self.visible = False
        self.title_txt.text = ""
        self.body_txt.text = ""

    def set_content(self, body: str, x: float, y: float, title: str = "") -> None:
        clean_body = (body or "").strip()
        clean_title = (title or "").strip()
        if not clean_body and not clean_title:
            self.clear()
            return
        self.visible = True
        self.mouse_x = float(x)
        self.mouse_y = float(y)
        self.title_txt.text = clean_title
        self.body_txt.text = clean_body

    def update_from_items(
        self,
        items: list,
        x: float,
        y: float,
        extra_texts: list[tuple[CrispText, tuple[float, float, float, float]]] | None = None,
    ) -> None:
        for item in items:
            if getattr(item, "visible", True) and getattr(item, "hovered", False):
                tip_body = ""
                tip_title = ""
                if hasattr(item, "get_tooltip"):
                    pair = item.get_tooltip()
                    if pair:
                        tip_title, tip_body = pair
                elif getattr(item, "tooltip_text", ""):
                    tip_body = item.tooltip_text
                elif getattr(item, "was_clipped", False):
                    tip_body = getattr(item, "full_label", "")
                if tip_body or tip_title:
                    self.set_content(tip_body, x, y, title=tip_title)
                    return

        if extra_texts:
            for lbl, (x0, y0, x1, y1) in extra_texts:
                if x0 <= x <= x1 and y0 <= y <= y1 and getattr(lbl, "was_clipped", False):
                    self.set_content(lbl.full_text, x, y)
                    return
        self.clear()

    def draw(self) -> None:
        if not self.visible or arcade is None:
            return
        has_title = bool(self.title_txt.text)
        has_body = bool(self.body_txt.text)
        if not (has_title or has_body):
            return

        w_title = self.title_txt.measure_pixel_width() if has_title else 0.0
        w_body = 0.0
        if has_body:
            lines = wrap_text_by_pixel_width(
                self.body_txt.text,
                max_width=self.max_w - 24,
                font_name=self.body_txt.font_name,
                font_size=self.body_txt.font_size,
            )
            w_body = max(
                (measure_text_width(ln, self.body_txt.font_name, self.body_txt.font_size) for ln in lines),
                default=0.0,
            )
        box_w = max(180, min(self.max_w, round(max(w_title, w_body)) + 26))
        h_title = (self.title_txt.measure_rendered_height() + 4) if has_title else 0
        h_body = self.body_txt.measure_rendered_height() if has_body else 0
        box_h = max(36, 18 + h_title + h_body)

        bx = round(self.mouse_x + 16)
        by = round(self.mouse_y - box_h - 14)
        if bx + box_w > self.screen_w - 10:
            bx = round(self.mouse_x - box_w - 14)
        bx = max(10, min(self.screen_w - box_w - 10, bx))
        if by < 10:
            by = round(self.mouse_y + 18)
        by = max(10, min(self.screen_h - box_h - 10, by))

        arcade.draw_lrbt_rectangle_filled(bx + 3, bx + box_w + 3, by - 3, by + box_h - 3, (*PALETTE["shadow"], 185))
        arcade.draw_lrbt_rectangle_filled(bx, bx + box_w, by, by + box_h, (*PALETTE["paper"], 252))
        arcade.draw_lrbt_rectangle_outline(bx, bx + box_w, by, by + box_h, PALETTE["folder_dark"], 2)
        arcade.draw_lrbt_rectangle_outline(bx + 3, bx + box_w - 3, by + 3, by + box_h - 3, (*PALETTE["ink_soft"], 120), 1)

        cur_y = by + box_h - 9
        if has_title:
            self.title_txt.x = bx + 12
            self.title_txt.y = cur_y
            self.title_txt.draw()
            cur_y -= h_title
        if has_body:
            self.body_txt.x = bx + 12
            self.body_txt.y = cur_y
            self.body_txt.draw()


class TypewriterActionItem:
    """Машинописная строка действия на листе папки: без коробки-кнопки, с подчёркиванием или штампом опасности."""

    def __init__(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        label: str,
        action_id: str,
        danger: bool = False,
        font_size: int = 12,
        font_name: tuple = FONT_MONO,
        align: str = "left",
        bold: bool = False,
        enabled: bool = True,
        badge: str = "",
        selected: bool = False,
        text_color: tuple | None = None,
        tooltip_text: str = "",
    ):
        self.x = round(x)
        self.y = round(y)
        self.w = round(w)
        self.h = round(h)
        self.action_id = action_id
        self.danger = bool(danger)
        self.hovered = False
        self.visible = True
        self.enabled = enabled
        self.selected = bool(selected)
        self.badge = str(badge or "")
        self.align = align
        self.bold = bool(bold or self.danger)
        self.font_name = font_name
        self.font_size = max(12, int(font_size))
        self.full_label = str(label or "")
        self.tooltip_text = str(tooltip_text or "")
        self.base_color = text_color or (PALETTE["stamp_red"] if self.danger else PALETTE["ink"])
        self.disabled_color = (146, 132, 106)

        pad_x = 12 if self.danger else 14
        if align == "center":
            tx = round(self.x + self.w / 2)
            ax = "center"
        else:
            tx = round(self.x + pad_x)
            ax = "left"
        ty = round(self.y + self.h / 2)

        avail_w = self._compute_label_width(pad_x)
        self.text_obj = CrispText(
            self.full_label, tx, ty, self.base_color, self.font_size,
            width=avail_w, anchor_x=ax, anchor_y="center", bold=self.bold, font_name=font_name,
        )
        self.badge_obj = CrispText(
            self.badge, round(self.x + self.w - 10), ty, PALETTE["stamp_red"], 12,
            anchor_x="right", anchor_y="center", bold=True, font_name=FONT_MONO,
        )
        self.lbl = self.text_obj
        self.badge_lbl = self.badge_obj

    def _compute_label_width(self, pad_x: int | None = None) -> int:
        px = (12 if self.danger else 14) if pad_x is None else pad_x
        badge_w = (
            measure_text_width(self.badge, FONT_MONO, 12, bold=True) + 18.0
            if self.badge
            else 8.0
        )
        if self.align == "center":
            return max(40, int(self.w - 2 * px - (badge_w if self.badge else 0)))
        return max(40, int(self.w - px - 10 - badge_w))

    @property
    def was_clipped(self) -> bool:
        return bool(self.text_obj.was_clipped)

    def get_tooltip(self) -> tuple[str, str] | None:
        if self.tooltip_text:
            return ("", self.tooltip_text)
        if self.text_obj.was_clipped:
            return ("", self.full_label)
        return None

    def set_label(self, new_label: str, tooltip_text: str | None = None) -> None:
        self.full_label = "" if new_label is None else str(new_label)
        if tooltip_text is not None:
            self.tooltip_text = str(tooltip_text)
        self.text_obj.width = self._compute_label_width()
        self.text_obj.text = self.full_label

    def set_badge(self, badge: str, color: tuple | None = None) -> None:
        self.badge = "" if badge is None else str(badge)
        self.badge_obj.text = self.badge
        if color is not None:
            self.badge_obj.color = color
        self.text_obj.width = self._compute_label_width()
        self.text_obj.text = self.full_label

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        if not self.enabled:
            self.hovered = False

    def set_position(self, x: float, y: float) -> None:
        self.x = round(x)
        self.y = round(y)
        ty = round(self.y + self.h / 2)
        pad_x = 12 if self.danger else 14
        self.text_obj.x = round(self.x + self.w / 2) if self.align == "center" else round(self.x + pad_x)
        self.text_obj.y = ty
        self.badge_obj.x = round(self.x + self.w - 10)
        self.badge_obj.y = ty

    def contains(self, px: float, py: float) -> bool:
        return (
            self.visible
            and self.enabled
            and (self.x <= px <= self.x + self.w)
            and (self.y <= py <= self.y + self.h)
        )

    def on_mouse_motion(self, px: float, py: float) -> None:
        self.hovered = self.visible and (self.x <= px <= self.x + self.w) and (self.y <= py <= self.y + self.h)

    def draw(self) -> None:
        if not self.visible:
            return
        bx, by, bw, bh = self.x, self.y, self.w, self.h

        if not self.enabled:
            self.text_obj.color = (164, 118, 108) if self.danger else self.disabled_color
            if self.danger:
                arcade.draw_lrbt_rectangle_outline(bx, bx + bw, by + 1, by + bh - 1, (164, 118, 108, 150), 1)
            self.text_obj.draw()
            if self.badge:
                self.badge_obj.draw()
            return

        if self.selected:
            arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by + 1, by + bh - 1, (*PALETTE["paper_dark"], 180))
            arcade.draw_line(bx + 2, by + 3, bx + 2, by + bh - 3, PALETTE["stamp_red"], 3)

        if self.danger:
            if self.hovered:
                arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by + 1, by + bh - 1, (158, 34, 28, 32))
            stamp_col = PALETTE["stamp_red"]
            arcade.draw_lrbt_rectangle_outline(bx, bx + bw, by + 1, by + bh - 1, stamp_col, 2)
            arcade.draw_lrbt_rectangle_outline(bx + 2, bx + bw - 2, by + 3, by + bh - 3, (*stamp_col, 155), 1)
            self.text_obj.color = stamp_col
        else:
            if self.hovered:
                arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by + 1, by + bh - 1, (176, 152, 108, 72))
                self.text_obj.color = PALETTE["red_dim"]
                tw = min(float(bw - 18), max(40.0, self.text_obj.measure_pixel_width()))
                if self.align == "center":
                    ux0 = round(bx + bw / 2 - tw / 2)
                    ux1 = round(bx + bw / 2 + tw / 2)
                else:
                    ux0 = bx + 14
                    ux1 = round(ux0 + tw)
                arcade.draw_line(ux0, by + 3, ux1, by + 3, PALETTE["stamp_red"], 2)
            else:
                self.text_obj.color = self.base_color

        if self.hovered and not self.danger and self.align == "left":
            arcade.draw_triangle_filled(bx + 4, by + bh // 2 + 4, bx + 4, by + bh // 2 - 4, bx + 10, by + bh // 2, PALETTE["stamp_red"])

        self.text_obj.draw()
        if self.badge:
            self.badge_obj.color = PALETTE["stamp_red"] if self.hovered else PALETTE["red_dim"]
            self.badge_obj.draw()


class UIButton:
    """Выпуклый тактильный элемент управления с фаской и мягким откликом (ГОСТ / МВД 1986)."""

    def __init__(
        self, x: float, y: float, w: float, h: float, label: str, action_id: str,
        bg_color: tuple = PALETTE["paper_dark"], hover_color: tuple = PALETTE["paper"],
        border_color: tuple = PALETTE["folder_dark"], text_color: tuple = PALETTE["ink"],
        font_size: int = 13, font_name: tuple = FONT_BOOK, align_left: bool = False,
        bold: bool = True, enabled: bool = True, badge: str = "", tooltip_text: str = "",
    ):
        self.x = round(x)
        self.y = round(y)
        self.w = round(w)
        self.h = round(h)
        self.action_id = action_id
        self.bg_color = bg_color
        self.hover_color = hover_color
        self.border_color = border_color
        self.text_color = text_color
        self.hovered = False
        self.visible = True
        self.enabled = enabled
        self.align_left = align_left
        self.bold = bool(bold)
        self.font_name = font_name
        self.font_size = max(12, int(font_size))
        self.badge = str(badge or "")
        self.full_label = str(label or "")
        self.tooltip_text = str(tooltip_text or "")

        tx = round(self.x + 12) if align_left else round(self.x + self.w / 2)
        ty = round(self.y + self.h / 2)
        anchor_x = "left" if align_left else "center"
        avail_w = self._compute_label_width()
        self.text_obj = CrispText(
            self.full_label, tx, ty, text_color, self.font_size,
            width=avail_w, anchor_x=anchor_x, anchor_y="center", bold=self.bold, font_name=font_name,
        )
        self.badge_obj = CrispText(
            self.badge, round(self.x + self.w - 10), ty, PALETTE["amber_dial"], 12,
            anchor_x="right", anchor_y="center", bold=True, font_name=FONT_MONO,
        )
        self.lbl = self.text_obj
        self.badge_lbl = self.badge_obj

    def _compute_label_width(self) -> int:
        badge_w = (
            measure_text_width(self.badge, FONT_MONO, 12, bold=True) + 18.0
            if self.badge
            else 8.0
        )
        if self.align_left:
            return max(36, int(self.w - 22 - badge_w))
        return max(36, int(self.w - 18 - (badge_w if self.badge else 0)))

    @property
    def was_clipped(self) -> bool:
        return bool(self.text_obj.was_clipped)

    def get_tooltip(self) -> tuple[str, str] | None:
        if self.tooltip_text:
            return ("", self.tooltip_text)
        if self.text_obj.was_clipped:
            return ("", self.full_label)
        return None

    def set_label(self, new_label: str, tooltip_text: str | None = None) -> None:
        self.full_label = "" if new_label is None else str(new_label)
        if tooltip_text is not None:
            self.tooltip_text = str(tooltip_text)
        self.text_obj.width = self._compute_label_width()
        self.text_obj.text = self.full_label

    def set_badge(self, badge: str, color: tuple | None = None) -> None:
        self.badge = "" if badge is None else str(badge)
        self.badge_obj.text = self.badge
        if color is not None:
            self.badge_obj.color = color
        self.text_obj.width = self._compute_label_width()
        self.text_obj.text = self.full_label

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        if not self.enabled:
            self.hovered = False

    def set_position(self, x: float, y: float) -> None:
        self.x = round(x)
        self.y = round(y)
        ty = round(self.y + self.h / 2)
        self.text_obj.x = round(self.x + 12) if self.align_left else round(self.x + self.w / 2)
        self.text_obj.y = ty
        self.badge_obj.x = round(self.x + self.w - 10)
        self.badge_obj.y = ty

    def contains(self, px: float, py: float) -> bool:
        return (
            self.visible
            and self.enabled
            and (self.x <= px <= self.x + self.w)
            and (self.y <= py <= self.y + self.h)
        )

    def on_mouse_motion(self, px: float, py: float) -> None:
        self.hovered = self.visible and (self.x <= px <= self.x + self.w) and (self.y <= py <= self.y + self.h)

    def draw(self) -> None:
        if not self.visible:
            return
        if not self.enabled:
            col, b_col, txt_col = compute_disabled_button_colors(self.bg_color)
            self.text_obj.color = txt_col
        else:
            col = self.hover_color if self.hovered else self.bg_color
            b_col = PALETTE["gold"] if self.hovered else self.border_color
            self.text_obj.color = self.text_color

        bx, by, bw, bh = self.x, self.y, self.w, self.h
        if self.enabled:
            lift = 1 if self.hovered else 0
            arcade.draw_lrbt_rectangle_filled(bx + 2, bx + bw + 2, by - 2, by + bh - 2, (*PALETTE["shadow"], 125))
            draw_y = by + lift
            hi = _clamp_rgb(col[0] + 34, col[1] + 30, col[2] + 24)
            lo = _clamp_rgb(col[0] - 36, col[1] - 34, col[2] - 28)
            arcade.draw_lrbt_rectangle_filled(bx, bx + bw, draw_y, draw_y + bh, col)
            arcade.draw_line(bx + 1, draw_y + bh - 1, bx + bw - 1, draw_y + bh - 1, (*hi, 220), 2)
            arcade.draw_line(bx + 1, draw_y + 1, bx + 1, draw_y + bh - 1, (*hi, 200), 2)
            arcade.draw_line(bx + 1, draw_y + 1, bx + bw - 1, draw_y + 1, (*lo, 235), 2)
            arcade.draw_line(bx + bw - 1, draw_y + 1, bx + bw - 1, draw_y + bh - 1, (*lo, 220), 2)
            arcade.draw_lrbt_rectangle_outline(bx, bx + bw, draw_y, draw_y + bh, b_col, 1)
            self.text_obj.y = round(draw_y + bh / 2)
            self.badge_obj.y = round(draw_y + bh / 2)
        else:
            arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by, by + bh, col)
            arcade.draw_lrbt_rectangle_outline(bx, bx + bw, by, by + bh, b_col, 1)
            self.text_obj.y = round(by + bh / 2)

        self.text_obj.draw()
        if self.badge and self.enabled:
            self.badge_obj.draw()


class TypewriterDialogueBox:
    """Протокол допроса на состаренной бумаге СССР 1986 г. с попиксельной пагинацией."""

    def __init__(self, x: float, y: float, w: float, h: float, dark_mode: bool = False):
        self.x = round(x)
        self.y = round(y)
        self.w = round(w)
        self.h = round(h)
        self.dark_mode = bool(dark_mode)
        self.pages: list[str] = [""]
        self.page_idx = 0
        self.full_text = ""
        self._wrapped_full_text = ""
        self.shown_chars = 0.0
        self.speed = 78.0

        hdr_y = self.y + self.h - 17
        hdr_col = PALETTE["amber_dial"] if self.dark_mode else PALETTE["red_dim"]
        body_col = PALETTE["paper"] if self.dark_mode else PALETTE["ink"]
        hint_col = PALETTE["paper_dark"] if self.dark_mode else PALETTE["ink_soft"]

        self.stamp_text = CrispText(
            "ПРОТОКОЛ // ЗАРЯ-12",
            self.x + self.w - 16, self.y + 11, hint_col, 12,
            anchor_x="right", anchor_y="bottom", bold=True, font_name=FONT_MONO,
        )
        self.speaker_text = CrispText(
            "", self.x + 28, hdr_y, hdr_col, 13,
            width=max(140, int(self.w - 60)),
            anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.body_text = CrispText(
            "", self.x + 28, self.y + self.h - 42, body_col, 14,
            width=max(160, int(self.w - 56)), multiline=True, anchor_y="top", font_name=FONT_BODY,
        )
        self.page_hint_text = CrispText(
            "", self.x + 28, self.y + 11, PALETTE["red_dim"] if not self.dark_mode else PALETTE["amber_dial"], 12,
            width=max(140, int(self.w - 230)),
            anchor_x="left", anchor_y="bottom", bold=True, font_name=FONT_MONO,
        )
        self.max_lines = self._compute_max_lines()

    def _compute_max_lines(self) -> int:
        avail_h = max(48.0, self.h - 76.0)
        step = estimate_line_step(self.body_text.font_size)
        return max(2, min(5, int(avail_h // step)))

    def _paginate_by_pixels(self, text: str) -> list[str]:
        self.max_lines = self._compute_max_lines()
        lines = wrap_text_by_pixel_width(
            text,
            max_width=self.body_text.width,
            font_name=FONT_BODY,
            font_size=self.body_text.font_size,
        )
        if not lines:
            return [""]
        pages: list[str] = []
        for i in range(0, len(lines), self.max_lines):
            chunk = lines[i : i + self.max_lines]
            pages.append("\n".join(chunk))
        return pages or [""]

    def _start_page(self, idx: int) -> None:
        self.page_idx = max(0, min(idx, len(self.pages) - 1))
        self.full_text = self.pages[self.page_idx]
        self._wrapped_full_text = self.full_text
        self.shown_chars = 0.0
        self.body_text.text = ""
        self._sync_page_hint()

    def _sync_page_hint(self) -> None:
        if len(self.pages) > 1:
            if self.page_idx + 1 < len(self.pages):
                self.page_hint_text.text = f"ЛИСТ {self.page_idx + 1}/{len(self.pages)} · [ПРОБЕЛ >>]"
            else:
                self.page_hint_text.text = f"ЛИСТ {self.page_idx + 1}/{len(self.pages)}"
        else:
            self.page_hint_text.text = ""

    def set_dialogue(self, speaker: str, text: str, mood: str = "neutral") -> None:
        mood_map = {
            "happy": "расположен",
            "afraid": "встревожен",
            "angry": "раздражён",
            "neutral": "сдержан",
        }
        m_lbl = mood_map.get(mood, "")
        self.speaker_text.text = f"{speaker.upper()}" + (f" · {m_lbl}" if m_lbl else "")
        self.pages = self._paginate_by_pixels(f"«{text}»")
        self._start_page(0)

    def set_system_msg(self, text: str) -> None:
        self.speaker_text.text = "ДЕЖУРНАЯ ЧАСТЬ · ОПЕРАТИВНАЯ СВОДКА"
        self.pages = self._paginate_by_pixels(text)
        self._start_page(0)

    def has_more_pages(self) -> bool:
        return self.page_idx + 1 < len(self.pages)

    def skip_animation(self) -> bool:
        target = self._wrapped_full_text or self.full_text
        if self.shown_chars < len(target):
            self.shown_chars = float(len(target))
            self.body_text.text = target
            return True
        if self.has_more_pages():
            self._start_page(self.page_idx + 1)
            return True
        return False

    def update(self, dt: float) -> None:
        target = self._wrapped_full_text or self.full_text
        if self.shown_chars < len(target):
            self.shown_chars = min(float(len(target)), self.shown_chars + self.speed * dt)
            self.body_text.text = target[: int(self.shown_chars)]

    def draw(self) -> None:
        if self.dark_mode:
            ix, iy, iw, ih = self.x, self.y, self.w, self.h
            arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (16, 17, 15, 240))
            arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["slate_border"], 1)
            arcade.draw_line(ix + 12, iy + ih - 34, ix + iw - 12, iy + ih - 34, (58, 56, 48), 1)
        else:
            draw_dossier_panel(self.x, self.y, self.w, self.h, title_bar=True, ruled=True, margin_line=True)

        if self.speaker_text.text:
            self.speaker_text.draw()
        self.stamp_text.draw()
        if self.body_text.text:
            self.body_text.draw()
        if self.page_hint_text.text:
            self.page_hint_text.draw()


class AchievementBanner:
    """Архивная грамота / отметка в личном деле."""

    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.timer = 0.0
        self.title_txt = CrispText(
            "", round(screen_w - 395), round(screen_h - 82), PALETTE["red_dim"], 13,
            width=365, bold=True, font_name=FONT_HEADER,
        )
        self.desc_txt = CrispText(
            "", round(screen_w - 395), round(screen_h - 106), PALETTE["ink"], 12,
            width=365, multiline=True, max_lines=3, anchor_y="top", font_name=FONT_BODY,
        )

    def show(self, title: str, desc: str) -> None:
        self.title_txt.text = f"ОТМЕТКА В ДЕЛЕ: {title}"
        self.desc_txt.text = desc
        self.timer = 5.5

    def update(self, dt: float) -> None:
        if self.timer > 0:
            self.timer = max(0.0, self.timer - dt)

    def draw(self) -> None:
        if self.timer <= 0:
            return
        draw_dossier_panel(self.screen_w - 406, self.screen_h - 164, 392, 106)
        self.title_txt.draw()
        self.desc_txt.draw()


_CALENDAR_CACHE: dict[tuple[int, int, int], tuple[CrispText, CrispText, CrispText]] = {}


def draw_soviet_calendar(x: float, y: float, day: int) -> None:
    """Классический советский отрывной календарь (ОКТЯБРЬ 1986)."""
    ix, iy = round(x), round(y)
    w, h = 92, 92
    arcade.draw_lrbt_rectangle_filled(ix + 2, ix + w + 2, iy - 2, iy + h - 2, (*PALETTE["shadow"], 180))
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
            "ОКТЯБРЬ", ix + w // 2, iy + h - 13, PALETTE["paper"], 12,
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        t_num = CrispText(
            str(date_num), ix + w // 2, iy + 37, PALETTE["ink"], 26,
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        t_sub = CrispText(
            "1986 · ЧТ" if day % 2 else "1986 · СР", ix + w // 2, iy + 11, PALETTE["ink_soft"], 12,
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_MONO,
        )
        cached = (t_month, t_num, t_sub)
        _CALENDAR_CACHE[key] = cached
    for t in cached:
        t.draw()


def draw_ritual_gauge(x: float, y: float, w: float, h: float, progress: int, max_val: int = 100) -> None:
    """Советский приборный индикатор тревоги со шкалой и делениями."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (26, 22, 18))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["gold"], 1)
    frac = max(0.0, min(1.0, progress / max(1, max_val)))
    fill_col = PALETTE["baize_hover"] if progress < 35 else (PALETTE["gold"] if progress < 70 else PALETTE["stamp_red"])
    if frac > 0:
        arcade.draw_lrbt_rectangle_filled(ix + 2, ix + 2 + round((iw - 4) * frac), iy + 2, iy + ih - 2, fill_col)
    for mark in (0.25, 0.50, 0.75):
        mx = ix + round(iw * mark)
        arcade.draw_line(mx, iy, mx, iy + ih, (*PALETTE["paper_dark"], 170), 1)


def draw_trust_bar(x: float, y: float, w: float, h: float, relation: int) -> None:
    """Наглядная шкала доверия жителя (-100..+100)."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (48, 38, 28))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["folder_dark"], 1)
    norm = max(0.0, min(1.0, (relation + 100.0) / 200.0))
    fill_col = PALETTE["stamp_red"] if relation < -10 else (PALETTE["gold"] if relation < 35 else PALETTE["baize_hover"])
    arcade.draw_lrbt_rectangle_filled(ix + 2, ix + 2 + round((iw - 4) * norm), iy + 2, iy + ih - 2, fill_col)
    mid_x = ix + iw // 2
    arcade.draw_line(mid_x, iy, mid_x, iy + ih, PALETTE["paper"], 1)


def draw_composure_bar(x: float, y: float, w: float, h: float, composure: int, nerve_state: str = "calm") -> None:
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
        arcade.draw_lrbt_rectangle_filled(ix + 2, ix + 2 + round((iw - 4) * norm), iy + 2, iy + ih - 2, fill_col)
    for mark in (0.25, 0.50, 0.75):
        mx = ix + round(iw * mark)
        arcade.draw_line(mx, iy, mx, iy + ih, (*PALETTE["shadow"], 180), 1)


class InkStampEffect:
    """Живой оттиск казённого штампа поверх экрана при важном решении."""

    def __init__(self, screen_w: int, screen_h: int):
        self.cx = round(screen_w * 0.5)
        self.cy = round(screen_h * 0.56)
        self.timer = 0.0
        self.duration = 1.35
        self.label = ""
        self.color = PALETTE["stamp_red"]
        self._text = CrispText(
            "", self.cx, self.cy, self.color, 18,
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_POSTER,
        )

    def trigger(self, label: str, is_positive: bool = True) -> None:
        self.label = label.upper()
        self.color = PALETTE["baize_hover"] if is_positive else PALETTE["stamp_red"]
        self.timer = self.duration
        self._text.text = self.label

    def update(self, dt: float) -> None:
        if self.timer > 0:
            self.timer = max(0.0, self.timer - dt)

    def draw(self) -> None:
        if self.timer <= 0 or not self.label:
            return
        alpha = int(255 * min(1.0, self.timer / 0.45))
        bw, bh = max(250, len(self.label) * 16 + 44), 60
        x0, x1 = self.cx - bw // 2, self.cx + bw // 2
        y0, y1 = self.cy - bh // 2, self.cy + bh // 2
        arcade.draw_lrbt_rectangle_filled(x0, x1, y0, y1, (*PALETTE["paper"], min(240, alpha)))
        arcade.draw_lrbt_rectangle_outline(x0, x1, y0, y1, (*self.color, alpha), 3)
        arcade.draw_lrbt_rectangle_outline(x0 + 4, x1 - 4, y0 + 4, y1 - 4, (*self.color, alpha), 1)
        self._text.color = (*self.color, alpha)
        self._text.draw()
