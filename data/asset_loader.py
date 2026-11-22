import io
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Optional, Tuple
import arcade
from PIL import Image, ImageDraw, ImageEnhance


class AsyncAssetLoader:
    """Фоновый загрузчик PNG + процедурный генератор советской бумаги, папки и ламповой виньетки."""

    def __init__(self, asset_dir: Path, max_workers: int = 4):
        self.asset_dir = asset_dir
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._futures = {}
        self._raw_buffers: Dict[str, bytes] = {}
        self._textures: Dict[str, arcade.Texture] = {}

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
        with Image.open(path) as img:
            rgba = img.convert("RGBA")
            buf = io.BytesIO()
            rgba.save(buf, format="PNG")
            return buf.getvalue()

    def poll_ready(self) -> Tuple[int, int]:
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
            print(f"[AssetLoader] court tex '{char_id}': {exc}")

    # ------------------------------------------------- Процедурный СССР-антураж
    def get_soviet_paper_texture(self, width: int = 920, height: int = 580, tone: str = "paper") -> arcade.Texture:
        """Генерирует текстуру архивной бумаги или картона папки с зерном и мягким затемнением краёв."""
        key = f"proc_paper:{width}x{height}:{tone}"
        if key in self._textures:
            return self._textures[key]

        base = (232, 217, 185) if tone == "paper" else (196, 173, 134)
        img = Image.new("RGBA", (width, height), (*base, 255))
        px = img.load()
        rng = random.Random(1986 if tone == "paper" else 1934)

        for y in range(height):
            edge_y = min(y, height - 1 - y) / 48.0
            vy = min(1.0, edge_y)
            for x in range(width):
                edge_x = min(x, width - 1 - x) / 48.0
                v = min(vy, min(1.0, edge_x))
                grain = rng.randint(-7, 7)
                darken = int((1.0 - v) * 24)
                r = max(0, min(255, base[0] + grain - darken))
                g = max(0, min(255, base[1] + grain - darken))
                b = max(0, min(255, base[2] + grain - int(darken * 1.1)))
                px[x, y] = (r, g, b, 255)

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        tex = arcade.load_texture(buf)
        self._textures[key] = tex
        return tex

    def get_lamp_vignette_texture(self, width: int = 1280, height: int = 720) -> arcade.Texture:
        """Тёплый свет зелёно-янтарной настольной лампы по центру + глубокие тени по углам."""
        key = f"proc_lamp:{width}x{height}"
        if key in self._textures:
            return self._textures[key]

        img = Image.new("RGBA", (width, height), (14, 12, 10, 255))
        draw = ImageDraw.Draw(img)
        cx, cy = int(width * 0.48), int(height * 0.44)
        steps = 28
        for i in range(steps, 0, -1):
            frac = i / steps
            rx = int(width * 0.72 * frac)
            ry = int(height * 0.78 * frac)
            warmth = 1.0 - frac
            r = int(16 + 44 * warmth)
            g = int(14 + 34 * warmth)
            b = int(11 + 18 * warmth)
            draw.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=(r, g, b, 255))

        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        tex = arcade.load_texture(buf)
        self._textures[key] = tex
        return tex

    # --------------------------------------------------------------- public
    def get_texture(self, rel_path: str) -> Optional[arcade.Texture]:
        norm_key = rel_path.replace("\\", "/")
        if norm_key in self._textures:
            return self._textures[norm_key]

        raw = self._raw_buffers.get(norm_key)
        if raw is None:
            full_path = self.asset_dir / norm_key
            if not full_path.exists():
                return None
            raw = self._read_png_bytes(full_path)
            self._raw_buffers[norm_key] = raw

        if not raw:
            return None

        tex = arcade.load_texture(io.BytesIO(raw))
        self._textures[norm_key] = tex
        return tex

    def get_first_prop_texture(self, subfolder: str = "props_ready") -> Optional[arcade.Texture]:
        folder = self.asset_dir / subfolder
        if not folder.exists():
            return None
        pngs = sorted(folder.glob("*.png"))
        if not pngs:
            return None
        first_png = next(iter(pngs))
        rel_key = first_png.relative_to(self.asset_dir).as_posix()
        return self.get_texture(rel_key)

    def get_character_texture(self, char_id: str, emotion: str = "neutral") -> Optional[arcade.Texture]:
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
    ) -> Optional[arcade.Texture]:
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
                        rgb = ImageEnhance.Brightness(Image.merge("RGB", (r, g, b))).enhance(brightness)
                        rr, gg, bb = rgb.split()
                        pil_img = Image.merge("RGBA", (rr, gg, bb, a))
                    buf = io.BytesIO()
                    pil_img.save(buf, format="PNG")
                    buf.seek(0)
                    tex = arcade.load_texture(buf)
                    self._textures[cache_key] = tex
                    return tex
        return None

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False)
