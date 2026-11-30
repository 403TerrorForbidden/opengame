"""
Печатная машинка поверх PIL-рендера.

Видимый префикс перерисовывается тем же штатным рендером, что и весь
статичный текст игры, поэтому качество, позиция и переносы символов всегда
совпадают с финальным кадром. Никаких scissor-ножниц, карт символов и
ручных метрик: reveal(n) просто рисует первые n символов полного текста.

Префиксы во время печати кэшируются в изолированном эфемерном пуле, чтобы
не вытеснять текстуры постоянного UI; после окончания печати текстура
полного блока попадает в основной кэш.
"""

from __future__ import annotations

from .text_pil import CrispTextPil


class RevealText(CrispTextPil):
    """CrispTextPil с посимвольным появлением текста (эффект печатной машинки)."""

    def __init__(
        self,
        text: str,
        x: float,
        y: float,
        color: tuple[int, ...] = (234, 224, 184),
        font_size: int = 13,
        width: int = 0,
        align: str = "left",
        font_name: str | tuple[str, ...] | list[str] = ("PT Serif", "Oranienbaum", "DejaVu Serif"),
        bold: bool = False,
        italic: bool = False,
        anchor_x: str = "left",
        anchor_y: str = "baseline",
        multiline: bool = False,
        shadow: bool = False,
        max_lines: int = 0,
        max_height: int = 0,
        chars_per_sec: float = 55.0,
    ):
        self._full_raw = ""
        self._full_display = ""
        self._reveal_n = 0
        self._progress = 0.0
        self._chars_per_sec = max(1.0, float(chars_per_sec))
        super().__init__(
            text,
            x,
            y,
            color,
            font_size,
            width,
            align,
            font_name,
            bold,
            italic,
            anchor_x,
            anchor_y,
            multiline,
            shadow,
            max_lines,
            max_height,
            ephemeral=True,
        )

    @property
    def reveal_n(self) -> int:
        return self._reveal_n

    @reveal_n.setter
    def reveal_n(self, val: int) -> None:
        self.reveal(int(val))

    @property
    def reveal_total(self) -> int:
        return len(self._full_display)

    @property
    def is_typing(self) -> bool:
        return 0 < self._reveal_n < len(self._full_display)

    def set_full(self, new_raw: str) -> None:
        """Задаёт полный текст и запускает печать с нуля."""
        raw = "" if new_raw is None else str(new_raw)
        self._full_raw = raw
        self._raw_text = raw
        self.full_text = raw
        self._recompute_layout_text()
        self._full_display = self._display_text
        self._restart_reveal()

    def _restart_reveal(self) -> None:
        self._progress = 0.0
        self._reveal_n = 0
        self._display_text = ""

    def reveal(self, n: int) -> None:
        """Показывает первые n символов полного текста."""
        total = len(self._full_display)
        n = max(0, min(int(n), total))
        if n == self._reveal_n:
            return
        self._reveal_n = n
        self._display_text = self._full_display[:n]

    def reveal_all(self) -> None:
        """Мгновенно допечатывает текст."""
        self._progress = float(len(self._full_display))
        self.reveal(len(self._full_display))

    def update(self, delta_time: float) -> None:
        """Продвигает печать на delta_time секунд (вызывать из on_update сцены)."""
        total = len(self._full_display)
        if self._reveal_n >= total:
            return
        self._progress = min(
            float(total), self._progress + self._chars_per_sec * max(0.0, float(delta_time))
        )
        n = int(self._progress)
        if n > self._reveal_n:
            self.reveal(n)

    def prepare(self) -> None:
        """Предварительно рендерит полный блок в основной кэш (финал печати — без рывка)."""
        if not self._full_display:
            return
        saved_display = self._display_text
        saved_ephemeral = self.ephemeral
        self._display_text = self._full_display
        self.ephemeral = False
        try:
            super()._get_cached_texture()
        finally:
            self._display_text = saved_display
            self.ephemeral = saved_ephemeral

    @property
    def text(self) -> str:
        return self._display_text

    @text.setter
    def text(self, val: str) -> None:
        new_raw = "" if val is None else str(val)
        if not new_raw:
            self.set_full("")
            return
        if new_raw == self._full_raw:
            self.reveal_all()
            return
        self.set_full(new_raw)

    @CrispTextPil.width.setter
    def width(self, val: int) -> None:
        new_w = int(val) if val else 0
        if new_w == self._width:
            return
        self._width = new_w
        if self._full_raw:
            self._raw_text = self._full_raw
            self._recompute_layout_text()
            self._full_display = self._display_text
            total = len(self._full_display)
            self._progress = min(self._progress, float(total))
            self._reveal_n = min(self._reveal_n, total)
            self._display_text = self._full_display[: self._reveal_n]
        else:
            self._recompute_layout_text()

    def draw(self) -> None:
        total = len(self._full_display)
        if total <= 0 or self._reveal_n <= 0:
            return
        self.ephemeral = self._reveal_n < total
        super().draw()