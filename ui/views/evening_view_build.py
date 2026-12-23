"""Постройка адаптивной 2-страничной раскладки EveningView в духе Papers, Please."""

from __future__ import annotations

from ui.kit import SegmentedControl
from ui.layout import Rect, inset, split_h, split_v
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
    """Создаёт спокойные виджеты EveningView: суконный пульт ночи | журнал жителей и сельпо."""
    sw, sh = view.screen_w, view.screen_h
    root = Rect(24, 18, sw - 48, sh - 36)
    top_r, note_r, main_r, foot_r = split_v(root, [36, 74, -1, 46], gap=12)

    view.top_bar_rect = top_r
    view.note_panel = note_r.as_int_tuple()
    left_r, right_r = split_h(main_r, [-42, -58], gap=20)
    view.action_panel = left_r.as_int_tuple()
    view.roster_panel = right_r.as_int_tuple()
    view.shop_panel = right_r.as_int_tuple()

    view.audio.play_music("night_ambient", volume=0.4)
    view.lamp_tex = view.loader.get_cached_lamp_vignette_texture(sw, sh)
    if view.lamp_tex is None:
        view.loader.request_lamp_vignette_texture(sw, sh)

    view.selected_cid = None
    view.right_mode = "people"  # "people" | "shop"
    view.radio_overlay = None
    view.tooltip = HoverTooltip(sw, sh)
    view._confirm_raid = False
    view.roster_items = []
    view.photo_cards = view.roster_items  # compat
    view._row_stripes = []

    # Шапка
    view.top_bar_text = CrispText(
        "",
        top_r.x + 12,
        top_r.cy,
        PALETTE["paper"],
        13,
        width=max(320, int(top_r.w - 24)),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )

    # Входящая телеграмма / кризис
    ni = inset(note_r, left=18, right=18, top=8, bottom=8)
    view.note_header = CrispText(
        "СВОДКА ВЕЧЕРА",
        ni.x,
        ni.top - 8,
        PALETTE["red_dim"],
        11,
        width=max(200, int(ni.w)),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    view.note_text = CrispText(
        "",
        ni.x,
        ni.top - 28,
        PALETTE["ink"],
        13,
        width=max(200, int(ni.w)),
        multiline=True,
        max_lines=2,
        anchor_y="top",
        font_name=FONT_BODY,
    )

    # Левая зона: суконный пульт дежурного — отдельный слот календаря БЕЗ пересечений
    li = inset(left_r, 18)
    lh_r, ord_r, cal_row_r, btn_radio_r, hint_r = split_v(
        li, [26, 134, 96, 46, -1], gap=12
    )
    view._orders_box = ord_r
    view._cal_row_rect = cal_row_r
    stage_text_r, cal_slot_r = split_h(cal_row_r, [-1, 92], gap=14)
    view._calendar_rect = Rect(cal_slot_r.x + 2, cal_slot_r.y + 4, 88, 88)
    view.calendar_pos = (int(view._calendar_rect.x), int(view._calendar_rect.y))

    view.ops_header = CrispText(
        "НОЧНОЙ НАРЯД",
        lh_r.x,
        lh_r.cy,
        PALETTE["amber_dial"],
        13,
        width=max(160, int(lh_r.w)),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    oi = inset(ord_r, 14)
    view.orders_summary = CrispText(
        "",
        oi.x,
        oi.top - 4,
        PALETTE["paper"],
        12,
        width=max(160, int(oi.w)),
        multiline=True,
        max_lines=5,
        anchor_y="top",
        font_name=FONT_MONO,
    )
    view.stage_note_lbl = CrispText(
        "",
        stage_text_r.x,
        stage_text_r.top - 6,
        PALETTE["paper_dark"],
        13,
        width=max(120, int(stage_text_r.w)),
        multiline=True,
        max_lines=4,
        anchor_y="top",
        italic=True,
        font_name=FONT_BODY,
    )
    view.open_radio_btn = UIButton(
        btn_radio_r.x,
        btn_radio_r.y,
        btn_radio_r.w,
        btn_radio_r.h,
        "Радиостанция «Лён-В»",
        "open_radio",
        bg_color=PALETTE["baize_deep"],
        hover_color=PALETTE["baize_hover"],
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=13,
        font_name=FONT_HEADER,
    )
    view.raid_hint = CrispText(
        "",
        hint_r.x,
        hint_r.top - 4,
        PALETTE["paper_dark"],
        12,
        width=max(160, int(hint_r.w)),
        multiline=True,
        max_lines=3,
        anchor_y="top",
        font_name=FONT_BOOK,
    )

    # Правая зона: переключатель «Жители» / «Сельпо и припасы»
    ri = inset(right_r, 18)
    tab_r, body_r = split_v(ri, [34, -1], gap=12)
    view._right_body_rect = body_r
    view.mode_switch = SegmentedControl(
        tab_r.x,
        tab_r.y,
        tab_r.w,
        tab_r.h,
        [("people", "Жители"), ("shop", "Сельпо и припасы")],
        view.right_mode,
        font_size=12,
    )

    # Под-зона «Жители»: слева плоская опись, справа выбранный житель и действия
    list_r, card_r = split_h(body_r, [-46, -54], gap=20)
    view._people_list_rect = list_r
    view._people_grid_rect = list_r
    view._target_card_rect = card_r

    t_title_r, t_meta_r, t_btn_hay_r, t_btn_psy_r = split_v(
        card_r, [30, -1, 38, 38], gap=10
    )
    view.target_title = CrispText(
        "",
        t_title_r.x,
        t_title_r.cy,
        PALETTE["red_dim"],
        15,
        width=max(120, int(t_title_r.w)),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    view.target_meta = CrispText(
        "",
        t_meta_r.x,
        t_meta_r.top - 4,
        PALETTE["ink"],
        13,
        width=max(120, int(t_meta_r.w)),
        multiline=True,
        max_lines=6,
        anchor_y="top",
        font_name=FONT_BODY,
    )
    view.hayloft_btn = UIButton(
        t_btn_hay_r.x,
        t_btn_hay_r.y,
        t_btn_hay_r.w,
        t_btn_hay_r.h,
        "Встреча на сеновале",
        "hayloft",
        bg_color=PALETTE["paper_dark"],
        hover_color=PALETTE["paper"],
        border_color=PALETTE["folder_dark"],
        text_color=PALETTE["ink"],
        font_size=12,
        font_name=FONT_BOOK,
    )
    view.psycho_btn = UIButton(
        t_btn_psy_r.x,
        t_btn_psy_r.y,
        t_btn_psy_r.w,
        t_btn_psy_r.h,
        "Тайное поручение (одна водка)",
        "psycho_kill",
        bg_color=PALETTE["red_dim"],
        hover_color=PALETTE["stamp_red"],
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=12,
        font_name=FONT_HEADER,
    )

    # Под-зона «Сельпо»: сейф + 3 плоские строки товаров
    inv_r, items_r, _msg_r = split_v(body_r, [118, 148, -1], gap=14)
    view._inv_rect = inv_r
    view.shop_header = CrispText(
        "СЕЙФ И ПРИПАСЫ",
        inv_r.x,
        inv_r.top - 10,
        PALETTE["red_dim"],
        12,
        width=max(160, int(inv_r.w)),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    view.inventory_text = CrispText(
        "",
        inv_r.x,
        inv_r.top - 34,
        PALETTE["ink"],
        13,
        width=max(160, int(inv_r.w)),
        multiline=True,
        max_lines=4,
        anchor_y="top",
        font_name=FONT_MONO,
    )
    item_row_h = 44
    view.shop_items = [
        TypewriterActionItem(
            items_r.x,
            items_r.top - item_row_h,
            items_r.w,
            item_row_h,
            "1. Купить книгу (одна бутылка водки)",
            "shop_book",
            font_size=12,
            font_name=FONT_BOOK,
            flat_row=True,
        ),
        TypewriterActionItem(
            items_r.x,
            items_r.top - item_row_h * 2,
            items_r.w,
            item_row_h,
            "2. Купить тушёнку (одна бутылка водки)",
            "shop_stew",
            font_size=12,
            font_name=FONT_BOOK,
            flat_row=True,
        ),
        TypewriterActionItem(
            items_r.x,
            items_r.top - item_row_h * 3,
            items_r.w,
            item_row_h,
            f"3. Патрон 7.62 ({view._ammo_cost_base} бутылки водки)",
            "shop_ammo",
            font_size=12,
            font_name=FONT_BOOK,
            flat_row=True,
        ),
    ]
    view.roster_header = view.ops_header

    # Нижняя полоса: статус + «Ночной рейд» (всегда видна, активна когда готов) + главная кнопка «Начать ночь»
    stat_r, raid_r, next_r = split_h(foot_r, [-1, 210, 260], gap=14)
    view.status_text = CrispText(
        "",
        stat_r.x + 8,
        stat_r.cy,
        PALETTE["amber_dial"],
        12,
        width=max(160, int(stat_r.w - 16)),
        multiline=True,
        max_lines=2,
        anchor_y="center",
        bold=True,
        font_name=FONT_BOOK,
    )
    view.raid_btn = UIButton(
        raid_r.x,
        raid_r.y,
        raid_r.w,
        raid_r.h,
        "Ночной рейд",
        "start_raid",
        bg_color=PALETTE["red_dim"],
        hover_color=PALETTE["stamp_red"],
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=13,
        font_name=FONT_POSTER,
    )
    view.start_night_btn = UIButton(
        next_r.x,
        next_r.y,
        next_r.w,
        next_r.h,
        "Начать ночь",
        "start_night",
        bg_color=PALETTE["baize"],
        hover_color=PALETTE["baize_hover"],
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=14,
        font_name=FONT_HEADER,
    )
    view.action_buttons = [
        view.open_radio_btn,
        view.hayloft_btn,
        view.psycho_btn,
        view.raid_btn,
        view.start_night_btn,
    ]
    view._rebuild_view_state()
