import math
from pathlib import Path
import arcade
from core.logging_config import get_logger
from core.text_utils import paginate_text
from ui.crisp_text import CrispText

logger = get_logger(__name__)

# Строгая палитра позднего СССР (1986): архивная бумага, картон дела, сталь МВД, сукно, сургуч
PALETTE = {
    "paper":        (230, 218, 190),
    "paper_dark":   (208, 194, 162),
    "folder":       (184, 162, 126),
    "ink":          (28, 22, 17),
    "ink_soft":     (88, 76, 62),
    "stamp_red":    (158, 34, 28),
    "red_dim":      (128, 30, 25),
    "gold":         (186, 148, 66),
    "shadow":       (14, 12, 10),
    "banner_red":   (112, 24, 20),
    "panel_dark":   (20, 20, 18),
    "slate_dark":   (26, 28, 25),
    "slate_btn":    (40, 44, 38),
    "slate_hover":  (58, 64, 54),
    "slate_border": (96, 92, 78),
    "baize":        (36, 62, 46),
    "baize_hover":  (48, 82, 60),
    "bakelite":     (38, 33, 28),
    "amber_dial":   (224, 172, 82),
}

# Цепочки советских шрифтов (подгружаются из assets/fonts/ при старте)
# Oranienbaum — тонкая антиква: строго для крупных заголовков >= 18pt (FONT_DISPLAY),
# а интерфейс работает на широких экранных PT Sans / PT Serif / PT Mono без мыльного сжатия.
FONT_POSTER    = ("Russo One", "PT Sans", "DejaVu Sans")
FONT_DISPLAY   = ("Oranienbaum", "PT Serif", "Georgia", "DejaVu Serif")
FONT_BOOK      = ("PT Serif", "Georgia", "Liberation Serif", "DejaVu Serif")
FONT_HAND      = ("Marck Script", "PT Serif", "Georgia", "DejaVu Serif")
FONT_CONDENSED = ("PT Sans Narrow", "Russo One", "PT Sans", "DejaVu Sans")
FONT_SANS      = ("PT Sans", "Liberation Sans", "DejaVu Sans")
FONT_HEADER    = ("PT Sans", "Liberation Sans", "DejaVu Sans")
FONT_BODY      = ("PT Serif", "Georgia", "Liberation Serif", "DejaVu Serif")
FONT_MONO      = ("PT Mono", "Courier Prime", "Courier New", "Liberation Mono", "DejaVu Sans Mono")


def clip_text(text: str, max_chars: int) -> str:
    """Аккуратная обрезка текста с многоточием по целым символам."""
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max_chars]
    return text[: max_chars - 1].rstrip() + "…"


def register_soviet_fonts(font_dir: Path) -> None:
    """Подгружает локальные TTF-шрифты из assets/fonts/, чтобы типографика не плавала."""
    if not font_dir.exists():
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


def draw_dossier_panel(x: float, y: float, w: float, h: float, title_bar: bool = False) -> None:
    """Строгий советский бланк ГОСТ: тонкая графлёная рамка, плотная бумага, без тяжёлых теней."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix + 2, ix + iw + 2, iy - 2, iy + ih - 2, (*PALETTE["shadow"], 150))
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (*PALETTE["paper"], 250))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["ink"], 1)
    arcade.draw_lrbt_rectangle_outline(ix + 4, ix + iw - 4, iy + 4, iy + ih - 4, (*PALETTE["ink_soft"], 140), 1)
    if title_bar:
        arcade.draw_lrbt_rectangle_filled(ix + 1, ix + iw - 1, iy + ih - 32, iy + ih - 1, PALETTE["paper_dark"])
        arcade.draw_line(ix + 6, iy + ih - 32, ix + iw - 6, iy + ih - 32, PALETTE["red_dim"], 1)


def draw_ledger_panel(x: float, y: float, w: float, h: float, title_bar: bool = True) -> None:
    """Тёмная строгая панель дежурного стола (металл/сукно/бакелит) с чёткой графлёной сеткой."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (*PALETTE["slate_dark"], 242))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["slate_border"], 1)
    if title_bar:
        arcade.draw_lrbt_rectangle_filled(ix + 1, ix + iw - 1, iy + ih - 28, iy + ih - 1, (34, 36, 32, 248))
        arcade.draw_line(ix + 1, iy + ih - 28, ix + iw - 1, iy + ih - 28, PALETTE["red_dim"], 1)


