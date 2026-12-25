"""Постройка виджетов DutyHUD в духе Papers, Please: чистое окно, 3 раздельных слота шапки и папка."""

from __future__ import annotations

from core.entities import WindowIncident
from data.config_loader import get_game_config, get_window_layout
from ui.hud.folder_panel import DutyFolderPanel
from ui.hud.pickers import DutyPickerModal
from ui.kit import DockItem, ToolDock
from ui.layout import Rect, inset, split_h, split_v
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    PALETTE,
    CrispText,
    TypewriterActionItem,
    UIButton,
)


def _rect_tuple(val, default: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    if isinstance(val, (list, tuple)) and len(val) >= 4:
        return (int(val[0]), int(val[1]), int(val[2]), int(val[3]))
    if isinstance(val, dict):
        return (
            int(val.get("x", default[0])),
            int(val.get("y", default[1])),
            int(val.get("w", default[2])),
            int(val.get("h", default[3])),
        )
    return default


def build_duty_hud_widgets(hud, layout: dict | None) -> None:
    """Создаёт спокойный, чистый HUD без верхней стены кнопок и без наложений."""
    scr = get_game_config().get("screen", {})
    sw = int(getattr(hud, "screen_w", scr.get("width", 1280)))
    sh = int(getattr(hud, "screen_h", scr.get("height", 720)))
    hud.screen_w = sw
    hud.screen_h = sh

    w_cfg = layout if isinstance(layout, dict) else get_window_layout()

    # Адаптивная нижняя зона (стенограмма + папка)
    default_dlg = type(hud).dialogue_rect
    default_fld = type(hud).folder_rect
    if sw != 1280:
        dlg_w = max(540, int((sw - 68) * 0.57))
        default_dlg = (24, 5, dlg_w, 174)
        default_fld = (44 + dlg_w, 5, max(280, sw - dlg_w - 68), 174)
    hud.dialogue_rect = _rect_tuple(w_cfg.get("dialogue_box"), default_dlg)
    f_cfg = w_cfg.get("folder_rect", {})
    hud.folder_rect = _rect_tuple(f_cfg, default_fld)
    tab_h = max(26, int(f_cfg.get("tab_h", 28))) if isinstance(f_cfg, dict) else 28
    tab_labels = f_cfg.get("tabs") if isinstance(f_cfg, dict) else None

    dx, dy, dw, dh = hud.dialogue_rect
    d_top = dy + dh

    # Верхняя кромка: минимум хрома! Слева тихий жетон смены, справа 2 рычага («К столу» и «Завершить смену»)
    top_strip_y = sh - 46
    hud._top_badge_rect = Rect(18, top_strip_y, 384, 34)
    hud.hud_top = CrispText(
        "",
        hud._top_badge_rect.x + 14,
        hud._top_badge_rect.cy,
        PALETTE["paper"],
        12,
        width=int(hud._top_badge_rect.w - 28),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )

    hud.toggle_cam_btn = UIButton(
        sw - 344,
        top_strip_y,
        142,
        34,
        "К столу",
        "toggle_cam",
        bg_color=PALETTE["slate_card"],
        hover_color=PALETTE["slate_hover"],
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=12,
        font_name=FONT_HEADER,
        tooltip_text="Посмотреть на стол с предметами (клавиша S / стрелка вниз)",
    )
    hud.end_day_btn = UIButton(
        sw - 190,
        top_strip_y,
        172,
        34,
        "Завершить смену",
        "end_day",
        bg_color=PALETTE["red_dim"],
        hover_color=PALETTE["stamp_red"],
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=12,
        font_name=FONT_HEADER,
        tooltip_text="Закончить дневной приём и перейти к вечеру",
    )

    # Совместимый не-видимый ToolDock (на экране не рисуется, чтобы не дублировать предметы стола!)
    hud.dock = ToolDock(0, -200, [DockItem("desk", "Стол")], item_h=1)
    hud.dock_visible = False

    # Разделённая шапка стенограммы: Имя | Доверие + Выдержка | Жетоны вопросов (пересечение НЕВОЗМОЖНО)
    hdr_rect = Rect(dx + 14, d_top - 36, dw - 28, 36)
    name_r, trust_r, nerve_r, tokens_r = split_h(hdr_rect, [-42, -23, -23, 66], gap=10)
    hud._hdr_name_r = name_r
    hud._hdr_trust_r = trust_r
    hud._hdr_nerve_r = nerve_r
    hud._hdr_tokens_r = tokens_r

    hud.visitor_name_lbl = CrispText(
        "",
        name_r.x,
        name_r.cy,
        PALETTE["red_dim"],
        12,
        width=max(100, int(name_r.w)),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    hud.trust_lbl = CrispText(
        "",
        trust_r.x,
        trust_r.top - 9,
        PALETTE["ink_soft"],
        12,
        width=max(60, int(trust_r.w)),
        anchor_x="left",
        anchor_y="center",
        bold=True,
        font_name=FONT_BOOK,
    )
    hud.nerve_lbl = CrispText(
        "",
        nerve_r.x,
        nerve_r.top - 9,
        PALETTE["ink_soft"],
        12,
        width=max(60, int(nerve_r.w)),
        anchor_x="left",
        anchor_y="center",
        bold=True,
        font_name=FONT_BOOK,
    )
    hud._trust_bar_rect = Rect(trust_r.x, trust_r.y + 6, trust_r.w, 7)
    hud._nerve_bar_rect = Rect(nerve_r.x, nerve_r.y + 6, nerve_r.w, 7)

    hud.empty_window_lbl = CrispText(
        "Окошко дежурной части",
        dx + 20,
        d_top - 18,
        PALETTE["red_dim"],
        12,
        width=max(160, int(dw * 0.5)),
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    hud.empty_calls_lbl = CrispText(
        "",
        dx + dw - 20,
        d_top - 18,
        PALETTE["ink_soft"],
        12,
        width=max(140, int(dw * 0.4)),
        anchor_x="right",
        anchor_y="center",
        bold=True,
        font_name=FONT_MONO,
    )

    # Компактный талон пустого окошка: строго по центру свободного пространства над стенограммой
    empty_w = 432
    empty_h = 148
    empty_x = (sw - empty_w) // 2
    empty_y = max(d_top + 66, int(sh * 0.46 - empty_h * 0.5))
    hud._empty_card_rect = (empty_x, empty_y, empty_w, empty_h)
    ec_in = inset(Rect(empty_x, empty_y, empty_w, empty_h), left=22, right=22, top=16, bottom=16)
    et_r, eb_r, ebtn_r = split_v(ec_in, [26, -1, 38], gap=8)
    hud.empty_card_title = CrispText(
        "Окошко пусто",
        et_r.cx,
        et_r.cy,
        PALETTE["red_dim"],
        14,
        width=int(et_r.w),
        anchor_x="center",
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    hud.empty_card_body = CrispText(
        "",
        eb_r.cx,
        eb_r.cy,
        PALETTE["ink"],
        12,
        width=int(eb_r.w),
        multiline=True,
        max_lines=3,
        align="center",
        anchor_x="center",
        anchor_y="center",
        font_name=FONT_BODY,
    )
    hud.empty_cta_btn = UIButton(
        ebtn_r.x + 36,
        ebtn_r.y,
        ebtn_r.w - 72,
        ebtn_r.h,
        "Открыть телефон",
        "empty_cta",
        bg_color=PALETTE["baize"],
        hover_color=PALETTE["baize_hover"],
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=12,
        font_name=FONT_HEADER,
    )
    hud.empty_cta_action = "open_phone"

    # Системное сообщение (тост) — тонкий бумажный штамп над окном
    hud._toast_rect = Rect((sw - 496) // 2, sh - 92, 496, 36)
    hud.sys_toast = CrispText(
        "",
        hud._toast_rect.cx,
        hud._toast_rect.cy,
        PALETTE["red_dim"],
        12,
        width=int(hud._toast_rect.w - 28),
        anchor_x="center",
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    hud.toast_timer = 0.0

    # Кнопка выстрела (появляется только когда наган поднят)
    shoot_rect = _rect_tuple(
        w_cfg.get("hud_controls", {}).get("shoot_btn"),
        (sw - 224, hud.folder_rect[1] + hud.folder_rect[3] + 44, 200, 38),
    )
    hud.shoot_btn = UIButton(
        *shoot_rect,
        "Выстрел",
        "shoot",
        bg_color=PALETTE["stamp_red"],
        hover_color=(190, 42, 34),
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=14,
        font_name=FONT_POSTER,
    )
    hud.shoot_btn.visible = False

    # Входящее заявление (отрывной талон над левым краем стенограммы)
    inc_cfg = _rect_tuple(
        w_cfg.get("incident_box"),
        (dx, d_top + 18, 336, 134),
    )
    inc_x, inc_y, inc_w, inc_h = inc_cfg
    hud._incident_box = (inc_x, inc_y, inc_w, inc_h)
    hud.incident_hdr = CrispText(
        "Заявление дежурному",
        inc_x + 14,
        inc_y + inc_h - 18,
        PALETTE["red_dim"],
        12,
        width=inc_w - 28,
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    hud.incident_title = CrispText(
        "",
        inc_x + 14,
        inc_y + inc_h - 44,
        PALETTE["ink"],
        12,
        width=inc_w - 28,
        multiline=True,
        max_lines=4,
        anchor_y="top",
        bold=True,
        font_name=FONT_BODY,
    )
    hud.inc_accept_btn = TypewriterActionItem(
        inc_x + 12,
        inc_y + 14,
        (inc_w - 32) // 2,
        28,
        "Принять в дело",
        "inc_accept",
        font_size=12,
        font_name=FONT_HEADER,
        align="center",
        bold=True,
    )
    hud.inc_reject_btn = TypewriterActionItem(
        inc_x + 20 + (inc_w - 32) // 2,
        inc_y + 14,
        (inc_w - 32) // 2,
        28,
        "Отклонить",
        "inc_reject",
        danger=True,
        font_size=12,
        font_name=FONT_HEADER,
        align="center",
    )
    hud.active_incident: WindowIncident | None = None

    # Подпись предмета на столе при наведении (чистая латунная бирка)
    hud._desk_prop_rect = Rect((sw - 290) // 2, 16, 290, 34)
    hud.desk_prop_lbl = CrispText(
        "",
        hud._desk_prop_rect.cx,
        hud._desk_prop_rect.cy,
        PALETTE["amber_dial"],
        12,
        width=int(hud._desk_prop_rect.w - 20),
        anchor_x="center",
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )

    hud.folder = DutyFolderPanel(hud.folder_rect, tab_h=tab_h, tab_labels=tab_labels)
    hud.picker = DutyPickerModal(hud.state, sw, sh)
