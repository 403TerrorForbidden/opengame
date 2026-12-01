"""
Постройка виджетов DutyHUD из layout-конфига (вынесено из ui/hud/duty_hud.py).
"""

from core.entities import WindowIncident
from data.config_loader import get_window_layout
from ui.hud.folder_panel import DutyFolderPanel
from ui.hud.pickers import DutyPickerModal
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

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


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
    """Создаёт подписи, кнопки и панели HUD и навешивает их на экземпляр."""
    w_cfg = layout if isinstance(layout, dict) else get_window_layout()
    hud.dialogue_rect = _rect_tuple(w_cfg.get("dialogue_box"), type(hud).dialogue_rect)
    f_cfg = w_cfg.get("folder_rect", {})
    hud.folder_rect = _rect_tuple(f_cfg, type(hud).folder_rect)
    tab_h = int(f_cfg.get("tab_h", 24)) if isinstance(f_cfg, dict) else 24
    tab_labels = f_cfg.get("tabs") if isinstance(f_cfg, dict) else None
    inc_cfg = _rect_tuple(
        w_cfg.get("incident_box"),
        (hud.dialogue_rect[0], hud.dialogue_rect[1] + hud.dialogue_rect[3] + 16, 320, 128),
    )
    ctrl_cfg = w_cfg.get("hud_controls", {})

    dx, dy, dw, dh = hud.dialogue_rect
    d_top = dy + dh

    top_pos = ctrl_cfg.get("hud_top_pos", [28, SCREEN_HEIGHT - 30])
    toast_pos = ctrl_cfg.get("sys_toast_pos", [SCREEN_WIDTH // 2, SCREEN_HEIGHT - 30])
    cam_rect = _rect_tuple(
        ctrl_cfg.get("toggle_cam_btn"), (SCREEN_WIDTH - 346, SCREEN_HEIGHT - 46, 158, 34)
    )
    end_rect = _rect_tuple(
        ctrl_cfg.get("end_day_btn"), (SCREEN_WIDTH - 180, SCREEN_HEIGHT - 46, 164, 34)
    )
    shoot_rect = _rect_tuple(
        ctrl_cfg.get("shoot_btn"),
        (1048, hud.folder_rect[1] + hud.folder_rect[3] + 44, 208, 38),
    )

    hud.hud_top = CrispText(
        "",
        int(top_pos[0]),
        int(top_pos[1]),
        PALETTE["ink"],
        12,
        width=410,
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    hud.sys_toast = CrispText(
        "",
        int(toast_pos[0]),
        int(toast_pos[1]),
        PALETTE["red_dim"],
        13,
        width=442,
        anchor_x="center",
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    hud.toast_timer = 0.0

    hud.visitor_name_lbl = CrispText(
        "",
        dx + 20,
        d_top - 10,
        PALETTE["red_dim"],
        13,
        width=342,
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    hud.trust_lbl = CrispText(
        "",
        dx + 368,
        d_top - 8,
        PALETTE["ink_soft"],
        12,
        width=160,
        anchor_x="left",
        anchor_y="center",
        bold=True,
        font_name=FONT_BOOK,
    )
    hud.nerve_lbl = CrispText(
        "",
        dx + 534,
        d_top - 8,
        PALETTE["ink_soft"],
        12,
        width=154,
        anchor_x="left",
        anchor_y="center",
        bold=True,
        font_name=FONT_BOOK,
    )
    hud.empty_window_lbl = CrispText(
        "ОКОШКО ДЕЖУРНОЙ ЧАСТИ",
        dx + 20,
        d_top - 10,
        PALETTE["red_dim"],
        13,
        width=342,
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    hud.empty_calls_lbl = CrispText(
        "",
        dx + dw - 14,
        d_top - 10,
        PALETTE["ink_soft"],
        12,
        width=260,
        anchor_x="right",
        anchor_y="center",
        bold=True,
        font_name=FONT_MONO,
    )

    hud.toggle_cam_btn = UIButton(
        *cam_rect,
        "Стол [S]",
        "toggle_cam",
        bg_color=PALETTE["paper_dark"],
        hover_color=PALETTE["paper"],
        border_color=PALETTE["folder_dark"],
        text_color=PALETTE["ink"],
        font_size=12,
        font_name=FONT_HEADER,
        tooltip_text="Перейти к оперстолу [S] / окошку [W]. Быстро: [N] Журнал, [M] Карта, [T] Телефон.",
    )
    hud.end_day_btn = UIButton(
        *end_rect,
        "Конец смены >>",
        "end_day",
        bg_color=PALETTE["red_dim"],
        hover_color=PALETTE["stamp_red"],
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=12,
        font_name=FONT_HEADER,
    )
    hud.shoot_btn = UIButton(
        *shoot_rect,
        "ВЫСТРЕЛ",
        "shoot",
        bg_color=PALETTE["stamp_red"],
        hover_color=(190, 42, 34),
        border_color=PALETTE["gold"],
        text_color=PALETTE["paper"],
        font_size=14,
        font_name=FONT_POSTER,
    )
    hud.shoot_btn.visible = False

    inc_x, inc_y, inc_w, inc_h = inc_cfg
    hud._incident_box = (inc_x, inc_y, inc_w, inc_h)
    hud.incident_hdr = CrispText(
        "ЗАЯВЛЕНИЕ ДЕЖУРНОМУ",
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
        inc_y + inc_h - 40,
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
        inc_y + 12,
        140,
        26,
        "Принять в дело",
        "inc_accept",
        font_size=12,
        font_name=FONT_MONO,
        align="center",
        bold=True,
    )
    hud.inc_reject_btn = TypewriterActionItem(
        inc_x + 164,
        inc_y + 12,
        140,
        26,
        "Отклонить",
        "inc_reject",
        danger=True,
        font_size=12,
        font_name=FONT_MONO,
        align="center",
    )
    hud.active_incident: WindowIncident | None = None

    hud.folder = DutyFolderPanel(hud.folder_rect, tab_h=tab_h, tab_labels=tab_labels)
    hud.picker = DutyPickerModal(hud.state, SCREEN_WIDTH, SCREEN_HEIGHT)
