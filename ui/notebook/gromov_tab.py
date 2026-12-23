"""Вкладка 4 раскрытой папки: полевой журнал лейтенанта П. Громова (8 глав)."""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from core.content.dialogues import GROMOV_CHAPTERS
from core.entities import GameState
from ui.layout import Rect, split_h, split_v
from ui.presenters.dossier_vm import build_gromov_chapters
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    PALETTE,
    CrispText,
    TypewriterActionItem,
    draw_hairline,
)


class GromovTabView:
    """Левая страница: оглавление 8 записей; правая: текст записи и заключения."""

    def __init__(
        self,
        screen_w: int,
        screen_h: int,
        *,
        content_rect: Rect | None = None,
        left_page_rect: Rect | None = None,
        right_page_rect: Rect | None = None,
    ):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.content = content_rect or Rect(48, 42, screen_w - 96, screen_h - 170)

        if left_page_rect is not None and right_page_rect is not None:
            left_page, right_page = left_page_rect, right_page_rect
        else:
            left_page, right_page = split_h(self.content, [-42, -58], gap=46)
        self._left_page = left_page
        self._right_page = right_page

        lh_r, self._list_r = split_v(left_page, [26, -1], gap=10)
        self.list_hdr = CrispText(
            "ЗАПИСИ ПОЛЕВОГО ЖУРНАЛА",
            lh_r.x,
            lh_r.cy,
            PALETTE["red_dim"],
            12,
            width=max(80, int(lh_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.ch_btns: list[TypewriterActionItem] = []

        title_r, meta_r, body_r, obs_hdr_r, obs_body_r = split_v(
            right_page, [28, 22, -1, 24, 108], gap=8
        )
        self._body_r = body_r
        self._obs_r = obs_body_r

        self.ch_title = CrispText(
            "",
            title_r.x,
            title_r.cy,
            PALETTE["red_dim"],
            16,
            width=max(80, int(title_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.ch_meta = CrispText(
            "",
            meta_r.x,
            meta_r.cy,
            PALETTE["ink_soft"],
            11,
            width=max(80, int(meta_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )
        self.ch_body = CrispText(
            "",
            body_r.x,
            body_r.top - 8,
            PALETTE["ink"],
            13,
            width=max(80, int(body_r.w)),
            multiline=True,
            max_lines=12,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.obs_hdr = CrispText(
            "ЗАКЛЮЧЕНИЯ СПЕЦИАЛИСТОВ",
            obs_hdr_r.x,
            obs_hdr_r.cy,
            PALETTE["red_dim"],
            12,
            width=max(80, int(obs_hdr_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.obs_body = CrispText(
            "",
            obs_body_r.x,
            obs_body_r.top - 2,
            PALETTE["ink_soft"],
            12,
            width=max(80, int(obs_body_r.w)),
            multiline=True,
            max_lines=5,
            anchor_y="top",
            font_name=FONT_BODY,
        )

    def rebuild(self, state: GameState, selected_chapter: int) -> int:
        chapters = build_gromov_chapters(state, GROMOV_CHAPTERS)
        unlocked = max(0, min(8, int(getattr(state, "gromov_chapter", 0) or 0)))
        if unlocked > 0 and selected_chapter > unlocked:
            selected_chapter = unlocked
        selected_chapter = max(1, min(8, selected_chapter))

        self.ch_btns.clear()
        btn_h = max(36.0, self._list_r.h / 8)
        for idx, ch in enumerate(chapters):
            by = self._list_r.top - btn_h - idx * btn_h
            lbl = f"{ch.chapter:02d}. {ch.title}"
            badge = "Открыта" if ch.unlocked else "Закрыта"
            self.ch_btns.append(
                TypewriterActionItem(
                    self._list_r.x,
                    by,
                    self._list_r.w,
                    btn_h,
                    lbl,
                    f"gromov_ch:{ch.chapter}",
                    font_size=12,
                    font_name=FONT_BOOK,
                    bold=(ch.chapter == selected_chapter),
                    badge=badge,
                    badge_color=PALETTE["ok_green"] if ch.unlocked else PALETTE["ink_muted"],
                    selected=(ch.chapter == selected_chapter),
                    flat_row=True,
                    tooltip_text=ch.title if ch.unlocked else "Откроется по ходу расследования",
                )
            )

        sel = chapters[selected_chapter - 1]
        if sel.unlocked:
            self.ch_title.text = f"Запись {sel.chapter} — {sel.title}"
            self.ch_meta.text = f"Подшита в дело · открыто {unlocked} из 8"
            self.ch_body.text = sel.note
        else:
            self.ch_title.text = f"Запись {sel.chapter} — не найдена"
            self.ch_meta.text = f"Ожидает поиска · открыто {unlocked} из 8"
            self.ch_body.text = (
                "Эти листы полевого журнала лейтенанта Петра Громова ещё не попали в дело. "
                "Проводите ночные обыски и беседуйте со свидетелями."
            )

        extra_obs = [
            f"— {n}"
            for n in getattr(state, "gromov_notes", ())
            if str(n).startswith(
                (
                    "[Наблюдение",
                    "[Показания",
                    "[Разбор",
                    "[Экспертиза",
                    "[Тайная",
                    "[Свидетельство",
                    "[Наводка",
                )
            )
        ]
        if extra_obs:
            self.obs_body.text = "\n".join(extra_obs[-4:])
        else:
            self.obs_body.text = (
                "Здесь появятся заключения врача, охотника и библиотекаря после разбора улик."
            )
        return selected_chapter

    def on_mouse_motion(self, x: float, y: float) -> tuple[list, list]:
        for b in self.ch_btns:
            b.on_mouse_motion(x, y)
        return list(self.ch_btns), [
            (self.ch_body, (self._body_r.x, self._body_r.y, self._body_r.right, self._body_r.top)),
            (self.obs_body, (self._obs_r.x, self._obs_r.y, self._obs_r.right, self._obs_r.top)),
        ]

    def draw(self, _arcade_mod) -> None:
        self.list_hdr.draw()
        draw_hairline(
            self._list_r.x,
            self._list_r.top,
            self._list_r.right,
            self._list_r.top,
            PALETTE["folder_dark"],
            1,
        )
        for b in self.ch_btns:
            b.draw()

        self.ch_title.draw()
        self.ch_meta.draw()
        draw_hairline(
            self._body_r.x,
            self._body_r.top + 4,
            self._body_r.right,
            self._body_r.top + 4,
            PALETTE["paper_rule"],
            1,
        )
        self.ch_body.draw()
        draw_hairline(
            self._obs_r.x,
            self._obs_r.top + 28,
            self._obs_r.right,
            self._obs_r.top + 28,
            PALETTE["paper_rule"],
            1,
        )
        self.obs_hdr.draw()
        self.obs_body.draw()
