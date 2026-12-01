"""Единые значения по умолчанию для JSON-конфигураций игры и редакторов."""

from copy import deepcopy
from typing import Any

DEFAULT_GAME_CONFIG: dict[str, Any] = {
    "screen": {
        "width": 1280,
        "height": 720,
        "title": "Свидетели Колобка — Оперативная часть (1986)",
        "fps": 60,
    },
    "balance": {
        "daily_call_limit": 6,
        "max_free_topics_per_visit": 2,
        "starting_bullets": 4,
        "starting_vodka": 2,
        "ammo_cost_base": 2,
        "ammo_cost_hostile": 3,
        "raid_unlock_day": 7,
        "raid_unlock_act": 3,
        "raid_unlock_ritual": 75,
        "raid_unlock_gromov_chapter": 7,
        "council_impeachment_ratio": 0.6667,
        "revolver_min_day": 3,
    },
    "ritual_stages": {
        "stage_1_max": 34,
        "stage_2_max": 69,
        "stage_3_max": 89,
        "atmosphere_text": {
            "1": "В лесу пока тихо — по просекам стелется лишь сырой октябрьский туман.",
            "2": "С просеки тянет сладкой сусловатой гарью; у мельницы по ночам скрипит колесо.",
            "3": "Мельники скупают мешками солод и сахар, по избам шепчутся о пропавших, а люди прячут глаза.",
            "4": "День Первого Хлеба вот-вот наступит. Поторопись — печь уже растоплена!",
        },
    },
}


DEFAULT_WINDOW_LAYOUT: dict[str, Any] = {
    "window": {
        "x": 640.0,
        "y": 410.0,
        "zoom": 1.12,
        "stretch_x": 1.00,
    },
    "character": {
        "x": 640.0,
        "target_y": 410.0,
        "hidden_y": -300.0,
        "scale": 0.80,
    },
    "desk_camera": {
        "desk_offset_y": -820.0,
        "slide_speed": 10.0,
    },
    "dialogue_box": {
        "x": 24,
        "y": 5,
        "w": 704,
        "h": 174,
    },
    "folder_rect": {
        "x": 746,
        "y": 5,
        "w": 510,
        "h": 174,
        "tab_h": 24,
        "tabs": ["1. Опрос", "2. Улики", "3. Меры"],
    },
    "incident_box": {
        "x": 24,
        "y": 195,
        "w": 320,
        "h": 128,
    },
    "hud_controls": {
        "hud_top_pos": [28, 690],
        "sys_toast_pos": [640, 690],
        "toggle_cam_btn": [934, 674, 158, 34],
        "end_day_btn": [1100, 674, 164, 34],
        "shoot_btn": [1048, 223, 208, 38],
    },
}


DEFAULT_DESK_LAYOUT: dict[str, Any] = {
    "desk_bg": {"x": 640.0, "y": 360.0, "scale": 1.0, "angle": 0.0, "z_index": 0},
    "map": {"x": 325.0, "y": 430.0, "scale": 1.0, "angle": 0.0, "z_index": 2},
    "notebook": {"x": 610.0, "y": 335.0, "scale": 1.0, "angle": 0.0, "z_index": 3},
    "phone": {"x": 245.0, "y": 215.0, "scale": 1.0, "angle": 0.0, "z_index": 4},
    "revolver": {"x": 860.0, "y": 285.0, "scale": 1.0, "angle": 0.0, "z_index": 4},
    "bullets": {"x": 1035.0, "y": 175.0, "scale": 1.0, "angle": 0.0, "z_index": 5},
    "_meta": {
        "drawer_handle_zone": [1150.0, 1300.0, 220.0, 440.0],
        "bullet_safe_bounds": [26.0, 1140.0, 72.0, 570.0],
    },
}


