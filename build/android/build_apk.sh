#!/usr/bin/env bash
# Android-сборка APK (Linux/WSL/macOS). Требует: JDK 17, Android SDK/NDK
# (buildozer скачает сам при первом запуске), buildozer, cython==0.29.36.
set -euo pipefail
cd "$(dirname "$0")/../.."            # корень репозитория
python build/android/prepare_bundle.py --clean
cd build/android
python -m buildozer -v android debug
echo
echo "APK: $(pwd)/bin/"
