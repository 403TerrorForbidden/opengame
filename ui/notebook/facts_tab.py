"""
Вкладка 5 Журнала дела: Протокол ночных показаний и ручная сверка противоречий.
"""

from core.entities import GameState
from ui.widgets import (
    FONT_BODY,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    TypewriterActionItem,
    UIButton,
    draw_dossier_panel,
)


class FactsTabView:
    """Список показаний с фильтром по жителю, прокруткой и кнопкой сверки 2 записей."""

    def __init__(
        self,
        screen_w: int,
        screen_h: int,
        compare_btn_rect: tuple[int, int, int, int] = (492, 48, 340, 38),
        tooltip_bg_rect: tuple[int, int, int, int] = (492, 98, 728, 102),
    ):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.page_size = 6
        self.scroll_up_btn = TypewriterActionItem(
            492,
            screen_h - 156,
            122,
            26,
            "[^] Новее",
            "up",
            font_size=12,
            font_name=FONT_MONO,
            align="center",
        )
        self.scroll_down_btn = TypewriterActionItem(
            620,
            screen_h - 156,
            122,
            26,
            "[v] Раньше",
            "down",
            font_size=12,
            font_name=FONT_MONO,
            align="center",
        )
        self.facts_filter_btn = TypewriterActionItem(
            750,
            screen_h - 156,
            224,
            26,
            "Фильтр: ВСЕ",
            "facts_filter_clear",
            font_size=12,
            font_name=FONT_MONO,
            align="center",
            tooltip_text="Кликните по жителю слева для отбора его показаний или нажмите здесь для сброса.",
        )
        self.compare_btn = UIButton(
            *compare_btn_rect,
            "Сверить 2 выделенные записи",
            "compare",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.page_info_text = CrispText(
            "", 984, screen_h - 144, PALETTE["ink"], 13, width=240, bold=True, font_name=FONT_MONO
        )
        self.howto_text = CrispText(
            "УЛИКА/ПОКАЗАНИЯ: выделите 2 записи об одном человеке и сверьте → противоречие"
            " фиксируется кнопкой [!] в деле → очная ставка → сомнение → выносит Совет.",
            848,
            48 + 19,
            PALETTE["ink"],
            11,
            width=372,
            multiline=True,
            max_lines=3,
            anchor_y="middle",
            font_name=FONT_BODY,
        )

        self.hovered_fact_summary: str | None = None
        self.tooltip_bg = tuple(tooltip_bg_rect)
        tx, ty, tw, th = self.tooltip_bg
        self.tooltip_title = CrispText(
            "ПОЛНЫЙ ТЕКСТ ЗАПИСИ:",
            tx + 18,
            ty + th - 16,
            PALETTE["red_dim"],
            12,
            width=tw - 38,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.tooltip_text = CrispText(
            "",
            tx + 18,
            ty + th - 36,
            PALETTE["ink"],
            13,
            width=tw - 38,
            multiline=True,
            max_lines=3,
            anchor_y="top",
            font_name=FONT_BODY,
        )

        self.fact_buttons: list[TypewriterActionItem] = []
        self._fact_summary_cache: dict[str, str] = {}

    def rebuild(
        self,
        state: GameState,
        facts_filter_cid: str | None,
        scroll_offset: int,
        selected_fact_ids: list[str],
    ) -> tuple[str | None, int]:
        self._fact_summary_cache = {f.fact_id: f.summary for f in state.facts}
        self.fact_buttons.clear()

        if facts_filter_cid and facts_filter_cid in state.characters:
            fname = state.characters[facts_filter_cid].name.split()[-1]
            self.facts_filter_btn.set_label(f"Фильтр: {fname} (сброс)")
            all_facts = [f for f in reversed(state.facts) if f.subject_id == facts_filter_cid]
        else:
            facts_filter_cid = None
            self.facts_filter_btn.set_label("Фильтр: ВСЕ (выберите слева)")
            all_facts = list(reversed(state.facts))

        total = len(all_facts)
        max_off = max(0, total - self.page_size)
        clamped_offset = max(0, min(scroll_offset, max_off))
        visible = all_facts[clamped_offset : clamped_offset + self.page_size]

        self.page_info_text.text = (
            f"Записи {clamped_offset + 1}–{clamped_offset + len(visible)} из {total}"
            if total
            else "Записей пока нет"
        )

        for idx, fct in enumerate(visible):
            y = self.screen_h - 204 - idx * 46
            is_sel = fct.fact_id in selected_fact_ids
            if getattr(fct, "compromised", False):
                # Запись выжжена саботажником — не выбирается и не сверяется.
                prefix = "[✗] "
                done_badge = "ВЫЖЖЕНО"
                is_sel = False
            else:
                prefix = "[×] " if is_sel else "[ ] "
                if getattr(fct, "doubt", 0) >= 2:
                    done_badge = "ОПРОВЕРЖЕНО"
                elif fct.subject_id in state.contradiction_targets:
                    done_badge = "СВЕРЕНО"
                else:
                    done_badge = ""
            self.fact_buttons.append(
                TypewriterActionItem(
                    492,
                    y,
                    728,
                    38,
                    prefix + fct.summary,
                    f"fact:{fct.fact_id}",
                    font_size=12,
                    font_name=FONT_MONO,
                    badge=done_badge,
                    selected=is_sel,
                    tooltip_text=fct.summary,
                )
            )
        return facts_filter_cid, clamped_offset

    def on_mouse_motion(self, x: float, y: float, char_btns: list) -> list:
        self.hovered_fact_summary = None
        hover_items: list = (
            [self.scroll_up_btn, self.scroll_down_btn, self.facts_filter_btn, self.compare_btn]
            + list(char_btns)
            + list(self.fact_buttons)
        )
        for b in hover_items:
            b.on_mouse_motion(x, y)
        for b in self.fact_buttons:
            if b.hovered:
                _, fid = b.action_id.split(":", 1)
                self.hovered_fact_summary = self._fact_summary_cache.get(fid)
        return hover_items

    def draw(self, arcade_mod, char_btns: list, verdict_text) -> None:
        arcade_mod.draw_line(470, 44, 470, self.screen_h - 122, (*PALETTE["folder_dark"], 140), 1)
        self.page_info_text.draw()
        self.scroll_up_btn.draw()
        self.scroll_down_btn.draw()
        self.facts_filter_btn.draw()
        self.compare_btn.draw()
        verdict_text.x, verdict_text.y = 852, 66
        if not verdict_text.text:
            self.howto_text.draw()
        for b in char_btns:
            b.draw()
        for b in self.fact_buttons:
            b.draw()
        if self.hovered_fact_summary:
            bx, by, bw, bh = self.tooltip_bg
            draw_dossier_panel(bx, by, bw, bh, title_bar=False)
            self.tooltip_title.draw()
            self.tooltip_text.text = self.hovered_fact_summary
            self.tooltip_text.draw()