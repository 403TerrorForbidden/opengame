import arcade
from controllers.game_flow_ctrl import GameFlowController
from core.audio_manager import AudioManager
from core.entities import GameState
from core.night_sim import CULT_LOCATIONS
from core.rules import get_living_residents, get_raid_allies, get_ritual_stage_info
from data.asset_loader import AsyncAssetLoader
from ui.widgets import (
    FONT_BODY,
    FONT_CONDENSED,
    FONT_HEADER,
    FONT_MONO,
    FONT_SANS,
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
    """Финальный ночной рейд на просеку/мельницу: выбор тактики подхода, расхода патронов и штурм печи."""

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

        self.audio.play_music("night_ambient", volume=0.48)
        self.lamp_tex = loader.get_lamp_vignette_texture(SCREEN_WIDTH, SCREEN_HEIGHT)
        self.paper_tex = loader.get_soviet_paper_texture(820, 470, tone="paper")
        self.ink_stamp = InkStampEffect(SCREEN_WIDTH, SCREEN_HEIGHT)

        self.stealth_approach = True
        self.shots_to_fire = min(state.bullets, 2)

        site = CULT_LOCATIONS[max(0, min(2, state.cult_site_index))]
        self.site_ray, _, self.site_name = site
        self.cult_alive = [c for c in get_living_residents(state) if c.layer2_faction == "cult"]
        self.allies = get_raid_allies(state)

        self.top_bar = arcade.Text(
            f"ОПЕРАТИВНЫЙ ВЫЕЗД · ОКТЯБРЬ 1986 · ОБЪЕКТ: {self.site_name.upper()}",
            28, SCREEN_HEIGHT - 22, PALETTE["paper"], 12, anchor_y="center", bold=True, font_name=FONT_SANS,
        )
        self.sheet_title = arcade.Text(
            "ПЛАН НОЧНОГО ЗАХВАТА КАПИЩА (СЕКРЕТНЫЙ ПРИКАЗ № 14)",
            SCREEN_WIDTH // 2, 594, PALETTE["red_dim"], 15, anchor_x="center", anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.briefing_txt = arcade.Text(
            "", 260, 548, PALETTE["ink"], 12, width=760, multiline=True, anchor_y="top", font_name=FONT_BODY,
        )
        self.allies_txt = arcade.Text(
            "", 260, 428, PALETTE["ink_soft"], 12, width=760, multiline=True, anchor_y="top", font_name=FONT_BODY,
        )
        self.tactic_txt = arcade.Text(
            "", 260, 342, PALETTE["ink"], 13, width=760, multiline=True, anchor_y="top", bold=True, font_name=FONT_HEADER,
        )
        self.calc_txt = arcade.Text(
            "", 260, 294, PALETTE["red_dim"], 12, width=760, multiline=True, anchor_y="top", bold=True, font_name=FONT_MONO,
        )

        self.btn_stealth = UIButton(
            260, 186, 368, 40, "Тихий обход просеки (+2 внезапность)", "mode_stealth",
            font_size=12, font_name=FONT_SANS,
        )
        self.btn_assault = UIButton(
            652, 186, 368, 40, "Лобовой штурм с фонарями (+1)", "mode_assault",
            font_size=12, font_name=FONT_SANS,
        )
        self.btn_ammo_minus = UIButton(
            260, 134, 175, 38, "- 1 патрон", "ammo_minus",
            font_size=12, font_name=FONT_SANS,
        )
        self.btn_ammo_plus = UIButton(
            453, 134, 175, 38, "+ 1 патрон", "ammo_plus",
            font_size=12, font_name=FONT_SANS,
        )
        self.btn_back = UIButton(
            652, 134, 368, 38, "Вернуться в вечерний кабинет", "back",
            bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"], text_color=PALETTE["ink"],
            font_size=12, font_name=FONT_SANS,
        )
        self.btn_launch = UIButton(
            360, 42, 560, 50, ">>  НАЧАТЬ НОЧНОЙ РЕЙД НА ПРОСЕКУ", "launch",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"], text_color=PALETTE["paper"], font_size=14, font_name=FONT_CONDENSED,
        )
        self.buttons = [
            self.btn_stealth, self.btn_assault,
            self.btn_ammo_minus, self.btn_ammo_plus,
            self.btn_back, self.btn_launch,
        ]
        self._refresh_labels()

    def _refresh_labels(self) -> None:
        _, stage_name = get_ritual_stage_info(self.state.ritual_progress)
        dir_word = {1: "Западный лес", 2: "Северная просека", 3: "Восточный овраг"}.get(self.site_ray, "Лесной сектор")
        self.briefing_txt.text = (
            f"Направление удара: {dir_word} — {self.site_name}.\n"
            f"Ожидаемое сопротивление: {len(self.cult_alive)} активн. сектант(а/ов), "
            f"прогресс обряда {self.state.ritual_progress}% ({stage_name}).\n"
            f"На счету в нагане: {self.state.bullets} патр. В случае провала секта зажжёт печь до рассвета."
        )
        if self.allies:
            self.allies_txt.text = "СОЮЗНИКИ В ГРУППЕ ЗАХВАТА: " + "  |  ".join(self.allies)
        else:
            self.allies_txt.text = (
                "СОЮЗНИКИ В ГРУППЕ ЗАХВАТА: вы идёте в одиночку "
                "(завоюйте доверие егеря Игната или верного напарника, чтобы снизить риск!)."
            )

        mode_str = "Тихий обход по просеке (+2)" if self.stealth_approach else "Лобовой штурм с прожекторами (+1)"
        self.tactic_txt.text = f"ТАКТИКА: {mode_str}   |   РАСХОД БОЕКОМПЛЕКТА: {self.shots_to_fire} из {self.state.bullets} патр."

        power = self.shots_to_fire * 2 + len(self.allies) * 2 + (2 if self.stealth_approach else 1)
        resistance = len(self.cult_alive) * 2 + (1 if self.state.ritual_progress >= 80 else 0)
        verdict = "ШАНСЫ ВЫСОКИЕ — ГРУППА ПЕРЕКРЫВАЕТ СЕКТАНТОВ" if power >= resistance else "РИСК ПРОВАЛА — НУЖНО БОЛЬШЕ ПАТРОНОВ ИЛИ СОЮЗНИКОВ!"
        self.calc_txt.text = f"СИЛА ГРУППЫ: {power}  VS  СОПРОТИВЛЕНИЕ КУЛЬТА: {resistance}   //   {verdict}"
        self.calc_txt.color = PALETTE["baize"] if power >= resistance else PALETTE["stamp_red"]

        self.btn_stealth.bg_color = PALETTE["baize"] if self.stealth_approach else PALETTE["paper_dark"]
        self.btn_stealth.text_obj.color = PALETTE["paper"] if self.stealth_approach else PALETTE["ink"]
        self.btn_assault.bg_color = PALETTE["baize"] if not self.stealth_approach else PALETTE["paper_dark"]
        self.btn_assault.text_obj.color = PALETTE["paper"] if not self.stealth_approach else PALETTE["ink"]

    def on_update(self, delta_time: float) -> None:
        self.ink_stamp.update(delta_time)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        for b in self.buttons:
            b.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.btn_stealth.contains(x, y):
            self.audio.play_sfx("paper", volume=0.4)
            self.stealth_approach = True
            self._refresh_labels()
        elif self.btn_assault.contains(x, y):
            self.audio.play_sfx("paper", volume=0.4)
            self.stealth_approach = False
            self._refresh_labels()
        elif self.btn_ammo_minus.contains(x, y):
            self.audio.play_sfx("cock", volume=0.45)
            self.shots_to_fire = max(0, self.shots_to_fire - 1)
            self._refresh_labels()
        elif self.btn_ammo_plus.contains(x, y):
            self.audio.play_sfx("cock", volume=0.45)
            self.shots_to_fire = min(self.state.bullets, self.shots_to_fire + 1)
            self._refresh_labels()
        elif self.btn_back.contains(x, y):
            self.audio.play_sfx("paper", volume=0.45)
            self.on_back()
        elif self.btn_launch.contains(x, y):
            if self.shots_to_fire > 0:
                self.audio.play_sfx("gunshot", volume=0.7)
            else:
                self.audio.play_sfx("stamp", volume=0.6)
            self.flow_ctrl.resolve_night_raid(self.stealth_approach, self.shots_to_fire)

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key == arcade.key.ESCAPE:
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

        draw_dossier_panel(230, 114, 820, 496, title_bar=True)
        if self.paper_tex:
            arcade.draw_texture_rect(self.paper_tex, arcade.XYWH(640, 344, 804, 444))
        self.sheet_title.draw()
        self.briefing_txt.draw()
        self.allies_txt.draw()
        arcade.draw_line(260, 358, 1020, 358, PALETTE["ink_soft"], 1)
        self.tactic_txt.draw()
        self.calc_txt.draw()

        for b in self.buttons:
            b.draw()
        self.ink_stamp.draw()
