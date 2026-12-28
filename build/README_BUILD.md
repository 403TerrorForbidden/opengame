# Сборка игры «Первый хлеб»

## Windows (Nuitka)

### CI (автоматически)

Workflow `.github/workflows/build.yml`:
- **проверочная сборка**: push в ветку `copilot/nuitka-windows-installer` или запуск workflow вручную;
- **релиз**: пуш тега `v*` (например `git tag v1.0.5 && git push origin v1.0.5`) → соберётся `setup.exe` и приложится к GitHub Release.

### Локально (на Windows)

```powershell
pip install -r requirements.txt nuitka ordered-set
build\windows\build_windows.bat
Rename-Item -Path "dist\main.dist" -NewName "DetectiveGame"
& "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" `
  /DSourceDir="$PWD\dist\DetectiveGame" `
  /DOutputDir="$PWD\dist" `
  /DAppVersion="1.0.5" `
  build\windows\installer.iss
```

Результат: `dist\DetectiveGame\` — запуск `DetectiveGame.exe`; в CI также
собирается `dist\setup.exe` (установка и стандартное удаление через Windows
«Установку и удаление программ»). Пользовательские сохранения и запись голоса
хранятся в `%APPDATA%\Zarya-12`; деинсталлятор не удаляет эти данные.
Inno Setup добавляет деинсталлятор в список установленных приложений Windows.
Опции Nuitka:
- `--onefile` — один exe (проще раздавать, но старт медленнее — распаковка);
- `--console` — оставить консоль для отладки;
- `--clean` — пересобрать `dist/` с нуля.

### Что делает сборка с ассетами

- Включает `assets/` целиком, **кроме dev-исходников** (`clean_photo`, `raw_photo`,
  `raw_props`, `back` — их использует только `dev_tools`, ~85 МБ экономии).
- Включает данные движка (`--include-package-data arcade/pyglet`) — встроенные
  шрифты и шейдеры arcade, без них игра не стартует.
- SQLite (`game.db`) и запись голоса создаются в пользовательской папке данных —
  бандлить их не нужно.

## Android (pyglet / python-for-android)

**Статус: экспериментально.** arcade 3.3.3 работает поверх pyglet 2.x, а у pyglet
Android-бэкенд (EGL/GLES, pyjnius) помечен как experimental. Базовая сборка
собирается и запускается, но возможны шершавости:

- **Графика**: нужен GLES 3.0+ (любой телефон после ~2016).
- **Звук**: pyglet-media на Android ограничен; AudioManager синтезирует звуки
  сам (numpy→WAV), возможны задержки первого воспроизведения.
- **SVG**: `resvg_py` (Rust) под Android не собирается — печати/эмблемы рендерятся
  процедурным fallback'ом, на игру не влияет.

### Как собрать — GitHub Actions (без ничего устанавливать)

1. Workflow `.github/workflows/build-android.yml`: вкладка **Actions → «Build Android APK (pyglet/p4a)» → Run workflow** (после мерджа PR).
2. Первый запуск ~30–60 мин (скачивает Android SDK/NDK, кэшируется), далее быстрее.
3. Забери APK в артефактах джобы (`Zarya12-Android-debug`). Пуш тега `v*` автоматически приложит APK к GitHub Release.

### Как собрать — локально (Linux/WSL2/macOS)

```bash
pip install buildozer cython==0.29.36
bash build/android/build_apk.sh          # или вручную:
python build/android/prepare_bundle.py --clean
cd build/android && buildozer -v android debug
```

Готовый APK: `build/android/bin/zarya12-*.apk`. Установка: `buildozer android deploy run logcat` или вручную `adb install`.

### Как это устроено

- `prepare_bundle.py` копирует в `build/android/bundle/` только рантайм
  (`main.py`, `core/`, `ui/`, `controllers/`, `data/`, `assets/` без dev-фоток) —
  APK получается ~25–30 МБ вместо ~120 МБ.
- `buildozer.spec` (`source.dir=bundle`) указывает entry `main.py` — тот же код,
  что и на ПК, отдельная Android-ветка не нужна. Игровой режим: **immersive
  fullscreen** (статус-бар с временем/батарейкой скрыт, выезжает свайпом от
  края), landscape, запрет делённого экрана (не «микро-окно»), экран не гаснет
  (wakelock), Android 8.0+ (API 26).
- p4a распаковывает исходники в **private-каталог приложения** (доступен на
  запись), поэтому SQLite (`data/game.db`) и `saves/` работают без правок кода.
- Разрешения не запрашиваются: игра пишет только в свой private-каталог.

### Требования к сборочной машине

- JDK 17, ~10 ГБ диска под Android SDK/NDK (buildozer скачает сам), первый билд
  20–60 мин, последующие — 2–5 мин (кэш).
- Под Windows собирайте в WSL2 (или GitHub Actions runner `ubuntu-latest`).

## Что где лежит

```
build/
  windows/build_windows.py     — локальная Nuitka-сборка (генерирует иконку из icon.svg)
  windows/icon.svg             — звёздная печать для EXE, установщика и ярлыков
  windows/build_windows.bat    — обёртка для cmd
  android/buildozer.spec       — конфиг p4a (title, пакеты, ориентация)
  android/prepare_bundle.py    — staging рантайма в bundle/
  android/build_apk.sh         — prepare + buildozer одной командой
  windows/installer.iss        — Inno Setup installer/uninstaller definition
.github/workflows/build.yml         — CI: Windows installer (ручной/ветка/тег v*)
.github/workflows/build-android.yml — CI: Android APK (ручной/по тегу v*)
```
