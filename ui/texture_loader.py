import hashlib
import io
from collections import deque
from concurrent.futures import Future

import arcade

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None  # type: ignore

from core.logging_config import get_logger
from data import procedural_assets as proc
from data.asset_loader import AsyncAssetLoader

logger = get_logger(__name__)

# Жёсткий потолок CPU-кэша текстур: страховка от медленного роста памяти за долгую смену.
MAX_CACHED_TEXTURES = 256

# Полная площадь (px) текстуры, которую СЧИТАЕМ МЕЛКОЙ и массово прогреваем в атлас.
# Все крупные (портреты 562x762 ~ 1.7 МБ VRAM, фоны 1280x720 ~ 3.7 МБ, 4608x3072 ~ 56 МБ!)
# в атлас массово НЕ заливаются: 300+ таких текстур не влезают даже в атлас 4096x4096
# (67 МБ), атлас раздувался авто-ресайзами (каждый = полная перевыделение) до гигабайта.
_SMALL_TEXTURE_AREA = 512 * 512

# Лимит по большей стороне при декодировании ассетов.
# Портреты жителей рисуются на экране высотой ~450-610 px (char_scale 0.8),
# фоны/пропсы — максимум на ширину окна 1280 px. Крупнее хранить в VRAM бессмысленно.
_CHAR_MAX_SIDE = 640
_GENERIC_MAX_SIDE = 1440


