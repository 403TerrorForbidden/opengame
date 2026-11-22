import random
import arcade
from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from controllers.interrogation_ctrl import InterrogationController
from core.audio_manager import AudioManager
from core.entities import GameState
from core.event_bus import EventBus
from data.asset_loader import AsyncAssetLoader
from data.repositories import SceneRepository
from ui.duty_desk_scene import DutyDeskScene, SCREEN_HEIGHT, SCREEN_WIDTH
from ui.duty_hud import DutyHUD
from ui.effects import FirstPersonRevolverEffect
from ui.evidence_drawer import EvidenceDrawerWidget
from ui.overlays import DayPhoneOverlay, MapOverlay, NotebookOverlay
from ui.widgets import TypewriterDialogueBox


class DutyView(arcade.View):
    """Дневная дежурная часть: окошко, стол, выдвижной ящик улик, опросы и беседы по душам."""

    def __init__(
        self, bus: EventBus, state: GameState, repo: SceneRepository,
        loader: AsyncAssetLoader, audio: AudioManager, flow_ctrl: GameFlowController,
        inter_ctrl: InterrogationController, desk_ctrl: DeskAndEveningController,
    ):
        super().__init__()
        self.bus = bus
        self.state = state
        self.repo = repo
        self.loader = loader
        self.audio = audio
        self.flow_ctrl = flow_ctrl
        self.inter_ctrl = inter_ctrl
        self.desk_ctrl = desk_ctrl

        self.audio.play_music("day_ambient", volume=0.35)

        self.world_camera = arcade.Camera2D()
        self.ui_camera = arcade.Camera2D()
        self.cam_y = 0.0
        self.target_cam_y = 0.0
        self.looking_at_desk = False

        self.scene = DutyDeskScene(repo, loader)
        self.hud = DutyHUD(state)
        self.drawer = EvidenceDrawerWidget(state, repo, loader)

        rev_tex = loader.get_texture("desk_ready/gun.png") or loader.get_texture("desk_ready/revolver.png")
        self.revolver_fx = FirstPersonRevolverEffect(rev_tex, SCREEN_WIDTH, SCREEN_HEIGHT)

        d_cfg = self.scene.win_cfg.get("dialogue_box", {"x": 236, "y": 8, "w": 808, "h": 152})
        dx = max(236.0, float(d_cfg.get("x", 236)))
        dy = float(d_cfg.get("y", 8))
        dw = min(808.0, max(760.0, float(d_cfg.get("w", 808))))
        dh = max(148.0, float(d_cfg.get("h", 152)))
        self.dialogue_box = TypewriterDialogueBox(dx, dy, dw, dh)
        self.active_overlay = None
        self._bindings: list[tuple[str, callable]] = []

    def on_show_view(self) -> None:
        self._subscribe_events()
        if self.state.last_night_findings:
            self.hud.show_toast(
                f"Оперативники доставили новых улик: {len(self.state.last_night_findings)} (см. ящик [S])"
            )

    def on_hide_view(self) -> None:
        self._unsubscribe_events()

    def _subscribe_events(self) -> None:
        self._unsubscribe_events()
        bindings = [
            ("VISITOR_CALLED", self._on_visitor_called),
            ("SHOW_DIALOGUE", self._on_show_dialogue),
            ("VISITOR_DISMISSED", self._on_visitor_dismissed),
            ("REVOLVER_FIRED", self._on_revolver_fired),
            ("TOGGLE_REVOLVER", self._on_toggle_revolver),
            ("OPEN_OVERLAY", self._on_open_overlay),
            ("SYSTEM_MSG", self._on_system_msg),
            ("CONTRADICTION_FOUND", self._on_contradiction),
            ("INCIDENT_RESOLVED", self._on_incident_resolved),
        ]
        self._bindings = bindings
        for name, handler in bindings:
            self.bus.subscribe(name, handler)

    def _unsubscribe_events(self) -> None:
        for name, handler in self._bindings:
            self.bus.unsubscribe(name, handler)
        self._bindings.clear()

    def _on_visitor_called(self, ev) -> None:
        self.scene.show_visitor(ev.payload["char_id"], ev.payload.get("emotion", "neutral"))
        self.dialogue_box.set_dialogue(ev.payload["name"], ev.payload["text"])
        self.hud.set_active_incident(ev.payload.get("incident"))
        self._set_camera_to_desk(False)

    def _on_show_dialogue(self, ev) -> None:
        v = self.inter_ctrl.current_visitor
        if v:
            self.scene.set_emotion(v.char_id, ev.payload.get("emotion", "neutral"))
            self.dialogue_box.set_dialogue(v.name, ev.payload["text"])
            self.drawer.rebuild_clues()

    def _on_visitor_dismissed(self, _ev) -> None:
        self.scene.hide_visitor()
        self.hud.set_active_incident(None)

    def _on_incident_resolved(self, _ev) -> None:
        self.hud.set_active_incident(None)

    def _on_system_msg(self, ev) -> None:
        self.hud.show_toast(ev.payload.get("text", ""))

    def _on_revolver_fired(self, _ev) -> None:
        self.audio.play_sfx("gunshot", volume=0.75)
        self.revolver_fx.trigger_shot()
        self.scene.hide_visitor()
        self.dialogue_box.set_system_msg("Выстрел. Посетитель упал за окошком.")

    def _on_toggle_revolver(self, ev) -> None:
        drawn = ev.payload.get("drawn", False)
        self.hud.shoot_btn.visible = drawn
        if drawn:
            self._set_camera_to_desk(False)
            self.hud.show_toast("Табельный наган в руке.")

    def _on_contradiction(self, _ev) -> None:
        self.drawer.rebuild_clues()
        self.hud.show_toast("ПРОТИВОРЕЧИЕ! Новая запись добавлена в выдвижной ящик.")

    def _on_open_overlay(self, ev) -> None:
        ov = ev.payload.get("overlay")
        if ov == "map":
            self.active_overlay = MapOverlay(
                self.loader.get_texture("desk_ready/map_final.png"),
                self.repo.get_village_map(), self.state, SCREEN_WIDTH, SCREEN_HEIGHT,
            )
        elif ov == "notebook":
            self.active_overlay = NotebookOverlay(self.state, self.desk_ctrl, SCREEN_WIDTH, SCREEN_HEIGHT)
        elif ov == "phone":
            self.active_overlay = DayPhoneOverlay(self.state, self.inter_ctrl, SCREEN_WIDTH, SCREEN_HEIGHT)

    def _set_camera_to_desk(self, to_desk: bool) -> None:
        self.looking_at_desk = to_desk
        self.target_cam_y = self.scene.desk_offset_y if to_desk else 0.0
        self.hud.toggle_cam_btn.set_label("▲ Вернуться к окошку (W)" if to_desk else "▼ Осмотреть стол (S)")
        if to_desk:
            self.drawer.rebuild_clues()

    def on_update(self, dt: float) -> None:
        self.loader.poll_ready()
        self.scene.update(dt)
        self.dialogue_box.update(dt)
        self.revolver_fx.update(dt)
        self.drawer.update(dt)

        if abs(self.target_cam_y - self.cam_y) > 0.5:
            self.cam_y += (self.target_cam_y - self.cam_y) * min(1.0, dt * 8.5)
        sx = random.uniform(-8, 8) if self.revolver_fx.shake_timer > 0 else 0.0
        sy = random.uniform(-8, 8) if self.revolver_fx.shake_timer > 0 else 0.0
        self.world_camera.position = (SCREEN_WIDTH / 2 + sx, SCREEN_HEIGHT / 2 + self.cam_y + sy)

        v_name = self.inter_ctrl.current_visitor.name if self.inter_ctrl.current_visitor else "Никого (наберите по Телефону)"
        self.hud.update(dt, v_name)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if self.active_overlay:
            self.active_overlay.on_mouse_motion(x, y)
            return
        if self.looking_at_desk:
            self.drawer.on_mouse_motion(x, y)
        self.hud.on_mouse_motion(x, y, self.looking_at_desk)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.active_overlay:
            res = self.active_overlay.on_mouse_press(x, y)
            if res in (True, "close", "close_and_raise"):
                self.active_overlay = None
            return

        if self.hud.clue_picker_open:
            for b in self.hud.clue_picker_btns:
                if b.contains(x, y):
                    if b.action_id == "page_prev":
                        self.hud.open_clue_picker(self.hud.clue_picker_mode, self.hud.clue_picker_page - 1)
                        return
                    if b.action_id == "page_next":
                        self.hud.open_clue_picker(self.hud.clue_picker_mode, self.hud.clue_picker_page + 1)
                        return
                    self.hud.clue_picker_open = False
                    if b.action_id != "cancel":
                        mode, cid = b.action_id.split(":", 1)
                        if mode == "blackmail":
                            self.inter_ctrl.apply_tactic("blackmail", extra=cid)
                        else:
                            self.inter_ctrl.show_or_give_clue(cid, transfer=(mode == "give"))
                        self.drawer.rebuild_clues()
                    return
            return

        if not self.looking_at_desk and self.hud.active_incident:
            if self.hud.inc_accept_btn.contains(x, y):
                self.inter_ctrl.resolve_current_incident(True)
                return
            if self.hud.inc_reject_btn.contains(x, y):
                self.inter_ctrl.resolve_current_incident(False)
                return

        if not self.looking_at_desk and (
            self.dialogue_box.x <= x <= self.dialogue_box.x + self.dialogue_box.w
            and self.dialogue_box.y <= y <= self.dialogue_box.y + self.dialogue_box.h
        ):
            if self.dialogue_box.skip_animation():
                return

        if self.hud.toggle_cam_btn.contains(x, y):
            self._set_camera_to_desk(not self.looking_at_desk)
        elif self.hud.end_day_btn.contains(x, y):
            self.flow_ctrl.proceed_to_evening()
        elif self.hud.shoot_btn.contains(x, y):
            self.inter_ctrl.shoot_visitor()
            self.hud.shoot_btn.visible = self.state.revolver_drawn
        elif self.looking_at_desk:
            if self.drawer.on_mouse_press(x, y):
                self.audio.play_sfx("drawer", volume=0.55)
                return
            prop = self.scene.hit_test_desk_prop(x, y + self.cam_y)
            if prop:
                self.desk_ctrl.on_desk_prop_clicked(prop)
        else:
            for b in self.hud.tactic_buttons:
                if b.contains(x, y):
                    self._dispatch_tactic(b.action_id)
                    break

    def _dispatch_tactic(self, act: str) -> None:
        if act == "next_visitor":
            self.inter_ctrl.call_next_in_queue()
        elif not self.inter_ctrl.current_visitor:
            self.hud.show_toast("Сначала наберите до 6 свидетелей по Телефону на столе!")
        elif act == "ask_self":
            self.inter_ctrl.ask_about_self()
        elif act == "talk_soul":
            self.inter_ctrl.talk_heart_to_heart()
        elif act == "ask_h1":
            self.inter_ctrl.ask_night_whereabouts(1)
        elif act == "ask_h2":
            self.inter_ctrl.ask_night_whereabouts(2)
        elif act == "ask_sightings":
            self.inter_ctrl.ask_about_sightings()
        elif act == "show_clue":
            self.hud.open_clue_picker(mode="inspect", page=0)
        elif act == "blackmail":
            self.hud.open_clue_picker(mode="blackmail", page=0)
        elif act == "gift":
            self.inter_ctrl.apply_tactic("gift", extra=next(iter(self.state.gifts), None))
        elif act == "kpz":
            self.inter_ctrl.send_visitor_to_kpz()
        else:
            self.inter_ctrl.apply_tactic(act)

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key == arcade.key.ESCAPE:
            self.active_overlay = None
            self.hud.clue_picker_open = False
        elif key in (arcade.key.SPACE, arcade.key.ENTER) and not self.looking_at_desk and not self.active_overlay:
            self.dialogue_box.skip_animation()
        elif key in (arcade.key.DOWN, arcade.key.S):
            self._set_camera_to_desk(True)
        elif key in (arcade.key.UP, arcade.key.W):
            self._set_camera_to_desk(False)

    def on_draw(self) -> None:
        self.clear()
        self.world_camera.use()
        self.scene.draw()
        self.ui_camera.use()
        if self.looking_at_desk:
            self.drawer.draw()
        self.hud.draw(self.looking_at_desk)
        if not self.looking_at_desk:
            self.dialogue_box.draw()
            self.revolver_fx.draw(active=self.state.revolver_drawn)
        if self.active_overlay:
            self.active_overlay.draw()
