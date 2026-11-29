import arcade

from core.entities import Clue, GameState
from data.asset_loader import AsyncAssetLoader
from data.repositories import SceneRepository
from ui.widgets import (
    FONT_BODY,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    UIButton,
    draw_dossier_panel,
)


class EvidenceDrawerWidget:
    """Выдвижной ящик вещдоков с постраничным перелистыванием и криминалистической справкой.

    Спрайты улик пересобираются только при реальном изменении набора улик или страницы —
    открытие/закрытие ящика и переключение камеры «окно <-> стол» больше не вызывают
    ребилд SpriteList. Контурные ареолы улик прогреваются из очереди по одному за кадр,
    поэтому наведение на вещдок не создаёт текстуру в первый раз на лету.
    """

    _OUTLINE_COLOR = (232, 178, 84, 240)
    _OUTLINE_WIDTH = 4

    def __init__(self, state: GameState, repo: SceneRepository, loader: AsyncAssetLoader):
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
            self._preupload_to_atlas(tex)
        else:
            self.drawer_sp.texture = arcade.make_soft_square_texture(
                360, (110, 76, 46, 255), outer_alpha=255
            )
        self.drawer_sp.scale = self.scale
        self.drawer_sp.center_x = self.cur_x
        self.drawer_sp.center_y = self.y
        self.drawer_list.append(self.drawer_sp)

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
        self._tab_closed_x = int(tab_cfg.get("closed_x", 1224))
        self._tab_open_min_x = int(tab_cfg.get("open_min_x", 820))
        self._tab_offset_y = int(tab_cfg.get("offset_y", -32))
        tab_w = int(tab_cfg.get("w", 44))
        tab_h = int(tab_cfg.get("h", 64))
        prev_ox = int(prev_cfg.get("offset_x", -110))
        prev_y = int(prev_cfg.get("y", 110))
        prev_w = int(prev_cfg.get("w", 96))
        prev_h = int(prev_cfg.get("h", 32))
        next_ox = int(next_cfg.get("offset_x", 14))
        next_y = int(next_cfg.get("y", 110))
        next_w = int(next_cfg.get("w", 96))
        next_h = int(next_cfg.get("h", 32))
        page_txt_y = int(self.cfg.get("page_txt_y", 154))

        # Компактная ручка ящика без текстовых подсказок
        self.tab_btn = UIButton(
            self._tab_closed_x,
            round(self.y + self._tab_offset_y),
            tab_w,
            tab_h,
            "«",
            "toggle_drawer",
            bg_color=PALETTE["bakelite"],
            hover_color=PALETTE["slate_hover"],
            border_color=PALETTE["slate_border"],
            text_color=PALETTE["amber_dial"],
            font_size=14,
            font_name=FONT_MONO,
        )
        self.prev_btn = UIButton(
            round(self.open_x + prev_ox),
            prev_y,
            prev_w,
            prev_h,
            "< Назад",
            "prev_page",
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.next_btn = UIButton(
            round(self.open_x + next_ox),
            next_y,
            next_w,
            next_h,
            "Далее >",
            "next_page",
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.page_txt = CrispText(
            "",
            round(self.open_x),
            page_txt_y,
            PALETTE["paper"],
            13,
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
            width=552,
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
            width=552,
            multiline=True,
            max_lines=5,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.tip_detail = CrispText(
            "",
            0,
            0,
            PALETTE["ink_soft"],
            12,
            width=552,
            multiline=True,
            max_lines=4,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        # Кэш высот подсказки: пересчитываем переносы только при смене улики/текста
        self._tip_cache: dict[tuple, tuple[int, int, int]] = {}
        # Подпись текущего набора спрайтов: защищает от лишних пересборок
        self._clues_sig: tuple | None = None
        # Очередь прогрева ареолов улик: один вещдок за кадр
        self._outline_warm_queue: list[tuple[Clue, arcade.Sprite]] = []
        self.rebuild_clues()

    @staticmethod
    def _preupload_to_atlas(tex: arcade.Texture | None) -> None:
        """Загружает текстуру в общий атлас заранее, чтобы первый кадр не платил за upload."""
        if tex is None:
            return
        try:
            atlas = getattr(getattr(arcade.get_window(), "ctx", None), "default_atlas", None)
            if atlas is not None:
                atlas.add(tex)
        except Exception:
            pass

    def _clue_outline_cache_id(self, cl: Clue, sp: arcade.Sprite) -> str:
        return f"clue:{cl.clue_id}:{id(sp.texture)}"

    def rebuild_clues(self, force: bool = False) -> None:
        """Пересоздаёт спрайты улик только при реальном изменении набора/страницы."""
        found = [cl for cl in self.state.clues.values() if cl.discovered_by_player]
        total_pages = max(1, (len(found) + 5) // 6)
        page = max(0, min(self.page, total_pages - 1))
        sig = (tuple((cl.clue_id, id(cl)) for cl in found), page, total_pages)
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
            tex = self.loader.get_texture(rel)  # текстура кэшируется в loader
            sp = arcade.Sprite()
            if tex:
                sp.texture = tex
            else:
                sp.texture = arcade.make_soft_square_texture(
                    84, (215, 195, 155, 255), outer_alpha=255
                )
            sp.scale = self.clue_scale
            self.clue_sprites.append(sp)
            self.clue_map.append((cl, sp))

        self.page_txt.text = f"{self.page + 1} / {self.total_pages}" if self.total_pages > 1 else ""
        if self.is_open:
            self.tab_btn.set_label("»")
        else:
            self.tab_btn.set_label(f"« {self.found_count}" if self.found_count > 0 else "«")
        self.prev_btn.visible = self.is_open and self.total_pages > 1 and self.page > 0
        self.next_btn.visible = (
            self.is_open and self.total_pages > 1 and self.page + 1 < self.total_pages
        )
        self._sync_positions()
        self._outline_warm_queue = list(self.clue_map)

    def _warm_next_outline(self) -> None:
        if not self._outline_warm_queue:
            return
        cl, sp = self._outline_warm_queue.pop()
        self._preupload_to_atlas(sp.texture)
        outline_tex = self.loader.get_contour_highlight_texture(
            sp.texture,
            self._clue_outline_cache_id(cl, sp),
            color=self._OUTLINE_COLOR,
            width=self._OUTLINE_WIDTH,
        )
        self._preupload_to_atlas(outline_tex)

    def _sync_positions(self) -> None:
        self.drawer_sp.center_x = self.cur_x
        self.drawer_sp.center_y = self.y
        tab_x = (
            min(self._tab_closed_x, max(self._tab_open_min_x, round(self.drawer_sp.left - 34)))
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
        # Не вызываем rebuild_clues() полностью — только синхронизируем позиции и метку
        if self.is_open:
            self.tab_btn.set_label("»")
        else:
            self.tab_btn.set_label(f"« {self.found_count}" if self.found_count > 0 else "«")
        self.prev_btn.visible = self.is_open and self.total_pages > 1 and self.page > 0
        self.next_btn.visible = (
            self.is_open and self.total_pages > 1 and self.page + 1 < self.total_pages
        )
        self._sync_positions()

    def update(self, dt: float) -> None:
        goal_x = self.open_x if self.is_open else self.closed_x
        if abs(goal_x - self.cur_x) > 0.3:
            self.cur_x += (goal_x - self.cur_x) * min(1.0, dt * 10.0)
            self._sync_positions()
        if self._outline_warm_queue:
            self._warm_next_outline()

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
        if self.drawer_sp.collides_with_point((x, y)):
            self.toggle()
            return True
        return False

    def draw(self) -> None:
        self.drawer_list.draw()
        self.clue_sprites.draw()
        if self.is_open and self.hovered_clue is not None and self.hovered_clue_sprite is not None:
            sp = self.hovered_clue_sprite
            outline_tex = self.loader.get_contour_highlight_texture(
                sp.texture,
                self._clue_outline_cache_id(self.hovered_clue, sp),
                color=self._OUTLINE_COLOR,
                width=self._OUTLINE_WIDTH,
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
        self.tab_btn.draw()
        if self.is_open:
            if self.page_txt.text:
                self.page_txt.draw()
            self.prev_btn.draw()
            self.next_btn.draw()

        if self.is_open and self.hovered_clue:
            cl = self.hovered_clue
            ver = ""
            if cl.verified_by_archivist is True:
                ver = "   [ПОДЛИННИК]"
            elif cl.verified_by_archivist is False:
                ver = "   [ФАЛЬШИВКА!]"

            bw = 580
            self.tip_title.width = bw - 28
            self.tip_title.text = f"ВЕЩДОК: {cl.title}{ver}"
            self.tip_desc.width = bw - 28
            self.tip_desc.text = cl.description
            if cl.inspect_detail:
                self.tip_detail.width = bw - 28
                self.tip_detail.text = f"ОСМОТР: {cl.inspect_detail}"
            else:
                self.tip_detail.text = ""

            tip_key = (cl.clue_id, ver, cl.description, cl.inspect_detail or "")
            cached = self._tip_cache.get(tip_key)
            if cached is not None:
                desc_h, detail_h, bh = cached
            else:
                desc_h = self.tip_desc.measure_rendered_height()
                detail_h = (
                    self.tip_detail.measure_rendered_height() + 12 if cl.inspect_detail else 0
                )
                bh = max(210, min(320, 74 + desc_h + detail_h))
                self._tip_cache[tip_key] = (desc_h, detail_h, bh)

            bx = 240
            by = max(260, 650 - bh)
            draw_dossier_panel(bx, by, bw, bh, title_bar=True)

            self.tip_title.x, self.tip_title.y = bx + 14, by + bh - 17
            self.tip_title.draw()

            desc_top = by + bh - 46
            self.tip_desc.x, self.tip_desc.y = bx + 14, desc_top
            self.tip_desc.draw()

            if self.tip_detail.text:
                self.tip_detail.x, self.tip_detail.y = bx + 14, desc_top - desc_h - 10
                self.tip_detail.draw()