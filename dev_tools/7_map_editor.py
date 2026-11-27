import io
import math
import arcade
from pathlib import Path
from PIL import Image, ImageDraw

try:
    from dev_tools._common import find_asset_root, load_json_file, save_json_file_atomic
except ImportError:
    from _common import find_asset_root, load_json_file, save_json_file_atomic

try:
    from dev_tools.prop_styler import stylize_prop_with_shadow
except ImportError:
    from prop_styler import stylize_prop_with_shadow

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
SCREEN_TITLE = "Топографический редактор карты 'Заря-12' — Дорога в участок и справки"

SYMBOL_TYPES = (
    ("house", "Изба жителя", "civilian"),
    ("station", "Участок / Дежурка", "police"),
    ("med", "Медпункт (Интеллигенты)", "intelligentsia"),
    ("library", "Библиотека-клуб (Интеллигенты)", "intelligentsia"),
    ("mill", "Старая мельница (Самогонщики)", "moonshiners"),
    ("ravine", "Точка сбыта у оврага (Самогонщики)", "moonshiners"),
    ("shrine", "Капище в чаще (Культ)", "cult"),
    ("bakery", "Заброшенная пекарня (Культ)", "cult"),
    ("glade", "Поляна на болоте (Культ)", "cult"),
    ("forest", "Хвойный лес", "nature"),
)

RESIDENT_HOUSES = (
    ("Председатель Сельсовета", "Добротный сруб с железной крышей. Здесь живёт глава совхоза."),
    ("Продавщица Зина", "Изба рядом с амбаром. В погребе вечно пахнет сахаром и дрожжами."),
    ("Доярка Глаша", "Крепкий дом у выгона. Хозяйка встаёт затемно к утренней дойке."),
    ("Почтальон Егор", "Покосившаяся изба с синими ставнями. На крыльце ящик для писем."),
    ("Конюх Антон", "Дом с пристроенным сараем для упряжи и сена."),
    ("Генетик Аркадий", "Ведомственный домик сотрудника опытной селекционной станции."),
    ("Егерь Игнат", "Крайняя изба у самой кромки леса. На стене висят капканы."),
    ("Библиотекарь Вера", "Тихий домик со стопками старых газет и книг на подоконнике."),
    ("Грибник Кузьмич", "Маленькая избушка на отшибе. Под навесом сушатся травы и грибы."),
    ("Тракторист Степан", "Дом у гаража МТС. Во дворе стоят канистры с соляркой."),
    ("Фельдшер Павел", "Служебное жильё местного медика. В окне часто горит свет допоздна."),
)


def clean_title(title: str) -> str:
    head, _, _ = title.partition("(")
    return head.strip()


def get_resident_pair(idx: int):
    target = idx % len(RESIDENT_HOUSES)
    for i, pair in enumerate(RESIDENT_HOUSES):
        if i == target:
            return pair
    return ("Житель", "Жилой дом посёлка.")


