"""Сцена дежурного окна и оперстола с альфа-контурной подсветкой и аккуратными ярлыками предметов."""

from __future__ import annotations

from collections.abc import Callable

import arcade

from core.content.config_defaults import DEFAULT_DESK_LAYOUT
from data.config_loader import get_game_config, resolve_desk_prop_path
from data.repositories import SceneRepository
from ui.crisp_text import CrispText
from ui.texture_loader import TextureLoader
from ui.widgets.palette import FONT_BOOK, PALETTE

_SCR = get_game_config().get("screen", {})
SCREEN_WIDTH = int(_SCR.get("width", 1280))
SCREEN_HEIGHT = int(_SCR.get("height", 720))

_HOVER_OUTLINE_COLOR = (232, 178, 84, 235)
_HOVER_OUTLINE_WIDTH = 4
_REVOLVER_SLOT_OUTLINE_COLOR = (*PALETTE["warn_amber"], 220)
_REVOLVER_SLOT_OUTLINE_WIDTH = 3
_GUN_PROP_NAMES = {"revolver", "gun"}

_PROP_DISPLAY_NAMES = {
    "phone": "Телефон · Вызов [T]",
    "notebook": "Дело № 14/86 [N]",
    "book": "Дело № 14/86 [N]",
    "map": "Карта посёлка [M]",
    "map_final": "Карта посёлка [M]",
    "revolver": "Табельный наган",
    "gun": "Табельный наган",
    "bullets": "Патроны",
    "ammo": "Патроны",
    "anonymous_note": "Записка",
}


