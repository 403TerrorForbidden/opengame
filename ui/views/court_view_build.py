"""Постройка виджетов CourtView (сохраняет пошаговый прогрев iter_court_build_steps)."""

from __future__ import annotations

import arcade

from data.config_loader import get_game_config
from ui.kit import ModalFrame
from ui.layout import Rect, inset, split_h, split_v
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    HoverTooltip,
    InkStampEffect,
    UIButton,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


def iter_court_build_steps(view):
    """Генератор шагов сборки CourtView для плавного прогрева."""
    scr = get_game_config().get("screen", {})
    view.screen_w = int(scr.get("width", SCREEN_WIDTH))
    view.screen_h = int(scr.get("height", SCREEN_HEIGHT))
    sw, sh = view.screen_w, view.screen_h

    # Адаптивная геометрия верхней полосы (с прогрессом голосов) и нижней консоли
    top_bar = Rect(0, sh - 88, sw, 88)
    console = Rect(0, 0, sw, 182)
    con_in = inset(console, left=20, right=20, top=14, bottom=14)
    dos_r, act_r = split_h(con_in, [-64, -36], gap=20)
    dos_in = inset(dos_r, 14)

    def step_layout_rects():
        view.top_bar_rect = top_bar
        view.vote_bar_rect = Rect(24, sh - 74, min(240, max(160, sw // 5)), 12)
        view.calendar_pos = (sw - 108, sh - 188)
        view.console_rect = console.as_int_tuple()
        view.dossier_panel = dos_r.as_int_tuple()
        view.feedback_pos = (sw // 2, sh - 122)

    yield step_layout_rects

    def step_stamp_tooltip():
        view.ink_stamp = InkStampEffect(sw, sh)
        view.tooltip = HoverTooltip(sw, sh)
        view.picker_frame = ModalFrame(
            sw,
            sh,
            820,
            460,
            "Предъявить прямую улику",
            theme="paper",
            subtitle="Выберите вещдок, чтобы лишить жителя голоса в Совете",
            close_label="Отмена",
        )

    yield step_stamp_tooltip

    def step_background():
        view.bg_list = arcade.SpriteList()
        bg_tex = view.loader.get_texture("desk_ready/court_bg.png")
        if bg_tex:
            bg = arcade.Sprite(bg_tex)
            bg.scale_x = sw / bg.width
            bg.scale_y = sh / bg.height
            bg.center_x = sw // 2
            bg.center_y = sh // 2
            view.bg_list.append(bg)

    yield step_background

    def step_residents():
        view.char_sprites = arcade.SpriteList()
        view.resident_slots: list[tuple[str, arcade.Sprite]] = []
        view._build_court_residents()

    yield step_residents

    def step_sel_outline():
        view._sel_outline_list = arcade.SpriteList()
        view._sel_outline_sprite = arcade.Sprite(
            arcade.make_soft_square_texture(4, (0, 0, 0, 0), outer_alpha=0)
        )
        view._sel_outline_list.append(view._sel_outline_sprite)

    yield step_sel_outline

    def step_state_attrs():
        view.selected_char_id: str | None = None
        view.clue_picker_open = False
        view.clue_picker_btns: list[UIButton] = []
        view._clue_picker_items: list = []
        view._clue_picker_offset = 0
        view._hud_refresh_acc = 0.0
        view._vote_support_frac = 0.0

    yield step_state_attrs

    def step_header_text():
        view.header_text = CrispText(
            "",
            24,
            sh - 26,
            PALETTE["paper"],
            15,
            width=max(320, sw - 50),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )

    yield step_header_text

    def step_standing_text():
        view.standing_text = CrispText(
            "",
            view.vote_bar_rect.right + 16,
            view.vote_bar_rect.cy,
            PALETTE["paper_dark"],
            12,
            width=max(260, sw - int(view.vote_bar_rect.right) - 40),
            multiline=True,
            max_lines=2,
            anchor_y="center",
            font_name=FONT_MONO,
        )

    yield step_standing_text

    def step_sel_text():
        view.sel_text = CrispText(
            "Выберите жителя на трибуне",
            dos_in.x,
            dos_in.top - 10,
            PALETTE["red_dim"],
            14,
            width=max(260, int(dos_in.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )

    yield step_sel_text

    def step_log_text():
        view.log_text = CrispText(
            "",
            dos_in.x,
            dos_in.top - 34,
            PALETTE["ink"],
            13,
            width=max(260, int(dos_in.w)),
            multiline=True,
            max_lines=4,
            anchor_y="top",
            font_name=FONT_BODY,
        )

    yield step_log_text

    def step_feedback_text():
        view.feedback_text = CrispText(
            view.state.council_feedback or "",
            sw // 2,
            sh - 122,
            PALETTE["amber_dial"],
            13,
            width=min(960, sw - 80),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )

    yield step_feedback_text

    def step_picker_title():
        view.picker_title = view.picker_frame.title_txt

    yield step_picker_title

    b_clue_r, b_exile_r, b_duty_r = split_v(act_r, [42, 42, 46], gap=10)

    def step_exile_btn():
        view.exile_btn = UIButton(
            b_exile_r.x,
            b_exile_r.y,
            b_exile_r.w,
            b_exile_r.h,
            "Изгнать жителя (две трети за)",
            "exile",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_BOOK,
        )

    yield step_exile_btn

    def step_present_clue_btn():
        view.present_clue_btn = UIButton(
            b_clue_r.x,
            b_clue_r.y,
            b_clue_r.w,
            b_clue_r.h,
            "Уличить прямой уликой",
            "clue",
            bg_color=PALETTE["paper_soft"],
            hover_color=PALETTE["paper_aged"],
            border_color=PALETTE["folder_dark"],
            text_color=PALETTE["ink"],
            font_size=12,
            font_name=FONT_BOOK,
            tooltip_text="Лишить выбранного жителя права голоса, предъявив прямую улику культа.",
        )

    yield step_present_clue_btn

    def step_to_duty_btn():
        view.to_duty_btn = UIButton(
            b_duty_r.x,
            b_duty_r.y,
            b_duty_r.w,
            b_duty_r.h,
            "В дежурную часть",
            "start_day",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=13,
            font_name=FONT_HEADER,
        )

    yield step_to_duty_btn

    def step_finalize():
        view._bindings: list[tuple[str, callable]] = []
        view._refresh_header()

    yield step_finalize


def build_court_widgets(view) -> None:
    """Синхронная сборка всех шагов."""
    for step in iter_court_build_steps(view):
        step()
