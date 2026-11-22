import math
import arcade


PALETTE = {
    "paper":       (242, 228, 198),
    "paper_dark":  (216, 198, 166),
    "ink":         (42, 26, 14),
    "ink_soft":    (95, 78, 56),
    "stamp_red":   (181, 36, 26),
    "red_dim":     (145, 36, 30),
    "gold":        (201, 162, 39),
    "shadow":      (31, 20, 10),
    "banner_red":  (137, 28, 24),
    "panel_dark":  (20, 17, 14),
    "panel_light": (60, 48, 36),
}

# Шрифты: serif для заголовков/штампов, monospace для машинописного тела.
# Arcade.Text принимает tuple как fallback-цепочку.
FONT_HEADER = ("Georgia", "Times New Roman", "Liberation Serif", "DejaVu Serif")
FONT_BODY   = ("Georgia", "Times New Roman", "Liberation Serif", "DejaVu Serif")
FONT_MONO   = ("Courier New", "Consolas", "Liberation Mono", "DejaVu Sans Mono")


def draw_star(cx: float, cy: float, radius: float, color: tuple) -> None:
    pts = []
    for i in range(10):
        ang = -math.pi / 2 + i * math.pi / 5
        rad = radius if i % 2 == 0 else radius * 0.42
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    arcade.draw_polygon_filled(pts, color)


