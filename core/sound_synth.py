import math
import random
import struct
import tempfile
import wave
from pathlib import Path
import arcade


class SoundSynthesizer:
    """Генерирует атмосферные WAV на лету: заставка, фон дня/ночи, выстрел, печатная машинка."""

    def __init__(self):
        self._tmp_dir = Path(tempfile.gettempdir()) / "kolobok_detective_sfx"
        self._tmp_dir.mkdir(parents=True, exist_ok=True)
        self.intro_music: arcade.Sound | None = None
        self.shot_sfx: arcade.Sound | None = None
        self.day_ambient: arcade.Sound | None = None
        self.night_ambient: arcade.Sound | None = None
        self.typewriter_sfx: arcade.Sound | None = None
        self._build_sounds()

    # ------------------------------------------------------------------ public
    def _build_sounds(self) -> None:
        self.intro_music = self._load_or_generate(
            "sad_intro.wav",
            lambda p: self._generate_sad_piano_drone(p, duration_sec=16.0),
        )
        self.shot_sfx = self._load_or_generate(
            "revolver_shot.wav",
            lambda p: self._generate_gunshot(p, duration_sec=0.8),
        )
        self.day_ambient = self._load_or_generate(
            "day_ambient.wav",
            lambda p: self._generate_ambient(p, scale_minor=False, duration_sec=12.0),
        )
        self.night_ambient = self._load_or_generate(
            "night_ambient.wav",
            lambda p: self._generate_ambient(p, scale_minor=True, duration_sec=14.0),
        )
        self.typewriter_sfx = self._load_or_generate(
            "typewriter_click.wav",
            lambda p: self._generate_typewriter_click(p),
        )

    def _load_or_generate(self, filename: str, generator) -> arcade.Sound | None:
        path = self._tmp_dir / filename
        try:
            if not path.exists():
                generator(path)
            return arcade.load_sound(str(path))
        except Exception as exc:
            print(f"[SoundSynthesizer] {filename}: {exc}")
            return None

    # -------------------------------------------------------------- generators
    @staticmethod
    def _generate_sad_piano_drone(out_path: Path, duration_sec: float = 16.0, rate: int = 22050) -> None:
        chords = [
            (110.0, 220.0, 261.63, 329.63),  # Am
            (87.31, 174.61, 220.0, 261.63),  # F
            (73.42, 146.83, 174.61, 220.0),  # Dm
            (82.41, 164.81, 207.65, 246.94), # E
        ]
        total_samples = int(duration_sec * rate)
        chord_len = total_samples // len(chords)

        frames = bytearray()
        for i in range(total_samples):
            c_idx = min(len(chords) - 1, i // chord_len)
            local_t = (i % chord_len) / rate

            env = min(1.0, local_t / 0.8) * math.exp(-local_t * 0.45)
            if i > total_samples - rate:
                env *= max(0.0, (total_samples - i) / rate)

            val = 0.0
            for idx_f, freq in enumerate(chords[c_idx]):
                w = 0.35 if idx_f == 0 else 0.22
                val += w * math.sin(2.0 * math.pi * freq * (i / rate))
                val += (w * 0.3) * math.sin(2.0 * math.pi * (freq * 2.0) * (i / rate))

            sample = int(max(-32767, min(32767, val * env * 13000)))
            frames.extend(struct.pack("<h", sample))

        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(bytes(frames))

    @staticmethod
    def _generate_gunshot(out_path: Path, duration_sec: float = 0.8, rate: int = 22050) -> None:
        total_samples = int(duration_sec * rate)
        frames = bytearray()
        for i in range(total_samples):
            t = i / rate
            env = math.exp(-t * 9.5)
            boom = math.sin(2.0 * math.pi * 68.0 * math.exp(-t * 6.0) * t) * 0.65
            noise = random.uniform(-1.0, 1.0) * 0.75
            sample = int(max(-32767, min(32767, (boom + noise) * env * 28000)))
            frames.extend(struct.pack("<h", sample))

        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(bytes(frames))

    @staticmethod
    def _generate_ambient(out_path: Path, scale_minor: bool, duration_sec: float = 12.0, rate: int = 22050) -> None:
        """Медленный дрон по аккордовой прогрессии. Стык сглажен fade-in/fade-out,
        чтобы луп не «щёлкал», но и не проваливался в полную тишину."""
        if scale_minor:
            chords = [
                (110.0, 164.81, 220.0, 261.63),   # Am
                (87.31, 130.81, 174.61, 220.0),   # F
                (73.42, 110.0, 146.83, 174.61),   # Dm
                (82.41, 123.47, 164.81, 207.65),  # E
            ]
        else:
            chords = [
                (130.81, 164.81, 196.0, 261.63),  # C
                (110.0, 130.81, 164.81, 220.0),   # Am
                (87.31, 130.81, 174.61, 220.0),   # F
                (98.0, 123.47, 146.83, 196.0),    # G
            ]

        total = int(duration_sec * rate)
        chord_len = total // len(chords)

        fade_in = int(0.35 * rate)
        fade_out = int(0.7 * rate)
        edge_level = 0.30  # не 0.0, чтобы в стыке не было «ямы тишины»

        frames = bytearray()
        for i in range(total):
            c_idx = min(len(chords) - 1, i // chord_len)
            t = i / rate

            # Медленная амплитудная модуляция (дыхание)
            mod = 0.5 + 0.5 * math.sin(2.0 * math.pi * 0.07 * t)

            val = 0.0
            for idx_f, freq in enumerate(chords[c_idx]):
                w = 0.18 if idx_f < 2 else 0.10
                val += w * math.sin(2.0 * math.pi * freq * t)
                val += (w * 0.15) * math.sin(2.0 * math.pi * (freq * 2.0) * t)

            # Ночью — едва уловимый ветер/шорох в фоне
            if scale_minor:
                val += 0.018 * (random.uniform(-1.0, 1.0))

            # Плавный вход/выход в стыке лупа
            edge = 1.0
            if i < fade_in:
                a = i / fade_in
                edge = edge_level + (1.0 - edge_level) * a
            elif i > total - fade_out:
                a = (total - i) / fade_out
                edge = edge_level + (1.0 - edge_level) * a

            sample_val = val * (0.55 + 0.35 * mod) * edge
            s = int(max(-32767, min(32767, sample_val * 9000)))
            frames.extend(struct.pack("<h", s))

        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(bytes(frames))

    @staticmethod
    def _generate_typewriter_click(out_path: Path, rate: int = 22050) -> None:
        """Короткий металлический «клац» пишущей машинки (~45 мс)."""
        duration = 0.045
        total = int(duration * rate)
        frames = bytearray()
        for i in range(total):
            t = i / rate
            env = math.exp(-t * 60.0)
            # Металлический призвук: два тона + шум
            tone = math.sin(2.0 * math.pi * 1400.0 * t) * 0.4
            tone += math.sin(2.0 * math.pi * 2600.0 * t) * 0.25
            noise = random.uniform(-1.0, 1.0) * 0.4
            v = (tone + noise) * env
            s = int(max(-32767, min(32767, v * 12000)))
            frames.extend(struct.pack("<h", s))

        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(rate)
            wf.writeframes(bytes(frames))