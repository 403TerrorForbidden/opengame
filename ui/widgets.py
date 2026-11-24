import math
from pathlib import Path
import arcade
from core.logging_config import get_logger
from core.text_utils import paginate_text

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
FONT_POSTER    = ("Russo One", "PT Sans Narrow", "PT Sans", "DejaVu Sans")
FONT_BOOK      = ("Oranienbaum", "PT Serif", "Georgia", "DejaVu Serif")
FONT_HAND      = ("Marck Script", "PT Serif", "Georgia", "DejaVu Serif")
FONT_CONDENSED = ("PT Sans Narrow", "Russo One", "PT Sans", "DejaVu Sans")
FONT_SANS      = ("PT Sans", "PT Serif", "Liberation Sans", "DejaVu Sans")
FONT_HEADER    = ("Oranienbaum", "PT Serif", "PT Sans", "Georgia", "DejaVu Serif")
FONT_BODY      = ("PT Serif", "Georgia", "Liberation Serif", "DejaVu Serif")
FONT_MONO      = ("PT Mono", "Courier Prime", "Courier New", "Liberation Mono", "DejaVu Sans Mono")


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
    arcade.draw_ellipse_outline(cx, cy, rx * 2, ry * 2, color, 2)
    arcade.draw_ellipse_outline(cx, cy, rx * 1.82, ry * 1.82, color, 1)


def draw_dossier_panel(x: float, y: float, w: float, h: float, title_bar: bool = False) -> None:
    """Строгий советский бланк ГОСТ: тонкая графлёная рамка, плотная бумага, без тяжёлых теней."""
    arcade.draw_lrbt_rectangle_filled(x + 2, x + w + 2, y - 2, y + h - 2, (*PALETTE["shadow"], 150))
    arcade.draw_lrbt_rectangle_filled(x, x + w, y, y + h, (*PALETTE["paper"], 248))
    arcade.draw_lrbt_rectangle_outline(x, x + w, y, y + h, PALETTE["ink"], 1)
    arcade.draw_lrbt_rectangle_outline(x + 4, x + w - 4, y + 4, y + h - 4, (*PALETTE["ink_soft"], 140), 1)
    if title_bar:
        arcade.draw_lrbt_rectangle_filled(x + 1, x + w - 1, y + h - 32, y + h - 1, PALETTE["paper_dark"])
        arcade.draw_line(x + 6, y + h - 32, x + w - 6, y + h - 32, PALETTE["red_dim"], 1)


def draw_ledger_panel(x: float, y: float, w: float, h: float, title_bar: bool = True) -> None:
    """Тёмная строгая панель дежурного стола (металл/сукно/бакелит) с чёткой графлёной сеткой."""
    arcade.draw_lrbt_rectangle_filled(x, x + w, y, y + h, (*PALETTE["slate_dark"], 238))
    arcade.draw_lrbt_rectangle_outline(x, x + w, y, y + h, PALETTE["slate_border"], 1)
    if title_bar:
        arcade.draw_lrbt_rectangle_filled(x + 1, x + w - 1, y + h - 28, y + h - 1, (34, 36, 32, 245))
        arcade.draw_line(x + 1, y + h - 28, x + w - 1, y + h - 28, PALETTE["red_dim"], 1)


class UIButton:
    """Плоский строгий элемент управления в духе бланков и пультов МВД 1986 года."""

    def __init__(
        self, x: float, y: float, w: float, h: float, label: str, action_id: str,
        bg_color: tuple = PALETTE["paper_dark"], hover_color: tuple = PALETTE["paper"],
        border_color: tuple = PALETTE["ink_soft"], text_color: tuple = PALETTE["ink"],
        font_size: int = 12, font_name: tuple = FONT_SANS, align_left: bool = False,
        bold: bool = True,
    ):
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.action_id = action_id
        self.bg_color = bg_color
        self.hover_color = hover_color
        self.border_color = border_color
        self.hovered = False
        self.visible = True
        self.align_left = align_left

        tx = (x + 12) if align_left else (x + w / 2)
        anchor_x = "left" if align_left else "center"
        self.text_obj = arcade.Text(
            label, tx, y + h / 2, text_color, font_size,
            anchor_x=anchor_x, anchor_y="center", bold=bold, font_name=font_name,
        )

    def set_label(self, new_label: str) -> None:
        self.text_obj.text = new_label

    def set_position(self, x: float, y: float) -> None:
        self.x = x
        self.y = y
        self.text_obj.x = (x + 12) if self.align_left else (x + self.w / 2)
        self.text_obj.y = y + self.h / 2

    def contains(self, px: float, py: float) -> bool:
        return self.visible and (self.x <= px <= self.x + self.w) and (self.y <= py <= self.y + self.h)

    def on_mouse_motion(self, px: float, py: float) -> None:
        self.hovered = self.contains(px, py)

    def draw(self) -> None:
        if not self.visible:
            return
        col = self.hover_color if self.hovered else self.bg_color
        arcade.draw_lrbt_rectangle_filled(self.x, self.x + self.w, self.y, self.y + self.h, col)
        b_col = PALETTE["gold"] if self.hovered else self.border_color
        arcade.draw_lrbt_rectangle_outline(self.x, self.x + self.w, self.y, self.y + self.h, b_col, 1)
        if self.hovered:
            arcade.draw_line(self.x + 2, self.y + 2, self.x + self.w - 2, self.y + 2, PALETTE["gold"], 1)
        self.text_obj.draw()


