"""
Интерфейс дежурной части: координатор левого протокола, правой папки, заявления и модальных окон."""

import arcade

from core.entities import Character, DialogueChoice, DialogueTopic, GameState, WindowIncident
from core.rules import (
    get_nerve_tier_label,
    get_trust_tier_label,
    update_nerve_state,
)
from data.config_loader import get_game_config, get_window_layout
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
    HoverTooltip,
    TypewriterActionItem,
    UIButton,
    draw_composure_bar,
    draw_dossier_panel,
    draw_paper_slip,
    draw_trust_bar,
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


class DutyHUD:
    """Интерфейс дежурной части: бумажный протокол слева, картонная папка с ярлычками справа, 100% обзор лица."""

    dialogue_rect = (24, 5, 704, 174)
    folder_rect = (746, 5, 510, 174)

    def __init__(self, state: GameState, layout: dict | None = None):
        self.state = state
        self.current_visitor: Character | None = None
        self.current_mood: str = "neutral"
        self.tooltip = HoverTooltip(SCREEN_WIDTH, SCREEN_HEIGHT)
        # Кэшируем лимит звонков один раз, чтобы не читать конфиг каждый кадр
        self._daily_call_limit = int(
            get_game_config().get("balance", {}).get("daily_call_limit", 6)
        )
        # Троттлинг пер-кадровых обновлений
        self._visitor_sig: tuple[int | None, str] = (None, "")
        self._labels_acc = 999.0
        self._folder_sync_acc = 0.0
        self._last_folder_visitor: Character | None = None
        self._hud_top_str = ""
        self._last_calls_lbl = ""
        self._last_alert_hint = ""
        self._last_bullets_lbl = ""

        w_cfg = layout if isinstance(layout, dict) else get_window_layout()
        self.dialogue_rect = _rect_tuple(w_cfg.get("dialogue_box"), DutyHUD.dialogue_rect)
        f_cfg = w_cfg.get("folder_rect", {})
        self.folder_rect = _rect_tuple(f_cfg, DutyHUD.folder_rect)
        tab_h = int(f_cfg.get("tab_h", 24)) if isinstance(f_cfg, dict) else 24
        tab_labels = f_cfg.get("tabs") if isinstance(f_cfg, dict) else None
        inc_cfg = _rect_tuple(
            w_cfg.get("incident_box"),
            (self.dialogue_rect[0], self.dialogue_rect[1] + self.dialogue_rect[3] + 16, 320, 128),
        )
        ctrl_cfg = w_cfg.get("hud_controls", {})

        dx, dy, dw, dh = self.dialogue_rect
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
            (1048, self.folder_rect[1] + self.folder_rect[3] + 44, 208, 38),
        )

        self.hud_top = CrispText(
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
        self.sys_toast = CrispText(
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
        self.toast_timer = 0.0

        self.visitor_name_lbl = CrispText(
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
        self.trust_lbl = CrispText(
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
        self.nerve_lbl = CrispText(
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
        self.empty_window_lbl = CrispText(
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
        self.empty_calls_lbl = CrispText(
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

        self.toggle_cam_btn = UIButton(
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
        self.end_day_btn = UIButton(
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
        self.shoot_btn = UIButton(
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
        self.shoot_btn.visible = False

        inc_x, inc_y, inc_w, inc_h = inc_cfg
        self._incident_box = (inc_x, inc_y, inc_w, inc_h)
        self.incident_hdr = CrispText(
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
        self.incident_title = CrispText(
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
        self.inc_accept_btn = TypewriterActionItem(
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
        self.inc_reject_btn = TypewriterActionItem(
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
        self.active_incident: WindowIncident | None = None

        self.folder = DutyFolderPanel(self.folder_rect, tab_h=tab_h, tab_labels=tab_labels)
        self.picker = DutyPickerModal(state, SCREEN_WIDTH, SCREEN_HEIGHT)

    # --- Совместимые свойства-прокси к подкомпонентам ----------------------

    @property
    def active_tab(self) -> str:
        return self.folder.active_tab

    @active_tab.setter
    def active_tab(self, value: str) -> None:
        self.folder.active_tab = value

    @property
    def topic_slots(self) -> list[DialogueTopic]:
        return self.folder.topic_slots

    @property
    def choice_buttons(self) -> list[TypewriterActionItem]:
        return self.folder.choice_buttons

    @property
    def choice_back_btn(self) -> TypewriterActionItem:
        return self.folder.choice_back_btn

    @property
    def tactic_buttons(self) -> list[TypewriterActionItem]:
        return self.folder.tactic_buttons

    @property
    def tab_rects(self) -> list[tuple[str, int, int, int, int]]:
        return self.folder.tab_rects

    @property
    def _btn_by_action(self) -> dict[str, TypewriterActionItem]:
        return self.folder._btn_by_action

    @property
    def _topic_btns(self) -> list[TypewriterActionItem]:
        return self.folder._topic_btns

    @property
    def clue_picker_open(self) -> bool:
        return self.picker.open

    @clue_picker_open.setter
    def clue_picker_open(self, val: bool) -> None:
        self.picker.open = bool(val)

    @property
    def clue_picker_mode(self) -> str:
        return self.picker.mode

    @clue_picker_mode.setter
    def clue_picker_mode(self, val: str) -> None:
        self.picker.mode = val

    @property
    def clue_picker_page(self) -> int:
        return self.picker.page

    @clue_picker_page.setter
    def clue_picker_page(self, val: int) -> None:
        self.picker.page = val

    @property
    def clue_picker_btns(self) -> list[TypewriterActionItem | UIButton]:
        return self.picker.btns

    # --- Публичный API ----------------------------------------------------

    def set_active_tab(self, tab: str) -> None:
        self.folder.set_active_tab(tab)

    def sync_topics(self, topics: list[DialogueTopic]) -> None:
        self.folder.sync_topics(topics)

    def set_dialogue_choices(self, choices: list[DialogueChoice] | None) -> None:
        self.folder.set_dialogue_choices(choices)

    def set_active_incident(self, inc: WindowIncident | None) -> None:
        self.active_incident = inc if (inc and not inc.resolved) else None
        if self.active_incident:
            slip_x = self._incident_box[0]
            slip_y = self._incident_box[1]
            slip_w = self._incident_box[2]
            self.incident_title.text = self.active_incident.title
            body_h = self.incident_title.measure_rendered_height()
            slip_h = max(124, 78 + body_h)
            self._incident_box = (slip_x, slip_y, slip_w, slip_h)
            self.incident_hdr.y = slip_y + slip_h - 18
            self.incident_title.y = slip_y + slip_h - 36
            self.inc_accept_btn.set_position(slip_x + 12, slip_y + 12)
            self.inc_reject_btn.set_position(slip_x + 164, slip_y + 12)
            self.inc_accept_btn.set_label(self.active_incident.accept_label)
            self.inc_reject_btn.set_label(self.active_incident.reject_label)
            self.inc_accept_btn.visible = True
            self.inc_reject_btn.visible = True
        else:
            self.incident_title.text = ""
            self.inc_accept_btn.visible = False
            self.inc_reject_btn.visible = False

    def open_clue_picker(self, mode: str = "inspect", page: int = 0) -> bool:
        return self.picker.open_clue_picker(mode, page, self.show_toast)

    def open_lead_picker(self, page: int = 0) -> bool:
        return self.picker.open_lead_picker(self.current_visitor, page, self.show_toast)

    def open_confront_picker(self, page: int = 0) -> bool:
        return self.picker.open_confront_picker(self.current_visitor, page, self.show_toast)

    def show_toast(self, text: str) -> None:
        self.sys_toast.text = text
        self.toast_timer = 4.2

    def set_visitor(self, visitor: Character | None, mood: str = "neutral") -> None:
        self.current_visitor = visitor
        self.current_mood = mood
        if visitor:
            update_nerve_state(visitor)
            tier = get_trust_tier_label(visitor.player_relation)
            nerve_lbl = get_nerve_tier_label(visitor.nerve_state)
            self.visitor_name_lbl.text = f"{visitor.name} · {visitor.profession}"
            self.trust_lbl.text = f"Доверие: {tier}"
            self.nerve_lbl.text = f"Нервы: {nerve_lbl}"
        else:
            self.visitor_name_lbl.text = ""
            self.trust_lbl.text = ""
            self.nerve_lbl.text = ""

    def update(self, dt: float, visitor: Character | None, mood: str = "neutral") -> None:
        # Лейблы посетителя (включая update_nerve_state) — при смене посетителя
        # или раз в 0.5 с, а не на каждом кадре.
        sig = (id(visitor), mood)
        if sig != self._visitor_sig:
            self._visitor_sig = sig
            self._labels_acc = 999.0
        else:
            self._labels_acc += dt
        if self._labels_acc >= 0.5:
            self._labels_acc = 0.0
            self.set_visitor(visitor, mood=mood)

        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - dt)
            if self.toast_timer == 0:
                self.sys_toast.text = ""
        act_num = int(getattr(self.state, "act", 1))
        call_limit = self._daily_call_limit
        calls_rem = max(0, call_limit - int(getattr(self.state, "calls_used_today", 0)))
        top_str = (
            f"АКТ {act_num}/3 · СМЕНА {self.state.day}  |  "
            f"Вызовы: {calls_rem}/{call_limit}  |  Ходы: {self.state.visitor_actions_left}/3  |  "
            f"Водка: {self.state.vodka}"
        )
        if top_str != self._hud_top_str:
            self._hud_top_str = top_str
            self.hud_top.text = top_str
        calls_str = f"Вызовов осталось: {calls_rem}/{call_limit}"
        if calls_str != self._last_calls_lbl:
            self._last_calls_lbl = calls_str
            self.empty_calls_lbl.text = calls_str
        unseen_gromov = bool(getattr(self.state, "unseen_gromov", False))
        unseen_clues = int(getattr(self.state, "unseen_clues_count", 0))
        alerts: list[str] = []
        if unseen_gromov:
            alerts.append("новая запись Громова в Журнале [N]")
        if unseen_clues > 0:
            alerts.append(f"новых улик в ящике: {unseen_clues}")
        alert_hint = ("  |  Новое: " + "; ".join(alerts)) if alerts else ""
        if alert_hint != self._last_alert_hint:
            self._last_alert_hint = alert_hint
            self.hud_top.tooltip_text = (
                f"Акт {act_num}/3, смена {self.state.day}. Вызовов: {calls_rem}/{call_limit}, ходов: {self.state.visitor_actions_left}/3."
                f"{alert_hint}  Клавиши: [N] Журнал, [M] Карта, [T] Телефон."
            )
            self.toggle_cam_btn.tooltip_text = (
                "Перейти к оперстолу [S] / окошку [W]. Быстро: [N] Журнал, [M] Карта, [T] Телефон."
                + (f" ({'; '.join(alerts)})" if alerts else "")
            )
        if self.shoot_btn.visible:
            b_str = f"ВЫСТРЕЛ ({self.state.bullets})"
            if b_str != self._last_bullets_lbl:
                self._last_bullets_lbl = b_str
                self.shoot_btn.set_label(b_str)
        # Состояния кнопок папки — при смене посетителя или раз в 0.15 с
        self._folder_sync_acc += dt
        if visitor is not self._last_folder_visitor or self._folder_sync_acc >= 0.15:
            self._folder_sync_acc = 0.0
            self._last_folder_visitor = visitor
            self.folder.sync_button_states(self.state, visitor)

    def handle_mouse_press(self, x: float, y: float, looking_at_desk: bool) -> bool:
        if looking_at_desk or self.picker.open:
            return False
        return self.folder.handle_mouse_press(x, y)

    def on_mouse_motion(self, x: float, y: float, looking_at_desk: bool) -> None:
        if self.picker.open:
            extras = self.picker.on_mouse_motion(x, y)
            self.tooltip.update_from_items(self.picker.btns, x, y, extra_texts=extras)
            return

        self.toggle_cam_btn.on_mouse_motion(x, y)
        self.end_day_btn.on_mouse_motion(x, y)
        self.shoot_btn.on_mouse_motion(x, y)
        hover_items: list = [self.toggle_cam_btn, self.end_day_btn, self.shoot_btn]
        extras = [
            (self.hud_top, (16, SCREEN_HEIGHT - 48, 450, SCREEN_HEIGHT - 12)),
            (self.sys_toast, (462, SCREEN_HEIGHT - 48, 924, SCREEN_HEIGHT - 12)),
        ]
        if not looking_at_desk:
            dx, dy, _, dh = self.dialogue_rect
            d_top = dy + dh
            for b in self.folder.tactic_buttons:
                b.on_mouse_motion(x, y)
                hover_items.append(b)
            for b in self.folder.choice_buttons:
                b.on_mouse_motion(x, y)
                hover_items.append(b)
            if self.folder.choice_buttons:
                self.folder.choice_back_btn.on_mouse_motion(x, y)
                hover_items.append(self.folder.choice_back_btn)
            if self.active_incident:
                self.inc_accept_btn.on_mouse_motion(x, y)
                self.inc_reject_btn.on_mouse_motion(x, y)
                hover_items.extend([self.inc_accept_btn, self.inc_reject_btn])
                ix, iy, iw, ih = self._incident_box
                extras.append((self.incident_title, (ix, iy + 40, ix + iw, iy + ih - 24)))
            if self.current_visitor:
                extras.append((self.visitor_name_lbl, (dx + 12, d_top - 25, dx + 366, d_top + 7)))
                extras.append((self.trust_lbl, (dx + 368, d_top - 19, dx + 530, d_top + 7)))
                extras.append((self.nerve_lbl, (dx + 534, d_top - 19, dx + 696, d_top + 7)))
        self.tooltip.update_from_items(hover_items, x, y, extra_texts=extras)

    def draw_visitor_header_strip(self) -> None:
        dx, dy, _, dh = self.dialogue_rect
        d_top = dy + dh
        if self.current_visitor:
            self.visitor_name_lbl.draw()
            self.trust_lbl.draw()
            draw_trust_bar(dx + 368, d_top - 26, 146, 8, self.current_visitor.player_relation)
            self.nerve_lbl.draw()
            draw_composure_bar(
                dx + 534,
                d_top - 26,
                150,
                8,
                getattr(self.current_visitor, "composure", 100),
                getattr(self.current_visitor, "nerve_state", "calm"),
            )
        else:
            self.empty_window_lbl.draw()
            self.empty_calls_lbl.draw()

    def draw_modals(self) -> None:
        if self.picker.open:
            self.picker.draw(arcade)
        if self.sys_toast.text:
            draw_dossier_panel(462, SCREEN_HEIGHT - 48, 462, 36, title_bar=False)
            self.sys_toast.x = 693
            self.sys_toast.y = SCREEN_HEIGHT - 30
            self.sys_toast.draw()
        self.tooltip.draw()

    def draw(self, looking_at_desk: bool, draw_modals: bool = True) -> None:
        draw_dossier_panel(16, SCREEN_HEIGHT - 48, 434, 36, title_bar=False)
        self.hud_top.draw()

        self.toggle_cam_btn.draw()
        if (
            getattr(self.state, "unseen_gromov", False)
            or int(getattr(self.state, "unseen_clues_count", 0)) > 0
        ):
            dot_x = self.toggle_cam_btn.x + self.toggle_cam_btn.w - 8
            dot_y = self.toggle_cam_btn.y + self.toggle_cam_btn.h - 8
            arcade.draw_circle_filled(dot_x, dot_y, 5, PALETTE["stamp_red"])
            arcade.draw_circle_outline(dot_x, dot_y, 5, PALETTE["paper"], 1)
        self.end_day_btn.draw()

        if not looking_at_desk:
            self.folder.draw(arcade)
            self.shoot_btn.draw()

            if self.active_incident:
                ix, iy, iw, ih = self._incident_box
                draw_paper_slip(ix, iy, iw, ih, title_bar=False)
                self.incident_hdr.draw()
                self.incident_title.draw()
                self.inc_accept_btn.draw()
                self.inc_reject_btn.draw()

        if draw_modals:
            self.draw_modals()