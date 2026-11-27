"""Вкладка 2 Журнала дела: Сюжетные зацепки и вещественные улики."""

from core.entities import GameState
from ui.widgets import FONT_BODY, FONT_HEADER, FONT_MONO, PALETTE, CrispText, UIButton


class LeadsTabView:
    """Отображает реестр зацепок и вещественных улик по страницам."""

    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.prev_btn = UIButton(
            58, 48, 150, 36, "< Пред.", "leads_prev", font_size=12, font_name=FONT_HEADER
        )
        self.next_btn = UIButton(
            220, 48, 150, 36, "След. >", "leads_next", font_size=12, font_name=FONT_HEADER
        )
        self.page_lbl = CrispText(
            "",
            390,
            66,
            PALETTE["ink_soft"],
            12,
            width=220,
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.left_hdr = CrispText(
            "СЮЖЕТНЫЕ ЗАЦЕПКИ И СЛЕДЫ ПО ДЕЛУ",
            58,
            screen_h - 142,
            PALETTE["red_dim"],
            14,
            width=548,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.right_hdr = CrispText(
            "ВЕЩЕСТВЕННЫЕ УЛИКИ (ЯЩИК СТОЛА)",
            648,
            screen_h - 142,
            PALETTE["red_dim"],
            14,
            width=565,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.left_body = CrispText(
            "",
            58,
            screen_h - 174,
            PALETTE["ink"],
            13,
            width=548,
            multiline=True,
            max_lines=16,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.right_body = CrispText(
            "",
            648,
            screen_h - 174,
            PALETTE["ink"],
            13,
            width=565,
            multiline=True,
            max_lines=16,
            anchor_y="top",
            font_name=FONT_BODY,
        )

    def rebuild(self, state: GameState, leads_page: int) -> int:
        all_leads = sorted(
            state.leads.values(), key=lambda l: (0 if l.discovered else 1, l.lead_id)
        )
        disc_leads = [ld for ld in all_leads if ld.discovered]
        found_clues = [cl for cl in state.clues.values() if cl.discovered_by_player]
        total_lp = max(1, max((len(disc_leads) + 2) // 3, (len(found_clues) + 2) // 3))
        clamped_page = max(0, min(leads_page, total_lp - 1))
        self.prev_btn.set_enabled(clamped_page > 0)
        self.next_btn.set_enabled(clamped_page + 1 < total_lp)
        self.page_lbl.text = f"Лист {clamped_page + 1} / {total_lp}"

        l_chunk = disc_leads[clamped_page * 3 : (clamped_page + 1) * 3]
        if l_chunk:
            lead_lines = []
            for ld in l_chunk:
                st = "[РАЗОБРАНА]" if ld.verified else "[РАЗБОР У ОКОШКА]"
                lead_lines.append(f"• {ld.title} {st}\n  {ld.description}")
            self.left_body.text = "\n\n".join(lead_lines)
        else:
            self.left_body.text = "Зацепки открываются в личных разговорах с жителями, после обысков и кризисных событий."

        c_chunk = found_clues[clamped_page * 3 : (clamped_page + 1) * 3]
        if c_chunk:
            clue_lines = []
            for cl in c_chunk:
                t_ch = state.characters.get(cl.target_id)
                t_name = t_ch.name if t_ch else cl.target_id
                ver = (
                    "ПОДЛИННИК"
                    if cl.verified_by_archivist is True
                    else ("ФАЛЬШИВКА" if cl.verified_by_archivist is False else "не проверена")
                )
                clue_lines.append(f"• {cl.title} ({t_name} · {ver})\n  {cl.description}")
            self.right_body.text = "\n\n".join(clue_lines)
        else:
            self.right_body.text = "Вещдоков в ящике пока нет. Назначайте ночные обыски по рации и сверяйте нестыковки."
        return clamped_page

    def on_mouse_motion(self, x: float, y: float) -> tuple[list, list]:
        self.prev_btn.on_mouse_motion(x, y)
        self.next_btn.on_mouse_motion(x, y)
        return (
            [self.prev_btn, self.next_btn],
            [
                (self.left_body, (54, 92, 610, self.screen_h - 170)),
                (self.right_body, (644, 92, 1220, self.screen_h - 170)),
            ],
        )

    def draw(self, arcade_mod) -> None:
        arcade_mod.draw_line(628, 46, 628, self.screen_h - 122, (*PALETTE["folder_dark"], 140), 1)
        self.left_hdr.draw()
        self.right_hdr.draw()
        self.left_body.draw()
        self.right_body.draw()
        self.prev_btn.draw()
        self.next_btn.draw()
        self.page_lbl.draw()
