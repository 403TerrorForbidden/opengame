from __future__ import annotations

import array
import math
import tempfile
import wave
from pathlib import Path
from typing import Any

import numpy as np

from ..logging.config import get_logger
from .backend import get_backend

logger = get_logger(__name__)


class SoundSynthesizer:
    """Быстрый векторный (NumPy) синтезатор советского аналогового звука и фонов."""

    RATE = 22050

    def __init__(self):
        self._tmp_dir = Path(tempfile.gettempdir()) / "kolobok_detective_sfx_v3"
        self._tmp_dir.mkdir(parents=True, exist_ok=True)
        self.intro_music: Any = None
        self.shot_sfx: Any = None
        self.day_ambient: Any = None
        self.night_ambient: Any = None
        self.typewriter_sfx: Any = None
        self.drawer_sfx: Any = None
        self.stamp_sfx: Any = None
        self.paper_sfx: Any = None
        self.phone_sfx: Any = None
        self.cock_sfx: Any = None
        self.bell_sfx: Any = None
        self.cell_bell_sfx: Any = None
        self.knock_sfx: Any = None
        self.radio_sfx: Any = None
        self.ritual_drone: Any = None

    # Ленивая сборка: каждый звук синтезируется при первом запросе (без спайка в один кадр).
    _SOUND_SPECS: dict[str, tuple[str, str]] = {
        "intro_music": ("sad_intro.wav", "_gen_sad_intro"),
        "shot_sfx": ("revolver_shot.wav", "_gen_gunshot"),
        "day_ambient": ("day_ambient.wav", "_gen_day_ambient"),
        "night_ambient": ("night_ambient.wav", "_gen_night_ambient"),
        "typewriter_sfx": ("typewriter_click.wav", "_gen_typewriter"),
        "drawer_sfx": ("drawer_slide.wav", "_gen_drawer"),
        "stamp_sfx": ("ink_stamp.wav", "_gen_stamp"),
        "paper_sfx": ("paper_flip.wav", "_gen_paper"),
        "phone_sfx": ("rotary_phone.wav", "_gen_phone_dial"),
        "cock_sfx": ("revolver_cock.wav", "_gen_revolver_cock"),
        "bell_sfx": ("council_bell.wav", "_gen_bell"),
        "cell_bell_sfx": ("cell_bell.wav", "_gen_cell_bell"),
        "knock_sfx": ("window_knock.wav", "_gen_window_knock"),
        "radio_sfx": ("radio_static.wav", "_gen_radio_static"),
        "ritual_drone": ("ritual_drone.wav", "_gen_ritual_drone"),
    }

    def __getattr__(self, name: str) -> Any:
        spec = SoundSynthesizer._SOUND_SPECS.get(name)
        if spec is None:
            raise AttributeError(name)
        filename, gen_name = spec
        sound = self._load_or_generate(filename, getattr(self, gen_name))
        setattr(self, name, sound)
        return sound

    @classmethod
    def _fallback_tone(cls, filename: str) -> list[float]:
        dur = 0.25 if "ambient" not in filename and "intro" not in filename else 1.0
        n = int(dur * cls.RATE)
        freq = 220.0 if "ambient" in filename or "intro" in filename else 660.0
        return [
            0.25 * math.sin(2.0 * math.pi * freq * (i / cls.RATE)) * math.exp(-3.0 * (i / cls.RATE))
            for i in range(n)
        ]

    def _load_or_generate(self, filename: str, generator) -> Any:
        path = self._tmp_dir / filename
        try:
            if not path.exists():
                samples = generator() if np is not None else self._fallback_tone(filename)
                self._write_wav(path, samples)
            return get_backend().load_sound(str(path))
        except Exception as exc:
            logger.warning("Не удалось подготовить звук %s: %s", filename, exc)
            return None

    @classmethod
    def _write_wav(cls, out_path: Path, samples: Any) -> None:
        if np is not None:
            clipped = np.clip(samples, -1.0, 1.0)
            pcm_bytes = (clipped * 32767.0).astype("<i2").tobytes()
        else:
            pcm = array.array("h", (int(max(-1.0, min(1.0, float(s))) * 32767.0) for s in samples))
            pcm_bytes = pcm.tobytes()
        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(cls.RATE)
            wf.writeframes(pcm_bytes)

    @classmethod
    def _gen_sad_intro(cls) -> np.ndarray:
        dur = 16.0
        n = int(dur * cls.RATE)
        chords = [
            (110.0, 220.0, 261.63, 329.63),
            (87.31, 174.61, 220.0, 261.63),
            (73.42, 146.83, 174.61, 220.0),
            (82.41, 164.81, 207.65, 246.94),
        ]
        out = np.zeros(n, dtype=np.float64)
        chord_len = n // len(chords)
        overlap = int(1.2 * cls.RATE)
        for idx, freqs in enumerate(chords):
            s0 = idx * chord_len
            if s0 >= n:
                break
            s1 = min(n, s0 + chord_len + overlap)
            seg_n = s1 - s0
            u = np.linspace(0.0, seg_n / cls.RATE, seg_n, endpoint=False)
            seg_dur = seg_n / cls.RATE
            attack = np.sin(0.5 * np.pi * np.minimum(1.0, u / 0.9))
            release = np.sin(0.5 * np.pi * np.clip((seg_dur - u) / 1.2, 0.0, 1.0))
            env = attack * release
            seg = np.zeros(seg_n, dtype=np.float64)
            for j, f in enumerate(freqs):
                w = 0.32 if j == 0 else 0.18
                seg += w * np.sin(2.0 * np.pi * f * u) + (w * 0.25) * np.sin(
                    2.0 * np.pi * (f * 2.0) * u
                )
            out[s0:s1] += seg * env
        fade = cls.RATE
        out[:fade] *= np.linspace(0.0, 1.0, fade)
        out[-fade:] *= np.linspace(1.0, 0.0, fade)
        return out * 0.42

    @classmethod
    def _gen_day_ambient(cls) -> np.ndarray:
        # Тёплый гул дежурной части + тихий ход настенных ходиков раз в 1 сек
        dur = 12.0
        n = int(dur * cls.RATE)
        t = np.linspace(0.0, dur, n, endpoint=False)
        chords = [
            (130.81, 164.81, 196.0, 261.63),
            (110.0, 130.81, 164.81, 220.0),
            (87.31, 130.81, 174.61, 220.0),
            (98.0, 123.47, 146.83, 196.0),
        ]
        out = np.zeros(n, dtype=np.float64)
        chord_len = n // len(chords)
        overlap = int(0.6 * cls.RATE)
        for idx, freqs in enumerate(chords):
            s0 = idx * chord_len
            if s0 >= n:
                break
            s1 = min(n, s0 + chord_len + overlap)
            seg_n = s1 - s0
            seg_dur = seg_n / cls.RATE
            u = np.linspace(0.0, seg_dur, seg_n, endpoint=False)
            attack = np.sin(0.5 * np.pi * np.minimum(1.0, u / 0.45))
            release = np.sin(0.5 * np.pi * np.clip((seg_dur - u) / 0.6, 0.0, 1.0))
            env = attack * release
            seg_t = t[s0:s1]
            seg = sum(
                (0.14 if j < 2 else 0.08) * np.sin(2.0 * np.pi * f * seg_t)
                for j, f in enumerate(freqs)
            )
            out[s0:s1] += seg * env
        mod = 0.75 + 0.25 * np.cos(2.0 * np.pi * t / dur)
        out *= mod

        # Мягкое тиканье ходиков каждые 0.8 с
        rng = np.random.default_rng(1986)
        tick_step = int(0.8 * cls.RATE)
        tick_len = int(0.025 * cls.RATE)
        tt = np.linspace(0.0, 0.025, tick_len, endpoint=False)
        for k, pos in enumerate(range(int(0.2 * cls.RATE), n - tick_len, tick_step)):
            pitch = 1650.0 if (k % 2 == 0) else 1320.0
            tick = (
                np.sin(2.0 * np.pi * pitch * tt) + 0.35 * rng.uniform(-1, 1, tick_len)
            ) * np.exp(-tt * 140.0)
            out[pos : pos + tick_len] += tick * 0.14

        return out * 0.30

    @classmethod
    def _gen_night_ambient(cls) -> np.ndarray:
        # Осенний дождь по стеклу + низкий тревожный минор
        dur = 12.0
        n = int(dur * cls.RATE)
        t = np.linspace(0.0, dur, n, endpoint=False)
        chords = [
            (110.0, 164.81, 220.0, 261.63),
            (87.31, 130.81, 174.61, 220.0),
            (73.42, 110.0, 146.83, 174.61),
            (82.41, 123.47, 164.81, 207.65),
        ]
        out = np.zeros(n, dtype=np.float64)
        chord_len = n // len(chords)
        overlap = int(0.6 * cls.RATE)
        for idx, freqs in enumerate(chords):
            s0 = idx * chord_len
            if s0 >= n:
                break
            s1 = min(n, s0 + chord_len + overlap)
            seg_n = s1 - s0
            seg_dur = seg_n / cls.RATE
            u = np.linspace(0.0, seg_dur, seg_n, endpoint=False)
            attack = np.sin(0.5 * np.pi * np.minimum(1.0, u / 0.45))
            release = np.sin(0.5 * np.pi * np.clip((seg_dur - u) / 0.6, 0.0, 1.0))
            env = attack * release
            seg_t = t[s0:s1]
            seg = sum(
                (0.15 if j < 2 else 0.09) * np.sin(2.0 * np.pi * f * seg_t)
                for j, f in enumerate(freqs)
            )
            out[s0:s1] += seg * env
        mod = 0.75 + 0.25 * np.cos(2.0 * np.pi * t / dur)
        rng = np.random.default_rng(1934)
        raw_noise = rng.uniform(-1.0, 1.0, n)
        # Простой low-pass фильтр скользящим средним для шума дождя
        kernel = np.ones(14) / 14.0
        rain = np.convolve(raw_noise, kernel, mode="same")
        rain_env = np.sin(np.pi * t / dur)
        out = out * mod + rain * rain_env * 0.12
        return out * 0.32

    @classmethod
    def _gen_gunshot(cls) -> np.ndarray:
        dur = 0.8
        t = np.linspace(0.0, dur, int(dur * cls.RATE), endpoint=False)
        rng = np.random.default_rng(762)
        env = np.exp(-t * 9.5)
        boom = np.sin(2.0 * np.pi * 70.0 * np.exp(-t * 6.0) * t) * 0.65
        noise = rng.uniform(-1.0, 1.0, len(t)) * 0.80
        return (boom + noise) * env * 0.85

    @classmethod
    def _gen_typewriter(cls) -> np.ndarray:
        dur = 0.045
        t = np.linspace(0.0, dur, int(dur * cls.RATE), endpoint=False)
        rng = np.random.default_rng(42)
        env = np.exp(-t * 65.0)
        tone = np.sin(2.0 * np.pi * 1450.0 * t) * 0.4 + np.sin(2.0 * np.pi * 2700.0 * t) * 0.22
        noise = rng.uniform(-1.0, 1.0, len(t)) * 0.38
        return (tone + noise) * env * 0.38

    @classmethod
    def _gen_drawer(cls) -> np.ndarray:
        dur = 0.24
        t = np.linspace(0.0, dur, int(dur * cls.RATE), endpoint=False)
        rng = np.random.default_rng(101)
        scrape = np.convolve(rng.uniform(-1.0, 1.0, len(t)), np.ones(18) / 18.0, mode="same")
        thud = np.sin(2.0 * np.pi * 92.0 * np.maximum(0.0, t - 0.16)) * np.exp(
            -np.maximum(0.0, t - 0.16) * 28.0
        )
        thud *= t >= 0.16
        env = np.sin(np.pi * t / dur)
        return (scrape * env * 0.45 + thud * 0.65) * 0.65

    @classmethod
    def _gen_stamp(cls) -> np.ndarray:
        dur = 0.14
        t = np.linspace(0.0, dur, int(dur * cls.RATE), endpoint=False)
        rng = np.random.default_rng(88)
        thump = np.sin(2.0 * np.pi * 125.0 * np.exp(-t * 14.0) * t) * np.exp(-t * 26.0)
        snap = rng.uniform(-1.0, 1.0, len(t)) * np.exp(-t * 70.0) * 0.45
        return (thump * 0.78 + snap) * 0.72

    @classmethod
    def _gen_paper(cls) -> np.ndarray:
        dur = 0.16
        t = np.linspace(0.0, dur, int(dur * cls.RATE), endpoint=False)
        rng = np.random.default_rng(77)
        noise = rng.uniform(-1.0, 1.0, len(t))
        rustle = noise - np.convolve(noise, np.ones(8) / 8.0, mode="same")
        env = np.sin(np.pi * t / dur) ** 1.3
        return rustle * env * 0.42

    @classmethod
    def _gen_phone_dial(cls) -> np.ndarray:
        dur = 0.32
        n = int(dur * cls.RATE)
        t = np.linspace(0.0, dur, n, endpoint=False)
        out = np.zeros(n, dtype=np.float64)
        for pos_s in (0.04, 0.10, 0.16, 0.22):
            idx = int(pos_s * cls.RATE)
            cl = int(0.025 * cls.RATE)
            lt = np.linspace(0.0, 0.025, cl, endpoint=False)
            click = np.sin(2.0 * np.pi * 1180.0 * lt) * np.exp(-lt * 110.0)
            out[idx : idx + cl] += click * 0.45
        return out

    @classmethod
    def _gen_revolver_cock(cls) -> np.ndarray:
        dur = 0.14
        n = int(dur * cls.RATE)
        out = np.zeros(n, dtype=np.float64)
        for pos_s, freq in ((0.01, 2100.0), (0.07, 2850.0)):
            idx = int(pos_s * cls.RATE)
            cl = int(0.03 * cls.RATE)
            lt = np.linspace(0.0, 0.03, cl, endpoint=False)
            out[idx : idx + cl] += np.sin(2.0 * np.pi * freq * lt) * np.exp(-lt * 130.0) * 0.55
        return out

    @classmethod
    def _gen_bell(cls) -> np.ndarray:
        dur = 0.65
        t = np.linspace(0.0, dur, int(dur * cls.RATE), endpoint=False)
        env = np.exp(-t * 5.2)
        bell = (
            np.sin(2.0 * np.pi * 660.0 * t) * 0.45
            + np.sin(2.0 * np.pi * 1320.0 * t) * 0.25
            + np.sin(2.0 * np.pi * 1980.0 * t) * 0.12
        )
        return bell * env * 0.50

    @classmethod
    def _gen_cell_bell(cls) -> np.ndarray:
        # Синтетический дзынь дверного датчика: сухой высокий удар без лязга металла.
        dur = 0.6
        t = np.linspace(0.0, dur, int(dur * cls.RATE), endpoint=False)
        attack = np.minimum(1.0, t / 0.01)
        env = np.exp(-t * 7.5) * attack
        tone = np.sin(2.0 * np.pi * 880.0 * t) * 0.50 + np.sin(
            2.0 * np.pi * 1320.0 * t
        ) * 0.125
        return tone * env * 0.55

    @classmethod
    def _gen_window_knock(cls) -> np.ndarray:
        dur = 0.28
        n = int(dur * cls.RATE)
        out = np.zeros(n, dtype=np.float64)
        for pos_s, amp in ((0.02, 0.72), (0.14, 0.62)):
            idx = int(pos_s * cls.RATE)
            kl = int(0.055 * cls.RATE)
            lt = np.linspace(0.0, 0.055, kl, endpoint=False)
            thud = np.sin(2.0 * math.pi * 175.0 * np.exp(-lt * 10.0) * lt) * np.exp(-lt * 48.0)
            tap = np.sin(2.0 * math.pi * 620.0 * lt) * np.exp(-lt * 85.0) * 0.35
            out[idx : idx + kl] += (thud + tap) * amp
        return out * 0.65

    @classmethod
    def _gen_radio_static(cls) -> np.ndarray:
        dur = 0.22
        n = int(dur * cls.RATE)
        t = np.linspace(0.0, dur, n, endpoint=False)
        rng = np.random.default_rng(1542)
        noise = rng.uniform(-1.0, 1.0, n)
        hiss = noise - np.convolve(noise, np.ones(6) / 6.0, mode="same")
        tone = np.sin(2.0 * math.pi * 1040.0 * t) * 0.22
        env = np.sin(math.pi * t / dur)
        return (hiss * 0.55 + tone) * env * 0.45

    @classmethod
    def _gen_ritual_drone(cls) -> np.ndarray:
        dur = 4.0
        n = int(dur * cls.RATE)
        t = np.linspace(0.0, dur, n, endpoint=False)
        rng = np.random.default_rng(1934)
        low = (
            np.sin(2.0 * math.pi * 55.0 * t) * 0.45
            + np.sin(2.0 * math.pi * 82.41 * t) * 0.30
            + np.sin(2.0 * math.pi * 110.0 * t) * 0.16
        )
        wind = np.convolve(rng.uniform(-1.0, 1.0, n), np.ones(32) / 32.0, mode="same") * 0.22
        mod = 0.65 + 0.35 * np.sin(2.0 * math.pi * 0.25 * t)
        fade = int(0.35 * cls.RATE)
        out = (low + wind) * mod * 0.40
        out[:fade] *= np.linspace(0.2, 1.0, fade)
        out[-fade:] *= np.linspace(1.0, 0.2, fade)
        return out