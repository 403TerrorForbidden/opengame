import io
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

from PIL import Image

from core.logging_config import get_logger

logger = get_logger(__name__)


class AsyncAssetLoader:
    """Фоновый источник ассетов: читает PNG-байты в пуле потоков и декодирует их в PIL.

    Слой данных: никаких графических движков. Превращением изображений в текстуры
    занимается ui.texture_loader.TextureLoader, который использует этот класс как источник.
    """

    def __init__(self, asset_dir: Path, max_workers: int = 4):
        self.asset_dir = asset_dir
        self._executor = ThreadPoolExecutor(max_workers=max_workers)
        self._futures: dict[str, Future] = {}
        self._raw_buffers: dict[str, bytes] = {}
        self._images: dict[str, Image.Image] = {}
        self._missing: set[str] = set()

    def queue_all_assets(self) -> int:
        # "endings" нужен в прогреве: EndingView запрашивает фото финала через
        # get_texture(), и без очереди оно декодируется синхронно прямо в кадре.
        count = 0
        for sub in ("game_ready", "game_ready_recolored", "desk_ready", "props_ready", "endings"):
            folder = self.asset_dir / sub
            if not folder.exists():
                continue
            seen: set[Path] = set()
            for pattern in ("*.png", "*.jpg", "*.jpeg"):
                for png in folder.rglob(pattern):
                    if png in seen:
                        continue
                    seen.add(png)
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

    def asset_keys(self) -> tuple[str, ...]:
        return tuple(self._futures)

    def is_missing(self, key: str) -> bool:
        return key in self._missing

    def mark_missing(self, key: str) -> None:
        self._missing.add(key)

    def resolve_path(self, key: str) -> Path:
        return self.asset_dir / key

    def raw_buffer(self, key: str) -> bytes | None:
        return self._raw_buffers.get(key)

    def items_ready(self) -> dict[str, bytes]:
        return {key: raw for key, raw in self._raw_buffers.items() if raw}

    def get_raw(self, key: str) -> bytes | None:
        """Байты ассета из фоновой очереди или с диска; отсутствие файла помечает missing."""
        if key in self._missing:
            return None
        raw = self._raw_buffers.get(key)
        if raw is None:
            full_path = self.asset_dir / key
            if not full_path.exists():
                self._missing.add(key)
                return None
            raw = self._read_png_bytes(full_path)
            self._raw_buffers[key] = raw
        return raw or None

    def load_image(self, key: str) -> Image.Image | None:
        """Декодирует байты ассета в PIL-изображение с кэшем и пометкой missing."""
        if key in self._missing:
            return None
        cached = self._images.get(key)
        if cached is not None:
            return cached
        raw = self.get_raw(key)
        if not raw:
            return None
        try:
            with Image.open(io.BytesIO(raw)) as img:
                pil_img = img.convert("RGBA")
            self._images[key] = pil_img
            return pil_img
        except Exception as exc:
            logger.warning("decode '%s': %s", key, exc)
            self._missing.add(key)
            return None

    def read_image(self, path: Path) -> Image.Image | None:
        try:
            with Image.open(path) as img:
                return img.convert("RGBA")
        except Exception as exc:
            logger.warning("read image '%s': %s", path, exc)
            return None

    def list_png_keys(self, subfolder: str = "props_ready") -> list[str]:
        """Относительные ключи PNG в подпапке asset_dir (отсортированы)."""
        folder = self.asset_dir / subfolder
        if not folder.exists():
            return []
        return sorted(p.relative_to(self.asset_dir).as_posix() for p in folder.glob("*.png"))

    def submit(self, fn, *args) -> Future:
        return self._executor.submit(fn, *args)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False)