class UIButton:
    """Плоский строгий элемент управления в духе бланков и пультов МВД 1986 года."""

    def __init__(
        self, x: float, y: float, w: float, h: float, label: str, action_id: str,
        bg_color: tuple = PALETTE["paper_dark"], hover_color: tuple = PALETTE["paper"],
        border_color: tuple = PALETTE["ink_soft"], text_color: tuple = PALETTE["ink"],
        font_size: int = 13, font_name: tuple = FONT_SANS, align_left: bool = False,
        bold: bool = True, enabled: bool = True, badge: str = "",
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
        self.badge = badge

        tx = round(self.x + 12) if align_left else round(self.x + self.w / 2)
        ty = round(self.y + self.h / 2)
        anchor_x = "left" if align_left else "center"
        safe_size = max(12, int(font_size))
        self.text_obj = CrispText(
            label, tx, ty, text_color, safe_size,
            anchor_x=anchor_x, anchor_y="center", bold=bold, font_name=font_name,
        )
        self.badge_obj = CrispText(
            badge, round(self.x + self.w - 10), ty, PALETTE["amber_dial"], 12,
            anchor_x="right", anchor_y="center", bold=True, font_name=FONT_SANS,
        )

    def set_label(self, new_label: str) -> None:
        self.text_obj.text = new_label

    def set_badge(self, badge: str, color: tuple | None = None) -> None:
        self.badge = badge
        self.badge_obj.text = badge
        if color is not None:
            self.badge_obj.color = color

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
        self.badge_obj.x = round(self.x + self.w - 8)
        self.badge_obj.y = ty

    def contains(self, px: float, py: float) -> bool:
        return (
            self.visible
            and self.enabled
            and (self.x <= px <= self.x + self.w)
            and (self.y <= py <= self.y + self.h)
        )

    def on_mouse_motion(self, px: float, py: float) -> None:
        self.hovered = self.contains(px, py)

    def draw(self) -> None:
        if not self.visible:
            return
        if not self.enabled:
            col = (
                max(18, int(self.bg_color[0] * 0.58)),
                max(18, int(self.bg_color[1] * 0.58)),
                max(18, int(self.bg_color[2] * 0.58)),
            )
            b_col = (64, 62, 54)
            self.text_obj.color = (128, 122, 108)
        else:
            col = self.hover_color if self.hovered else self.bg_color
            b_col = PALETTE["gold"] if self.hovered else self.border_color
            self.text_obj.color = self.text_color

        arcade.draw_lrbt_rectangle_filled(self.x, self.x + self.w, self.y, self.y + self.h, col)
        arcade.draw_lrbt_rectangle_outline(self.x, self.x + self.w, self.y, self.y + self.h, b_col, 1)
        if self.enabled and self.hovered:
            arcade.draw_line(self.x + 2, self.y + 2, self.x + self.w - 2, self.y + 2, PALETTE["gold"], 1)
        self.text_obj.draw()
        if self.badge and self.enabled:
            self.badge_obj.draw()


class TypewriterDialogueBox:
    """Стенограмма допроса с жёсткой постраничной пагинацией и резкой FreeType-типографикой."""

    def __init__(self, x: float, y: float, w: float, h: float, dark_mode: bool = False):
        self.x = round(x)
        self.y = round(y)
        self.w = round(w)
        self.h = round(h)
        self.dark_mode = bool(dark_mode)
        self.show_stamp = True
        self.pages: list[str] = [""]
        self.page_idx = 0
        self.full_text = ""
        self._wrapped_full_text = ""
        self.shown_chars = 0.0
        self.speed = 78.0

        hdr_y = self.y + self.h - 18
        hdr_col = PALETTE["amber_dial"] if self.dark_mode else PALETTE["red_dim"]
        body_col = PALETTE["paper"] if self.dark_mode else PALETTE["ink"]
        hint_col = PALETTE["paper_dark"] if self.dark_mode else PALETTE["ink_soft"]

        self.stamp_text = CrispText(
            "ПРОТОКОЛ // ЗАРЯ-12",
            self.x + self.w - 14, hdr_y, hint_col, 12,
            anchor_x="right", anchor_y="center", bold=True, font_name=FONT_MONO,
        )
        self.speaker_text = CrispText(
            "", self.x + 14, hdr_y, hdr_col, 13,
            anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.body_text = CrispText(
            "", self.x + 14, self.y + self.h - 42, body_col, 14,
            width=int(self.w - 30), multiline=True, anchor_y="top", font_name=FONT_BODY,
        )
        self.page_hint_text = CrispText(
            "", self.x + self.w - 14, self.y + 8, hint_col, 12,
            anchor_x="right", anchor_y="bottom", bold=True, font_name=FONT_MONO,
        )

    def _compute_limits(self) -> tuple[int, int]:
        max_chars = max(44, int((self.w - 36) // 10.6))
        avail_h = max(48.0, self.h - 66.0)
        max_lines = max(2, min(4, int(avail_h // 24.0)))
        return max_chars, max_lines

    def _start_page(self, idx: int) -> None:
        self.page_idx = max(0, min(idx, len(self.pages) - 1))
        self.full_text = self.pages[self.page_idx]
        self._wrapped_full_text = self.body_text.wrap_text(self.full_text)
        self.shown_chars = 0.0
        self.body_text.text = ""
        self._sync_page_hint()

    def _sync_page_hint(self) -> None:
        if len(self.pages) > 1:
            if self.page_idx + 1 < len(self.pages):
                self.page_hint_text.text = f"СТР. {self.page_idx + 1}/{len(self.pages)}  [ПРОБЕЛ >>]"
            else:
                self.page_hint_text.text = f"СТР. {self.page_idx + 1}/{len(self.pages)}"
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
        self.speaker_text.text = f"{speaker.upper()}" + (f"  ·  {m_lbl}" if m_lbl else "")
        mc, ml = self._compute_limits()
        self.pages = paginate_text(f"«{text}»", max_chars_per_line=mc, max_lines_per_page=ml)
        self._start_page(0)

    def set_system_msg(self, text: str) -> None:
        self.speaker_text.text = "ДЕЖУРНАЯ ЧАСТЬ"
        mc, ml = self._compute_limits()
        self.pages = paginate_text(text, max_chars_per_line=mc, max_lines_per_page=ml)
        self._start_page(0)

    def has_more_pages(self) -> bool:
        return self.page_idx + 1 < len(self.pages)

    def skip_animation(self) -> bool:
        """Допечатывает текущую страницу или перелистывает на следующую. Возвращает True, если действие обработано."""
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
            arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (16, 17, 15, 238))
            arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["slate_border"], 1)
            arcade.draw_line(ix + 10, iy + ih - 34, ix + iw - 10, iy + ih - 34, (58, 56, 48), 1)
        else:
            if not self.full_text and not self.speaker_text.text:
                return
            draw_dossier_panel(self.x, self.y, self.w, self.h, title_bar=True)

        if self.speaker_text.text:
            self.speaker_text.draw()
        if self.show_stamp:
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
            bold=True, font_name=FONT_HEADER,
        )
        self.desc_txt = CrispText(
            "", round(screen_w - 395), round(screen_h - 106), PALETTE["ink"], 12,
            width=365, multiline=True, anchor_y="top", font_name=FONT_BODY,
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
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_SANS,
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
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (32, 28, 24))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["slate_border"], 1)
    norm = max(0.0, min(1.0, (relation + 100.0) / 200.0))
    fill_col = PALETTE["stamp_red"] if relation < -10 else (PALETTE["gold"] if relation < 35 else PALETTE["baize_hover"])
    arcade.draw_lrbt_rectangle_filled(ix + 2, ix + 2 + round((iw - 4) * norm), iy + 2, iy + ih - 2, fill_col)
    mid_x = ix + iw // 2
    arcade.draw_line(mid_x, iy, mid_x, iy + ih, PALETTE["paper_dark"], 1)


def draw_composure_bar(x: float, y: float, w: float, h: float, composure: int, nerve_state: str = "calm") -> None:
    """Индикатор выдержки / нервного напряжения жителя (0..100)."""
    ix, iy, iw, ih = round(x), round(y), round(w), round(h)
    arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (32, 28, 24))
    arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["slate_border"], 1)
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



