"""
Постройка виджетов EveningView из layout-конфига (вынесено из evening_view.py).
"""

from data.config_loader import get_ui_layout_section
from ui.overlays import RadioSwitchboardOverlay
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    PALETTE,
    CrispText,
    HoverTooltip,
    TypewriterActionItem,
    UIButton,
)


def build_evening_widgets(view) -> None:
    """Создаёт виджеты EveningView и навешивает их на экземпляр."""
    lay = get_ui_layout_section("evening")
    tb_pos = lay.get("top_bar_pos", [28, view.screen_h - 22])
    np = lay.get("note_panel", [28, 584, 1224, 80])
    rp = lay.get("roster_panel", [28, 92, 444, 478])
    ro = lay.get("roster_origin", [52, 496])
    view._roster_step = int(lay.get("roster_row_step", 36))
    ap = lay.get("action_panel", [490, 92, 436, 478])
    rb_radio = lay.get("open_radio_btn", [504, 292, 408, 36])
    rb_hay = lay.get("hayloft_btn", [504, 248, 408, 36])
    rb_psy = lay.get("psycho_btn", [504, 204, 408, 36])
    rb_raid = lay.get("raid_btn", [504, 102, 408, 38])
    sp = lay.get("shop_panel", [940, 92, 312, 478])
    so = lay.get("shop_origin", [952, 392])
    s_step = int(lay.get("shop_row_step", 36))
    cal_p = lay.get("calendar_pos", [1148, 108])
    st_p = lay.get("status_pos", [956, 290])
    sn_btn = lay.get("start_night_btn", [view.screen_w - 374, 24, 346, 44])

    view.note_panel = (int(np[0]), int(np[1]), int(np[2]), int(np[3]))
    view.roster_panel = (int(rp[0]), int(rp[1]), int(rp[2]), int(rp[3]))
    view.roster_origin = (int(ro[0]), int(ro[1]))
    view.action_panel = (int(ap[0]), int(ap[1]), int(ap[2]), int(ap[3]))
    view.shop_panel = (int(sp[0]), int(sp[1]), int(sp[2]), int(sp[3]))
    view.calendar_pos = (int(cal_p[0]), int(cal_p[1]))

    view.audio.play_music("night_ambient", volume=0.4)
    # Виньетка только из кэша; если не готова — фоновым рендером (без фриза перехода).
    view.lamp_tex = view.loader.get_cached_lamp_vignette_texture(view.screen_w, view.screen_h)
    if view.lamp_tex is None:
        view.loader.request_lamp_vignette_texture(view.screen_w, view.screen_h)

    view.selected_cid: str | None = None
    view.radio_overlay: RadioSwitchboardOverlay | None = None
    view.tooltip = HoverTooltip(view.screen_w, view.screen_h)
    view._confirm_raid = False

    nx, ny, nw, nh = view.note_panel
    rx, ry, rw, rh = view.roster_panel
    ax, ay, aw, ah = view.action_panel
    sx, sy, sw, sh = view.shop_panel

    view.top_bar_text = CrispText(
        "",
        int(tb_pos[0]),
        int(tb_pos[1]),
        PALETTE["paper"],
        13,
        width=max(400, view.screen_w - 60),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    view.note_header = CrispText(
        "СРОЧНАЯ ТЕЛЕГРАММА // ДЕЖУРНАЯ ЧАСТЬ",
        nx + 30,
        ny + nh - 14,
        PALETTE["red_dim"],
        13,
        width=max(300, nw - 60),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    view.note_text = CrispText(
        "",
        nx + 30,
        ny + nh - 38,
        PALETTE["ink"],
        13,
        width=max(300, nw - 60),
        multiline=True,
        max_lines=2,
        anchor_y="top",
        font_name=FONT_BODY,
    )

    view.roster_header = CrispText(
        "КАРТОТЕКА ЖИТЕЛЕЙ (ВЫБОР)",
        rx + 30,
        ry + rh - 16,
        PALETTE["red_dim"],
        13,
        width=max(200, rw - 44),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    view.ops_header = CrispText(
        "ОПЕРАТИВНЫЙ СТОЛ // ЗАРЯ-12",
        ax + 14,
        ay + ah - 16,
        PALETTE["amber_dial"],
        13,
        width=max(200, aw - 28),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    view.shop_header = CrispText(
        "СЕЛЬПО · ТОВАРНЫЙ ТАЛОН",
        sx + 20,
        sy + sh - 16,
        PALETTE["red_dim"],
        13,
        width=max(180, sw - 32),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )

    view.target_title = CrispText(
        "",
        ax + 24,
        ay + ah - 56,
        PALETTE["red_dim"],
        14,
        width=max(200, aw - 52),
        multiline=False,
        anchor_y="top",
        bold=True,
        font_name=FONT_HEADER,
    )
    view.target_meta = CrispText(
        "",
        ax + 24,
        ay + ah - 86,
        PALETTE["ink"],
        13,
        width=max(200, aw - 52),
        multiline=True,
        max_lines=3,
        anchor_y="top",
        font_name=FONT_BODY,
    )
    view.orders_summary = CrispText(
        "",
        ax + 18,
        392,
        PALETTE["paper"],
        12,
        width=max(200, aw - 36),
        multiline=True,
        max_lines=3,
        anchor_y="top",
        font_name=FONT_MONO,
    )
    view.raid_hint = CrispText(
        "",
        ax + 18,
        192,
        PALETTE["paper_dark"],
        12,
        width=max(200, aw - 36),
        multiline=True,
        max_lines=2,
        anchor_y="top",
        bold=True,
        font_name=FONT_BOOK,
    )

    view.inventory_text = CrispText(
        "",
        int(st_p[0]),
        sy + sh - 48,
        PALETTE["ink"],
        13,
        width=max(180, sw - 30),
        multiline=True,
        max_lines=4,
        anchor_y="top",
        font_name=FONT_MONO,
    )
    view.status_text = CrispText(
        "",
        int(st_p[0]),
        int(st_p[1]),
        PALETTE["stamp_red"],
        12,
        width=max(180, sw - 30),
        multiline=True,
        max_lines=3,
        anchor_y="top",
        bold=True,
        font_name=FONT_BOOK,
    )
    view.stage_note_lbl = CrispText(
        "",
        int(st_p[0]),
        int(st_p[1]) - 76,
        PALETTE["ink_soft"],
        12,
        width=182,
        multiline=True,
        max_lines=3,
        anchor_y="top",
        italic=True,
        font_name=FONT_BODY,
    )

    view.roster_items: list[TypewriterActionItem] = []
    sox, soy = int(so[0]), int(so[1])
    view.shop_items: list[TypewriterActionItem] = [
        TypewriterActionItem(
            sox,
            soy,
            286,
            30,
            "1. Купить книгу (1 водка)",
            "shop_book",
            font_size=12,
            font_name=FONT_MONO,
        ),
        TypewriterActionItem(
            sox,
            soy - s_step,
            286,
            30,
            "2. Купить тушёнку (1 водка)",
            "shop_stew",
            font_size=12,
            font_name=FONT_MONO,
        ),
        TypewriterActionItem(
            sox,
            soy - s_step * 2,
            286,
            30,
            f"3. Патрон 7.62 ({view._ammo_cost_base} водки)",
            "shop_ammo",
            font_size=12,
            font_name=FONT_MONO,
        ),
    ]

    view.psycho_btn = UIButton(
        int(rb_psy[0]),
        int(rb_psy[1]),
        int(rb_psy[2]),
        int(rb_psy[3]),
        "Тайное поручение контакту (1 водка)",
        "psycho_kill",
        bg_color=PALETTE["red_dim"],
        hover_color=PALETTE["stamp_red"],
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=12,
        font_name=FONT_HEADER,
        tooltip_text="Устранить выбранного жителя руками контакта (стоит 1 бут. водки, лимит на операцию, повышает тревогу в селе).",
    )
    view.hayloft_btn = UIButton(
        int(rb_hay[0]),
        int(rb_hay[1]),
        int(rb_hay[2]),
        int(rb_hay[3]),
        "Встреча на сеновале с выбранной",
        "hayloft",
        bg_color=PALETTE["paper_dark"],
        hover_color=PALETTE["paper"],
        border_color=PALETTE["folder_dark"],
        text_color=PALETTE["ink"],
        font_size=12,
        font_name=FONT_BOOK,
    )
    view.raid_btn = UIButton(
        int(rb_raid[0]),
        int(rb_raid[1]),
        int(rb_raid[2]),
        int(rb_raid[3]),
        ">> Начать ночной рейд на просеку",
        "start_raid",
        bg_color=PALETTE["red_dim"],
        hover_color=PALETTE["stamp_red"],
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=13,
        font_name=FONT_POSTER,
    )
    view.action_buttons = [
        UIButton(
            int(rb_radio[0]),
            int(rb_radio[1]),
            int(rb_radio[2]),
            int(rb_radio[3]),
            "Радиостанция «Лён-В» (Приказы)",
            "open_radio",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=13,
            font_name=FONT_HEADER,
        ),
        view.hayloft_btn,
        view.psycho_btn,
        view.raid_btn,
        UIButton(
            int(sn_btn[0]),
            int(sn_btn[1]),
            int(sn_btn[2]),
            int(sn_btn[3]),
            "Завершить вечер и начать ночь >>",
            "start_night",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=13,
            font_name=FONT_HEADER,
        ),
    ]
    view._rebuild_view_state()
