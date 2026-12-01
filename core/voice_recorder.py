"""
Запись голоса дежурного для вызова следующего посетителя.

Зависимость sounddevice опциональна: без неё запись недоступна, а игра
продолжает работать с синтетическим сигналом дверного датчика.
"""

from __future__ import annotations

import wave
from pathlib import Path

try:
    import numpy as np
except ImportError:  # минимальное окружение без numpy
    np = None  # type: ignore[assignment]

_SD_IMPORT_ERROR: str | None = None
try:
    import sounddevice
except (ImportError, OSError) as _sd_exc:
    sounddevice = None  # type: ignore[assignment]
    _SD_IMPORT_ERROR = str(_sd_exc)

from .logging.config import get_logger

logger = get_logger(__name__)

SD_AVAILABLE = sounddevice is not None and np is not None


def availability_error() -> str | None:
    """Причина недоступности микрофона (для показа игроку) или None."""
    if np is None:
        return "не установлен пакет numpy (pip install numpy)"
    if sounddevice is None:
        return _SD_IMPORT_ERROR or "не установлен пакет sounddevice (pip install sounddevice)"
    return None

RATE = 22050
MAX_RECORD_SEC = 6.0
SILENCE_STOP_SEC = 0.8
MIN_SPEECH_SEC = 0.25
MAX_VOICE_SEC = 2.5
THRESHOLD_RATIO = 0.05
PAD_MS = 120

_MIC_ERROR: str | None = None


def mic_error() -> str | None:
    """Последняя ошибка микрофона (для показа игроку)."""
    return _MIC_ERROR


def voice_file_path() -> Path:
    """Путь к записи игрока: <проект>/saves/voice_next.wav."""
    from core.config_access import get_project_root

    saves_dir = get_project_root() / "saves"
    saves_dir.mkdir(parents=True, exist_ok=True)
    return saves_dir / "voice_next.wav"


def has_user_voice() -> bool:
    try:
        return voice_file_path().exists()
    except OSError:
        return False


def delete_user_voice() -> None:
    try:
        voice_file_path().unlink(missing_ok=True)
    except OSError as exc:
        logger.warning("Не удалось удалить запись голоса: %s", exc)


def record_until_silence(
    max_seconds: float = MAX_RECORD_SEC,
    silence_seconds: float = SILENCE_STOP_SEC,
    sample_rate: int = RATE,
    threshold_ratio: float = THRESHOLD_RATIO,
    on_level=None,
):
    """Пишет с микрофона до паузы или до max_seconds; возвращает float64 mono."""
    global _MIC_ERROR
    if sounddevice is None or np is None:
        _MIC_ERROR = "Микрофон недоступен: не установлен пакет sounddevice."
        return None
    import time as _time

    chunk = max(1, int(0.05 * sample_rate))
    chunks: list = []
    started = _time.perf_counter()
    last_voice_t = started
    speech_seen = False
    try:
        with sounddevice.InputStream(
            samplerate=sample_rate, channels=1, dtype="float32"
        ) as stream:
            while True:
                data, _overflowed = stream.read(chunk)
                mono = np.asarray(data, dtype=np.float64).reshape(-1)
                chunks.append(mono)
                now = _time.perf_counter()
                peak = float(np.max(np.abs(mono))) if mono.size else 0.0
                if on_level is not None:
                    try:
                        on_level(peak)
                    except Exception:
                        pass
                if peak >= threshold_ratio:
                    speech_seen = True
                    last_voice_t = now
                if now - started >= max_seconds:
                    break
                if speech_seen and now - last_voice_t >= silence_seconds:
                    break
    except Exception as exc:
        _MIC_ERROR = str(exc)
        logger.warning("Запись с микрофона не удалась: %s", exc)
        return None
    if not chunks:
        return np.zeros(0, dtype=np.float64)
    return np.concatenate(chunks)


