"""Вечерний кабинет дежурного: суконный пульт ночи, плоская опись жителей и сельпо."""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from core.audio_manager import AudioManager
from core.entities import GameState
from core.rules import get_living_residents, get_raid_allies, get_ritual_stage_info, is_raid_ready
from data.config_loader import get_game_config
from ui.overlays import RadioSwitchboardOverlay
from ui.texture_loader import TextureLoader
from ui.views.evening_view_build import build_evening_widgets
from ui.views.hayloft_view import HayloftView
from ui.views.raid_view import NightRaidView
from ui.widgets import (
    FONT_BOOK,
    PALETTE,
    TypewriterActionItem,
    draw_card,
    draw_dossier_panel,
    draw_hairline,
    draw_soviet_calendar,
    draw_texture_safe,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

_EVENING_STAGE_NOTES = {
    1: "Обстановка в посёлке внешне спокойная.",
    2: "Над просеками заметен сладкий печной дым.",
    3: "В селе тревожно — с просеки тянет гарью.",
    4: "Ритуал на грани срыва — действуйте сейчас.",
}


def _bottles_word(n: int) -> str:
    n_abs = abs(int(n))
    if n_abs % 10 == 1 and n_abs % 100 != 11:
        return "бутылка"
    if n_abs % 10 in (2, 3, 4) and n_abs % 100 not in (12, 13, 14):
        return "бутылки"
    return "бутылок"


def _bottles_genitive(n: int) -> str:
    n_abs = abs(int(n))
    if n_abs % 10 == 1 and n_abs % 100 != 11:
        return "бутылку"
    if n_abs % 10 in (2, 3, 4) and n_abs % 100 not in (12, 13, 14):
        return "бутылки"
    return "бутылок"


def _plural_ru(n: int, one: str, few: str, many: str) -> str:
    n_abs = abs(int(n))
    if n_abs % 10 == 1 and n_abs % 100 != 11:
        return one
    if n_abs % 10 in (2, 3, 4) and n_abs % 100 not in (12, 13, 14):
        return few
    return many


class EveningView(arcade.View):
    """Спокойный вечерний экран подготовки ночных нарядов, припасов и выезда."""

    def __init__(
        self,
        state: GameState,
        loader: TextureLoader,
        audio: AudioManager,
        flow_ctrl: GameFlowController,
        ev_ctrl: DeskAndEveningController,
    ):
        super().__init__()
        self.state = state
        self.loader = loader
        self.audio = audio
        self.flow_ctrl = flow_ctrl
        self.ev_ctrl = ev_ctrl

        g_cfg = get_game_config()
        scr = g_cfg.get("screen", {})
        self.screen_w = int(scr.get("width", SCREEN_WIDTH))
        self.screen_h = int(scr.get("height", SCREEN_HEIGHT))
        self._ammo_cost_base = int(g_cfg.get("balance", {}).get("ammo_cost_base", 2))
        self._people_scroll = 0
        self._people_visible_count = 1
        self._people_max_scroll = 0

        build_evening_widgets(self)

    def _current_target(self):
        if self.selected_cid and self.selected_cid in self.state.characters:
            ch = self.state.characters[self.selected_cid]
            if ch.alive and not ch.exiled:
                return ch
        living = get_living_residents(self.state)
        if living:
            self.selected_cid = living[0].char_id
            return living[0]
        return None

    def _build_people_list(self, living: list) -> None:
        self.roster_items.clear()
        self._row_stripes.clear()
        lr = self._people_list_rect
        count = len(living)
        if count == 0:
            self._people_scroll = 0
            self._people_max_scroll = 0
            return
        row_h = min(38.0, max(26.0, lr.h / max(1, count)))
        visible_count = max(1, int(lr.h // row_h))
        self._people_visible_count = visible_count
        self._people_max_scroll = max(0, count - visible_count)
        self._people_scroll = max(0, min(getattr(self, "_people_scroll", 0), self._people_max_scroll))
        chunk = living[self._people_scroll : self._people_scroll + visible_count]
        for i, c in enumerate(chunk):
            ry = lr.top - row_h - i * row_h
            badge = ""
            stripe = None
            if c.in_kpz:
                badge, stripe = "КПЗ", PALETTE["warn_amber"]
            elif c.player_tag == "cult":
                badge, stripe = "Сектант", PALETTE["stamp_red"]
            elif c.player_tag == "suspect":
                badge, stripe = "Под подозрением", PALETTE["warn_amber"]
            elif c.player_tag == "cleared" or c.cleared_by_alibi:
                badge, stripe = "Алиби", PALETTE["ok_green"]
            elif c.has_key:
                badge = "ключ"
            self._row_stripes.append(stripe)
            self.roster_items.append(
                TypewriterActionItem(
                    lr.x,
                    ry,
                    lr.w,
                    row_h,
                    c.name,
                    f"sel:{c.char_id}",
                    font_size=12,
                    font_name=FONT_BOOK,
                    bold=(c.char_id == self.selected_cid),
                    selected=(c.char_id == self.selected_cid),
                    badge=badge,
                    badge_color=stripe if stripe is not None else PALETTE["ink_muted"],
                    flat_row=True,
                    tooltip_text=f"{c.name} — {c.profession} ({c.house_label})",
                )
            )

    def _rebuild_view_state(self) -> None:
        self.mode_switch.set_selected(self.right_mode)
        stage_num, _ = get_ritual_stage_info(self.state.ritual_progress)
        act_num = int(getattr(self.state, "act", 1) or 1)
        self.top_bar_text.text = (
            f"Вечернее дежурство · Акт {act_num} из 3 · Смена {self.state.day}   |   "
            f"Водка: {self.state.vodka}   ·   Патроны: {self.state.bullets}   ·   Подарки: {len(self.state.gifts)}"
        )
        self.stage_note_lbl.text = _EVENING_STAGE_NOTES.get(stage_num, _EVENING_STAGE_NOTES[1])
        self.stage_note_lbl.color = PALETTE["red_on_dark"] if stage_num >= 3 else PALETTE["paper_dark"]

        crisis = getattr(self.state, "pending_crisis_text", "").strip()
        if self.state.active_note:
            mark = " — исполнено" if self.state.active_note.completed else " — ждёт исполнения"
            self.note_text.text = f"{self.state.active_note.text}{mark}"
        elif crisis:
            self.note_text.text = f"Событие акта {act_num}: {crisis}"
        else:
            self.note_text.text = "Новых записок под дверью дежурной части сегодня нет."

        living = get_living_residents(self.state)
        if not self.selected_cid or not any(c.char_id == self.selected_cid for c in living):
            self.selected_cid = living[0].char_id if living else None
        self._build_people_list(living)

        t = self._current_target()
        if t:
            key_info = "запасной ключ есть (тихий обыск)" if t.has_key else "ключа нет (обыск поднимет тревогу)"
            rel_txt = (
                "доверяет"
                if t.player_relation >= 45
                else ("расположен" if t.player_relation >= 20 else ("настороже" if t.player_relation >= -10 else "враждебен"))
            )
            self.target_title.text = t.name
            self.target_meta.text = (
                f"{t.profession}\n"
                f"{t.house_label}\n"
                f"Доступ: {key_info}\n"
                f"Отношение: {rel_txt} ({t.player_relation:+d})"
            )
            self.hayloft_btn.visible = t.gender == "F"
            if t.gender == "F":
                ready = t.flirt_count >= 3 and t.player_relation >= 60
                self.hayloft_btn.set_label(
                    "Встреча на сеновале (готова)"
                    if ready
                    else f"Сеновал: знаков внимания {t.flirt_count} из 3, доверие {t.player_relation} из 60",
                    tooltip_text="Ночная встреча требует 3 знака внимания и доверие не ниже 60.",
                )
        else:
            self.target_title.text = "Нет доступных жителей"
            self.target_meta.text = ""
            self.hayloft_btn.visible = False

        self.psycho_btn.visible = bool(self.state.psycho_contact_unlocked)

        raid_ok, raid_reason = is_raid_ready(self.state)
        self.raid_hint.text = (
            f"Ночной рейд готов: {raid_reason}"
            if raid_ok
            else f"Ночной рейд пока закрыт: {raid_reason}"
        )
        self.raid_hint.color = PALETTE["amber_dial"] if raid_ok else PALETTE["paper_dark"]
        self.raid_btn.visible = True
        self.raid_btn.set_enabled(raid_ok)
        self.raid_btn.set_label("Ночной рейд", tooltip_text=raid_reason)

        order_lines = ["Назначено на ночь:"]
        for aid, short_name in (("veteran", "Ветеран"), ("rookie", "Стажёр")):
            ag = self.state.detectives.get(aid)
            if not ag or not ag.alive:
                order_lines.append(f"— {short_name}: выбыл")
                continue
            assigned = None
            for h in (1, 2):
                o = ag.orders.get(h)
                if o and o.get("target_id") in self.state.characters:
                    t_name = self.state.characters[o["target_id"]].name.split()[-1]
                    act_lbl = "обыск" if o["action"] == "search" else "слежка"
                    half_lbl = "первая половина" if h == 1 else "вторая половина"
                    assigned = f"{half_lbl}, {act_lbl} ({t_name})"
                    break
            order_lines.append(f"— {short_name}: {assigned or 'свободен'}")
        self.orders_summary.text = "\n".join(order_lines)

        books = sum(1 for g in self.state.gifts if g == "Книга")
        stews = sum(1 for g in self.state.gifts if g == "Тушёнка")
        ammo_note = "выкуплен" if self.state.ammo_bought_tonight else "доступен"
        self.inventory_text.text = (
            f"Водка в сейфе:  {self.state.vodka} {_bottles_word(self.state.vodka)}\n"
            f"Патроны 7.62:   {self.state.bullets} {_plural_ru(self.state.bullets, 'патрон', 'патрона', 'патронов')}\n"
            f"Книги: {books}   ·   Тушёнка: {stews}\n"
            f"Патрон сегодня: {ammo_note}"
        )

        ammo_cost = (
            self.ev_ctrl.get_ammo_cost()
            if hasattr(self.ev_ctrl, "get_ammo_cost")
            else self._ammo_cost_base
        )
        extra = " (наценка)" if ammo_cost > self._ammo_cost_base else ""
        self.shop_items[2].set_label(
            f"3. Патрон 7.62 ({ammo_cost} {_bottles_genitive(ammo_cost)} водки){extra}",
            tooltip_text=f"Один патрон к нагану ({ammo_cost} {_bottles_genitive(ammo_cost)} водки, один раз за вечер).",
        )
        self.shop_items[0].set_enabled(self.state.vodka >= 1)
        self.shop_items[1].set_enabled(self.state.vodka >= 1)
        self.shop_items[2].set_enabled(
            self.state.vodka >= ammo_cost and not self.state.ammo_bought_tonight
        )

    def on_mouse_scroll(self, _x: float, _y: float, _scroll_x: float, scroll_y: float) -> None:
        if self.radio_overlay or self.right_mode != "people" or not scroll_y:
            return
        direction = -1 if scroll_y > 0 else 1
        self._people_scroll = max(
            0,
            min(
                getattr(self, "_people_scroll", 0) + direction,
                getattr(self, "_people_max_scroll", 0),
            ),
        )
        self._build_people_list(get_living_residents(self.state))

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if self.radio_overlay:
            self.tooltip.clear()
            self.radio_overlay.on_mouse_motion(x, y)
            return
        self.mode_switch.on_mouse_motion(x, y)
        hover = [self.open_radio_btn, self.raid_btn, self.start_night_btn]
        if self.right_mode == "people":
            hover.extend(self.roster_items)
            if self.hayloft_btn.visible:
                hover.append(self.hayloft_btn)
            if self.psycho_btn.visible:
                hover.append(self.psycho_btn)
        else:
            hover.extend(self.shop_items)
        for item in hover:
            item.on_mouse_motion(x, y)
        self.tooltip.update_from_items(hover, x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.radio_overlay:
            if self.radio_overlay.on_mouse_press(x, y):
                self.radio_overlay = None
                self.tooltip.clear()
                self._rebuild_view_state()
            return

        hit_mode = self.mode_switch.hit_test(x, y)
        if hit_mode and hit_mode != self.right_mode:
            self.right_mode = hit_mode
            self.mode_switch.set_selected(hit_mode)
            self.tooltip.clear()
            return

        if self.open_radio_btn.contains(x, y):
            self._handle_action("open_radio")
            return
        if self.raid_btn.contains(x, y):
            self._handle_action("start_raid")
            return
        if self.start_night_btn.contains(x, y):
            self._handle_action("start_night")
            return

        if self.right_mode == "people":
            for item in self.roster_items:
                if item.contains(x, y):
                    self.selected_cid = item.action_id.split(":", 1)[1]
                    self.status_text.text = ""
                    self._confirm_raid = False
                    self._rebuild_view_state()
                    return
            if self.hayloft_btn.visible and self.hayloft_btn.contains(x, y):
                self._handle_action("hayloft")
                return
            if self.psycho_btn.visible and self.psycho_btn.contains(x, y):
                self._handle_action("psycho_kill")
                return
        else:
            for item in self.shop_items:
                if item.contains(x, y):
                    self._handle_action(item.action_id)
                    return

    def _handle_action(self, act: str) -> None:
        target = self._current_target()
        if act != "start_raid":
            self._confirm_raid = False
        if act == "open_radio":
            self.audio.play_sfx("radio_static", volume=0.48)
            self.tooltip.clear()
            self.radio_overlay = RadioSwitchboardOverlay(
                self.state, self.ev_ctrl, self.screen_w, self.screen_h, loader=self.loader
            )
        elif act == "shop_book":
            self.audio.play_sfx("paper", volume=0.45)
            _, msg = self.ev_ctrl.buy_in_shop_detailed("Книга")
            self.status_text.text = msg
            self._rebuild_view_state()
        elif act == "shop_stew":
            self.audio.play_sfx("paper", volume=0.45)
            _, msg = self.ev_ctrl.buy_in_shop_detailed("Тушёнка")
            self.status_text.text = msg
            self._rebuild_view_state()
        elif act == "shop_ammo":
            self.audio.play_sfx("cock", volume=0.5)
            _, msg = self.ev_ctrl.buy_in_shop_detailed("Патроны")
            self.status_text.text = msg
            self._rebuild_view_state()
        elif act == "hayloft" and target:
            if self.state.hayloft_visited_tonight:
                self.status_text.text = "За одну ночь на два сеновала не успеешь."
                return
            scene_text = self.ev_ctrl.go_to_hayloft(target.char_id)
            if scene_text:
                self.state.hayloft_visited_tonight = True
                self.window.show_view(
                    HayloftView(
                        target.name,
                        scene_text,
                        self.loader,
                        self.audio,
                        lambda: self.window.show_view(self),
                        char_id=target.char_id,
                    )
                )
            else:
                self.status_text.text = (
                    "Жительница ещё не готова: нужно 3 знака внимания и доверие не ниже 60."
                )
        elif act == "psycho_kill" and target:
            ok, msg = self.ev_ctrl.hire_psycho_killer(target.char_id)
            if ok:
                self.audio.play_sfx("stamp", volume=0.55)
            self.status_text.text = msg
            if ok:
                self.selected_cid = None
                self._rebuild_view_state()
        elif act == "start_raid":
            ready, reason = is_raid_ready(self.state)
            if not ready:
                self.status_text.text = reason
                return
            allies = get_raid_allies(self.state)
            if (self.state.bullets == 0 or not allies) and not self._confirm_raid:
                self._confirm_raid = True
                warn_parts = []
                if self.state.bullets == 0:
                    warn_parts.append("без патронов")
                if not allies:
                    warn_parts.append("без союзников")
                self.status_text.text = (
                    f"Рискованный выезд ({', '.join(warn_parts)}): нажмите кнопку рейда ещё раз."
                )
                self.audio.play_sfx("paper", volume=0.45)
                return
            self._confirm_raid = False
            if getattr(self.ev_ctrl, "db", None) is not None:
                self.ev_ctrl.db.save_game(self.state)
            self.audio.play_sfx("cock", volume=0.55)
            self.window.show_view(
                NightRaidView(
                    self.state,
                    self.loader,
                    self.audio,
                    self.flow_ctrl,
                    on_back=lambda: self.window.show_view(self),
                )
            )
        elif act == "start_night":
            self.audio.play_sfx("paper", volume=0.5)
            self.ev_ctrl.check_anonymous_note_completion()
            self.flow_ctrl.run_night_and_next_morning()

    def on_key_press(self, key: int, modifiers: int) -> None:
        if arcade is not None and key == arcade.key.ESCAPE and self.radio_overlay:
            self.radio_overlay = None
            self.tooltip.clear()
            self._rebuild_view_state()

    def on_draw(self) -> None:
        if arcade is None:
            return
        self.clear()
        if self.lamp_tex is None and self.loader is not None:
            self.lamp_tex = self.loader.get_cached_lamp_vignette_texture(self.screen_w, self.screen_h)
        if self.lamp_tex is not None:
            draw_texture_safe(
                self.lamp_tex, self.screen_w // 2, self.screen_h // 2, self.screen_w, self.screen_h
            )
        else:
            arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, PALETTE["panel_dark"])

        tb = self.top_bar_rect
        arcade.draw_lrbt_rectangle_filled(tb.x, tb.right, tb.y, tb.top, (*PALETTE["slate_dark"], 244))
        arcade.draw_lrbt_rectangle_outline(tb.x, tb.right, tb.y, tb.top, PALETTE["gold"], 1)
        self.top_bar_text.draw()

        nx, ny, nw, nh = self.note_panel
        draw_dossier_panel(nx, ny, nw, nh, title_bar=False, ruled=False)
        self.note_header.draw()
        self.note_text.draw()

        ax, ay, aw, ah = self.action_panel
        draw_card(ax, ay, aw, ah, fill=(*PALETTE["baize"], 242), border=PALETTE["gold"], border_width=2)
        self.ops_header.draw()
        ob = self._orders_box
        draw_card(ob.x, ob.y, ob.w, ob.h, fill=(*PALETTE["baize_deep"], 240), border=PALETTE["gold"], shadow=False)
        self.orders_summary.draw()
        self.stage_note_lbl.draw()
        draw_soviet_calendar(self.calendar_pos[0], self.calendar_pos[1], self.state.day)
        self.open_radio_btn.draw()
        self.raid_hint.draw()

        rx, ry, rw, rh = self.roster_panel
        draw_dossier_panel(rx, ry, rw, rh, title_bar=False, ruled=False)
        self.mode_switch.draw()

        if self.right_mode == "people":
            lr = self._people_list_rect
            draw_hairline(lr.x, lr.top, lr.right, lr.top, PALETTE["folder_dark"], 1)
            for item, stripe in zip(self.roster_items, self._row_stripes):
                item.draw()
                if stripe is not None and not item.selected:
                    arcade.draw_lrbt_rectangle_filled(
                        item.x, item.x + 3, item.y + 4, item.y + item.h - 4, stripe
                    )
            tc = self._target_card_rect
            draw_hairline(tc.x - 10, tc.y, tc.x - 10, tc.top, PALETTE["paper_rule"], 1)
            self.target_title.draw()
            self.target_meta.draw()
            if self.hayloft_btn.visible:
                self.hayloft_btn.draw()
            if self.psycho_btn.visible:
                self.psycho_btn.draw()
        else:
            self.shop_header.draw()
            draw_hairline(
                self._inv_rect.x,
                self._inv_rect.top - 22,
                self._inv_rect.right,
                self._inv_rect.top - 22,
                PALETTE["paper_rule"],
                1,
            )
            self.inventory_text.draw()
            for item in self.shop_items:
                item.draw()

        self.status_text.draw()
        self.raid_btn.draw()
        self.start_night_btn.draw()

        if self.radio_overlay:
            self.radio_overlay.draw()
        else:
            self.tooltip.draw()