class TopoMapEditorView(arcade.View):
    def __init__(self):
        super().__init__()
        self.asset_root = find_asset_root()
        self.ready_dir = self.asset_root / "desk_ready"
        self.ready_dir.mkdir(parents=True, exist_ok=True)
        self.map_json_path = self.asset_root / "village_map.json"
        self.map_png_path = self.ready_dir / "map_final.png"

        self.cx = 520.0
        self.cy = 370.0
        self.hq_pos = [640.0, 320.0]
        self.ray_ang_1 = 142.0
        self.ray_ang_2 = 32.0
        self.ray_ang_3 = -65.0
        self.ray_ang_4 = -148.0
        self.rays = self.build_default_rays()

        self.objects = []
        self.symbol_idx = 0
        self.hovered_obj = None
        self.dragging_obj = None
        self.drag_offset = (0.0, 0.0)
        self.mouse_pos = (self.cx, self.cy)
        self.preview_styled = False
        self.styled_texture = None

        self.hud_text = arcade.Text("", 15, SCREEN_HEIGHT - 27, (0, 255, 170), 11, bold=True)
        self.bottom_text = arcade.Text(
            "ЛКМ-тянуть: двигать | N: добавить (TAB: знак) | ПКМ: удалить | Лучи: 1(Q/E) 2(A/D) 3(Z/C) 4-Участок(R/T) | Ctrl+R: сброс | F: стиль | S: сохр.",
            12, 8, (215, 215, 215), 9
        )
        self.town_hall_text = arcade.Text("РАТУША", self.cx - 32, self.cy - 38, (25, 18, 12), 11, bold=True)
        self.tip_title = arcade.Text("", 0, 0, (255, 225, 140), 11, bold=True)
        self.tip_desc = arcade.Text("", 0, 0, (235, 235, 235), 10)

        self.leg_header = arcade.Text("УСЛОВНЫЕ ЗНАКИ", SCREEN_WIDTH - 230, SCREEN_HEIGHT - 68, (25, 18, 12), 11, bold=True)
        self.leg_items = []
        for idx, (_, title, _) in enumerate(SYMBOL_TYPES):
            ly = SCREEN_HEIGHT - 102 - idx * 44
            self.leg_items.append(arcade.Text(clean_title(title), SCREEN_WIDTH - 195, ly, (35, 25, 18), 10))

        self.load_or_init_map()
    def build_default_rays(self):
        angles = (self.ray_ang_1, self.ray_ang_2, self.ray_ang_3, self.ray_ang_4)
        lengths = (430.0, 440.0, 310.0, 410.0)
        rays = []
        for idx, (ang_deg, length) in enumerate(zip(angles, lengths)):
            rad = math.radians(ang_deg)
            pts = []
            for step in range(5):
                t = step / 4.0
                perp = math.sin(t * math.pi) * (16 if idx % 2 == 0 else -14)
                px = self.cx + math.cos(rad) * (length * t) - math.sin(rad) * perp
                py = self.cy + math.sin(rad) * (length * t) + math.cos(rad) * perp
                pts.append((round(px, 1), round(py, 1)))
            rays.append({
                "id": idx + 1,
                "name": "Дорога в участок" if idx == 3 else f"Улица (Луч {idx + 1})",
                "angle": ang_deg,
                "points": pts
            })
        return rays

    def build_starter_objects(self):
        objs = []
        house_specs = (
            (1, 0.25, -28), (1, 0.42, 30), (1, 0.60, -28), (1, 0.78, 30),
            (2, 0.25, 28), (2, 0.42, -30), (2, 0.60, 28), (2, 0.78, -30),
            (3, 0.30, -32), (3, 0.55, 32), (3, 0.78, -32),
        )
        for idx, ((ray_id, t, side_off), (res_name, res_desc)) in enumerate(zip(house_specs, RESIDENT_HOUSES), 1):
            ang_val = self.ray_ang_1 if ray_id == 1 else (self.ray_ang_2 if ray_id == 2 else self.ray_ang_3)
            len_val = 430.0 if ray_id == 1 else (440.0 if ray_id == 2 else 310.0)
            ang = math.radians(ang_val)
            dist = len_val * t
            hx = self.cx + math.cos(ang) * dist - math.sin(ang) * side_off
            hy = self.cy + math.sin(ang) * dist + math.cos(ang) * side_off
            objs.append({
                "type": "house", "group": "civilian",
                "label": f"Изба №{idx}", "resident": res_name, "desc": res_desc,
                "x": round(hx, 1), "y": round(hy, 1), "ray": ray_id
            })

        ang4 = math.radians(self.ray_ang_4)
        sx = self.cx + math.cos(ang4) * 380.0
        sy = self.cy + math.sin(ang4) * 380.0
        objs.append({
            "type": "station", "group": "police",
            "label": "Участок / Дежурка", "resident": "Дежурный уполномоченный",
            "desc": "Опорный пункт охраны порядка. Сюда ведёт пустая дорога от Ратуши.",
            "x": round(sx, 1), "y": round(sy, 1), "ray": 4
        })

        specials = (
            ("med", "intelligentsia", "Медпункт", "Фельдшер Павел", "Точка интеллигенции. Учёт травм, ожогов и лекарств.", 2, 0.33, 48),
            ("library", "intelligentsia", "Библиотека-клуб", "Библиотекарь Вера", "Точка интеллигенции. Архив старых книг и газет.", 1, 0.34, -48),
            ("mill", "moonshiners", "Старая мельница", "Тайный цех", "Точка самогонщиков. Внутри спрятан перегонный аппарат.", 3, 0.92, 42),
            ("ravine", "moonshiners", "Сбыт у оврага", "Схрон в овраге", "Точка самогонщиков. Место ночного обмена бутылей.", 1, 0.90, 44),
            ("shrine", "cult", "Капище в чаще", "Неизвестно", "Скрытое место сбора культа Колобка в глубине леса.", 1, 0.96, -45),
            ("bakery", "cult", "Заброш. пекарня", "Неизвестно", "Старая печь на отшибе. Внутри пахнет горелой мукой.", 2, 0.94, -45),
            ("glade", "cult", "Поляна на болоте", "Неизвестно", "Топь за посёлком, где по ночам видели странные огни.", 3, 0.95, -45),
        )
        for stype, grp, lbl, res_n, desc_txt, ray_id, t, side_off in specials:
            ang_val = self.ray_ang_1 if ray_id == 1 else (self.ray_ang_2 if ray_id == 2 else self.ray_ang_3)
            len_val = 430.0 if ray_id == 1 else (440.0 if ray_id == 2 else 310.0)
            ang = math.radians(ang_val)
            dist = len_val * t
            ox = self.cx + math.cos(ang) * dist - math.sin(ang) * side_off
            oy = self.cy + math.sin(ang) * dist + math.cos(ang) * side_off
            objs.append({
                "type": stype, "group": grp, "label": lbl, "resident": res_n, "desc": desc_txt,
                "x": round(ox, 1), "y": round(oy, 1), "ray": ray_id
            })
        return objs

    def get_current_symbol(self):
        for i, item in enumerate(SYMBOL_TYPES):
            if i == self.symbol_idx:
                return item
        return next(iter(SYMBOL_TYPES))

    def load_or_init_map(self):
        if self.map_json_path.exists():
            data = load_json_file(self.map_json_path, {})
            self.cx = data.get("cx", self.cx)
            self.cy = data.get("cy", self.cy)
            self.hq_pos = data.get("hq_pos", [640.0, 320.0])
            self.ray_ang_1 = data.get("ray_ang_1", self.ray_ang_1)
            self.ray_ang_2 = data.get("ray_ang_2", self.ray_ang_2)
            self.ray_ang_3 = data.get("ray_ang_3", self.ray_ang_3)
            self.ray_ang_4 = data.get("ray_ang_4", self.ray_ang_4)
            self.rays = self.build_default_rays()
            self.objects = data.get("objects", [])

        if not self.objects:
            self.objects = self.build_starter_objects()
            return

        house_idx = 0
        special_descs = {
            "med": ("Фельдшер Павел", "Точка интеллигенции. Учёт травм, ожогов и лекарств."),
            "library": ("Библиотекарь Вера", "Точка интеллигенции. Архив старых книг и газет."),
            "mill": ("Тайный цех", "Точка самогонщиков. Внутри спрятан перегонный аппарат."),
            "ravine": ("Схрон в овраге", "Точка самогонщиков. Место ночного обмена бутылей."),
            "shrine": ("Неизвестно", "Скрытое место сбора культа Колобка в глубине леса."),
            "bakery": ("Неизвестно", "Старая печь на отшибе. Внутри пахнет горелой мукой."),
            "glade": ("Неизвестно", "Топь за посёлком, где по ночам видели странные огни."),
        }
        has_station = False
        for obj in self.objects:
            if obj["type"] == "station":
                has_station = True
            elif obj["type"] == "house":
                res_name, res_desc = get_resident_pair(house_idx)
                obj.setdefault("resident", res_name)
                obj.setdefault("desc", res_desc)
                house_idx += 1
            elif obj["type"] in special_descs:
                res_n, desc_t = special_descs[obj["type"]]
                obj.setdefault("resident", res_n)
                obj.setdefault("desc", desc_t)

        if not has_station:
            ang4 = math.radians(self.ray_ang_4)
            sx = self.cx + math.cos(ang4) * 380.0
            sy = self.cy + math.sin(ang4) * 380.0
            self.objects.append({
                "type": "station", "group": "police",
                "label": "Участок / Дежурка", "resident": "Дежурный уполномоченный",
                "desc": "Опорный пункт охраны порядка. Сюда ведёт пустая дорога от Ратуши.",
                "x": round(sx, 1), "y": round(sy, 1), "ray": 4
            })
    def draw_symbol_arcade(self, stype: str, x: float, y: float):
        ink = (25, 18, 12)
        if stype == "house":
            arcade.draw_lrbt_rectangle_filled(x - 11, x + 11, y - 10, y + 4, (130, 98, 65))
            arcade.draw_lrbt_rectangle_outline(x - 11, x + 11, y - 10, y + 4, ink, 2)
            arcade.draw_triangle_filled(x - 14, y + 4, x + 14, y + 4, x, y + 16, (90, 48, 32))
            arcade.draw_triangle_outline(x - 14, y + 4, x + 14, y + 4, x, y + 16, ink, 2)
        elif stype == "station":
            arcade.draw_lrbt_rectangle_filled(x - 14, x + 14, y - 12, y + 12, (42, 68, 105))
            arcade.draw_lrbt_rectangle_outline(x - 14, x + 14, y - 12, y + 12, ink, 3)
            arcade.draw_circle_filled(x, y, 5, (235, 200, 110))
        elif stype == "med":
            arcade.draw_lrbt_rectangle_filled(x - 12, x + 12, y - 12, y + 12, (245, 242, 235))
            arcade.draw_lrbt_rectangle_outline(x - 12, x + 12, y - 12, y + 12, ink, 2)
            arcade.draw_lrbt_rectangle_filled(x - 8, x + 8, y - 3, y + 3, (195, 35, 35))
            arcade.draw_lrbt_rectangle_filled(x - 3, x + 3, y - 8, y + 8, (195, 35, 35))
        elif stype == "library":
            arcade.draw_lrbt_rectangle_filled(x - 13, x + 13, y - 10, y + 10, (70, 95, 115))
            arcade.draw_lrbt_rectangle_outline(x - 13, x + 13, y - 10, y + 10, ink, 2)
            arcade.draw_lrbt_rectangle_filled(x - 8, x - 1, y - 5, y + 5, (235, 225, 200))
            arcade.draw_lrbt_rectangle_filled(x + 1, x + 8, y - 5, y + 5, (235, 225, 200))
        elif stype == "mill":
            arcade.draw_circle_filled(x, y, 10, (145, 120, 82))
            arcade.draw_circle_outline(x, y, 10, ink, 2)
            arcade.draw_line(x - 15, y - 15, x + 15, y + 15, ink, 3)
            arcade.draw_line(x - 15, y + 15, x + 15, y - 15, ink, 3)
        elif stype == "ravine":
            arcade.draw_line(x - 18, y - 10, x + 18, y + 10, (45, 38, 30), 5)
            arcade.draw_circle_filled(x, y, 8, (175, 115, 45))
            arcade.draw_circle_outline(x, y, 8, ink, 2)
        elif stype == "shrine":
            arcade.draw_circle_filled(x, y, 12, (165, 55, 40))
            arcade.draw_circle_outline(x, y, 12, ink, 2)
            arcade.draw_circle_outline(x, y, 6, (240, 215, 160), 2)
        elif stype == "bakery":
            arcade.draw_lrbt_rectangle_filled(x - 12, x + 12, y - 11, y + 11, (85, 55, 48))
            arcade.draw_lrbt_rectangle_outline(x - 12, x + 12, y - 11, y + 11, ink, 2)
            arcade.draw_circle_filled(x, y - 2, 6, (215, 95, 35))
        elif stype == "glade":
            arcade.draw_ellipse_filled(x, y, 30, 18, (65, 95, 88))
            arcade.draw_triangle_outline(x - 8, y - 5, x + 8, y - 5, x, y + 8, (220, 65, 45), 2)
        elif stype == "forest":
            for dx, dy in ((-7, -4), (7, -4), (0, 5)):
                arcade.draw_triangle_filled(x + dx - 6, y + dy - 5, x + dx + 6, y + dy - 5, x + dx, y + dy + 7, (58, 82, 52))

    def draw_symbol_pil(self, draw: ImageDraw.ImageDraw, stype: str, x: float, py: float):
        ink = (25, 18, 12, 255)
        if stype == "house":
            draw.rectangle([x - 11, py - 4, x + 11, py + 10], fill=(130, 98, 65, 255), outline=ink, width=2)
            draw.polygon([(x - 14, py - 4), (x + 14, py - 4), (x, py - 16)], fill=(90, 48, 32, 255), outline=ink)
        elif stype == "station":
            draw.rectangle([x - 14, py - 12, x + 14, py + 12], fill=(42, 68, 105, 255), outline=ink, width=3)
            draw.ellipse([x - 5, py - 5, x + 5, py + 5], fill=(235, 200, 110, 255))
        elif stype == "med":
            draw.rectangle([x - 12, py - 12, x + 12, py + 12], fill=(245, 242, 235, 255), outline=ink, width=2)
            draw.rectangle([x - 8, py - 3, x + 8, py + 3], fill=(195, 35, 35, 255))
            draw.rectangle([x - 3, py - 8, x + 3, py + 8], fill=(195, 35, 35, 255))
        elif stype == "library":
            draw.rectangle([x - 13, py - 10, x + 13, py + 10], fill=(70, 95, 115, 255), outline=ink, width=2)
            draw.rectangle([x - 8, py - 5, x - 1, py + 5], fill=(235, 225, 200, 255))
            draw.rectangle([x + 1, py - 5, x + 8, py + 5], fill=(235, 225, 200, 255))
        elif stype == "mill":
            draw.ellipse([x - 10, py - 10, x + 10, py + 10], fill=(145, 120, 82, 255), outline=ink, width=2)
            draw.line([(x - 15, py - 15), (x + 15, py + 15)], fill=ink, width=3)
            draw.line([(x - 15, py + 15), (x + 15, py - 15)], fill=ink, width=3)
        elif stype == "ravine":
            draw.line([(x - 18, py + 10), (x + 18, py - 10)], fill=(45, 38, 30, 255), width=5)
            draw.ellipse([x - 8, py - 8, x + 8, py + 8], fill=(175, 115, 45, 255), outline=ink, width=2)
        elif stype == "shrine":
            draw.ellipse([x - 12, py - 12, x + 12, py + 12], fill=(165, 55, 40, 255), outline=ink, width=2)
            draw.ellipse([x - 6, py - 6, x + 6, py + 6], outline=(240, 215, 160, 255), width=2)
        elif stype == "bakery":
            draw.rectangle([x - 12, py - 11, x + 12, py + 11], fill=(85, 55, 48, 255), outline=ink, width=2)
            draw.ellipse([x - 6, py - 4, x + 6, py + 8], fill=(215, 95, 35, 255))
        elif stype == "glade":
            draw.ellipse([x - 15, py - 9, x + 15, py + 9], fill=(65, 95, 88, 255), outline=ink, width=1)
            draw.polygon([(x - 8, py + 5), (x + 8, py + 5), (x, py - 8)], outline=(220, 65, 45, 255))
        elif stype == "forest":
            for dx, dy in ((-7, 4), (7, 4), (0, -5)):
                draw.polygon([(x + dx - 6, py + dy + 5), (x + dx + 6, py + dy + 5), (x + dx, py + dy - 7)], fill=(58, 82, 52, 255), outline=ink)

    def render_pil_map(self, apply_style: bool = True) -> Image.Image:
        w, h = SCREEN_WIDTH, SCREEN_HEIGHT
        img = Image.new("RGBA", (w, h), (216, 196, 158, 255))
        draw = ImageDraw.Draw(img)

        for gx in range(20, w - 250, 75):
            draw.line([(gx, 20), (gx, h - 20)], fill=(186, 166, 130, 255), width=1)
        for gy in range(20, h - 20, 75):
            draw.line([(20, gy), (w - 260, gy)], fill=(186, 166, 130, 255), width=1)

        pcy = h - self.cy
        for rad in (140, 260, 390):
            draw.arc([self.cx - rad * 1.2, pcy - rad * 0.85, self.cx + rad * 1.2, pcy + rad * 0.85], 0, 360, fill=(172, 148, 112, 255), width=1)

        for ray in self.rays:
            pts = [(px, h - py) for px, py in ray["points"]]
            if len(pts) > 1:
                draw.line(pts, fill=(48, 36, 24, 255), width=16)
                draw.line(pts, fill=(178, 156, 120, 255), width=10)

        for obj in self.objects:
            self.draw_symbol_pil(draw, obj["type"], obj["x"], h - obj["y"])

        draw.rectangle([self.cx - 28, pcy - 20, self.cx + 28, pcy + 20], fill=(135, 45, 34, 255), outline=(25, 18, 12, 255), width=4)
        draw.rectangle([self.cx - 20, pcy - 12, self.cx + 20, pcy + 12], outline=(235, 205, 155, 255), width=2)
        draw.line([(self.cx, pcy - 20), (self.cx, pcy - 42)], fill=(25, 18, 12, 255), width=3)
        draw.polygon([(self.cx, pcy - 42), (self.cx + 18, pcy - 35), (self.cx, pcy - 28)], fill=(180, 35, 25, 255))
        draw.text((self.cx - 42, pcy + 24), "РАТУША (ЦЕНТР)", fill=(25, 18, 12, 255))
        leg_x = w - 245
        draw.rectangle([leg_x, 20, w - 20, h - 20], fill=(204, 184, 146, 255), outline=(45, 34, 24, 255), width=3)
        draw.text((leg_x + 16, 36), "ПЛАН СОВХОЗА 'ЗАРЯ-12'", fill=(25, 18, 12, 255))
        draw.line([(leg_x + 12, 56), (w - 32, 56)], fill=(45, 34, 24, 255), width=2)

        for idx, (stype, title, _) in enumerate(SYMBOL_TYPES):
            ly = h - (98 + idx * 44)
            self.draw_symbol_pil(draw, stype, leg_x + 28, h - ly)
            draw.text((leg_x + 50, (h - ly) - 6), clean_title(title), fill=(30, 22, 15, 255))

        draw.rectangle([12, 12, w - 12, h - 12], outline=(38, 28, 18, 255), width=4)

        if apply_style:
            cfg = {
                "style_on": True, "palette": "sepia", "pixel_width": 480,
                "contrast": 1.65, "brightness": 0.98, "colors": 6,
                "scanlines": True, "shadow_opacity": 0.0,
            }
            return stylize_prop_with_shadow(img, cfg)
        return img

    def rebuild_styled_preview(self):
        pil_res = self.render_pil_map(apply_style=True)
        buf = io.BytesIO()
        pil_res.save(buf, format="PNG")
        buf.seek(0)
        self.styled_texture = arcade.load_texture(buf)

    def save_map(self):
        data = {
            "cx": self.cx,
            "cy": self.cy,
            "hq_pos": self.hq_pos,
            "ray_ang_1": self.ray_ang_1,
            "ray_ang_2": self.ray_ang_2,
            "ray_ang_3": self.ray_ang_3,
            "ray_ang_4": self.ray_ang_4,
            "rays": self.rays,
            "objects": self.objects,
        }
        save_json_file_atomic(self.map_json_path, data)
        self.render_pil_map(apply_style=True).save(self.map_png_path, format="PNG")
        print(f"💾 Интерактивная карта сохранена: {self.map_png_path}")

    def detect_nearest_ray(self, x, y) -> int:
        best_ray, best_dist = 1, 99999.0
        for ray in self.rays:
            for px, py in ray["points"]:
                d = math.hypot(px - x, py - y)
                if d < best_dist:
                    best_dist = d
                    best_ray = ray["id"]
        return best_ray

    def get_obj_at(self, x, y):
        for obj in reversed(self.objects):
            if math.hypot(obj["x"] - x, obj["y"] - y) <= 22:
                return obj
        return None

    def on_mouse_motion(self, x, y, dx, dy):
        self.mouse_pos = (x, y)
        self.hovered_obj = self.get_obj_at(x, y)
        if self.dragging_obj is not None:
            ox, oy = self.drag_offset
            nx = max(35.0, min(SCREEN_WIDTH - 265.0, x + ox))
            ny = max(40.0, min(SCREEN_HEIGHT - 55.0, y + oy))
            self.dragging_obj["x"] = round(nx, 1)
            self.dragging_obj["y"] = round(ny, 1)
            self.dragging_obj["ray"] = self.detect_nearest_ray(nx, ny)

    def on_mouse_press(self, x, y, button, modifiers):
        if y >= SCREEN_HEIGHT - 42 or x >= SCREEN_WIDTH - 250:
            return
        hit = self.get_obj_at(x, y)
        if button == arcade.MOUSE_BUTTON_RIGHT and hit is not None:
            self.objects.remove(hit)
            if self.preview_styled:
                self.rebuild_styled_preview()
            return
        if button == arcade.MOUSE_BUTTON_LEFT and hit is not None:
            self.dragging_obj = hit
            self.drag_offset = (hit["x"] - x, hit["y"] - y)

    def on_mouse_release(self, x, y, button, modifiers):
        if self.dragging_obj is not None:
            self.dragging_obj = None
            if self.preview_styled:
                self.rebuild_styled_preview()

    def spawn_new_at_cursor(self):
        mx, my = self.mouse_pos
        if my >= SCREEN_HEIGHT - 42 or mx >= SCREEN_WIDTH - 250:
            mx, my = self.cx + 60, self.cy + 60
        stype, title, group = self.get_current_symbol()
        short_lbl = clean_title(title)
        count_same = sum(1 for o in self.objects if o["type"] == stype) + 1
        lbl = f"{short_lbl} №{count_same}" if stype in ("house", "forest") else short_lbl
        self.objects.append({
            "type": stype, "group": group, "label": lbl,
            "resident": "Не назначен", "desc": "Объект на плане посёлка 'Заря-12'.",
            "x": round(mx, 1), "y": round(my, 1), "ray": self.detect_nearest_ray(mx, my)
        })
        if self.preview_styled:
            self.rebuild_styled_preview()

    def on_key_press(self, key, modifiers):
        if key == arcade.key.R and (modifiers & arcade.key.MOD_CTRL):
            self.objects = self.build_starter_objects()
            if self.preview_styled:
                self.rebuild_styled_preview()
        elif key == arcade.key.TAB:
            self.symbol_idx = (self.symbol_idx + 1) % len(SYMBOL_TYPES)
        elif key == arcade.key.N:
            self.spawn_new_at_cursor()
        elif key == arcade.key.Q:
            self.ray_ang_1 += 5
            self.rays = self.build_default_rays()
        elif key == arcade.key.E:
            self.ray_ang_1 -= 5
            self.rays = self.build_default_rays()
        elif key == arcade.key.A:
            self.ray_ang_2 += 5
            self.rays = self.build_default_rays()
        elif key == arcade.key.D:
            self.ray_ang_2 -= 5
            self.rays = self.build_default_rays()
        elif key == arcade.key.Z:
            self.ray_ang_3 += 5
            self.rays = self.build_default_rays()
        elif key == arcade.key.C:
            self.ray_ang_3 -= 5
            self.rays = self.build_default_rays()
        elif key == arcade.key.R:
            self.ray_ang_4 += 5
            self.rays = self.build_default_rays()
        elif key == arcade.key.T:
            self.ray_ang_4 -= 5
            self.rays = self.build_default_rays()
        elif key == arcade.key.F:
            self.preview_styled = not self.preview_styled
            if self.preview_styled:
                self.rebuild_styled_preview()
        elif key == arcade.key.S:
            self.save_map()

    def on_draw(self):
        self.clear()
        if self.preview_styled and self.styled_texture:
            arcade.draw_texture_rect(
                self.styled_texture,
                arcade.XYWH(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2, SCREEN_WIDTH, SCREEN_HEIGHT)
            )
        else:
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (216, 196, 158))
            for gx in range(20, SCREEN_WIDTH - 250, 75):
                arcade.draw_line(gx, 20, gx, SCREEN_HEIGHT - 20, (186, 166, 130), 1)
            for gy in range(20, SCREEN_HEIGHT - 20, 75):
                arcade.draw_line(20, gy, SCREEN_WIDTH - 260, gy, (186, 166, 130), 1)

            for ray in self.rays:
                if len(ray["points"]) > 1:
                    arcade.draw_line_strip(ray["points"], (48, 36, 24), 16)
                    arcade.draw_line_strip(ray["points"], (178, 156, 120), 10)

            arcade.draw_lrbt_rectangle_filled(self.cx - 28, self.cx + 28, self.cy - 20, self.cy + 20, (135, 45, 34))
            arcade.draw_lrbt_rectangle_outline(self.cx - 28, self.cx + 28, self.cy - 20, self.cy + 20, (25, 18, 12), 4)
            arcade.draw_lrbt_rectangle_outline(self.cx - 20, self.cx + 20, self.cy - 12, self.cy + 12, (235, 205, 155), 2)
            arcade.draw_line(self.cx, self.cy + 20, self.cx, self.cy + 42, (25, 18, 12), 3)
            arcade.draw_triangle_filled(self.cx, self.cy + 42, self.cx + 18, self.cy + 35, self.cx, self.cy + 28, (180, 35, 25))
            self.town_hall_text.draw()

            for obj in self.objects:
                self.draw_symbol_arcade(obj["type"], obj["x"], obj["y"])

            leg_x = SCREEN_WIDTH - 245
            arcade.draw_lrbt_rectangle_filled(leg_x, SCREEN_WIDTH - 15, 35, SCREEN_HEIGHT - 48, (204, 184, 146))
            arcade.draw_lrbt_rectangle_outline(leg_x, SCREEN_WIDTH - 15, 35, SCREEN_HEIGHT - 48, (45, 34, 24), 3)
            self.leg_header.draw()
            for idx, (stype, _, _) in enumerate(SYMBOL_TYPES):
                ly = SCREEN_HEIGHT - 98 - idx * 44
                self.draw_symbol_arcade(stype, leg_x + 28, ly)
                txt_obj = self.leg_items[idx]
                txt_obj.color = (165, 35, 25) if idx == self.symbol_idx else (35, 25, 18)
                txt_obj.draw()

        if self.hovered_obj:
            hx, hy = self.hovered_obj["x"], self.hovered_obj["y"]
            arcade.draw_circle_outline(hx, hy, 20, (220, 45, 35), 2)
            box_w, box_h = 370, 62
            bx = min(SCREEN_WIDTH - 260 - box_w, max(20, hx - box_w // 2))
            by = hy + 26 if hy < SCREEN_HEIGHT - 140 else hy - 88
            arcade.draw_lrbt_rectangle_filled(bx, bx + box_w, by, by + box_h, (20, 18, 16, 235))
            arcade.draw_lrbt_rectangle_outline(bx, bx + box_w, by, by + box_h, (220, 185, 120), 2)
            res = self.hovered_obj.get("resident", "")
            road_lbl = "Дорога в участок" if self.hovered_obj["ray"] == 4 else f"Луч {self.hovered_obj['ray']}"
            self.tip_title.text = f"{self.hovered_obj['label']} — {res} ({road_lbl})"
            self.tip_title.x, self.tip_title.y = bx + 10, by + 40
            self.tip_title.draw()
            self.tip_desc.text = self.hovered_obj.get("desc", "")[:56]
            self.tip_desc.x, self.tip_desc.y = bx + 10, by + 16
            self.tip_desc.draw()

        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 42, SCREEN_HEIGHT, (20, 20, 24, 235))
        _, cur_title, _ = self.get_current_symbol()
        self.hud_text.text = f"Знак для добавления (N / TAB): {cur_title} | Фильтр стиля (F): {'ВКЛ' if self.preview_styled else 'ВЫКЛ'}"
        self.hud_text.draw()

        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, 28, (0, 0, 0, 210))
        self.bottom_text.draw()

def main():
    window = arcade.Window(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
    window.show_view(TopoMapEditorView())
    arcade.run()

if __name__ == "__main__":
    main()
