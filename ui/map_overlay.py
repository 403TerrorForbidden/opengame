import math

import arcade

from core.entities import GameState
from ui.widgets import (
    FONT_BODY,
    FONT_HEADER,
    FONT_SANS,
    PALETTE,
    CrispText,
    UIButton,
    draw_dossier_panel,
)

class MapOverlay:
    """Топографическая карта посёлка со справками, сектором обряда и схемой ночных передвижений."""

    def __init__(self, map_texture: arcade.Texture | None, map_data: dict, state: GameState, screen_w: int, screen_h: int):
        self.texture = map_texture
        self.objects = map_data.get("objects", [])
        self.state = state
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.hovered_obj: dict | None = None
        self.show_tracks = True

        self.close_btn = UIButton(
            screen_w - 175, screen_h - 54, 150, 38, "Закрыть (ESC)", "close",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS
        )
        self.tracks_btn = UIButton(
            26, screen_h - 54, 290, 38, "Следы по блокноту: ВКЛ", "toggle_tracks",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS
        )
        self.sector_lbl = CrispText("", 336, screen_h - 35, PALETTE["amber_dial"], 13, anchor_y="center", bold=True, font_name=FONT_HEADER)
        self.tip_title = CrispText("", 0, 0, PALETTE["red_dim"], 14, bold=True, font_name=FONT_HEADER)
        self.tip_desc = CrispText("", 0, 0, PALETTE["ink"], 13, multiline=True, width=540, anchor_y="top", font_name=FONT_BODY)

        self.house_resident_map = {}
        house_objs = [o for o in self.objects if o.get("type") == "house"]
        chars = list(self.state.characters.values())
        for idx, h_obj in enumerate(house_objs):
            if idx < len(chars):
                self.house_resident_map[id(h_obj)] = chars[idx]

        self._fallback_house_labels: list[CrispText] = [
            CrispText(
                ch.name.split()[-1], round(ch.house_x), round(ch.house_y - 22),
                PALETTE["ink"], 12, anchor_x="center", bold=True, font_name=FONT_SANS,
            )
            for ch in self.state.characters.values()
            if ch.house_x > 0
        ]

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        self.tracks_btn.on_mouse_motion(x, y)
        self.hovered_obj = None
        for obj in reversed(self.objects):
            if math.hypot(obj.get("x", 0) - x, obj.get("y", 0) - y) <= 24:
                self.hovered_obj = obj
                break

    def on_mouse_press(self, x: float, y: float) -> bool:
        if self.tracks_btn.contains(x, y):
            self.show_tracks = not self.show_tracks
            self.tracks_btn.set_label(f"Следы по блокноту: {'ВКЛ' if self.show_tracks else 'ВЫКЛ'}")
            return False
        return self.close_btn.contains(x, y)

    def _draw_recorded_tracks(self) -> None:
        if not self.show_tracks:
            return
        ray_targets = {
            1: (180, self.screen_h - 140),
            2: (self.screen_w // 2, self.screen_h - 90),
            3: (self.screen_w - 180, self.screen_h - 140),
        }
        seen_pairs = set()
        for f in self.state.facts[-16:]:
            if f.location_type not in ("sighting", "shrine", "bakery", "glade", "barn", "cellar", "shed", "archive"):
                continue
            ch = self.state.characters.get(f.subject_id)
            if not ch or ch.house_x <= 0 or f.ray not in ray_targets:
                continue
            key = (ch.char_id, f.ray)
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            tx, ty = ray_targets[f.ray]
            arcade.draw_line(round(ch.house_x), round(ch.house_y), tx, ty, (*PALETTE["stamp_red"], 175), 3)
            arcade.draw_circle_filled(tx, ty, 7, PALETTE["stamp_red"])

        if self.state.known_cult_site_ray in ray_targets:
            kx, ky = ray_targets[self.state.known_cult_site_ray]
            arcade.draw_circle_outline(kx, ky, 22, PALETTE["gold"], 3)

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (*PALETTE["panel_dark"], 230))
        if self.texture:
            arcade.draw_texture_rect(
                self.texture,
                arcade.XYWH(self.screen_w // 2, self.screen_h // 2, self.screen_w - 40, self.screen_h - 40),
            )
        else:
            draw_dossier_panel(40, 40, self.screen_w - 80, self.screen_h - 110, title_bar=False)
            for ch in self.state.characters.values():
                if ch.house_x > 0:
                    col = PALETTE["red_dim"] if ch.player_tag == "cult" else (PALETTE["baize"] if ch.cleared_by_alibi else PALETTE["ink"])
                    arcade.draw_circle_filled(round(ch.house_x), round(ch.house_y), 12, col)
            for lbl in self._fallback_house_labels:
                lbl.draw()

        self._draw_recorded_tracks()
        ray_names = {1: "ЗАПАД (Капище в чаще)", 2: "СЕВЕР (Потайная печь)", 3: "ВОСТОК (Сгоревшая мельница)"}
        if self.state.known_cult_site_ray in ray_names:
            self.sector_lbl.text = f"ОЧАГ ОБРЯДА ВЫЧИСЛЕН: {ray_names[self.state.known_cult_site_ray]}"
        else:
            self.sector_lbl.text = "ОЧАГ ОБРЯДА НЕ ПОДТВЕРЖДЁН — СОПОСТАВЛЯЙТЕ ЛУЧИ"
        self.sector_lbl.draw()

        if self.hovered_obj:
            hx, hy = round(self.hovered_obj.get("x", 0)), round(self.hovered_obj.get("y", 0))
            arcade.draw_circle_outline(hx, hy, 22, PALETTE["red_dim"], 3)

            res_char = self.house_resident_map.get(id(self.hovered_obj))
            if res_char:
                status = "В КПЗ" if res_char.in_kpz else (
                    "Выбыл" if not res_char.alive or res_char.exiled else res_char.profession
                )
                title_str = f"{self.hovered_obj.get('label', 'Изба')} — {res_char.name} ({status})"
                desc_str = res_char.bio
            else:
                title_str = f"{self.hovered_obj.get('label', 'Объект')} — {self.hovered_obj.get('resident', '')}"
                desc_str = self.hovered_obj.get("desc", "")

            bw, bh = 580, 174
            bx = round(min(self.screen_w - bw - 30, max(30, hx - bw // 2)))
            by = hy + 28 if hy < self.screen_h - (bh + 50) else hy - bh - 22
            by = round(max(30, min(by, self.screen_h - bh - 30)))

            draw_dossier_panel(bx, by, bw, bh, title_bar=True)
            self.tip_title.text = title_str
            self.tip_title.x, self.tip_title.y = bx + 14, by + bh - 22
            self.tip_title.draw()

            self.tip_desc.text = desc_str
            self.tip_desc.x, self.tip_desc.y = bx + 14, by + bh - 44
            self.tip_desc.width = bw - 28
            self.tip_desc.draw()

        self.tracks_btn.draw()
        self.close_btn.draw()

