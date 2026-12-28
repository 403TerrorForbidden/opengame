"""Дневная дежурная часть: окошко с полным обзором, чистый стол, протокол и папка."""

from __future__ import annotations

import inspect
import random
from collections.abc import Callable
from typing import cast

import arcade

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from controllers.interrogation_ctrl import InterrogationController
from core.audio_manager import AudioManager
from core.entities import GameState
from core.event_bus import EventBus
from core.logging_config import get_logger
from data.config_loader import get_game_config
from data.repositories import SceneRepository
from ui.crisp_text import collect_cached_gpu_textures, warm_objects
from ui.duty_desk_scene import SCREEN_HEIGHT, SCREEN_WIDTH, DutyDeskScene
from ui.duty_hud import DutyHUD
from ui.effects import FirstPersonRevolverEffect
from ui.evidence_drawer import EvidenceDrawerWidget
from ui.note_overlay import NoteOverlay
from ui.overlays import DayPhoneOverlay, MapOverlay, NotebookOverlay
from ui.texture_loader import TextureLoader
from ui.widgets import InkStampEffect, TypewriterDialogueBox

logger = get_logger(__name__)

_DESK_PROP_LABELS: dict[str, str] = {
    "phone": "Телефон дежурного",
    "notebook": "Журнал дела",
    "book": "Журнал дела",
    "map": "Карта совхоза",
    "map_final": "Карта совхоза",
    "revolver": "Табельный наган",
    "gun": "Табельный наган",
    "bullets": "Патроны",
    "ammo": "Патроны",
    "anonymous_note": "Записка под дверью",
}