DEFAULT_DRAWER_LAYOUT: dict[str, Any] = {
    "closed_x": 1235.0,
    "open_x": 1040.0,
    "y": 340.0,
    "scale": 0.65,
    "clue_scale": 0.34,
    "clue_offsets": [
        [-55.0, 80.0],
        [55.0, 80.0],
        [-55.0, 0.0],
        [55.0, 0.0],
        [-55.0, -80.0],
        [55.0, -80.0],
    ],
    "tab_btn": {"closed_x": 1224, "open_min_x": 820, "w": 44, "h": 64, "offset_y": -32},
    "prev_btn": {"offset_x": -110, "y": 110, "w": 96, "h": 32},
    "next_btn": {"offset_x": 14, "y": 110, "w": 96, "h": 32},
    "page_txt_y": 154,
}


DEFAULT_COURT_RESIDENTS: dict[str, Any] = {
    "chairman": {
        "name": "chairman",
        "x": 150.0,
        "y": 420.0,
        "scale": 0.38,
        "flip_x": False,
        "emotion": "neutral",
        "z_index": 2,
        "crop_bottom": 0.32,
        "brightness": 0.96,
    },
    "seller": {
        "name": "seller",
        "x": 345.0,
        "y": 430.0,
        "scale": 0.36,
        "flip_x": False,
        "emotion": "neutral",
        "z_index": 2,
        "crop_bottom": 0.34,
        "brightness": 0.94,
    },
    "milkmaid": {
        "name": "milkmaid",
        "x": 540.0,
        "y": 435.0,
        "scale": 0.36,
        "flip_x": False,
        "emotion": "neutral",
        "z_index": 2,
        "crop_bottom": 0.34,
        "brightness": 0.94,
    },
    "postman": {
        "name": "postman",
        "x": 740.0,
        "y": 435.0,
        "scale": 0.36,
        "flip_x": True,
        "emotion": "neutral",
        "z_index": 2,
        "crop_bottom": 0.34,
        "brightness": 0.94,
    },
    "groom": {
        "name": "groom",
        "x": 935.0,
        "y": 430.0,
        "scale": 0.36,
        "flip_x": True,
        "emotion": "neutral",
        "z_index": 2,
        "crop_bottom": 0.34,
        "brightness": 0.94,
    },
    "geneticist": {
        "name": "geneticist",
        "x": 1130.0,
        "y": 420.0,
        "scale": 0.38,
        "flip_x": True,
        "emotion": "neutral",
        "z_index": 2,
        "crop_bottom": 0.32,
        "brightness": 0.96,
    },
    "ranger": {
        "name": "ranger",
        "x": 240.0,
        "y": 315.0,
        "scale": 0.41,
        "flip_x": False,
        "emotion": "neutral",
        "z_index": 4,
        "crop_bottom": 0.40,
        "brightness": 1.0,
    },
    "librarian": {
        "name": "librarian",
        "x": 445.0,
        "y": 315.0,
        "scale": 0.41,
        "flip_x": False,
        "emotion": "neutral",
        "z_index": 4,
        "crop_bottom": 0.40,
        "brightness": 1.0,
    },
    "mushroomer": {
        "name": "mushroomer",
        "x": 640.0,
        "y": 320.0,
        "scale": 0.41,
        "flip_x": False,
        "emotion": "neutral",
        "z_index": 4,
        "crop_bottom": 0.40,
        "brightness": 1.0,
    },
    "tractor": {
        "name": "tractor",
        "x": 840.0,
        "y": 315.0,
        "scale": 0.41,
        "flip_x": True,
        "emotion": "neutral",
        "z_index": 4,
        "crop_bottom": 0.40,
        "brightness": 1.0,
    },
    "paramedic": {
        "name": "paramedic",
        "x": 1040.0,
        "y": 315.0,
        "scale": 0.41,
        "flip_x": True,
        "emotion": "neutral",
        "z_index": 4,
        "crop_bottom": 0.40,
        "brightness": 1.0,
    },
}


