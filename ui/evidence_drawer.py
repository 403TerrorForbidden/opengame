"""Выдвижной ящик вещдоков: явная вкладка «Улики», без сокращений и без голых Unicode-стрелок."""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from core.entities import Clue, GameState
from data.repositories import SceneRepository
from ui.presenters.dossier_vm import format_clue_verdict
from ui.texture_loader import TextureLoader
from ui.widgets import (
    FONT_BODY,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    UIButton,
    draw_dossier_panel,
)


def _exact_height(txt: CrispText) -> int:
    fn = getattr(txt, "measure_rendered_height_exact", None)
    if fn is not None:
        try:
            return int(fn())
        except Exception:
            pass
    return int(txt.measure_rendered_height())


class EvidenceDrawerWidget:
    """Выдвижной ящик вещдоков с постраничным перелистыванием и криминалистической справкой."""

    def __init__(self, state: GameState, repo: SceneRepository, loader: TextureLoader):
        self.state = state
        self.repo = repo
        self.loader = loader
        self.cfg = repo.get_drawer_layout()

        self.closed_x = min(float(self.cfg.get("closed_x", 1235.0)), 1245.0)
        self.open_x = float(self.cfg.get("open_x", 1040.0))
        self.y = float(self.cfg.get("y", 340.0))
        self.scale = float(self.cfg.get("scale", 0.65))
        self.clue_scale = float(self.cfg.get("clue_scale", 0.34))
        self.offsets = self.cfg.get(
            "clue_offsets",
            [[-55.0, 80.0], [55.0, 80.0], [-55.0, 0.0], [55.0, 0.0], [-55.0, -80.0], [55.0, -80.0]],
        )

        self.is_open = False
        self.cur_x = self.closed_x
        self.page = 0
        self.total_pages = 1

        self.drawer_list = arcade.SpriteList()
        self.drawer_sp = arcade.Sprite()
        tex = loader.get_texture("desk_ready/evidence_drawer.png")
        if tex:
            self.drawer_sp.texture = tex
        else:
            self.drawer_sp.texture = arcade.make_soft_square_texture(
                360, (110, 76, 46, 255), outer_alpha=255
            )
        self.drawer_sp.scale = self.scale
        self.drawer_sp.center_x = self.cur_x
        self.drawer_sp.center_y = self.y
        self.drawer_list.append(self.drawer_sp)

        self._clue_fallback_tex = arcade.make_soft_square_texture(
            84, (215, 195, 155, 255), outer_alpha=255
        )
        self.clue_sprites = arcade.SpriteList()
        self.clue_map: list[tuple[Clue, arcade.Sprite]] = []
        self.hovered_clue: Clue | None = None
        self.hovered_clue_sprite: arcade.Sprite | None = None
        self.found_count = 0
        self._hover_outline_list = arcade.SpriteList()
        self._hover_outline_sprite = arcade.Sprite(
            arcade.make_soft_square_texture(4, (0, 0, 0, 0), outer_alpha=0)
        )
        self._hover_outline_list.append(self._hover_outline_sprite)

        tab_cfg = self.cfg.get("tab_btn", {})
        prev_cfg = self.cfg.get("prev_btn", {})
        next_cfg = self.cfg.get("next_btn", {})
        tab_w = max(112, int(tab_cfg.get("w", 112)))
        tab_h = max(36, int(tab_cfg.get("h", 40)))
        self._tab_closed_x = max(
            8, min(int(tab_cfg.get("closed_x", 1184)), 1280 - tab_w - 8)
        )
        self._tab_open_min_x = int(tab_cfg.get("open_min_x", 784))
        self._tab_offset_y = int(tab_cfg.get("offset_y", -22))
        prev_ox = int(prev_cfg.get("offset_x", -114))
        prev_y = int(prev_cfg.get("y", 110))
        prev_w = int(prev_cfg.get("w", 104))
        prev_h = int(prev_cfg.get("h", 32))
        next_ox = int(next_cfg.get("offset_x", 10))
        next_y = int(next_cfg.get("y", 110))
        next_w = int(next_cfg.get("w", 104))
        next_h = int(next_cfg.get("h", 32))
        page_txt_y = int(self.cfg.get("page_txt_y", 154))

        self.tab_btn = UIButton(
            self._tab_closed_x,
            round(self.y + self._tab_offset_y),
            tab_w,
            tab_h,
            "Улики [E]",
            "toggle_drawer",
            bg_color=PALETTE["bakelite"],
            hover_color=PALETTE["slate_hover"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["amber_dial"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.tab_btn.visible = True
        self.tab_btn.tooltip_text = "Открыть ящик улик (E)"
        self.prev_btn = UIButton(
            round(self.open_x + prev_ox),
            prev_y,
            prev_w,
            prev_h,
            "Назад",
            "prev_page",
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.next_btn = UIButton(
            round(self.open_x + next_ox),
            next_y,
            next_w,
            next_h,
            "Далее",
            "next_page",
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.page_txt = CrispText(
            "",
            round(self.open_x),
            page_txt_y,
            PALETTE["paper"],
            12,
            anchor_x="center",
            bold=True,
            font_name=FONT_MONO,
        )

        self.tip_title = CrispText(
            "",
            0,
            0,
            PALETTE["red_dim"],
            14,
            width=512,
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.tip_desc = CrispText(
            "",
            0,
            0,
            PALETTE["ink"],
            13,
            width=512,
            multiline=True,
            max_lines=6,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.tip_detail = CrispText(
            "",
            0,
            0,
            PALETTE["ink_soft"],
            12,
            width=512,
            multiline=True,
            max_lines=5,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self._tip_cache: dict[tuple, tuple[int, int, int]] = {}
        self._clues_sig: tuple | None = None
        self.rebuild_clues()

    def _sync_controls(self) -> None:
        self.page_txt.text = (
            f"Страница {self.page + 1} из {self.total_pages}" if self.total_pages > 1 else ""
        )
        self.tab_btn.visible = True
        self.tab_btn.set_label("Закрыть [E]" if self.is_open else "Улики [E]")
        self.tab_btn.tooltip_text = (
            "Закрыть ящик улик (E)" if self.is_open else "Открыть ящик улик (E)"
        )
        unseen = int(getattr(self.state, "unseen_clues_count", 0) or 0)
        self.tab_btn.set_badge(str(unseen) if unseen else "")
        self.prev_btn.visible = self.is_open and self.total_pages > 1 and self.page > 0
        self.next_btn.visible = (
            self.is_open and self.total_pages > 1 and self.page + 1 < self.total_pages
        )
        self._sync_positions()

    def rebuild_clues(self, force: bool = False) -> None:
        found = [cl for cl in self.state.clues.values() if cl.discovered_by_player]
        total_pages = max(1, (len(found) + 5) // 6)
        page = max(0, min(self.page, total_pages - 1))
        sig = (tuple((cl.clue_id, id(cl)) for cl in found), page, total_pages, self.is_open)
        if not force and sig == self._clues_sig:
            return
        self._clues_sig = sig

        self.clue_sprites = arcade.SpriteList()
        self.clue_map.clear()
        self.found_count = len(found)
        self.total_pages = total_pages
        self.page = page
        chunk = found[self.page * 6 : self.page * 6 + 6]

        for cl in chunk:
            rel = self.repo.get_clue_texture_rel_path(cl)
            tex = self.loader.get_texture(rel)
            sp = arcade.Sprite()
            sp.texture = tex if tex else self._clue_fallback_tex
            sp.scale = self.clue_scale
            self.clue_sprites.append(sp)
            self.clue_map.append((cl, sp))

        for cl, sp in self.clue_map:
            if sp.texture is None:
                continue
            cache_id = f"clue:{cl.clue_id}:{id(sp.texture)}"
            self.loader.request_contour_highlight_texture(
                sp.texture, cache_id, color=(232, 178, 84, 240), width=4
            )
            self.loader.queue_gpu_warm(sp.texture)

        self._sync_controls()

    def _sync_positions(self) -> None:
        self.drawer_sp.center_x = self.cur_x
        self.drawer_sp.center_y = self.y
        tab_x = (
            min(self._tab_closed_x, max(self._tab_open_min_x, round(self.drawer_sp.left - 80)))
            if self.is_open
            else self._tab_closed_x
        )
        self.tab_btn.set_position(tab_x, round(self.y + self._tab_offset_y))
        for idx, (_, sp) in enumerate(self.clue_map):
            pair = self.offsets[idx] if idx < len(self.offsets) else [0.0, 0.0]
            dx, dy = (
                (float(pair[0]), float(pair[1]))
                if isinstance(pair, (list, tuple)) and len(pair) >= 2
                else (0.0, 0.0)
            )
            sp.center_x = self.cur_x + dx
            sp.center_y = self.y + dy

    def toggle(self) -> None:
        self.is_open = not self.is_open
        if self.is_open:
            self.rebuild_clues()
        self._sync_controls()

    def on_mouse_scroll(self, *args) -> bool:
        if not self.is_open or self.total_pages <= 1:
            return False
        scroll_y = args[-1] if args else 0.0
        if scroll_y < 0 and self.page + 1 < self.total_pages:
            self.page += 1
            self.rebuild_clues()
            return True
        if scroll_y > 0 and self.page > 0:
            self.page -= 1
            self.rebuild_clues()
            return True
        return False

    def update(self, dt: float) -> None:
        goal_x = self.open_x if self.is_open else self.closed_x
        if abs(goal_x - self.cur_x) > 0.3:
            self.cur_x += (goal_x - self.cur_x) * min(1.0, dt * 10.0)
            self._sync_positions()
        unseen = int(getattr(self.state, "unseen_clues_count", 0) or 0)
        badge = str(unseen) if unseen else ""
        if self.tab_btn.badge != badge:
            self.tab_btn.set_badge(badge)

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.tab_btn.on_mouse_motion(x, y)
        self.hovered_clue = None
        self.hovered_clue_sprite = None
        if not self.is_open:
            return
        self.prev_btn.on_mouse_motion(x, y)
        self.next_btn.on_mouse_motion(x, y)
        for cl, sp in reversed(self.clue_map):
            if sp.collides_with_point((x, y)):
                self.hovered_clue = cl
                self.hovered_clue_sprite = sp
                break

    def _hits_drawer(self, x: float, y: float) -> bool:
        if self.drawer_sp.collides_with_point((x, y)):
            return True
        # Невидимая зона захвата вдоль края/ручки ящика, чтобы клик всегда попадал легко
        hx0 = min(self.drawer_sp.left, 1280 - 44) if not self.is_open else self.drawer_sp.left - 18
        hx1 = 1280 if not self.is_open else self.drawer_sp.right
        hy0 = self.drawer_sp.bottom - 6
        hy1 = self.drawer_sp.top + 6
        return (hx0 <= x <= hx1) and (hy0 <= y <= hy1)

    def on_mouse_press(self, x: float, y: float) -> bool:
        if self.tab_btn.contains(x, y):
            self.toggle()
            return True
        if self.is_open:
            if self.prev_btn.contains(x, y):
                self.page = max(0, self.page - 1)
                self.rebuild_clues()
                return True
            if self.next_btn.contains(x, y):
                self.page += 1
                self.rebuild_clues()
                return True
            for cl, sp in reversed(self.clue_map):
                if sp.collides_with_point((x, y)):
                    return False
        if self._hits_drawer(x, y):
            self.toggle()
            return True
        return False

    def draw(self) -> None:
        if arcade is None:
            return
        self.drawer_list.draw()
        self.clue_sprites.draw()
        self.tab_btn.draw()
        if self.is_open and self.hovered_clue is not None and self.hovered_clue_sprite is not None:
            sp = self.hovered_clue_sprite
            cache_id = f"clue:{self.hovered_clue.clue_id}:{id(sp.texture)}"
            self.loader.request_contour_highlight_texture(
                sp.texture, cache_id, color=(232, 178, 84, 240), width=4
            )
            outline_tex = self.loader.get_cached_contour(
                cache_id, color=(232, 178, 84, 240), width=4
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
        if self.is_open:
            if self.page_txt.text:
                self.page_txt.draw()
            self.prev_btn.draw()
            self.next_btn.draw()

        if self.is_open and self.hovered_clue:
            cl = self.hovered_clue
            ver = format_clue_verdict(cl)
            bw = 544
            self.tip_title.width = bw - 40
            self.tip_title.text = f"{cl.title} · {ver}"
            self.tip_desc.width = bw - 40
            self.tip_desc.text = cl.description
            if cl.inspect_detail:
                self.tip_detail.width = bw - 40
                self.tip_detail.text = f"Осмотр: {cl.inspect_detail}"
            else:
                self.tip_detail.text = ""

            tip_key = (cl.clue_id, ver, cl.description, cl.inspect_detail or "")
            cached = self._tip_cache.get(tip_key)
            if cached is not None:
                desc_h, detail_h, bh = cached
            else:
                desc_h = _exact_height(self.tip_desc)
                detail_h = _exact_height(self.tip_detail) + 14 if cl.inspect_detail else 0
                bh = max(176, min(370, 86 + desc_h + detail_h))
                self._tip_cache[tip_key] = (desc_h, detail_h, bh)

            bx = max(24, min(int(self.open_x - bw - 36), 240))
            by = max(224, min(646 - bh, 720 - bh - 48))
            draw_dossier_panel(bx, by, bw, bh, title_bar=True, ruled=False)
            self.tip_title.x, self.tip_title.y = bx + 20, by + bh - 18
            self.tip_title.draw()
            desc_top = by + bh - 52
            self.tip_desc.x, self.tip_desc.y = bx + 20, desc_top
            self.tip_desc.draw()
            if self.tip_detail.text:
                self.tip_detail.x, self.tip_detail.y = bx + 20, desc_top - desc_h - 14
                self.tip_detail.draw()
