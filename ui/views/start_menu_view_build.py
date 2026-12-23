"""Постройка виджетов StartMenuView: спокойная архивная обложка дела № 14/86."""

from __future__ import annotations

import threading

from data.config_loader import get_ui_layout_section
from ui.kit import ModalFrame
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HAND,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    PALETTE,
    CrispText,
    UIButton,
)


def build_start_menu_widgets(view) -> None:
    """Создаёт виджеты StartMenuView и навешивает их на экземпляр."""
    lay = get_ui_layout_section("start_menu")
    view.margin = int(lay.get("margin", 28))
    w, h = view.screen_w, view.screen_h
    cx = w // 2
    m = view.margin

    st_pos = lay.get("stamp_pos", [w - 156, h - 166])
    em_pos = lay.get("emblem_pos", [w - 154, h - 190])
    view.stamp_pos = (int(st_pos[0]), int(st_pos[1]))
    view.emblem_pos = (int(em_pos[0]), int(em_pos[1]))

    view._paper_size = (w - m * 2, h - m * 2)
    view.paper_tex = (
        view.loader.get_cached_soviet_paper_texture(*view._paper_size, tone="paper")
        if view.loader
        else None
    )
    if view.loader and view.paper_tex is None:
        view.loader.request_soviet_paper_texture(*view._paper_size, tone="paper")
    view.emblem_tex = view.loader.get_svg_soviet_emblem(68) if view.loader else None
    view.seal_tex = view.loader.get_svg_wax_seal(124) if view.loader else None
    view.divider_tex = view.loader.get_svg_divider(520, 20) if view.loader else None

    view.show_brief = False
    view.show_voice = False
    view._voice_thread: threading.Thread | None = None
    view._voice_result: tuple[object, str | None] | None = None
    view._voice_stop: threading.Event | None = None

    view.banner_title = CrispText(
        "СЕЛЬСКИЙ СОВЕТ  ·  ОТДЕЛЕНИЕ МИЛИЦИИ  ·  СОВХОЗ «ЗАРЯ-12»",
        cx,
        h - m - 28,
        PALETTE["gold"],
        14,
        width=max(420, w - m * 2 - 180),
        anchor_x="center",
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    view.banner_sub = CrispText(
        "Особое делопроизводство  ·  Октябрь 1986",
        cx,
        h - m - 54,
        PALETTE["paper"],
        12,
        anchor_x="center",
        anchor_y="center",
        font_name=FONT_BOOK,
    )

    view.grif_lines = [
        CrispText("ЭКЗЕМПЛЯР № 1", m + 34, h - m - 114, PALETTE["red_dim"], 12, bold=True, font_name=FONT_BOOK),
        CrispText("СЕКРЕТНО", m + 34, h - m - 138, PALETTE["red_dim"], 12, bold=True, font_name=FONT_HEADER),
        CrispText("ДЕЛО № 14/1986", m + 34, h - m - 164, PALETTE["ink_soft"], 12, bold=True, font_name=FONT_MONO),
        CrispText("Опись № 408 · 12 октября 1986", m + 34, h - m - 186, PALETTE["ink_soft"], 12, font_name=FONT_MONO),
    ]

    view.title = CrispText(
        "СВИДЕТЕЛИ КОЛОБКА",
        cx,
        h - 168,
        PALETTE["ink"],
        36,
        anchor_x="center",
        bold=True,
        font_name=FONT_POSTER,
    )
    view.title_line = CrispText(
        "Детективная хроника  ·  Совхоз «Заря-12»",
        cx,
        h - 208,
        PALETTE["red_dim"],
        14,
        anchor_x="center",
        bold=True,
        font_name=FONT_BOOK,
    )

    # Спокойная центральная колонка кнопок
    bw, bh, gap = 380, 44, 12
    btn_x = cx - bw // 2
    top_y = h - 294
    view.buttons = [
        UIButton(
            btn_x,
            top_y,
            bw,
            bh,
            "Начать новую смену",
            "new_game",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=14,
            font_name=FONT_HEADER,
        ),
        UIButton(
            btn_x,
            top_y - (bh + gap),
            bw,
            bh,
            "Продолжить из дела",
            "load_game",
            bg_color=PALETTE["paper_soft"],
            hover_color=PALETTE["paper"],
            border_color=PALETTE["folder_dark"],
            font_size=13,
            font_name=FONT_HEADER,
        ),
        UIButton(
            btn_x,
            top_y - (bh + gap) * 2,
            bw,
            bh,
            "Архив грамот и достижений",
            "show_ach",
            bg_color=PALETTE["paper_aged"],
            hover_color=PALETTE["paper_soft"],
            border_color=PALETTE["folder_dark"],
            font_size=13,
            font_name=FONT_HEADER,
        ),
        UIButton(
            btn_x,
            top_y - (bh + gap) * 3,
            bw,
            bh,
            "Покинуть кабинет",
            "quit",
            bg_color=PALETTE["paper_dark"],
            hover_color=PALETTE["paper_aged"],
            border_color=PALETTE["folder_dark"],
            font_size=13,
            font_name=FONT_HEADER,
        ),
    ]

    # Пара тихих дополнительных кнопок под основным блоком
    sec_y = top_y - (bh + gap) * 4 - 10
    sec_w = 248
    sec_gap = 18
    sec_start = cx - (sec_w * 2 + sec_gap) // 2
    view.buttons.append(
        UIButton(
            sec_start,
            sec_y,
            sec_w,
            34,
            "Записать голос «Следующий»",
            "voice_setup",
            bg_color=PALETTE["paper_aged"],
            hover_color=PALETTE["paper_soft"],
            border_color=PALETTE["paper_rule"],
            text_color=PALETTE["ink_soft"],
            font_size=12,
            font_name=FONT_BOOK,
        )
    )
    view.buttons.append(
        UIButton(
            sec_start + sec_w + sec_gap,
            sec_y,
            sec_w,
            34,
            "Вводная справка по делу",
            "toggle_brief",
            bg_color=PALETTE["paper_aged"],
            hover_color=PALETTE["paper_soft"],
            border_color=PALETTE["paper_rule"],
            text_color=PALETTE["ink_soft"],
            font_size=12,
            font_name=FONT_BOOK,
        )
    )

    view.epigraph = CrispText(
        "«Тишина в тайге обманчива. Особенно в октябре восемьдесят шестого.»",
        cx,
        130,
        PALETTE["ink_soft"],
        15,
        anchor_x="center",
        font_name=FONT_HAND,
    )
    view.footer = CrispText(
        "СОСТАВЛЕНО: старший лейтенант __________________       УТВЕРЖДАЮ: __________________",
        cx,
        94,
        PALETTE["ink_soft"],
        12,
        anchor_x="center",
        font_name=FONT_MONO,
    )
    view.info_text = CrispText(
        "",
        cx,
        68,
        PALETTE["red_dim"],
        12,
        anchor_x="center",
        anchor_y="top",
        align="center",
        multiline=True,
        width=max(420, w - 200),
        bold=True,
        font_name=FONT_BODY,
    )

    sx, sy = view.stamp_pos
    view.stamp_label = CrispText(
        "УТВЕРЖДЕНО", sx, sy, PALETTE["red_dim"], 13, anchor_x="center", bold=True, font_name=FONT_HEADER
    )
    view.stamp_sub = CrispText(
        "РОВД · ЗАРЯ-12", sx, sy - 19, PALETTE["red_dim"], 12, anchor_x="center", bold=True, font_name=FONT_MONO
    )
    view.stamp_date = CrispText(
        "12 / X / 1986", sx, sy - 37, PALETTE["red_dim"], 12, anchor_x="center", font_name=FONT_MONO
    )

    # Модальное окно справки через общий ModalFrame
    view.brief_modal = ModalFrame(
        w, h, 760, 396, "Справка по делу № 14/1986", theme="paper", subtitle="Пропажа лейтенанта Громова"
    )
    bc = view.brief_modal.content_rect
    view.brief_title = view.brief_modal.title_txt
    view.brief_body = CrispText(
        (
            "Три дня назад участковый лейтенант Пётр Громов ушёл в ночной обход лесной просеки "
            "и не вернулся. Дорога на райцентр размыта, связь с областью оборвана.\n\n"
            "В совхозе «Заря-12» остались одиннадцать жителей. Трое из них тайно возрождают "
            "голодный обряд 1934 года и жгут ночную печь, а две враждующие группировки — "
            "«Артель самогонщиков» и «Кружок интеллигенции» — рвутся к большинству в Совете.\n\n"
            "Работайте через дежурный стол: вызывайте свидетелей по телефону, сверяйте "
            "показания в блокноте, направляйте оперативников по карте и помните — кому вы "
            "отдаёте чужие улики, тот и продиктует судьбу посёлка."
        ),
        bc.x + 12,
        bc.top - 12,
        PALETTE["ink"],
        13,
        width=max(320, int(bc.w) - 24),
        multiline=True,
        max_lines=10,
        anchor_y="top",
        font_name=FONT_BODY,
    )
    view.brief_close_btn = view.brief_modal.close_btn

    # Модальное окно записи голоса через общий ModalFrame
    view.voice_modal = ModalFrame(
        w, h, 700, 356, "Запись голоса дежурного", theme="paper", subtitle="Сигнал «Следующий»"
    )
    vc = view.voice_modal.content_rect
    view.voice_title = view.voice_modal.title_txt
    view.voice_hint = CrispText(
        (
            "Нажмите «Записать», чётко скажите: СЛЕДУЮЩИЙ, затем нажмите «Остановить».\n"
            "Тишина по краям обрезается автоматически (максимум 6 секунд).\n"
            "Этот голос будет звучать при вызове каждого следующего посетителя."
        ),
        vc.x + 12,
        vc.top - 14,
        PALETTE["ink"],
        13,
        width=max(320, int(vc.w) - 24),
        multiline=True,
        max_lines=4,
        anchor_y="top",
        font_name=FONT_BODY,
    )
    view.voice_status = CrispText(
        "",
        vc.cx,
        vc.y + 112,
        PALETTE["ink_soft"],
        13,
        anchor_x="center",
        anchor_y="center",
        multiline=True,
        align="center",
        width=max(320, int(vc.w) - 36),
        font_name=FONT_MONO,
    )
    vb_w, vb_gap = 220, 20
    vb_start = round(vc.cx - (vb_w * 2 + vb_gap) * 0.5)
    view.voice_rec_btn = UIButton(
        vb_start,
        vc.y + 26,
        vb_w,
        40,
        "Записать",
        "voice_rec",
        bg_color=PALETTE["red_dim"],
        hover_color=PALETTE["stamp_red"],
        border_color=PALETTE["folder_dark"],
        text_color=PALETTE["paper"],
        font_size=13,
        font_name=FONT_HEADER,
    )
    view.voice_del_btn = UIButton(
        vb_start + vb_w + vb_gap,
        vc.y + 26,
        vb_w,
        40,
        "Удалить запись",
        "voice_del",
        bg_color=PALETTE["paper_dark"],
        hover_color=PALETTE["paper_soft"],
        border_color=PALETTE["folder_dark"],
        font_size=13,
        font_name=FONT_HEADER,
    )
    view.voice_close_btn = view.voice_modal.close_btn
    view._refresh_voice_status()
