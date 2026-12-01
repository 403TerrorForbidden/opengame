"""
Постройка виджетов CourtView из layout-конфига (вынесено из court_view.py).
"""

import arcade

from data.config_loader import get_game_config, get_ui_layout_section
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    PALETTE,
    CrispText,
    HoverTooltip,
    InkStampEffect,
    UIButton,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


def build_court_widgets(view) -> None:

    """Создаёт виджеты CourtView и навешивает их на экземпляр."""

    scr = get_game_config().get("screen", {})
    view.screen_w = int(scr.get("width", SCREEN_WIDTH))
    view.screen_h = int(scr.get("height", SCREEN_HEIGHT))
    lay = get_ui_layout_section("court")

    h_pos = lay.get("header_pos", [24, view.screen_h - 24])
    st_pos = lay.get("standing_pos", [24, view.screen_h - 51])
    fb_pos = lay.get("feedback_pos", [view.screen_w // 2, view.screen_h - 108])
    cal_pos = lay.get("calendar_pos", [view.screen_w - 108, view.screen_h - 172])
    con_rect = lay.get("console_rect", [0, 0, view.screen_w, 196])
    dos_rect = lay.get("dossier_panel", [14, 14, 800, 172])
    sel_p = lay.get("sel_pos", [32, 166])
    log_p = lay.get("log_pos", [32, 136])
    ex_btn = lay.get("exile_btn", [830, 134, 424, 40])
    pr_btn = lay.get("present_clue_btn", [830, 82, 424, 40])
    td_btn = lay.get("to_duty_btn", [830, 24, 424, 44])
    pk_pos = lay.get("picker_title_pos", [view.screen_w // 2, view.screen_h - 196])

    view.calendar_pos = (int(cal_pos[0]), int(cal_pos[1]))
    view.console_rect = (int(con_rect[0]), int(con_rect[1]), int(con_rect[2]), int(con_rect[3]))
    view.dossier_panel = (
        int(dos_rect[0]),
        int(dos_rect[1]),
        int(dos_rect[2]),
        int(dos_rect[3]),
    )
    view.feedback_pos = (int(fb_pos[0]), int(fb_pos[1]))

    view.ink_stamp = InkStampEffect(view.screen_w, view.screen_h)
    view.tooltip = HoverTooltip(view.screen_w, view.screen_h)

    view.bg_list = arcade.SpriteList()
    bg_tex = view.loader.get_texture("desk_ready/court_bg.png")
    if bg_tex:
        bg = arcade.Sprite(bg_tex)
        bg.scale_x = view.screen_w / bg.width
        bg.scale_y = view.screen_h / bg.height
        bg.center_x = view.screen_w // 2
        bg.center_y = view.screen_h // 2
        view.bg_list.append(bg)

    view.char_sprites = arcade.SpriteList()
    view.resident_slots: list[tuple[str, arcade.Sprite]] = []
    view._build_court_residents()

    view._sel_outline_list = arcade.SpriteList()
    view._sel_outline_sprite = arcade.Sprite(
        arcade.make_soft_square_texture(4, (0, 0, 0, 0), outer_alpha=0)
    )
    view._sel_outline_list.append(view._sel_outline_sprite)

    view.selected_char_id: str | None = None
    view.clue_picker_open = False
    view.clue_picker_btns: list[UIButton] = []
    view._hud_refresh_acc = 0.0

    view.header_text = CrispText(
        "",
        int(h_pos[0]),
        int(h_pos[1]),
        PALETTE["paper"],
        15,
        width=max(400, view.screen_w - 50),
        bold=True,
        font_name=FONT_HEADER,
    )
    view.standing_text = CrispText(
        "",
        int(st_pos[0]),
        int(st_pos[1]),
        PALETTE["paper_dark"],
        13,
        width=max(400, view.screen_w - 50),
        font_name=FONT_MONO,
    )
    dos_text_w = max(300, view.dossier_panel[2] - 30)
    view.sel_text = CrispText(
        "Кликните по жителю на трибуне для выбора цели",
        int(sel_p[0]),
        int(sel_p[1]),
        PALETTE["red_dim"],
        13,
        width=dos_text_w,
        bold=True,
        font_name=FONT_HEADER,
    )
    view.log_text = CrispText(
        "",
        int(log_p[0]),
        int(log_p[1]),
        PALETTE["ink"],
        13,
        width=dos_text_w,
        multiline=True,
        max_lines=4,
        anchor_y="top",
        font_name=FONT_BODY,
    )
    view.feedback_text = CrispText(
        view.state.council_feedback or "",
        int(fb_pos[0]),
        int(fb_pos[1]),
        PALETTE["amber_dial"],
        13,
        width=980,
        anchor_x="center",
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    view.picker_title = CrispText(
        "ПРЕДЪЯВИТЬ ПРЯМУЮ УЛИКУ СОВЕТУ",
        int(pk_pos[0]),
        int(pk_pos[1]),
        PALETTE["red_dim"],
        14,
        anchor_x="center",
        bold=True,
        font_name=FONT_POSTER,
    )

    view.exile_btn = UIButton(
        int(ex_btn[0]),
        int(ex_btn[1]),
        int(ex_btn[2]),
        int(ex_btn[3]),
        "Изгнать решением Совета (2/3, 1 раз за игру)",
        "exile",
        bg_color=PALETTE["red_dim"],
        hover_color=PALETTE["stamp_red"],
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=12,
        font_name=FONT_BOOK,
        tooltip_text="Постановление Совета об изгнании можно вынести только один раз за всё расследование (нужно 2/3 голосов).",
    )
    view.present_clue_btn = UIButton(
        int(pr_btn[0]),
        int(pr_btn[1]),
        int(pr_btn[2]),
        int(pr_btn[3]),
        "Предъявить прямую улику (лишить голоса)",
        "clue",
        bg_color=PALETTE["paper"],
        hover_color=(244, 236, 200),
        border_color=PALETTE["ink_soft"],
        text_color=PALETTE["ink"],
        font_size=12,
        font_name=FONT_BOOK,
        tooltip_text="Уличить выбранного жителя в культе перед Советом и лишить сектанта права голоса.",
    )
    view.to_duty_btn = UIButton(
        int(td_btn[0]),
        int(td_btn[1]),
        int(td_btn[2]),
        int(td_btn[3]),
        "Открыть дежурное окошко (День) >>",
        "start_day",
        bg_color=PALETTE["baize"],
        hover_color=PALETTE["baize_hover"],
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=13,
        font_name=FONT_HEADER,
    )
    view._bindings: list[tuple[str, callable]] = []
    view._refresh_header()
