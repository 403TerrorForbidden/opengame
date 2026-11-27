"""Цветовая палитра (СССР 1986), типографика и загрузка советских шрифтов."""

from pathlib import Path

try:
    import arcade
except ImportError:  # pragma: no cover - допускаем headless unit-тесты
    arcade = None  # type: ignore

from core.logging_config import get_logger

logger = get_logger(__name__)

# Палитра позднего СССР (1986): пожелтевшая архивная бумага, тёмно-коричневый картон, сургуч, бакелит, сукно
PALETTE = {
    "paper":        (234, 224, 184),  # #EAE0B8 тёплая пожелтевшая бумага
    "paper_dark":   (216, 199, 148),  # #D8C794 состаренный картон / неактивный ярлычок
    "paper_aged":   (226, 213, 170),  # промежуточный архивный лист
    "paper_rule":   (174, 158, 124),  # тонкая линовка бланка
    "margin_red":   (166, 62, 50),    # красное поле скоросшивателя
    "folder":       (188, 164, 118),  # тёплый переплётный картон
    "folder_dark":  (102, 74, 48),    # тёмно-коричневая рамка папки
    "ink":          (28, 22, 17),     # чернила (глубокий коричнево-чёрный)
    "ink_soft":     (82, 68, 52),     # выцветшие чернила / карандаш
    "stamp_red":    (158, 34, 28),    # канцелярская сургучная / мастичная печать
    "red_dim":      (124, 30, 24),
    "gold":         (192, 152, 68),
    "shadow":       (14, 12, 10),
    "banner_red":   (112, 24, 20),
    "panel_dark":   (20, 20, 18),
    "slate_dark":   (26, 28, 25),
    "slate_btn":    (44, 48, 41),
    "slate_hover":  (64, 70, 58),
    "slate_border": (102, 96, 80),
    "baize":        (36, 64, 47),
    "baize_hover":  (50, 86, 64),
    "bakelite":     (34, 29, 25),
    "bakelite_hi":  (58, 50, 42),
    "amber_dial":   (232, 178, 84),
    "vfd_green":    (138, 214, 148),  # люминофор шкалы и индикатора советской рации
    "vfd_bg":       (18, 28, 22),
}

# Советские ретро-шрифты с засечками и машинописный моноширинный
FONT_POSTER    = ("Russo One", "PT Serif", "DejaVu Serif")
FONT_DISPLAY   = ("Oranienbaum", "PT Serif", "Georgia", "DejaVu Serif")
FONT_BOOK      = ("PT Serif", "Oranienbaum", "Georgia", "DejaVu Serif")
FONT_HAND      = ("Marck Script", "PT Serif", "Georgia", "DejaVu Serif")
FONT_CONDENSED = ("PT Sans Narrow", "Russo One", "PT Serif", "DejaVu Serif")
FONT_SANS      = ("PT Serif", "Oranienbaum", "Georgia", "DejaVu Serif")
FONT_HEADER    = ("PT Serif", "Oranienbaum", "Russo One", "DejaVu Serif")
FONT_BODY      = ("PT Serif", "Georgia", "Liberation Serif", "DejaVu Serif")
FONT_MONO      = ("PT Mono", "Courier Prime", "Courier New", "Liberation Mono", "DejaVu Sans Mono")


def clip_text(text: str, max_chars: int) -> str:
    """Аккуратная обрезка текста с многоточием по целым символам."""
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max_chars]
    return text[: max_chars - 1].rstrip() + "…"


def _clamp_rgb(r: float, g: float, b: float) -> tuple[int, int, int]:
    return (max(0, min(255, round(r))), max(0, min(255, round(g))), max(0, min(255, round(b))))


def color_luminance(rgb: tuple[int, ...]) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def compute_disabled_button_colors(bg_color: tuple[int, ...]) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    """Подбирает контрастные (bg, border, text) для неактивной кнопки в зависимости от её светлоты."""
    base_luma = color_luminance(bg_color)
    if base_luma >= 135:
        bg = _clamp_rgb(bg_color[0] * 0.80, bg_color[1] * 0.79, bg_color[2] * 0.76)
        border = (118, 108, 88)
        text = (58, 50, 40)
    else:
        bg = _clamp_rgb(bg_color[0] * 0.68 + 14, bg_color[1] * 0.68 + 14, bg_color[2] * 0.68 + 12)
        border = (86, 82, 72)
        text = (196, 188, 166)
    return bg, border, text


def register_soviet_fonts(font_dir: Path) -> None:
    """Подгружает локальные TTF-шрифты из assets/fonts/, чтобы типографика не плавала."""
    if arcade is None or not font_dir.exists():
        return
    loaded = []
    for ttf in sorted(font_dir.glob("*.ttf")):
        try:
            arcade.load_font(str(ttf))
            loaded.append(ttf.name)
        except Exception as exc:
            logger.warning("Ошибка загрузки %s: %s", ttf.name, exc)
    if loaded:
        logger.info("Загружены советские шрифты: %s", ", ".join(loaded))
