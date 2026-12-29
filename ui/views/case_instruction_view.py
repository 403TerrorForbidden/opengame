from __future__ import annotations

import sys
from pathlib import Path

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.widgets import FONT_MONO, PALETTE, CrispText, UIButton


def _resolve_asset(rel_path: str) -> Path:
    """Находит файл как при запуске из исходников, так и внутри сборки Nuitka."""
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[2]))
    candidate = base / rel_path
    if candidate.exists():
        return candidate
    return Path(sys.argv[0]).resolve().parent / rel_path


class CaseInstructionOverlay:
    """Крупный просмотрщик страниц инструктажа с вертикальной прокруткой."""

    def __init__(
        self,
        screen_w: int = 1280,
        screen_h: int = 720,
        document_path: str | Path | None = None,
    ):
        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self.open = False
        self.page = 0
        self.scroll_y = 0.0

        self.pages = self._load_pages()

        # Широкий лист (84% ширины экрана) для комфортного чтения текста
        self.view_w = min(1080, int(self.screen_w * 0.84))
        self.view_h = self.screen_h - 84
        self.view_x = (self.screen_w - self.view_w) // 2
        self.view_y = 58  # оставляем место снизу под панель управления

        # Масштабируем высоту листа А4 пропорционально широкой области просмотра
        self.doc_w = self.view_w
        self.doc_h = int(self.doc_w * 1.414)
        self.max_scroll = max(0.0, float(self.doc_h - self.view_h))

        nav_y = 14
        btn_w = 135
        cx = self.screen_w // 2
        self.prev_btn = UIButton(
            cx - btn_w - 80,
            nav_y,
            btn_w,
            32,
            "← Лист 1",
            "instruction_prev",
            font_size=12,
            font_name=FONT_MONO,
        )
        self.next_btn = UIButton(
            cx + 80,
            nav_y,
            btn_w,
            32,
            "Лист 2 →",
            "instruction_next",
            font_size=12,
            font_name=FONT_MONO,
        )
        self.close_btn = UIButton(
            self.view_x + self.view_w + 14,
            self.view_y + self.view_h - 36,
            36,
            36,
            "✕",
            "instruction_close",
            font_size=15,
            font_name=FONT_MONO,
        )
        self.page_lbl = CrispText(
            "",
            cx,
            nav_y + 16,
            PALETTE["paper"],
            12,
            width=150,
            anchor_x="center",
            anchor_y="center",
            align="center",
            font_name=FONT_MONO,
        )
        self._update_controls()

    def _load_pages(self) -> list:
        if arcade is None:
            return []
        textures = []
        for idx in (1, 2):
            p = _resolve_asset(f"assets/instruction_page_{idx}.jpg")
            if p.exists():
                textures.append(arcade.load_texture(str(p)))
        return textures

    def _update_controls(self) -> None:
        total = max(1, len(self.pages))
        self.page_lbl.text = f"Лист {self.page + 1} / {total}"
        self.prev_btn.set_enabled(self.page > 0)
        self.next_btn.set_enabled(self.page + 1 < len(self.pages))

    def open_view(self) -> None:
        self.page = 0
        self.scroll_y = 0.0
        self.open = True
        self._update_controls()

    def close(self) -> None:
        self.open = False

    def next_page(self) -> None:
        if self.page + 1 < len(self.pages):
            self.page += 1
            self.scroll_y = 0.0
            self._update_controls()

    def prev_page(self) -> None:
        if self.page > 0:
            self.page -= 1
            self.scroll_y = 0.0
            self._update_controls()

    def _scroll(self, delta: float) -> None:
        self.scroll_y = max(0.0, min(self.max_scroll, self.scroll_y + delta))

    def on_mouse_scroll(self, x: float, y: float, scroll_x: float, scroll_y: float) -> bool:
        if not self.open:
            return False
        self._scroll(-scroll_y * 65.0)
        return True

    def on_mouse_motion(self, x: float, y: float) -> None:
        if not self.open:
            return
        self.prev_btn.on_mouse_motion(x, y)
        self.next_btn.on_mouse_motion(x, y)
        self.close_btn.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float) -> bool:
        if not self.open:
            return False
        if self.close_btn.contains(x, y):
            self.close()
        elif self.prev_btn.contains(x, y):
            self.prev_page()
        elif self.next_btn.contains(x, y):
            self.next_page()
        else:
            in_view = (
                self.view_x <= x <= self.view_x + self.view_w
                and self.view_y <= y <= self.view_y + self.view_h
            )
            if not in_view:
                self.close()
        return True

    def on_key_press(self, key: int) -> bool:
        if not self.open or arcade is None:
            return False
        if key == arcade.key.ESCAPE:
            self.close()
            return True
        if key == arcade.key.DOWN:
            self._scroll(80.0)
            return True
        if key == arcade.key.UP:
            self._scroll(-80.0)
            return True
        if key in (arcade.key.SPACE, arcade.key.ENTER, arcade.key.RIGHT):
            self.next_page()
            return True
        if key == arcade.key.LEFT:
            self.prev_page()
            return True
        return False

    def draw(self) -> None:
        if arcade is None or not self.open:
            return
        # Затемнение фона меню
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (0, 0, 0, 220))

        # Тень и подложка окна просмотра
        arcade.draw_lrbt_rectangle_filled(
            self.view_x + 6,
            self.view_x + self.view_w + 6,
            self.view_y - 6,
            self.view_y + self.view_h - 6,
            (0, 0, 0, 190),
        )
        arcade.draw_lrbt_rectangle_filled(
            self.view_x,
            self.view_x + self.view_w,
            self.view_y,
            self.view_y + self.view_h,
            PALETTE["paper"],
        )

        # Обрезаем отрисовку строго рамками окна просмотра (scissor)
        ctx = arcade.get_window().ctx
        prev_scissor = ctx.scissor
        ctx.scissor = (self.view_x, self.view_y, self.view_w, self.view_h)
        try:
            if self.pages:
                doc_cx = self.view_x + self.doc_w // 2
                # При scroll_y=0 верх документа совпадает с верхом окна просмотра
                doc_top = self.view_y + self.view_h + self.scroll_y
                doc_cy = doc_top - self.doc_h // 2
                arcade.draw_texture_rect(
                    self.pages[self.page],
                    arcade.XYWH(doc_cx, doc_cy, self.doc_w, self.doc_h),
                )
        finally:
            ctx.scissor = prev_scissor

        # Тонкая рамка вокруг документа и полоса прокрутки справа
        arcade.draw_lrbt_rectangle_outline(
            self.view_x,
            self.view_x + self.view_w,
            self.view_y,
            self.view_y + self.view_h,
            PALETTE["paper_rule"],
            2,
        )
        if self.max_scroll > 0:
            bar_h = max(36, int(self.view_h * (self.view_h / self.doc_h)))
            ratio = self.scroll_y / self.max_scroll
            bar_y = (self.view_y + self.view_h - bar_h) - ratio * (self.view_h - bar_h)
            arcade.draw_lrbt_rectangle_filled(
                self.view_x + self.view_w - 8,
                self.view_x + self.view_w - 2,
                bar_y,
                bar_y + bar_h,
                PALETTE["folder_dark"],
            )

        self.prev_btn.draw()
        self.next_btn.draw()
        self.close_btn.draw()
        self.page_lbl.draw()
