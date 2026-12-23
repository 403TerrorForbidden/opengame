from __future__ import annotations

import io
from dataclasses import replace
from pathlib import Path
from xml.etree import ElementTree as ET
from zipfile import BadZipFile

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from core.text_utils import paginate_text
from data.case_instruction import (
    CaseInstruction,
    InstructionParagraph,
    load_case_instruction,
)
from ui.crisp_text import estimate_line_step, wrap_text_by_pixel_width
from ui.kit import ModalFrame
from ui.layout import Rect, split_h
from ui.widgets import (
    FONT_MONO,
    PALETTE,
    CrispText,
    UIButton,
    draw_hairline,
)


class CaseInstructionOverlay:
    """Paper-like, paginated view of the styled DOCX case instruction."""

    def __init__(
        self,
        screen_w: int = 1280,
        screen_h: int = 720,
        document_path: str | Path | None = None,
    ):
        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self.document = self._read_document(document_path)
        self.modal = ModalFrame(
            self.screen_w,
            self.screen_h,
            1080,
            650,
            "СЛУЖЕБНЫЙ ИНСТРУКТАЖ",
            theme="paper",
            subtitle="Дело № 14/1986 · совхоз «Заря-12»",
        )
        self.open = False
        self.page = 0
        content = self.modal.content_rect
        self._text_rect = Rect(
            content.x + 18,
            content.y + 54,
            max(320, content.w - 220),
            max(160, content.h - 92),
        )
        self._stamp_center = (content.right - 94, content.top - 94)
        self._stamp_caption = CrispText(
            "ДЕЛО № 14/1986",
            content.right - 94,
            content.top - 184,
            PALETTE["red_dim"],
            11,
            width=164,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        nav_y = content.y + 12
        nav_rect = Rect(content.x + 18, nav_y, max(320, content.w - 36), 32)
        prev_r, next_r, page_r = split_h(nav_rect, [130, 130, -1], gap=24)
        self.prev_btn = UIButton(
            prev_r.x,
            prev_r.y,
            prev_r.w,
            prev_r.h,
            "Назад",
            "instruction_prev",
            font_size=12,
            font_name=FONT_MONO,
        )
        self.next_btn = UIButton(
            next_r.x,
            next_r.y,
            next_r.w,
            next_r.h,
            "Далее",
            "instruction_next",
            font_size=12,
            font_name=FONT_MONO,
        )
        self.page_lbl = CrispText(
            "",
            page_r.cx,
            nav_y + 16,
            PALETTE["ink_soft"],
            12,
            width=max(80, int(page_r.w)),
            anchor_x="center",
            anchor_y="center",
            align="center",
            font_name=FONT_MONO,
        )
        self.stamp_tex = self._load_stamp()
        self.pages = self._paginate()
        self._text_items: list[tuple[CrispText, InstructionParagraph, int, int]] = []
        self._show_page()

    def _read_document(self, path: str | Path | None) -> CaseInstruction:
        try:
            return load_case_instruction(path)
        except (OSError, KeyError, ET.ParseError, BadZipFile):
            return CaseInstruction(
                paragraphs=(
                    InstructionParagraph("Не удалось прочитать инструктаж.", bold=True),
                    InstructionParagraph(
                        "Проверьте, что файл «Инструкция.docx» находится рядом с main.py."
                    ),
                )
            )

    def _load_stamp(self):
        if arcade is None or not self.document.image_bytes:
            return None
        try:
            return arcade.load_texture(io.BytesIO(self.document.image_bytes))
        except Exception:
            return None

    def _lines(self, paragraph: InstructionParagraph) -> list[str]:
        if not paragraph.text:
            return [""]
        return wrap_text_by_pixel_width(
            paragraph.text,
            max_width=self._text_rect.w,
            font_name=FONT_MONO,
            font_size=paragraph.font_size,
            bold=paragraph.bold,
            italic=paragraph.italic,
        )

    def _height(self, paragraph: InstructionParagraph) -> int:
        if not paragraph.text:
            return 8
        return len(self._lines(paragraph)) * estimate_line_step(paragraph.font_size) + 8

    def _paginate(self) -> list[tuple[InstructionParagraph, ...]]:
        pages: list[tuple[InstructionParagraph, ...]] = []
        current: list[InstructionParagraph] = []
        used = 0
        available = max(1, int(self._text_rect.h))

        def flush() -> None:
            nonlocal current, used
            if current:
                pages.append(tuple(current))
            current = []
            used = 0

        for paragraph in self.document.paragraphs:
            height = self._height(paragraph)
            if current and used + height > available:
                flush()
            if height > available and paragraph.text:
                step = estimate_line_step(paragraph.font_size)
                max_lines = max(1, (available - 8) // step)
                chunks = paginate_text(
                    paragraph.text,
                    max_lines_per_page=max_lines,
                    preserve_sentences=False,
                    wrap_fn=lambda block: wrap_text_by_pixel_width(
                        block,
                        max_width=self._text_rect.w,
                        font_name=FONT_MONO,
                        font_size=paragraph.font_size,
                        bold=paragraph.bold,
                        italic=paragraph.italic,
                    ),
                )
                for chunk in chunks:
                    part = replace(paragraph, text=chunk)
                    part_height = self._height(part)
                    if current and used + part_height > available:
                        flush()
                    current.append(part)
                    used += part_height
                continue
            current.append(paragraph)
            used += height
        flush()
        return pages or [(InstructionParagraph("Инструктаж пуст.", bold=True),)]

    def _show_page(self) -> None:
        self._text_items.clear()
        y = int(self._text_rect.top)
        for paragraph in self.pages[self.page]:
            if not paragraph.text:
                y -= 8
                continue
            lines = self._lines(paragraph)
            height = len(lines) * estimate_line_step(paragraph.font_size)
            text = CrispText(
                paragraph.text,
                self._text_rect.x,
                y,
                PALETTE["ink"],
                paragraph.font_size,
                width=max(120, int(self._text_rect.w)),
                multiline=True,
                anchor_y="top",
                font_name=FONT_MONO,
                bold=paragraph.bold,
                italic=paragraph.italic,
            )
            self._text_items.append((text, paragraph, height, y))
            y -= height + 8
        self.page_lbl.text = f"Лист {self.page + 1} из {len(self.pages)}"
        self.prev_btn.set_enabled(self.page > 0)
        self.next_btn.set_enabled(self.page + 1 < len(self.pages))

    def open_view(self) -> None:
        self.page = 0
        self.open = True
        self._show_page()

    def close(self) -> None:
        self.open = False

    def next_page(self) -> None:
        if self.page + 1 < len(self.pages):
            self.page += 1
            self._show_page()

    def prev_page(self) -> None:
        if self.page > 0:
            self.page -= 1
            self._show_page()

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.modal.on_mouse_motion(x, y)
        self.prev_btn.on_mouse_motion(x, y)
        self.next_btn.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float) -> bool:
        if not self.open:
            return False
        if self.modal.close_btn.contains(x, y) or self.modal.is_outside(x, y):
            self.close()
        elif self.prev_btn.contains(x, y):
            self.prev_page()
        elif self.next_btn.contains(x, y):
            self.next_page()
        return True

    def on_key_press(self, key: int) -> bool:
        if not self.open or arcade is None:
            return False
        if key == arcade.key.ESCAPE:
            self.close()
            return True
        if key in (arcade.key.SPACE, arcade.key.ENTER, getattr(arcade.key, "RIGHT", -1)):
            self.next_page()
            return True
        if key == getattr(arcade.key, "LEFT", -2):
            self.prev_page()
            return True
        return False

    def draw(self) -> None:
        if arcade is None or not self.open:
            return
        self.modal.draw_backdrop_and_frame()
        for text, paragraph, height, y in self._text_items:
            text.draw()
            if paragraph.underline:
                arcade.draw_line(
                    self._text_rect.x,
                    y - height + 2,
                    self._text_rect.right,
                    y - height + 2,
                    PALETTE["folder_dark"],
                    1,
                )
        if self.stamp_tex is not None:
            arcade.draw_texture_rect(
                self.stamp_tex,
                arcade.XYWH(*self._stamp_center, 132, 132),
            )
        self._stamp_caption.draw()
        draw_hairline(
            self.modal.content_rect.x + 18,
            self.modal.content_rect.y + 50,
            self.modal.content_rect.right - 18,
            self.modal.content_rect.y + 50,
            PALETTE["paper_rule"],
            1,
        )
        self.prev_btn.draw()
        self.next_btn.draw()
        self.page_lbl.draw()
