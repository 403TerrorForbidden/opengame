import arcade
from controllers.game_flow_ctrl import GameFlowController
from core.audio_manager import AudioManager
from core.entities import Clue, GameState
from core.event_bus import EventBus
from core.rules import check_council_standing, get_council_balance, get_trust_tier_label
from data.asset_loader import AsyncAssetLoader
from data.repositories import SceneRepository
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    CrispText,
    InkStampEffect,
    PALETTE,
    UIButton,
    clip_text,
    draw_dossier_panel,
    draw_ledger_panel,
    draw_soviet_calendar,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class CourtView(arcade.View):
    """Утренний Совет Деревни в зале суда: сукно, архивный бланк, календарь, печать и учёт досье."""

    def __init__(
        self,
        state: GameState,
        repo: SceneRepository,
        loader: AsyncAssetLoader,
        flow_ctrl: GameFlowController,
        bus: EventBus | None = None,
        audio: AudioManager | None = None,
    ):
        super().__init__()
        self.state = state
        self.repo = repo
        self.loader = loader
        self.flow_ctrl = flow_ctrl
        self.bus = bus or flow_ctrl.bus
        self.audio = audio
        self.ink_stamp = InkStampEffect(SCREEN_WIDTH, SCREEN_HEIGHT)

        self.bg_list = arcade.SpriteList()
        bg_tex = self.loader.get_texture("desk_ready/court_bg.png")
        if bg_tex:
            bg = arcade.Sprite(bg_tex)
            bg.scale_x = SCREEN_WIDTH / bg.width
            bg.scale_y = SCREEN_HEIGHT / bg.height
            bg.center_x = SCREEN_WIDTH // 2
            bg.center_y = SCREEN_HEIGHT // 2
            self.bg_list.append(bg)

        self.char_sprites = arcade.SpriteList()
        self.resident_slots: list[tuple[str, arcade.Sprite]] = []
        self._build_court_residents()

        self._sel_outline_list = arcade.SpriteList()
        self._sel_outline_sprite = arcade.Sprite(arcade.make_soft_square_texture(4, (0, 0, 0, 0), outer_alpha=0))
        self._sel_outline_list.append(self._sel_outline_sprite)

        self.selected_char_id: str | None = None
        self.clue_picker_open = False
        self.clue_picker_btns: list[UIButton] = []

        self.header_text = CrispText("", 24, SCREEN_HEIGHT - 24, PALETTE["paper"], 15, bold=True, font_name=FONT_HEADER)
        self.standing_text = CrispText("", 24, SCREEN_HEIGHT - 51, PALETTE["paper_dark"], 13, font_name=FONT_MONO)
        self.sel_text = CrispText(
            "Кликните по жителю на трибуне для выбора цели",
            32, 166, PALETTE["red_dim"], 13, bold=True, font_name=FONT_HEADER,
        )
        self.log_text = CrispText(
            "", 32, 134, PALETTE["ink"], 13, width=770, multiline=True, anchor_y="top", font_name=FONT_BODY,
        )
        self.feedback_text = CrispText(
            clip_text(state.council_feedback, 72) if state.council_feedback else "",
            640, SCREEN_HEIGHT - 108, PALETTE["amber_dial"], 13,
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.picker_title = CrispText(
            "ПРЕДЪЯВИТЬ ПРЯМУЮ УЛИКУ СОВЕТУ",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 196, PALETTE["red_dim"], 14,
            anchor_x="center", bold=True, font_name=FONT_POSTER,
        )

        self.exile_btn = UIButton(
            830, 134, 424, 40, "Изгнать решением Совета (нужно 2/3)", "exile",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_BOOK,
        )
        self.present_clue_btn = UIButton(
            830, 82, 424, 40, "Предъявить прямую улику (лишить голоса)", "clue",
            bg_color=PALETTE["paper"], hover_color=(244, 236, 200),
            border_color=PALETTE["ink_soft"], text_color=PALETTE["ink"], font_size=12, font_name=FONT_BOOK,
        )
        self.to_duty_btn = UIButton(
            830, 24, 424, 44, "Открыть дежурное окошко (День) >>", "start_day",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"], text_color=PALETTE["paper"], font_size=13, font_name=FONT_HEADER,
        )
        self._bindings: list[tuple[str, callable]] = []

    def on_show_view(self) -> None:
        self._bindings = [
            ("COUNCIL_CLUE_PRESENTED", self._on_council_verdict),
            ("COUNCIL_CLUE_REJECTED", self._on_council_verdict),
            ("RESIDENT_EXILED", self._on_exiled),
        ]
        for ev_name, fn in self._bindings:
            self.bus.subscribe(ev_name, fn)

    def on_hide_view(self) -> None:
        for ev_name, fn in self._bindings:
            self.bus.unsubscribe(ev_name, fn)
        self._bindings.clear()

    def _on_council_verdict(self, ev) -> None:
        self.feedback_text.text = clip_text(ev.payload.get("message", self.state.council_feedback), 72)
        is_rej = (ev.name == "COUNCIL_CLUE_REJECTED")
        self.feedback_text.color = PALETTE["stamp_red"] if is_rej else PALETTE["amber_dial"]
        if self.audio:
            self.audio.play_sfx("stamp", volume=0.55)
        self.ink_stamp.trigger("ФАЛЬШИВКА ОТКЛОНЕНА" if is_rej else "УЛИКА ПРИНЯТА СОВЕТОМ", is_positive=not is_rej)

    def _on_exiled(self, _ev) -> None:
        self.feedback_text.text = clip_text(self.state.council_feedback, 72)
        if self.audio:
            self.audio.play_sfx("bell", volume=0.55)
        self.ink_stamp.trigger("ПОСТАНОВЛЕНИЕ: ИЗГНАНИЕ", is_positive=False)

    def _build_court_residents(self) -> None:
        layout = self.repo.get_court_layout()
        if not layout:
            return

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
            used_ids.add(ch.char_id)

    def _open_clue_choice(self, matching: list[Clue]) -> None:
        self.clue_picker_btns.clear()
        self.clue_picker_open = True
        for i, cl in enumerate(matching[:6]):
            ver = " [ПОДЛИННИК]" if cl.verified_by_archivist is True else (" [ФАЛЬШИВКА]" if cl.verified_by_archivist is False else "")
            y = SCREEN_HEIGHT - 252 - i * 46
            self.clue_picker_btns.append(
                UIButton(
                    240, y, 800, 38, clip_text(f"{cl.title}{ver}", 68), f"present:{cl.clue_id}",
                    font_size=12, font_name=FONT_BOOK,
                )
            )
        self.clue_picker_btns.append(
            UIButton(
                SCREEN_WIDTH // 2 - 90, SCREEN_HEIGHT - 256 - len(matching[:6]) * 46, 180, 38,
                "Отмена", "cancel", bg_color=PALETTE["red_dim"], text_color=PALETTE["paper"],
                font_size=12, font_name=FONT_BOOK,
            )
        )

    def on_update(self, delta_time: float) -> None:
        self.ink_stamp.update(delta_time)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if self.clue_picker_open:
            for b in self.clue_picker_btns:
                b.on_mouse_motion(x, y)
            return
        self.exile_btn.on_mouse_motion(x, y)
        self.present_clue_btn.on_mouse_motion(x, y)
        self.to_duty_btn.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.clue_picker_open:
            for b in self.clue_picker_btns:
                if b.contains(x, y):
                    self.clue_picker_open = False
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
            return

        if self.present_clue_btn.contains(x, y) and self.selected_char_id:
            matching = [
                c for c in self.state.clues.values()
                if c.discovered_by_player and c.category == "explicit_cult" and c.target_id == self.selected_char_id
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
                board_tag = {"suspect": " | [!] ПОД ПОДОЗР.", "cleared": " | [+] АЛИБИ", "cult": " | [X] КУЛЬТИСТ"}.get(ch.player_tag, "")
                tier = get_trust_tier_label(ch.player_relation)
                self.sel_text.text = clip_text(
                    f"Выбран: {ch.name} ({ch.profession}) · {tier}{proven_tag}{board_tag}", 62
                )
                return

    def on_draw(self) -> None:
        self.clear()
        if self.bg_list:
            self.bg_list.draw()
        else:
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (30, 24, 18))
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, 260, (52, 40, 28))
        self.char_sprites.draw()

        if self.selected_char_id:
            for cid, sp in self.resident_slots:
                if cid == self.selected_char_id:
                    outline_tex = self.loader.get_contour_highlight_texture(
                        sp.texture, f"court:{cid}:{id(sp.texture)}", color=(232, 178, 84, 240), width=4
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

        draw_ledger_panel(0, SCREEN_HEIGHT - 72, SCREEN_WIDTH, 72, title_bar=False)
        arcade.draw_line(0, SCREEN_HEIGHT - 72, SCREEN_WIDTH, SCREEN_HEIGHT - 72, PALETTE["gold"], 1)
        standing = check_council_standing(self.state)
        bal = get_council_balance(self.state)
        if bal["dominant"] == "moonshiners":
            dom_tag = "ОЗЛОБЛ. САМОГОНЩИКИ!" if bal["dominant_hostile"] else "Перевес: Самогонщики"
        elif bal["dominant"] == "intelligentsia":
            dom_tag = "ОЗЛОБЛ. ИНТЕЛЛИГЕНЦИЯ!" if bal["dominant_hostile"] else "Перевес: Интеллигенция"
        else:
            dom_tag = "Расклад ровный"
        act_num = getattr(self.state, "act", 1)
        self.header_text.text = (
            f"УТРЕННИЙ СОВЕТ ДЕРЕВНИ — АКТ {act_num}/3 · СМЕНА {self.state.day}  |  "
            f"Настроение: {'напряжённое' if self.state.village_anger >= 30 else 'спокойное'}"
        )
        self.standing_text.text = clip_text(
            f"Явка: {standing['total']} | Порог 2/3: {standing['needed']} | За вас: {standing['support']} | "
            f"Самогонщики {bal['moonshiners_inf']}% / Интел. {bal['intelligentsia_inf']}% ({dom_tag})",
            98,
        )
        self.header_text.draw()
        self.standing_text.draw()

        draw_soviet_calendar(SCREEN_WIDTH - 108, SCREEN_HEIGHT - 172, self.state.day)

        if self.feedback_text.text:
            arcade.draw_lrbt_rectangle_filled(120, SCREEN_WIDTH - 130, SCREEN_HEIGHT - 126, SCREEN_HEIGHT - 90, (*PALETTE["panel_dark"], 236))
            arcade.draw_lrbt_rectangle_outline(120, SCREEN_WIDTH - 130, SCREEN_HEIGHT - 126, SCREEN_HEIGHT - 90, PALETTE["red_dim"], 2)
            self.feedback_text.draw()

        # Нижняя консоль: слева архивная справка Совета, справа выпуклые тактильные кнопки
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, 196, (*PALETTE["baize"], 236))
        arcade.draw_line(0, 196, SCREEN_WIDTH, 196, PALETTE["gold"], 2)
        draw_dossier_panel(14, 14, 800, 172, title_bar=False, ruled=True, margin_line=True)
        self.sel_text.draw()
        if self.state.last_night_findings:
            self.log_text.text = clip_text("Находки оперативников: " + " | ".join(self.state.last_night_findings[:2]), 165)
        else:
            self.log_text.text = clip_text(
                "Сводка ночи: " + (" | ".join(self.state.night_log[:2]) if self.state.night_log else "Первое утро смены."),
                165,
            )
        self.log_text.draw()

        has_sel = bool(self.selected_char_id)
        can_exile = bool(standing["can_exile"])
        self.exile_btn.visible = True
        self.exile_btn.set_enabled(has_sel and can_exile)
        self.exile_btn.set_label(
            "Изгнать решением Совета (2/3 поддержки)"
            if can_exile
            else f"Изгнать (нужно {standing['needed']} голосов Совета)"
        )
        self.present_clue_btn.set_enabled(has_sel)
        self.exile_btn.draw()
        self.present_clue_btn.draw()
        self.to_duty_btn.draw()

        if self.clue_picker_open:
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (*PALETTE["shadow"], 185))
            draw_dossier_panel(210, 160, SCREEN_WIDTH - 420, SCREEN_HEIGHT - 320, title_bar=True, ruled=True)
            self.picker_title.draw()
            for b in self.clue_picker_btns:
                b.draw()
        self.ink_stamp.draw()