DEFAULT_VILLAGE_OBJECTS: list[dict] = [
    # Луч 1 (Запад — просека, теплица, амбар, кордон)
    {"type": "house", "ray": 1, "label": "Изба №1 (Кордон)", "x": 350.0, "y": 405.0},
    {"type": "house", "ray": 1, "label": "Изба №2 (У амбара)", "x": 270.0, "y": 295.0},
    {"type": "house", "ray": 1, "label": "Изба №3 (Флигель)", "x": 430.0, "y": 265.0},
    {"type": "house", "ray": 1, "label": "Изба №4 (У гати)", "x": 305.0, "y": 175.0},
    # Луч 2 (Север — центр, контора, медпункт, ферма, МТС)
    {"type": "house", "ray": 2, "label": "Изба №5 (Сторожка)", "x": 570.0, "y": 445.0},
    {"type": "house", "ray": 2, "label": "Изба №6 (Медпункт)", "x": 710.0, "y": 445.0},
    {"type": "house", "ray": 2, "label": "Изба №7 (При ферме)", "x": 640.0, "y": 530.0},
    # Луч 3 (Восток — читальня, почта, сельпо, болото)
    {"type": "house", "ray": 3, "label": "Изба №8 (Сельпо)", "x": 850.0, "y": 395.0},
    {"type": "house", "ray": 3, "label": "Изба №9 (Читальня)", "x": 965.0, "y": 355.0},
    {"type": "house", "ray": 3, "label": "Изба №10 (Почта)", "x": 875.0, "y": 240.0},
    {"type": "house", "ray": 3, "label": "Изба №11 (У болота)", "x": 985.0, "y": 175.0},
    # Оперативные точки фракций и культа (видны на топографической карте)
    {
        "type": "intel",
        "loc_key": "lab",
        "ray": 1,
        "label": "Теплица-лаборатория",
        "x": 415.0,
        "y": 495.0,
    },
    {
        "type": "intel",
        "loc_key": "clinic",
        "ray": 2,
        "label": "Фельдшерский медпункт",
        "x": 735.0,
        "y": 515.0,
    },
    {
        "type": "intel",
        "loc_key": "archive",
        "ray": 3,
        "label": "Читальный зал и архив",
        "x": 970.0,
        "y": 445.0,
    },
    {
        "type": "moonshine",
        "loc_key": "barn",
        "ray": 1,
        "label": "Старый амбар",
        "x": 195.0,
        "y": 215.0,
    },
    {
        "type": "moonshine",
        "loc_key": "cellar",
        "ray": 2,
        "label": "Погреб у фермы",
        "x": 545.0,
        "y": 555.0,
    },
    {
        "type": "moonshine",
        "loc_key": "shed",
        "ray": 3,
        "label": "Заброшенный сарай",
        "x": 890.0,
        "y": 140.0,
    },
    {
        "type": "cult",
        "loc_key": "shrine",
        "ray": 1,
        "label": "Капище в чаще",
        "x": 175.0,
        "y": 475.0,
    },
    {
        "type": "cult",
        "loc_key": "bakery",
        "ray": 2,
        "label": "Потайная печь на просеке",
        "x": 640.0,
        "y": 605.0,
    },
    {
        "type": "cult",
        "loc_key": "glade",
        "ray": 3,
        "label": "Сгоревшая мельница 1934 г.",
        "x": 1075.0,
        "y": 295.0,
    },
]


DEFAULT_VILLAGE_MAP: dict[str, Any] = {
    "cx": 520.0,
    "cy": 370.0,
    "rays": [],
    "objects": deepcopy(DEFAULT_VILLAGE_OBJECTS),
}


