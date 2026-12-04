"""Окно диалоговой стенограммы, баннер достижений и эффект сургучного/мастичного штампа."""

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.crisp_text import CrispText, RevealText, estimate_line_step, wrap_text_by_pixel_width
from ui.widgets.palette import FONT_BODY, FONT_HEADER, FONT_MONO, FONT_POSTER, PALETTE
from ui.widgets.primitives import draw_dossier_panel


class TypewriterDialogueBox:
    """Протокол допроса на состаренной бумаге СССР 1986 г. с постраничной пагинацией."""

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
        self._last_shown_int = -1

        hdr_y = self.y + self.h - 17
        hdr_col = PALETTE["amber_dial"] if self.dark_mode else PALETTE["red_dim"]
        body_col = PALETTE["paper"] if self.dark_mode else PALETTE["ink"]
        hint_col = PALETTE["paper_dark"] if self.dark_mode else PALETTE["ink_soft"]

        self.stamp_text = CrispText(
            "ПРОТОКОЛ // ЗАРЯ-12",
            self.x + self.w - 16,
            self.y + 11,
            hint_col,
            12,
            anchor_x="right",
            anchor_y="bottom",
            bold=True,
            font_name=FONT_MONO,
        )
        self.speaker_text = CrispText(
            "",
            self.x + 28,
            hdr_y,
            hdr_col,
            13,
            width=max(140, int(self.w - 60)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.body_text = RevealText(
            "",
            self.x + 28,
            self.y + self.h - 42,
            body_col,
            14,
            width=max(160, int(self.w - 56)),
            multiline=True,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self._next_text = RevealText(
            "",
            self.x + 28,
            self.y + self.h - 42,
            body_col,
            14,
            width=max(160, int(self.w - 56)),
            multiline=True,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self._next_warm_pending = False
        self.page_hint_text = CrispText(
            "",
            self.x + 28,
            self.y + 11,
            PALETTE["red_dim"] if not self.dark_mode else PALETTE["amber_dial"],
            12,
            width=max(140, int(self.w - 230)),
            anchor_x="left",
            anchor_y="bottom",
            bold=True,
            font_name=FONT_MONO,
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
        self._last_shown_int = -1
        self.body_text.set_full(self._wrapped_full_text)
        self.body_text.prepare()
        self._next_warm_pending = self.has_more_pages()
        self._sync_page_hint()

    def _sync_page_hint(self) -> None:
        if len(self.pages) > 1:
            if self.page_idx + 1 < len(self.pages):
                self.page_hint_text.text = (
                    f"ЛИСТ {self.page_idx + 1}/{len(self.pages)} · [ПРОБЕЛ >>]"
                )
            else:
                self.page_hint_text.text = f"ЛИСТ {self.page_idx + 1}/{len(self.pages)}"
        else:
            self.page_hint_text.text = ""

    def reset(self) -> None:
        self.pages = [""]
        self.page_idx = 0
        self.full_text = ""
        self._wrapped_full_text = ""
        self.shown_chars = 0.0
        self._last_shown_int = -1
        self.body_text.set_full("")
        self._next_text.set_full("")
        self._next_warm_pending = False
        self.speaker_text.text = ""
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
            self._last_shown_int = len(target)
            self.body_text.reveal(len(target))
            return True
        if self.has_more_pages():
            self._start_page(self.page_idx + 1)
            return True
        return False

    def update(self, dt: float) -> None:
        target = self._wrapped_full_text or self.full_text
        if self._next_warm_pending and len(target) > 0:
            if self.shown_chars >= len(target):
                self._next_warm_pending = False
                if self.has_more_pages():
                    self._next_text.set_full(self.pages[self.page_idx + 1])
                    self._next_text.prepare()
        if self.shown_chars >= len(target):
            return
        self.shown_chars = min(float(len(target)), self.shown_chars + self.speed * dt)
        n = int(self.shown_chars)
        if n == self._last_shown_int:
            return
        self._last_shown_int = n
        self.body_text.reveal(n)

    def draw(self) -> None:
        if self.dark_mode:
            ix, iy, iw, ih = self.x, self.y, self.w, self.h
            arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (16, 17, 15, 240))
            arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["slate_border"], 1)
            arcade.draw_line(ix + 12, iy + ih - 34, ix + iw - 12, iy + ih - 34, (58, 56, 48), 1)
        else:
            draw_dossier_panel(
                self.x, self.y, self.w, self.h, title_bar=True, ruled=True, margin_line=True
            )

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
            "",
            round(screen_w - 395),
            round(screen_h - 82),
            PALETTE["red_dim"],
            13,
            width=365,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.desc_txt = CrispText(
            "",
            round(screen_w - 395),
            round(screen_h - 106),
            PALETTE["ink"],
            12,
            width=365,
            multiline=True,
            max_lines=3,
            anchor_y="top",
            font_name=FONT_BODY,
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
            "",
            self.cx,
            self.cy,
            self.color,
            18,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_POSTER,
        )

    def trigger(self, label: str, is_positive: bool = True) -> None:
        self.label = label.upper()
        self.color = PALETTE["baize_hover"] if is_positive else PALETTE["stamp_red"]
        self.timer = self.duration
        self._text.text = self.label
        # Фиксируем ПОЛНУЮ альфу один раз: текстура рендерится в кэш ровно один раз
        # (и переиспользуется между вызовами того же текста). Появление/затухание
        # делаем draw-параметром alpha в draw_with_alpha — без кадрового перерендера.
        self._text.color = (*self.color, 255)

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
        # Раньше: self._text.color = (*self.color, alpha) каждый кадр -> сигнатура
        # текстуры менялась на каждом кадре (~81 кадр) -> полный PIL-перерендер +
        # новая текстура + заливка в атлас КАЖДЫЙ кадр (~1.35 с) -> фризы и
        # ускоренный рост атласа с его передвоениями.
        self._text.draw_with_alpha(alpha)