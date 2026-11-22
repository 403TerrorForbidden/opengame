from pathlib import Path
import arcade


class AudioManager:
    """Одноразовые SFX + фоновые лупы. Fallback — процедурный синтез SoundSynthesizer."""

    def __init__(self, asset_dir: Path):
        self.audio_dir = asset_dir / "audio"
        self._cache: dict[str, arcade.Sound | None] = {}
        self._active_player = None            # одноразовые звуки
        self._active_music_player = None      # фоновые лупы
        self._active_music_name: str | None = None
        self._synth = None                    # ленивая инициализация

    # ------------------------------------------------------------- lifecycle
    def _get_synth(self):
        if self._synth is None:
            try:
                from core.sound_synth import SoundSynthesizer
                self._synth = SoundSynthesizer()
            except Exception as exc:
                print(f"[AudioManager] Синтезатор недоступен: {exc}")
                self._synth = False
        return self._synth if self._synth else None

    def _get_sound(self, name: str) -> arcade.Sound | None:
        if name in self._cache:
            return self._cache[name]

        # 1) файл из assets/audio/
        if self.audio_dir.exists():
            for ext in (".mp3", ".ogg", ".wav"):
                cand = self.audio_dir / f"{name}{ext}"
                if cand.exists():
                    try:
                        snd = arcade.load_sound(str(cand), streaming=False)
                        self._cache[name] = snd
                        return snd
                    except Exception as exc:
                        print(f"[AudioManager] Не удалось загрузить {cand}: {exc}")
                        break

        # 2) процедурный синтез
        synth = self._get_synth()
        if synth:
            snd = None
            if name == "intro_sad":
                snd = synth.intro_music
            elif name in ("gunshot", "revolver_shot"):
                snd = synth.shot_sfx
            elif name == "day_ambient":
                snd = synth.day_ambient
            elif name == "night_ambient":
                snd = synth.night_ambient
            elif name == "typewriter":
                snd = synth.typewriter_sfx
            if snd:
                self._cache[name] = snd
                return snd

        self._cache[name] = None
        return None

    # ----------------------------------------------------------------- public
    def play_once(self, name: str, volume: float = 0.55) -> None:
        """Одноразовый звук (заставка, событие). Останавливает предыдущий одноразовый,
        но фоновую музыку не трогает."""
        snd = self._get_sound(name)
        if not snd:
            return
        self._stop_active_player()
        try:
            self._active_player = arcade.play_sound(snd, volume=volume, loop=False)
        except Exception as exc:
            print(f"[AudioManager] play_once({name}): {exc}")

    def play_sfx(self, sfx_name: str, volume: float = 0.6) -> None:
        """Короткие звуки действий (gunshot, drawer, typewriter) — параллельно музыке."""
        snd = self._get_sound(sfx_name)
        if snd:
            try:
                arcade.play_sound(snd, volume=volume, loop=False)
            except Exception as exc:
                print(f"[AudioManager] play_sfx({sfx_name}): {exc}")

    def play_music(self, track_name: str, volume: float = 0.45) -> None:
        """Фоновая музыка. intro_sad — один раз, day_ambient/night_ambient — лупом.
        Если тот же трек уже играет — не перезапускаем."""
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
            print(f"[AudioManager] play_music({track_name}): {exc}")
            self._active_music_player = None
            self._active_music_name = None

    def stop_current(self) -> None:
        """Останавливает ВСЁ: и одноразовые, и фоновую музыку."""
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