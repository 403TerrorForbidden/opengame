"""Интерфейс дежурной части в духе Papers, Please: чистое окошко, бумага и папка дела."""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from core.entities import Character, DialogueChoice, DialogueTopic, GameState, WindowIncident
from core.rules import (
    get_nerve_tier_label,
    get_trust_tier_label,
    update_nerve_state,
)
from data.config_loader import get_game_config
from ui.hud.duty_hud_build import build_duty_hud_widgets
from ui.presenters.investigation_vm import build_empty_window_vm
from ui.widgets import (
    PALETTE,
    HoverTooltip,
    TypewriterActionItem,
    UIButton,
    draw_composure_bar,
    draw_dossier_panel,
    draw_ledger_panel,
    draw_paper_slip,
    draw_token_dots,
    draw_trust_bar,
)


def _exact_height(txt) -> int:
    fn = getattr(txt, "measure_rendered_height_exact", None)
    if fn is not None:
        try:
            return int(fn())
        except Exception:
            pass
    return int(txt.measure_rendered_height())


class DutyHUD:
    """Спокойный HUD дежурной части без перегруза, наложений и дублирующего дока."""

    dialogue_rect = (24, 5, 704, 174)
    folder_rect = (746, 5, 510, 174)

    def __init__(self, state: GameState, layout: dict | None = None):
        self.state = state
        scr = get_game_config().get("screen", {})
        self.screen_w = int(scr.get("width", 1280))
        self.screen_h = int(scr.get("height", 720))
        self.current_visitor: Character | None = None
        self.current_mood: str = "neutral"
        self.tooltip = HoverTooltip(self.screen_w, self.screen_h)
        self._daily_call_limit = int(
            get_game_config().get("balance", {}).get("daily_call_limit", 6)
        )
        self._visitor_sig: tuple[int | None, str] = (None, "")
        self._labels_acc = 999.0
        self._folder_sync_acc = 0.0
        self._last_folder_visitor: Character | None = None
        self._hud_top_str = ""
        self._last_calls_lbl = ""
        self._last_bullets_lbl = ""
        self._hovered_desk_label = ""

        build_duty_hud_widgets(self, layout)

    # --- Совместимые свойства-прокси ---------------------------------------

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

    def set_hovered_desk_label(self, text: str) -> None:
        self._hovered_desk_label = str(text or "")
        self.desk_prop_lbl.text = self._hovered_desk_label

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
            body_h = _exact_height(self.incident_title)
            slip_h = max(134, 92 + body_h)
            self._incident_box = (slip_x, slip_y, slip_w, slip_h)
            self.incident_hdr.y = slip_y + slip_h - 18
            self.incident_title.y = slip_y + slip_h - 40
            btn_w = (slip_w - 32) // 2
            self.inc_accept_btn.set_position(slip_x + 12, slip_y + 14)
            self.inc_reject_btn.set_position(slip_x + 20 + btn_w, slip_y + 14)
            self.inc_accept_btn.set_label(self.active_incident.accept_label)
            self.inc_reject_btn.set_label(self.active_incident.reject_label)
            self.inc_accept_btn.visible = True
            self.inc_reject_btn.visible = True
        else:
            self.incident_title.text = ""
            self.inc_accept_btn.visible = False
            self.inc_reject_btn.visible = False

    def open_clue_picker(self, mode: str = "show", page: int = 0) -> bool:
        return self.picker.open_clue_picker(mode, page, self.show_toast)

    def open_lead_picker(self, page: int = 0) -> bool:
        return self.picker.open_lead_picker(self.current_visitor, page, self.show_toast)

    def open_confront_picker(self, page: int = 0) -> bool:
        return self.picker.open_confront_picker(self.current_visitor, page, self.show_toast)

    def show_toast(self, text: str) -> None:
        self.sys_toast.text = text
        self.toast_timer = 4.2

    def clear_toast(self) -> None:
        self.toast_timer = 0.0
        self.sys_toast.text = ""

    def set_visitor(self, visitor: Character | None, mood: str = "neutral") -> None:
        self.current_visitor = visitor
        self.current_mood = mood
        if visitor:
            update_nerve_state(visitor)
            tier = get_trust_tier_label(visitor.player_relation)
            nerve_lbl = get_nerve_tier_label(visitor.nerve_state)
            self.visitor_name_lbl.text = f"{visitor.name} · {visitor.profession}"
            self.trust_lbl.text = f"Доверие: {tier}"
            self.nerve_lbl.text = f"Выдержка: {nerve_lbl}"
        else:
            self.visitor_name_lbl.text = ""
            self.trust_lbl.text = ""
            self.nerve_lbl.text = ""

    def update(self, dt: float, visitor: Character | None, mood: str = "neutral") -> None:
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

        call_limit = self._daily_call_limit
        calls_rem = max(0, call_limit - int(getattr(self.state, "calls_used_today", 0)))
        top_str = f"Смена {self.state.day}  ·  Звонки: {calls_rem} из {call_limit}  ·  Водка: {self.state.vodka}"
        if top_str != self._hud_top_str:
            self._hud_top_str = top_str
            self.hud_top.text = top_str

        calls_str = f"Звонков осталось: {calls_rem} из {call_limit}"
        if calls_str != self._last_calls_lbl:
            self._last_calls_lbl = calls_str
            self.empty_calls_lbl.text = calls_str

        if visitor is None:
            vm = build_empty_window_vm(self.state, daily_call_limit=call_limit)
            self.empty_card_title.text = vm.title
            self.empty_card_body.text = vm.body
            self.empty_cta_btn.set_label(vm.cta_label)
            self.empty_cta_action = vm.cta_action

        if self.shoot_btn.visible:
            b_str = f"Выстрел ({self.state.bullets})"
            if b_str != self._last_bullets_lbl:
                self._last_bullets_lbl = b_str
                self.shoot_btn.set_label(b_str)

        self._folder_sync_acc += dt
        if visitor is not self._last_folder_visitor or self._folder_sync_acc >= 0.15:
            self._folder_sync_acc = 0.0
            self._last_folder_visitor = visitor
            self.folder.sync_button_states(self.state, visitor)

    def sync_dock_camera(self, looking_at_desk: bool) -> None:
        self.toggle_cam_btn.set_label("К окошку" if looking_at_desk else "К столу")
        if not looking_at_desk:
            self.set_hovered_desk_label("")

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
        extras = []

        if not looking_at_desk:
            if self.current_visitor is None and not self.active_incident:
                self.empty_cta_btn.on_mouse_motion(x, y)
                hover_items.append(self.empty_cta_btn)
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
                extras.append((self.incident_title, (ix, iy + 44, ix + iw, iy + ih - 24)))
            if self.current_visitor:
                nr = self._hdr_name_r
                extras.append((self.visitor_name_lbl, (nr.x, nr.y, nr.right, nr.top)))
        self.tooltip.update_from_items(hover_items, x, y, extra_texts=extras)

    def draw_visitor_header_strip(self) -> None:
        if arcade is None:
            return
        if self.current_visitor:
            self.visitor_name_lbl.draw()
            self.trust_lbl.draw()
            tb = self._trust_bar_rect
            draw_trust_bar(tb.x, tb.y, tb.w, tb.h, self.current_visitor.player_relation)
            self.nerve_lbl.draw()
            nb = self._nerve_bar_rect
            draw_composure_bar(
                nb.x,
                nb.y,
                nb.w,
                nb.h,
                getattr(self.current_visitor, "composure", 100),
                getattr(self.current_visitor, "nerve_state", "calm"),
            )
            tr = self._hdr_tokens_r
            draw_token_dots(
                tr.x + 12,
                tr.cy,
                int(getattr(self.state, "visitor_actions_left", 0)),
                3,
                radius=5.0,
                gap=18.0,
            )
        else:
            self.empty_window_lbl.draw()
            self.empty_calls_lbl.draw()

    def draw_modals(self) -> None:
        if arcade is None:
            return
        if self.picker.open:
            self.picker.draw(arcade)
        if self.sys_toast.text:
            tr = self._toast_rect
            draw_dossier_panel(tr.x, tr.y, tr.w, tr.h, title_bar=False)
            self.sys_toast.draw()
        self.tooltip.draw()

    def draw(self, looking_at_desk: bool, draw_modals: bool = True) -> None:
        if arcade is None:
            return
        tb = self._top_badge_rect
        draw_ledger_panel(tb.x, tb.y, tb.w, tb.h, title_bar=False)
        self.hud_top.draw()
        self.toggle_cam_btn.draw()
        self.end_day_btn.draw()

        if looking_at_desk:
            if self._hovered_desk_label:
                dr = self._desk_prop_rect
                draw_ledger_panel(dr.x, dr.y, dr.w, dr.h, title_bar=False)
                self.desk_prop_lbl.draw()
        else:
            if self.current_visitor is None and not self.active_incident:
                ex, ey, ew, eh = self._empty_card_rect
                draw_dossier_panel(ex, ey, ew, eh, title_bar=False, ruled=False)
                self.empty_card_title.draw()
                self.empty_card_body.draw()
                self.empty_cta_btn.draw()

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
