import arcade
from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from core.audio_manager import AudioManager
from core.entities import GameState
from core.rules import get_living_residents, get_ritual_stage_info, is_raid_ready
from data.asset_loader import AsyncAssetLoader
from ui.overlays import RadioSwitchboardOverlay
from ui.views.hayloft_view import HayloftView
from ui.views.raid_view import NightRaidView
from ui.widgets import (
    FONT_BODY,
    FONT_HEADER,
    FONT_MONO,
    FONT_SANS,
    PALETTE,
    CrispText,
    UIButton,
    clip_text,
    draw_dossier_panel,
    draw_ledger_panel,
    draw_ritual_gauge,
    draw_soviet_calendar,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class EveningView(arcade.View):
    """Вечерний кабинет дежурного: форма № 4-ОВД, рация (1 смена/ночь на сыщика), сельпо, сеновал и рейд."""

    def __init__(
        self,
        state: GameState,
        loader: AsyncAssetLoader,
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

        self.audio.play_music("night_ambient", volume=0.4)
        self.lamp_tex = loader.get_lamp_vignette_texture(SCREEN_WIDTH, SCREEN_HEIGHT)

        self.selected_cid: str | None = None
        self.radio_overlay: RadioSwitchboardOverlay | None = None

        self.top_bar_text = CrispText(
            "", 28, SCREEN_HEIGHT - 22, PALETTE["paper"], 13,
            anchor_y="center", bold=True, font_name=FONT_SANS,
        )
        self.note_header = CrispText(
            "ВХОДЯЩЕЕ ДОНЕСЕНИЕ (АНОНИМНАЯ ЗАПИСКА / СОБЫТИЕ)",
            42, 650, PALETTE["amber_dial"], 13, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.note_text = CrispText(
            "", 42, 626, PALETTE["paper"], 13,
            width=1190, multiline=True, anchor_y="top", font_name=FONT_BODY,
        )

        self.roster_header = CrispText(
            "СПИСОК ЖИТЕЛЕЙ (КЛИК — ВЫБОР)",
            42, 555, PALETTE["red_dim"], 13, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.ops_header = CrispText(
            "ОПЕРАТИВНЫЕ МЕРОПРИЯТИЯ",
            512, 555, PALETTE["red_dim"], 13, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.shop_header = CrispText(
            "СЕЛЬПО // НАКЛАДНАЯ",
            952, 555, PALETTE["red_dim"], 13, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )

        self.target_title = CrispText(
            "", 512, 526, PALETTE["ink"], 14, width=392, multiline=True, anchor_y="top",
            bold=True, font_name=FONT_HEADER,
        )
        self.target_meta = CrispText(
            "", 512, 486, PALETTE["ink_soft"], 13, width=392, multiline=True, anchor_y="top", font_name=FONT_BODY,
        )
        self.orders_summary = CrispText(
            "", 512, 404, PALETTE["ink"], 12, width=392, multiline=True, anchor_y="top", font_name=FONT_SANS,
        )
        self.raid_hint = CrispText(
            "", 512, 192, PALETTE["red_dim"], 12, width=392, multiline=True, anchor_y="top", bold=True, font_name=FONT_SANS,
        )

        self.inventory_text = CrispText(
            "", 952, 526, PALETTE["ink"], 13, width=284, multiline=True, anchor_y="top", font_name=FONT_BODY,
        )
        self.status_text = CrispText(
            "", 952, 276, PALETTE["red_dim"], 12, width=284, multiline=True, anchor_y="top", bold=True, font_name=FONT_SANS,
        )
        self.gauge_label = CrispText(
            "", 952, 174, PALETTE["ink_soft"], 12, bold=True, font_name=FONT_MONO,
        )

        self.roster_buttons: list[UIButton] = []
        self.psycho_btn = UIButton(
            512, 206, 392, 36, "Тайное поручение контакту (1 водка)", "psycho_kill",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"],
            font_size=12, font_name=FONT_SANS,
        )
        self.hayloft_btn = UIButton(
            512, 250, 392, 36, "Встреча на сеновале с выбранной", "hayloft",
            bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"], text_color=PALETTE["ink"],
            font_size=12, font_name=FONT_SANS,
        )
        self.raid_btn = UIButton(
            512, 104, 392, 40, ">> Начать ночной рейд на просеку", "start_raid",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"], text_color=PALETTE["paper"], font_size=13, font_name=FONT_HEADER,
        )
        self.action_buttons = [
            UIButton(
                512, 294, 392, 36, "Радиостанция «Лён-В» (Приказы)", "open_radio",
                bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"], text_color=PALETTE["paper"],
                font_size=12, font_name=FONT_SANS,
            ),
            self.hayloft_btn,
            self.psycho_btn,
            self.raid_btn,
            UIButton(952, 382, 284, 36, "Книга (1 водка)", "shop_book", font_size=12, font_name=FONT_SANS),
            UIButton(952, 338, 284, 36, "Тушёнка (1 водка)", "shop_stew", font_size=12, font_name=FONT_SANS),
            UIButton(952, 294, 284, 36, "1 Патрон (2 водки · 1/вечер)", "shop_ammo", font_size=12, font_name=FONT_SANS),
            UIButton(
                SCREEN_WIDTH - 374, 24, 346, 44, "Завершить вечер и начать ночь >>", "start_night",
                bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"], text_color=PALETTE["paper"],
                font_size=13, font_name=FONT_SANS,
            ),
        ]
        self._rebuild_view_state()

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
        _, stage_name = get_ritual_stage_info(self.state.ritual_progress)
        act_num = getattr(self.state, "act", 1)
        self.top_bar_text.text = clip_text(
            f"ВЕЧЕР · АКТ {act_num}/3 · СМЕНА {self.state.day}  |  ОБРЯД: {self.state.ritual_progress}% ({stage_name.upper()})  |  "
            f"ВОДКА: {self.state.vodka}  |  ПАТР: {self.state.bullets}  |  ПОДАРКИ: {len(self.state.gifts)}",
            96,
        )
        self.gauge_label.text = f"УГРОЗА ОБРЯДА: {self.state.ritual_progress}%"

        crisis = getattr(self.state, "pending_crisis_text", "").strip()
        if self.state.active_note:
            mark = " [ИСПОЛНЕНО]" if self.state.active_note.completed else " [ЖДЁТ ИСПОЛНЕНИЯ]"
            self.note_text.text = clip_text(f"{self.state.active_note.text}{mark}", 175)
        elif crisis:
            self.note_text.text = clip_text(f"[СОБЫТИЕ АКТА {act_num}] {crisis}", 175)
        else:
            self.note_text.text = "Входящих анонимных записок под дверью дежурной части сегодня не обнаружено."

        living = get_living_residents(self.state)
        if not self.selected_cid or not any(c.char_id == self.selected_cid for c in living):
            self.selected_cid = living[0].char_id if living else None

        self.roster_buttons.clear()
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
            tag_str = f" [{','.join(tags)}]" if tags else ""
            is_sel = (c.char_id == self.selected_cid)
            bg = PALETTE["baize"] if is_sel else PALETTE["paper_dark"]
            hov = PALETTE["baize_hover"] if is_sel else PALETTE["paper"]
            fg = PALETTE["paper"] if is_sel else PALETTE["ink"]
            self.roster_buttons.append(
                UIButton(
                    38, 498 - idx * 37, 432, 33, clip_text(f"{c.name}{tag_str}", 38), f"sel:{c.char_id}",
                    bg_color=bg, hover_color=hov, text_color=fg, font_size=12,
                    font_name=FONT_SANS, align_left=True, bold=is_sel,
                )
            )

        t = self._current_target()
        if t:
            key_info = "Запасной ключ на руках (тихий обыск)" if t.has_key else "Ключа нет (обыск вызовет тревогу)"
            rel_txt = (
                "Доверяет" if t.player_relation >= 45
                else ("Расположен" if t.player_relation >= 20
                      else ("Настороже" if t.player_relation >= -10 else "Враждебен"))
            )
            self.target_title.text = clip_text(f"{t.name} — {t.profession}", 36)
            self.target_meta.text = (
                f"Адрес: {t.house_label}\n"
                f"Доступ: {key_info}\n"
                f"Отношение: {rel_txt} ({t.player_relation:+d})"
            )
            self.hayloft_btn.visible = (t.gender == "F")
            if t.gender == "F":
                ready = (t.flirt_count >= 3 and t.player_relation >= 60)
                self.hayloft_btn.set_label(
                    "На сеновал с выбранной (готова)" if ready else f"Сеновал (симп. {t.flirt_count}/3, дов. {t.player_relation}/60)"
                )
        else:
            self.target_title.text = "Нет доступных жителей"
            self.target_meta.text = ""
            self.hayloft_btn.visible = False

        self.psycho_btn.visible = self.state.psycho_contact_unlocked

        raid_ok, raid_reason = is_raid_ready(self.state)
        self.raid_hint.text = clip_text(raid_reason, 96)
        self.raid_hint.color = PALETTE["baize"] if raid_ok else PALETTE["ink_soft"]
        self.raid_btn.set_enabled(raid_ok)
        if raid_ok:
            self.raid_btn.bg_color = PALETTE["red_dim"]
            self.raid_btn.hover_color = PALETTE["stamp_red"]
            self.raid_btn.text_obj.color = PALETTE["paper"]
            self.raid_btn.set_label(">>  Начать ночной рейд на просеку")
        else:
            self.raid_btn.set_label("Ночной рейд (сначала найдите сектор)")

        if self.status_text.text:
            self.status_text.text = clip_text(self.status_text.text, 84)

        order_lines = ["НОЧНОЙ НАРЯД (1 смена/ночь на сыщика):"]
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
        ammo_note = "куплен (лимит)" if self.state.ammo_bought_tonight else "доступно 1 шт."
        self.inventory_text.text = (
            f"Водка в сейфе:  {self.state.vodka} бут.\n"
            f"Патроны (наган): {self.state.bullets} шт.\n"
            f"Подарки: Книга ({books}), Тушёнка ({stews})\n"
            f"Блат-патрон:    {ammo_note}"
        )

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if self.radio_overlay:
            self.radio_overlay.on_mouse_motion(x, y)
            return
        for b in self.roster_buttons:
            b.on_mouse_motion(x, y)
        for b in self.action_buttons:
            b.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.radio_overlay:
            if self.radio_overlay.on_mouse_press(x, y):
                self.radio_overlay = None
                self._rebuild_view_state()
            return
        for b in self.roster_buttons:
            if b.contains(x, y):
                self.selected_cid = b.action_id.split(":", 1)[1]
                self.status_text.text = ""
                self._rebuild_view_state()
                return
        for b in self.action_buttons:
            if b.contains(x, y):
                self._handle_action(b.action_id)
                return

    def _handle_action(self, act: str) -> None:
        target = self._current_target()
        if act == "open_radio":
            self.audio.play_sfx("phone_dial", volume=0.5)
            self.radio_overlay = RadioSwitchboardOverlay(self.state, self.ev_ctrl, SCREEN_WIDTH, SCREEN_HEIGHT)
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
                    HayloftView(target.name, scene_text, self.loader, self.audio, lambda: self.window.show_view(self))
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
            self.audio.play_sfx("cock", volume=0.55)
            self.window.show_view(
                NightRaidView(
                    self.state, self.loader, self.audio, self.flow_ctrl,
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
            self._rebuild_view_state()

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_texture_rect(self.lamp_tex, arcade.XYWH(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2, SCREEN_WIDTH, SCREEN_HEIGHT))

        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 44, SCREEN_HEIGHT, (18, 19, 17, 245))
        arcade.draw_line(0, SCREEN_HEIGHT - 44, SCREEN_WIDTH, SCREEN_HEIGHT - 44, PALETTE["red_dim"], 1)
        self.top_bar_text.draw()

        draw_ledger_panel(28, 584, 1224, 80, title_bar=True)
        self.note_header.draw()
        self.note_text.draw()

        draw_dossier_panel(28, 92, 452, 478, title_bar=True)
        draw_dossier_panel(496, 92, 424, 478, title_bar=True)
        draw_dossier_panel(936, 92, 316, 478, title_bar=True)

        self.roster_header.draw()
        self.ops_header.draw()
        self.shop_header.draw()

        self.target_title.draw()
        self.target_meta.draw()
        self.orders_summary.draw()
        self.raid_hint.draw()
        self.inventory_text.draw()
        self.status_text.draw()
        self.gauge_label.draw()
        draw_ritual_gauge(952, 140, 176, 22, self.state.ritual_progress, self.state.ritual_max)
        draw_soviet_calendar(1144, 102, self.state.day)

        for b in self.roster_buttons:
            b.draw()
        for b in self.action_buttons:
            b.draw()

        if self.radio_overlay:
            self.radio_overlay.draw()