def trim_silence(
    samples,
    threshold_ratio: float = THRESHOLD_RATIO,
    pad_ms: int = PAD_MS,
    min_speech_sec: float = MIN_SPEECH_SEC,
    sample_rate: int = RATE,
):
    """Обрезает тишину с краёв; None, если речь короче min_speech_sec."""
    if np is None or samples is None or getattr(samples, "size", 0) == 0:
        return None
    mono = np.asarray(samples, dtype=np.float64).reshape(-1)
    peak = float(np.max(np.abs(mono)))
    if peak <= 0.0:
        return None
    threshold = peak * threshold_ratio
    idx = np.flatnonzero(np.abs(mono) >= threshold)
    if idx.size == 0:
        return None
    if (int(idx[-1]) - int(idx[0]) + 1) < int(min_speech_sec * sample_rate):
        return None
    pad = int(pad_ms / 1000.0 * sample_rate)
    start = max(0, int(idx[0]) - pad)
    end = min(mono.size, int(idx[-1]) + 1 + pad)
    return mono[start:end]


def record_manual(stop_event, max_seconds: float = MAX_RECORD_SEC, sample_rate: int = RATE, on_level=None):
    """Ручная запись: пишет, пока stop_event не установлен (или до max_seconds)."""
    global _MIC_ERROR
    if sounddevice is None or np is None:
        _MIC_ERROR = "Микрофон недоступен: не установлен пакет sounddevice."
        return None
    import time as _time

    chunk = max(1, int(0.05 * sample_rate))
    chunks: list = []
    started = _time.perf_counter()
    try:
        with sounddevice.InputStream(
            samplerate=sample_rate, channels=1, dtype="float32"
        ) as stream:
            while True:
                data, _overflowed = stream.read(chunk)
                mono = np.asarray(data, dtype=np.float64).reshape(-1)
                chunks.append(mono)
                if on_level is not None:
                    try:
                        on_level(float(np.max(np.abs(mono))) if mono.size else 0.0)
                    except Exception:
                        pass
                if stop_event is not None and stop_event.is_set():
                    break
                if _time.perf_counter() - started >= max_seconds:
                    break
    except Exception as exc:
        _MIC_ERROR = str(exc)
        logger.warning("Ручная запись не удалась: %s", exc)
        return None
    if not chunks:
        return np.zeros(0, dtype=np.float64)
    return np.concatenate(chunks)


def finalize_voice(raw):
    """Обрезка тишины + лимит длительности. Возвращает (samples | None, текст ошибки | None)."""
    if raw is None:
        return None, _MIC_ERROR or "Не удалось открыть микрофон."
    trimmed = trim_silence(raw)
    if trimmed is None:
        return None, "Речь не разобрана — скажите громче и ближе к микрофону."
    max_n = int(MAX_VOICE_SEC * RATE)
    if trimmed.size > max_n:
        trimmed = trimmed[:max_n]
    return trimmed, None


def record_voice():
    """Автозапись (до паузы) + обрезка. Возвращает (samples | None, текст ошибки | None)."""
    if sounddevice is None or np is None:
        return None, "Микрофон недоступен: не установлен пакет sounddevice."
    raw = record_until_silence()
    return finalize_voice(raw)


def samples_duration(samples) -> float:
    if samples is None or np is None:
        return 0.0
    return round(float(np.asarray(samples).size) / float(RATE), 2)


def save_voice(samples, path: Path | None = None) -> Path:
    """Сохраняет запись как WAV 22 кГц mono 16-bit с нормализацией пика до 0.95."""
    if np is None:
        raise RuntimeError("numpy недоступен — сохранение WAV невозможно.")
    out = path or voice_file_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    mono = np.asarray(samples, dtype=np.float64).reshape(-1)
    peak = float(np.max(np.abs(mono))) if mono.size else 0.0
    if peak > 0.0:
        mono = mono * (0.95 / peak)
    clipped = np.clip(mono, -1.0, 1.0)
    pcm = (clipped * 32767.0).astype("<i2").tobytes()
    with wave.open(str(out), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(RATE)
        wf.writeframes(pcm)
    return out


def voice_length_seconds(path: Path | None = None) -> float:
    target = path or voice_file_path()
    with wave.open(str(target), "rb") as wf:
        frames = wf.getnframes()
        rate = wf.getframerate() or RATE
    return round(frames / float(rate), 2) if rate else 0.0


def user_voice_state() -> tuple[Path | None, float]:
    """(путь к записи игрока, mtime) — чтобы AudioManager не перечитывал файл зря."""
    try:
        p = voice_file_path()
        if p.exists():
            return p, p.stat().st_mtime
    except OSError as exc:
        logger.debug("user_voice_state: %s", exc)
    return None, -1.0