class TypewriterDialogueBox:
    """Стенограмма допроса с жёсткой постраничной пагинацией — крупный чёткий шрифт без обрезания."""

    def __init__(self, x: float, y: float, w: float, h: float):
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.pages: list[str] = [""]
        self.page_idx = 0
        self.full_text = ""
        self.shown_chars = 0.0
        self.speed = 68.0

        self.stamp_text = arcade.Text(
            "ПРОТОКОЛ // ЗАРЯ-12",
            x + w - 14, y + h - 16, PALETTE["red_dim"], 10,
            anchor_x="right", anchor_y="center", bold=True, font_name=FONT_MONO,
        )
        self.speaker_text = arcade.Text(
            "", x + 14, y + h - 16, PALETTE["red_dim"], 12,
            anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.body_text = arcade.Text(
            "", x + 14, y + h - 40, PALETTE["ink"], 13,
            width=int(w - 30), multiline=True, anchor_y="top", font_name=FONT_BODY,
        )
        self.page_hint_text = arcade.Text(
            "", x + w - 14, y + 8, PALETTE["ink_soft"], 10,
            anchor_x="right", anchor_y="bottom", bold=True, font_name=FONT_MONO,
        )

    def _compute_limits(self) -> tuple[int, int]:
        # Для PT Serif 13pt при ширине ~808px безопасно до 62 символов в строке и до 3 строк
        max_chars = max(40, int((self.w - 36) // 12.2))
        avail_h = max(50.0, self.h - 68.0)
        max_lines = max(2, min(4, int(avail_h // 25.0)))
        return max_chars, max_lines

    def _start_page(self, idx: int) -> None:
        self.page_idx = max(0, min(idx, len(self.pages) - 1))
        self.full_text = self.pages[self.page_idx]
        self.shown_chars = 0.0
        self.body_text.text = ""
        self._sync_page_hint()

    def _sync_page_hint(self) -> None:
        if len(self.pages) > 1:
            if self.page_idx + 1 < len(self.pages):
                self.page_hint_text.text = f"СТР. {self.page_idx + 1}/{len(self.pages)}  [КЛИК / ПРОБЕЛ >>]"
            else:
                self.page_hint_text.text = f"СТР. {self.page_idx + 1}/{len(self.pages)}  [КОНЕЦ ЗАПИСИ]"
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
        self.speaker_text.text = f"СОБЕСЕДНИК: {speaker.upper()}" + (f"  ({m_lbl})" if m_lbl else "")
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
        if self.shown_chars < len(self.full_text):
            self.shown_chars = float(len(self.full_text))
            self.body_text.text = self.full_text
            return True
        if self.has_more_pages():
            self._start_page(self.page_idx + 1)
            return True
        return False

    def update(self, dt: float) -> None:
        if self.shown_chars < len(self.full_text):
            self.shown_chars = min(float(len(self.full_text)), self.shown_chars + self.speed * dt)
            self.body_text.text = self.full_text[: int(self.shown_chars)]

    def draw(self) -> None:
        if not self.full_text and not self.speaker_text.text:
            return
        draw_dossier_panel(self.x, self.y, self.w, self.h, title_bar=True)
        self.speaker_text.draw()
        self.stamp_text.draw()
        self.body_text.draw()
        if self.page_hint_text.text:
            self.page_hint_text.draw()


class AchievementBanner:
    """Архивная грамота / отметка в личном деле."""

    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.timer = 0.0
        self.title_txt = arcade.Text(
            "", screen_w - 395, screen_h - 82, PALETTE["red_dim"], 12,
            bold=True, font_name=FONT_HEADER,
        )
        self.desc_txt = arcade.Text(
            "", screen_w - 395, screen_h - 106, PALETTE["ink"], 11,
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
        draw_dossier_panel(self.screen_w - 390, self.screen_h - 154, 375, 96)
        self.title_txt.draw()
        self.desc_txt.draw()


_CALENDAR_CACHE: dict[tuple[int, int, int], tuple[arcade.Text, arcade.Text, arcade.Text]] = {}


def draw_soviet_calendar(x: float, y: float, day: int) -> None:
    """Классический советский отрывной календарь (ОКТЯБРЬ 1986)."""
    w, h = 92, 92
    arcade.draw_lrbt_rectangle_filled(x + 2, x + w + 2, y - 2, y + h - 2, (*PALETTE["shadow"], 180))
    arcade.draw_lrbt_rectangle_filled(x, x + w, y, y + h, PALETTE["paper"])
    arcade.draw_lrbt_rectangle_filled(x, x + w, y + h - 24, y + h, PALETTE["banner_red"])
    arcade.draw_lrbt_rectangle_outline(x, x + w, y, y + h, PALETTE["ink"], 1)
    arcade.draw_circle_filled(x + 18, y + h - 6, 3, PALETTE["gold"])
    arcade.draw_circle_filled(x + w - 18, y + h - 6, 3, PALETTE["gold"])

    key = (int(x), int(y), int(day))
    cached = _CALENDAR_CACHE.get(key)
    if cached is None:
        date_num = min(31, 11 + max(1, day))
        t_month = arcade.Text("ОКТЯБРЬ", x + w / 2, y + h - 13, PALETTE["paper"], 10, anchor_x="center", anchor_y="center", bold=True, font_name=FONT_CONDENSED)
        t_num = arcade.Text(str(date_num), x + w / 2, y + 36, PALETTE["ink"], 26, anchor_x="center", anchor_y="center", bold=True, font_name=FONT_HEADER)
        t_sub = arcade.Text("1986 · ЧТ" if day % 2 else "1986 · СР", x + w / 2, y + 11, PALETTE["ink_soft"], 9, anchor_x="center", anchor_y="center", bold=True, font_name=FONT_MONO)
        cached = (t_month, t_num, t_sub)
        _CALENDAR_CACHE[key] = cached
    for t in cached:
        t.draw()


def draw_ritual_gauge(x: float, y: float, w: float, h: float, progress: int, max_val: int = 100) -> None:
    """Советский приборный индикатор тревоги со шкалой и делениями."""
    arcade.draw_lrbt_rectangle_filled(x, x + w, y, y + h, (26, 22, 18))
    arcade.draw_lrbt_rectangle_outline(x, x + w, y, y + h, PALETTE["gold"], 1)
    frac = max(0.0, min(1.0, progress / max(1, max_val)))
    fill_col = PALETTE["baize_hover"] if progress < 35 else (PALETTE["gold"] if progress < 70 else PALETTE["stamp_red"])
    if frac > 0:
        arcade.draw_lrbt_rectangle_filled(x + 2, x + 2 + (w - 4) * frac, y + 2, y + h - 2, fill_col)
    for mark in (0.25, 0.50, 0.75):
        mx = x + w * mark
        arcade.draw_line(mx, y, mx, y + h, (*PALETTE["paper_dark"], 170), 1)


def draw_trust_bar(x: float, y: float, w: float, h: float, relation: int) -> None:
    """Наглядная шкала доверия жителя (-100..+100)."""
    arcade.draw_lrbt_rectangle_filled(x, x + w, y, y + h, (32, 28, 24))
    arcade.draw_lrbt_rectangle_outline(x, x + w, y, y + h, PALETTE["slate_border"], 1)
    norm = max(0.0, min(1.0, (relation + 100.0) / 200.0))
    fill_col = PALETTE["stamp_red"] if relation < -10 else (PALETTE["gold"] if relation < 35 else PALETTE["baize_hover"])
    arcade.draw_lrbt_rectangle_filled(x + 2, x + 2 + (w - 4) * norm, y + 2, y + h - 2, fill_col)
    mid_x = x + w * 0.5
    arcade.draw_line(mid_x, y, mid_x, y + h, PALETTE["paper_dark"], 1)


class InkStampEffect:
    """Живой оттиск казённого штампа поверх экрана при важном решении."""

    def __init__(self, screen_w: int, screen_h: int):
        self.cx = screen_w * 0.5
        self.cy = screen_h * 0.56
        self.timer = 0.0
        self.duration = 1.35
        self.label = ""
        self.color = PALETTE["stamp_red"]
        self._text = arcade.Text(
            "", self.cx, self.cy, self.color, 16,
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_CONDENSED,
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
        x0, x1 = self.cx - bw / 2, self.cx + bw / 2
        y0, y1 = self.cy - bh / 2, self.cy + bh / 2
        arcade.draw_lrbt_rectangle_filled(x0, x1, y0, y1, (*PALETTE["paper"], min(240, alpha)))
        arcade.draw_lrbt_rectangle_outline(x0, x1, y0, y1, (*self.color, alpha), 3)
        arcade.draw_lrbt_rectangle_outline(x0 + 4, x1 - 4, y0 + 4, y1 - 4, (*self.color, alpha), 1)
        self._text.color = (*self.color, alpha)
        self._text.draw()


