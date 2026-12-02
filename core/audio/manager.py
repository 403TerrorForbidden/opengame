import time
from pathlib import Path
from typing import Any


from ..logging.config import get_logger
from .backend import get_backend

try:
    from ..voice_recorder import user_voice_state
except Exception:  # pragma: no cover - голосовой слой не должен ронять игру
    user_voice_state = None  # type: ignore[assignment]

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
    "cell_bell",
)

# Одновременных one-shot плееров держим не больше этого числа, остальные гасим.
_MAX_ACTIVE_PLAYERS = 10
# Чистка отработавших плееров раз в полсекунды (самостоятельно, без участия view).
_PRUNE_INTERVAL = 0.5


class AudioManager:
    """Одноразовые SFX + фоновые лупы. Fallback — процедурный синтез SoundSynthesizer."""

    def __init__(self, asset_dir: Path):
        self.audio_dir = asset_dir / "audio"
        self._backend = get_backend()
        self._cache: dict[str, Any] = {}
        self._active_player: Any = None
        self._active_music_player: Any = None
        self._active_music_name: str | None = None
        self._synth: Any = None
        self._primed = False
        self._user_cue: Any = None
        self._user_cue_mtime: float = -1.0
        self._players: list[Any] = []
        self._prune_scheduled = False
        self._last_play_ts: dict[str, float] = {}

    # ---- учёт pyglet-плееров: сильные ссылки + своевременная чистка ----------

    def _track(self, player: Any) -> None:
        if player is None:
            return
        self._players.append(player)
        while len(self._players) > _MAX_ACTIVE_PLAYERS:
            old = self._players.pop(0)
            try:
                if old.playing:
                    self._backend.stop(old)
            except Exception:
                pass
        self._ensure_prune_scheduled()

    def _prune(self) -> None:
        alive: list[Any] = []
        for p in self._players:
            try:
                if p.playing:
                    alive.append(p)
            except Exception:
                pass
        self._players = alive
        if self._active_player is not None:
            try:
                if not self._active_player.playing:
                    self._active_player = None
            except Exception:
                self._active_player = None

    def _prune_tick(self, _dt: float) -> None:
        self._prune()

    def _ensure_prune_scheduled(self) -> None:
        if self._prune_scheduled:
            return
        self._prune_scheduled = True
        try:
            self._backend.schedule(_PRUNE_INTERVAL, self._prune_tick)
        except Exception as exc:
            self._prune_scheduled = False
            logger.warning("Не удалось запланировать чистку плееров: %s", exc)

    def _get_synth(self) -> Any:
        if self._synth is None:
            try:
                from .synth import SoundSynthesizer

                self._synth = SoundSynthesizer()
            except Exception as exc:
                logger.warning("Синтезатор недоступен: %s", exc)
                self._synth = False
        return self._synth if self._synth else None

    def _get_sound(self, name: str) -> Any | None:
        if name in self._cache:
            return self._cache[name]

        if self.audio_dir.exists():
            for ext in (".mp3", ".ogg", ".wav"):
                cand = self.audio_dir / f"{name}{ext}"
                if cand.exists():
                    try:
                        snd = self._backend.load_sound(str(cand))
                        self._cache[name] = snd
                        return snd
                    except Exception as exc:
                        logger.warning("Не удалось загрузить %s: %s", cand, exc)

        synth = self._get_synth()
        if synth:
            makers = {
                "intro_sad": lambda: synth.intro_music,
                "gunshot": lambda: synth.shot_sfx,
                "revolver_shot": lambda: synth.shot_sfx,
                "day_ambient": lambda: synth.day_ambient,
                "night_ambient": lambda: synth.night_ambient,
                "typewriter": lambda: synth.typewriter_sfx,
                "drawer": lambda: synth.drawer_sfx,
                "stamp": lambda: synth.stamp_sfx,
                "paper": lambda: synth.paper_sfx,
                "phone_dial": lambda: synth.phone_sfx,
                "cock": lambda: synth.cock_sfx,
                "bell": lambda: synth.bell_sfx,
                "window_knock": lambda: synth.knock_sfx,
                "radio_static": lambda: synth.radio_sfx,
                "ritual_drone": lambda: synth.ritual_drone,
                "cell_bell": lambda: synth.cell_bell_sfx,
            }
            maker = makers.get(name)
            snd = maker() if maker else None
            if snd:
                self._cache[name] = snd
                return snd

        self._cache[name] = None
        return None

    def pending_warm_sounds(self) -> list[str]:
        """Имена звуков, ещё не попавшие в кэш (для пошагового прогрева)."""
        return [name for name in WARM_SOUND_NAMES if name not in self._cache]

    def warm_all(self, only: str | None = None) -> int:
        """Прогревает один звук (only) или все сразу; возвращает число готовых."""
        names = (only,) if only else WARM_SOUND_NAMES
        warmed = 0
        for name in names:
            if self._get_sound(name) is not None:
                warmed += 1
        return warmed

    def prime_audio_driver(self) -> None:
        """Инициализирует аудио-движок pyglet до геймплея (на экране загрузки)."""
        if getattr(self, "_primed", False):
            return
        for name in WARM_SOUND_NAMES:
            snd = self._get_sound(name)
            if snd is None:
                continue
            try:
                player = self._backend.play(snd, volume=0.0, loop=False)
                if player is not None:
                    self._backend.stop(player)
                    self._track(player)
            except Exception as exc:
                logger.warning("prime_audio_driver(%s): %s", name, exc)
        self._prune()
        self._primed = True

    def _pass_dedup(self, name: str, min_interval: float = 0.05) -> bool:
        """Глушит спам одинаковых звуков в одном кадре (защита от треска плееров)."""
        now = time.monotonic()
        last = self._last_play_ts.get(name)
        self._last_play_ts[name] = now
        return last is None or (now - last) >= min_interval

    def play_once(self, name: str, volume: float = 0.55) -> None:
        if not self._pass_dedup(name):
            return
        snd = self._get_sound(name)
        if not snd:
            return
        self._stop_active_player()
        try:
            self._active_player = self._backend.play(snd, volume=volume, loop=False)
            self._track(self._active_player)
        except Exception as exc:
            logger.warning("play_once(%s): %s", name, exc)

    def play_next_visitor_cue(self) -> float:
        """Сигнал вызова следующего: голос игрока, иначе синт-дзынь. Возвращает длительность."""
        path, mtime = None, -1.0
        if user_voice_state is not None:
            try:
                path, mtime = user_voice_state()
            except Exception as exc:
                logger.warning("user_voice_state: %s", exc)
                path, mtime = None, -1.0
        if path is not None:
            if self._user_cue is None or self._user_cue_mtime != mtime:
                try:
                    self._user_cue = self._backend.load_sound(str(path))
                    self._user_cue_mtime = mtime
                except Exception as exc:
                    logger.warning("Не удалось загрузить голос игрока: %s", exc)
                    self._user_cue = None
                    self._user_cue_mtime = -1.0
            if self._user_cue is not None:
                try:
                    p = self._backend.play(self._user_cue, volume=1.0, loop=False)
                    self._track(p)
                except Exception as exc:
                    logger.warning("play_next_visitor_cue: %s", exc)
                try:
                    return max(0.1, float(self._user_cue.get_length()))
                except Exception:
                    return 1.0
        snd = self._get_sound("cell_bell")
        if snd is None:
            return 0.0
        self.play_sfx("cell_bell", volume=0.7)
        try:
            return max(0.1, float(snd.get_length()))
        except Exception:
            return 0.6

    def play_sfx(self, sfx_name: str, volume: float = 0.6) -> None:
        if not self._pass_dedup(sfx_name):
            return
        snd = self._get_sound(sfx_name)
        if snd:
            try:
                p = self._backend.play(snd, volume=volume, loop=False)
                self._track(p)
            except Exception as exc:
                logger.warning("play_sfx(%s): %s", sfx_name, exc)

    def play_music(self, track_name: str, volume: float = 0.45) -> None:
        if self._active_music_name == track_name and self._active_music_player is not None:
            try:
                if self._active_music_player.playing:
                    return
            except Exception:
                pass
        self.stop_music()
        snd = self._get_sound(track_name)
        if not snd:
            return
        is_loop = track_name in ("day_ambient", "night_ambient")
        try:
            self._active_music_player = self._backend.play(snd, volume=volume, loop=is_loop)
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
                self._backend.stop(self._active_music_player)
            except Exception:
                pass
            self._active_music_player = None
        self._active_music_name = None

    def _stop_active_player(self) -> None:
        if self._active_player is not None:
            try:
                self._backend.stop(self._active_player)
            except Exception:
                pass
            self._active_player = None

    def poll(self) -> None:
        """Чистит отработавшие плееры; можно дергать из view, но не обязательно."""
        self._prune()

    def shutdown(self) -> None:
        self.stop_current()
        self._players.clear()
        if self._prune_scheduled:
            self._prune_scheduled = False
            try:
                self._backend.unschedule(self._prune_tick)
            except Exception:
                pass
        self._cache.clear()