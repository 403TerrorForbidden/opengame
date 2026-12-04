import arcade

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
    draw_dossier_panel,
    draw_paper_slip,
    draw_soviet_calendar,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

_EVENING_STAGE_NOTES = {
    1: "Обстановка в посёлке внешне спокойная",
    2: "Над просеками заметен сладкий печной дым",
    3: "В селе тревожно — мельничная закваска бродит, а с просеки тянет гарью",
    4: "РИТУАЛ НА ГРАНИ СРЫВА — ДЕЙСТВУЙТЕ СЕЙЧАС!",
}


class EveningView(arcade.View):
    """Вечерний кабинет дежурного: бумажная картотека, зелёное сукно оперстола, квитанция сельпо и рация."""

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

    def _rebuild_view_state(self) -> None:
        stage_num, _ = get_ritual_stage_info(self.state.ritual_progress)
        act_num = getattr(self.state, "act", 1)
        self.top_bar_text.text = (
            f"ВЕЧЕРНЕЕ ДЕЖУРСТВО · АКТ {act_num}/3 · СМЕНА {self.state.day}  |  "
            f"Водка: {self.state.vodka}  |  Патроны: {self.state.bullets}  |  Подарки: {len(self.state.gifts)}"
        )
        self.stage_note_lbl.text = _EVENING_STAGE_NOTES.get(stage_num, _EVENING_STAGE_NOTES[1])
        self.stage_note_lbl.color = PALETTE["stamp_red"] if stage_num >= 3 else PALETTE["ink_soft"]

        crisis = getattr(self.state, "pending_crisis_text", "").strip()
        if self.state.active_note:
            mark = " [✗ ИСПОЛНЕНО]" if self.state.active_note.completed else " [ЖДЁТ ИСПОЛНЕНИЯ]"
            self.note_text.text = f"{self.state.active_note.text}{mark}"
        elif crisis:
            self.note_text.text = f"[СОБЫТИЕ АКТА {act_num}] {crisis}"
        else:
            self.note_text.text = (
                "Входящих анонимных записок под дверью дежурной части сегодня не обнаружено."
            )

        living = get_living_residents(self.state)
        if not self.selected_cid or not any(c.char_id == self.selected_cid for c in living):
            self.selected_cid = living[0].char_id if living else None

        self.roster_items.clear()
        rox, roy = self.roster_origin
        rw = max(240, self.roster_panel[2] - 40)
        for idx, c in enumerate(living[:11]):
            tags = []
            if c.has_key:
                tags.append("КЛ")
            if c.in_kpz:
                tags.append("КПЗ")
            if c.flirt_count >= 3 and c.player_relation >= 60:
                tags.append("СЕН")
            if c.psycho_revealed:
                tags.append("СВЯЗЬ")
            if c.player_tag == "suspect":
                tags.append("!")
            elif c.player_tag == "cult":
                tags.append("X")
            tag_str = f"[{','.join(tags)}]" if tags else ""
            is_sel = c.char_id == self.selected_cid
            tip_parts = [f"{c.name} — {c.profession} ({c.house_label})"]
            if tag_str:
                tip_parts.append(f"Пометки: {tag_str}")
            self.roster_items.append(
                TypewriterActionItem(
                    rox,
                    roy - idx * self._roster_step,
                    rw,
                    31,
                    f"{idx + 1:02d}. {c.name}",
                    f"sel:{c.char_id}",
                    font_size=12,
                    font_name=FONT_BOOK,
                    bold=is_sel,
                    badge=tag_str,
                    selected=is_sel,
                    tooltip_text=" · ".join(tip_parts),
                )
            )

        t = self._current_target()
        if t:
            key_info = (
                "Запасной ключ на руках (тихий обыск)"
                if t.has_key
                else "Ключа нет (обыск вызовет тревогу)"
            )
            rel_txt = (
                "Доверяет"
                if t.player_relation >= 45
                else (
                    "Расположен"
                    if t.player_relation >= 20
                    else ("Настороже" if t.player_relation >= -10 else "Враждебен")
                )
            )
            self.target_title.text = f"ДЕЛО: {t.name} — {t.profession}"
            self.target_meta.text = (
                f"Адрес: {t.house_label}\n"
                f"Доступ: {key_info}\n"
                f"Отношение: {rel_txt} ({t.player_relation:+d})"
            )
            self.hayloft_btn.visible = t.gender == "F"
            if t.gender == "F":
                ready = t.flirt_count >= 3 and t.player_relation >= 60
                self.hayloft_btn.set_label(
                    "На сеновал с выбранной (готова)"
                    if ready
                    else f"Сеновал (симп. {t.flirt_count}/3, дов. {t.player_relation}/60)",
                    tooltip_text="Ночная встреча на сеновале: требует 3 флирта и доверия >= 60.",
                )
        else:
            self.target_title.text = "Нет доступных жителей"
            self.target_meta.text = ""
            self.hayloft_btn.visible = False

        self.psycho_btn.visible = self.state.psycho_contact_unlocked

        raid_ok, raid_reason = is_raid_ready(self.state)
        self.raid_hint.text = raid_reason
        self.raid_hint.color = PALETTE["amber_dial"] if raid_ok else PALETTE["paper_dark"]
        self.raid_btn.set_enabled(raid_ok)
        if raid_ok:
            self.raid_btn.bg_color = PALETTE["red_dim"]
            self.raid_btn.hover_color = PALETTE["stamp_red"]
            self.raid_btn.text_obj.color = PALETTE["paper"]
            self.raid_btn.set_label(">> Начать ночной рейд на просеку", tooltip_text=raid_reason)
        else:
            self.raid_btn.set_label(
                "Ночной рейд (сначала найдите сектор)", tooltip_text=raid_reason
            )

        order_lines = ["НОЧНОЙ НАРЯД (1 смена/ночь):"]
        for aid, short_name in (("veteran", "Ветеран"), ("rookie", "Стажёр")):
            ag = self.state.detectives.get(aid)
            if not ag or not ag.alive:
                order_lines.append(f"• {short_name}: выбыл из строя")
                continue
            assigned = None
            for h in (1, 2):
                o = ag.orders.get(h)
                if o and o.get("target_id") in self.state.characters:
                    t_name = self.state.characters[o["target_id"]].name.split()[-1]
                    act_lbl = "Обыск" if o["action"] == "search" else "Слежка"
                    roman = "I" if h == 1 else "II"
                    assigned = f"{roman} пол. — {act_lbl} ({t_name})"
                    break
            order_lines.append(f"• {short_name}: {assigned or 'наряд не задан'}")
        self.orders_summary.text = "\n".join(order_lines)

        books = sum(1 for g in self.state.gifts if g == "Книга")
        stews = sum(1 for g in self.state.gifts if g == "Тушёнка")
        ammo_note = "выкуплен" if self.state.ammo_bought_tonight else "1 шт. (блат)"
        self.inventory_text.text = (
            f"Водка (сейф):  {self.state.vodka} бут.\n"
            f"Патроны 7.62:  {self.state.bullets} шт.\n"
            f"Книги / Туш.:  {books} / {stews}\n"
            f"Боезапас:      {ammo_note}"
        )

        ammo_cost = (
            self.ev_ctrl.get_ammo_cost()
            if hasattr(self.ev_ctrl, "get_ammo_cost")
            else self._ammo_cost_base
        )
        ammo_unit = "водки" if ammo_cost in (2, 3, 4) else "водка"
        ammo_lbl = f"3. Патрон 7.62 ({ammo_cost} {ammo_unit})" + (
            " [!]" if ammo_cost > self._ammo_cost_base else ""
        )
        ammo_tip = f"Купить 1 патрон 7.62 к нагану ({ammo_cost} водки; 1 раз за вечер)." + (
            " Наценка: самогонщики враждебны и держат верх в Совете."
            if ammo_cost > self._ammo_cost_base
            else ""
        )
        self.shop_items[2].set_label(ammo_lbl, tooltip_text=ammo_tip)
        self.shop_items[0].set_enabled(self.state.vodka >= 1)
        self.shop_items[1].set_enabled(self.state.vodka >= 1)
        self.shop_items[2].set_enabled(
            self.state.vodka >= ammo_cost and not self.state.ammo_bought_tonight
        )

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if self.radio_overlay:
            self.tooltip.clear()
            self.radio_overlay.on_mouse_motion(x, y)
            return
        for item in self.roster_items:
            item.on_mouse_motion(x, y)
        for item in self.shop_items:
            item.on_mouse_motion(x, y)
        for b in self.action_buttons:
            b.on_mouse_motion(x, y)
        nx, ny, nw, nh = self.note_panel
        ax, ay, aw, _ = self.action_panel
        sx, _, sw, _ = self.shop_panel
        self.tooltip.update_from_items(
            [*self.roster_items, *self.shop_items, *self.action_buttons],
            x,
            y,
            extra_texts=[
                (self.top_bar_text, (20, self.screen_h - 44, self.screen_w - 20, self.screen_h)),
                (self.note_text, (nx + 16, ny, nx + nw - 16, ny + nh - 28)),
                (self.target_title, (ax + 14, 490, ax + aw - 14, 526)),
                (self.target_meta, (ax + 14, 404, ax + aw - 14, 492)),
                (self.orders_summary, (ax + 6, 336, ax + aw - 8, 400)),
                (self.raid_hint, (ax + 6, 144, ax + aw - 8, 200)),
                (self.status_text, (sx + 6, 224, sx + sw - 8, 300)),
                (self.stage_note_lbl, (sx + 6, 108, sx + sw - 110, 222)),
            ],
        )

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.radio_overlay:
            if self.radio_overlay.on_mouse_press(x, y):
                self.radio_overlay = None
                self.tooltip.clear()
                self._rebuild_view_state()
            return
        for item in self.roster_items:
            if item.contains(x, y):
                self.selected_cid = item.action_id.split(":", 1)[1]
                self.status_text.text = ""
                self._confirm_raid = False
                self._rebuild_view_state()
                return
        for item in self.shop_items:
            if item.contains(x, y):
                self._handle_action(item.action_id)
                return
        for b in self.action_buttons:
            if b.contains(x, y):
                self._handle_action(b.action_id)
                return

    def _handle_action(self, act: str) -> None:
        target = self._current_target()
        if act != "start_raid":
            self._confirm_raid = False
        if act == "open_radio":
            self.audio.play_sfx("radio_static", volume=0.48)
            self.tooltip.clear()
            self.radio_overlay = RadioSwitchboardOverlay(
                self.state, self.ev_ctrl, self.screen_w, self.screen_h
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
                self.status_text.text = "За одну ночь на два сеновала не успеешь — скоро рассвет!"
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
                self.status_text.text = "Жительница ещё не готова (нужно 3 флирта и доверие >= 60)."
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
                    warn_parts.append("барабан пуст (0 патр.)")
                if not allies:
                    warn_parts.append("идёте один без союзников")
                self.status_text.text = (
                    f"ОПАСНО ({', '.join(warn_parts)}): нажмите рейд ещё раз для выезда!"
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
        if key == arcade.key.ESCAPE and self.radio_overlay:
            self.radio_overlay = None
            self.tooltip.clear()
            self._rebuild_view_state()

    def on_draw(self) -> None:
        self.clear()
        if self.lamp_tex is None and self.loader is not None:
            # Фоновый рендер виньетки мог завершиться — подхватываем без генерации в кадре.
            self.lamp_tex = self.loader.get_cached_lamp_vignette_texture(
                self.screen_w, self.screen_h
            )
        if self.lamp_tex is not None:
            arcade.draw_texture_rect(
                self.lamp_tex,
                arcade.XYWH(self.screen_w // 2, self.screen_h // 2, self.screen_w, self.screen_h),
            )

        arcade.draw_lrbt_rectangle_filled(
            0, self.screen_w, self.screen_h - 44, self.screen_h, (22, 18, 14, 246)
        )
        arcade.draw_line(
            0, self.screen_h - 44, self.screen_w, self.screen_h - 44, PALETTE["gold"], 1
        )
        self.top_bar_text.draw()

        nx, ny, nw, nh = self.note_panel
        draw_dossier_panel(nx, ny, nw, nh, title_bar=True, ruled=True, margin_line=True)
        self.note_header.draw()
        self.note_text.draw()

        rx, ry, rw, rh = self.roster_panel
        draw_dossier_panel(rx, ry, rw, rh, title_bar=True, ruled=True, margin_line=True)

        ax, ay, aw, ah = self.action_panel
        arcade.draw_lrbt_rectangle_filled(ax, ax + aw, ay, ay + ah, (*PALETTE["baize"], 244))
        arcade.draw_lrbt_rectangle_outline(ax, ax + aw, ay, ay + ah, PALETTE["gold"], 2)
        arcade.draw_lrbt_rectangle_filled(
            ax + 1, ax + aw - 1, ay + ah - 34, ay + ah - 1, (24, 44, 32, 248)
        )
        arcade.draw_line(ax + 6, ay + ah - 34, ax + aw - 6, ay + ah - 34, PALETTE["gold"], 1)
        draw_dossier_panel(
            ax + 14, 404, max(200, aw - 28), 122, title_bar=False, ruled=True, margin_line=False
        )

        sx, sy, sw, sh = self.shop_panel
        draw_paper_slip(sx, sy, sw, sh, title_bar=True)
        arcade.draw_line(sx + 12, 434, sx + sw - 14, 434, (*PALETTE["folder_dark"], 130), 1)
        arcade.draw_line(sx + 12, 306, sx + sw - 14, 306, (*PALETTE["folder_dark"], 130), 1)

        self.roster_header.draw()
        self.ops_header.draw()
        self.shop_header.draw()

        self.target_title.draw()
        self.target_meta.draw()
        self.orders_summary.draw()
        self.raid_hint.draw()
        self.inventory_text.draw()
        self.status_text.draw()
        self.stage_note_lbl.draw()
        draw_soviet_calendar(self.calendar_pos[0], self.calendar_pos[1], self.state.day)

        for item in self.roster_items:
            item.draw()
        for item in self.shop_items:
            item.draw()
        for b in self.action_buttons:
            b.draw()

        if self.radio_overlay:
            self.radio_overlay.draw()
        else:
            self.tooltip.draw()