class DutyView(arcade.View):
    """Дневная дежурная часть в духе Papers, Please: чистое окошко и стол предметов."""

    def __init__(
        self,
        bus: EventBus,
        state: GameState,
        repo: SceneRepository,
        loader: TextureLoader,
        audio: AudioManager,
        flow_ctrl: GameFlowController,
        inter_ctrl: InterrogationController,
        desk_ctrl: DeskAndEveningController,
        deferred_warm: bool = False,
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

        scr = get_game_config().get("screen", {})
        self.screen_w = int(scr.get("width", SCREEN_WIDTH))
        self.screen_h = int(scr.get("height", SCREEN_HEIGHT))
        win_cfg = repo.get_window_layout() if hasattr(repo, "get_window_layout") else None

        self.world_camera = arcade.Camera2D()
        self.ui_camera = arcade.Camera2D()
        self.cam_y = 0.0
        self.target_cam_y = 0.0
        self.looking_at_desk = False
        self.current_mood = "neutral"

        self.scene = cast("DutyDeskScene", None)
        self.hud = cast("DutyHUD", None)
        self.drawer = cast("EvidenceDrawerWidget", None)
        self.ink_stamp = cast("InkStampEffect", None)
        self.revolver_fx = cast("FirstPersonRevolverEffect", None)
        self.dialogue_box = cast("TypewriterDialogueBox", None)
        self.active_overlay = None
        self._pending_choices = None
        self._bindings: list[tuple[str, Callable]] = []
        self._overlay_cache: dict[str, object] = {}
        self._poll_acc = 0.0
        self._next_cue_timer: float | None = None
        self._spawn_delay: float | None = None
        self._desk_arrival_pending = False
        self._built = False
        self._build_steps: list[Callable[[], None]] = [
            self._build_scene,
            self._build_hud,
            self._build_effects,
            self._build_dialogue_box,
            self._build_map_overlay,
            self._build_notebook_overlay,
            self._build_phone_overlay,
            self._build_note_overlay,
        ]
        self.win_cfg = win_cfg
        if not deferred_warm:
            self._ensure_built()

    def _build_scene(self) -> None:
        self.scene = DutyDeskScene(
            self.repo, self.loader, initial_bullets=self.state.bullets, deferred=True
        )

    def _build_hud(self) -> None:
        self.hud = DutyHUD(self.state, layout=self.win_cfg)

    def _build_effects(self) -> None:
        self.drawer = EvidenceDrawerWidget(self.state, self.repo, self.loader)
        self.ink_stamp = InkStampEffect(self.screen_w, self.screen_h)
        rev_tex = self.loader.get_texture("desk_ready/gun.png") or self.loader.get_texture(
            "desk_ready/revolver.png"
        )
        smoke_tex = self.loader.get_gunsmoke_puff_texture()
        self.revolver_fx = FirstPersonRevolverEffect(
            rev_tex, self.screen_w, self.screen_h, smoke_tex=smoke_tex
        )

    def _build_dialogue_box(self) -> None:
        dx, dy, dw, dh = self.hud.dialogue_rect
        self.dialogue_box = TypewriterDialogueBox(
            dx, dy, dw, dh, dark_mode=False, show_speaker=False
        )

    def _build_map_overlay(self) -> None:
        self._overlay_cache["map"] = MapOverlay(
            self.loader.get_texture("desk_ready/map_final.png"),
            self.repo.get_village_map(),
            self.state,
            self.screen_w,
            self.screen_h,
            loader=self.loader,
        )

    def _build_notebook_overlay(self) -> None:
        self._overlay_cache["notebook"] = NotebookOverlay(
            self.state, self.desk_ctrl, self.screen_w, self.screen_h, loader=self.loader
        )

    def _build_phone_overlay(self) -> None:
        self._overlay_cache["phone"] = DayPhoneOverlay(
            self.state, self.inter_ctrl, self.screen_w, self.screen_h, loader=self.loader
        )

    def _build_note_overlay(self) -> None:
        self._overlay_cache["note"] = NoteOverlay(
            self.state, self.screen_w, self.screen_h, self.loader, audio=self.audio
        )

    def warm_step(self) -> bool:
        if not self._built:
            if self.scene is not None and not self.scene.is_ready:
                self.scene.warm_step()
                return False
            if self._build_steps:
                self._build_steps.pop(0)()
                if not self._build_steps:
                    self._built = True
            if not self._built:
                return False
        return warm_objects(self, budget_ms=8.0)

    def _ensure_built(self) -> None:
        while not self._built:
            self.warm_step()
        if self.scene is not None:
            self.scene.set_revolver_drawn(self.state.revolver_drawn)

    def prepare_day(self) -> None:
        self._ensure_built()
        self.scene.hide_visitor()
        self.scene.sync_bullets(self.state.bullets)
        self.scene.sync_note_prop(self.state.active_note is not None)
        self._pending_choices = None
        self.hud.set_dialogue_choices([])
        self.hud.set_active_incident(None)
        self.dialogue_box.reset()
        self.drawer.rebuild_clues()
        self.looking_at_desk = False
        self.hud.sync_dock_camera(False)
        self.cam_y = 0.0
        self.target_cam_y = 0.0
        self.current_mood = "neutral"
        self.active_overlay = None
        self._next_cue_timer = None
        self._spawn_delay = None

    def on_show_view(self) -> None:
        self._ensure_built()
        self.audio.play_music("day_ambient", volume=0.35)
        self._subscribe_events()
        self.scene.set_revolver_drawn(self.state.revolver_drawn)
        self.scene.sync_bullets(self.state.bullets)
        self.scene.sync_note_prop(self.state.active_note is not None)
        self.hud.sync_topics(self.inter_ctrl.get_contextual_topics())
        self.hud.sync_dock_camera(self.looking_at_desk)
        if self.state.current_dialogue is not None and self.inter_ctrl.current_visitor is not None:
            self._restore_dialogue()
        if self.state.last_night_findings:
            self.hud.show_toast(
                f"Оперативники доставили новых улик: {len(self.state.last_night_findings)}."
            )

    def on_hide_view(self) -> None:
        self._unsubscribe_events()
        self._next_cue_timer = None
        self._spawn_delay = None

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

    def _show_dialogue(self, speaker: str, text: str, mood: str, choices: list) -> None:
        self._pending_choices = list(choices or [])
        self.dialogue_box.set_dialogue(speaker, text, mood=mood)
        self.hud.set_dialogue_choices([])

    def _restore_dialogue(self) -> None:
        turn = self.state.current_dialogue
        visitor = self.inter_ctrl.current_visitor
        if turn is None or visitor is None:
            return
        self.current_mood = turn.emotion
        self.scene.show_visitor(visitor.char_id, turn.emotion)
        self.dialogue_box.set_dialogue(
            turn.speaker_name or visitor.name, turn.text, mood=turn.emotion
        )
        self.dialogue_box.reveal_all()
        self._pending_choices = None
        self.hud.set_dialogue_choices(turn.choices)
        self.hud.set_active_incident(self.inter_ctrl.get_current_incident())
        self.hud.sync_topics(self.inter_ctrl.get_contextual_topics())

    def _sync_pending_choices(self) -> None:
        if self._pending_choices is not None and self.dialogue_box.is_complete():
            choices = self._pending_choices
            self._pending_choices = None
            self.hud.set_dialogue_choices(choices)

    def _on_visitor_called(self, ev) -> None:
        self.inter_ctrl.remember_dialogue_payload(ev.payload)
        emo = ev.payload.get("emotion", "neutral")
        self.current_mood = emo
        self.audio.play_sfx("window_knock", volume=0.45)
        self.scene.show_visitor(ev.payload["char_id"], emo)
        self._show_dialogue(ev.payload["name"], ev.payload["text"], emo, [])
        self.hud.set_active_incident(ev.payload.get("incident"))
        self.hud.sync_topics(self.inter_ctrl.get_contextual_topics())
        self._set_camera_to_desk(False)

    def _on_show_dialogue(self, ev) -> None:
        self.inter_ctrl.remember_dialogue_payload(ev.payload)
        v = self.inter_ctrl.current_visitor
        emo = ev.payload.get("emotion", "neutral")
        self.current_mood = emo
        if v:
            self.scene.set_emotion(v.char_id, emo)
        speaker = ev.payload.get("speaker") or (v.name if v else "Дежурная часть")
        self._show_dialogue(
            speaker,
            ev.payload["text"],
            emo,
            ev.payload.get("choices") or [],
        )
        self.hud.sync_topics(self.inter_ctrl.get_contextual_topics())
        self.drawer.rebuild_clues()

    def _on_visitor_dismissed(self, ev) -> None:
        self.inter_ctrl.clear_dialogue()
        self._pending_choices = None
        self.scene.hide_visitor()
        self.dialogue_box.reset()
        self.hud.set_active_incident(None)
        self.hud.set_dialogue_choices([])
        self.hud.sync_topics(self.inter_ctrl.get_contextual_topics())
        self.current_mood = "neutral"
        if ev.payload.get("reason") == "kpz":
            self.audio.play_sfx("stamp", volume=0.55)
            self.ink_stamp.trigger("ПОД АРЕСТ В КПЗ", is_positive=False)

    def _on_incident_resolved(self, ev) -> None:
        self.hud.set_active_incident(None)
        self.audio.play_sfx("stamp" if ev.payload.get("accepted") else "paper", volume=0.5)

    def _on_system_msg(self, ev) -> None:
        self.hud.show_toast(ev.payload.get("text", ""))

    def _on_revolver_fired(self, _ev) -> None:
        self.inter_ctrl.clear_dialogue()
        self._pending_choices = None
        self.audio.play_sfx("gunshot", volume=0.75)
        self.revolver_fx.trigger_shot()
        self.scene.sync_bullets(self.state.bullets)
        self.scene.hide_visitor()
        self.hud.set_dialogue_choices([])
        self.hud.sync_topics(self.inter_ctrl.get_contextual_topics())
        self.ink_stamp.trigger("ОГНЕВОЙ КОНТАКТ", is_positive=False)
        self.dialogue_box.set_system_msg("Выстрел. Посетитель упал за окошком.")

    def _on_toggle_revolver(self, ev) -> None:
        drawn = ev.payload.get("drawn", False)
        self.hud.shoot_btn.visible = drawn
        if self.scene is not None:
            self.scene.set_revolver_drawn(drawn)
        if not drawn:
            self.hud.clear_toast()
            self.hud.set_hovered_desk_label("")
            return
        self.audio.play_sfx("cock", volume=0.55)
        self._set_camera_to_desk(False)
        self.hud.show_toast("Табельный наган в руке.")

    def _on_contradiction(self, _ev) -> None:
        self.drawer.rebuild_clues()
        self.audio.play_sfx("stamp", volume=0.55)
        self.ink_stamp.trigger("ПРОТИВОРЕЧИЕ В ДЕЛЕ", is_positive=True)
        self.hud.show_toast("Противоречие зафиксировано. Новая запись в ящике улик.")

    def _on_open_overlay(self, ev) -> None:
        ov = ev.payload.get("overlay")
        if ov == "map":
            self.audio.play_sfx("paper", volume=0.45)
            if "map" not in self._overlay_cache:
                self._build_map_overlay()
            self.active_overlay = self._overlay_cache["map"]
        elif ov == "notebook":
            self.audio.play_sfx("paper", volume=0.45)
            if "notebook" not in self._overlay_cache:
                self._build_notebook_overlay()
            notebook = self._overlay_cache["notebook"]
            notebook.mark_dirty()
            self.active_overlay = notebook
        elif ov == "phone":
            self.audio.play_sfx("phone_dial", volume=0.5)
            if "phone" not in self._overlay_cache:
                self._build_phone_overlay()
            phone = self._overlay_cache["phone"]
            phone.rebuild()
            self.active_overlay = phone
        elif ov == "note":
            self.audio.play_sfx("paper", volume=0.45)
            if "note" not in self._overlay_cache:
                self._build_note_overlay()
            note_ov = self._overlay_cache["note"]
            note_ov.reset_animation()
            self.active_overlay = note_ov

    def _toggle_drawer(self) -> None:
        self.drawer.toggle()
        if self.drawer.is_open:
            self.drawer.rebuild_clues()
            self.state.unseen_clues_count = 0
        self.audio.play_sfx("drawer", volume=0.5)

    def _toggle_overlay(self, overlay: str) -> None:
        if self.active_overlay is self._overlay_cache.get(overlay):
            self.active_overlay = None
            self.hud.tooltip.clear()
            return
        if self.hud.clue_picker_open:
            self.hud.clue_picker_open = False
        self.desk_ctrl.on_desk_prop_clicked(overlay)

    def _handle_overlay_hotkey(self, key: int) -> bool:
        key_map = getattr(arcade.key, "M", None)
        key_notebook = getattr(arcade.key, "Z", None)
        if key_map is not None and key == key_map:
            self._toggle_overlay("map")
            return True
        if key_notebook is not None and key == key_notebook:
            self._toggle_overlay("notebook")
            return True
        return False

    def _handle_revolver_mouse_press(self, button: int) -> bool:
        right_button = getattr(arcade, "MOUSE_BUTTON_RIGHT", None)
        if right_button is None or button != right_button:
            return False
        if not self.active_overlay and not self.hud.clue_picker_open:
            self.desk_ctrl.on_desk_prop_clicked("revolver")
        return True

    def _handle_legacy_overlay_hotkey(self, key: int) -> None:
        key_notebook = getattr(arcade.key, "N", None)
        key_phone = getattr(arcade.key, "T", None)
        key_drawer = getattr(arcade.key, "E", None)
        if key_notebook is not None and key == key_notebook:
            self.desk_ctrl.on_desk_prop_clicked("notebook")
        elif key_phone is not None and key == key_phone:
            self.desk_ctrl.on_desk_prop_clicked("phone")
        elif key_drawer is not None and key == key_drawer:
            self._toggle_drawer()

    def _set_camera_to_desk(self, to_desk: bool) -> None:
        self.looking_at_desk = to_desk
        self.target_cam_y = self.scene.desk_offset_y if to_desk else 0.0
        self.hud.sync_dock_camera(to_desk)
        self.hud.tooltip.clear()
        if to_desk:
            self._desk_arrival_pending = True
        else:
            self._desk_arrival_pending = False
            self.scene.hovered_prop = None
            self.scene.hovered_sprite = None
            if hasattr(self.hud, "set_hovered_desk_label"):
                self.hud.set_hovered_desk_label("")

    def _queue_overlay_gpu_warm(self) -> None:
        for ov in self._overlay_cache.values():
            if ov is None:
                continue
            for tex in collect_cached_gpu_textures(ov):
                self.loader.queue_gpu_warm(tex)

    def on_update(self, dt: float) -> None:
        if not self._built:
            return
        self._poll_acc += dt
        if self._poll_acc >= 0.2:
            self._poll_acc = 0.0
            self.loader.poll_ready()
            self._queue_overlay_gpu_warm()
        self.loader.drain_deferred(max_items=2)
        self.audio.poll()
        if self._next_cue_timer is not None:
            self._next_cue_timer -= dt
            if self._next_cue_timer <= 0.0:
                self._next_cue_timer = None
                cue_dur = self.audio.play_next_visitor_cue()
                self._spawn_delay = cue_dur + 0.5
        if self._spawn_delay is not None:
            self._spawn_delay -= dt
            if self._spawn_delay <= 0.0:
                self._spawn_delay = None
                next_id = next(
                    (
                        char_id
                        for char_id in self.state.call_queue
                        if (ch := self.state.characters.get(char_id)) is not None
                        and ch.alive
                        and not ch.exiled
                        and not ch.in_kpz
                    ),
                    "",
                )
                if next_id:
                    try:
                        self.loader.warm_character_emotions(next_id)
                    except Exception as exc:
                        logger.warning("warm emotions: %s", exc)
                self.inter_ctrl.call_next_in_queue()
                visitor = self.inter_ctrl.current_visitor
                if visitor is not None and visitor.char_id != next_id:
                    try:
                        self.loader.warm_character_emotions(visitor.char_id)
                    except Exception as exc:
                        logger.warning("warm emotions: %s", exc)
        anim_dt = min(dt, 1 / 30.0)
        self.scene.update(anim_dt)
        if self.active_overlay is not None and hasattr(self.active_overlay, "update"):
            self.active_overlay.update(anim_dt)
        self.dialogue_box.update(anim_dt)
        self._sync_pending_choices()
        self.revolver_fx.update(anim_dt)
        self.drawer.update(anim_dt)
        self.ink_stamp.update(anim_dt)

        if abs(self.target_cam_y - self.cam_y) > 0.5:
            self.cam_y += (self.target_cam_y - self.cam_y) * min(1.0, anim_dt * 8.5)
        else:
            self.cam_y = self.target_cam_y
        if self._desk_arrival_pending and self.cam_y == self.target_cam_y:
            self._desk_arrival_pending = False
            self.scene.sync_bullets(self.state.bullets)
            self.drawer.rebuild_clues()
        sx = random.uniform(-8, 8) if self.revolver_fx.shake_timer > 0 else 0.0
        sy = random.uniform(-8, 8) if self.revolver_fx.shake_timer > 0 else 0.0
        self.world_camera.position = (
            round(self.screen_w / 2 + sx),
            round(self.screen_h / 2 + self.cam_y + sy),
        )
        self.hud.update(dt, self.inter_ctrl.current_visitor, mood=self.current_mood)

    def on_mouse_scroll(self, x: float, y: float, scroll_x: float, scroll_y: float) -> None:
        if not self._built:
            return
        if self.active_overlay is not None and hasattr(self.active_overlay, "on_mouse_scroll"):
            self.active_overlay.on_mouse_scroll(x, y, scroll_x, scroll_y)
            return
        if self.hud.clue_picker_open and hasattr(self.hud.picker, "on_mouse_scroll"):
            self.hud.picker.on_mouse_scroll(x, y, scroll_x, scroll_y)
            return
        if (self.looking_at_desk or self.drawer.is_open) and hasattr(self.drawer, "on_mouse_scroll"):
            self.drawer.on_mouse_scroll(x, y, scroll_x, scroll_y)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if not self._built:
            return
        if self.active_overlay:
            self.hud.tooltip.clear()
            self.active_overlay.on_mouse_motion(x, y)
            return
        self.drawer.on_mouse_motion(x, y)
        if self.looking_at_desk:
            self.scene.update_hover(x, y + self.cam_y)
            if hasattr(self.hud, "set_hovered_desk_label"):
                prop_key = str(getattr(self.scene, "hovered_prop", "") or "")
                label = _DESK_PROP_LABELS.get(prop_key, "")
                if self.state.revolver_drawn and prop_key in {"revolver", "gun"}:
                    label = "Положить табельный наган"
                self.hud.set_hovered_desk_label(label)
        elif hasattr(self.hud, "set_hovered_desk_label"):
            self.hud.set_hovered_desk_label("")
        self.hud.on_mouse_motion(x, y, self.looking_at_desk)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if not self._built or self._handle_revolver_mouse_press(button):
            return
        if self.active_overlay:
            self._handle_overlay_press(x, y, button)
            return

        if self.hud.clue_picker_open:
            self._handle_clue_picker_press(x, y)
            return

        if self._handle_hud_buttons_press(x, y):
            return

        if self.drawer.on_mouse_press(x, y):
            if self.drawer.is_open:
                self.state.unseen_clues_count = 0
            self.audio.play_sfx("drawer", volume=0.55)
            return

        if not self.looking_at_desk and (
            self.dialogue_box.x <= x <= self.dialogue_box.x + self.dialogue_box.w
            and self.dialogue_box.y <= y <= self.dialogue_box.y + self.dialogue_box.h
        ):
            if self.dialogue_box.skip_animation():
                return

        if self.hud.shoot_btn.contains(x, y):
            self.inter_ctrl.shoot_visitor()
            self.hud.shoot_btn.visible = self.state.revolver_drawn
        elif self.looking_at_desk:
            if self.drawer.on_mouse_press(x, y):
                if self.drawer.is_open:
                    self.state.unseen_clues_count = 0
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

    def on_mouse_release(self, x: float, y: float, button: int, modifiers: int) -> None:
        if not self._built:
            return
        if self.active_overlay is not None and hasattr(self.active_overlay, "on_mouse_release"):
            self.active_overlay.on_mouse_release(x, y, button)

    def _handle_overlay_press(self, x: float, y: float, button: int = 1) -> None:
        press_fn = self.active_overlay.on_mouse_press
        try:
            parameters = list(inspect.signature(press_fn).parameters.values())
            accepts_button = any(
                parameter.kind == inspect.Parameter.VAR_POSITIONAL
                for parameter in parameters
            ) or sum(
                parameter.kind
                in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)
                for parameter in parameters
            ) >= 3
        except (TypeError, ValueError):
            accepts_button = True
        res = press_fn(x, y, button) if accepts_button else press_fn(x, y)
        if res in (True, "close", "close_and_raise"):
            self.active_overlay = None
            self.hud.tooltip.clear()

    def _handle_clue_picker_press(self, x: float, y: float) -> None:
        for b in self.hud.clue_picker_btns:
            if not b.contains(x, y):
                continue
            if b.action_id == "page_prev":
                if self.hud.clue_picker_mode == "confront":
                    self.hud.open_confront_picker(self.hud.clue_picker_page - 1)
                elif self.hud.clue_picker_mode == "lead":
                    self.hud.open_lead_picker(self.hud.clue_picker_page - 1)
                else:
                    self.hud.open_clue_picker(
                        self.hud.clue_picker_mode, self.hud.clue_picker_page - 1
                    )
                return
            if b.action_id == "page_next":
                if self.hud.clue_picker_mode == "confront":
                    self.hud.open_confront_picker(self.hud.clue_picker_page + 1)
                elif self.hud.clue_picker_mode == "lead":
                    self.hud.open_lead_picker(self.hud.clue_picker_page + 1)
                else:
                    self.hud.open_clue_picker(
                        self.hud.clue_picker_mode, self.hud.clue_picker_page + 1
                    )
                return
            self.hud.clue_picker_open = False
            if b.action_id != "cancel":
                mode, item_id = b.action_id.split(":", 1)
                if mode == "confront":
                    if self.inter_ctrl.confront_with_fact(item_id):
                        self.audio.play_sfx("stamp", volume=0.5)
                elif mode == "lead":
                    self.inter_ctrl.present_lead(item_id)
                    self.audio.play_sfx("paper", volume=0.45)
                elif mode == "blackmail":
                    self.inter_ctrl.apply_tactic("blackmail", extra=item_id)
                elif mode == "show":
                    self.inter_ctrl.show_clue(item_id)
                elif mode == "verify":
                    self.inter_ctrl.verify_clue(item_id)
                elif mode == "give":
                    self.inter_ctrl.give_clue(item_id)
                else:
                    self.inter_ctrl.show_or_give_clue(item_id)
                self.drawer.rebuild_clues(force=True)
            return

    def _handle_dock_action(self, dock_id: str) -> None:
        if dock_id == "phone":
            self.desk_ctrl.on_desk_prop_clicked("phone")
        elif dock_id == "notebook":
            self.desk_ctrl.on_desk_prop_clicked("notebook")
        elif dock_id == "map":
            self.desk_ctrl.on_desk_prop_clicked("map")
        elif dock_id == "drawer":
            self._toggle_drawer()
        elif dock_id == "desk":
            self._set_camera_to_desk(not self.looking_at_desk)

    def _handle_hud_buttons_press(self, x: float, y: float) -> bool:
        if self.hud.toggle_cam_btn.visible and self.hud.toggle_cam_btn.contains(x, y):
            self._set_camera_to_desk(not self.looking_at_desk)
            return True

        if self.hud.end_day_btn.contains(x, y):
            self.audio.play_sfx("paper", volume=0.45)
            self.flow_ctrl.proceed_to_evening()
            return True

        # Пустое окошко: явная кнопка действия вместо исчезающего тоста
        if (
            not self.looking_at_desk
            and self.inter_ctrl.current_visitor is None
            and not self.hud.active_incident
            and self.hud.empty_cta_btn.contains(x, y)
        ):
            act = self.hud.empty_cta_action
            if act == "open_phone":
                self.desk_ctrl.on_desk_prop_clicked("phone")
            elif act == "next_visitor":
                self._dispatch_tactic("next_visitor")
            elif act == "end_day":
                self.audio.play_sfx("paper", volume=0.45)
                self.flow_ctrl.proceed_to_evening()
            return True

        if (
            not self.looking_at_desk
            and self.hud.active_tab == "ask"
            and self.hud.choice_buttons
        ):
            for b in self.hud.choice_buttons:
                if b.contains(x, y):
                    _, choice_id = b.action_id.split(":", 1)
                    self._pending_choices = None
                    self.audio.play_sfx("paper", volume=0.35)
                    self.inter_ctrl.choose_dialogue_branch(choice_id)
                    return True

        if not self.looking_at_desk and self.hud.active_incident:
            if self.hud.inc_accept_btn.contains(x, y):
                self.inter_ctrl.resolve_current_incident(True)
                return True
            if self.hud.inc_reject_btn.contains(x, y):
                self.inter_ctrl.resolve_current_incident(False)
                return True

        if self.hud.handle_mouse_press(x, y, self.looking_at_desk):
            self.audio.play_sfx("paper", volume=0.25)
            return True

        return False

    def _dispatch_tactic(self, act: str) -> None:
        if act == "next_visitor":
            if self._next_cue_timer is not None or self._spawn_delay is not None:
                return
            self.scene.hide_visitor()
            self.dialogue_box.reset()
            self._pending_choices = None
            self.hud.set_dialogue_choices([])
            self._next_cue_timer = 0.25
        elif not self.inter_ctrl.current_visitor:
            self.hud.show_toast("Опуститесь к столу и поднимите трубку телефона, чтобы вызвать свидетелей.")
        elif act.startswith("topic:"):
            topic_id = act.split(":", 1)[1]
            self.inter_ctrl.start_topic(topic_id)
        elif act == "ask_h1":
            self._pending_choices = None
            self.hud.set_dialogue_choices([])
            self.inter_ctrl.ask_night_whereabouts(1)
        elif act == "ask_h2":
            self._pending_choices = None
            self.hud.set_dialogue_choices([])
            self.inter_ctrl.ask_night_whereabouts(2)
        elif act == "ask_sightings":
            self._pending_choices = None
            self.hud.set_dialogue_choices([])
            self.inter_ctrl.ask_about_sightings()
        elif act == "confront":
            self.hud.open_confront_picker(page=0)
        elif act == "show_clue":
            self.hud.open_clue_picker(mode="show", page=0)
        elif act == "verify_clue":
            self.hud.open_clue_picker(mode="verify", page=0)
        elif act == "give_clue":
            self.hud.open_clue_picker(mode="give", page=0)
        elif act == "show_lead":
            self.hud.open_lead_picker(page=0)
        elif act == "blackmail":
            self.hud.open_clue_picker(mode="blackmail", page=0)
        elif act == "gift":
            self._pending_choices = None
            self.hud.set_dialogue_choices([])
            self.inter_ctrl.apply_tactic("gift", extra=next(iter(self.state.gifts), None))
        elif act == "kpz":
            self.inter_ctrl.send_visitor_to_kpz()
        else:
            self._pending_choices = None
            self.hud.set_dialogue_choices([])
            self.inter_ctrl.apply_tactic(act)

    def on_key_press(self, key: int, modifiers: int) -> None:
        if not self._built:
            return
        if key == arcade.key.ESCAPE:
            if self.active_overlay:
                self.active_overlay = None
            elif self.hud.clue_picker_open:
                self.hud.clue_picker_open = False
            elif self.drawer.is_open and not self.looking_at_desk:
                self.drawer.toggle()
        elif self._handle_overlay_hotkey(key):
            return
        elif key == arcade.key.KEY_1 and not self.looking_at_desk and not self.active_overlay:
            self.hud.set_active_tab("ask")
        elif key == arcade.key.KEY_2 and not self.looking_at_desk and not self.active_overlay:
            self.hud.set_active_tab("evidence")
        elif key == arcade.key.KEY_3 and not self.looking_at_desk and not self.active_overlay:
            self.hud.set_active_tab("pressure")
        elif (
            key in (arcade.key.SPACE, arcade.key.ENTER)
            and not self.looking_at_desk
            and not self.active_overlay
        ):
            self.dialogue_box.skip_animation()
        elif key in (arcade.key.DOWN, arcade.key.S) and not self.active_overlay:
            self._set_camera_to_desk(True)
        elif key in (arcade.key.UP, arcade.key.W) and not self.active_overlay:
            self._set_camera_to_desk(False)
        elif not self.active_overlay and not self.hud.clue_picker_open:
            self._handle_legacy_overlay_hotkey(key)

    def on_draw(self) -> None:
        if not self._built:
            self.clear()
            return
        self.clear()
        self.world_camera.use()
        self.scene.draw()
        self.ui_camera.use()
        if not self.looking_at_desk:
            self.dialogue_box.draw()
            self.hud.draw_visitor_header_strip()
        self.drawer.draw()
        self.hud.draw(self.looking_at_desk, draw_modals=False)
        if not self.looking_at_desk:
            self.revolver_fx.draw(active=self.state.revolver_drawn)
        self.hud.draw_modals()
        self.ink_stamp.draw()
        if self.active_overlay:
            self.active_overlay.draw()
