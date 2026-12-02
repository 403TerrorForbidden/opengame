import io
import math

import arcade

from core.content.config_defaults import DEFAULT_VILLAGE_OBJECTS
from core.entities import GameState
from data.config_loader import get_ui_layout_section
from data.map_canvas import build_map_background_image, encode_png_bytes, resolve_map_symbol
from ui import map_links
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    HoverTooltip,
    UIButton,
    draw_dossier_panel,
    draw_star,
)


class MapOverlay:
    """Топографическая карта совхоза «Заря-12» со всеми объектами и точными маршрутами."""

    def __init__(
        self,
        map_texture: arcade.Texture | None,
        map_data: dict,
        state: GameState,
        screen_w: int,
        screen_h: int,
    ):
        self.texture = map_texture
        self.map_data = map_data if isinstance(map_data, dict) else {}
        objs = self.map_data.get("objects")
        self.objects: list[dict] = list(objs) if objs else list(DEFAULT_VILLAGE_OBJECTS)
        self.state = state
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.hovered_obj: dict | None = None
        self.show_tracks = True
        self.tooltip = HoverTooltip(screen_w, screen_h)

        lay = get_ui_layout_section("map_overlay")
        cb = lay.get("close_btn", [screen_w - 175, screen_h - 54, 150, 38])
        tb = lay.get("tracks_btn", [26, screen_h - 54, 290, 38])
        sl_pos = lay.get("sector_lbl_pos", [332, screen_h - 35])
        mt_pos = lay.get("map_title_pos", [66, screen_h - 92])
        lg_pos = lay.get("legend_pos", [screen_w // 2, 54])

        self.close_btn = UIButton(
            int(cb[0]),
            int(cb[1]),
            int(cb[2]),
            int(cb[3]),
            "Закрыть (ESC)",
            "close",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_BOOK,
        )
        self.tracks_btn = UIButton(
            int(tb[0]),
            int(tb[1]),
            int(tb[2]),
            int(tb[3]),
            "Следы по блокноту: ВКЛ",
            "toggle_tracks",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_BOOK,
        )
        lb = lay.get("links_btn", [tb[0] + tb[2] + 14, tb[1], 230, tb[3]])
        self.links_btn = UIButton(
            int(lb[0]),
            int(lb[1]),
            int(lb[2]),
            int(lb[3]),
            "СВЯЗИ ДЕЛА: ВЫКЛ",
            "toggle_links",
            bg_color=PALETTE["panel_dark"],
            hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_BOOK,
        )
        self.link_mode = False
        self._link_from: str | None = None
        self._hover_link_idx: int = -1
        self.link_hint_lbl = CrispText(
            "",
            int(lg_pos[0]),
            82,
            PALETTE["gold"],
            12,
            width=screen_w - 140,
            anchor_x="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.sector_lbl = CrispText(
            "",
            int(sl_pos[0]),
            int(sl_pos[1]),
            PALETTE["amber_dial"],
            13,
            width=755,
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.map_title_lbl = CrispText(
            "ТОПОГРАФИЧЕСКАЯ СХЕМА // СОВХОЗ «ЗАРЯ-12» · М 1:10 000",
            int(mt_pos[0]),
            int(mt_pos[1]),
            PALETTE["red_dim"],
            13,
            width=680,
            bold=True,
            font_name=FONT_MONO,
        )
        self.legend_lbl = CrispText(
            "■ Изба жителя   ◆ Объект интеллигенции   ● Точка артели   ▲ Сектор культа   ★ Пост МВД",
            int(lg_pos[0]),
            int(lg_pos[1]),
            PALETTE["ink_soft"],
            12,
            width=screen_w - 140,
            anchor_x="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.tip_title = CrispText(
            "", 0, 0, PALETTE["red_dim"], 14, width=552, bold=True, font_name=FONT_HEADER
        )
        self.tip_desc = CrispText(
            "",
            0,
            0,
            PALETTE["ink"],
            13,
            multiline=True,
            max_lines=6,
            width=552,
            anchor_y="top",
            font_name=FONT_BODY,
        )

        self.house_resident_map = {}
        house_objs = [o for o in self.objects if o.get("type") == "house"]
        chars = list(self.state.characters.values())
        unassigned = list(chars)
        for h_obj in house_objs:
            h_ray = h_obj.get("ray")
            match = next((c for c in unassigned if c.house_ray == h_ray), None) or (
                unassigned[0] if unassigned else None
            )
            if match is not None:
                unassigned.remove(match)
                self.house_resident_map[id(h_obj)] = match
                match.house_x = float(h_obj.get("x", match.house_x))
                match.house_y = float(h_obj.get("y", match.house_y))

        self._loc_points: dict[str, tuple[float, float]] = {}
        self._type_ray_points: dict[tuple[str, int], tuple[float, float]] = {}
        for o in self.objects:
            lk = o.get("loc_key")
            ox, oy = float(o.get("x", 0)), float(o.get("y", 0))
            if lk:
                self._loc_points[lk] = (ox, oy)
            otype = o.get("type", "")
            oray = o.get("ray")
            if otype and oray in (1, 2, 3):
                self._type_ray_points[(otype, int(oray))] = (ox, oy)
                symbol = resolve_map_symbol(o)
                if symbol != otype:
                    self._type_ray_points[(symbol, int(oray))] = (ox, oy)

        self._node_points: dict[str, tuple[float, float]] = {}
        for o in self.objects:
            ox, oy = float(o.get("x", 0)), float(o.get("y", 0))
            self._node_points[map_links.node_id(o)] = (ox, oy)

        self._obj_labels: list[CrispText] = []
        for o in self.objects:
            ox, oy = round(float(o.get("x", 0))), round(float(o.get("y", 0)))
            res = self.house_resident_map.get(id(o))
            if res is not None:
                short_txt = res.name.split()[-1]
            else:
                short_txt = o.get("label", "").split("(")[0].strip()
            self._obj_labels.append(
                CrispText(
                    short_txt,
                    ox,
                    oy - 19,
                    PALETTE["ink"],
                    12,
                    width=142,
                    anchor_x="center",
                    bold=True,
                    font_name=FONT_BOOK,
                )
            )
        self._sector_labels = [
            CrispText(
                "СЕКТОР I · ЗАПАД",
                210,
                screen_h - 122,
                PALETTE["ink_soft"],
                12,
                anchor_x="center",
                bold=True,
                font_name=FONT_MONO,
            ),
            CrispText(
                "СЕКТОР II · СЕВЕР",
                screen_w // 2,
                screen_h - 122,
                PALETTE["ink_soft"],
                12,
                anchor_x="center",
                bold=True,
                font_name=FONT_MONO,
            ),
            CrispText(
                "СЕКТОР III · ВОСТОК",
                screen_w - 210,
                screen_h - 122,
                PALETTE["ink_soft"],
                12,
                anchor_x="center",
                bold=True,
                font_name=FONT_MONO,
            ),
        ]

        # Кэш статического фона: сетка, река, эллипсы, линии к штабу и объекты.
        self._static_bg_tex: arcade.Texture | None = None
        self._static_bg_tried = False

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        self.tracks_btn.on_mouse_motion(x, y)
        self.links_btn.on_mouse_motion(x, y)
        self.hovered_obj = None
        for obj in reversed(self.objects):
            if math.hypot(obj.get("x", 0) - x, obj.get("y", 0) - y) <= 24:
                self.hovered_obj = obj
                break
        self._hover_link_idx = (
            map_links.hit_link(self.state.manual_map_links, self._node_points, x, y)
            if self.link_mode
            else -1
        )
        extras = [
            (self.sector_lbl, (332, self.screen_h - 54, self.screen_w - 190, self.screen_h - 16)),
        ]
        self.tooltip.update_from_items(
            [self.close_btn, self.tracks_btn, self.links_btn], x, y, extra_texts=extras
        )

    def _set_link_mode(self, enabled: bool) -> None:
        self.link_mode = enabled
        self._link_from = None
        self._hover_link_idx = -1
        self.links_btn.set_label(f"СВЯЗИ ДЕЛА: {'ВКЛ' if enabled else 'ВЫКЛ'}")

    def on_mouse_press(self, x: float, y: float) -> bool:
        if self.links_btn.contains(x, y):
            self._set_link_mode(not self.link_mode)
            return False
        if self.link_mode and self._handle_link_click(x, y):
            return True
        if self.tracks_btn.contains(x, y):
            self.show_tracks = not self.show_tracks
            self.tracks_btn.set_label(f"Следы по блокноту: {'ВКЛ' if self.show_tracks else 'ВЫКЛ'}")
            return False
        return self.close_btn.contains(x, y)

    def _handle_link_click(self, x: float, y: float) -> bool:
        """Клик в режиме связей: по стрелке — удалить, по объекту — начать/продолжить связь."""
        links = self.state.manual_map_links
        idx = map_links.hit_link(links, self._node_points, x, y)
        if idx >= 0:
            map_links.remove_link(links, idx)
            self._link_from = None
            return True
        nid = map_links.hit_node(self._node_points, x, y)
        if nid is None:
            self._link_from = None
            return False
        if self._link_from is None or self._link_from == nid:
            self._link_from = nid
            return True
        map_links.add_link(links, self._link_from, nid)
        self._link_from = nid
        return True

    def _draw_arrowhead(self, ax: float, ay: float, bx: float, by: float, color: tuple) -> None:
        ang = math.atan2(by - ay, bx - ax)
        back = ang + math.pi
        p2 = (bx + 11 * math.cos(back - 0.45), by + 11 * math.sin(back - 0.45))
        p3 = (bx + 11 * math.cos(back + 0.45), by + 11 * math.sin(back + 0.45))
        arcade.draw_polygon_filled([(bx, by), p2, p3], color)

    def _draw_manual_links(self) -> None:
        links = self.state.manual_map_links
        if not links and not self.link_mode:
            return
        for i, pair in enumerate(links):
            a = self._node_points.get(pair[0])
            b = self._node_points.get(pair[1])
            if a is None or b is None:
                continue
            ax, ay = round(a[0]), round(a[1])
            bx, by = round(b[0]), round(b[1])
            if i == self._hover_link_idx:
                col = (*PALETTE["stamp_red"], 255)
                width = 3
            else:
                col = (*PALETTE["gold"], 230)
                width = 2
            ang = math.atan2(by - ay, bx - ax)
            arcade.draw_line(ax, ay, round(bx - 8 * math.cos(ang)), round(by - 8 * math.sin(ang)), col, width)
            self._draw_arrowhead(ax, ay, bx, by, col)
        if self.link_mode:
            if self._link_from:
                p = self._node_points.get(self._link_from)
                if p:
                    arcade.draw_circle_outline(round(p[0]), round(p[1]), 22, PALETTE["gold"], 3)
            self.link_hint_lbl.text = (
                "РЕЖИМ СВЯЗЕЙ: клик по объекту — начало стрелки, клик по второму — связь; "
                "клик по стрелке — удалить"
            )
            self.link_hint_lbl.draw()

    def _resolve_fact_destination(self, loc_type: str, ray: int) -> tuple[float, float] | None:
        if loc_type in self._loc_points:
            return self._loc_points[loc_type]
        if loc_type == "sighting":
            return self._type_ray_points.get(("cult", ray)) or self._type_ray_points.get(
                ("intel", ray)
            )
        if (loc_type, ray) in self._type_ray_points:
            return self._type_ray_points[(loc_type, ray)]
        return self._type_ray_points.get(("cult", ray))

    def _draw_recorded_tracks(self) -> None:
        if not self.show_tracks:
            return
        seen_pairs = set()
        for f in self.state.facts[-18:]:
            if f.location_type not in (
                "sighting",
                "shrine",
                "bakery",
                "glade",
                "barn",
                "cellar",
                "shed",
                "archive",
                "lab",
                "clinic",
            ):
                continue
            ch = self.state.characters.get(f.subject_id)
            dest = self._resolve_fact_destination(f.location_type, f.ray)
            if not ch or ch.house_x <= 0 or not dest:
                continue
            key = (ch.char_id, round(dest[0]), round(dest[1]))
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            tx, ty = round(dest[0]), round(dest[1])
            hx, hy = round(ch.house_x), round(ch.house_y)
            arcade.draw_line(hx, hy, tx, ty, (*PALETTE["stamp_red"], 180), 2)
            arcade.draw_circle_filled(tx, ty, 6, PALETTE["stamp_red"])

        if self.state.known_cult_site_ray in (1, 2, 3):
            cult_pt = self._type_ray_points.get(("cult", self.state.known_cult_site_ray))
            if cult_pt:
                arcade.draw_circle_outline(
                    round(cult_pt[0]), round(cult_pt[1]), 22, PALETTE["stamp_red"], 3
                )
                arcade.draw_circle_outline(
                    round(cult_pt[0]), round(cult_pt[1]), 26, PALETTE["gold"], 2
                )

    def _build_static_bg(self) -> arcade.Texture | None:
        """Однократно рендерит статический фон карты в текстуру (PIL), чтобы не рисовать сотни линий каждый кадр."""
        try:
            img = build_map_background_image(
                map_data=self.map_data,
                objects=self.objects,
                house_resident_map=self.house_resident_map,
                proven_cult_ids=self.state.proven_cult_ids,
                screen_w=self.screen_w,
                screen_h=self.screen_h,
                palette=PALETTE,
            )
            if img is None:
                return None
            try:
                return arcade.Texture(img)
            except Exception:
                return arcade.load_texture(io.BytesIO(encode_png_bytes(img)))
        except Exception:
            return None

    def _draw_topographic_canvas(self) -> None:
        if not self._static_bg_tried:
            self._static_bg_tex = self._build_static_bg()
            self._static_bg_tried = True

        if self._static_bg_tex is not None:
            center_y = 40 + (self.screen_h - 110) / 2
            arcade.draw_texture_rect(
                self._static_bg_tex,
                arcade.XYWH(self.screen_w // 2, center_y, self.screen_w - 80, self.screen_h - 110),
            )
        else:
            # Резервная отрисовка без PIL (медленнее, но сохраняет вид)
            draw_dossier_panel(40, 40, self.screen_w - 80, self.screen_h - 110, title_bar=False)
            for gx in range(120, self.screen_w - 80, 110):
                arcade.draw_line(gx, 70, gx, self.screen_h - 90, (*PALETTE["paper_rule"], 80), 1)
            for gy in range(100, self.screen_h - 90, 90):
                arcade.draw_line(60, gy, self.screen_w - 60, gy, (*PALETTE["paper_rule"], 80), 1)
            river_pts = [
                (118, 560),
                (260, 510),
                (430, 445),
                (610, 385),
                (790, 310),
                (960, 235),
                (1140, 145),
            ]
            for i in range(len(river_pts) - 1):
                arcade.draw_line(
                    river_pts[i][0],
                    river_pts[i][1],
                    river_pts[i + 1][0],
                    river_pts[i + 1][1],
                    (116, 148, 156, 175),
                    5,
                )
            for cx_r, cy_r, rad in ((175, 475, 52), (640, 585, 58), (1075, 295, 54)):
                arcade.draw_ellipse_outline(
                    cx_r, cy_r, rad * 2, rad * 1.4, (*PALETTE["ink_soft"], 95), 1
                )
                arcade.draw_ellipse_outline(
                    cx_r, cy_r, rad * 2.8, rad * 1.9, (*PALETTE["ink_soft"], 65), 1
                )
            hq_raw = self.map_data.get("hq_pos", [640, 320])
            hq_x, hq_y = round(float(hq_raw[0])), round(float(hq_raw[1]))
            for tx, ty in ((175, 475), (640, 605), (1075, 295)):
                arcade.draw_line(hq_x, hq_y, tx, ty, (*PALETTE["ink_soft"], 110), 1)
            draw_star(hq_x, hq_y, 13, PALETTE["stamp_red"])
            arcade.draw_circle_outline(hq_x, hq_y, 16, PALETTE["ink"], 1)
            for o in self.objects:
                ox, oy = round(float(o.get("x", 0))), round(float(o.get("y", 0)))
                otype = resolve_map_symbol(o)
                if otype == "house":
                    res = self.house_resident_map.get(id(o))
                    col = PALETTE["ink"]
                    if res:
                        if res.player_tag == "cult" or res.char_id in self.state.proven_cult_ids:
                            col = PALETTE["stamp_red"]
                        elif res.cleared_by_alibi or res.player_tag == "cleared":
                            col = PALETTE["baize"]
                    arcade.draw_lrbt_rectangle_filled(ox - 8, ox + 8, oy - 8, oy + 8, col)
                    arcade.draw_lrbt_rectangle_outline(
                        ox - 8, ox + 8, oy - 8, oy + 8, PALETTE["paper"], 1
                    )
                elif otype == "station":
                    arcade.draw_lrbt_rectangle_filled(
                        ox - 12, ox + 12, oy - 12, oy + 12, (42, 68, 105)
                    )
                    arcade.draw_lrbt_rectangle_outline(
                        ox - 12, ox + 12, oy - 12, oy + 12, PALETTE["ink"], 2
                    )
                    arcade.draw_circle_filled(ox, oy, 4, (235, 200, 110))
                elif otype == "intel":
                    pts = [(ox, oy + 10), (ox + 10, oy), (ox, oy - 10), (ox - 10, oy)]
                    arcade.draw_polygon_filled(pts, (46, 98, 122))
                    arcade.draw_polygon_outline(pts, PALETTE["ink"], 1)
                elif otype == "moonshine":
                    arcade.draw_circle_filled(ox, oy, 8, PALETTE["gold"])
                    arcade.draw_circle_outline(ox, oy, 8, PALETTE["ink"], 1)
                elif otype == "cult":
                    pts = [(ox, oy + 11), (ox + 10, oy - 8), (ox - 10, oy - 8)]
                    arcade.draw_polygon_filled(pts, PALETTE["red_dim"])
                    arcade.draw_polygon_outline(pts, PALETTE["gold"], 1)

        for lbl in self._sector_labels:
            lbl.draw()
        for lbl in self._obj_labels:
            lbl.draw()
        self.map_title_lbl.draw()
        self.legend_lbl.draw()

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(
            0, self.screen_w, 0, self.screen_h, (*PALETTE["panel_dark"], 234)
        )
        if self.texture:
            arcade.draw_texture_rect(
                self.texture,
                arcade.XYWH(
                    self.screen_w // 2, self.screen_h // 2, self.screen_w - 40, self.screen_h - 40
                ),
            )
        else:
            self._draw_topographic_canvas()

        self._draw_recorded_tracks()
        self._draw_manual_links()
        ray_names = {
            1: "ЗАПАД (Капище в чаще)",
            2: "СЕВЕР (Потайная печь)",
            3: "ВОСТОК (Сгоревшая мельница)",
        }
        if self.state.known_cult_site_ray in ray_names:
            self.sector_lbl.text = (
                f"ОЧАГ ОБРЯДА ВЫЧИСЛЕН: {ray_names[self.state.known_cult_site_ray]}"
            )
        else:
            self.sector_lbl.text = "ОЧАГ ОБРЯДА НЕ ПОДТВЕРЖДЁН — СОПОСТАВЛЯЙТЕ ЛУЧИ"
        self.sector_lbl.draw()

        if self.hovered_obj:
            hx, hy = round(self.hovered_obj.get("x", 0)), round(self.hovered_obj.get("y", 0))
            arcade.draw_circle_outline(hx, hy, 20, PALETTE["red_dim"], 3)

            res_char = self.house_resident_map.get(id(self.hovered_obj))
            if res_char:
                status = (
                    "В КПЗ"
                    if res_char.in_kpz
                    else ("Выбыл" if not res_char.alive or res_char.exiled else res_char.profession)
                )
                title_str = f"{self.hovered_obj.get('label', 'Изба')} — {res_char.name} ({status})"
                desc_str = res_char.bio
            else:
                type_names = {
                    "intel": "Объект интеллигенции",
                    "moonshine": "Точка самогонщиков",
                    "cult": "Подозрительный сектор",
                    "station": "Участок / Дежурка",
                }
                otype_lbl = type_names.get(resolve_map_symbol(self.hovered_obj), "Объект")
                title_str = f"{self.hovered_obj.get('label', 'Объект')} ({otype_lbl})"
                desc_str = self.hovered_obj.get(
                    "desc",
                    f"Сектор {self.hovered_obj.get('ray', '?')}. Назначьте сюда сыщиков по рации для перехвата улик и следов.",
                )

            bw = 580
            self.tip_title.width = bw - 28
            self.tip_title.text = title_str
            self.tip_desc.width = bw - 28
            self.tip_desc.text = desc_str
            desc_h = self.tip_desc.measure_rendered_height()
            bh = max(136, min(250, 62 + desc_h))

            bx = round(min(self.screen_w - bw - 30, max(30, hx - bw // 2)))
            by = hy + 28 if hy < self.screen_h - (bh + 50) else hy - bh - 22
            by = round(max(30, min(by, self.screen_h - bh - 30)))

            draw_dossier_panel(bx, by, bw, bh, title_bar=True, ruled=True)
            self.tip_title.x, self.tip_title.y = bx + 14, by + bh - 18
            self.tip_title.draw()

            self.tip_desc.x, self.tip_desc.y = bx + 14, by + bh - 44
            self.tip_desc.draw()

        self.tracks_btn.draw()
        self.close_btn.draw()
        self.tooltip.draw()