class TextureLoader:
    """Превращает ассеты из data-источника в arcade.Texture и греет GPU-атлас.

    Единственный владелец текстурного кэша и поэтапного прогрева (фоновая
    материализация CPU -> заливка в атлас), чтобы первый кадр не подвисал.
    """

    def __init__(self, source: AsyncAssetLoader):
        self.source = source
        self._textures: dict[str, arcade.Texture] = {}
        self._tex_missing: set[str] = set()
        self._gpu_done: set[str] = set()
        self._outline_futures: dict[str, Future] = {}
        self._paper_futures: dict[str, Future] = {}
        self._gpu_warm_queue: deque[arcade.Texture] = deque()
        self._gpu_warm_queued: set[int] = set()

    def _remember(self, key: str, tex: arcade.Texture) -> None:
        """Кладёт текстуру в кэш с LRU-вытеснением (потолок MAX_CACHED_TEXTURES).

        Каждая новая текстура автоматически ставится в очередь GPU-прогрева:
        atlas.add произойдёт в ближайшем drain_deferred (вне кадра отрисовки),
        а не upload'ом в момент первого показа. Дедуп по id в queue_gpu_warm
        делает повторные постановки бесплатными.
        """
        self._textures[key] = tex
        self.queue_gpu_warm(tex, allow_big=False)
        if len(self._textures) <= MAX_CACHED_TEXTURES:
            return
        protected = set(self._paper_futures) | set(self._outline_futures)
        # сначала вытесняем негретые (их дёшево перезагрузить из source)
        evictable = [k for k in self._textures if k not in self._gpu_done and k not in protected and k != key]
        for k in evictable[: len(self._textures) - MAX_CACHED_TEXTURES]:
            self._textures.pop(k, None)
        if len(self._textures) <= MAX_CACHED_TEXTURES:
            return
        evictable = [k for k in self._textures if k not in protected and k != key]
        for k in evictable[: len(self._textures) - MAX_CACHED_TEXTURES]:
            self._textures.pop(k, None)

    @property
    def asset_dir(self):
        return self.source.asset_dir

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

    # ------------------------------------------------- фоновый прогрев
    def queue_all_assets(self) -> int:
        return self.source.queue_all_assets()

    def poll_ready(self) -> tuple[int, int]:
        return self.source.poll_ready()

    def warm_procedural_textures(self) -> int:
        """Фоново прогревает тяжёлые процедурные текстуры, чтобы первый кадр не подвисал.

        Помимо базового набора греются ключи РОВНО тех размеров, которые
        запрашивают вьюхи (ending/start_menu/raid/court): прогрев с другим
        размером не попадает в кэш по ключу, и вьюха генерирует текстуру
        заново уже в кадре (50-150 мс на каждую смену сцены).
        """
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
        jobs.extend(self._view_exact_warm_jobs())
        count = 0
        for fn, args in jobs:
            self.source.submit(self._safe_warm, fn, args)
            count += 1
        return count

    def _view_exact_warm_jobs(self) -> list[tuple]:
        """Ключи текстур с размерами, которые вьюхи реально запрашивают.

        ВАЖНО: методы обязаны быть СВЯЗАННЫМИ (self.get_...), а не TextureLoader.get_...
        Раньше здесь стояли несвязанные методы — при вызове fn(*args) первый аргумент
        (например 1280) становился self, и каждый прогрев падал с
        "'int' object has no attribute '_textures'". Точные ключи вьюх не грелись ВООБЩЕ,
        и каждая вьюха генерировала виньетку/бумагу синхронно в конструкторе (фриз перехода).

        Размеры берутся из тех же конфигов, что и во вьюхах, поэтому при
        смене screen/layout прогрев остаётся точным.
        """
        jobs: list[tuple] = []
        try:
            from data.config_loader import get_game_config, get_ui_layout_section

            scr = get_game_config().get("screen", {})
            w = int(scr.get("width", 1280))
            h = int(scr.get("height", 720))
            # lamp-виньетка: ending/evening/raid/morning_report просят (screen_w, screen_h)
            jobs.append((self.get_lamp_vignette_texture, (w, h)))
            # бумага ending_view/start_menu_view: экран минус двойной отступ layout
            for section in ("ending", "start_menu"):
                margin = int(get_ui_layout_section(section).get("margin", 26))
                jobs.append(
                    (self.get_soviet_paper_texture, (w - margin * 2, h - margin * 2, "paper"))
                )
            # бумага morning_report: paper_rect из layout (ширина/высота листа)
            mr = get_ui_layout_section("morning_report").get(
                "paper_rect", [155, 274, w - 310, 322]
            )
            jobs.append((self.get_soviet_paper_texture, (int(mr[2]), int(mr[3]), "paper")))
            # бумага raid_view: paper_rect из layout, высота минус 30
            pr = get_ui_layout_section("raid").get("paper_rect", [0, 0, 560, 380])
            jobs.append(
                (
                    self.get_soviet_paper_texture,
                    (int(pr[2]), max(200, int(pr[3]) - 30), "paper"),
                )
            )
            # сургуч/эмблема/разделитель в размерах ending_view (106/76/560x22);
            # размеры start_menu (132/96/560x24) уже греются в базовом наборе.
            jobs.append((self.get_svg_wax_seal, (106,)))
            jobs.append((self.get_svg_soviet_emblem, (76,)))
            jobs.append((self.get_svg_divider, (560, 22)))
        except Exception as exc:
            logger.warning("view-exact warm jobs: %s", exc)
        return jobs

    @staticmethod
    def _safe_warm(fn, args) -> None:
        try:
            fn(*args)
        except Exception as exc:
            logger.warning("warm procedural '%s': %s", getattr(fn, "__name__", fn), exc)

    # ------------------------------------------------- процедурный СССР-антураж
    @staticmethod
    def _int_dim(value: int | float, minimum: int = 1) -> int:
        return max(minimum, int(round(value)))

    def get_soviet_paper_texture(
        self, width: int = 920, height: int = 580, tone: str = "paper"
    ) -> arcade.Texture:
        w, h = self._int_dim(width), self._int_dim(height)
        key = f"proc_paper_v2:{w}x{h}:{tone}"
        if key in self._textures:
            return self._textures[key]
        tex = self._pil_to_texture(proc.build_soviet_paper_image(w, h, tone))
        self._remember(key, tex)
        return tex

    def request_soviet_paper_texture(self, width: int, height: int, tone: str = "paper") -> bool:
        """
        Ставит PIL-рендер бумаги в фоновый поток (результат собирается в drain_deferred).

        Пока бумага не готова, get_cached_soviet_paper_texture() возвращает None и вьюха
        спокойно рисует досье-панель без подложки.
        """
        w, h = self._int_dim(width), self._int_dim(height)
        key = f"proc_paper_v2:{w}x{h}:{tone}"
        if key in self._textures or key in self._paper_futures:
            return False
        self._paper_futures[key] = self.source.submit(
            proc.build_soviet_paper_image, w, h, tone
        )
        return True

    def get_cached_soviet_paper_texture(
        self, width: int, height: int, tone: str = "paper"
    ) -> arcade.Texture | None:
        """Возвращает только уже готовую бумагу, без генерации в кадре."""
        w, h = self._int_dim(width), self._int_dim(height)
        return self._textures.get(f"proc_paper_v2:{w}x{h}:{tone}")

    def get_oak_desk_texture(self, width: int = 1280, height: int = 720) -> arcade.Texture:
        w, h = self._int_dim(width), self._int_dim(height)
        key = f"proc_oak:{w}x{h}"
        if key in self._textures:
            return self._textures[key]
        tex = self._pil_to_texture(proc.build_oak_desk_image(w, h))
        self._remember(key, tex)
        return tex

    def get_baize_texture(self, width: int = 1280, height: int = 240) -> arcade.Texture:
        w, h = self._int_dim(width), self._int_dim(height)
        key = f"proc_baize:{w}x{h}"
        if key in self._textures:
            return self._textures[key]
        tex = self._pil_to_texture(proc.build_baize_image(w, h))
        self._remember(key, tex)
        return tex

    def get_lamp_vignette_texture(self, width: int = 1280, height: int = 720) -> arcade.Texture:
        w, h = self._int_dim(width), self._int_dim(height)
        key = f"proc_lamp_v2:{w}x{h}"
        if key in self._textures:
            return self._textures[key]
        tex = self._pil_to_texture(proc.build_lamp_vignette_image(w, h))
        self._remember(key, tex)
        return tex

    def request_lamp_vignette_texture(self, width: int, height: int) -> bool:
        """
        Ставит PIL-рендер ламповой виньетки в фоновый поток (результат собирается
        в drain_deferred, там же _remember + прогрев GPU).

        Пока виньетка не готова, get_cached_lamp_vignette_texture() возвращает None
        и вьюха спокойно рисует кадр без затемнения по краям — вместо синхронной
        генерации 1280x720 в конструкторе (бывший фриз перехода в Совет/вечер/рейд).
        """
        w, h = self._int_dim(width), self._int_dim(height)
        key = f"proc_lamp_v2:{w}x{h}"
        if key in self._textures or key in self._paper_futures:
            return False
        self._paper_futures[key] = self.source.submit(
            proc.build_lamp_vignette_image, w, h
        )
        return True

    def get_cached_lamp_vignette_texture(
        self, width: int, height: int
    ) -> arcade.Texture | None:
        """Возвращает только уже готовую виньетку, без генерации в кадре."""
        w, h = self._int_dim(width), self._int_dim(height)
        return self._textures.get(f"proc_lamp_v2:{w}x{h}")

    # ------------------------------------------------- векторная графика
    def _svg_to_texture(
        self, key: str, svg_xml: str, out_w: int, out_h: int
    ) -> arcade.Texture | None:
        if key in self._textures:
            return self._textures[key]
        img = proc.render_svg_image(svg_xml, self._int_dim(out_w), self._int_dim(out_h))
        if img is None:
            return None
        tex = self._pil_to_texture(img)
        self._remember(key, tex)
        return tex

    def get_svg_soviet_emblem(self, size: int = 96) -> arcade.Texture | None:
        """Векторная гербовая эмблема дела МВД / Сельсовета 1986 года."""
        s = self._int_dim(size)
        return self._svg_to_texture(f"svg_emblem:{s}", proc.SVG_SOVIET_EMBLEM, s, s)

    def get_svg_wax_seal(self, size: int = 132) -> arcade.Texture | None:
        """Круглый казённый штемпель сельсовета / РОВД с зубчатой кромкой."""
        s = self._int_dim(size)
        return self._svg_to_texture(f"svg_seal:{s}", proc.SVG_WAX_SEAL, s, s)

    def get_svg_divider(self, width: int = 560, height: int = 24) -> arcade.Texture | None:
        """Архивный линейный разделитель со звездой по центру."""
        w, h = self._int_dim(width), self._int_dim(height)
        return self._svg_to_texture(f"svg_div:{w}x{h}", proc.SVG_DIVIDER, w, h)

    # --------------------------------------------------------------- прогрев
    def materialize_step(self, max_items: int = 6) -> tuple[int, int]:
        """Пошагово декодирует готовые байты в arcade.Texture (CPU-этап прогрева)."""
        keys = [
            key
            for key in self.source.items_ready()
            if key not in self._textures and key not in self._tex_missing
        ]
        done = len(self._textures)
        total = done + len(keys)
        for key in keys[:max_items]:
            raw = self.source.raw_buffer(key)
            try:
                tex = self._decode_asset_texture(raw, key)
                # _remember сам ставит мелкие в очередь прогрева (allow_big=False):
                # массовая заливка крупных в атлас недопустима.
                self._remember(key, tex)
                done += 1
            except Exception as exc:
                logger.warning("materialize '%s': %s", key, exc)
                self._tex_missing.add(key)
                total -= 1
        return done, max(total, done)

    @staticmethod
    def _default_atlas():
        """GPU-атлас окна (None в headless/тестах).

        ВАЖНО: у модуля arcade в 3.3.3 НЕТ атрибута ctx (обращение к нему вызывает
        AttributeError). Единственный корректный доступ — arcade.get_window().ctx.default_atlas.
        Раньше здесь стоял сломанный аксессор (getattr по несуществующему атрибуту модуля) —
        он всегда возвращал None и весь GPU-прогрев был молчаливым no-op: каждая первая
        отрисовка текстуры выполняла загрузку в видеопамять прямо в кадре
        (микрофризы по всей игре).
        """
        try:
            return arcade.get_window().ctx.default_atlas
        except Exception:
            return None

    @staticmethod
    def _texture_area(tex) -> int:
        """Площадь текстуры в пикселях (0 если неизвестна)."""
        try:
            w, h = tex.image.size
            return int(w) * int(h)
        except Exception:
            return 0

    @staticmethod
    def _downscale_for_gpu(img, key: str = ""):
        """Ужимает декодированный ассет до экранных размеров (экономия VRAM и времени атласа).

        Портреты жителей (game_ready*) рисуются не крупнее ~610 px по высоте — лимит 640.
        Остальные ассеты (окно приёмного окошка 4608x3072 = 56 МБ VRAM!, телефон 1547x1176,
        фоны 1280x720) рисуются максимум на ширину окна — лимит 1440.
        Качество на экране 1280x720 не страдает.
        """
        if Image is None:
            return img
        try:
            limit = _CHAR_MAX_SIDE if key.startswith("game_ready") else _GENERIC_MAX_SIDE
            w, h = img.size
            side = max(w, h)
            if side <= limit:
                return img
            k = limit / float(side)
            img = img.resize((max(1, round(w * k)), max(1, round(h * k))), Image.LANCZOS)
        except Exception:
            return img
        return img

    def _decode_asset_texture(self, raw: bytes, key: str):
        """Декодирует PNG/JPG-байты в arcade.Texture с экранным даунскейлом."""
        if Image is not None:
            try:
                with Image.open(io.BytesIO(raw)) as img:
                    pil_img = img if img.mode == "RGBA" else img.convert("RGBA")
                pil_img = self._downscale_for_gpu(pil_img, key)
                return self._pil_to_texture(pil_img)
            except Exception:
                pass
        buf = io.BytesIO(raw)
        return arcade.load_texture(buf)

    def gpu_warm_step(self, max_items: int = 6) -> tuple[int, int]:
        """Пошагово заливает ГОТОВЫЕ МЕЛКИЕ текстуры в GPU-атлас.

        Крупные текстуры (портреты, фоны) массово НЕ греются: одновременно в кадре
        их единицы, а массовая заливка раздувала атлас авто-ресайзами.
        Их прогрев — точечный (preload_court_textures, queue_gpu_warm от вью).
        """
        atlas = self._default_atlas()
        if atlas is None:
            return 0, 0
        keys = [
            key
            for key, tex in self._textures.items()
            if key not in self._gpu_done and self._texture_area(tex) <= _SMALL_TEXTURE_AREA
        ]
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
        atlas = self._default_atlas()
        if atlas is None:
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

    # --------------------------------------------------------------- доступ
    def get_texture(self, rel_path: str) -> arcade.Texture | None:
        norm_key = rel_path.replace("\\", "/")
        if norm_key in self._textures:
            return self._textures[norm_key]
        if self.source.is_missing(norm_key) or norm_key in self._tex_missing:
            return None
        raw = self.source.get_raw(norm_key)
        if not raw:
            return None
        try:
            tex = self._decode_asset_texture(raw, norm_key)
        except Exception as exc:
            logger.warning("decode '%s': %s", norm_key, exc)
            self._tex_missing.add(norm_key)
            return None
        self._remember(norm_key, tex)
        # Мелкие ассеты уйдут в прогрев через _remember (allow_big=False); крупные
        # греются точечно (warm_character_emotions / preload_court_textures).
        return tex

    def get_first_prop_texture(self, subfolder: str = "props_ready") -> arcade.Texture | None:
        keys = self.source.list_png_keys(subfolder)
        if not keys:
            return None
        return self.get_texture(keys[0])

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
            p = self.source.resolve_path(folder) / char_id / "neutral.png"
            if p.exists():
                img = self.source.read_image(p)
                if img is None:
                    continue
                processed = proc.process_portrait_image(img, crop_bottom, flip_x, brightness)
                # Ключ с префиксом game_ready включает портретный лимит 640 px.
                processed = self._downscale_for_gpu(processed, f"game_ready/court:{char_id}")
                tex = self._pil_to_texture(processed)
                self._textures[cache_key] = tex
                # Точечный прогрев: портрет жителя попадёт в атлас через drain_deferred,
                # а не upload'ом в кадре первого показа.
                self.queue_gpu_warm(tex)
                return tex
        return None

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
            self.source.submit(self._prepare_court_tex, name, crop, flip, bright)
            count += 1
        return count

    def _prepare_court_tex(
        self, char_id: str, crop_bottom: float, flip_x: bool, brightness: float
    ) -> None:
        try:
            tex = self.get_court_character_texture(char_id, crop_bottom, flip_x, brightness)
            if tex is not None:
                self.queue_gpu_warm(tex)
        except Exception as exc:
            logger.warning("court tex '%s': %s", char_id, exc)

    def warm_character_emotions(self, char_id: str) -> int:
        """Ставит в фоновый пул декодирование и прогрев ВСЕХ эмоций персонажа.

        Вызывается при появлении посетителя: смены эмоции в диалоге больше не
        декодируют PNG и не заливают атлас в кадре.
        Возвращает число поставленных в очередь файлов.
        """
        if not char_id:
            return 0
        count = 0
        for folder in ("game_ready", "game_ready_recolored"):
            try:
                folder_path = self.source.resolve_path(folder) / char_id
                if not folder_path.exists():
                    continue
                for png in sorted(folder_path.glob("*.png")):
                    rel_key = png.relative_to(self.source.asset_dir).as_posix()
                    if rel_key in self._textures or rel_key in self._tex_missing:
                        continue
                    self.source.submit(self._warm_asset_key, rel_key)
                    count += 1
            except Exception as exc:
                logger.warning("warm emotions '%s': %s", char_id, exc)
        return count

    def _warm_asset_key(self, rel_key: str) -> None:
        try:
            tex = self.get_texture(rel_key)
            if tex is not None:
                self.queue_gpu_warm(tex)
        except Exception as exc:
            logger.warning("warm asset '%s': %s", rel_key, exc)

    # ------------------------------------------------- процедурные заглушки
    def make_window_fallback_texture(self, width: int = 1280, height: int = 720) -> arcade.Texture:
        key = f"proc_win:{width}x{height}"
        if key in self._textures:
            return self._textures[key]
        tex = self._pil_to_texture(proc.build_window_fallback_image(width, height))
        self._remember(key, tex)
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
        full_key = f"proc_card:{key}:{width}x{height}"
        if full_key in self._textures:
            return self._textures[full_key]
        img = proc.build_fallback_card_image(
            self.source.asset_dir / "fonts",
            width,
            height,
            fill_rgba,
            border_rgba,
            label,
        )
        tex = self._pil_to_texture(img)
        self._textures[full_key] = tex
        self.queue_gpu_warm(tex)
        return tex

    def get_bullets_prop_texture(self, count: int) -> arcade.Texture:
        """Реальный PNG патронов (desk_ready/bullets.png|ammo.png) или процедурная пачка."""
        for rel in ("desk_ready/bullets.png", "desk_ready/ammo.png"):
            real_tex = self.get_texture(rel)
            if real_tex is not None:
                return real_tex
        safe_count = max(0, int(count))
        key = f"proc_bullets:{safe_count}"
        if key in self._textures:
            return self._textures[key]
        img = proc.build_bullets_prop_image(safe_count, font_dir=self.source.asset_dir / "fonts")
        tex = self._pil_to_texture(img)
        self._remember(key, tex)
        return tex

    def get_gunsmoke_puff_texture(self, size: int = 128) -> arcade.Texture:
        key = f"proc_gunsmoke:{size}"
        if key in self._textures:
            return self._textures[key]
        tex = self._pil_to_texture(proc.build_gunsmoke_puff_image(size=size))
        self._remember(key, tex)
        return tex

    def get_folded_note_texture(self) -> arcade.Texture:
        """Сложенная записка — квадратик на столе (кэшируется один раз)."""
        key = "proc_folded_note:v1"
        if key in self._textures:
            return self._textures[key]
        tex = self._pil_to_texture(proc.build_folded_note_image())
        self._remember(key, tex)
        return tex

    def get_unfolded_note_texture(self, text: str) -> arcade.Texture:
        """Развёрнутая записка с текстом задачи; кэш на уникальный текст."""
        digest = hashlib.md5(text.encode("utf-8")).hexdigest()[:10]
        key = f"proc_unfolded_note:{digest}"
        if key in self._textures:
            return self._textures[key]
        tex = self._pil_to_texture(
            proc.build_unfolded_note_image(text, font_dir=self.source.asset_dir / "fonts")
        )
        self._remember(key, tex)
        return tex

    def request_contour_highlight_texture(
        self,
        tex: arcade.Texture,
        cache_key: str,
        color: tuple[int, int, int, int] = (232, 178, 84, 240),
        width: int = 4,
    ) -> bool:
        """
        Ставит PIL-генерацию обводки в фоновый поток (без блокировки кадра).

        Результат собирается в drain_deferred(): там же создаётся arcade.Texture и
        текстура ставится в очередь GPU-прогрева. Пока обводка не готова,
        get_cached_contour() возвращает None и отрисовка спокойно обходится без неё.
        """
        full_key = f"contour:{cache_key}:{width}:{color}"
        if full_key in self._textures or full_key in self._outline_futures:
            return False
        pil_img = getattr(tex, "image", None)
        if pil_img is None:
            return False
        self._outline_futures[full_key] = self.source.submit(
            proc.build_contour_outline_image, pil_img, color, width
        )
        return True

    def get_cached_contour(
        self,
        cache_key: str,
        color: tuple[int, int, int, int] = (232, 178, 84, 240),
        width: int = 4,
    ) -> arcade.Texture | None:
        """Возвращает только уже готовую обводку, без генерации в кадре."""
        return self._textures.get(f"contour:{cache_key}:{width}:{color}")

    def queue_gpu_warm(self, tex: arcade.Texture | None, allow_big: bool = True) -> None:
        """Откладывает заливку текстуры в атлас до ближайшего drain_deferred().

        allow_big=False — для МАССОВЫХ постановок (кэш/материализация):
        крупные текстуры (портреты, фоны) не заливаются в атлас конвейером,
        иначе атлас снова раздувается авто-ресайзами. Точечные прогревы
        (портреты суда, контуры, эмоции посетителя) оставляют allow_big=True.
        """
        if tex is None or id(tex) in self._gpu_warm_queued:
            return
        if not allow_big and self._texture_area(tex) > _SMALL_TEXTURE_AREA:
            return
        self._gpu_warm_queued.add(id(tex))
        self._gpu_warm_queue.append(tex)

    def drain_deferred(self, max_items: int = 2) -> int:
        """
        Собирает готовые фоновые обводки и порциями заливает очередь в GPU-атлас.

        Дешёв при пустых очередях — можно звать каждый кадр из on_update.
        """
        processed = 0
        if self._paper_futures:
            for key, fut in list(self._paper_futures.items()):
                if not fut.done():
                    continue
                del self._paper_futures[key]
                try:
                    img = fut.result()
                except Exception as exc:
                    logger.warning("paper async '%s': %s", key, exc)
                    continue
                if img is None:
                    continue
                try:
                    tex = self._pil_to_texture(img)
                    self._remember(key, tex)
                    self.queue_gpu_warm(tex)
                except Exception as exc:
                    logger.warning("paper tex '%s': %s", key, exc)
        if self._outline_futures:
            for full_key, fut in list(self._outline_futures.items()):
                if not fut.done():
                    continue
                del self._outline_futures[full_key]
                try:
                    img = fut.result()
                except Exception as exc:
                    logger.warning("contour async '%s': %s", full_key, exc)
                    continue
                if img is None:
                    continue
                try:
                    out_tex = self._pil_to_texture(img)
                    self._textures[full_key] = out_tex
                    self.queue_gpu_warm(out_tex)
                except Exception as exc:
                    logger.warning("contour tex '%s': %s", full_key, exc)
        while self._gpu_warm_queue and processed < max_items:
            tex = self._gpu_warm_queue.popleft()
            self.gpu_warm_textures([tex])
            # Снимаем id из _gpu_warm_queued: иначе после сборки мусора id может
            # быть переиспользован новой текстурой и прогрев для неё «заглохнет».
            self._gpu_warm_queued.discard(id(tex))
            processed += 1
        return processed

    def get_contour_highlight_texture(
        self,
        tex: arcade.Texture,
        cache_key: str,
        color: tuple[int, int, int, int] = (232, 178, 84, 240),
        width: int = 4,
    ) -> arcade.Texture | None:
        """Генерирует и кэширует обводку строго по альфа-контуру предмета."""
        full_key = f"contour:{cache_key}:{width}:{color}"
        if full_key in self._textures:
            return self._textures[full_key]
        pil_img = getattr(tex, "image", None)
        if pil_img is None:
            return None
        try:
            outline_img = proc.build_contour_outline_image(pil_img, color=color, width=width)
            out_tex = self._pil_to_texture(outline_img)
            self._textures[full_key] = out_tex
            return out_tex
        except Exception as exc:
            logger.warning("contour highlight '%s': %s", cache_key, exc)
            return None

    def shutdown(self) -> None:
        self.source.shutdown()
