"""Утренний Совет Деревни в зале суда: шкала голосов 2/3, карточка жителя и опрос."""

from __future__ import annotations

import arcade

from controllers.game_flow_ctrl import GameFlowController
from core.audio_manager import AudioManager
from core.entities import Clue, GameState
from core.event_bus import EventBus
from core.logging_config import get_logger
from core.rules import check_council_standing, get_council_balance, get_trust_tier_label
from data.repositories import SceneRepository
from ui.crisp_text import warm_objects
from ui.presenters.dossier_vm import (
    format_clue_expert_badge,
    format_clue_expertise,
    format_clue_verdict,
)
from ui.texture_loader import TextureLoader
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
    """Утренний Совет: полоса голосов 2/3, трибуна, карточка жителя и ясные кнопки."""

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
        self.warm_state = "building" if defer_widgets else "ready"
        self._build_steps: list = list(iter_court_build_steps(self)) if defer_widgets else []
        self._steps_done: set[int] = set()
        if not defer_widgets:
            build_court_widgets(self)

    def run_build_step(self, idx: int) -> bool:
        if self.warm_state != "building" or idx in self._steps_done:
            return self.warm_state == "ready"
        try:
            self._build_steps[idx]()
        except Exception as exc:
            logger.warning("court build step %s: %s", idx, exc)
        self._steps_done.add(idx)
        if len(self._steps_done) == len(self._build_steps):
            self.warm_state = "ready"
            return True
        return False

    def warm_step(self) -> bool:
        if self.warm_state != "building":
            return True
        pending = [i for i in range(len(self._build_steps)) if i not in self._steps_done]
        if not pending:
            self.warm_state = "ready"
            return True
        return self.run_build_step(pending[0])

    def finish_warm(self) -> None:
        while not self.warm_step():
            pass

    def _ensure_built(self) -> None:
        self.finish_warm()
        if getattr(self, "header_text", None) is None:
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
        self._build_court_residents()
        self.selected_char_id = None
        self._texts_warm = False
        if getattr(self, "feedback_text", None) is not None:
            self.feedback_text.text = self.state.council_feedback or ""
            self.feedback_text.color = PALETTE["amber_dial"]
        self._refresh_header()

    def on_hide_view(self) -> None:
        for ev_name, fn in self._bindings:
            self.bus.unsubscribe(ev_name, fn)
        self._bindings.clear()

    def _refresh_header(self) -> None:
        standing = check_council_standing(self.state)
        bal = get_council_balance(self.state)
        total = max(1, int(standing["total"] or 1))
        self._vote_support_frac = max(0.0, min(1.0, int(standing["support"]) / total))

        if bal["dominant"] == "moonshiners":
            dom_tag = (
                "Самогонщики настроены враждебно"
                if bal["dominant_hostile"]
                else "Перевес у самогонщиков"
            )
        elif bal["dominant"] == "intelligentsia":
            dom_tag = (
                "Интеллигенция настроена враждебно"
                if bal["dominant_hostile"]
                else "Перевес у интеллигенции"
            )
        else:
            dom_tag = "Расклад сил ровный"

        act_num = int(getattr(self.state, "act", 1) or 1)
        if self.state.village_anger >= 70:
            mood_lbl = "угроза бунта"
        elif self.state.village_anger >= 35:
            mood_lbl = "напряжённое"
        else:
            mood_lbl = "спокойное"

        self.header_text.text = (
            f"Утренний Совет · Акт {act_num} из 3 · Смена {self.state.day}  ·  Настроение: {mood_lbl}"
        )
        self.standing_text.text = (
            f"Поддерживают вас: {standing['support']} из {standing['total']} "
            f"(для изгнания нужно {standing['needed']})  ·  "
            f"Самогонщики: {bal['moonshiners_inf']}% · Интеллигенция: {bal['intelligentsia_inf']}%  ·  {dom_tag}"
        )

        if self.state.last_night_findings:
            self.log_text.text = "Находки ночи: " + " · ".join(self.state.last_night_findings[:2])
        elif getattr(self.state, "last_note_reply", "") and (
            self.state.day - getattr(self.state, "last_note_reply_day", -99) <= 1
        ):
            self.log_text.text = self.state.last_note_reply
        else:
            self.log_text.text = "Сводка ночи: " + (
                " · ".join(self.state.night_log[:2]) if self.state.night_log else "первое утро смены."
            )

        has_sel = bool(self.selected_char_id)
        exile_used = bool(getattr(self.state, "council_exile_used", False))
        can_exile = bool(standing["can_exile"]) and not exile_used
        self.exile_btn.visible = True
        self.exile_btn.set_enabled(has_sel and can_exile)
        if exile_used:
            self.exile_btn.set_label("Изгнание уже использовано")
        elif standing["can_exile"]:
            self.exile_btn.set_label("Изгнать жителя (две трети за)")
        else:
            self.exile_btn.set_label(f"Изгнать (нужно голосов: {standing['needed']})")
        self.present_clue_btn.set_enabled(has_sel)

    def _on_council_verdict(self, ev) -> None:
        self.feedback_text.text = ev.payload.get("message", self.state.council_feedback) or ""
        is_rej = ev.name == "COUNCIL_CLUE_REJECTED"
        self.feedback_text.color = PALETTE["red_on_dark"] if is_rej else PALETTE["amber_dial"]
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
        self.char_sprites = arcade.SpriteList()
        self.resident_slots = []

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

        ordered_slots = sorted(
            layout.items(),
            key=lambda kv: kv[1].get("z_index", 2) if isinstance(kv[1], dict) else 2,
        )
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
            self.loader.request_contour_highlight_texture(
                sp.texture,
                f"court:{ch.char_id}:{id(sp.texture)}",
                color=(232, 178, 84, 240),
                width=4,
            )
            used_ids.add(ch.char_id)

    def _rebuild_clue_picker_btns(self) -> None:
        self.clue_picker_btns.clear()
        cr = self.picker_frame.content_rect
        items = self._clue_picker_items
        visible_n = 6
        max_off = max(0, len(items) - visible_n)
        self._clue_picker_offset = max(0, min(self._clue_picker_offset, max_off))
        chunk = items[self._clue_picker_offset : self._clue_picker_offset + visible_n]
        row_h = 44
        gap = 8
        for i, cl in enumerate(chunk):
            ver = format_clue_verdict(cl, include_expert=False)
            expertise = format_clue_expertise(cl)
            expert_badge = format_clue_expert_badge(cl)
            lbl = f"{cl.title} · {ver}"
            if expert_badge:
                lbl += f" · {expert_badge}"
            y = cr.top - row_h - i * (row_h + gap)
            self.clue_picker_btns.append(
                UIButton(
                    cr.x,
                    y,
                    cr.w,
                    row_h,
                    lbl,
                    f"present:{cl.clue_id}",
                    bg_color=PALETTE["paper_soft"],
                    hover_color=PALETTE["paper_aged"],
                    text_color=PALETTE["ink"],
                    font_size=12,
                    font_name=FONT_BOOK,
                    tooltip_text=cl.description + (f"\n\n{expertise}" if expertise else ""),
                )
            )

    def _open_clue_choice(self, matching: list[Clue]) -> None:
        self._clue_picker_items = list(matching)
        self._clue_picker_offset = 0
        self.clue_picker_open = True
        self.tooltip.clear()
        self._rebuild_clue_picker_btns()

    def on_mouse_scroll(self, x: float, y: float, _scroll_x: float, scroll_y: float) -> None:
        if not self.clue_picker_open:
            return
        step = -1 if scroll_y > 0 else (1 if scroll_y < 0 else 0)
        if step != 0:
            self._clue_picker_offset += step
            self._rebuild_clue_picker_btns()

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
            self.picker_frame.on_mouse_motion(x, y)
            for b in self.clue_picker_btns:
                b.on_mouse_motion(x, y)
            self.tooltip.update_from_items(self.clue_picker_btns, x, y)
            return
        self.exile_btn.on_mouse_motion(x, y)
        self.present_clue_btn.on_mouse_motion(x, y)
        self.to_duty_btn.on_mouse_motion(x, y)
        self.tooltip.update_from_items([self.exile_btn, self.present_clue_btn, self.to_duty_btn], x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.clue_picker_open:
            if self.picker_frame.close_btn.contains(x, y) or self.picker_frame.is_outside(x, y):
                self.clue_picker_open = False
                self.tooltip.clear()
                return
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
                self.feedback_text.text = "На этого жителя нет найденной прямой улики культа."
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
                tags: list[str] = []
                if cid in self.state.proven_cult_ids:
                    tags.append("уличён")
                if ch.player_tag == "suspect":
                    tags.append("под подозрением")
                elif ch.player_tag == "cleared":
                    tags.append("алиби")
                elif ch.player_tag == "cult":
                    tags.append("помечен сектантом")
                tier = get_trust_tier_label(ch.player_relation)
                tag_s = f" · {', '.join(tags)}" if tags else ""
                self.sel_text.text = f"{ch.name} ({ch.profession}) · {tier}{tag_s}"
                self._refresh_header()
                return

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key == arcade.key.ESCAPE and self.clue_picker_open:
            self.clue_picker_open = False
            self.tooltip.clear()

    def _draw_vote_bar(self) -> None:
        vb = self.vote_bar_rect
        arcade.draw_lrbt_rectangle_filled(vb.x, vb.right, vb.y, vb.top, (42, 36, 30))
        arcade.draw_lrbt_rectangle_outline(vb.x, vb.right, vb.y, vb.top, PALETTE["slate_border"], 1)
        if self._vote_support_frac > 0:
            arcade.draw_lrbt_rectangle_filled(
                vb.x + 1,
                vb.x + 1 + round((vb.w - 2) * self._vote_support_frac),
                vb.y + 1,
                vb.top - 1,
                PALETTE["ok_on_dark"] if self._vote_support_frac >= 0.66 else PALETTE["amber_dial"],
            )
        # Отметка порога 2/3 голосов
        mx = vb.x + round(vb.w * 0.666)
        arcade.draw_line(mx, vb.y - 3, mx, vb.top + 3, PALETTE["gold"], 2)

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

        tb = self.top_bar_rect
        draw_ledger_panel(tb.x, tb.y, tb.w, tb.h, title_bar=False)
        arcade.draw_line(tb.x, tb.y, tb.right, tb.y, PALETTE["gold"], 1)
        self.header_text.draw()
        self._draw_vote_bar()
        self.standing_text.draw()

        draw_soviet_calendar(self.calendar_pos[0], self.calendar_pos[1], self.state.day)

        if self.feedback_text.text:
            fbx, fby = self.feedback_pos
            fw = min(980, self.screen_w - 80)
            arcade.draw_lrbt_rectangle_filled(
                fbx - fw // 2, fbx + fw // 2, fby - 18, fby + 18, (*PALETTE["panel_dark"], 238)
            )
            arcade.draw_lrbt_rectangle_outline(
                fbx - fw // 2, fbx + fw // 2, fby - 18, fby + 18, PALETTE["red_dim"], 1
            )
            self.feedback_text.draw()

        cx, cy, cw, ch = self.console_rect
        arcade.draw_lrbt_rectangle_filled(cx, cx + cw, cy, cy + ch, (*PALETTE["baize"], 238))
        arcade.draw_line(cx, cy + ch, cx + cw, cy + ch, PALETTE["gold"], 2)
        dx, dy, dw, dh = self.dossier_panel
        draw_dossier_panel(dx, dy, dw, dh, title_bar=False, ruled=False)
        self.sel_text.draw()
        self.log_text.draw()

        self.exile_btn.draw()
        self.present_clue_btn.draw()
        self.to_duty_btn.draw()

        if self.clue_picker_open:
            self.picker_frame.draw_shell()
            for b in self.clue_picker_btns:
                b.draw()

        self.ink_stamp.draw()
        self.tooltip.draw()