DEFAULT_UI_LAYOUT: dict[str, Any] = {
    "screen": {"width": 1280, "height": 720},
    "start_menu": {
        "margin": 26,
        "banner_title_pos": [640, 672],
        "banner_sub_pos": [640, 642],
        "title_pos": [640, 552],
        "title_line_pos": [640, 510],
        "btn_rect": [425, 396, 430, 44],
        "btn_step": 54,
        "brief_btn": [470, 178, 340, 36],
        "epigraph_pos": [640, 134],
        "footer_pos": [640, 98],
        "info_pos": [640, 74],
        "stamp_pos": [1124, 566],
        "emblem_pos": [1124, 566],
    },
    "intro": {
        "frame_rect": [0, 0, 1280, 720],
        "text_panel_rect": [140, 68, 1000, 150],
        "title_pos": [640, 192],
        "text_pos": [640, 162],
        "hint_pos": [640, 32],
        "next_btn": [490, 20, 300, 44],
        "skip_btn": [1085, 664, 170, 36],
    },
    "morning_report": {
        "paper_rect": [155, 274, 970, 322],
        "calendar_pos": [34, 598],
        "danger_title_pos": [698, 652],
        "sheet_header_pos": [188, 579],
        "report_pos": [188, 544],
        "page_info_pos": [1102, 286],
        "findings_box": [155, 166, 970, 98],
        "findings_header_pos": [188, 244],
        "findings_pos": [188, 222],
        "note_box": [155, 76, 970, 80],
        "note_pos": [188, 144],
        "page_btn": [155, 20, 270, 42],
        "next_btn": [460, 20, 390, 42],
    },
    "court": {
        "header_pos": [24, 696],
        "standing_pos": [24, 669],
        "feedback_pos": [640, 612],
        "calendar_pos": [1172, 548],
        "console_rect": [0, 0, 1280, 196],
        "dossier_panel": [14, 14, 800, 172],
        "sel_pos": [32, 166],
        "log_pos": [32, 136],
        "exile_btn": [830, 134, 424, 40],
        "present_clue_btn": [830, 82, 424, 40],
        "to_duty_btn": [830, 24, 424, 44],
        "picker_title_pos": [640, 524],
    },
    "evening": {
        "top_bar_pos": [28, 698],
        "note_panel": [28, 584, 1224, 80],
        "roster_panel": [28, 92, 444, 478],
        "roster_origin": [52, 496],
        "roster_row_step": 36,
        "action_panel": [490, 92, 436, 478],
        "open_radio_btn": [504, 292, 408, 36],
        "hayloft_btn": [504, 248, 408, 36],
        "psycho_btn": [504, 204, 408, 36],
        "raid_btn": [504, 102, 408, 38],
        "shop_panel": [940, 92, 312, 478],
        "shop_origin": [952, 392],
        "shop_row_step": 36,
        "calendar_pos": [1148, 108],
        "status_pos": [956, 290],
        "start_night_btn": [906, 24, 346, 44],
    },
    "raid": {
        "top_bar_pos": [28, 698],
        "paper_rect": [210, 104, 860, 520],
        "calendar_pos": [44, 564],
        "sheet_title_pos": [640, 606],
        "briefing_pos": [240, 566],
        "allies_pos": [240, 488],
        "stage_btn_rect": [240, 224, 800, 40],
        "stage_btn_gap": 48,
        "back_btn": [460, 44, 360, 40],
    },
    "hayloft": {
        "title_pos": [640, 674],
        "text_panel": [150, 82, 980, 168],
        "body_pos": [640, 236],
        "page_pos": [1110, 96],
        "back_btn": [460, 24, 360, 44],
    },
    "ending": {
        "margin": 26,
        "header_pos": [640, 618],
        "desc_pos": [482, 590],
        "grif_pos": [48, 674],
        "photo_frame": [918, 408, 306, 194],
        "seal_pos": [1132, 96],
        "sheet_btn": [72, 42, 330, 44],
        "arcs_page_btn": [416, 42, 224, 44],
        "menu_btn": [654, 42, 276, 44],
    },
    "notebook_overlay": {
        "margin": 18,
        "close_btn": [1084, 652, 148, 34],
        "tabs_y": 608,
        "tab_h": 28,
        "tab_specs": [
            ["tab:dossier", 56, 224, "1. Досье жителей"],
            ["tab:leads", 288, 224, "2. Улики и зацепки"],
            ["tab:board", 520, 232, "3. Совет посёлка"],
            ["tab:gromov", 760, 232, "4. Записки Громова"],
            ["tab:facts", 1000, 230, "5. Протокол и сверка"],
        ],
        "compare_btn": [492, 48, 340, 38],
        "auto_contradict_btn": [474, 48, 412, 36],
        "tooltip_bg": [492, 98, 728, 102],
    },
    "phone_overlay": {
        "box_w": 840,
        "box_h": 604,
        "close_btn_offset": [250, 256, 146, 36],
        "confirm_btn_offset": [56, -270, 340, 44],
        "list_offset": [-358, 196, 388, 32],
        "list_step": 42,
    },
    "radio_overlay": {
        "box_w": 880,
        "box_h": 592,
        "vfd_padding": [32, 436, 290, 48],
        "switch_start_offset_y": 230,
        "switch_step": 56,
        "close_btn_offset": [32, 14, 404, 38],
        "target_x_offset": 464,
        "target_w": 376,
        "target_start_y_offset": 394,
        "target_step": 33,
    },
    "map_overlay": {
        "close_btn": [1105, 666, 150, 38],
        "tracks_btn": [26, 666, 290, 38],
        "sector_lbl_pos": [332, 685],
        "map_title_pos": [66, 628],
        "legend_pos": [640, 54],
    },
}


