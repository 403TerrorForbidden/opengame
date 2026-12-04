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
from ui.texture_loader import TextureLoader
from data.config_loader import get_game_config, get_ui_layout_section
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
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


class NightRaidView(arcade.View):
    """Интерактивный 3-этапный ночной рейд на капище: подход, штурм/лаз, погреб с Громовым и печь."""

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

        tb_pos = lay.get("top_bar_pos", [28, self.screen_h - 22])
        pr = lay.get("paper_rect", [210, 104, 860, 520])
        cal_p = lay.get("calendar_pos", [44, self.screen_h - 156])
        st_pos = lay.get("sheet_title_pos", [self.screen_w // 2, 606])
        br_pos = lay.get("briefing_pos", [240, 566])
        al_pos = lay.get("allies_pos", [240, 488])
        sb_rect = lay.get("stage_btn_rect", [240, 224, 800, 40])
        self._stage_btn_rect = (int(sb_rect[0]), int(sb_rect[1]), int(sb_rect[2]), int(sb_rect[3]))
        self._stage_btn_gap = int(lay.get("stage_btn_gap", 48))
        bb = lay.get("back_btn", [self.screen_w // 2 - 180, 44, 360, 40])

        self.paper_rect = (int(pr[0]), int(pr[1]), int(pr[2]), int(pr[3]))
        self.calendar_pos = (int(cal_p[0]), int(cal_p[1]))

        self.flow_ctrl.start_interactive_raid()

        self.audio.play_music("night_ambient", volume=0.48)
        self.audio.play_sfx("ritual_drone", volume=0.35)
        # Виньетка/бумага только из кэша; если не готовы — фоновым рендером.
        self.lamp_tex = loader.get_cached_lamp_vignette_texture(self.screen_w, self.screen_h)
        if self.lamp_tex is None:
            loader.request_lamp_vignette_texture(self.screen_w, self.screen_h)
        self.raid_bg_tex = loader.get_texture("desk_ready/raid_bg.png")
        self.raid_mill_tex = loader.get_texture("desk_ready/raid_mill.png")
        self.paper_tex = loader.get_cached_soviet_paper_texture(
            self.paper_rect[2], max(200, self.paper_rect[3] - 30), tone="paper"
        )
        if self.paper_tex is None:
            loader.request_soviet_paper_texture(
                self.paper_rect[2], max(200, self.paper_rect[3] - 30), tone="paper"
            )
        self.ink_stamp = InkStampEffect(self.screen_w, self.screen_h)
        self.tooltip = HoverTooltip(self.screen_w, self.screen_h)
        self._elapsed = 0.0
        self._muzzle_flash = 0.0

        site = CULT_LOCATIONS[max(0, min(2, state.cult_site_index))]
        self.site_ray, _, self.site_name = site
        self.cult_alive = [c for c in get_living_residents(state) if c.layer2_faction == "cult"]
        self.allies = get_raid_allies(state)
        self.secret_tunnel = has_secret_passage_lead(state)

        content_w = max(300, self.paper_rect[2] - 60)
        self.top_bar = CrispText(
            f"ОПЕРАТИВНЫЙ ВЫЕЗД · ОКТЯБРЬ 1986 · ОБЪЕКТ: {self.site_name.upper()}",
            int(tb_pos[0]),
            int(tb_pos[1]),
            PALETTE["paper"],
            13,
            width=max(400, self.screen_w - 60),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.sheet_title = CrispText(
            "ПЛАН НОЧНОГО ЗАХВАТА КАПИЩА (ПРИКАЗ № 14)",
            int(st_pos[0]),
            int(st_pos[1]),
            PALETTE["red_dim"],
            16,
            width=content_w + 20,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.briefing_txt = CrispText(
            "",
            int(br_pos[0]),
            int(br_pos[1]),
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
            int(al_pos[0]),
            int(al_pos[1]),
            PALETTE["ink_soft"],
            13,
            width=content_w,
            multiline=True,
            max_lines=2,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.stage_title = CrispText(
            "",
            int(br_pos[0]),
            418,
            PALETTE["red_dim"],
            14,
            width=content_w,
            multiline=False,
            anchor_y="top",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.log_txt = CrispText(
            "",
            int(br_pos[0]),
            388,
            PALETTE["ink"],
            13,
            width=content_w,
            multiline=True,
            max_lines=5,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self._sep_y = 434

        self.stage_buttons: list[UIButton] = []
        self.btn_back = UIButton(
            int(bb[0]),
            int(bb[1]),
            int(bb[2]),
            int(bb[3]),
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
        tunnel_note = "ДА (по плану из тетрадей Веры)" if self.secret_tunnel else "Не обнаружен"
        self.briefing_txt.text = (
            f"Направление удара: {dir_word} — {self.site_name}  |  Угроза обряда: {self.state.ritual_progress}% ({stage_name})\n"
            f"Сопротивление: {len(self.cult_alive)} сектант(а/ов)  |  Патронов в нагане: {self.state.bullets}  |  Тайный лаз: {tunnel_note}"
        )
        if self.allies:
            self.allies_txt.text = "СОЮЗНИКИ В ОТРЯДЕ: " + "  ·  ".join(self.allies)
        else:
            self.allies_txt.text = (
                "СОЮЗНИКИ: вы идёте в одиночку — рассчитывайте на скрытность и точный выстрел."
            )

        brief_h = self.briefing_txt.measure_rendered_height()
        self.allies_txt.y = round(self.briefing_txt.y - brief_h - 10)
        allies_h = self.allies_txt.measure_rendered_height()
        self._sep_y = round(self.allies_txt.y - allies_h - 12)
        self.stage_title.y = self._sep_y - 14
        self.log_txt.y = self.stage_title.y - 28

        phase = getattr(self.state, "raid_phase", 1)
        self.stage_buttons.clear()
        has_tractor = any("Степан" in a for a in self.allies)

        if phase <= 1:
            self.stage_title.text = "ЭТАП I ИЗ III — ПОДХОД К КАПИЩУ:"
            self.log_txt.text = "Отряд в ста метрах от просеки. Сквозь ельник тянет сладким дымом печи. Как входим в сектор?"
            specs = [
                ("Тихий обход по низине (скрытность +2)", "stealth", PALETTE["baize"], True, ""),
                (
                    "Ослепить прожектором трактора ДТ-75"
                    if has_tractor
                    else "Идти с карманным фонарём по тропе",
                    "tractor_light",
                    PALETTE["baize"] if has_tractor else PALETTE["paper_dark"],
                    True,
                    "",
                ),
                ("Открытый лобовой натиск отряда", "assault", PALETTE["red_dim"], True, ""),
            ]
            self.btn_back.visible = True
        elif phase == 2:
            self.stage_title.text = "ЭТАП II ИЗ III — ПРОРЫВ К УСТЬЮ ПЕЧИ:"
            self.log_txt.text = "\n".join(self.state.raid_log[-3:])
            has_ammo = self.state.bullets > 0
            shoot_lbl = (
                f"Открыть огонь из нагана (до 2 патр., ост. {self.state.bullets})"
                if has_ammo
                else "Открыть огонь из нагана (барабан пуст: 0 патр.)"
            )
            shoot_tip = (
                "Подавить охрану выстрелами из нагана."
                if has_ammo
                else "Невозможно стрелять — в барабане 0 патронов. Используйте лаз или давление."
            )
            specs = [
                (
                    shoot_lbl,
                    "shoot",
                    PALETTE["red_dim"] if has_ammo else PALETTE["paper_dark"],
                    has_ammo,
                    shoot_tip,
                ),
                (
                    "Обойти засов по тайному лазу 1934 г."
                    if self.secret_tunnel
                    else "Искать боковой лаз наугад (риск завала)",
                    "secret_tunnel",
                    PALETTE["baize"] if self.secret_tunnel else PALETTE["paper_dark"],
                    True,
                    "",
                ),
                (
                    "Назвать имена и потребовать сдачи",
                    "bluff_surrender",
                    PALETTE["paper_dark"],
                    True,
                    "",
                ),
            ]
            self.btn_back.visible = False
        else:
            self.stage_title.text = "ЭТАП III ИЗ III — ПОГРЕБ И ПЕЧЬ ПЕРВОГО ХЛЕБА:"
            self.log_txt.text = "\n".join(self.state.raid_log[-3:])
            specs = [
                (
                    "Рвануться в погреб — вытащить лейтенанта Громова!",
                    "rescue_gromov",
                    PALETTE["baize"],
                    True,
                    "Спасти лейтенанта из-под печи до того, как сектанты подожгут закладку.",
                ),
                (
                    f"Залить заслонку и добить печь ({'1 патр.' if self.state.bullets > 0 else 'водой и прикладом'})",
                    "extinguish_oven",
                    PALETTE["red_dim"],
                    True,
                    "Потушить топку Первого Хлеба и ударить по сектантам у устья печи.",
                ),
            ]
            self.btn_back.visible = False

        bx, by, bw, bh = self._stage_btn_rect
        for i, (lbl, act_id, bg, en, tip) in enumerate(specs):
            fg = (
                PALETTE["paper"] if bg in (PALETTE["baize"], PALETTE["red_dim"]) else PALETTE["ink"]
            )
            hov = (
                PALETTE["baize_hover"]
                if bg == PALETTE["baize"]
                else (PALETTE["stamp_red"] if bg == PALETTE["red_dim"] else PALETTE["paper"])
            )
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
            # Подхват фоновых виньетки/бумаги без генерации в кадре + глобальный drain.
            if self.lamp_tex is None:
                self.lamp_tex = self.loader.get_cached_lamp_vignette_texture(
                    self.screen_w, self.screen_h
                )
            if self.paper_tex is None:
                self.paper_tex = self.loader.get_cached_soviet_paper_texture(
                    self.paper_rect[2], max(200, self.paper_rect[3] - 30), tone="paper"
                )
            self.loader.drain_deferred(max_items=2)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        for b in self.stage_buttons:
            b.on_mouse_motion(x, y)
        if self.btn_back.visible:
            self.btn_back.on_mouse_motion(x, y)
        px, _, pw, _ = self.paper_rect
        self.tooltip.update_from_items(
            [*self.stage_buttons, self.btn_back],
            x,
            y,
            extra_texts=[
                (self.top_bar, (20, self.screen_h - 44, self.screen_w - 20, self.screen_h)),
                (
                    self.briefing_txt,
                    (px + 30, self.allies_txt.y + 4, px + pw - 30, self.briefing_txt.y + 4),
                ),
                (self.allies_txt, (px + 30, self._sep_y, px + pw - 30, self.allies_txt.y + 4)),
                (self.log_txt, (px + 30, 268, px + pw - 30, self.log_txt.y + 4)),
            ],
        )

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.btn_back.visible and self.btn_back.contains(x, y):
            self.audio.play_sfx("paper", volume=0.45)
            self.on_back()
            return
        for b in self.stage_buttons:
            if b.contains(x, y):
                self._run_stage_action(b.action_id)
                return

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key == arcade.key.ESCAPE and self.btn_back.visible:
            self.on_back()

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
                0, self.screen_w, 160, self.screen_h - 44, (14, 18, 22, 210)
            )
            arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, 160, (18, 15, 13, 245))
            for px in range(-20, self.screen_w + 40, 74):
                th = 95 + (px % 45)
                arcade.draw_triangle_filled(
                    px, 160 + th, px - 42, 156, px + 42, 156, (10, 17, 15, 245)
                )

        if self.raid_mill_tex:
            arcade.draw_texture_rect(self.raid_mill_tex, arcade.XYWH(1150, 310, 260, 320))
        else:
            arcade.draw_lrbt_rectangle_filled(1088, 1236, 156, 336, (28, 20, 17, 250))
            arcade.draw_triangle_filled(1162, 412, 1074, 336, 1250, 336, (20, 14, 12, 252))
            arcade.draw_lrbt_rectangle_filled(1196, 1218, 360, 444, (34, 24, 20, 252))
            arcade.draw_lrbt_rectangle_filled(1136, 1188, 162, 214, (158, 52, 18, 190))
            for idx in range(4):
                sy = 454 + idx * 38 + ((self._elapsed * 22.0 + idx * 14.0) % 32.0)
                sx = 1207 + math.sin(self._elapsed * 1.8 + idx) * 10.0
                arcade.draw_circle_filled(
                    sx, sy, 14 + idx * 5, (72, 66, 62, max(25, 105 - idx * 20))
                )

        has_searchlight = any("Степан" in a for a in self.allies) or any(
            "прожектор" in ln.lower() for ln in self.state.raid_log
        )
        if has_searchlight:
            arcade.draw_polygon_filled(
                [(0, 190), (0, 245), (1240, 440), (1240, 200)],
                (238, 224, 162, 32),
            )

        if not getattr(self.state, "raid_stealth", True):
            arcade.draw_lrbt_rectangle_filled(
                0, self.screen_w, self.screen_h - 105, self.screen_h, (148, 24, 18, 42)
            )

        arcade.draw_circle_filled(
            self.screen_w // 2, self.screen_h // 2 + 30, 320, (135, 38, 18, 28)
        )

        if self._muzzle_flash > 0.0:
            alpha = int(155 * (self._muzzle_flash / 0.22))
            arcade.draw_circle_filled(1100, 290, 96, (255, 222, 140, alpha))

    def on_draw(self) -> None:
        self.clear()
        self._draw_night_backdrop()

        arcade.draw_lrbt_rectangle_filled(
            0, self.screen_w, self.screen_h - 44, self.screen_h, (18, 19, 17, 248)
        )
        arcade.draw_line(
            0, self.screen_h - 44, self.screen_w, self.screen_h - 44, PALETTE["red_dim"], 1
        )
        self.top_bar.draw()

        draw_soviet_calendar(self.calendar_pos[0], self.calendar_pos[1], self.state.day)
        draw_ledger_panel(self.screen_w - 234, self.screen_h - 120, 206, 56, title_bar=False)
        draw_ritual_gauge(
            self.screen_w - 220,
            self.screen_h - 102,
            178,
            22,
            self.state.ritual_progress,
            self.state.ritual_max,
        )

        px, py, pw, ph = self.paper_rect
        draw_dossier_panel(px, py, pw, ph, title_bar=True)
        if self.paper_tex:
            arcade.draw_texture_rect(
                self.paper_tex, arcade.XYWH(px + pw // 2, py + ph // 2 - 16, pw - 16, ph - 52)
            )
        self.sheet_title.draw()
        self.briefing_txt.draw()
        self.allies_txt.draw()
        arcade.draw_line(px + 30, self._sep_y, px + pw - 30, self._sep_y, PALETTE["ink_soft"], 1)
        self.stage_title.draw()
        self.log_txt.draw()

        for b in self.stage_buttons:
            b.draw()
        if self.btn_back.visible:
            self.btn_back.draw()
        self.ink_stamp.draw()
        self.tooltip.draw()
