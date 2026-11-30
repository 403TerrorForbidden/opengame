import io
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import arcade
from PIL import Image, ImageDraw, ImageEnhance

from core.logging_config import get_logger
from data.procedural_assets import (
    build_bullets_prop_bytes,
    build_contour_outline_image,
    build_gunsmoke_puff_bytes,
)

logger = get_logger(__name__)


class AsyncAssetLoader:
    """Фоновый загрузчик PNG + процедурный генератор советской бумаги, папки и ламповой виньетки."""

    def __init__(self, asset_dir: Path, max_workers: int = 4):
        self.asset_dir = asset_dir
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._futures = {}
        self._raw_buffers: dict[str, bytes] = {}
        self._textures: dict[str, arcade.Texture] = {}
        self._missing: set[str] = set()
        self._gpu_done: set[str] = set()

    @staticmethod
    def _pil_to_texture(img) -> arcade.Texture:
        """Создаёт arcade.Texture напрямую из PIL-изображения, минуя PNG-кодирование."""
        try:
            return arcade.Texture(img)
        except Exception:
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            buf.seek(0)
            return arcade.load_texture(buf)

    def warm_procedural_textures(self) -> int:
        """Фоново прогревает тяжёлые процедурные текстуры, чтобы первый кадр не подвисал."""
        jobs = [
            (self.get_soviet_paper_texture, (920, 580, "paper")),
            (self.get_oak_desk_texture, (1280, 720)),
            (self.get_baize_texture, (1280, 240)),
            (self.get_lamp_vignette_texture, (1280, 720)),
            (self.get_gunsmoke_puff_texture, (128,)),
            (self.get_svg_soviet_emblem, (96,)),
            (self.get_svg_wax_seal, (132,)),
            (self.get_svg_divider, (560, 24)),
        ]
        count = 0
        for fn, args in jobs:
            self._executor.submit(self._safe_warm, fn, args)
            count += 1
        return count

    @staticmethod
    def _safe_warm(fn, args) -> None:
        try:
            fn(*args)
        except Exception as exc:
            logger.warning("warm procedural '%s': %s", getattr(fn, "__name__", fn), exc)

    def queue_all_assets(self) -> int:
        count = 0
        for sub in ("game_ready", "game_ready_recolored", "desk_ready", "props_ready"):
            folder = self.asset_dir / sub
            if not folder.exists():
                continue
            for png in folder.rglob("*.png"):
                rel_key = png.relative_to(self.asset_dir).as_posix()
                if rel_key not in self._futures:
                    self._futures[rel_key] = self._executor.submit(self._read_png_bytes, png)
                    count += 1
        return count

    @staticmethod
    def _read_png_bytes(path: Path) -> bytes:
        """Читает PNG как есть: файл уже сжат, повторное decode+encode в фоне только жжёт CPU."""
        try:
            return path.read_bytes()
        except Exception:
            return b""

    def poll_ready(self) -> tuple[int, int]:
        total = len(self._futures)
        done = 0
        for key, fut in list(self._futures.items()):
            if fut.done():
                done += 1
                if key not in self._raw_buffers:
                    try:
                        self._raw_buffers[key] = fut.result()
                    except Exception:
                        self._raw_buffers[key] = b""
        return done, total

    def preload_court_textures(self, char_ids: set[str], layout: dict) -> int:
        if not layout:
            return 0
        count = 0
        for slot_key, cfg in layout.items():
            if not isinstance(cfg, dict):
                continue
            name = cfg.get("name", slot_key)
            if name not in char_ids:
                continue
            crop = float(cfg.get("crop_bottom", 0.0))
            flip = bool(cfg.get("flip_x", False))
            bright = float(cfg.get("brightness", 1.0))
            self._executor.submit(self._prepare_court_tex, name, crop, flip, bright)
            count += 1
        return count

    def _prepare_court_tex(
        self, char_id: str, crop_bottom: float, flip_x: bool, brightness: float
    ) -> None:
        try:
            self.get_court_character_texture(char_id, crop_bottom, flip_x, brightness)
        except Exception as exc:
            logger.warning("court tex '%s': %s", char_id, exc)

    # ------------------------------------------------- Процедурный СССР-антураж
    def get_soviet_paper_texture(
        self, width: int = 920, height: int = 580, tone: str = "paper"
    ) -> arcade.Texture:
        """Векторизованная текстура архивной бумаги/картона с волокном, лёгкой линовкой и старением краёв."""
        key = f"proc_paper_v2:{width}x{height}:{tone}"
        if key in self._textures:
            return self._textures[key]

        import numpy as np

        base = (
            np.array([234, 224, 184], dtype=np.float32)
            if tone == "paper"
            else np.array([204, 182, 136], dtype=np.float32)
        )
        rng = np.random.default_rng(1986 if tone == "paper" else 1934)
        grain = rng.integers(-6, 7, size=(height, width, 1), dtype=np.int16).astype(np.float32)

        yy = np.minimum(np.arange(height), height - 1 - np.arange(height))[:, None] / 52.0
        xx = np.minimum(np.arange(width), width - 1 - np.arange(width))[None, :] / 52.0
        vign = np.minimum(1.0, np.minimum(yy, xx))[:, :, None]
        darken = (1.0 - vign) * 26.0

        arr = np.empty((height, width, 4), dtype=np.float32)
        arr[:, :, :3] = base + grain - darken
        arr[:, :, 2] -= darken[:, :, 0] * 0.15
        arr[:, :, 3] = 255.0

        if tone == "paper":
            # Тонкая архивная разлиновка каждые 34 пикс.
            arr[68::34, 24:-24, 0] -= 10
            arr[68::34, 24:-24, 1] -= 8
            arr[68::34, 24:-24, 2] -= 4

        rgba = np.clip(arr, 0, 255).astype(np.uint8)
        img = Image.fromarray(rgba, mode="RGBA")
        tex = self._pil_to_texture(img)
        self._textures[key] = tex
        return tex

    def get_oak_desk_texture(self, width: int = 1280, height: int = 720) -> arcade.Texture:
        """Тёмный лакированный дуб стола дежурного/Совета с текстурой древесных волокон."""
        key = f"proc_oak:{width}x{height}"
        if key in self._textures:
            return self._textures[key]

        import numpy as np

        rng = np.random.default_rng(1979)
        y = np.linspace(0.0, 22.0, height)[:, None]
        x = np.linspace(0.0, 6.0, width)[None, :]
        ring = np.sin(y * 1.4 + np.sin(x * 1.9 + y * 0.12) * 2.1) * 5.5
        fine = rng.integers(-3, 4, size=(height, width), dtype=np.int16).astype(np.float32)

        arr = np.empty((height, width, 4), dtype=np.float32)
        arr[:, :, 0] = 44.0 + ring + fine
        arr[:, :, 1] = 31.0 + ring * 0.75 + fine * 0.8
        arr[:, :, 2] = 21.0 + ring * 0.45 + fine * 0.6
        arr[:, :, 3] = 255.0
        rgba = np.clip(arr, 0, 255).astype(np.uint8)
        tex = self._pil_to_texture(Image.fromarray(rgba, mode="RGBA"))
        self._textures[key] = tex
        return tex

    def get_baize_texture(self, width: int = 1280, height: int = 240) -> arcade.Texture:
        """Классическое советское зелёное сукно столов заседаний и контур."""
        key = f"proc_baize:{width}x{height}"
        if key in self._textures:
            return self._textures[key]

        import numpy as np

        rng = np.random.default_rng(1986)
        weave = rng.integers(-6, 7, size=(height, width), dtype=np.int16).astype(np.float32)
        yy = (np.arange(height) / max(1, height - 1))[:, None]
        shade = 0.85 + 0.20 * np.sin(yy * 3.14159)

        arr = np.empty((height, width, 4), dtype=np.float32)
        arr[:, :, 0] = (28.0 + weave * 0.6) * shade
        arr[:, :, 1] = (58.0 + weave) * shade
        arr[:, :, 2] = (40.0 + weave * 0.7) * shade
        arr[:, :, 3] = 255.0
        rgba = np.clip(arr, 0, 255).astype(np.uint8)
        tex = self._pil_to_texture(Image.fromarray(rgba, mode="RGBA"))
        self._textures[key] = tex
        return tex

    def get_lamp_vignette_texture(self, width: int = 1280, height: int = 720) -> arcade.Texture:
        """Тёплый свет зелёно-янтарной настольной лампы по центру + глубокие тени по углам."""
        key = f"proc_lamp_v2:{width}x{height}"
        if key in self._textures:
            return self._textures[key]

        import numpy as np

        yy = (np.arange(height, dtype=np.float32)[:, None] - height * 0.44) / (height * 0.68)
        xx = (np.arange(width, dtype=np.float32)[None, :] - width * 0.48) / (width * 0.64)
        dist = np.sqrt(xx * xx + yy * yy)
        warmth = np.clip(1.0 - dist, 0.0, 1.0) ** 1.35

        arr = np.empty((height, width, 4), dtype=np.float32)
        arr[:, :, 0] = 15.0 + 48.0 * warmth
        arr[:, :, 1] = 15.0 + 42.0 * warmth
        arr[:, :, 2] = 11.0 + 21.0 * warmth
        arr[:, :, 3] = 255.0
        rgba = np.clip(arr, 0, 255).astype(np.uint8)
        tex = self._pil_to_texture(Image.fromarray(rgba, mode="RGBA"))
        self._textures[key] = tex
        return tex

    # ------------------------------------------------- Векторная графика CairoSVG (2x DPI)
    def _svg_to_texture(
        self, key: str, svg_xml: str, out_w: int, out_h: int
    ) -> arcade.Texture | None:
        if key in self._textures:
            return self._textures[key]
        try:
            import resvg_py

            png_bytes = resvg_py.svg_to_bytes(
                svg_string=svg_xml,
                width=out_w * 2,
                height=out_h * 2,
            )
            with Image.open(io.BytesIO(png_bytes)) as im:
                down = im.convert("RGBA").resize((out_w, out_h), Image.Resampling.LANCZOS)
                tex = self._pil_to_texture(down)
                self._textures[key] = tex
                return tex
        except Exception as exc:
            logger.warning("SVG '%s' fallback: %s", key, exc)
            return None

    def get_svg_soviet_emblem(self, size: int = 96) -> arcade.Texture | None:
        """Векторная гербовая эмблема дела МВД / Сельсовета 1986 года (колосья, звезда, лента)."""
        svg = """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 120 120">
          <circle cx="60" cy="60" r="54" fill="#701814" stroke="#ba9442" stroke-width="3.5"/>
          <circle cx="60" cy="60" r="46" fill="none" stroke="#e6dabe" stroke-width="1.2" stroke-dasharray="3,2"/>
          <path d="M26 78 C20 55, 28 33, 45 24" fill="none" stroke="#ba9442" stroke-width="3" stroke-linecap="round"/>
          <path d="M94 78 C100 55, 92 33, 75 24" fill="none" stroke="#ba9442" stroke-width="3" stroke-linecap="round"/>
          <circle cx="30" cy="54" r="3" fill="#e0ac52"/>
          <circle cx="34" cy="41" r="3" fill="#e0ac52"/>
          <circle cx="90" cy="54" r="3" fill="#e0ac52"/>
          <circle cx="86" cy="41" r="3" fill="#e0ac52"/>
          <polygon points="60,26 67,46 88,46 71,58 77,78 60,66 43,78 49,58 32,46 53,46"
                   fill="#e0ac52" stroke="#1c1611" stroke-width="1.8"/>
          <rect x="24" y="84" width="72" height="16" rx="2" fill="#9e221c" stroke="#ba9442" stroke-width="1.5"/>
          <text x="60" y="95" font-family="serif" font-size="9.5" font-weight="bold"
                fill="#e6dabe" text-anchor="middle" letter-spacing="1.2">МВД · 1986</text>
        </svg>
        """
        return self._svg_to_texture(f"svg_emblem:{size}", svg, size, size)

    def get_svg_wax_seal(self, size: int = 132) -> arcade.Texture | None:
        """Круглый казённый штемпель сельсовета / РОВД с зубчатой кромкой."""
        svg = """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 140 140">
          <g transform="rotate(-9 70 70)">
            <circle cx="70" cy="70" r="62" fill="none" stroke="#8a201b" stroke-width="3.2" stroke-opacity="0.88"/>
            <circle cx="70" cy="70" r="55" fill="none" stroke="#8a201b" stroke-width="1.2" stroke-opacity="0.82"/>
            <circle cx="70" cy="70" r="38" fill="none" stroke="#8a201b" stroke-width="1.5" stroke-opacity="0.82"/>
            <text x="70" y="29" font-family="sans-serif" font-size="9" font-weight="bold"
                  fill="#8a201b" fill-opacity="0.9" text-anchor="middle" letter-spacing="1">РОВД · ЗАРЯ-12</text>
            <text x="70" y="117" font-family="sans-serif" font-size="8.5" font-weight="bold"
                  fill="#8a201b" fill-opacity="0.9" text-anchor="middle" letter-spacing="1">ДЕЛО № 14/86</text>
            <polygon points="70,48 75,61 89,61 78,69 82,82 70,74 58,82 62,69 51,61 65,61"
                     fill="none" stroke="#8a201b" stroke-width="2" stroke-opacity="0.88"/>
            <text x="70" y="96" font-family="monospace" font-size="8.5" font-weight="bold"
                  fill="#8a201b" fill-opacity="0.9" text-anchor="middle">УТВЕРЖДЕНО</text>
          </g>
        </svg>
        """
        return self._svg_to_texture(f"svg_seal:{size}", svg, size, size)

    def get_svg_divider(self, width: int = 560, height: int = 24) -> arcade.Texture | None:
        """Архивный линейный разделитель со звездой по центру."""
        svg = """
        <svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 560 24">
          <line x1="10" y1="12" x2="255" y2="12" stroke="#801e19" stroke-width="2"/>
          <line x1="305" y1="12" x2="550" y2="12" stroke="#801e19" stroke-width="2"/>
          <line x1="30" y1="16" x2="245" y2="16" stroke="#584c3e" stroke-width="0.9"/>
          <line x1="315" y1="16" x2="530" y2="16" stroke="#584c3e" stroke-width="0.9"/>
          <polygon points="280,3 283,10 291,10 285,14 287,21 280,17 273,21 275,14 269,10 277,10"
                   fill="#801e19"/>
        </svg>
        """
        return self._svg_to_texture(f"svg_div:{width}x{height}", svg, width, height)

    # --------------------------------------------------------------- public
    def materialize_step(self, max_items: int = 6) -> tuple[int, int]:
        """Пошагово декодирует готовые байты в arcade.Texture (CPU-этап прогрева)."""
        keys = [
            key
            for key, raw in self._raw_buffers.items()
            if raw and key not in self._textures and key not in self._missing
        ]
        done = len(self._textures)
        total = done + len(keys)
        for key in keys[:max_items]:
            try:
                tex = arcade.load_texture(io.BytesIO(self._raw_buffers[key]))
                self._textures[key] = tex
                done += 1
            except Exception as exc:
                logger.warning("materialize '%s': %s", key, exc)
                self._missing.add(key)
                total -= 1
        return done, max(total, done)

    def gpu_warm_step(self, max_items: int = 6) -> tuple[int, int]:
        """Пошагово заливает готовые текстуры в GPU-атлас (устраняет фризы первого показа)."""
        ctx = getattr(arcade, "ctx", None)
        if ctx is None:
            return 0, 0
        try:
            atlas = ctx.default_atlas
        except Exception:
            return 0, 0
        keys = [key for key, tex in self._textures.items() if key not in self._gpu_done]
        total = len(self._gpu_done) + len(keys)
        done = 0
        for key in keys[:max_items]:
            tex = self._textures.get(key)
            if tex is None:
                self._gpu_done.add(key)
                continue
            try:
                if not atlas.has_texture(tex):
                    atlas.add(tex)
                self._gpu_done.add(key)
                done += 1
            except Exception as exc:
                logger.warning("gpu warm '%s': %s", key, exc)
                self._gpu_done.add(key)
        return len(self._gpu_done), total

    def gpu_warm_textures(self, textures: list[arcade.Texture]) -> int:
        """Прогревает конкретный список текстур в GPU-атласе (ауры, пропсы, процедурные)."""
        ctx = getattr(arcade, "ctx", None)
        if ctx is None:
            return 0
        try:
            atlas = ctx.default_atlas
        except Exception:
            return 0
        warmed = 0
        for tex in textures:
            try:
                if tex is not None and not atlas.has_texture(tex):
                    atlas.add(tex)
                    warmed += 1
            except Exception as exc:
                logger.warning("gpu warm tex: %s", exc)
        return warmed

    def get_texture(self, rel_path: str) -> arcade.Texture | None:
        norm_key = rel_path.replace("\\", "/")
        if norm_key in self._textures:
            return self._textures[norm_key]
        if norm_key in self._missing:
            return None

        raw = self._raw_buffers.get(norm_key)
        if raw is None:
            full_path = self.asset_dir / norm_key
            if not full_path.exists():
                self._missing.add(norm_key)
                return None
            raw = self._read_png_bytes(full_path)
            self._raw_buffers[norm_key] = raw

        if not raw:
            self._missing.add(norm_key)
            return None

        try:
            tex = arcade.load_texture(io.BytesIO(raw))
        except Exception as exc:
            logger.warning("decode '%s': %s", norm_key, exc)
            self._missing.add(norm_key)
            return None
        self._textures[norm_key] = tex
        return tex

    def get_first_prop_texture(self, subfolder: str = "props_ready") -> arcade.Texture | None:
        folder = self.asset_dir / subfolder
        if not folder.exists():
            return None
        pngs = sorted(folder.glob("*.png"))
        if not pngs:
            return None
        first_png = next(iter(pngs))
        rel_key = first_png.relative_to(self.asset_dir).as_posix()
        return self.get_texture(rel_key)

    def get_character_texture(
        self, char_id: str, emotion: str = "neutral"
    ) -> arcade.Texture | None:
        for folder in ("game_ready", "game_ready_recolored"):
            tex = self.get_texture(f"{folder}/{char_id}/{emotion}.png")
            if tex:
                return tex
            fallback = self.get_texture(f"{folder}/{char_id}/neutral.png")
            if fallback:
                return fallback
        return None

    def get_court_character_texture(
        self,
        char_id: str,
        crop_bottom: float = 0.0,
        flip_x: bool = False,
        brightness: float = 1.0,
    ) -> arcade.Texture | None:
        cache_key = f"court:{char_id}:{crop_bottom:.2f}:{flip_x}:{brightness:.2f}"
        if cache_key in self._textures:
            return self._textures[cache_key]

        for folder in ("game_ready", "game_ready_recolored"):
            p = self.asset_dir / folder / char_id / "neutral.png"
            if p.exists():
                with Image.open(p) as src:
                    pil_img = src.convert("RGBA")
                    w, h = pil_img.size
                    if crop_bottom > 0.01:
                        pil_img = pil_img.crop((0, 0, w, max(20, int(h * (1.0 - crop_bottom)))))
                    if flip_x:
                        pil_img = pil_img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                    if abs(brightness - 1.0) > 0.02:
                        r, g, b, a = pil_img.split()
                        rgb = ImageEnhance.Brightness(Image.merge("RGB", (r, g, b))).enhance(
                            brightness
                        )
                        rr, gg, bb = rgb.split()
                        pil_img = Image.merge("RGBA", (rr, gg, bb, a))
                    tex = self._pil_to_texture(pil_img)
                    self._textures[cache_key] = tex
                    return tex
        return None

    def make_window_fallback_texture(self, width: int = 1280, height: int = 720) -> arcade.Texture:
        """Процедурное окно дежурной части 1986 года, если props_ready/*.png отсутствуют."""
        key = f"proc_win:{width}x{height}"
        if key in self._textures:
            return self._textures[key]
        img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        # Стена кабинета вокруг проёма окошка
        wall = (48, 44, 36, 255)
        frame = (84, 58, 36, 255)
        trim = (128, 96, 56, 255)
        wx0, wy0, wx1, wy1 = 420, 175, 860, 565
        draw.rectangle((0, 0, width, wy0), fill=wall)
        draw.rectangle((0, wy1, width, height), fill=wall)
        draw.rectangle((0, wy0, wx0, wy1), fill=wall)
        draw.rectangle((wx1, wy0, width, wy1), fill=wall)
        draw.rectangle((wx0 - 16, wy0 - 16, wx1 + 16, wy1 + 16), outline=frame, width=16)
        draw.rectangle((wx0, wy0, wx1, wy1), outline=trim, width=3)
        # Подоконник
        draw.rectangle(
            (wx0 - 34, wy1 - 6, wx1 + 34, wy1 + 22), fill=(72, 48, 30, 255), outline=trim, width=2
        )
        # Решётка окошка приёма граждан
        for gx in range(wx0 + 72, wx1, 72):
            draw.line((gx, wy0 + 18, gx, wy1 - 12), fill=(32, 30, 28, 210), width=4)
        draw.line(
            (wx0 + 16, (wy0 + wy1) // 2 + 60, wx1 - 16, (wy0 + wy1) // 2 + 60),
            fill=(32, 30, 28, 210),
            width=4,
        )

        tex = self._pil_to_texture(img)
        self._textures[key] = tex
        return tex

    def make_fallback_card_texture(
        self,
        key: str,
        width: int,
        height: int,
        fill_rgba: tuple[int, int, int, int],
        border_rgba: tuple[int, int, int, int] = (28, 22, 17, 255),
        label: str = "",
    ) -> arcade.Texture:
        """Процедурная заглушка для предметов стола или силуэта жителя при запуске без PNG-пака."""
        full_key = f"proc_card:{key}:{width}x{height}"
        if full_key in self._textures:
            return self._textures[full_key]
        img = Image.new("RGBA", (width, height), fill_rgba)
        draw = ImageDraw.Draw(img)
        draw.rectangle((0, 0, width - 1, height - 1), outline=border_rgba, width=4)
        draw.rectangle((6, 6, width - 7, height - 7), outline=(186, 148, 66, 180), width=2)
        if label:
            from PIL import ImageFont

            font = None
            for fname in ("PTSans-Bold.ttf", "PTSerif-Bold.ttf", "PTSans-Regular.ttf"):
                fpath = self.asset_dir / "fonts" / fname
                if fpath.exists():
                    try:
                        font = ImageFont.truetype(str(fpath), size=max(14, min(26, height // 8)))
                        break
                    except Exception:
                        pass
            if font is None:
                font = ImageFont.load_default()
            luma = 0.299 * fill_rgba[0] + 0.587 * fill_rgba[1] + 0.114 * fill_rgba[2]
            text_col = (28, 22, 17, 255) if luma > 140 else (230, 218, 190, 255)
            draw.multiline_text(
                (width // 2, height // 2),
                label,
                fill=text_col,
                font=font,
                anchor="mm",
                align="center",
            )
        tex = self._pil_to_texture(img)
        self._textures[full_key] = tex
        return tex

    def get_bullets_prop_texture(self, count: int) -> arcade.Texture:
        """Возвращает реальный PNG патронов (desk_ready/bullets.png|ammo.png) или процедурную пачку с гильзами."""
        for rel in ("desk_ready/bullets.png", "desk_ready/ammo.png"):
            real_tex = self.get_texture(rel)
            if real_tex is not None:
                return real_tex
        safe_count = max(0, int(count))
        key = f"proc_bullets:{safe_count}"
        if key in self._textures:
            return self._textures[key]
        raw = build_bullets_prop_bytes(safe_count, font_dir=self.asset_dir / "fonts")
        tex = arcade.load_texture(io.BytesIO(raw))
        self._textures[key] = tex
        return tex

    def get_gunsmoke_puff_texture(self, size: int = 128) -> arcade.Texture:
        """Возвращает объёмный рваный клуб порохового дыма."""
        key = f"proc_gunsmoke:{size}"
        if key in self._textures:
            return self._textures[key]
        raw = build_gunsmoke_puff_bytes(size=size)
        tex = arcade.load_texture(io.BytesIO(raw))
        self._textures[key] = tex
        return tex

    def get_contour_highlight_texture(
        self,
        tex: arcade.Texture,
        cache_key: str,
        color: tuple[int, int, int, int] = (232, 178, 84, 240),
        width: int = 4,
    ) -> arcade.Texture | None:
        """Генерирует и кэширует обводку строго по альфа-контуру предмета (без квадратной рамки)."""
        full_key = f"contour:{cache_key}:{width}:{color}"
        if full_key in self._textures:
            return self._textures[full_key]
        pil_img = getattr(tex, "image", None)
        if pil_img is None:
            return None
        try:
            outline_img = build_contour_outline_image(pil_img, color=color, width=width)
            out_tex = self._pil_to_texture(outline_img)
            self._textures[full_key] = out_tex
            return out_tex
        except Exception as exc:
            logger.warning("contour highlight '%s': %s", cache_key, exc)
            return None

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False)