"""Интерактивный 3-этапный ночной рейд на капище: подход, прорыв, погреб с Громовым и печь."""

from __future__ import annotations

import math

import arcade

from controllers.game_flow_ctrl import GameFlowController
from core.audio_manager import AudioManager
from core.entities import GameState
from core.night_sim import CULT_LOCATIONS
from core.rules import (
    get_living_residents,
    get_raid_allies,
    get_ritual_stage_info,
    has_secret_passage_lead,
)
from data.config_loader import get_game_config, get_ui_layout_section
from ui.layout import Rect, centered_rect, split_h
from ui.texture_loader import TextureLoader
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    HoverTooltip,
    InkStampEffect,
    UIButton,
    draw_dossier_panel,
    draw_ledger_panel,
    draw_ritual_gauge,
    draw_soviet_calendar,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

_RAID_STEPS = (
    (1, "I · Подход"),
    (2, "II · Прорыв"),
    (3, "III · Печь"),
)


def _measure_h(txt: CrispText) -> float:
    exact = getattr(txt, "measure_rendered_height_exact", None)
    if callable(exact):
        try:
            return float(exact())
        except Exception:
            pass
    return float(txt.measure_rendered_height())


class NightRaidView(arcade.View):
    """Оперативный выезд: спокойный лист приказа с 3-шаговой шкалой этапа и чёткими действиями."""

    def __init__(
        self,
        state: GameState,
        loader: TextureLoader,
        audio: AudioManager,
        flow_ctrl: GameFlowController,
        on_back,
    ):
        super().__init__()
        self.state = state
        self.loader = loader
        self.audio = audio
        self.flow_ctrl = flow_ctrl
        self.on_back = on_back

        scr = get_game_config().get("screen", {})
        self.screen_w = int(scr.get("width", SCREEN_WIDTH))
        self.screen_h = int(scr.get("height", SCREEN_HEIGHT))
        lay = get_ui_layout_section("raid")

        # Адаптивный лист приказа с достаточным воздухом вокруг ночной сцены
        pr_cfg = lay.get("paper_rect")
        if isinstance(pr_cfg, (list, tuple)) and len(pr_cfg) == 4 and self.screen_w == 1280 and self.screen_h == 720:
            sheet = centered_rect(self.screen_w, self.screen_h, min(880, int(pr_cfg[2])), 548, margin_x=40, margin_y=76, offset_y=-6)
        else:
            sheet = centered_rect(self.screen_w, self.screen_h, 880, 548, margin_x=40, margin_y=76, offset_y=-6)
        self.paper_rect = sheet.as_int_tuple()
        px, py, pw, ph = self.paper_rect
        pad_x = 36
        content_w = max(320, pw - pad_x * 2)
        content_x = px + pad_x

        cal_p = lay.get("calendar_pos", [36, self.screen_h - 156])
        self.calendar_pos = (int(cal_p[0]), int(cal_p[1]))
        self._top_bar_h = 46

        self.flow_ctrl.start_interactive_raid()

        self.audio.play_music("night_ambient", volume=0.48)
        self.audio.play_sfx("ritual_drone", volume=0.35)

        self.lamp_tex = loader.get_cached_lamp_vignette_texture(self.screen_w, self.screen_h)
        if self.lamp_tex is None:
            loader.request_lamp_vignette_texture(self.screen_w, self.screen_h)
        self.raid_bg_tex = loader.get_texture("desk_ready/raid_bg.png")
        self.raid_mill_tex = loader.get_texture("desk_ready/raid_mill.png")
        self.paper_tex = loader.get_cached_soviet_paper_texture(
            pw, max(200, ph - 20), tone="paper"
        )
        if self.paper_tex is None:
            loader.request_soviet_paper_texture(pw, max(200, ph - 20), tone="paper")

        self.ink_stamp = InkStampEffect(self.screen_w, self.screen_h)
        self.tooltip = HoverTooltip(self.screen_w, self.screen_h)
        self._elapsed = 0.0
        self._muzzle_flash = 0.0

        site = CULT_LOCATIONS[max(0, min(2, state.cult_site_index))]
        self.site_ray, _, self.site_name = site
        self.cult_alive = [c for c in get_living_residents(state) if c.layer2_faction == "cult"]
        self.allies = get_raid_allies(state)
        self.secret_tunnel = has_secret_passage_lead(state)

        self.top_bar = CrispText(
            f"Ночной выезд  ·  Октябрь 1986  ·  Объект: {self.site_name}",
            28,
            self.screen_h - self._top_bar_h // 2,
            PALETTE["paper"],
            13,
            width=max(400, self.screen_w - 280),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.sheet_title = CrispText(
            "Приказ № 14 · Захват капища",
            px + pw // 2,
            py + ph - 32,
            PALETTE["red_dim"],
            16,
            width=content_w,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )

        # Геометрия 3-шаговой полосы прогресса
        self._step_y = py + ph - 76
        step_area = Rect(content_x + 16, self._step_y - 18, content_w - 32, 36)
        self._step_rects = split_h(step_area, [-1, -1, -1], gap=18)
        self._step_labels: list[CrispText] = []
        for idx, (_num, label) in enumerate(_RAID_STEPS):
            sr = self._step_rects[idx]
            self._step_labels.append(
                CrispText(
                    label,
                    sr.cx,
                    self._step_y - 12,
                    PALETTE["ink_soft"],
                    12,
                    width=max(80, int(sr.w)),
                    anchor_x="center",
                    anchor_y="top",
                    bold=True,
                    font_name=FONT_HEADER,
                )
            )

        self._step_line_y = py + ph - 114
        self.briefing_txt = CrispText(
            "",
            content_x,
            self._step_line_y - 14,
            PALETTE["ink"],
            13,
            width=content_w,
            multiline=True,
            max_lines=3,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.allies_txt = CrispText(
            "",
            content_x,
            self._step_line_y - 64,
            PALETTE["ink_soft"],
            12,
            width=content_w,
            multiline=True,
            max_lines=2,
            anchor_y="top",
            font_name=FONT_MONO,
        )
        self._sep_y = self._step_line_y - 104

        self.stage_title = CrispText(
            "",
            content_x,
            self._sep_y - 14,
            PALETTE["red_dim"],
            14,
            width=content_w,
            anchor_y="top",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.log_txt = CrispText(
            "",
            content_x,
            self._sep_y - 42,
            PALETTE["ink"],
            13,
            width=content_w,
            multiline=True,
            max_lines=5,
            anchor_y="top",
            font_name=FONT_BODY,
        )

        self._stage_btn_rect = (content_x, py + 126, content_w, 42)
        self._stage_btn_gap = 50
        self.stage_buttons: list[UIButton] = []

        back_w = 340
        self.btn_back = UIButton(
            (self.screen_w - back_w) // 2,
            max(20, py - 52),
            back_w,
            38,
            "Отложить выезд и вернуться в кабинет",
            "back",
            bg_color=PALETTE["paper_dark"],
            hover_color=PALETTE["paper"],
            text_color=PALETTE["ink"],
            font_size=12,
            font_name=FONT_BOOK,
        )
        self._rebuild_stage_ui()

    def _rebuild_stage_ui(self) -> None:
        _, stage_name = get_ritual_stage_info(self.state.ritual_progress)
        dir_word = {1: "Западный лес", 2: "Северная просека", 3: "Восточный овраг"}.get(
            self.site_ray, "Лесной сектор"
        )
        tunnel_note = "обнаружен (по тетрадям Веры)" if self.secret_tunnel else "не обнаружен"
        self.briefing_txt.text = (
            f"Направление: {dir_word} — {self.site_name}  ·  Угроза обряда: {self.state.ritual_progress}% ({stage_name})\n"
            f"Охрана: {len(self.cult_alive)}  ·  Патронов: {self.state.bullets}  ·  Тайный лаз: {tunnel_note}"
        )
        if self.allies:
            self.allies_txt.text = "Союзники в отряде: " + ", ".join(self.allies)
        else:
            self.allies_txt.text = (
                "Союзники: вы идёте в одиночку — рассчитывайте на скрытность и точный выстрел."
            )

        brief_h = _measure_h(self.briefing_txt)
        self.allies_txt.y = round(self.briefing_txt.y - brief_h - 10)
        allies_h = _measure_h(self.allies_txt)
        self._sep_y = round(self.allies_txt.y - allies_h - 16)
        self.stage_title.y = self._sep_y - 16
        stage_h = _measure_h(self.stage_title)
        self.log_txt.y = round(self.stage_title.y - stage_h - 10)

        phase = max(1, min(3, int(getattr(self.state, "raid_phase", 1) or 1)))
        for idx, (num, _lbl) in enumerate(_RAID_STEPS):
            txt = self._step_labels[idx]
            if num < phase:
                txt.color = PALETTE["ok_green"]
            elif num == phase:
                txt.color = PALETTE["red_dim"]
            else:
                txt.color = PALETTE["ink_muted"]

        self.stage_buttons.clear()
        has_tractor = any("Степан" in a for a in self.allies)

        if phase <= 1:
            self.stage_title.text = "Этап I · Подход к капищу"
            self.log_txt.text = (
                "Отряд в ста метрах от просеки. Сквозь ельник тянет сладким дымом печи. "
                "Как входим в сектор?"
            )
            specs = [
                ("Тихий обход по низине (скрытность +2)", "stealth", PALETTE["baize"], True, ""),
                (
                    "Ослепить прожектором трактора ДТ-75"
                    if has_tractor
                    else "Идти с карманным фонарём по тропе",
                    "tractor_light",
                    PALETTE["baize"] if has_tractor else PALETTE["paper_aged"],
                    True,
                    "",
                ),
                ("Открытый лобовой натиск отряда", "assault", PALETTE["red_dim"], True, ""),
            ]
            self.btn_back.visible = True
        elif phase == 2:
            self.stage_title.text = "Этап II · Прорыв к устью печи"
            self.log_txt.text = "\n".join(self.state.raid_log[-3:])
            has_ammo = self.state.bullets > 0
            shoot_lbl = (
                f"Открыть огонь из нагана (до 2 патронов, осталось {self.state.bullets})"
                if has_ammo
                else "Открыть огонь из нагана (барабан пуст)"
            )
            shoot_tip = (
                "Подавить охрану выстрелами из нагана."
                if has_ammo
                else "В барабане 0 патронов. Используйте лаз или давление."
            )
            specs = [
                (
                    shoot_lbl,
                    "shoot",
                    PALETTE["red_dim"] if has_ammo else PALETTE["paper_aged"],
                    has_ammo,
                    shoot_tip,
                ),
                (
                    "Обойти засов по тайному лазу 1934 года"
                    if self.secret_tunnel
                    else "Искать боковой лаз наугад (риск завала)",
                    "secret_tunnel",
                    PALETTE["baize"] if self.secret_tunnel else PALETTE["paper_aged"],
                    True,
                    "",
                ),
                (
                    "Назвать имена и потребовать сдачи",
                    "bluff_surrender",
                    PALETTE["paper_aged"],
                    True,
                    "",
                ),
            ]
            self.btn_back.visible = False
        else:
            self.stage_title.text = "Этап III · Погреб и печь Первого Хлеба"
            self.log_txt.text = "\n".join(self.state.raid_log[-3:])
            specs = [
                (
                    "Рвануться в погреб — вытащить лейтенанта Громова",
                    "rescue_gromov",
                    PALETTE["baize"],
                    True,
                    "Спасти лейтенанта из-под печи до поджога закладки.",
                ),
                (
                    f"Залить заслонку и потушить печь ({'один патрон' if self.state.bullets > 0 else 'водой и прикладом'})",
                    "extinguish_oven",
                    PALETTE["red_dim"],
                    True,
                    "Потушить топку Первого Хлеба и ударить по охране у устья печи.",
                ),
            ]
            self.btn_back.visible = False

        bx, by, bw, bh = self._stage_btn_rect
        for i, (lbl, act_id, bg, en, tip) in enumerate(specs):
            is_dark_btn = bg in (PALETTE["baize"], PALETTE["red_dim"])
            fg = PALETTE["paper"] if is_dark_btn else PALETTE["ink"]
            hov = (
                PALETTE["baize_hover"]
                if bg == PALETTE["baize"]
                else (PALETTE["stamp_red"] if bg == PALETTE["red_dim"] else PALETTE["paper_soft"])
            )
            brd = PALETTE["gold"] if is_dark_btn else PALETTE["folder_dark"]
            y = by - i * self._stage_btn_gap
            self.stage_buttons.append(
                UIButton(
                    bx,
                    y,
                    bw,
                    bh,
                    lbl,
                    act_id,
                    bg_color=bg,
                    hover_color=hov,
                    border_color=brd,
                    text_color=fg,
                    font_size=13,
                    font_name=FONT_BOOK,
                    enabled=en,
                    tooltip_text=tip,
                )
            )

    def _run_stage_action(self, act_id: str) -> None:
        if act_id in ("shoot", "extinguish_oven") and self.state.bullets > 0:
            self.audio.play_sfx("gunshot", volume=0.65)
            self._muzzle_flash = 0.22
        elif act_id in ("stealth", "secret_tunnel"):
            self.audio.play_sfx("paper", volume=0.45)
        else:
            self.audio.play_sfx("stamp", volume=0.55)

        res = self.flow_ctrl.advance_raid_stage(act_id)
        if not res.get("done"):
            self.ink_stamp.trigger(f"ЭТАП {self.state.raid_phase - 1} ПРОЙДЕН", is_positive=True)
            self._rebuild_stage_ui()

    def on_update(self, delta_time: float) -> None:
        self._elapsed += delta_time
        if self._muzzle_flash > 0.0:
            self._muzzle_flash = max(0.0, self._muzzle_flash - delta_time)
        self.ink_stamp.update(delta_time)
        if self.loader is not None:
            if self.lamp_tex is None:
                self.lamp_tex = self.loader.get_cached_lamp_vignette_texture(
                    self.screen_w, self.screen_h
                )
            if self.paper_tex is None:
                self.paper_tex = self.loader.get_cached_soviet_paper_texture(
                    self.paper_rect[2], max(200, self.paper_rect[3] - 20), tone="paper"
                )
            self.loader.drain_deferred(max_items=2)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        for b in self.stage_buttons:
            b.on_mouse_motion(x, y)
        if self.btn_back.visible:
            self.btn_back.on_mouse_motion(x, y)
        px, py, pw, _ = self.paper_rect
        self.tooltip.update_from_items(
            [*self.stage_buttons, self.btn_back],
            x,
            y,
            extra_texts=[
                (self.top_bar, (20, self.screen_h - self._top_bar_h, self.screen_w - 20, self.screen_h)),
                (
                    self.briefing_txt,
                    (px + 30, self.allies_txt.y + 4, px + pw - 30, self.briefing_txt.y + 4),
                ),
                (self.allies_txt, (px + 30, self._sep_y, px + pw - 30, self.allies_txt.y + 4)),
                (self.log_txt, (px + 30, py + 172, px + pw - 30, self.log_txt.y + 4)),
            ],
        )

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.btn_back.visible and self.btn_back.contains(x, y):
            self.audio.play_sfx("paper", volume=0.45)
            self.on_back()
            return
        for b in self.stage_buttons:
            if b.contains(x, y) and b.enabled:
                self._run_stage_action(b.action_id)
                return

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key == arcade.key.ESCAPE and self.btn_back.visible:
            self.on_back()

    def _draw_step_indicator(self) -> None:
        phase = max(1, min(3, int(getattr(self.state, "raid_phase", 1) or 1)))
        dot_y = self._step_y + 2
        if len(self._step_rects) == 3:
            c0 = self._step_rects[0].cx
            c1 = self._step_rects[1].cx
            c2 = self._step_rects[2].cx
            arcade.draw_line(
                c0, dot_y, c1, dot_y, PALETTE["ok_green"] if phase >= 2 else PALETTE["paper_rule"], 2
            )
            arcade.draw_line(
                c1, dot_y, c2, dot_y, PALETTE["ok_green"] if phase >= 3 else PALETTE["paper_rule"], 2
            )
        for idx, (num, _lbl) in enumerate(_RAID_STEPS):
            cx = self._step_rects[idx].cx
            if num < phase:
                fill = PALETTE["ok_green"]
                ring = PALETTE["ok_green"]
            elif num == phase:
                fill = PALETTE["stamp_red"]
                ring = PALETTE["red_dim"]
            else:
                fill = PALETTE["paper_soft"]
                ring = PALETTE["paper_rule"]
            arcade.draw_circle_filled(cx, dot_y, 7, fill)
            arcade.draw_circle_outline(cx, dot_y, 7, ring, 2)
            self._step_labels[idx].draw()

    def _draw_night_backdrop(self) -> None:
        if self.raid_bg_tex:
            arcade.draw_texture_rect(
                self.raid_bg_tex,
                arcade.XYWH(self.screen_w // 2, self.screen_h // 2, self.screen_w, self.screen_h),
            )
        elif self.lamp_tex is not None:
            arcade.draw_texture_rect(
                self.lamp_tex,
                arcade.XYWH(self.screen_w // 2, self.screen_h // 2, self.screen_w, self.screen_h),
            )
            arcade.draw_lrbt_rectangle_filled(
                0, self.screen_w, 160, self.screen_h - self._top_bar_h, (14, 18, 22, 210)
            )
            arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, 160, (18, 15, 13, 245))
            for px in range(-20, self.screen_w + 40, 74):
                th = 95 + (px % 45)
                arcade.draw_triangle_filled(
                    px, 160 + th, px - 42, 156, px + 42, 156, (10, 17, 15, 245)
                )

        if self.raid_mill_tex:
            arcade.draw_texture_rect(
                self.raid_mill_tex, arcade.XYWH(self.screen_w - 130, 310, 260, 320)
            )
        else:
            mx = self.screen_w - 192
            arcade.draw_lrbt_rectangle_filled(mx, mx + 148, 156, 336, (28, 20, 17, 250))
            arcade.draw_triangle_filled(mx + 74, 412, mx - 14, 336, mx + 162, 336, (20, 14, 12, 252))
            arcade.draw_lrbt_rectangle_filled(mx + 108, mx + 130, 360, 444, (34, 24, 20, 252))
            arcade.draw_lrbt_rectangle_filled(mx + 48, mx + 100, 162, 214, (158, 52, 18, 190))
            for idx in range(4):
                sy = 458 + idx * 34
                sx = mx + 119 + idx * 6
                arcade.draw_circle_filled(
                    sx, sy, 14 + idx * 5, (72, 66, 62, max(25, 95 - idx * 18))
                )

        has_searchlight = any("Степан" in a for a in self.allies) or any(
            "прожектор" in ln.lower() for ln in self.state.raid_log
        )
        if has_searchlight:
            arcade.draw_polygon_filled(
                [(0, 190), (0, 245), (self.screen_w - 40, 440), (self.screen_w - 40, 200)],
                (238, 224, 162, 28),
            )

        if not getattr(self.state, "raid_stealth", True):
            arcade.draw_lrbt_rectangle_filled(
                0, self.screen_w, self.screen_h - 105, self.screen_h, (148, 24, 18, 38)
            )

        arcade.draw_circle_filled(
            self.screen_w // 2, self.screen_h // 2 + 30, 320, (135, 38, 18, 24)
        )

        if self._muzzle_flash > 0.0:
            alpha = int(155 * (self._muzzle_flash / 0.22))
            arcade.draw_circle_filled(self.screen_w - 180, 290, 96, (255, 222, 140, alpha))

    def on_draw(self) -> None:
        self.clear()
        self._draw_night_backdrop()

        # Верхняя полоса
        arcade.draw_lrbt_rectangle_filled(
            0, self.screen_w, self.screen_h - self._top_bar_h, self.screen_h, (18, 19, 17, 248)
        )
        arcade.draw_line(
            0,
            self.screen_h - self._top_bar_h,
            self.screen_w,
            self.screen_h - self._top_bar_h,
            PALETTE["gold"],
            1,
        )
        self.top_bar.draw()

        draw_soviet_calendar(self.calendar_pos[0], self.calendar_pos[1], self.state.day)
        draw_ledger_panel(self.screen_w - 234, self.screen_h - 122, 206, 56, title_bar=False)
        draw_ritual_gauge(
            self.screen_w - 220,
            self.screen_h - 104,
            178,
            22,
            self.state.ritual_progress,
            self.state.ritual_max,
        )

        px, py, pw, ph = self.paper_rect
        draw_dossier_panel(px, py, pw, ph, title_bar=False, ruled=False, margin_line=False)
        if self.paper_tex:
            arcade.draw_texture_rect(
                self.paper_tex, arcade.XYWH(px + pw // 2, py + ph // 2, pw - 16, ph - 16)
            )
        arcade.draw_line(px + 28, py + ph - 52, px + pw - 28, py + ph - 52, PALETTE["paper_rule"], 1)
        self.sheet_title.draw()
        self._draw_step_indicator()
        arcade.draw_line(px + 28, self._step_line_y, px + pw - 28, self._step_line_y, PALETTE["paper_rule"], 1)

        self.briefing_txt.draw()
        self.allies_txt.draw()
        arcade.draw_line(px + 36, self._sep_y, px + pw - 36, self._sep_y, PALETTE["paper_rule"], 1)
        self.stage_title.draw()
        self.log_txt.draw()

        for b in self.stage_buttons:
            b.draw()
        if self.btn_back.visible:
            self.btn_back.draw()
        self.ink_stamp.draw()
        self.tooltip.draw()
