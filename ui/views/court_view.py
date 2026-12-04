import arcade

from controllers.game_flow_ctrl import GameFlowController
from core.audio_manager import AudioManager
from core.entities import Clue, GameState
from core.event_bus import EventBus
from core.rules import check_council_standing, get_council_balance, get_trust_tier_label
from data.repositories import SceneRepository
from ui.crisp_text import warm_objects
from ui.texture_loader import TextureLoader
from core.logging_config import get_logger
from ui.views.court_view_build import build_court_widgets, iter_court_build_steps
from ui.widgets import (
    FONT_BOOK,
    PALETTE,
    UIButton,
    draw_dossier_panel,
    draw_ledger_panel,
    draw_soviet_calendar,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

logger = get_logger(__name__)


class CourtView(arcade.View):
    """Утренний Совет Деревни в зале суда: сукно, архивный бланк, календарь, печать и учёт досье."""

    def __init__(
        self,
        state: GameState,
        repo: SceneRepository,
        loader: TextureLoader,
        flow_ctrl: GameFlowController,
        bus: EventBus | None = None,
        audio: AudioManager | None = None,
        defer_widgets: bool = False,
    ):
        super().__init__()
        self.state = state
        self.repo = repo
        self.loader = loader
        self.flow_ctrl = flow_ctrl
        self.bus = bus or flow_ctrl.bus
        self.audio = audio
        # ЕДИНАЯ СИСТЕМА ПРОГРЕВА: defer_widgets=True НЕ строит виджеты в __init__
        # (полная сборка = один тяжёлый кадр посреди геймплея). Вместо этого шаги
        # собираются генератором и выполняются ПО ОДНОМУ из общего тика прогрева
        # (main._warm_tick -> warm_state); on_show_view гарантированно достраивает
        # остаток синхронно (finish_warm).
        self.warm_state = "building" if defer_widgets else "ready"
        self._build_steps: list = list(iter_court_build_steps(self)) if defer_widgets else []
        self._steps_done: set[int] = set()
        if not defer_widgets:
            build_court_widgets(self)

    # ------------------------------------------------- поэтапная сборка (прогрев)
    def warm_step(self) -> bool:
        """Выполняет ОДИН шаг сборки виджетов. True — сборка завершена.

        Вызывается из общего тика прогрева: максимум один виджет за кадр,
        поэтому предсборка суда вне экрана не даёт микрозадержек в геймплее.
        """
        if self.warm_state != "building":
            return True
        pending = [i for i in range(len(self._build_steps)) if i not in self._steps_done]
        if not pending:
            self.warm_state = "ready"
            return True
        idx = pending[0]
        self._steps_done.add(idx)  # прогресс гарантирован даже при исключении
        try:
            self._build_steps[idx]()
        except Exception as exc:
            logger.warning("court build step %s: %s", idx, exc)
        if len(self._steps_done) == len(self._build_steps):
            self.warm_state = "ready"
            return True
        return False

    def finish_warm(self) -> None:
        """Синхронно достраивает оставшиеся шаги (худший случай = старое поведение)."""
        while not self.warm_step():
            pass

    def _ensure_built(self) -> None:
        """Гарантирует полную сборку перед показом экрана."""
        self.finish_warm()
        if getattr(self, "header_text", None) is None:
            # критичный шаг не выполнился (ошибка в фоне) — достраиваем с нуля:
            # все шаги идемпотентны (переприсвоение атрибутов/пересборка списков)
            build_court_widgets(self)
            self.warm_state = "ready"

    def on_show_view(self) -> None:
        self._ensure_built()
        self._bindings = [
            ("COUNCIL_CLUE_PRESENTED", self._on_council_verdict),
            ("COUNCIL_CLUE_REJECTED", self._on_council_verdict),
            ("RESIDENT_EXILED", self._on_exiled),
        ]
        for ev_name, fn in self._bindings:
            self.bus.subscribe(ev_name, fn)
        # Пересборка жителей из текущего состояния: за ночь кто-то мог умереть/быть
        # изгнан. Портреты уже в кэше (preload_court_textures) — пересборка дешёвая.
        self._build_court_residents()
        self.selected_char_id = None  # выбор прошлого утра не переносится
        self._texts_warm = False
        # Обратная связь Совета актуальна на момент показа (не прошлого дня).
        if getattr(self, "feedback_text", None) is not None:
            self.feedback_text.text = self.state.council_feedback or ""
            self.feedback_text.color = PALETTE["amber_dial"]
        self._refresh_header()

    def on_hide_view(self) -> None:
        for ev_name, fn in self._bindings:
            self.bus.unsubscribe(ev_name, fn)
        self._bindings.clear()

    def _refresh_header(self) -> None:
        """Пересчитывает расклад Совета и обновляет тексты/лейблы (вне on_draw)."""
        standing = check_council_standing(self.state)
        bal = get_council_balance(self.state)
        if bal["dominant"] == "moonshiners":
            dom_tag = (
                "⚠ ОЗЛОБЛ. САМОГОНЩИКИ!" if bal["dominant_hostile"] else "Перевес: Самогонщики"
            )
        elif bal["dominant"] == "intelligentsia":
            dom_tag = (
                "⚠ ОЗЛОБЛ. ИНТЕЛЛИГЕНЦИЯ!" if bal["dominant_hostile"] else "Перевес: Интеллигенция"
            )
        else:
            dom_tag = "Расклад ровный"
        act_num = getattr(self.state, "act", 1)
        if self.state.village_anger >= 70:
            mood_lbl = "⚠ УГРОЗА БУНТА!"
        elif self.state.village_anger >= 35:
            mood_lbl = "напряжённое"
        else:
            mood_lbl = "спокойное"
        self.header_text.text = (
            f"УТРЕННИЙ СОВЕТ ДЕРЕВНИ — АКТ {act_num}/3 · СМЕНА {self.state.day}  |  Настроение: {mood_lbl}"
        )
        self.standing_text.text = (
            f"За: {standing['support']} | Против: {standing['against']} | Порог 2/3: {standing['needed']} (явка {standing['total']}) | "
            f"Самогон. {bal['moonshiners_inf']}% / Интел. {bal['intelligentsia_inf']}% · {dom_tag}"
        )

        if self.state.last_night_findings:
            self.log_text.text = "Находки оперативников: " + " | ".join(
                self.state.last_night_findings[:2]
            )
        elif getattr(self.state, "last_note_reply", "") and (
            self.state.day - getattr(self.state, "last_note_reply_day", -99) <= 1
        ):
            # Ответ анонимов на исполненную записку не должен теряться за прочими строками ночи.
            self.log_text.text = self.state.last_note_reply
        else:
            self.log_text.text = "Сводка ночи: " + (
                " | ".join(self.state.night_log[:2])
                if self.state.night_log
                else "Первое утро смены."
            )

        has_sel = bool(self.selected_char_id)
        exile_used = bool(getattr(self.state, "council_exile_used", False))
        can_exile = bool(standing["can_exile"]) and not exile_used
        self.exile_btn.visible = True
        self.exile_btn.set_enabled(has_sel and can_exile)
        if exile_used:
            self.exile_btn.set_label("Лимит изгнания исчерпан (1 раз за игру)")
        elif standing["can_exile"]:
            self.exile_btn.set_label("Изгнать решением Совета (2/3, 1 раз за игру)")
        else:
            self.exile_btn.set_label(f"Изгнать (нужно {standing['needed']} голосов, 1 раз за игру)")
        self.present_clue_btn.set_enabled(has_sel)

    def _on_council_verdict(self, ev) -> None:
        self.feedback_text.text = ev.payload.get("message", self.state.council_feedback) or ""
        is_rej = ev.name == "COUNCIL_CLUE_REJECTED"
        self.feedback_text.color = PALETTE["stamp_red"] if is_rej else PALETTE["amber_dial"]
        if self.audio:
            self.audio.play_sfx("stamp", volume=0.55)
        self.ink_stamp.trigger(
            "ФАЛЬШИВКА ОТКЛОНЕНА" if is_rej else "УЛИКА ПРИНЯТА СОВЕТОМ", is_positive=not is_rej
        )
        self._refresh_header()

    def _on_exiled(self, _ev) -> None:
        self.feedback_text.text = self.state.council_feedback or ""
        if self.audio:
            self.audio.play_sfx("bell", volume=0.55)
        self.ink_stamp.trigger("ПОСТАНОВЛЕНИЕ: ИЗГНАНИЕ", is_positive=False)
        self._refresh_header()

    def _build_court_residents(self) -> None:
        raw_layout = self.repo.get_court_layout()
        if not raw_layout:
            return
        # Идемпотентность: при предсоздании вью вне экрана и повторном показе
        # пересобираем список спрайтов заново из актуального состояния.
        self.char_sprites = arcade.SpriteList()
        self.resident_slots = []

        # Если в JSON есть кастомные слоты (например, chairman_1), отбрасываем дефолтные ключи-дубликаты без суффикса
        custom_names = {
            cfg.get("name")
            for k, cfg in raw_layout.items()
            if isinstance(cfg, dict) and k != cfg.get("name")
        }
        layout = {
            k: v
            for k, v in raw_layout.items()
            if not (isinstance(v, dict) and k in custom_names and k == v.get("name"))
        }

        def _z_key(kv):
            _, val = kv
            return val.get("z_index", 2) if isinstance(val, dict) else 2

        ordered_slots = sorted(layout.items(), key=_z_key)
        living_chars = [c for c in self.state.characters.values() if c.alive and not c.exiled]
        used_ids: set[str] = set()

        for slot_key, cfg in ordered_slots:
            if not isinstance(cfg, dict):
                continue
            folder_name = cfg.get("name", slot_key)
            ch = self.state.characters.get(folder_name)
            if ch is not None and not (ch.alive and not ch.exiled):
                continue
            if ch is None:
                candidates = [c for c in living_chars if c.char_id not in used_ids]
                if not candidates:
                    break
                ch = candidates[0]
            if ch.char_id in used_ids:
                continue

            tex = self.loader.get_court_character_texture(
                ch.char_id,
                crop_bottom=float(cfg.get("crop_bottom", 0.0)),
                flip_x=bool(cfg.get("flip_x", False)),
                brightness=float(cfg.get("brightness", 1.0)),
            )
            if not tex:
                used_ids.add(ch.char_id)
                continue

            sp = arcade.Sprite(tex)
            sp.scale = float(cfg.get("scale", 0.42))
            sp.center_x = float(cfg.get("x", 640))
            sp.center_y = float(cfg.get("y", 360))
            self.char_sprites.append(sp)
            self.resident_slots.append((ch.char_id, sp))
            # Прогрев аур-обводки заранее: иначе при первом клике обводка ставится
            # в фоновую генерацию и появляется с задержкой в несколько кадров.
            self.loader.request_contour_highlight_texture(
                sp.texture,
                f"court:{ch.char_id}:{id(sp.texture)}",
                color=(232, 178, 84, 240),
                width=4,
            )
            used_ids.add(ch.char_id)

    def _open_clue_choice(self, matching: list[Clue]) -> None:
        self.clue_picker_btns.clear()
        self.clue_picker_open = True
        self.tooltip.clear()
        for i, cl in enumerate(matching[:6]):
            ver = (
                " [ПОДЛИННИК]"
                if cl.verified_by_archivist is True
                else (" [ФАЛЬШИВКА]" if cl.verified_by_archivist is False else "")
            )
            y = self.screen_h - 252 - i * 46
            full_lbl = f"{cl.title}{ver}"
            self.clue_picker_btns.append(
                UIButton(
                    240,
                    y,
                    800,
                    38,
                    full_lbl,
                    f"present:{cl.clue_id}",
                    font_size=12,
                    font_name=FONT_BOOK,
                    tooltip_text=f"{full_lbl}\n{cl.description}",
                )
            )
        self.clue_picker_btns.append(
            UIButton(
                self.screen_w // 2 - 90,
                self.screen_h - 256 - len(matching[:6]) * 46,
                180,
                38,
                "Отмена",
                "cancel",
                bg_color=PALETTE["red_dim"],
                text_color=PALETTE["paper"],
                font_size=12,
                font_name=FONT_BOOK,
            )
        )

    def on_update(self, delta_time: float) -> None:
        if not self._texts_warm:
            self._texts_warm = warm_objects(self, budget_ms=5.0)
        if self.loader:
            self.loader.drain_deferred(max_items=2)
        self.ink_stamp.update(delta_time)
        self._hud_refresh_acc += delta_time
        if self._hud_refresh_acc >= 0.5:
            self._hud_refresh_acc = 0.0
            self._refresh_header()

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if self.clue_picker_open:
            for b in self.clue_picker_btns:
                b.on_mouse_motion(x, y)
            self.tooltip.update_from_items(self.clue_picker_btns, x, y)
            return
        self.exile_btn.on_mouse_motion(x, y)
        self.present_clue_btn.on_mouse_motion(x, y)
        self.to_duty_btn.on_mouse_motion(x, y)
        dx0, dy0, dw, _ = self.dossier_panel
        fbx, fby = self.feedback_pos
        self.tooltip.update_from_items(
            [self.exile_btn, self.present_clue_btn, self.to_duty_btn],
            x,
            y,
            extra_texts=[
                (self.header_text, (16, self.screen_h - 40, self.screen_w - 16, self.screen_h - 4)),
                (
                    self.standing_text,
                    (16, self.screen_h - 70, self.screen_w - 16, self.screen_h - 36),
                ),
                (self.sel_text, (dx0 + 4, 152, dx0 + dw - 4, 184)),
                (self.log_text, (dx0 + 4, dy0 + 4, dx0 + dw - 4, 146)),
                (self.feedback_text, (fbx - 520, fby - 18, fbx + 510, fby + 18)),
            ],
        )

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.clue_picker_open:
            for b in self.clue_picker_btns:
                if b.contains(x, y):
                    self.clue_picker_open = False
                    self.tooltip.clear()
                    if b.action_id.startswith("present:"):
                        _, cid = b.action_id.split(":", 1)
                        self.flow_ctrl.present_cult_clue_to_council(cid)
                    return
            return

        if self.to_duty_btn.contains(x, y):
            if self.audio:
                self.audio.play_sfx("bell", volume=0.45)
            self.flow_ctrl.proceed_to_day_duty()
            return

        if self.exile_btn.contains(x, y) and self.selected_char_id:
            if self.flow_ctrl.council_exile_resident(self.selected_char_id):
                self.selected_char_id = None
                self.char_sprites = arcade.SpriteList()
                self.resident_slots.clear()
                self._build_court_residents()
            self._refresh_header()
            return

        if self.present_clue_btn.contains(x, y) and self.selected_char_id:
            matching = [
                c
                for c in self.state.clues.values()
                if c.discovered_by_player
                and c.category == "explicit_cult"
                and c.target_id == self.selected_char_id
            ]
            if not matching:
                self.feedback_text.text = "На этого жителя нет найденной прямой улики культа!"
                self.feedback_text.color = PALETTE["amber_dial"]
            elif len(matching) == 1:
                self.flow_ctrl.present_cult_clue_to_council(matching[0].clue_id)
            else:
                self._open_clue_choice(matching)
            return

        for cid, sp in reversed(self.resident_slots):
            if sp.collides_with_point((x, y)):
                self.selected_char_id = cid
                ch = self.state.characters[cid]
                proven_tag = " [УЛИЧЁН]" if cid in self.state.proven_cult_ids else ""
                board_tag = {
                    "suspect": " | [!] ПОД ПОДОЗР.",
                    "cleared": " | [+] АЛИБИ",
                    "cult": " | [X] КУЛЬТИСТ",
                }.get(ch.player_tag, "")
                tier = get_trust_tier_label(ch.player_relation)
                self.sel_text.text = (
                    f"Выбран: {ch.name} ({ch.profession}) · {tier}{proven_tag}{board_tag}"
                )
                self._refresh_header()
                return

    def on_draw(self) -> None:
        self.clear()
        if self.bg_list:
            self.bg_list.draw()
        else:
            arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (30, 24, 18))
            arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, 260, (52, 40, 28))
        self.char_sprites.draw()

        if self.selected_char_id:
            for cid, sp in self.resident_slots:
                if cid == self.selected_char_id:
                    ckey = f"court:{cid}:{id(sp.texture)}"
                    outline_tex = self.loader.get_cached_contour(
                        ckey, color=(232, 178, 84, 240), width=4
                    )
                    if outline_tex is None:
                        self.loader.request_contour_highlight_texture(
                            sp.texture, ckey, color=(232, 178, 84, 240), width=4
                        )
                    if outline_tex is not None:
                        hl = self._sel_outline_sprite
                        hl.texture = outline_tex
                        hl.center_x = sp.center_x
                        hl.center_y = sp.center_y
                        hl.scale_x = sp.scale_x
                        hl.scale_y = sp.scale_y
                        hl.angle = sp.angle
                        self._sel_outline_list.draw()
                    break

        draw_ledger_panel(0, self.screen_h - 72, self.screen_w, 72, title_bar=False)
        arcade.draw_line(
            0, self.screen_h - 72, self.screen_w, self.screen_h - 72, PALETTE["gold"], 1
        )
        self.header_text.draw()
        self.standing_text.draw()

        draw_soviet_calendar(self.calendar_pos[0], self.calendar_pos[1], self.state.day)

        if self.feedback_text.text:
            fbx, fby = self.feedback_pos
            arcade.draw_lrbt_rectangle_filled(
                fbx - 520, fbx + 510, fby - 18, fby + 18, (*PALETTE["panel_dark"], 236)
            )
            arcade.draw_lrbt_rectangle_outline(
                fbx - 520, fbx + 510, fby - 18, fby + 18, PALETTE["red_dim"], 2
            )
            self.feedback_text.draw()

        cx, cy, cw, ch = self.console_rect
        arcade.draw_lrbt_rectangle_filled(cx, cx + cw, cy, cy + ch, (*PALETTE["baize"], 236))
        arcade.draw_line(cx, cy + ch, cx + cw, cy + ch, PALETTE["gold"], 2)
        dx, dy, dw, dh = self.dossier_panel
        draw_dossier_panel(dx, dy, dw, dh, title_bar=False, ruled=True, margin_line=True)
        self.sel_text.draw()
        self.log_text.draw()

        self.exile_btn.draw()
        self.present_clue_btn.draw()
        self.to_duty_btn.draw()

        if self.clue_picker_open:
            arcade.draw_lrbt_rectangle_filled(
                0, self.screen_w, 0, self.screen_h, (*PALETTE["shadow"], 185)
            )
            draw_dossier_panel(
                210, 160, self.screen_w - 420, self.screen_h - 320, title_bar=True, ruled=True
            )
            self.picker_title.draw()
            for b in self.clue_picker_btns:
                b.draw()
        self.ink_stamp.draw()
        self.tooltip.draw()
