"""Единые дизайн-токены (СССР 1986): бумага, картон, бакелит, сукно и читаемый контраст.

Принцип: много спокойного воздуха, чёткая иерархия, разделение светлой
(бумажной) и тёмной (бакелитово-суконной) тем, чтобы ни одна подпись не терялась.
"""

from __future__ import annotations

from ui.crisp_text.measure import estimate_line_step

PALETTE: dict[str, tuple[int, int, int]] = {
    # Бумага и картон (светлая тема)
    "paper": (238, 229, 198),          # тёплая архивная бумага (чуть чище и светлее для контраста)
    "paper_soft": (244, 237, 212),     # верхний светлый лист / карточка
    "paper_dark": (219, 204, 159),     # состаренный картон / неактивный ярлычок
    "paper_aged": (228, 217, 179),     # промежуточный архивный лист
    "paper_rule": (184, 169, 134),     # мягкая линовка бланка
    "margin_red": (172, 68, 56),       # красное поле скоросшивателя
    "folder": (186, 163, 120),         # переплётный картон
    "folder_dark": (106, 79, 52),      # тёмно-коричневая рамка папки
    # Чернила (светлая тема)
    "ink": (28, 22, 17),               # основные чернила (высокий контраст)
    "ink_soft": (74, 60, 46),          # вторичные чернила (усилен контраст против 82,68,52)
    "ink_muted": (108, 92, 72),        # приглушённые подписи / disabled на бумаге
    # Акценты
    "stamp_red": (162, 34, 28),        # мастичная/сургучная печать
    "red_dim": (132, 32, 26),          # бордовый заголовок на бумаге
    "red_on_dark": (234, 114, 98),     # контрастный тревожный акцент на тёмном фоне
    "gold": (198, 158, 72),            # латунь / рамки
    "amber_dial": (238, 186, 92),      # тёплый янтарь на тёмном фоне
    "shadow": (14, 12, 10),
    "banner_red": (112, 24, 20),
    # Тёмные поверхности (стол, сукно, бакелит)
    "panel_dark": (20, 19, 17),
    "slate_dark": (27, 29, 25),
    "slate_card": (35, 37, 32),
    "slate_btn": (46, 50, 42),
    "slate_hover": (66, 73, 60),
    "slate_border": (108, 101, 84),
    "baize": (36, 66, 48),             # зелёное сукно
    "baize_deep": (26, 48, 35),
    "baize_hover": (50, 88, 65),
    "bakelite": (34, 29, 25),
    "bakelite_hi": (62, 53, 44),
    "cork": (122, 92, 62),             # тёплая пробковая доска
    "cork_dark": (84, 62, 42),
    # Индикаторы (чётко читаются и на бумаге, и на тёмном)
    "ok_green": (46, 114, 66),         # на бумаге: алиби / подтверждено
    "ok_on_dark": (136, 212, 144),     # на тёмном фоне
    "warn_amber": (176, 112, 28),      # на бумаге: настороже / подозреваю
    "vfd_green": (138, 214, 148),
    "vfd_bg": (18, 28, 22),
    # Цвета статусов фотокарточек
    "photo_frame": (244, 239, 224),
    "photo_border": (146, 130, 104),
    "charred_bg": (58, 48, 40),
    "charred_fg": (196, 176, 146),
}

SURFACES = {
    "paper": {
        "bg": PALETTE["paper"],
        "card": PALETTE["paper_soft"],
        "card_alt": PALETTE["paper_aged"],
        "fg": PALETTE["ink"],
        "fg_soft": PALETTE["ink_soft"],
        "fg_accent": PALETTE["red_dim"],
        "border": PALETTE["folder_dark"],
        "border_soft": PALETTE["paper_rule"],
    },
    "dark": {
        "bg": PALETTE["slate_dark"],
        "card": PALETTE["slate_card"],
        "card_alt": PALETTE["bakelite"],
        "fg": PALETTE["paper"],
        "fg_soft": PALETTE["paper_dark"],
        "fg_accent": PALETTE["amber_dial"],
        "border": PALETTE["slate_border"],
        "border_soft": PALETTE["bakelite_hi"],
    },
    "baize": {
        "bg": PALETTE["baize"],
        "card": PALETTE["baize_deep"],
        "card_alt": PALETTE["baize_hover"],
        "fg": PALETTE["paper"],
        "fg_soft": PALETTE["paper_dark"],
        "fg_accent": PALETTE["amber_dial"],
        "border": PALETTE["gold"],
        "border_soft": PALETTE["slate_border"],
    },
}

# Отступы (ритм 4 px — достаточно воздуха без пустыни)
SPACE = {
    "xs": 4,
    "sm": 8,
    "md": 12,
    "lg": 18,
    "xl": 24,
    "xxl": 32,
}

RADIUS = {
    "none": 0,
    "sm": 2,
}

TYPE_SCALE = {
    "display": 32,
    "h1": 18,
    "h2": 15,
    "title": 14,
    "body": 13,
    "ui": 12,
    "caption": 11,
    "micro": 10,
}

# Советские ретро-шрифты с засечками и машинописный моноширинный
FONT_POSTER = ("Russo One", "PT Serif", "DejaVu Serif")
FONT_DISPLAY = ("Oranienbaum", "PT Serif", "Georgia", "DejaVu Serif")
FONT_BOOK = ("PT Serif", "Oranienbaum", "Georgia", "DejaVu Serif")
FONT_HAND = ("Marck Script", "PT Serif", "Georgia", "DejaVu Serif")
FONT_CONDENSED = ("PT Sans Narrow", "Russo One", "PT Serif", "DejaVu Serif")
FONT_SANS = ("PT Serif", "Oranienbaum", "Georgia", "DejaVu Serif")
FONT_HEADER = ("PT Serif", "Oranienbaum", "Russo One", "DejaVu Serif")
FONT_BODY = ("PT Serif", "Georgia", "Liberation Serif", "DejaVu Serif")
FONT_MONO = ("PT Mono", "Courier Prime", "Courier New", "Liberation Mono", "DejaVu Sans Mono")


def line_step_for(font_size: int) -> int:
    """Шаг горизонтальной линовки, строго согласованный с рендером текста."""
    return estimate_line_step(font_size)