DEFAULT_ENDINGS_CONFIG: dict[str, Any] = {
    "endings": {
        "victory_cult_destroyed_gromov_saved": {
            "title": "ПОСТАНОВЛЕНИЕ: ДЕЛО ЗАКРЫТО · ЛЕЙТЕНАНТ ГРОМОВ СПАСЁН",
            "default_summary": (
                "Все трое сектантов обезврежены. Тайная печь на просеке потушена до первого наста — и в каменном "
                "подклете открылась страшная правда: Громова держали живым на сладкой сусловатой болтушке, чтобы его "
                "кровь и тело стали живой закваской для Первого Хлеба. Вы вытащили напарника живым и спасли «Зарю-12»."
            ),
            "is_victory": True,
            "accent_key": "baize",
            "image_files": [
                "endings/victory_cult_destroyed_gromov_saved.png",
                "endings/victory_cult_destroyed_gromov_saved.jpg",
                "endings/victory_gromov_saved.png",
                "endings/victory_gromov_saved.jpg",
                "desk_ready/ending_victory_gromov_saved.png",
            ],
            "fallback_images": ["endings/victory_default.png", "endings/victory_default.jpg"],
            "image_caption": "АРХИВНОЕ ФОТО: ОСВОБОЖДЕНИЕ ЛЕЙТЕНАНТА ГРОМОВА",
        },
        "victory_cult_destroyed": {
            "title": "ПОСТАНОВЛЕНИЕ: ДЕЛО ЗАКРЫТО · КУЛЬТ ЛИКВИДИРОВАН",
            "default_summary": (
                "Все трое фанатиков обезврежены, каменная печь Первого Хлеба разрушена. В чане у самого устья "
                "обнаружили полуживого Громова — сектанты уже перевели его на сладкую закваску, готовя из участкового "
                "живые дрожжи обряда. Посёлок «Заря-12» спасён, а записки Громова легли в основу трибунала."
            ),
            "is_victory": True,
            "accent_key": "baize",
            "image_files": [
                "endings/victory_cult_destroyed.png",
                "endings/victory_cult_destroyed.jpg",
                "desk_ready/ending_victory_cult.png",
            ],
            "fallback_images": ["endings/victory_default.png", "endings/victory_default.jpg"],
            "image_caption": "АРХИВНОЕ ФОТО: ЛИКВИДАЦИЯ КАПИЩА НА ПРОСЕКЕ",
        },
        "victory_bloody_purge": {
            "title": "ПОСТАНОВЛЕНИЕ: КУЛЬТ СЛОМЛЕН · НАЗНАЧЕНО СЛУЖЕБНОЕ РАЗБИРАТЕЛЬСТВО",
            "default_summary": (
                "Ячейка Культа уничтожена, а страшная тайна закваски в мельничной печи пресечена, но бессудная "
                "стрельба в дежурке не осталась незамеченной. Районная прокуратура открыла проверку ваших методов."
            ),
            "is_victory": True,
            "accent_key": "red_dim",
            "image_files": [
                "endings/victory_bloody_purge.png",
                "endings/victory_bloody_purge.jpg",
                "desk_ready/ending_victory_purge.png",
            ],
            "fallback_images": ["endings/victory_default.png", "endings/victory_default.jpg"],
            "image_caption": "ПРОТОКОЛ ОСМОТРА: ПРЕВЫШЕНИЕ ПОЛНОМОЧИЙ",
        },
        "defeat_ritual_complete": {
            "title": "ПОСТАНОВЛЕНИЕ: РИТУАЛ ЗАВЕРШЁН · СВЯЗЬ С «ЗАРЁЙ-12» ПОТЕРЯНА",
            "default_summary": (
                "Печь разожгли перед первыми заморозками, спустив живую закваску из тела Громова в общий чан. "
                "Над тайгой поднялся сладковатый пар, а утренний патруль нашёл пустые избы и ещё тёплый чёрный каравай на столе сельсовета."
            ),
            "is_victory": False,
            "accent_key": "red_dim",
            "image_files": [
                "endings/defeat_ritual_complete.png",
                "endings/defeat_ritual_complete.jpg",
                "desk_ready/ending_defeat_ritual.png",
            ],
            "fallback_images": ["endings/defeat_default.png", "endings/defeat_default.jpg"],
            "image_caption": "СНИМОК ПАТРУЛЯ: ПУСТОЙ СЕЛЬСОВЕТ «ЗАРИ-12»",
        },
        "defeat_council_shame": {
            "title": "ПОСТАНОВЛЕНИЕ: ОТСТРАНЁН РЕШЕНИЕМ СОВЕТА",
            "default_summary": (
                "Совет деревни двумя третями голосов потребовал вашего немедленного отстранения. "
                "Приказ подшит в дело, печать поставлена."
            ),
            "is_victory": False,
            "accent_key": "red_dim",
            "image_files": [
                "endings/defeat_council_shame.png",
                "endings/defeat_council_shame.jpg",
                "desk_ready/ending_defeat_council.png",
            ],
            "fallback_images": ["endings/defeat_default.png", "endings/defeat_default.jpg"],
            "image_caption": "ВЫПИСКА ИЗ ПРОТОКОЛА ЗАСЕДАНИЯ СОВЕТА",
        },
        "defeat_shame_exile": {
            "title": "ПОСТАНОВЛЕНИЕ: ОТСТРАНЁН РЕШЕНИЕМ СОВЕТА",
            "default_summary": "Больше двух третей жителей выступили против ваших методов.",
            "is_victory": False,
            "accent_key": "red_dim",
            "image_files": [
                "endings/defeat_shame_exile.png",
                "endings/defeat_shame_exile.jpg",
            ],
            "fallback_images": ["endings/defeat_default.png", "endings/defeat_default.jpg"],
            "image_caption": "ПРОТОКОЛ ОТСТРАНЕНИЯ СЛЕДОВАТЕЛЯ",
        },
        "defeat_impeached_moonshiners": {
            "title": "ПОСТАНОВЛЕНИЕ: ПРЕВЫШЕНИЕ ПОЛНОМОЧИЙ (САМОГОНЩИКИ)",
            "default_summary": (
                "Укрепившаяся в Совете группировка самогонщиков добилась вашего смещения, закрыв следствие по делу Громова."
            ),
            "is_victory": False,
            "accent_key": "red_dim",
            "image_files": [
                "endings/defeat_impeached_moonshiners.png",
                "endings/defeat_impeached_moonshiners.jpg",
            ],
            "fallback_images": ["endings/defeat_default.png", "endings/defeat_default.jpg"],
            "image_caption": "АРХИВНОЕ ДОСЬЕ: СМЕЩЕНИЕ ПОД ДАВЛЕНИЕМ АРТЕЛИ",
        },
        "defeat_impeached_intelligentsia": {
            "title": "ПОСТАНОВЛЕНИЕ: СМЕЩЕНИЕ ПО ТРЕБОВАНИЮ КРУЖКА ИНТЕЛЛИГЕНЦИИ",
            "default_summary": (
                "Укрепившаяся в Совете интеллигенция объявила дело сфабрикованным и отстранила вас от должности."
            ),
            "is_victory": False,
            "accent_key": "red_dim",
            "image_files": [
                "endings/defeat_impeached_intelligentsia.png",
                "endings/defeat_impeached_intelligentsia.jpg",
            ],
            "fallback_images": ["endings/defeat_default.png", "endings/defeat_default.jpg"],
            "image_caption": "АРХИВНОЕ ДОСЬЕ: ОТЗЫВ ПОЛНОМОЧИЙ",
        },
    }
}
