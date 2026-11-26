import arcade
from controllers.game_flow_ctrl import GameFlowController
from core.audio_manager import AudioManager
from core.entities import GameState
from core.night_sim import CULT_LOCATIONS
from core.rules import get_living_residents, get_raid_allies, get_ritual_stage_info, has_secret_passage_lead
from data.asset_loader import AsyncAssetLoader
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    CrispText,
    HoverTooltip,
    InkStampEffect,
    PALETTE,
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
        loader: AsyncAssetLoader,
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

        self.flow_ctrl.start_interactive_raid()

        self.audio.play_music("night_ambient", volume=0.48)
        self.lamp_tex = loader.get_lamp_vignette_texture(SCREEN_WIDTH, SCREEN_HEIGHT)
        self.paper_tex = loader.get_soviet_paper_texture(860, 490, tone="paper")
        self.ink_stamp = InkStampEffect(SCREEN_WIDTH, SCREEN_HEIGHT)
        self.tooltip = HoverTooltip(SCREEN_WIDTH, SCREEN_HEIGHT)

        site = CULT_LOCATIONS[max(0, min(2, state.cult_site_index))]
        self.site_ray, _, self.site_name = site
        self.cult_alive = [c for c in get_living_residents(state) if c.layer2_faction == "cult"]
        self.allies = get_raid_allies(state)
        self.secret_tunnel = has_secret_passage_lead(state)

        self.top_bar = CrispText(
            f"ОПЕРАТИВНЫЙ ВЫЕЗД · ОКТЯБРЬ 1986 · ОБЪЕКТ: {self.site_name.upper()}",
            28, SCREEN_HEIGHT - 22, PALETTE["paper"], 13, width=1220, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.sheet_title = CrispText(
            "ПЛАН НОЧНОГО ЗАХВАТА КАПИЩА (ПРИКАЗ № 14)",
            SCREEN_WIDTH // 2, 606, PALETTE["red_dim"], 16, width=820, anchor_x="center", anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.briefing_txt = CrispText(
            "", 240, 566, PALETTE["ink"], 13, width=800, multiline=True, max_lines=3, anchor_y="top", font_name=FONT_BODY,
        )
        self.allies_txt = CrispText(
            "", 240, 488, PALETTE["ink_soft"], 13, width=800, multiline=True, max_lines=2, anchor_y="top", font_name=FONT_BODY,
        )
        self.stage_title = CrispText(
            "", 240, 418, PALETTE["red_dim"], 14, width=800, multiline=False, anchor_y="top", bold=True, font_name=FONT_HEADER,
        )
        self.log_txt = CrispText(
            "", 240, 388, PALETTE["ink"], 13, width=800, multiline=True, max_lines=5, anchor_y="top", font_name=FONT_BODY,
        )
        self._sep_y = 434

        self.stage_buttons: list[UIButton] = []
        self.btn_back = UIButton(
            SCREEN_WIDTH // 2 - 180, 44, 360, 40, "Отложить выезд и вернуться в кабинет", "back",
            bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"], text_color=PALETTE["ink"],
            font_size=12, font_name=FONT_BOOK,
        )
        self._rebuild_stage_ui()

    def _rebuild_stage_ui(self) -> None:
        _, stage_name = get_ritual_stage_info(self.state.ritual_progress)
        dir_word = {1: "Западный лес", 2: "Северная просека", 3: "Восточный овраг"}.get(self.site_ray, "Лесной сектор")
        tunnel_note = "ДА (по плану из тетрадей Веры)" if self.secret_tunnel else "Не обнаружен"
        self.briefing_txt.text = (
            f"Направление удара: {dir_word} — {self.site_name}  |  Угроза обряда: {self.state.ritual_progress}% ({stage_name})\n"
            f"Сопротивление: {len(self.cult_alive)} сектант(а/ов)  |  Патронов в нагане: {self.state.bullets}  |  Тайный лаз: {tunnel_note}"
        )
        if self.allies:
            self.allies_txt.text = "СОЮЗНИКИ В ОТРЯДЕ: " + "  ·  ".join(self.allies)
        else:
            self.allies_txt.text = "СОЮЗНИКИ: вы идёте в одиночку — рассчитывайте на скрытность и точный выстрел."

        # Динамическая раскладка блоков сверху вниз внутри бланка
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
                    "Ослепить прожектором трактора ДТ-75" if has_tractor else "Идти с карманным фонарём по тропе",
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
                    "Обойти засов по тайному лазу 1934 г." if self.secret_tunnel else "Искать боковой лаз наугад (риск завала)",
                    "secret_tunnel",
                    PALETTE["baize"] if self.secret_tunnel else PALETTE["paper_dark"],
                    True,
                    "",
                ),
                ("Назвать имена и потребовать сдачи", "bluff_surrender", PALETTE["paper_dark"], True, ""),
            ]
            self.btn_back.visible = False
        else:
            self.stage_title.text = "ЭТАП III ИЗ III — ПОГРЕБ И ПЕЧЬ ПЕРВОГО ХЛЕБА:"
            self.log_txt.text = "\n".join(self.state.raid_log[-3:])
            specs = [
                ("Рвануться в погреб — вытащить лейтенанта Громова!", "rescue_gromov", PALETTE["baize"], True,
                 "Спасти лейтенанта из-под печи до того, как сектанты подожгут закладку."),
                (
                    f"Залить заслонку и добить печь ({'1 патр.' if self.state.bullets > 0 else 'водой и прикладом'})",
                    "extinguish_oven",
                    PALETTE["red_dim"],
                    True,
                    "Потушить топку Первого Хлеба и ударить по сектантам у устья печи.",
                ),
            ]
            self.btn_back.visible = False

        for i, (lbl, act_id, bg, en, tip) in enumerate(specs):
            fg = PALETTE["paper"] if bg in (PALETTE["baize"], PALETTE["red_dim"]) else PALETTE["ink"]
            hov = PALETTE["baize_hover"] if bg == PALETTE["baize"] else (PALETTE["stamp_red"] if bg == PALETTE["red_dim"] else PALETTE["paper"])
            y = 224 - i * 48
            self.stage_buttons.append(
                UIButton(
                    240, y, 800, 40, lbl, act_id,
                    bg_color=bg, hover_color=hov, text_color=fg,
                    font_size=13, font_name=FONT_BOOK, enabled=en, tooltip_text=tip,
                )
            )

    def _run_stage_action(self, act_id: str) -> None:
        if act_id in ("shoot", "extinguish_oven") and self.state.bullets > 0:
            self.audio.play_sfx("gunshot", volume=0.65)
        elif act_id in ("stealth", "secret_tunnel"):
            self.audio.play_sfx("paper", volume=0.45)
        else:
            self.audio.play_sfx("stamp", volume=0.55)

        res = self.flow_ctrl.advance_raid_stage(act_id)
        if not res.get("done"):
            self.ink_stamp.trigger(f"ЭТАП {self.state.raid_phase - 1} ПРОЙДЕН", is_positive=True)
            self._rebuild_stage_ui()

    def on_update(self, delta_time: float) -> None:
        self.ink_stamp.update(delta_time)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        for b in self.stage_buttons:
            b.on_mouse_motion(x, y)
        if self.btn_back.visible:
            self.btn_back.on_mouse_motion(x, y)
        self.tooltip.update_from_items(
            [*self.stage_buttons, self.btn_back],
            x,
            y,
            extra_texts=[
                (self.top_bar, (20, SCREEN_HEIGHT - 44, SCREEN_WIDTH - 20, SCREEN_HEIGHT)),
                (self.briefing_txt, (240, self.allies_txt.y + 4, 1040, self.briefing_txt.y + 4)),
                (self.allies_txt, (240, self._sep_y, 1040, self.allies_txt.y + 4)),
                (self.log_txt, (240, 268, 1040, self.log_txt.y + 4)),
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

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_texture_rect(self.lamp_tex, arcade.XYWH(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2, SCREEN_WIDTH, SCREEN_HEIGHT))
        arcade.draw_circle_filled(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2 + 30, 320, (135, 38, 18, 28))

        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 44, SCREEN_HEIGHT, (18, 19, 17, 248))
        arcade.draw_line(0, SCREEN_HEIGHT - 44, SCREEN_WIDTH, SCREEN_HEIGHT - 44, PALETTE["red_dim"], 1)
        self.top_bar.draw()

        draw_soviet_calendar(44, SCREEN_HEIGHT - 156, self.state.day)
        draw_ledger_panel(SCREEN_WIDTH - 234, SCREEN_HEIGHT - 120, 206, 56, title_bar=False)
        draw_ritual_gauge(SCREEN_WIDTH - 220, SCREEN_HEIGHT - 102, 178, 22, self.state.ritual_progress, self.state.ritual_max)

        draw_dossier_panel(210, 104, 860, 520, title_bar=True)
        if self.paper_tex:
            arcade.draw_texture_rect(self.paper_tex, arcade.XYWH(640, 348, 844, 468))
        self.sheet_title.draw()
        self.briefing_txt.draw()
        self.allies_txt.draw()
        arcade.draw_line(240, self._sep_y, 1040, self._sep_y, PALETTE["ink_soft"], 1)
        self.stage_title.draw()
        self.log_txt.draw()

        for b in self.stage_buttons:
            b.draw()
        if self.btn_back.visible:
            self.btn_back.draw()
        self.ink_stamp.draw()
        self.tooltip.draw()

