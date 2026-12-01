"""Вкладка 4 Журнала дела: Архив полевого журнала лейтенанта П. Громова (8 глав)."""

from core.entities import GameState
from core.content.dialogues import GROMOV_CHAPTERS
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    TypewriterActionItem,
)


class GromovTabView:
    """Архив записей Громова и заключений специалистов."""

    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.list_hdr = CrispText(
            "АРХИВ ЛЕЙТЕНАНТА ГРОМОВА (8 ГЛАВ)",
            58,
            screen_h - 142,
            PALETTE["red_dim"],
            13,
            width=386,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.ch_btns: list[TypewriterActionItem] = []
        self.ch_title = CrispText(
            "",
            468,
            screen_h - 144,
            PALETTE["red_dim"],
            15,
            width=746,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.ch_meta = CrispText(
            "",
            468,
            screen_h - 170,
            PALETTE["ink_soft"],
            12,
            width=746,
            bold=True,
            font_name=FONT_MONO,
        )
        self.ch_body = CrispText(
            "",
            468,
            screen_h - 204,
            PALETTE["ink"],
            13,
            width=746,
            multiline=True,
            max_lines=10,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.obs_hdr = CrispText(
            "СПЕЦИАЛЬНЫЕ НАБЛЮДЕНИЯ И РАЗБОР ЗАЦЕПОК:",
            468,
            224,
            PALETTE["red_dim"],
            12,
            width=746,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.obs_body = CrispText(
            "",
            468,
            198,
            PALETTE["ink_soft"],
            12,
            width=746,
            multiline=True,
            max_lines=5,
            anchor_y="top",
            font_name=FONT_BODY,
        )

    def rebuild(self, state: GameState, selected_chapter: int) -> int:
        self.ch_btns.clear()
        unlocked = max(0, min(8, int(getattr(state, "gromov_chapter", 0))))
        if unlocked > 0 and selected_chapter > unlocked:
            selected_chapter = unlocked
        selected_chapter = max(1, min(8, selected_chapter))

        for ch_num in range(1, 9):
            ch_data = GROMOV_CHAPTERS.get(ch_num, {"title": f"Глава {ch_num}", "note": ""})
            is_open = ch_num <= unlocked
            is_sel = ch_num == selected_chapter
            btn_y = self.screen_h - 204 - (ch_num - 1) * 48
            lbl = f"{ch_num:02d}. {ch_data['title']}" if is_open else f"{ch_num:02d}. [ЗАСЕКРЕЧЕНО]"
            badge = "ОТКР." if is_open else "ЗАКР."
            tip = ch_data["title"] if is_open else "Откроется по мере расследования и ночных смен"
            self.ch_btns.append(
                TypewriterActionItem(
                    56,
                    btn_y,
                    384,
                    38,
                    lbl,
                    f"gromov_ch:{ch_num}",
                    font_size=12,
                    font_name=FONT_BOOK,
                    bold=is_sel,
                    badge=badge,
                    selected=is_sel,
                    tooltip_text=tip,
                )
            )

        sel_data = GROMOV_CHAPTERS.get(selected_chapter, {"title": "", "note": ""})
        if selected_chapter <= unlocked:
            self.ch_title.text = f"ЗАПИСЬ № {selected_chapter}/8 — {sel_data['title'].upper()}"
            self.ch_meta.text = f"СТАТУС: ПОДШИТА В ДЕЛО  |  ОТКРЫТО ГЛАВ: {unlocked}/8"
            self.ch_body.text = sel_data["note"]
        else:
            self.ch_title.text = f"ЗАПИСЬ № {selected_chapter}/8 — МАТЕРИАЛ НЕ НАЙДЕН"
            self.ch_meta.text = f"СТАТУС: ОЖИДАЕТ ПОИСКА  |  ОТКРЫТО ГЛАВ: {unlocked}/8"
            self.ch_body.text = (
                "Эти листы полевого журнала лейтенанта П. Громова ещё не попали в дело. "
                "Проводите ночные обыски, сопоставляйте показания и допрашивайте свидетелей."
            )

        extra_obs = [
            f"• {n}"
            for n in state.gromov_notes
            if n.startswith(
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
            self.obs_body.text = "Дополнительные заключения специалистов (врач, охотник, библиотекарь) появятся здесь после разбора улик и зацепок."
        return selected_chapter

    def on_mouse_motion(self, x: float, y: float) -> tuple[list, list]:
        for b in self.ch_btns:
            b.on_mouse_motion(x, y)
        extras = [
            (self.ch_title, (464, self.screen_h - 162, 1220, self.screen_h - 126)),
            (self.ch_body, (464, 240, 1220, self.screen_h - 200)),
            (self.obs_body, (464, 52, 1220, 202)),
        ]
        return list(self.ch_btns), extras

    def draw(self, arcade_mod) -> None:
        arcade_mod.draw_line(452, 44, 452, self.screen_h - 122, (*PALETTE["folder_dark"], 140), 1)
        self.list_hdr.draw()
        for b in self.ch_btns:
            b.draw()
        self.ch_title.draw()
        self.ch_meta.draw()
        arcade_mod.draw_line(
            468, self.screen_h - 190, 1214, self.screen_h - 190, (*PALETTE["paper_rule"], 170), 1
        )
        self.ch_body.draw()
        arcade_mod.draw_line(468, 240, 1214, 240, (*PALETTE["folder_dark"], 120), 1)
        self.obs_hdr.draw()
        self.obs_body.draw()
