from pathlib import Path

import arcade

from ..logging.config import get_logger

logger = get_logger(__name__)

# Все имена звуков, которые знает менеджер (файл из assets/audio или синтез).
WARM_SOUND_NAMES: tuple[str, ...] = (
    "intro_sad",
    "gunshot",
    "revolver_shot",
    "day_ambient",
    "night_ambient",
    "typewriter",
    "drawer",
    "stamp",
    "paper",
    "phone_dial",
    "cock",
    "bell",
    "window_knock",
    "radio_static",
    "ritual_drone",
)


class AudioManager:
    """Одноразовые SFX + фоновые лупы. Fallback — процедурный синтез SoundSynthesizer."""

    def __init__(self, asset_dir: Path):
        self.audio_dir = asset_dir / "audio"
        self._cache: dict[str, arcade.Sound | None] = {}
        self._active_player = None
        self._active_music_player = None
        self._active_music_name: str | None = None
        self._synth = None
        self._primed = False

    def _get_synth(self):
        if self._synth is None:
            try:
                from .synth import SoundSynthesizer

                self._synth = SoundSynthesizer()
            except Exception as exc:
                logger.warning("Синтезатор недоступен: %s", exc)
                self._synth = False
        return self._synth if self._synth else None

    def _get_sound(self, name: str) -> arcade.Sound | None:
        if name in self._cache:
            return self._cache[name]

        if self.audio_dir.exists():
            for ext in (".mp3", ".ogg", ".wav"):
                cand = self.audio_dir / f"{name}{ext}"
                if cand.exists():
                    try:
                        snd = arcade.load_sound(str(cand), streaming=False)
                        self._cache[name] = snd
                        return snd
                    except Exception as exc:
                        logger.warning("Не удалось загрузить %s: %s", cand, exc)
                        break

        synth = self._get_synth()
        if synth:
            mapping = {
                "intro_sad": synth.intro_music,
                "gunshot": synth.shot_sfx,
                "revolver_shot": synth.shot_sfx,
                "day_ambient": synth.day_ambient,
                "night_ambient": synth.night_ambient,
                "typewriter": synth.typewriter_sfx,
                "drawer": synth.drawer_sfx,
                "stamp": synth.stamp_sfx,
                "paper": synth.paper_sfx,
                "phone_dial": synth.phone_sfx,
                "cock": synth.cock_sfx,
                "bell": synth.bell_sfx,
                "window_knock": synth.knock_sfx,
                "radio_static": synth.radio_sfx,
                "ritual_drone": synth.ritual_drone,
            }
            snd = mapping.get(name)
            if snd:
                self._cache[name] = snd
                return snd

        self._cache[name] = None
        return None

    def pending_warm_sounds(self) -> list[str]:
        """Имена звуков, ещё не попавшие в кэш (для пошагового прогрева)."""
        return [name for name in WARM_SOUND_NAMES if name not in self._cache]

    def warm_all(self, only: str | None = None) -> int:
        """Прогревает один звук (only) или все сразу; возвращает число готовых.

        Первый вызов единомоментно создаёт SoundSynthesizer и синтезирует все
        WAV-треки (тяжёлая операция) — поэтому его нужно делать на экране
        загрузки, а не при первом звуке в геймплее.
        """
        names = (only,) if only else WARM_SOUND_NAMES
        warmed = 0
        for name in names:
            if self._get_sound(name) is not None:
                warmed += 1
        return warmed

    def prime_audio_driver(self) -> None:
        """Инициализирует аудио-движок pyglet до геймплея (на экране загрузки).

        Первый play_sound создаёт воркеров и буферы аудио-драйвера — без прогрева
        это происходит под музыкой заставки и слышно как заикание в первые секунды.
        """
        if getattr(self, "_primed", False):
            return
        for name in WARM_SOUND_NAMES:
            snd = self._get_sound(name)
            if snd is None:
                continue
            try:
                player = arcade.play_sound(snd, volume=0.0, loop=False)
                if player is not None:
                    arcade.stop_sound(player)
            except Exception as exc:
                logger.warning("prime_audio_driver: %s", exc)
            self._primed = True
            return
        self._primed = True

    def play_once(self, name: str, volume: float = 0.55) -> None:
        snd = self._get_sound(name)
        if not snd:
            return
        self._stop_active_player()
        try:
            self._active_player = arcade.play_sound(snd, volume=volume, loop=False)
        except Exception as exc:
            logger.warning("play_once(%s): %s", name, exc)

    def play_sfx(self, sfx_name: str, volume: float = 0.6) -> None:
        snd = self._get_sound(sfx_name)
        if snd:
            try:
                arcade.play_sound(snd, volume=volume, loop=False)
            except Exception as exc:
                logger.warning("play_sfx(%s): %s", sfx_name, exc)

    def play_music(self, track_name: str, volume: float = 0.45) -> None:
        if self._active_music_name == track_name and self._active_music_player is not None:
            return
        self.stop_music()
        snd = self._get_sound(track_name)
        if not snd:
            return
        is_loop = track_name in ("day_ambient", "night_ambient")
        try:
            self._active_music_player = arcade.play_sound(snd, volume=volume, loop=is_loop)
            self._active_music_name = track_name
        except Exception as exc:
            logger.warning("play_music(%s): %s", track_name, exc)
            self._active_music_player = None
            self._active_music_name = None

    def stop_current(self) -> None:
        self._stop_active_player()
        self.stop_music()

    def stop_music(self) -> None:
        if self._active_music_player is not None:
            try:
                arcade.stop_sound(self._active_music_player)
            except Exception:
                pass
            self._active_music_player = None
        self._active_music_name = None

    def _stop_active_player(self) -> None:
        if self._active_player is not None:
            try:
                arcade.stop_sound(self._active_player)
            except Exception:
                pass
            self._active_player = None

    def poll(self) -> None:
        pass

    def shutdown(self) -> None:
        self.stop_current()
        self._cache.clear()
        self._synth = None