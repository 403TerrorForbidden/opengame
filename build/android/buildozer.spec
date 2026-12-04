[app]
# === Android-сборка «Свидетели Колобка — Совхоз «Заря-12» (1986) ===
# Обёртка arcade через pyglet 2.x на python-for-android (ЭКСПЕРИМЕНТ: pyglet
# имеет экспериментальный Android/GL ES бэкенд — см. build/README_BUILD.md).
#
# Сборка (Linux/WSL/macOS):
#   pip install buildozer cython==0.29.36
#   python build/android/prepare_bundle.py --clean
#   cd build/android && buildozer -v android debug
# Готовый APK: build/android/bin/*.apk

title = Свидетели Колобка — Заря-12
package.name = zarya12
package.domain = org.zarya12
source.dir = bundle
source.main = main.py
source.include_exts = py,png,jpg,jpeg,json,wav,ttf,db,svg,txt,license

# Версия: синхронизируйте с build/windows/build_windows.py (file-version)
version = 1.0.0

# Зависимости рантайма. resvg_py НЕ включён: это скомпилированный Rust-модуль
# без p4a-рецепта; data/procedural_assets.render_svg_image имеет честный
# fallback (печати/эмблемы рендерятся процедурной заглушкой, игра не падает).
requirements = python3,numpy,pillow,pyglet,arcade

# Python-пакеты arcade/pyglet — pure python; numpy/pillow собираются рецептами p4a.

orientation = landscape
fullscreen = 1

# === ПОЛНОЭКРАННЫЙ ИГРОВОЙ РЕЖИМ ===
# Immersive sticky: статус-бар (время, батарейка, сеть) и системные кнопки
# скрываются, выезжают только свайпом от края — игра открывается «как игра».
android.immersion_mode = True
# Запрет делённого экрана/свертывания в окно — не «микро-окошко».
android.resizeable_activity = False
# Экран не гаснет во время игры.
android.wakelock = True

# Игра пишет только в свой private-каталог (SQLite data/game.db, saves/) —
# разрешения не нужны.
android.permissions =
android.allow_backup = True
android.archs = arm64-v8a
android.api = 34
android.minapi = 26
android.ndk_api = 26
# CI: автоматически принимать лицензии SDK — иначе buildozer не ставит
# build-tools (aidl) и падает с 'Aidl not found'.
android.accept_license = True

# Тёмный пресплаш под стиль игры.
presplash.color = #1a1610
android.presplash_color = #1a1610

# Копия исходников остаётся в private-каталоге (запись доступна) —
# SQLite и saves работают без правок кода.
android.copy_libs = 1

[buildozer]
log_level = 2
warn_on_root = 1
# bundle/ пересобирается prepare_bundle.py — не держим его в git.
build_dir = /tmp/buildozer-zarya12
bin_dir = ./bin
