"""Окно диалоговой стенограммы, баннер достижений и эффект мастичного штампа."""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from core.text_utils import paginate_text
from ui.crisp_text import (
    CrispText,
    RevealText,
    estimate_line_step,
    measure_text_width,
    wrap_text_by_pixel_width,
)
from ui.crisp_text.reveal import word_prefix_end
from ui.widgets.palette import FONT_BODY, FONT_HEADER, FONT_MONO, FONT_POSTER, PALETTE
from ui.widgets.primitives import draw_dossier_panel, draw_stamp_rect


class TypewriterDialogueBox:
    """Спокойный лист стенограммы на бумаге с отделённой шапкой и полными русскими подписями."""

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
        self.speed = 92.0
        self._last_shown_int = -1

        hdr_h = 36
        hdr_y = self.y + self.h - hdr_h // 2
        hdr_col = PALETTE["amber_dial"] if self.dark_mode else PALETTE["red_dim"]
        body_col = PALETTE["paper"] if self.dark_mode else PALETTE["ink"]
        hint_col = PALETTE["paper_dark"] if self.dark_mode else PALETTE["ink_soft"]

        self.stamp_text = CrispText(
            "",
            self.x + self.w - 16,
            self.y + 10,
            hint_col,
            12,
            anchor_x="right",
            anchor_y="bottom",
            bold=False,
            font_name=FONT_MONO,
        )
        self.speaker_text = CrispText(
            "",
            self.x + 20,
            hdr_y,
            hdr_col,
            13,
            width=max(140, int(self.w - 40)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        body_top = self.y + self.h - hdr_h - 16
        self.body_text = RevealText(
            "",
            self.x + 20,
            body_top,
            body_col,
            14,
            width=max(160, int(self.w - 40)),
            multiline=True,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self._next_text = RevealText(
            "",
            self.x + 20,
            body_top,
            body_col,
            14,
            width=max(160, int(self.w - 40)),
            multiline=True,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self._next_warm_pending = False
        self.page_hint_text = CrispText(
            "",
            self.x + 20,
            self.y + 10,
            PALETTE["red_dim"] if not self.dark_mode else PALETTE["amber_dial"],
            12,
            width=max(160, int(self.w - 180)),
            anchor_x="left",
            anchor_y="bottom",
            bold=True,
            font_name=FONT_MONO,
        )
        self.max_lines = self._compute_max_lines()

    def _compute_max_lines(self) -> int:
        avail_h = max(48.0, self.h - 82.0)
        step = estimate_line_step(self.body_text.font_size)
        return max(2, min(6, int(avail_h // step)))

    def _paginate_by_pixels(self, text: str) -> list[str]:
        self.max_lines = self._compute_max_lines()
        return paginate_text(
            text,
            max_lines_per_page=self.max_lines,
            wrap_fn=lambda block: wrap_text_by_pixel_width(
                block,
                max_width=self.body_text.width,
                font_name=FONT_BODY,
                font_size=self.body_text.font_size,
            ),
        )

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
                current = self.pages[self.page_idx].rstrip()
                continues = not current.endswith((".", "!", "?", "…", "»", "\"", "'"))
                prefix = "Продолжение · " if continues else ""
                self.page_hint_text.text = (
                    f"{prefix}Страница {self.page_idx + 1} из {len(self.pages)} · нажмите пробел"
                )
            else:
                self.page_hint_text.text = f"Страница {self.page_idx + 1} из {len(self.pages)}"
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
            "happy": "спокоен",
            "afraid": "встревожен",
            "angry": "раздражён",
            "neutral": "сдержан",
        }
        m_lbl = mood_map.get(mood, "")
        self.speaker_text.text = f"{speaker}" + (f" · {m_lbl}" if m_lbl else "")
        self.pages = self._paginate_by_pixels(f"«{text}»")
        self._start_page(0)

    def set_system_msg(self, text: str) -> None:
        self.speaker_text.text = "Дежурная часть"
        self.pages = self._paginate_by_pixels(text)
        self._start_page(0)

    def has_more_pages(self) -> bool:
        return self.page_idx + 1 < len(self.pages)

    def is_complete(self) -> bool:
        target = self._wrapped_full_text or self.full_text
        return self.shown_chars >= len(target) and not self.has_more_pages()

    def reveal_all(self) -> None:
        if not self.pages:
            return
        self._start_page(len(self.pages) - 1)
        target = self._wrapped_full_text or self.full_text
        self.shown_chars = float(len(target))
        self._last_shown_int = len(target)
        self.body_text.reveal(len(target))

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
        current = int(self.shown_chars)
        desired = min(
            len(target), int(current + self.speed * max(0.0, float(dt)))
        )
        n = word_prefix_end(target, current, desired)
        if n <= current:
            return
        self.shown_chars = float(n)
        if n == self._last_shown_int:
            return
        self._last_shown_int = n
        self.body_text.reveal(n)

    def draw(self) -> None:
        if arcade is None:
            return
        if self.dark_mode:
            ix, iy, iw, ih = self.x, self.y, self.w, self.h
            arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (20, 21, 18, 242))
            arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["slate_border"], 1)
            arcade.draw_line(ix + 12, iy + ih - 36, ix + iw - 12, iy + ih - 36, (64, 60, 52), 1)
        else:
            draw_dossier_panel(
                self.x,
                self.y,
                self.w,
                self.h,
                title_bar=True,
                ruled=False,
                margin_line=False,
            )

        if self.speaker_text.text:
            self.speaker_text.draw()
        if self.stamp_text.text:
            self.stamp_text.draw()
        if self.body_text.text:
            self.body_text.draw()
        if self.page_hint_text.text:
            self.page_hint_text.draw()


class AchievementBanner:
    """Архивная отметка в личном деле."""

    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.timer = 0.0
        self.title_txt = CrispText(
            "",
            round(screen_w - 376),
            round(screen_h - 82),
            PALETTE["red_dim"],
            12,
            width=346,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.desc_txt = CrispText(
            "",
            round(screen_w - 376),
            round(screen_h - 104),
            PALETTE["ink"],
            12,
            width=346,
            multiline=True,
            max_lines=3,
            anchor_y="top",
            font_name=FONT_BODY,
        )

    def show(self, title: str, desc: str) -> None:
        self.title_txt.text = f"Отметка в деле: {title}"
        self.desc_txt.text = desc
        self.timer = 5.0

    def update(self, dt: float) -> None:
        if self.timer > 0:
            self.timer = max(0.0, self.timer - dt)

    def draw(self) -> None:
        if self.timer <= 0 or arcade is None:
            return
        draw_dossier_panel(self.screen_w - 392, self.screen_h - 160, 372, 98)
        self.title_txt.draw()
        self.desc_txt.draw()


class InkStampEffect:
    """Оттиск казённого штампа поверх экрана (ширина строго по measure_text_width)."""

    def __init__(self, screen_w: int, screen_h: int):
        self.cx = round(screen_w * 0.5)
        self.cy = round(screen_h * 0.56)
        self.timer = 0.0
        self.duration = 1.25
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
        self._text.color = (*self.color, 255)

    def update(self, dt: float) -> None:
        if self.timer > 0:
            self.timer = max(0.0, self.timer - dt)

    def draw(self) -> None:
        if self.timer <= 0 or not self.label or arcade is None:
            return
        alpha = int(255 * min(1.0, self.timer / 0.45))
        tw = measure_text_width(self.label, font_name=FONT_POSTER, font_size=18, bold=True)
        bw = max(220, round(tw + 56))
        bh = 58
        x0, y0 = self.cx - bw // 2, self.cy - bh // 2
        draw_stamp_rect(
            x0,
            y0,
            bw,
            bh,
            (*self.color, alpha),
            fill=(*PALETTE["paper"], min(244, alpha)),
        )
        self._text.draw_with_alpha(alpha)
