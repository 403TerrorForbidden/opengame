"""Топографическая карта совхоза «Заря-12» с векторной легендой и режимом связей."""

from __future__ import annotations

import io
import math
from typing import TYPE_CHECKING

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from core.gender import gender_form
from core.content.config_defaults import DEFAULT_VILLAGE_OBJECTS
from core.entities import GameState
from data.config_loader import get_ui_layout_section
from data.map_canvas import build_map_background_image, encode_png_bytes, resolve_map_symbol
from ui import map_links
from ui.crisp_text import measure_text_width
from ui.kit.segmented import SegmentedControl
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
    draw_icon_circle,
    draw_icon_diamond,
    draw_icon_square,
    draw_icon_triangle,
    draw_star,
    draw_texture_safe,
)

if TYPE_CHECKING:
    from ui.texture_loader import TextureLoader


class MapOverlay:
    """Топографическая карта совхоза: актуальные цвета домов, векторная легенда и связи дела."""

    def __init__(
        self,
        map_texture,
        map_data: dict,
        state: GameState,
        screen_w: int,
        screen_h: int,
        loader: "TextureLoader | None" = None,
    ):
        self.texture = map_texture
        self.loader = loader
        self.map_data = map_data if isinstance(map_data, dict) else {}
        objs = self.map_data.get("objects")
        self.objects: list[dict] = list(objs) if objs else list(DEFAULT_VILLAGE_OBJECTS)
        self.state = state
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.hovered_obj: dict | None = None
        self.tooltip = HoverTooltip(screen_w, screen_h)

        lay = get_ui_layout_section("map_overlay")
        cb = lay.get("close_btn", [screen_w - 156, screen_h - 54, 130, 36])
        mt_pos = lay.get("map_title_pos", [62, screen_h - 90])
        lg_pos = lay.get("legend_pos", [screen_w // 2, 54])

        self.close_btn = UIButton(
            int(cb[0]),
            int(cb[1]),
            int(cb[2]),
            int(cb[3]),
            "Закрыть",
            "close",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.mode_ctrl = SegmentedControl(
            26,
            screen_h - 54,
            268,
            36,
            [("inspect", "Осмотр карты"), ("links", "Связи дела")],
            "inspect",
            dark=True,
            font_size=12,
        )
        self.links_btn = UIButton(
            26, screen_h - 54, 230, 36, "Связи дела: выключены", "toggle_links", font_size=12
        )
        self.links_btn.visible = False

        self.link_mode = False
        self._link_from: str | None = None
        self._hover_link_idx: int = -1
        self._mouse_pos: tuple[float, float] = (0.0, 0.0)
        self._dragging_link = False
        self.clear_links_btn = UIButton(
            screen_w - 204,
            72,
            152,
            30,
            "Очистить связи",
            "clear_links",
            bg_color=PALETTE["paper_aged"],
            hover_color=PALETTE["paper_soft"],
            border_color=PALETTE["red_dim"],
            text_color=PALETTE["red_dim"],
            font_size=12,
            font_name=FONT_BOOK,
        )
        self.clear_links_btn.visible = False
        self.link_hint_lbl = CrispText(
            "",
            screen_w // 2,
            87,
            PALETTE["paper"],
            12,
            width=max(240, screen_w - 430),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )
        self.sector_lbl = CrispText(
            "",
            312,
            screen_h - 36,
            PALETTE["amber_dial"],
            13,
            width=max(160, screen_w - 490),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.map_title_lbl = CrispText(
            "Схема совхоза «Заря-12»",
            int(mt_pos[0]),
            int(mt_pos[1]),
            PALETTE["red_dim"],
            14,
            width=480,
            bold=True,
            font_name=FONT_HEADER,
        )

        # Векторная легенда без Unicode-значков
        self._legend_y = int(lg_pos[1])
        self._legend_entries: list[tuple[str, str, tuple, CrispText]] = []
        raw_legend = [
            ("house", "Изба жителя", PALETTE["ink"]),
            ("intel", "Интеллигенция", (46, 98, 122)),
            ("moonshine", "Артель", PALETTE["gold"]),
            ("cult", "Сектор обряда", PALETTE["red_dim"]),
            ("hq", "Пост милиции", PALETTE["stamp_red"]),
        ]
        gap_item = 26
        icon_pad = 18
        widths = [
            icon_pad + measure_text_width(label, font_name=FONT_BOOK, font_size=12, bold=True)
            for _kind, label, _col in raw_legend
        ]
        total_w = sum(widths) + gap_item * (len(raw_legend) - 1)
        cur_x = screen_w * 0.5 - total_w * 0.5
        for (kind, label, col), item_w in zip(raw_legend, widths):
            txt = CrispText(
                label,
                cur_x + icon_pad,
                self._legend_y,
                PALETTE["ink_soft"],
                12,
                anchor_x="left",
                anchor_y="center",
                bold=True,
                font_name=FONT_BOOK,
            )
            self._legend_entries.append((kind, label, col, txt))
            cur_x += item_w + gap_item

        # Совместимый атрибут (текст без Unicode-глифов)
        self.legend_lbl = CrispText(
            "Изба жителя   ·   Интеллигенция   ·   Артель   ·   Сектор обряда   ·   Пост милиции",
            screen_w // 2,
            self._legend_y,
            PALETTE["ink_soft"],
            12,
            width=max(240, screen_w - 140),
            anchor_x="center",
            bold=True,
            font_name=FONT_BOOK,
        )

        self.tip_title = CrispText(
            "", 0, 0, PALETTE["red_dim"], 14, width=420, bold=True, font_name=FONT_HEADER
        )
        self.tip_desc = CrispText(
            "",
            0,
            0,
            PALETTE["ink"],
            13,
            multiline=True,
            max_lines=6,
            width=420,
            anchor_y="top",
            font_name=FONT_BODY,
        )

        self.house_resident_map = {}
        house_objs = [o for o in self.objects if o.get("type") == "house"]
        unassigned = list(self.state.characters.values())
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

        self._type_ray_points: dict[tuple[str, int], tuple[float, float]] = {}
        self._node_points: dict[str, tuple[float, float]] = {}
        for o in self.objects:
            ox, oy = float(o.get("x", 0)), float(o.get("y", 0))
            self._node_points[map_links.node_id(o)] = (ox, oy)
            otype = o.get("type", "")
            oray = o.get("ray")
            if otype and oray in (1, 2, 3):
                self._type_ray_points[(otype, int(oray))] = (ox, oy)
                symbol = resolve_map_symbol(o)
                if symbol != otype:
                    self._type_ray_points[(symbol, int(oray))] = (ox, oy)

        self._obj_labels: list[CrispText] = []
        for o in self.objects:
            ox, oy = round(float(o.get("x", 0))), round(float(o.get("y", 0)))
            res = self.house_resident_map.get(id(o))
            short_txt = res.name.split()[-1] if res is not None else o.get("label", "").split("(")[0].strip()
            self._obj_labels.append(
                CrispText(
                    short_txt,
                    ox,
                    oy - 19,
                    PALETTE["ink"],
                    12,
                    width=138,
                    anchor_x="center",
                    bold=True,
                    font_name=FONT_BOOK,
                )
            )

        # Адаптивные подписи сторон света
        sec_y = round(screen_h - max(108, screen_h * 0.165))
        sec_pad = round(max(120, screen_w * 0.165))
        self._sector_labels = [
            CrispText("Запад", sec_pad, sec_y, PALETTE["ink_soft"], 12, anchor_x="center", bold=True, font_name=FONT_MONO),
            CrispText("Север", screen_w // 2, sec_y, PALETTE["ink_soft"], 12, anchor_x="center", bold=True, font_name=FONT_MONO),
            CrispText("Восток", screen_w - sec_pad, sec_y, PALETTE["ink_soft"], 12, anchor_x="center", bold=True, font_name=FONT_MONO),
        ]

        self._static_bg_tex = None
        self._bg_state_sig: tuple | None = None
        self._bg_img_future = None
        self._bg_future_sig: tuple | None = None

    def _compute_bg_sig(self) -> tuple:
        proven = tuple(sorted(getattr(self.state, "proven_cult_ids", ()) or ()))
        tags = tuple(
            sorted(
                (c.char_id, getattr(c, "player_tag", ""), bool(getattr(c, "cleared_by_alibi", False)))
                for c in self.state.characters.values()
            )
        )
        return (proven, tags, getattr(self.state, "known_cult_site_ray", None))

    def _set_link_mode(self, enabled: bool) -> None:
        self.link_mode = bool(enabled)
        self._link_from = None
        self._dragging_link = False
        self._hover_link_idx = -1
        self.mode_ctrl.set_selected("links" if self.link_mode else "inspect")
        self.links_btn.set_label(
            "Связи дела: включены" if self.link_mode else "Связи дела: выключены"
        )
        self._sync_clear_links_btn()

    def _sync_clear_links_btn(self) -> None:
        links = getattr(self.state, "manual_map_links", None) or []
        self.clear_links_btn.visible = bool(self.link_mode and links)

    def on_mouse_motion(self, x: float, y: float) -> None:
        self._mouse_pos = (float(x), float(y))
        self.close_btn.on_mouse_motion(x, y)
        self.mode_ctrl.on_mouse_motion(x, y)
        self._sync_clear_links_btn()
        self.clear_links_btn.on_mouse_motion(x, y)
        self.hovered_obj = None
        for obj in reversed(self.objects):
            if math.hypot(obj.get("x", 0) - x, obj.get("y", 0) - y) <= 24:
                self.hovered_obj = obj
                break
        self._hover_link_idx = (
            map_links.hit_link(self.state.manual_map_links, self._node_points, x, y)
            if self.link_mode and not self._dragging_link
            else -1
        )
        self.tooltip.update_from_items([self.close_btn, self.clear_links_btn], x, y)

    def on_mouse_press(self, x: float, y: float, button: int = 1) -> bool:
        self._mouse_pos = (float(x), float(y))
        # Правая кнопка мыши отменяет начатую связь
        if button == 3:
            if self.link_mode:
                self._link_from = None
                self._dragging_link = False
            return False
        mode = self.mode_ctrl.hit_test(x, y)
        if mode is not None:
            self._set_link_mode(mode == "links")
            return False
        self._sync_clear_links_btn()
        if self.clear_links_btn.contains(x, y):
            self.state.manual_map_links.clear()
            self._link_from = None
            self._dragging_link = False
            self._hover_link_idx = -1
            self._sync_clear_links_btn()
            return False
        if self.close_btn.contains(x, y):
            return True
        if self.link_mode:
            self._handle_link_press(x, y)
            return False
        return False

    def on_mouse_release(self, x: float, y: float, button: int = 1) -> None:
        self._mouse_pos = (float(x), float(y))
        if button != 1 or not self.link_mode or not self._dragging_link:
            self._dragging_link = False
            return
        origin = self._link_from
        self._dragging_link = False
        if origin is None:
            return
        nid = map_links.hit_node(self._node_points, x, y)
        if nid is not None and nid != origin:
            map_links.add_link(self.state.manual_map_links, origin, nid)
            self._link_from = None
            self._sync_clear_links_btn()
        elif nid is None:
            self._link_from = None
        # Если отпустили на том же объекте — оставляем выделенным для click-click

    def _handle_link_press(self, x: float, y: float) -> bool:
        links = self.state.manual_map_links
        nid = map_links.hit_node(self._node_points, x, y)
        if nid is not None:
            if self._link_from is None:
                self._link_from = nid
                self._dragging_link = True
                return True
            if self._link_from == nid:
                self._link_from = None
                self._dragging_link = False
                return True
            map_links.add_link(links, self._link_from, nid)
            self._link_from = None
            self._dragging_link = False
            self._sync_clear_links_btn()
            return True
        idx = map_links.hit_link(links, self._node_points, x, y)
        if idx >= 0:
            map_links.remove_link(links, idx)
            self._link_from = None
            self._dragging_link = False
            self._hover_link_idx = -1
            self._sync_clear_links_btn()
            return True
        self._link_from = None
        self._dragging_link = False
        return False

    def _handle_link_click(self, x: float, y: float) -> bool:
        return self._handle_link_press(x, y)

    def _draw_arrowhead(self, ax: float, ay: float, bx: float, by: float, color: tuple) -> None:
        if arcade is None:
            return
        ang = math.atan2(by - ay, bx - ax)
        back = ang + math.pi
        p2 = (bx + 11 * math.cos(back - 0.45), by + 11 * math.sin(back - 0.45))
        p3 = (bx + 11 * math.cos(back + 0.45), by + 11 * math.sin(back + 0.45))
        arcade.draw_polygon_filled([(bx, by), p2, p3], color)

    def _draw_legend(self) -> None:
        for kind, _label, col, txt in self._legend_entries:
            ix = txt.x - 10
            iy = self._legend_y
            if kind == "house":
                draw_icon_square(ix, iy, 5, col)
            elif kind == "intel":
                draw_icon_diamond(ix, iy, 6, col)
            elif kind == "moonshine":
                draw_icon_circle(ix, iy, 5, col)
            elif kind == "cult":
                draw_icon_triangle(ix, iy, 6, col)
            else:
                draw_star(ix, iy, 7, col)
            txt.draw()

    def _draw_dashed_line(
        self, ax: float, ay: float, bx: float, by: float, color: tuple, width: int = 2
    ) -> None:
        if arcade is None:
            return
        dist = math.hypot(bx - ax, by - ay)
        if dist < 4.0:
            return
        dx, dy = (bx - ax) / dist, (by - ay) / dist
        dash, gap = 9.0, 6.0
        pos = 0.0
        while pos < dist:
            end = min(dist, pos + dash)
            arcade.draw_line(
                round(ax + dx * pos),
                round(ay + dy * pos),
                round(ax + dx * end),
                round(ay + dy * end),
                color,
                width,
            )
            pos += dash + gap

    def _draw_manual_links(self) -> None:
        if arcade is None:
            return
        links = self.state.manual_map_links
        ink_link = (32, 54, 92, 245)
        for i, pair in enumerate(links):
            a = self._node_points.get(pair[0])
            b = self._node_points.get(pair[1])
            if a is None or b is None:
                continue
            ax, ay = round(a[0]), round(a[1])
            bx, by = round(b[0]), round(b[1])
            is_hov = i == self._hover_link_idx
            col = (*PALETTE["stamp_red"], 255) if is_hov else ink_link
            width = 4 if is_hov else 3
            ang = math.atan2(by - ay, bx - ax)
            end_x = round(bx - 10 * math.cos(ang))
            end_y = round(by - 10 * math.sin(ang))
            arcade.draw_line(ax, ay, end_x, end_y, col, width)
            self._draw_arrowhead(ax, ay, bx, by, col)

        if self.link_mode:
            if self._link_from:
                p = self._node_points.get(self._link_from)
                if p:
                    px, py = round(p[0]), round(p[1])
                    mx, my = round(self._mouse_pos[0]), round(self._mouse_pos[1])
                    arcade.draw_circle_outline(px, py, 24, (250, 246, 236, 225), 2)
                    arcade.draw_circle_outline(px, py, 22, PALETTE["stamp_red"], 3)
                    if math.hypot(mx - px, my - py) > 14:
                        self._draw_dashed_line(px, py, mx, my, (*PALETTE["stamp_red"], 235), 2)
                        arcade.draw_circle_filled(mx, my, 4, PALETTE["stamp_red"])

            if self._link_from:
                hint_txt = "Отпустите или нажмите на второй объект. Правый клик отменяет выбор."
            else:
                hint_txt = (
                    "Перетяните от одного объекта к другому или нажмите на оба. Клик по стрелке убирает её."
                )
            self.link_hint_lbl.text = hint_txt
            tw = measure_text_width(hint_txt, FONT_BOOK, 12, bold=True)
            rib_w = min(self.screen_w - 420, max(280, round(tw + 32)))
            rib_cx = self.screen_w // 2
            rib_y = 87
            arcade.draw_lrbt_rectangle_filled(
                rib_cx - rib_w // 2,
                rib_cx + rib_w // 2,
                rib_y - 14,
                rib_y + 14,
                (30, 26, 22, 232),
            )
            arcade.draw_lrbt_rectangle_outline(
                rib_cx - rib_w // 2,
                rib_cx + rib_w // 2,
                rib_y - 14,
                rib_y + 14,
                PALETTE["gold"],
                1,
            )
            self.link_hint_lbl.width = max(220, rib_w - 20)
            self.link_hint_lbl.x = rib_cx
            self.link_hint_lbl.y = rib_y
            self.link_hint_lbl.draw()

    def _draw_house_tag_overlays(self) -> None:
        if arcade is None:
            return
        for o in self.objects:
            if resolve_map_symbol(o) != "house":
                continue
            res = self.house_resident_map.get(id(o))
            if not res:
                continue
            ox, oy = round(float(o.get("x", 0))), round(float(o.get("y", 0)))
            if res.char_id in self.state.proven_cult_ids or res.player_tag == "cult":
                col = PALETTE["stamp_red"]
            elif res.player_tag == "suspect":
                col = PALETTE["warn_amber"]
            elif res.cleared_by_alibi or res.player_tag == "cleared":
                col = PALETTE["ok_green"]
            else:
                continue
            arcade.draw_lrbt_rectangle_outline(ox - 11, ox + 11, oy - 11, oy + 11, col, 2)

    def _draw_cult_site_mark(self) -> None:
        if arcade is None:
            return
        if self.state.known_cult_site_ray in (1, 2, 3):
            cult_pt = self._type_ray_points.get(("cult", self.state.known_cult_site_ray))
            if cult_pt:
                arcade.draw_circle_outline(round(cult_pt[0]), round(cult_pt[1]), 22, PALETTE["stamp_red"], 3)
                arcade.draw_circle_outline(round(cult_pt[0]), round(cult_pt[1]), 26, PALETTE["gold"], 2)

    def _build_static_bg_image(self, proven_cult_ids: set[str]):
        try:
            return build_map_background_image(
                map_data=self.map_data,
                objects=self.objects,
                house_resident_map=self.house_resident_map,
                proven_cult_ids=proven_cult_ids,
                screen_w=self.screen_w,
                screen_h=self.screen_h,
                palette=PALETTE,
            )
        except Exception:
            return None

    def _refresh_static_bg_if_needed(self) -> None:
        if arcade is None:
            return
        sig = self._compute_bg_sig()
        if sig == self._bg_state_sig and self._static_bg_tex is not None:
            return
        if self._bg_img_future is not None:
            if not self._bg_img_future.done():
                return
            try:
                img = self._bg_img_future.result()
            except Exception:
                img = None
            fsig = self._bg_future_sig
            self._bg_img_future = None
            if img is not None:
                try:
                    self._static_bg_tex = arcade.Texture(img)
                except Exception:
                    self._static_bg_tex = arcade.load_texture(io.BytesIO(encode_png_bytes(img)))
                self._bg_state_sig = fsig
            return
        proven_set = set(getattr(self.state, "proven_cult_ids", ()) or ())
        if self.loader is not None and hasattr(self.loader, "source"):
            try:
                self._bg_future_sig = sig
                self._bg_img_future = self.loader.source.submit(
                    self._build_static_bg_image, proven_set
                )
                return
            except Exception:
                pass
        img = self._build_static_bg_image(proven_set)
        if img is not None:
            try:
                self._static_bg_tex = arcade.Texture(img)
            except Exception:
                self._static_bg_tex = arcade.load_texture(io.BytesIO(encode_png_bytes(img)))
            self._bg_state_sig = sig

    def _draw_topographic_canvas(self) -> None:
        self._refresh_static_bg_if_needed()
        if self._static_bg_tex is not None:
            center_y = 40 + (self.screen_h - 110) / 2
            draw_texture_safe(
                self._static_bg_tex,
                self.screen_w // 2,
                center_y,
                self.screen_w - 80,
                self.screen_h - 110,
            )
        else:
            draw_dossier_panel(40, 40, self.screen_w - 80, self.screen_h - 110, title_bar=False)
            hq_raw = self.map_data.get("hq_pos", [self.screen_w // 2, self.screen_h // 2 - 40])
            hq_x, hq_y = round(float(hq_raw[0])), round(float(hq_raw[1]))
            draw_star(hq_x, hq_y, 13, PALETTE["stamp_red"])
            for o in self.objects:
                ox, oy = round(float(o.get("x", 0))), round(float(o.get("y", 0)))
                otype = resolve_map_symbol(o)
                if otype == "house":
                    draw_icon_square(ox, oy, 8, PALETTE["ink"])
                elif otype == "station":
                    draw_icon_square(ox, oy, 11, (42, 68, 105))
                elif otype == "intel":
                    draw_icon_diamond(ox, oy, 9, (46, 98, 122))
                elif otype == "moonshine":
                    draw_icon_circle(ox, oy, 8, PALETTE["gold"])
                elif otype == "cult":
                    draw_icon_triangle(ox, oy, 10, PALETTE["red_dim"])

        self._draw_house_tag_overlays()
        for lbl in self._sector_labels:
            lbl.draw()
        for lbl in self._obj_labels:
            lbl.draw()
        self.map_title_lbl.draw()
        self._draw_legend()

    def draw(self) -> None:
        if arcade is None:
            return
        arcade.draw_lrbt_rectangle_filled(
            0, self.screen_w, 0, self.screen_h, (*PALETTE["panel_dark"], 234)
        )
        if self.texture:
            draw_texture_safe(
                self.texture,
                self.screen_w // 2,
                self.screen_h // 2,
                self.screen_w - 40,
                self.screen_h - 40,
            )
            self._draw_house_tag_overlays()
        else:
            self._draw_topographic_canvas()

        self._draw_cult_site_mark()
        self._draw_manual_links()
        ray_names = {
            1: "Запад (Капище в чаще)",
            2: "Север (Потайная печь)",
            3: "Восток (Сгоревшая мельница)",
        }
        if self.state.known_cult_site_ray in ray_names:
            self.sector_lbl.text = f"Очаг обряда: {ray_names[self.state.known_cult_site_ray]}"
        else:
            self.sector_lbl.text = "Очаг обряда не подтверждён"
        self.sector_lbl.draw()

        if self.hovered_obj:
            hx, hy = round(self.hovered_obj.get("x", 0)), round(self.hovered_obj.get("y", 0))
            arcade.draw_circle_outline(hx, hy, 20, PALETTE["red_dim"], 3)
            res_char = self.house_resident_map.get(id(self.hovered_obj))
            if res_char:
                status = (
                    "в КПЗ"
                    if res_char.in_kpz
                    else (
                        gender_form(res_char, "выбыл", "выбыла")
                        if not res_char.alive or res_char.exiled
                        else res_char.profession
                    )
                )
                title_str = f"{res_char.name} ({status})"
                desc_str = res_char.bio
            else:
                title_str = self.hovered_obj.get("label", "Объект")
                desc_str = self.hovered_obj.get("desc", f"Сектор {self.hovered_obj.get('ray', '?')}.")

            bw = 508 if (res_char and self.loader is not None) else 456
            text_pad = 118 if (res_char and self.loader is not None) else 36
            self.tip_title.width = bw - text_pad
            self.tip_title.text = title_str
            self.tip_desc.width = bw - text_pad
            self.tip_desc.text = desc_str
            desc_h = int(self.tip_desc.measure_rendered_height())
            bh = max(132, min(244, 70 + desc_h))

            bx = round(min(self.screen_w - bw - 30, max(30, hx - bw // 2)))
            by = hy + 28 if hy < self.screen_h - (bh + 50) else hy - bh - 22
            by = round(max(30, min(by, self.screen_h - bh - 30)))

            draw_dossier_panel(bx, by, bw, bh, title_bar=True, ruled=False)
            tx = bx + 18
            if res_char and self.loader is not None:
                ptex = self.loader.get_character_texture(res_char.char_id, "neutral")
                if ptex is not None:
                    draw_texture_safe(ptex, bx + 50, by + bh - 84, 68, 86)
                tx = bx + 98
            self.tip_title.x, self.tip_title.y = tx, by + bh - 20
            self.tip_title.draw()
            self.tip_desc.x, self.tip_desc.y = tx, by + bh - 48
            self.tip_desc.draw()

        self._sync_clear_links_btn()
        self.clear_links_btn.draw()
        self.mode_ctrl.draw()
        self.close_btn.draw()
        self.tooltip.draw()
