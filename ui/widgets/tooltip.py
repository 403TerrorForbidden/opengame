"""
Всплывающая подсказка HoverTooltip: полный текст обрезанных строк без перезамера на каждом кадре.
"""

from typing import TYPE_CHECKING, TypeAlias

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.crisp_text import CrispText, measure_text_width, wrap_text_by_pixel_width

if TYPE_CHECKING:
    from ui.crisp_text.text import CrispTextGpu
    from ui.crisp_text.text_pil import CrispTextPil

    CrispTextAny: TypeAlias = CrispTextPil | CrispTextGpu

from ui.widgets.palette import FONT_BODY, FONT_HEADER, PALETTE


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
            "",
            0,
            0,
            PALETTE["red_dim"],
            12,
            width=self.max_w - 24,
            bold=True,
            anchor_y="top",
            font_name=FONT_HEADER,
        )
        self.body_txt = CrispText(
            "",
            0,
            0,
            PALETTE["ink"],
            12,
            width=self.max_w - 24,
            multiline=True,
            max_lines=7,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        # Кэш габаритов подсказки, чтобы не перемерять текст на каждом кадре
        self._layout_sig: tuple | None = None
        self._layout_box: tuple[int, int, int, int] = (0, 0, 0, 0)
        self._layout_title_h = 0
        self._layout_body_h = 0

    def clear(self) -> None:
        self.visible = False
        self.title_txt.text = ""
        self.body_txt.text = ""
        self._layout_sig = None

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
        extra_texts: list[tuple["CrispTextAny", tuple[float, float, float, float]]] | None = None,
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

    @staticmethod
    def _exact_block_size(txt: "CrispTextAny") -> tuple[float, int]:
        """Фактические размеры отрендеренной текстуры (с запасным fallback на оценку).

        Оценка measure_rendered_height() занижает высоту PIL-рендера (реальные
        ascent/descent шрифта выше шага estimate_line_step), из-за чего текст
        вылезал за нижнюю грань бокса подсказки.
        """
        w_fn = getattr(txt, "measure_rendered_width_exact", None)
        h_fn = getattr(txt, "measure_rendered_height_exact", None)
        if w_fn is not None and h_fn is not None:
            try:
                return float(w_fn()), int(h_fn())
            except Exception:
                pass
        return float(txt.measure_pixel_width()), int(txt.measure_rendered_height())

    def _compute_layout(self) -> None:
        """Пересчитывает габариты подсказки только при смене содержимого (кэш)."""
        has_title = bool(self.title_txt.text)
        has_body = bool(self.body_txt.text)
        sig = (self.title_txt.text, self.body_txt.text, has_title, has_body)
        if sig == self._layout_sig:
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
                (
                    measure_text_width(ln, self.body_txt.font_name, self.body_txt.font_size)
                    for ln in lines
                ),
                default=0.0,
            )
        ex_w_title, ex_h_title = self._exact_block_size(self.title_txt) if has_title else (0.0, 0)
        ex_w_body, ex_h_body = self._exact_block_size(self.body_txt) if has_body else (0.0, 0)
        box_w = max(180, min(self.max_w, round(max(w_title, w_body, ex_w_title, ex_w_body)) + 26))
        h_title = (int(ex_h_title) + 4) if has_title else 0
        h_body = int(ex_h_body)
        box_h = max(36, 18 + h_title + h_body)

        self._layout_sig = sig
        self._layout_box = (box_w, box_h, h_title, h_body)
        self._layout_title_h = h_title
        self._layout_body_h = h_body

    def draw(self) -> None:
        if not self.visible or arcade is None:
            return
        has_title = bool(self.title_txt.text)
        has_body = bool(self.body_txt.text)
        if not (has_title or has_body):
            return

        self._compute_layout()
        box_w, box_h, h_title, _h_body = self._layout_box

        bx = round(self.mouse_x + 16)
        by = round(self.mouse_y - box_h - 14)
        if bx + box_w > self.screen_w - 10:
            bx = round(self.mouse_x - box_w - 14)
        bx = max(10, min(self.screen_w - box_w - 10, bx))
        if by < 10:
            by = round(self.mouse_y + 18)
        by = max(10, min(self.screen_h - box_h - 10, by))

        arcade.draw_lrbt_rectangle_filled(
            bx + 3, bx + box_w + 3, by - 3, by + box_h - 3, (*PALETTE["shadow"], 185)
        )
        arcade.draw_lrbt_rectangle_filled(bx, bx + box_w, by, by + box_h, (*PALETTE["paper"], 252))
        arcade.draw_lrbt_rectangle_outline(
            bx, bx + box_w, by, by + box_h, PALETTE["folder_dark"], 2
        )
        arcade.draw_lrbt_rectangle_outline(
            bx + 3, bx + box_w - 3, by + 3, by + box_h - 3, (*PALETTE["ink_soft"], 120), 1
        )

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
