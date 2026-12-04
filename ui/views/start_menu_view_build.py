"""
Постройка виджетов StartMenuView из layout-конфига (вынесено из start_menu_view.py).
"""

import threading

from data.config_loader import get_ui_layout_section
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
    view.margin = int(lay.get("margin", 26))
    bt_pos = lay.get("banner_title_pos", [view.screen_w // 2, view.screen_h - 48])
    bs_pos = lay.get("banner_sub_pos", [view.screen_w // 2, view.screen_h - 78])
    t_pos = lay.get("title_pos", [view.screen_w // 2, view.screen_h - 168])
    tl_pos = lay.get("title_line_pos", [view.screen_w // 2, view.screen_h - 210])
    b_rect = lay.get("btn_rect", [view.screen_w // 2 - 215, 396, 430, 44])
    b_step = int(lay.get("btn_step", 54))
    br_rect = lay.get("brief_btn", [view.screen_w // 2 - 170, 178, 340, 36])
    ep_pos = lay.get("epigraph_pos", [view.screen_w // 2, 134])
    ft_pos = lay.get("footer_pos", [view.screen_w // 2, 98])
    inf_pos = lay.get("info_pos", [view.screen_w // 2, 74])
    st_pos = lay.get("stamp_pos", [view.screen_w - 156, view.screen_h - 154])
    em_pos = lay.get("emblem_pos", [view.screen_w - 152, view.screen_h - 182])
    view.stamp_pos = (int(st_pos[0]), int(st_pos[1]))
    view.emblem_pos = (int(em_pos[0]), int(em_pos[1]))

    # Бумага только из кэша; если не готова — фоновым рендером (без фриза открытия меню).
    view._paper_size = (view.screen_w - view.margin * 2, view.screen_h - view.margin * 2)
    view.paper_tex = (
        view.loader.get_cached_soviet_paper_texture(*view._paper_size, tone="paper")
        if view.loader
        else None
    )
    if view.loader and view.paper_tex is None:
        view.loader.request_soviet_paper_texture(*view._paper_size, tone="paper")
    view.emblem_tex = view.loader.get_svg_soviet_emblem(76) if view.loader else None
    view.seal_tex = view.loader.get_svg_wax_seal(132) if view.loader else None
    view.divider_tex = view.loader.get_svg_divider(560, 22) if view.loader else None
    view.show_brief = False
    view.show_voice = False
    view._voice_thread: threading.Thread | None = None
    view._voice_result: tuple[object, str | None] | None = None
    view._voice_stop: threading.Event | None = None

    view.banner_title = CrispText(
        "СЕЛЬСКИЙ СОВЕТ НАРОДНЫХ ДЕПУТАТОВ  ·  ОТДЕЛЕНИЕ МИЛИЦИИ  ·  с. «ЗАРЯ-12»",
        int(bt_pos[0]),
        int(bt_pos[1]),
        PALETTE["gold"],
        15,
        anchor_x="center",
        anchor_y="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    view.banner_sub = CrispText(
        "РАЙОННЫЙ ОТДЕЛ ВНУТРЕННИХ ДЕЛ  ·  ОСОБОЕ ДЕЛОПРОИЗВОДСТВО  ·  ОКТЯБРЬ 1986",
        int(bs_pos[0]),
        int(bs_pos[1]),
        PALETTE["paper"],
        12,
        anchor_x="center",
        anchor_y="center",
        font_name=FONT_BOOK,
    )

    view.grif_lines = [
        CrispText(
            "ЭКЗ. № 1",
            56,
            view.screen_h - 134,
            PALETTE["red_dim"],
            13,
            bold=True,
            font_name=FONT_BOOK,
        ),
        CrispText(
            "СТРОГО СЕКРЕТНО",
            56,
            view.screen_h - 160,
            PALETTE["red_dim"],
            13,
            bold=True,
            font_name=FONT_HEADER,
        ),
        CrispText(
            "ДЕЛО № 14/1986",
            56,
            view.screen_h - 184,
            PALETTE["ink_soft"],
            12,
            bold=True,
            font_name=FONT_MONO,
        ),
        CrispText(
            "Инв. № 408 · 12.X.86",
            56,
            view.screen_h - 206,
            PALETTE["ink_soft"],
            12,
            font_name=FONT_MONO,
        ),
    ]

    view.title = CrispText(
        "СВИДЕТЕЛИ КОЛОБКА",
        int(t_pos[0]),
        int(t_pos[1]),
        PALETTE["ink"],
        36,
        anchor_x="center",
        bold=True,
        font_name=FONT_POSTER,
    )
    view.title_line = CrispText(
        "ДЕТЕКТИВНАЯ ХРОНИКА  ·  СОВХОЗ «ЗАРЯ-12»",
        int(tl_pos[0]),
        int(tl_pos[1]),
        PALETTE["red_dim"],
        15,
        anchor_x="center",
        bold=True,
        font_name=FONT_BOOK,
    )

    view.epigraph = CrispText(
        "«Тишина в тайге обманчива. Особенно в октябре восемьдесят шестого.»",
        int(ep_pos[0]),
        int(ep_pos[1]),
        PALETTE["ink_soft"],
        16,
        anchor_x="center",
        font_name=FONT_HAND,
    )
    view.footer = CrispText(
        "СОСТАВЛЕНО: ст. лейтенант __________________       УТВЕРЖДАЮ: __________________",
        int(ft_pos[0]),
        int(ft_pos[1]),
        PALETTE["ink_soft"],
        12,
        anchor_x="center",
        font_name=FONT_MONO,
    )
    view.info_text = CrispText(
        "",
        int(inf_pos[0]),
        int(inf_pos[1]),
        PALETTE["red_dim"],
        12,
        anchor_x="center",
        anchor_y="top",
        align="center",
        multiline=True,
        width=1040,
        bold=True,
        font_name=FONT_BODY,
    )

    btn_x, btn_y, bw, bh = int(b_rect[0]), int(b_rect[1]), int(b_rect[2]), int(b_rect[3])
    view.buttons = [
        UIButton(
            btn_x,
            btn_y,
            bw,
            bh,
            ">>  Начать новую смену",
            "new_game",
            bg_color=PALETTE["paper"],
            hover_color=(250, 238, 210),
            border_color=PALETTE["red_dim"],
            font_size=14,
            font_name=FONT_HEADER,
        ),
        UIButton(
            btn_x,
            btn_y - b_step,
            bw,
            bh,
            ">>  Продолжить из дела (SQLite)",
            "load_game",
            bg_color=PALETTE["paper_dark"],
            hover_color=PALETTE["paper"],
            font_size=13,
            font_name=FONT_HEADER,
        ),
        UIButton(
            btn_x,
            btn_y - b_step * 2,
            bw,
            bh,
            ">>  Архив грамот и достижений",
            "show_ach",
            bg_color=PALETTE["paper_dark"],
            hover_color=PALETTE["paper"],
            font_size=13,
            font_name=FONT_HEADER,
        ),
        UIButton(
            btn_x,
            btn_y - b_step * 3,
            bw,
            bh,
            ">>  Покинуть кабинет",
            "quit",
            bg_color=PALETTE["paper_dark"],
            hover_color=(215, 185, 160),
            font_size=13,
            font_name=FONT_HEADER,
        ),
    ]
    view.buttons.append(
        UIButton(
            int(br_rect[0]) - 175,
            int(br_rect[1]),
            330,
            int(br_rect[3]),
            ">>  Записать голос «СЛЕДУЮЩИЙ»",
            "voice_setup",
            bg_color=PALETTE["folder"],
            hover_color=PALETTE["paper"],
            border_color=PALETTE["ink_soft"],
            font_size=12,
            font_name=FONT_HEADER,
        )
    )
    br_rect = [float(br_rect[0]) + 185, br_rect[1], 330, br_rect[3]]
    view.buttons.append(
        UIButton(
            int(br_rect[0]),
            int(br_rect[1]),
            int(br_rect[2]),
            int(br_rect[3]),
            ">>  Вводная справка по делу № 14/86",
            "toggle_brief",
            bg_color=PALETTE["folder"],
            hover_color=PALETTE["paper"],
            border_color=PALETTE["ink_soft"],
            font_size=12,
            font_name=FONT_HEADER,
        )
    )

    sx, sy = view.stamp_pos
    view.stamp_label = CrispText(
        "УТВЕРЖДЕНО",
        sx,
        sy,
        PALETTE["red_dim"],
        14,
        anchor_x="center",
        bold=True,
        font_name=FONT_HEADER,
    )
    view.stamp_sub = CrispText(
        "РОВД // ЗАРЯ-12",
        sx,
        sy - 20,
        PALETTE["red_dim"],
        12,
        anchor_x="center",
        bold=True,
        font_name=FONT_MONO,
    )
    view.stamp_date = CrispText(
        "12 / X / 1986",
        sx,
        sy - 40,
        PALETTE["red_dim"],
        12,
        anchor_x="center",
        font_name=FONT_MONO,
    )

    view.brief_title = CrispText(
        "СПРАВКА ПО ДЕЛУ № 14/1986 · ПРОПАЖА ЛЕЙТЕНАНТА ГРОМОВА",
        view.screen_w // 2,
        514,
        PALETTE["red_dim"],
        14,
        anchor_x="center",
        anchor_y="center",
        bold=True,
        font_name=FONT_BOOK,
    )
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
        view.screen_w // 2 - 340,
        482,
        PALETTE["ink"],
        13,
        width=680,
        multiline=True,
        max_lines=10,
        anchor_y="top",
        font_name=FONT_BODY,
    )
    view.brief_close_btn = UIButton(
        view.screen_w // 2 - 120,
        166,
        240,
        38,
        "Закрыть справку (ESC)",
        "close_brief",
        bg_color=PALETTE["red_dim"],
        hover_color=PALETTE["stamp_red"],
        text_color=PALETTE["paper"],
        font_size=12,
        font_name=FONT_HEADER,
    )

    view.voice_title: CrispText | None = None
    view.voice_hint: CrispText | None = None
    view.voice_status: CrispText | None = None
    view.voice_rec_btn: UIButton | None = None
    view.voice_del_btn: UIButton | None = None
    view.voice_close_btn: UIButton | None = None
    panel_cx = view.screen_w // 2
    view.voice_title = CrispText(
        "ЗАПИСЬ ГОЛОСА ДЕЖУРНОГО",
        panel_cx,
        496,
        PALETTE["red_dim"],
        14,
        anchor_x="center",
        anchor_y="center",
        bold=True,
        font_name=FONT_BOOK,
    )
    view.voice_hint = CrispText(
        (
            "Нажмите «Записать», чётко скажите: СЛЕДУЮЩИЙ, затем нажмите «Остановить».\n"
            "Тишина по краям обрезается автоматически (максимум 6 секунд).\n"
            "Этот голос будет звучать при вызове каждого следующего посетителя."
        ),
        panel_cx - 330,
        466,
        PALETTE["ink"],
        12,
        width=660,
        multiline=True,
        max_lines=4,
        anchor_y="top",
        font_name=FONT_BODY,
    )
    view.voice_status = CrispText(
        "",
        panel_cx,
        352,
        PALETTE["ink_soft"],
        13,
        anchor_x="center",
        anchor_y="center",
        multiline=True,
        width=640,
        font_name=FONT_MONO,
    )
    view.voice_rec_btn = UIButton(
        panel_cx - 260,
        262,
        240,
        40,
        ">>  Записать",
        "voice_rec",
        bg_color=PALETTE["red_dim"],
        hover_color=PALETTE["stamp_red"],
        text_color=PALETTE["paper"],
        font_size=12,
        font_name=FONT_HEADER,
    )
    view.voice_del_btn = UIButton(
        panel_cx + 20,
        262,
        240,
        40,
        ">>  Удалить запись",
        "voice_del",
        bg_color=PALETTE["paper_dark"],
        hover_color=PALETTE["paper"],
        font_size=12,
        font_name=FONT_HEADER,
    )
    view.voice_close_btn = UIButton(
        panel_cx - 120,
        198,
        240,
        38,
        "Закрыть (ESC)",
        "voice_close",
        bg_color=PALETTE["paper_dark"],
        hover_color=PALETTE["paper"],
        font_size=12,
        font_name=FONT_HEADER,
    )
    view._refresh_voice_status()