class DutyDeskScene:
    """Управляет спрайтами окошка, анимацией выезда жителя и предметами стола."""

    def __init__(
        self,
        repo: SceneRepository,
        loader: TextureLoader,
        initial_bullets: int = 3,
        deferred: bool = False,
    ):
        self.repo = repo
        self.loader = loader
        self.win_cfg = repo.get_window_layout()
        raw_desk = dict(repo.get_desk_layout() or DEFAULT_DESK_LAYOUT)

        aliases = {
            "desk_bg": "desk",
            "notebook": "book",
            "revolver": "gun",
        }
        self.desk_cfg = {}
        for k, v in raw_desk.items():
            if k in aliases and aliases[k] in raw_desk:
                continue
            self.desk_cfg[k] = v

        has_ammo_prop = any(
            isinstance(v, dict)
            and not str(k).startswith("_")
            and ("bullet" in k.lower() or "ammo" in k.lower())
            for k, v in self.desk_cfg.items()
        )
        if not has_ammo_prop:
            self.desk_cfg["bullets"] = dict(DEFAULT_DESK_LAYOUT["bullets"])

        cam_cfg = self.win_cfg.get("desk_camera", {})
        self.desk_offset_y = float(cam_cfg.get("desk_offset_y", -820.0))
        self.slide_speed = float(cam_cfg.get("slide_speed", 7.5))
        self.char_sprites = arcade.SpriteList()
        self.window_sprites = arcade.SpriteList()
        self.desk_sprites = arcade.SpriteList()
        self.interactive_props: list[tuple[str, arcade.Sprite]] = []
        self.note_sprite: arcade.Sprite | None = None
        self._revolver_sprites: list[arcade.Sprite] = []
        self._revolver_slot_outlines = arcade.SpriteList()
        self._revolver_drawn = False

        self._bullets_count = max(0, int(initial_bullets))
        self._bullets_sprite: arcade.Sprite | None = None

        c_cfg = self.win_cfg.get("character", {})
        self.char_x = float(c_cfg.get("x", SCREEN_WIDTH // 2))
        self.char_target_y = float(c_cfg.get("target_y", 395.0))
        self.char_hidden_y = float(c_cfg.get("hidden_y", -300.0))
        self.char_scale = float(c_cfg.get("scale", 0.80))

        self.visitor_cur_y = self.char_hidden_y
        self.visitor_goal_y = self.char_hidden_y

        blank_tex = arcade.make_soft_square_texture(4, (0, 0, 0, 0), outer_alpha=0)
        self.visitor_sprite = arcade.Sprite(blank_tex)
        self.visitor_sprite.center_x = self.char_x
        self.visitor_sprite.center_y = self.char_hidden_y
        self.visitor_sprite.visible = False
        self.char_sprites.append(self.visitor_sprite)

        self.hovered_prop: str | None = None
        self.hovered_sprite: arcade.Sprite | None = None
        self._hover_outline_list = arcade.SpriteList()
        self._hover_outline_sprite = arcade.Sprite(blank_tex)
        self._hover_outline_list.append(self._hover_outline_sprite)
        self._hover_tag_txt = CrispText(
            "",
            0,
            0,
            PALETTE["ink"],
            12,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )

        self._ready = False
        self._warm_steps: list[Callable[[], None]] = [
            self._setup_window,
            self._setup_desk,
            self._warm_hover_outlines,
        ]
        if not deferred:
            self._finish_warm()

    @property
    def is_ready(self) -> bool:
        return self._ready

    def _finish_warm(self) -> None:
        while self._warm_steps:
            self._warm_steps.pop(0)()
        self._ready = True

    def warm_step(self) -> bool:
        if self._warm_steps:
            self._warm_steps.pop(0)()
        if not self._warm_steps:
            self._ready = True
        return self._ready

    def _setup_window(self) -> None:
        win_tex = self.loader.get_texture(
            "props_ready/TIcket_WIndow_209.png"
        ) or self.loader.get_first_prop_texture("props_ready")
        if not win_tex:
            win_tex = self.loader.make_window_fallback_texture(SCREEN_WIDTH, SCREEN_HEIGHT)
            w_sp = arcade.Sprite(win_tex)
            w_sp.center_x = SCREEN_WIDTH // 2
            w_sp.center_y = SCREEN_HEIGHT // 2
            self.window_sprites.append(w_sp)
            return

        w_sp = arcade.Sprite(win_tex)
        w_info = self.win_cfg.get("window", {})
        base_scale = SCREEN_WIDTH / max(1, w_sp.width)

        zoom = float(w_info.get("zoom", 1.12))
        stretch = float(w_info.get("stretch_x", 1.00))
        w_sp.center_x = float(w_info.get("x", SCREEN_WIDTH // 2))
        w_sp.center_y = float(w_info.get("y", SCREEN_HEIGHT // 2 + 50))

        w_sp.scale_x = base_scale * zoom * stretch
        w_sp.scale_y = base_scale * zoom
        self.window_sprites.append(w_sp)

    @staticmethod
    def _overlaps_any(
        cx: float,
        cy: float,
        hw: float,
        hh: float,
        occupied: list[tuple[float, float, float, float]],
        margin: float = 18.0,
    ) -> bool:
        x0, x1 = cx - hw - margin, cx + hw + margin
        y0, y1 = cy - hh - margin, cy + hh + margin
        for ox0, ox1, oy0, oy1 in occupied:
            if not (x1 < ox0 or x0 > ox1 or y1 < oy0 or y0 > oy1):
                return True
        return False

    def _find_clear_bullets_pos(
        self,
        pref_x: float,
        pref_y: float,
        sp: arcade.Sprite,
        occupied: list[tuple[float, float, float, float]],
    ) -> tuple[float, float]:
        hw = max(48.0, sp.width * 0.5)
        hh = max(36.0, sp.height * 0.5)
        desk_meta = getattr(self, "desk_cfg", {}).get("_meta", {})
        dz = desk_meta.get("drawer_handle_zone", [1150.0, 1300.0, 220.0, 440.0])
        sb = desk_meta.get("bullet_safe_bounds", [26.0, 1140.0, 72.0, 570.0])
        reserved = list(occupied) + [(float(dz[0]), float(dz[1]), float(dz[2]), float(dz[3]))]

        candidates: list[tuple[float, float]] = [(pref_x, pref_y)]
        raw_cands = desk_meta.get("bullet_candidates")
        if isinstance(raw_cands, list) and raw_cands:
            for pair in raw_cands:
                if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                    candidates.append((float(pair[0]), float(pair[1])))
        else:
            for gy in (165.0, 215.0, 485.0, 145.0, 390.0):
                for gx in (1040.0, 960.0, 1085.0, 480.0, 745.0, 165.0, 560.0):
                    candidates.append((gx, gy))

        min_x = hw + float(sb[0])
        max_x = float(sb[1]) - hw
        min_y = hh + float(sb[2])
        max_y = float(sb[3]) - hh

        for cx, cy in candidates:
            cx_c = max(min_x, min(max_x, cx))
            cy_c = max(min_y, min(max_y, cy))
            if not self._overlaps_any(cx_c, cy_c, hw, hh, reserved, margin=18.0):
                return cx_c, cy_c

        for cx, cy in candidates:
            cx_c = max(min_x, min(max_x, cx))
            cy_c = max(min_y, min(max_y, cy))
            if not self._overlaps_any(cx_c, cy_c, hw, hh, reserved, margin=4.0):
                return cx_c, cy_c
        return pref_x, pref_y

    def _resolve_prop_texture(self, name: str, rel_file: str):
        tex = self.loader.get_texture(rel_file) if rel_file else None
        if tex is not None:
            return tex
        tex = self.loader.get_texture(f"desk_ready/{name}.png")
        if tex is not None:
            return tex
        resolved = resolve_desk_prop_path(self.loader.asset_dir, name, rel_file=rel_file)
        if resolved is not None:
            try:
                rel_posix = resolved.relative_to(self.loader.asset_dir).as_posix()
                return self.loader.get_texture(rel_posix)
            except ValueError:
                return None
        return None

    def _outline_cache_id(self, name: str, sp: arcade.Sprite) -> str:
        return f"desk:{name}:{id(sp.texture)}"

    def _warm_hover_outline(self, name: str, sp: arcade.Sprite) -> None:
        if sp.texture is None:
            return
        self.loader.request_contour_highlight_texture(
            sp.texture,
            self._outline_cache_id(name, sp),
            color=_HOVER_OUTLINE_COLOR,
            width=_HOVER_OUTLINE_WIDTH,
        )

    def _warm_hover_outlines(self) -> None:
        for name, sp in self.interactive_props:
            self._warm_hover_outline(name, sp)

    @staticmethod
    def _is_revolver_prop(name: str) -> bool:
        return name.lower() in _GUN_PROP_NAMES

    def _sync_revolver_slot_outlines(self) -> None:
        for sp, outline in zip(self._revolver_sprites, self._revolver_slot_outlines):
            sp.visible = not self._revolver_drawn
            if not self._revolver_drawn:
                outline.visible = False
                continue
            if sp.texture is None:
                outline.visible = False
                continue
            cache_id = f"desk:revolver_slot:{id(sp)}"
            self.loader.request_contour_highlight_texture(
                sp.texture,
                cache_id,
                color=_REVOLVER_SLOT_OUTLINE_COLOR,
                width=_REVOLVER_SLOT_OUTLINE_WIDTH,
            )
            outline_tex = self.loader.get_cached_contour(
                cache_id,
                color=_REVOLVER_SLOT_OUTLINE_COLOR,
                width=_REVOLVER_SLOT_OUTLINE_WIDTH,
            )
            if outline_tex is None:
                outline.visible = False
                continue
            outline.texture = outline_tex
            outline.center_x = sp.center_x
            outline.center_y = sp.center_y
            outline.scale_x = sp.scale_x
            outline.scale_y = sp.scale_y
            outline.angle = sp.angle
            outline.visible = True

    def set_revolver_drawn(self, drawn: bool) -> None:
        drawn = bool(drawn)
        if self._revolver_drawn == drawn:
            return
        self._revolver_drawn = drawn
        if (
            drawn
            and self.hovered_prop is not None
            and self._is_revolver_prop(self.hovered_prop)
        ):
            self.hovered_prop = None
            self.hovered_sprite = None
        self._sync_revolver_slot_outlines()

    def _setup_desk(self) -> None:
        def _z_key(kv):
            _, val = kv
            return val.get("z_index", 1) if isinstance(val, dict) else 1

        labels = {
            "desk_bg": "",
            "desk": "",
            "phone": "ТЕЛЕФОН\nДЕЖУРНОГО",
            "notebook": "ЖУРНАЛ\nУЧЁТА",
            "book": "ЖУРНАЛ\nУЧЁТА",
            "map": "КАРТА\nЗАРЯ-12",
            "map_final": "КАРТА\nЗАРЯ-12",
            "revolver": "НАГАН\nМВД",
            "gun": "НАГАН\nМВД",
        }
        sizes = {
            "desk_bg": (1280, 720, (56, 40, 26, 255)),
            "desk": (1280, 720, (56, 40, 26, 255)),
            "phone": (180, 140, (34, 32, 30, 255)),
            "notebook": (240, 180, (128, 108, 76, 255)),
            "book": (240, 180, (128, 108, 76, 255)),
            "map": (280, 190, (216, 199, 148, 255)),
            "map_final": (280, 190, (216, 199, 148, 255)),
            "revolver": (190, 110, (54, 56, 54, 255)),
            "gun": (190, 110, (54, 56, 54, 255)),
        }

        occupied_screen_boxes: list[tuple[float, float, float, float]] = []
        deferred_bullets: list[tuple[str, dict]] = []

        for name, cfg in sorted(self.desk_cfg.items(), key=_z_key):
            if name.startswith("_") or not isinstance(cfg, dict):
                continue
            key_l = name.lower()
            if "bullet" in key_l or "ammo" in key_l or "patr" in key_l:
                deferred_bullets.append((name, cfg))
                continue

            rel_file = cfg.get("file", f"desk_ready/{name}.png")
            tex = self._resolve_prop_texture(name, rel_file)
            if not tex:
                pw, ph, pcol = sizes.get(key_l, (180, 130, (92, 74, 52, 255)))
                tex = self.loader.make_fallback_card_texture(
                    f"desk_{name}", pw, ph, pcol, label=labels.get(key_l, name.upper())
                )
            sp = arcade.Sprite(tex)
            sx = float(cfg.get("x", 640))
            sy = float(cfg.get("y", 200))
            sp.center_x = sx
            sp.center_y = sy + self.desk_offset_y
            base_scale = float(cfg.get("scale", 0.5))
            sp.scale_x = float(cfg.get("scale_x", base_scale)) * (
                -1.0 if cfg.get("flip_x") else 1.0
            )
            sp.scale_y = float(cfg.get("scale_y", base_scale))
            sp.angle = float(cfg.get("angle", 0.0))
            if self._is_revolver_prop(name):
                self._revolver_sprites.append(sp)
                slot_outline = arcade.Sprite(sp.texture)
                slot_outline.visible = False
                self._revolver_slot_outlines.append(slot_outline)
            self.desk_sprites.append(sp)
            if "desk" not in key_l:
                self.interactive_props.append((name, sp))
                hw = sp.width * 0.5
                hh = sp.height * 0.5
                occupied_screen_boxes.append((sx - hw, sx + hw, sy - hh, sy + hh))

        for name, cfg in deferred_bullets:
            rel_file = cfg.get("file", "")
            tex = self._resolve_prop_texture(
                name, rel_file
            ) or self.loader.get_bullets_prop_texture(self._bullets_count)
            sp = arcade.Sprite(tex)
            base_scale = float(cfg.get("scale", 1.0))
            sp.scale_x = float(cfg.get("scale_x", base_scale))
            sp.scale_y = float(cfg.get("scale_y", base_scale))
            sp.angle = float(cfg.get("angle", 0.0))
            pref_x = float(cfg.get("x", 1035))
            pref_y = float(cfg.get("y", 175))
            cx, cy = self._find_clear_bullets_pos(pref_x, pref_y, sp, occupied_screen_boxes)
            sp.center_x = cx
            sp.center_y = cy + self.desk_offset_y
            self.desk_sprites.append(sp)
            self._bullets_sprite = sp
            self.interactive_props.append((name, sp))

        self._sync_revolver_slot_outlines()

    def sync_note_prop(self, has_note: bool) -> None:
        if not self._ready:
            return
        if has_note and self.note_sprite is None:
            tex = self.loader.get_folded_note_texture()
            sp = arcade.Sprite(tex)
            note_cfg = self.desk_cfg.get("anonymous_note")
            if isinstance(note_cfg, dict):
                bx = float(note_cfg.get("x", 938.0))
                by = float(note_cfg.get("y", 356.0))
                sc = float(note_cfg.get("scale", 1.0))
            else:
                bx, by, sc = 938.0, 356.0, 1.0
            sp.center_x = bx
            sp.center_y = by + self.desk_offset_y
            sp.scale = sc
            self.desk_sprites.append(sp)
            self.interactive_props.append(("anonymous_note", sp))
            self.note_sprite = sp
            self._warm_hover_outline("anonymous_note", sp)
        elif not has_note and self.note_sprite is not None:
            self.desk_sprites.remove(self.note_sprite)
            self.interactive_props = [
                (name, sp) for name, sp in self.interactive_props if name != "anonymous_note"
            ]
            self.note_sprite = None

    def sync_bullets(self, count: int) -> None:
        safe_count = max(0, int(count))
        if safe_count == self._bullets_count and self._bullets_sprite is not None:
            return
        self._bullets_count = safe_count
        if not self._ready:
            return
        if self._bullets_sprite is not None:
            self._bullets_sprite.texture = self.loader.get_bullets_prop_texture(safe_count)
            self._warm_hover_outline("bullets", self._bullets_sprite)

    def show_visitor(self, char_id: str, emotion: str = "neutral") -> None:
        if not self._ready:
            return
        tex = self.loader.get_character_texture(char_id, emotion)
        if not tex:
            tex = self.loader.make_fallback_card_texture(
                f"char_{char_id}_{emotion}",
                260,
                320,
                (70, 62, 52, 255),
                label=f"{char_id.upper()}\n[{emotion}]",
            )
            self.visitor_sprite.texture = tex
            self.visitor_sprite.scale = 1.0
        else:
            self.visitor_sprite.texture = tex
            self.visitor_sprite.scale = self.char_scale
        self.visitor_sprite.center_x = self.char_x
        self.visitor_cur_y = self.char_hidden_y
        self.visitor_sprite.center_y = self.char_hidden_y
        self.visitor_goal_y = self.char_target_y
        self.visitor_sprite.visible = True

    def set_emotion(self, char_id: str, emotion: str) -> None:
        if not self._ready:
            return
        tex = self.loader.get_character_texture(char_id, emotion)
        if tex:
            self.visitor_sprite.texture = tex
        else:
            self.visitor_sprite.texture = self.loader.make_fallback_card_texture(
                f"char_{char_id}_{emotion}",
                260,
                320,
                (70, 62, 52, 255),
                label=f"{char_id.upper()}\n[{emotion}]",
            )
        if not self.visitor_sprite.visible or self.visitor_goal_y == self.char_hidden_y:
            self.visitor_sprite.center_x = self.char_x
            self.visitor_cur_y = self.char_hidden_y
            self.visitor_sprite.center_y = self.char_hidden_y
            self.visitor_goal_y = self.char_target_y
            self.visitor_sprite.visible = True

    def hide_visitor(self) -> None:
        if not self._ready:
            return
        self.visitor_goal_y = self.char_hidden_y

    def update(self, dt: float) -> None:
        if not self._ready:
            return
        dt = min(dt, 1 / 30.0)
        diff = self.visitor_goal_y - self.visitor_cur_y
        if abs(diff) > 0.5:
            self.visitor_cur_y += diff * min(1.0, dt * 7.5)
            self.visitor_sprite.center_y = self.visitor_cur_y
        elif self.visitor_goal_y == self.char_hidden_y:
            self.visitor_cur_y = self.char_hidden_y
            self.visitor_sprite.center_y = self.char_hidden_y
            self.visitor_sprite.visible = False

    def hit_test_desk_prop(self, x: float, world_y: float) -> str | None:
        if not self._ready:
            return None
        for name, sp in reversed(self.interactive_props):
            if sp.collides_with_point((x, world_y)):
                return name
        return None

    def update_hover(self, x: float, world_y: float) -> None:
        if not self._ready:
            return
        self.hovered_prop = None
        self.hovered_sprite = None
        for name, sp in reversed(self.interactive_props):
            if sp.collides_with_point((x, world_y)):
                self.hovered_prop = name
                self.hovered_sprite = sp
                break

    def draw(self) -> None:
        if not self._ready:
            return
        if self._revolver_drawn:
            self._sync_revolver_slot_outlines()
        arcade.draw_lrbt_rectangle_filled(
            -60, SCREEN_WIDTH + 60, -1500, SCREEN_HEIGHT + 200, (24, 19, 15)
        )
        arcade.draw_lrbt_rectangle_filled(-60, SCREEN_WIDTH + 60, -180, 24, (34, 25, 18))
        arcade.draw_line(-60, 0, SCREEN_WIDTH + 60, 0, (62, 46, 32), 2)
        self.char_sprites.draw()
        self.window_sprites.draw()
        self.desk_sprites.draw()
        self._revolver_slot_outlines.draw()
        if self.hovered_sprite is not None and self.hovered_prop is not None:
            sp = self.hovered_sprite
            slot_hover = self._revolver_drawn and self._is_revolver_prop(self.hovered_prop)
            if not slot_hover:
                outline_cache_id = self._outline_cache_id(self.hovered_prop, sp)
                self.loader.request_contour_highlight_texture(
                    sp.texture,
                    outline_cache_id,
                    color=_HOVER_OUTLINE_COLOR,
                    width=_HOVER_OUTLINE_WIDTH,
                )
                outline_tex = self.loader.get_cached_contour(
                    outline_cache_id,
                    color=_HOVER_OUTLINE_COLOR,
                    width=_HOVER_OUTLINE_WIDTH,
                )
                if outline_tex is not None:
                    hl = self._hover_outline_sprite
                    hl.texture = outline_tex
                    hl.center_x = sp.center_x
                    hl.center_y = sp.center_y
                    hl.scale_x = sp.scale_x
                    hl.scale_y = sp.scale_y
                    hl.angle = sp.angle
                    self._hover_outline_list.draw()

            # Аккуратная бумажная бирка над предметом стола при наведении
            tag = (
                "Положить наган"
                if slot_hover
                else _PROP_DISPLAY_NAMES.get(self.hovered_prop.lower(), "")
            )
            if tag:
                self._hover_tag_txt.text = tag
                tw = max(120, int(self._hover_tag_txt.measure_pixel_width()) + 24)
                th = 24
                tx = max(tw // 2 + 12, min(SCREEN_WIDTH - tw // 2 - 12, round(sp.center_x)))
                ty = round(sp.top + 18)
                arcade.draw_lrbt_rectangle_filled(
                    tx - tw // 2, tx + tw // 2, ty - th // 2, ty + th // 2, (*PALETTE["paper_soft"], 248)
                )
                self._hover_tag_txt.x = tx
                self._hover_tag_txt.y = ty
                self._hover_tag_txt.draw()
