"""Вкладка 1 раскрытой папки: опись жителей слева и личное дело справа.

Без сетки Polaroid и без авто-подсказок о противоречиях — только плоский
бумажный список, портрет, шкалы и личные пометки-штампы игрока.
"""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from core.content.dialogues import PERSONAL_ARCS
from core.entities import GameState
from core.rules import get_nerve_tier_label, get_trust_tier_label, update_nerve_state
from core.text_utils import paginate_text
from ui.crisp_text import estimate_line_step, wrap_text_by_pixel_width
from ui.kit import SegmentedControl
from ui.layout import Rect, inset, split_h, split_v
from ui.presenters.dossier_vm import DossierCardVM, build_dossier_cards
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    TypewriterActionItem,
    UIButton,
    draw_composure_bar,
    draw_hairline,
    draw_texture_safe,
    draw_trust_bar,
)


def _tone_to_stripe(tone: str) -> tuple | None:
    if tone in ("proven", "cult"):
        return PALETTE["stamp_red"]
    if tone == "cleared":
        return PALETTE["ok_green"]
    if tone == "suspect":
        return PALETTE["warn_amber"]
    return None


class DossierTabView:
    """Левая страница: плоская опись жителей; правая страница: раскрытое личное дело."""

    def __init__(
        self,
        screen_w: int,
        screen_h: int,
        *,
        content_rect: Rect | None = None,
        left_page_rect: Rect | None = None,
        right_page_rect: Rect | None = None,
        loader=None,
        auto_contradict_rect: tuple[int, int, int, int] = (0, 0, 120, 32),
    ):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self._loader = loader
        self.content = content_rect or Rect(48, 42, screen_w - 96, screen_h - 170)

        if left_page_rect is not None and right_page_rect is not None:
            left_col, right_col = left_page_rect, right_page_rect
        else:
            left_col, right_col = split_h(self.content, [-44, -56], gap=46)
        self._left_rect = left_col
        self._right_rect = right_col
        self._right_card_rect = right_col

        # Левая страница: заголовок + плоские строки всех жителей
        lh_r, list_r, foot_r = split_v(left_col, [26, -1, 24], gap=8)
        self._list_rect = list_r
        self._grid_rect = list_r

        self.grid_hdr = CrispText(
            "ОПИСЬ ЖИТЕЛЕЙ СОВХОЗА",
            lh_r.x,
            lh_r.cy,
            PALETTE["red_dim"],
            12,
            width=max(80, int(lh_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.grid_hint = CrispText(
            "",
            foot_r.x,
            foot_r.cy,
            PALETTE["ink_muted"],
            12,
            width=max(80, int(foot_r.w)),
            anchor_y="center",
            font_name=FONT_BOOK,
        )

        # Совместимый скрытый атрибут (авто-подсказка противоречий навсегда выключена)
        self.current_auto_pair: tuple[str, str] | None = None
        self.auto_contradict_btn = UIButton(
            *auto_contradict_rect,
            "Сверить показания",
            "auto_contradict",
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.auto_contradict_btn.visible = False

        # Правая страница: портрет и данные, шкалы, переключатель, текст, навигация, 4 штампа
        head_r, bars_r, sub_r, body_r, nav_r, tags_r = split_v(
            right_col, [106, 44, 32, -1, 30, 36], gap=10
        )
        self._portrait_rect, info_r = split_h(head_r, [86, -1], gap=16)
        self._bars_rect = bars_r
        self._body_rect = body_r
        self._body_max_lines = self._body_line_capacity(body_r, top_offset=6)
        self._facts_body_max_lines = self._body_line_capacity(body_r, top_offset=32)

        self.dossier_title = CrispText(
            "",
            info_r.x,
            info_r.top - 14,
            PALETTE["red_dim"],
            17,
            width=max(80, int(info_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.dossier_meta = CrispText(
            "",
            info_r.x,
            info_r.top - 38,
            PALETTE["ink_soft"],
            12,
            width=max(80, int(info_r.w)),
            multiline=True,
            max_lines=3,
            anchor_y="top",
            font_name=FONT_BOOK,
        )

        left_bar_r, right_bar_r = split_h(bars_r, [-1, -1], gap=22)
        self._trust_bar_rect = Rect(left_bar_r.x, left_bar_r.y + 4, left_bar_r.w, 10)
        self._nerve_bar_rect = Rect(right_bar_r.x, right_bar_r.y + 4, right_bar_r.w, 10)
        self.trust_lbl = CrispText(
            "",
            left_bar_r.x,
            left_bar_r.top - 9,
            PALETTE["ink_soft"],
            12,
            width=max(60, int(left_bar_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.nerve_lbl = CrispText(
            "",
            right_bar_r.x,
            right_bar_r.top - 9,
            PALETTE["ink_soft"],
            12,
            width=max(60, int(right_bar_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.dossier_bars_lbl = self.trust_lbl

        self.sub_control = SegmentedControl(
            sub_r.x,
            sub_r.y,
            sub_r.w,
            sub_r.h,
            [("bio", "Биография"), ("facts", "Показания")],
            "bio",
            font_size=12,
        )
        s_left, s_right = split_h(sub_r, [-1, -1], gap=4)
        self.dos_sub_btns = [
            TypewriterActionItem(
                s_left.x,
                s_left.y,
                s_left.w,
                s_left.h,
                "Биография",
                "dos_sub:bio",
                font_size=12,
                font_name=FONT_HEADER,
                align="center",
            ),
            TypewriterActionItem(
                s_right.x,
                s_right.y,
                s_right.w,
                s_right.h,
                "Показания",
                "dos_sub:facts",
                font_size=12,
                font_name=FONT_HEADER,
                align="center",
            ),
        ]

        self.dossier_facts_header = CrispText(
            "",
            body_r.x,
            body_r.top - 10,
            PALETTE["red_dim"],
            12,
            width=max(80, int(body_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.dossier_body = CrispText(
            "",
            body_r.x,
            body_r.top - 6,
            PALETTE["ink"],
            13,
            width=max(80, int(body_r.w)),
            multiline=True,
            max_lines=self._body_max_lines,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.dossier_facts_body = CrispText(
            "",
            body_r.x,
            body_r.top - 32,
            PALETTE["ink"],
            13,
            width=max(80, int(body_r.w)),
            multiline=True,
            max_lines=self._facts_body_max_lines,
            anchor_y="top",
            font_name=FONT_BODY,
        )

        prev_r, page_r, next_r = split_h(nav_r, [104, -1, 104], gap=10)
        self.dos_prev_btn = TypewriterActionItem(
            prev_r.x,
            prev_r.y,
            prev_r.w,
            prev_r.h,
            "Назад",
            "dos_prev",
            font_size=12,
            font_name=FONT_BOOK,
            align="center",
        )
        self.dos_next_btn = TypewriterActionItem(
            next_r.x,
            next_r.y,
            next_r.w,
            next_r.h,
            "Далее",
            "dos_next",
            font_size=12,
            font_name=FONT_BOOK,
            align="center",
        )
        self.page_lbl = CrispText(
            "",
            page_r.cx,
            page_r.cy,
            PALETTE["ink_soft"],
            12,
            width=max(40, int(page_r.w)),
            anchor_x="center",
            anchor_y="center",
            font_name=FONT_BOOK,
        )

        # 4 спокойные кнопки-штампы внизу правой страницы
        tag_specs = [
            ("Без пометки", "tag:"),
            ("Под подозрением", "tag:suspect"),
            ("Сектант", "tag:cult"),
            ("Алиби", "tag:cleared"),
        ]
        tag_rects = split_h(tags_r, [-25, -29, -23, -23], gap=8)
        self.tag_btns: list[TypewriterActionItem] = [
            TypewriterActionItem(
                r.x,
                r.y,
                r.w,
                r.h,
                lbl,
                aid,
                danger=(aid == "tag:cult"),
                font_size=12,
                font_name=FONT_BOOK,
                align="center",
            )
            for r, (lbl, aid) in zip(tag_rects, tag_specs)
        ]

        # Плоские строки списка жителей (без Polaroid-плиток)
        self.row_items: list[TypewriterActionItem] = []
        self._row_stripes: list[tuple | None] = []
        self.photo_cards: list[TypewriterActionItem] = self.row_items  # compat
        self._cards_vm: list[DossierCardVM] = []
        self._portrait_tex = None
        self._portrait_cid: str = ""
        self._dos_page = 0
        self.dos_total_pages = 1
        self._selected_cid = ""
        self._dos_sub_mode = "bio"
        self._last_state: GameState | None = None

    def _build_resident_rows(self, selected_cid: str) -> None:
        self.row_items.clear()
        self._row_stripes.clear()
        count = len(self._cards_vm)
        if count == 0:
            self.grid_hint.text = "Жителей в деле нет."
            return
        row_h = min(40.0, max(28.0, self._list_rect.h / max(1, count)))
        for i, vm in enumerate(self._cards_vm):
            ry = self._list_rect.top - row_h - i * row_h
            if ry < self._list_rect.y - 2:
                break
            label = f"{vm.name}"
            if vm.tag_label:
                badge = vm.tag_label
            elif vm.has_key:
                badge = "ключ"
            else:
                badge = vm.status
            stripe = _tone_to_stripe(vm.tag_tone)
            self._row_stripes.append(stripe)
            item = TypewriterActionItem(
                self._list_rect.x,
                ry,
                self._list_rect.w,
                row_h,
                label,
                f"dos:{vm.char_id}",
                font_size=12,
                font_name=FONT_BOOK,
                bold=(vm.char_id == selected_cid),
                selected=(vm.char_id == selected_cid),
                badge=badge,
                badge_color=stripe if stripe is not None else PALETTE["ink_muted"],
                flat_row=True,
                tooltip_text=f"{vm.name} · {vm.status}" + (f" · {vm.tag_label}" if vm.tag_label else ""),
            )
            self.row_items.append(item)
        self.grid_hint.text = f"Жителей в деле: {count}"

    @staticmethod
    def _body_line_capacity(rect: Rect, top_offset: int) -> int:
        line_step = estimate_line_step(13) + 4
        available = max(0.0, rect.h - top_offset - 6)
        return max(1, int(available // line_step))

    def _paginate_body(
        self, text: str, text_obj: CrispText, max_lines: int
    ) -> list[str]:
        return paginate_text(
            text,
            max_lines_per_page=max_lines,
            wrap_fn=lambda block: wrap_text_by_pixel_width(
                block,
                max_width=text_obj.width,
                font_name=text_obj.font_name,
                font_size=text_obj.font_size,
                bold=text_obj.bold,
                italic=text_obj.italic,
            ),
        )

    def on_mouse_scroll(self, _x: float, _y: float, _delta: float) -> bool:
        return False

    def rebuild(self, state: GameState, selected_cid: str, dos_sub_mode: str, dos_page: int) -> int:
        self._last_state = state
        self._selected_cid = selected_cid
        self._dos_sub_mode = dos_sub_mode
        self.current_auto_pair = None
        self.auto_contradict_btn.visible = False

        self.sub_control.set_selected(dos_sub_mode)
        for b in self.dos_sub_btns:
            b.selected = b.action_id == f"dos_sub:{dos_sub_mode}"

        self._cards_vm = build_dossier_cards(state)
        self._build_resident_rows(selected_cid)

        d_ch = state.characters.get(selected_cid)
        if not d_ch:
            self.dossier_title.text = "Выберите жителя"
            self.dossier_meta.text = "Нажмите на строку в описи слева, чтобы открыть личное дело."
            self.dossier_body.text = ""
            self.dossier_facts_header.text = ""
            self.dossier_facts_body.text = ""
            self.dos_total_pages = 1
            self._dos_page = 0
            self.page_lbl.text = ""
            self.dos_prev_btn.set_enabled(False)
            self.dos_next_btn.set_enabled(False)
            return 0

        if self._portrait_cid != d_ch.char_id:
            self._portrait_cid = d_ch.char_id
            self._portrait_tex = None
            if self._loader is not None:
                try:
                    self._portrait_tex = self._loader.get_character_texture(d_ch.char_id, "neutral")
                except Exception:
                    self._portrait_tex = None

        update_nerve_state(d_ch)
        rel_txt = get_trust_tier_label(d_ch.player_relation)
        nerve_txt = get_nerve_tier_label(d_ch.nerve_state)
        ray_names = {1: "Запад", 2: "Север", 3: "Восток"}
        ray_str = ray_names.get(d_ch.house_ray, "Центр")
        key_s = " · есть запасной ключ" if d_ch.has_key else ""
        alibi_s = " · алиби подтверждено" if d_ch.cleared_by_alibi else ""
        coerced_s = " · прижат уликами" if d_ch.char_id in getattr(state, "coerced_ids", set()) else ""
        arc_info = PERSONAL_ARCS.get(d_ch.char_id, {})
        arc_outcome = getattr(d_ch, "arc_outcome", "")
        arc_tag = (
            "помощь"
            if arc_outcome == "helped"
            else ("протокол" if arc_outcome == "exposed" else f"{int(getattr(d_ch, 'arc_stage', 0))} из 3")
        )

        self.dossier_title.text = d_ch.name
        self.dossier_meta.text = (
            f"{d_ch.profession} · {d_ch.house_label} ({ray_str}){key_s}{alibi_s}{coerced_s}\n"
            f"{d_ch.layer1_role} · «{arc_info.get('title', '—')}» ({arc_tag})"
        )
        self.trust_lbl.text = f"Доверие: {rel_txt} ({d_ch.player_relation:+d})"
        self.nerve_lbl.text = f"Нервы: {nerve_txt}"

        cur_tag = getattr(d_ch, "player_tag", "") or ""
        for tb in self.tag_btns:
            tb.selected = (tb.action_id == f"tag:{cur_tag}") and bool(cur_tag)

        notes = (
            list(d_ch.background_notes)
            if d_ch.background_notes
            else ["Личной беседы ещё не было. Поговорите с жителем у окошка."]
        )
        subj_facts = [f for f in reversed(state.facts) if f.subject_id == d_ch.char_id]

        if dos_sub_mode == "bio":
            pages = self._paginate_body(
                "\n\n".join(f"— {note}" for note in notes),
                self.dossier_body,
                self._body_max_lines,
            )
            self.dos_total_pages = max(1, len(pages))
            clamped_page = max(0, min(dos_page, self.dos_total_pages - 1))
            self.dossier_body.text = pages[clamped_page]
            self.dossier_facts_header.text = ""
            self.dossier_facts_body.text = ""
        else:
            lines = []
            for fact in subj_facts:
                flag = " (выжжено)" if getattr(fact, "compromised", False) else ""
                lines.append(f"— {fact.summary}{flag}")
            facts_text = (
                "\n\n".join(lines)
                if lines
                else "Записей и показаний по этому жителю пока нет."
            )
            pages = self._paginate_body(
                facts_text,
                self.dossier_facts_body,
                self._facts_body_max_lines,
            )
            self.dos_total_pages = max(1, len(pages))
            clamped_page = max(0, min(dos_page, self.dos_total_pages - 1))
            self.dossier_facts_header.text = f"Записи по жителю: {len(subj_facts)}"
            self.dossier_facts_body.text = pages[clamped_page]

        self._dos_page = clamped_page
        self.page_lbl.text = f"Страница {clamped_page + 1} из {self.dos_total_pages}"
        self.dos_prev_btn.set_enabled(clamped_page > 0)
        self.dos_next_btn.set_enabled(clamped_page + 1 < self.dos_total_pages)
        return clamped_page

    def on_mouse_motion(self, x: float, y: float, _char_btns: list) -> tuple[list, list]:
        self.sub_control.on_mouse_motion(x, y)
        hover_items: list = (
            list(self.row_items)
            + list(self.tag_btns)
            + [self.dos_prev_btn, self.dos_next_btn]
        )
        for b in hover_items:
            b.on_mouse_motion(x, y)
        extras = [
            (
                self.dossier_meta,
                (self._right_rect.x, self._portrait_rect.y, self._right_rect.right, self._portrait_rect.top),
            ),
            (
                self.dossier_body,
                (self._body_rect.x, self._body_rect.y, self._body_rect.right, self._body_rect.top),
            ),
            (
                self.dossier_facts_body,
                (self._body_rect.x, self._body_rect.y, self._body_rect.right, self._body_rect.top),
            ),
        ]
        return hover_items, extras

    def _draw_portrait(self, arcade_mod) -> None:
        r = self._portrait_rect
        arcade_mod.draw_lrbt_rectangle_filled(r.x, r.right, r.y, r.top, PALETTE["photo_frame"])
        inner = inset(r, 4)
        arcade_mod.draw_lrbt_rectangle_filled(
            inner.x, inner.right, inner.y, inner.top, (54, 48, 42)
        )
        if self._portrait_tex is not None:
            tw, th = getattr(getattr(self._portrait_tex, "image", None), "size", (inner.w, inner.h))
            scale = min(inner.w / max(1, tw), inner.h / max(1, th))
            dw = max(1.0, tw * scale)
            dh = max(1.0, th * scale)
            draw_texture_safe(self._portrait_tex, inner.cx, inner.y + dh * 0.5, dw, dh)
        arcade_mod.draw_lrbt_rectangle_outline(
            r.x, r.right, r.y, r.top, PALETTE["photo_border"], 1
        )

    def draw(
        self,
        arcade_mod,
        state: GameState,
        selected_cid: str,
        dos_sub_mode: str,
        _char_btns: list,
        _verdict_text: CrispText,
    ) -> None:
        # Левая страница: заголовок и плоские строки описи
        self.grid_hdr.draw()
        draw_hairline(
            self._left_rect.x,
            self._list_rect.top + 2,
            self._left_rect.right,
            self._list_rect.top + 2,
            PALETTE["folder_dark"],
            1,
        )
        for item, stripe in zip(self.row_items, self._row_stripes):
            item.draw()
            if stripe is not None and not item.selected:
                arcade_mod.draw_lrbt_rectangle_filled(
                    item.x, item.x + 3, item.y + 4, item.y + item.h - 4, stripe
                )
        self.grid_hint.draw()

        # Правая страница: прямо на листе, без лишних рамок
        self._draw_portrait(arcade_mod)
        self.dossier_title.draw()
        self.dossier_meta.draw()

        d_ch = state.characters.get(selected_cid)
        if d_ch:
            self.trust_lbl.draw()
            self.nerve_lbl.draw()
            tb = self._trust_bar_rect
            nb = self._nerve_bar_rect
            draw_trust_bar(tb.x, tb.y, tb.w, tb.h, d_ch.player_relation)
            draw_composure_bar(
                nb.x,
                nb.y,
                nb.w,
                nb.h,
                getattr(d_ch, "composure", 100),
                getattr(d_ch, "nerve_state", "calm"),
            )

        self.sub_control.draw()
        if dos_sub_mode == "bio":
            self.dossier_body.draw()
        else:
            self.dossier_facts_header.draw()
            self.dossier_facts_body.draw()

        draw_hairline(
            self._right_rect.x,
            self.dos_prev_btn.y + self.dos_prev_btn.h + 6,
            self._right_rect.right,
            self.dos_prev_btn.y + self.dos_prev_btn.h + 6,
            PALETTE["paper_rule"],
            1,
        )
        self.dos_prev_btn.draw()
        self.page_lbl.draw()
        self.dos_next_btn.draw()
        for b in self.tag_btns:
            b.draw()
