"""Утренний отчёт перед Советом: чистый лист сводки, находки и блок «Требуется решение»."""

from __future__ import annotations

import arcade

from core.audio_manager import AudioManager
from core.entities import GameState
from core.night.crises import get_crisis_choices, resolve_crisis
from core.rules import get_ritual_stage_info
from core.text_utils import paginate_text
from data.config_loader import get_game_config
from ui.crisp_text import CrispText, RevealText, warm_objects, wrap_text_by_pixel_width
from ui.crisp_text.reveal import word_prefix_end
from ui.layout import Rect, centered_rect, inset, split_h, split_v
from ui.texture_loader import TextureLoader
from ui.widgets import (
    FONT_BODY,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    HoverTooltip,
    UIButton,
    draw_card,
    draw_dossier_panel,
    draw_soviet_calendar,
    draw_texture_safe,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

STAGE_ATMOSPHERE_TEXT = {
    1: "В лесу пока тихо — по просекам стелется лишь сырой октябрьский туман.",
    2: "С просеки тянет сладкой гарью; у мельницы по ночам скрипит колесо.",
    3: "В селе шепчутся о пропавших, а мельники скупают солод и сахар.",
    4: "День Первого Хлеба вот-вот наступит. Поторопись — печь уже растоплена.",
}

_REPORT_FONT_SIZE = 14


def _get_stage_atmosphere_map() -> dict[int, str]:
    raw = get_game_config().get("ritual_stages", {}).get("atmosphere_text", {})
    out = dict(STAGE_ATMOSPHERE_TEXT)
    if isinstance(raw, dict):
        for k, v in raw.items():
            try:
                out[int(k)] = str(v)
            except (TypeError, ValueError):
                pass
    return out


def paginate_report_by_pixels(
    text: str, max_width: int = 860, max_lines_per_page: int = 7
) -> list[str]:
    """Разбивает текст утренней сводки на страницы по смысловым границам."""
    return paginate_text(
        text,
        max_lines_per_page=max_lines_per_page,
        wrap_fn=lambda block: wrap_text_by_pixel_width(
            block,
            max_width=max_width,
            font_name=FONT_BODY,
            font_size=_REPORT_FONT_SIZE,
        ),
    )


class MorningReportView(arcade.View):
    """Утренний отчёт: спокойная типографика и просторный блок выбора при кризисе."""

    def __init__(
        self,
        state: GameState,
        audio: AudioManager,
        on_continue,
        loader: TextureLoader | None = None,
    ):
        super().__init__()
        self.state = state
        self.audio = audio
        self.on_continue = on_continue
        self.loader = loader

        scr = get_game_config().get("screen", {})
        self.screen_w = int(scr.get("width", SCREEN_WIDTH))
        self.screen_h = int(scr.get("height", SCREEN_HEIGHT))

        frame = centered_rect(self.screen_w, self.screen_h, 960, 660, margin_x=40, margin_y=24)
        self._frame = frame
        omen_r, report_r, findings_r, note_r, foot_r = split_v(
            frame, [48, -1, 96, 146, 44], gap=12
        )
        self._omen_rect = omen_r
        self.paper_rect = report_r.as_int_tuple()
        self.findings_box = findings_r.as_int_tuple()
        self.note_box = note_r.as_int_tuple()
        self.calendar_pos = (max(20, int(frame.x - 108)), int(self.screen_h - 122))

        pw_i = max(1, int(round(report_r.w)))
        ph_i = max(1, int(round(report_r.h)))
        self.lamp_tex = (
            loader.get_cached_lamp_vignette_texture(self.screen_w, self.screen_h) if loader else None
        )
        if loader and self.lamp_tex is None:
            loader.request_lamp_vignette_texture(self.screen_w, self.screen_h)
        self.paper_tex = (
            loader.get_cached_soviet_paper_texture(pw_i, ph_i, "paper")
            if loader
            else None
        )
        if loader and self.paper_tex is None:
            loader.request_soviet_paper_texture(pw_i, ph_i, "paper")

        self.audio.play_music("day_ambient", volume=0.35)

        rep_in = inset(report_r, left=28, right=28, top=20, bottom=18)
        text_w = max(360, int(rep_in.w))
        self.report_pos = (int(rep_in.x), int(rep_in.top - 36))
        self.report_txt = RevealText(
            "",
            self.report_pos[0],
            self.report_pos[1],
            PALETTE["ink"],
            _REPORT_FONT_SIZE,
            width=text_w,
            multiline=True,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self._page_display_len = 0
        self._last_shown_int = -1
        self._texts_warm = False

        lines = state.night_log if state.night_log else ["Ночь прошла без происшествий."]
        joined = "\n".join(f"• {ln}" for ln in lines)
        self.pages = paginate_report_by_pixels(joined, max_width=text_w, max_lines_per_page=7)
        self.page_idx = 0
        self.full_report = self.pages[0]
        self.shown_chars = 0.0
        self.type_speed = 64.0
        self.click_sound_acc = 0.0

        atmo_map = _get_stage_atmosphere_map()
        stage_num, _ = get_ritual_stage_info(state.ritual_progress)
        omen_str = atmo_map.get(stage_num, atmo_map[1])
        omen_col = PALETTE["stamp_red"] if stage_num >= 3 else PALETTE["red_dim"]
        self.danger_title = CrispText(
            omen_str,
            omen_r.cx,
            omen_r.cy,
            omen_col,
            14,
            width=max(320, int(omen_r.w - 36)),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            italic=True,
            font_name=FONT_BODY,
        )

        act_num = int(getattr(state, "act", 1) or 1)
        self.sheet_header = CrispText(
            f"Утренняя сводка · Акт {act_num} из 3 · Смена {state.day}  ·  Журнал Громова: {state.gromov_chapter} из 8",
            rep_in.x,
            rep_in.top - 8,
            PALETTE["red_dim"],
            13,
            width=text_w,
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.page_info = CrispText(
            "",
            rep_in.right,
            rep_in.y + 4,
            PALETTE["ink_soft"],
            12,
            anchor_x="right",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )

        fin_in = inset(findings_r, left=24, right=24, top=12, bottom=12)
        if state.last_night_findings:
            f_title = f"Находки оперативников ({len(state.last_night_findings)})"
            f_body = "  ·  ".join(state.last_night_findings)
            f_col = PALETTE["stamp_red"]
        else:
            f_title = "Доклады оперативников"
            f_body = "Новых вещдоков за ночь не доставлено."
            f_col = PALETTE["ink_soft"]
        self.findings_header = CrispText(
            f_title,
            fin_in.x,
            fin_in.top - 8,
            f_col,
            12,
            width=text_w,
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.findings_txt = CrispText(
            f_body,
            fin_in.x,
            fin_in.top - 30,
            PALETTE["ink"],
            13,
            width=text_w,
            multiline=True,
            max_lines=2,
            anchor_y="top",
            font_name=FONT_BODY,
        )

        # Блок «Требуется решение» / заметка утра — кнопки ПОД текстом, без сжатия строк
        note_in = inset(note_r, left=24, right=24, top=12, bottom=12)
        inc_count = len([i for i in state.daily_incidents if not i.resolved])
        inc_hint = f" (На смене ждут заявления: {inc_count})" if inc_count else ""
        crisis = getattr(state, "pending_crisis_text", "").strip()
        self.pending_crisis_id = (getattr(state, "pending_crisis_id", "") or "").strip()
        self.crisis_choices = (
            get_crisis_choices(self.pending_crisis_id) if self.pending_crisis_id else []
        )

        if crisis and self.crisis_choices:
            n_hdr = "Требуется решение"
            note_str = f"{crisis}{inc_hint}"
            note_col = PALETTE["ink"]
            hdr_col = PALETTE["stamp_red"]
        elif crisis:
            n_hdr = f"Событие акта {act_num}"
            note_str = f"{crisis}{inc_hint}"
            note_col = PALETTE["ink"]
            hdr_col = PALETTE["warn_amber"]
        elif state.active_note:
            n_hdr = "Анонимная записка"
            note_str = (
                f"Вчерашняя записка исполнена.{inc_hint}"
                if state.active_note.completed
                else f"На столе появилась неизвестная записка.{inc_hint}"
            )
            note_col = PALETTE["ink"]
            hdr_col = PALETTE["red_dim"]
        else:
            n_hdr = "Обстановка"
            note_str = f"Утром под дверью дежурной части анонимных записок не обнаружено.{inc_hint}"
            note_col = PALETTE["ink_soft"]
            hdr_col = PALETTE["ink_soft"]

        self.note_hdr = CrispText(
            n_hdr,
            note_in.x,
            note_in.top - 8,
            hdr_col,
            12,
            width=text_w,
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.note_txt = CrispText(
            note_str,
            note_in.x,
            note_in.top - 30,
            note_col,
            13,
            width=text_w,
            multiline=True,
            max_lines=2,
            anchor_y="top",
            font_name=FONT_BODY,
        )

        self.crisis_btns: list[UIButton] = []
        if self.crisis_choices:
            btn_area = Rect(note_in.x, note_in.y, note_in.w, 36)
            rects = split_h(btn_area, [-1] * len(self.crisis_choices), gap=12)
            for br, choice in zip(rects, self.crisis_choices):
                self.crisis_btns.append(
                    UIButton(
                        br.x,
                        br.y,
                        br.w,
                        br.h,
                        choice["label"],
                        f"crisis:{choice['key']}",
                        bg_color=PALETTE["paper_soft"],
                        hover_color=PALETTE["paper_aged"],
                        border_color=PALETTE["stamp_red"],
                        text_color=PALETTE["red_dim"],
                        font_size=12,
                        font_name=FONT_HEADER,
                    )
                )

        p_btn_r, _, n_btn_r = split_h(foot_r, [230, -1, 320], gap=16)
        self.page_btn = UIButton(
            p_btn_r.x,
            p_btn_r.y,
            p_btn_r.w,
            p_btn_r.h,
            "Следующий лист",
            "next_page",
            bg_color=PALETTE["paper_dark"],
            hover_color=PALETTE["paper"],
            text_color=PALETTE["ink"],
            font_size=13,
            font_name=FONT_HEADER,
        )
        self.page_btn.visible = len(self.pages) > 1

        self.next_btn = UIButton(
            n_btn_r.x,
            n_btn_r.y,
            n_btn_r.w,
            n_btn_r.h,
            "Перейти в Совет",
            "next",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=13,
            font_name=FONT_HEADER,
        )
        self.next_btn.visible = not self.crisis_btns
        self.tooltip = HoverTooltip(self.screen_w, self.screen_h)

        self._start_report_page(self.full_report)
        self._apply_reveal(0)
        self._sync_page_label()

    def _start_report_page(self, page_text: str) -> None:
        self._page_display_len = len(page_text)
        self.shown_chars = 0.0
        self._last_shown_int = -1
        self.report_txt.set_full(page_text)
        self.report_txt.prepare()

    def _apply_reveal(self, n: int) -> None:
        self.report_txt.reveal(int(n))

    def _reveal_all(self) -> None:
        self.shown_chars = float(self._page_display_len)
        self._last_shown_int = self._page_display_len
        self._apply_reveal(self._page_display_len)

    @property
    def _is_typing(self) -> bool:
        return self.shown_chars < self._page_display_len

    def _sync_page_label(self) -> None:
        if len(self.pages) <= 1:
            self.page_info.text = ""
            return
        current = self.pages[self.page_idx].rstrip()
        continues = self.page_idx + 1 < len(self.pages) and not current.endswith(
            (".", "!", "?", "…", "»", "\"", "'")
        )
        prefix = "Продолжение · " if continues else ""
        self.page_info.text = f"{prefix}Лист {self.page_idx + 1} из {len(self.pages)}"

    def _next_report_page(self) -> None:
        if len(self.pages) <= 1:
            return
        self.audio.play_sfx("paper", volume=0.45)
        self.page_idx = (self.page_idx + 1) % len(self.pages)
        self.full_report = self.pages[self.page_idx]
        self._start_report_page(self.full_report)
        self._reveal_all()
        self._sync_page_label()

    def on_update(self, delta_time: float) -> None:
        if self.loader:
            if self.paper_tex is None:
                self.paper_tex = self.loader.get_cached_soviet_paper_texture(
                    int(self.paper_rect[2]), int(self.paper_rect[3]), "paper"
                )
            if self.lamp_tex is None:
                self.lamp_tex = self.loader.get_cached_lamp_vignette_texture(
                    self.screen_w, self.screen_h
                )
            self.loader.drain_deferred(max_items=2)
        if not self._texts_warm:
            self._texts_warm = warm_objects(self, budget_ms=4.0)
        if self._is_typing:
            current = int(self.shown_chars)
            desired = min(
                self._page_display_len,
                int(current + self.type_speed * max(0.0, float(delta_time))),
            )
            n = word_prefix_end(self.full_report, current, desired)
            if n > current:
                self.shown_chars = float(n)
            if n != self._last_shown_int:
                self._last_shown_int = n
                self._apply_reveal(n)
            self.click_sound_acc += delta_time
            if self.click_sound_acc >= 0.09:
                self.click_sound_acc = 0.0
                self.audio.play_sfx("typewriter", volume=0.35)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.next_btn.on_mouse_motion(x, y)
        self.page_btn.on_mouse_motion(x, y)
        for btn in self.crisis_btns:
            if btn.visible:
                btn.on_mouse_motion(x, y)
        self.tooltip.update_from_items([self.page_btn, self.next_btn, *self.crisis_btns], x, y)

    def _handle_crisis_press(self, x: float, y: float) -> bool:
        if not self.crisis_btns:
            return False
        for btn, choice in zip(self.crisis_btns, self.crisis_choices):
            if btn.visible and btn.contains(x, y):
                result = resolve_crisis(self.state, self.pending_crisis_id, choice["key"])
                if result:
                    self.audio.play_sfx("stamp", volume=0.5)
                    for b in self.crisis_btns:
                        b.visible = False
                    self.crisis_btns = []
                    self.note_hdr.text = "Решение принято"
                    self.note_hdr.color = PALETTE["ok_green"]
                    self.note_txt.text = result
                    self.note_txt.color = PALETTE["ink"]
                    self.next_btn.visible = True
                return True
        return False

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self._is_typing:
            self._reveal_all()
            return
        if self._handle_crisis_press(x, y):
            return
        if self.page_btn.visible and self.page_btn.contains(x, y):
            self._next_report_page()
            return
        if self.next_btn.visible and self.next_btn.contains(x, y):
            self.audio.play_sfx("paper", volume=0.5)
            self.on_continue()

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key in (arcade.key.SPACE, arcade.key.ENTER):
            if self._is_typing:
                self._reveal_all()
            elif self.page_idx + 1 < len(self.pages):
                self._next_report_page()
            elif not self.crisis_btns:
                self.audio.play_sfx("paper", volume=0.5)
                self.on_continue()

    def on_draw(self) -> None:
        self.clear()
        if self.lamp_tex:
            draw_texture_safe(
                self.lamp_tex,
                self.screen_w // 2,
                self.screen_h // 2,
                self.screen_w,
                self.screen_h,
            )
        else:
            arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, PALETTE["panel_dark"])

        draw_soviet_calendar(self.calendar_pos[0], self.calendar_pos[1], self.state.day)

        om = self._omen_rect
        draw_dossier_panel(om.x, om.y, om.w, om.h, title_bar=False, ruled=False)
        self.danger_title.draw()

        px, py, pw, ph = self.paper_rect
        draw_dossier_panel(px, py, pw, ph, title_bar=False, ruled=False)
        if self.paper_tex:
            draw_texture_safe(
                self.paper_tex,
                px + pw / 2,
                py + ph / 2,
                max(100, pw - 14),
                max(100, ph - 14),
            )
        self.sheet_header.draw()
        self.report_txt.draw()
        if self.page_info.text:
            self.page_info.draw()

        fx, fy, fw, fh = self.findings_box
        draw_card(fx, fy, fw, fh, fill=PALETTE["paper_soft"], border=PALETTE["photo_border"])
        self.findings_header.draw()
        self.findings_txt.draw()

        nx, ny, nw, nh = self.note_box
        is_decision = bool(self.crisis_btns)
        draw_card(
            nx,
            ny,
            nw,
            nh,
            fill=(248, 238, 224) if is_decision else PALETTE["paper_soft"],
            border=PALETTE["stamp_red"] if is_decision else PALETTE["photo_border"],
            border_width=2 if is_decision else 1,
        )
        self.note_hdr.draw()
        self.note_txt.draw()
        for btn in self.crisis_btns:
            btn.draw()

        self.page_btn.draw()
        self.next_btn.draw()
        self.tooltip.draw()