def draw_sickle_hammer(cx: float, cy: float, size: float, color: tuple) -> None:
    lw = max(2, int(size // 16))
    arcade.draw_line(cx - size * 0.05, cy + size * 0.42, cx + size * 0.28, cy - size * 0.35, color, lw + 1)
    arcade.draw_line(cx + size * 0.14, cy - size * 0.32, cx + size * 0.42, cy - size * 0.48, color, lw + 3)
    arcade.draw_arc_outline(cx, cy, size * 0.85, size * 0.85, color, 35, 305, lw + 1)
    arcade.draw_line(cx - size * 0.18, cy - size * 0.2, cx - size * 0.5, cy - size * 0.42, color, lw + 1)


def draw_wheat_ear(x: float, y: float, height: float, color: tuple) -> None:
    arcade.draw_line(x, y, x, y + height, color, 2)
    for i in range(1, 6):
        yy = y + height * i / 6
        arcade.draw_line(x, yy, x - 7, yy + 9, color, 2)
        arcade.draw_line(x, yy, x + 7, yy + 9, color, 2)


def draw_stamp_oval(cx: float, cy: float, rx: float, ry: float, color: tuple) -> None:
    arcade.draw_ellipse_outline(cx, cy, rx * 2, ry * 2, color, 3)
    arcade.draw_ellipse_outline(cx, cy, rx * 1.75, ry * 1.75, color, 1)


class UIButton:
    """Кнопка-«штамп» в стиле советского канцелярского бланка."""

    def __init__(
        self, x: float, y: float, w: float, h: float, label: str, action_id: str,
        bg_color: tuple = PALETTE["paper_dark"], hover_color: tuple = PALETTE["paper"],
        border_color: tuple = PALETTE["ink"], text_color: tuple = PALETTE["ink"],
        font_size: int = 10, font_name: tuple = FONT_HEADER,
    ):
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.action_id = action_id
        self.bg_color = bg_color
        self.hover_color = hover_color
        self.border_color = border_color
        self.hovered = False
        self.visible = True

        self.text_obj = arcade.Text(
            label, x + w / 2, y + h / 2, text_color, font_size,
            anchor_x="center", anchor_y="center", bold=True, font_name=font_name,
        )

    def set_label(self, new_label: str) -> None:
        self.text_obj.text = new_label

    def set_position(self, x: float, y: float) -> None:
        self.x = x
        self.y = y
        self.text_obj.x = x + self.w / 2
        self.text_obj.y = y + self.h / 2

    def contains(self, px: float, py: float) -> bool:
        return self.visible and (self.x <= px <= self.x + self.w) and (self.y <= py <= self.y + self.h)

    def on_mouse_motion(self, px: float, py: float) -> None:
        self.hovered = self.contains(px, py)

    def draw(self) -> None:
        if not self.visible:
            return
        col = self.hover_color if self.hovered else self.bg_color
        arcade.draw_lrbt_rectangle_filled(
            self.x + 3, self.x + self.w + 3, self.y - 3, self.y + self.h - 3,
            (*PALETTE["shadow"], 170),
        )
        arcade.draw_lrbt_rectangle_filled(self.x, self.x + self.w, self.y, self.y + self.h, col)
        arcade.draw_lrbt_rectangle_outline(self.x, self.x + self.w, self.y, self.y + self.h, self.border_color, 2)
        arcade.draw_lrbt_rectangle_outline(
            self.x + 3, self.x + self.w - 3, self.y + 3, self.y + self.h - 3,
            PALETTE["ink_soft"], 1,
        )
        self.text_obj.draw()


class TypewriterDialogueBox:
    """Стенограмма допроса в стиле машинописного советского протокола."""

    def __init__(self, x: float, y: float, w: float, h: float):
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.full_text = ""
        self.shown_chars = 0.0
        self.speed = 55.0

        self.stamp_text = arcade.Text(
            "ПРОТОКОЛ ДОПРОСА // СОВХОЗ «ЗАРЯ-12»",
            x + w - 18, y + h - 22, PALETTE["red_dim"], 9,
            anchor_x="right", bold=True, font_name=FONT_MONO,
        )
        self.speaker_text = arcade.Text(
            "", x + 18, y + h - 25, PALETTE["red_dim"], 11,
            bold=True, font_name=FONT_HEADER,
        )
        self.body_text = arcade.Text(
            "", x + 18, y + h - 50, PALETTE["ink"], 10,
            width=int(w - 36), multiline=True, bold=False, font_name=FONT_MONO,
        )

    def set_dialogue(self, speaker: str, text: str) -> None:
        self.speaker_text.text = f"ДОПРАШИВАЕМЫЙ: {speaker.upper()}"
        self.full_text = f"«{text}»"
        self.shown_chars = 0.0
        self.body_text.text = ""

    def set_system_msg(self, text: str) -> None:
        self.speaker_text.text = "СООБЩЕНИЕ ДЕЖУРНОЙ ЧАСТИ"
        self.full_text = text
        self.shown_chars = 0.0
        self.body_text.text = ""

    def update(self, dt: float) -> None:
        if self.shown_chars < len(self.full_text):
            self.shown_chars = min(float(len(self.full_text)), self.shown_chars + self.speed * dt)
            self.body_text.text = self.full_text[: int(self.shown_chars)]

    def draw(self) -> None:
        if not self.full_text and not self.speaker_text.text:
            return
        arcade.draw_lrbt_rectangle_filled(
            self.x + 5, self.x + self.w + 5, self.y - 5, self.y + self.h - 5,
            (*PALETTE["shadow"], 190),
        )
        arcade.draw_lrbt_rectangle_filled(
            self.x, self.x + self.w, self.y, self.y + self.h,
            (*PALETTE["paper_dark"], 245),
        )
        arcade.draw_lrbt_rectangle_outline(self.x, self.x + self.w, self.y, self.y + self.h, PALETTE["ink"], 3)
        arcade.draw_lrbt_rectangle_outline(
            self.x + 5, self.x + self.w - 5, self.y + 5, self.y + self.h - 5,
            PALETTE["ink_soft"], 1,
        )
        arcade.draw_line(
            self.x + 14, self.y + self.h - 34,
            self.x + self.w - 14, self.y + self.h - 34,
            PALETTE["red_dim"], 2,
        )

        self.speaker_text.draw()
        self.stamp_text.draw()
        self.body_text.draw()


class AchievementBanner:
    """Архивная грамота / отметка в личном деле."""

    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.timer = 0.0
        self.title_txt = arcade.Text(
            "", screen_w - 375, screen_h - 84, PALETTE["red_dim"], 11,
            bold=True, font_name=FONT_HEADER,
        )
        self.desc_txt = arcade.Text(
            "", screen_w - 375, screen_h - 106, PALETTE["ink"], 9,
            width=345, multiline=True, font_name=FONT_BODY,
        )

    def show(self, title: str, desc: str) -> None:
        self.title_txt.text = f"ОТМЕТКА В ДЕЛЕ: {title}"
        self.desc_txt.text = desc
        self.timer = 5.5

    def update(self, dt: float) -> None:
        if self.timer > 0:
            self.timer = max(0.0, self.timer - dt)

    def draw(self) -> None:
        if self.timer <= 0:
            return
        arcade.draw_lrbt_rectangle_filled(
            self.screen_w - 390, self.screen_w - 15,
            self.screen_h - 150, self.screen_h - 58,
            (*PALETTE["paper_dark"], 245),
        )
        arcade.draw_lrbt_rectangle_outline(
            self.screen_w - 390, self.screen_w - 15,
            self.screen_h - 150, self.screen_h - 58,
            PALETTE["red_dim"], 2,
        )
        self.title_txt.draw()
        self.desc_txt.draw()