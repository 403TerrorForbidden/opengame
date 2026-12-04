@echo off
rem Локальная Windows-сборка через Nuitka (см. build\windows\build_windows.py)
python "%~dp0build_windows.py" %*
