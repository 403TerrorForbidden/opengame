"""
Бенчмарк холодного старта «Свидетелей Колобка».

Что делает:
  1. Удаляет все __pycache__ в папке проекта и подпапках.
  2. Замеряет холодный импорт: python -X importtime -c "import main"
     (чистая стоимость импортов, без открытия окна) + топ самых медленных модулей.
  3. Замеряет полный запуск: python main.py с env ZARYA_STARTUP_BENCH=1;
     игра печатает маркер "ZARYA_BENCH menu_ready=<сек>" в момент открытия
     главного меню (после экрана загрузки), затем процесс гасится.
  4. Повторяет полный запуск без чистки кэша — тёплый прогон для сравнения.

Запуск:
  python dev_tools/bench_cold_start.py                 # полный сценарий
  python dev_tools/bench_cold_start.py --purge-only    # только почистить __pycache__
  python dev_tools/bench_cold_start.py --skip-game     # без запуска окна (headless/CI)
  python dev_tools/bench_cold_start.py --runs 3        # по 3 прогона каждого замера
"""

from __future__ import annotations

import argparse
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Считаем только импорты main (окно не открывается — подходит для CI)
_BENCH_IMPORT_SNIPPET = (
    "import time; t0 = time.perf_counter(); import main; "
    "print(f'IMPORT_SEC={time.perf_counter() - t0:.3f}')"
)

_SKIP_PARTS = {".git", ".venv", "venv", "__pycache__", "node_modules"}


def purge_pycache(root: Path) -> tuple[int, int]:
    """Удаляет все __pycache__ под root (кроме системных каталогов). Возвращает (папок, байт освобождено)."""
    removed_dirs = 0
    freed_bytes = 0
    for cache_dir in sorted(root.rglob("__pycache__"), reverse=True):
        if not cache_dir.is_dir():
            continue
        if _SKIP_PARTS.intersection(cache_dir.parts):
            continue
        for f in cache_dir.rglob("*"):
            if f.is_file():
                try:
                    freed_bytes += f.stat().st_size
                except OSError:
                    pass
        shutil.rmtree(cache_dir, ignore_errors=True)
        removed_dirs += 1
    return removed_dirs, freed_bytes


def run_import_bench(runs: int) -> list[float]:
    """Замеряет время `import main` в свежих процессах. Возвращает список секунд."""
    results: list[float] = []
    import_log = PROJECT_ROOT / "dev_tools" / "bench_importtime.log"
    for i in range(runs):
        with open(import_log, "w", encoding="utf-8", errors="replace") as err_f:
            t0 = time.perf_counter()
            proc = subprocess.run(
                [sys.executable, "-X", "importtime", "-c", _BENCH_IMPORT_SNIPPET],
                cwd=PROJECT_ROOT,
                stdout=subprocess.PIPE,
                stderr=err_f,
                text=True,
                timeout=300,
            )
            wall = time.perf_counter() - t0
        marker = ""
        for line in (proc.stdout or "").splitlines():
            if line.startswith("IMPORT_SEC="):
                marker = line.split("=", 1)[1].strip()
        print(f"  импорт #{i + 1}: IMPORT_SEC={marker or '?'} (wall {wall:.3f} с)")
        results.append(float(marker) if marker else wall)
    _print_importtime_top(import_log)
    return results


def _print_importtime_top(log_path: Path, top_n: int = 20) -> None:
    """Печатает топ модулей по накопительному времени из вывода -X importtime."""
    if not log_path.exists():
        return
    rows: list[tuple[float, str]] = []
    for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.startswith("import time:"):
            continue
        try:
            parts = line[len("import time:"):].split("|")
            cumulative_us = float(parts[1].strip())
            name = parts[2].strip()
        except (IndexError, ValueError):
            continue
        rows.append((cumulative_us / 1000.0, name))
    rows.sort(reverse=True)
    print(f"  топ-{top_n} модулей по накопительному времени импорта:")
    for ms, name in rows[:top_n]:
        print(f"    {ms:8.1f} мс  {name}")


def run_game_bench(timeout: float = 120.0) -> float | None:
    """Полный запуск игры до главного меню. Возвращает секунды до маркера или None."""
    env = os.environ.copy()
    env["ZARYA_STARTUP_BENCH"] = "1"
    proc = subprocess.Popen(
        [sys.executable, str(PROJECT_ROOT / "main.py")],
        cwd=PROJECT_ROOT,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    result: float | None = None
    lines_q: queue.Queue = queue.Queue()

    def _reader() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            lines_q.put(line)
        lines_q.put(None)

    threading.Thread(target=_reader, daemon=True).start()
    deadline = time.perf_counter() + timeout
    while time.perf_counter() < deadline:
        try:
            line = lines_q.get(timeout=1.0)
        except queue.Empty:
            if proc.poll() is not None:
                break
            continue
        if line is None:
            break
        if "ZARYA_BENCH" in line and "menu_ready=" in line:
            try:
                result = float(line.split("menu_ready=")[1].strip().split()[0])
            except (IndexError, ValueError):
                result = None
            break

    if proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            proc.kill()
    return result


def _fmt_list(values: list[float]) -> str:
    if not values:
        return "?"
    return f"min {min(values):.3f} с · сред {sum(values) / len(values):.3f} с · max {max(values):.3f} с"


def main() -> None:
    parser = argparse.ArgumentParser(description="Замер холодного старта игры")
    parser.add_argument("--runs", type=int, default=1, help="число прогонов каждого замера")
    parser.add_argument("--purge-only", action="store_true", help="только почистить __pycache__")
    parser.add_argument("--skip-game", action="store_true", help="не запускать окно игры")
    parser.add_argument("--timeout", type=float, default=120.0, help="таймаут прогона игры, сек")
    args = parser.parse_args()

    removed, freed = purge_pycache(PROJECT_ROOT)
    print(f"Удалено __pycache__: {removed} папок, освобождено {freed / 1024 / 1024:.1f} МБ")
    if args.purge_only:
        return

    print("\n=== Холодный импорт (import main, окно не открывается) ===")
    import_times = run_import_bench(args.runs)
    print(f"  Итог: {_fmt_list(import_times)}")

    if args.skip_game:
        return

    print("\n=== Полный запуск до главного меню (холодный, кэш только что почищен) ===")
    print("  (во время прогона окно откроется и закроется само)")
    cold_game = run_game_bench(timeout=args.timeout)
    print(f"  Итог: {cold_game:.3f} с" if cold_game is not None else "  Маркер не получен!")

    print("\n=== Полный запуск до главного меню (тёплый, кэш не чистился) ===")
    warm_game = run_game_bench(timeout=args.timeout)
    print(f"  Итог: {warm_game:.3f} с" if warm_game is not None else "  Маркер не получен!")

    print("\n=== СВОДКА ===")
    print(f"  Холодный импорт : {_fmt_list(import_times)}")
    if cold_game is not None:
        print(f"  Холодный запуск : {cold_game:.3f} с")
    if warm_game is not None:
        print(f"  Тёплый запуск   : {warm_game:.3f} с")
    if cold_game is not None and warm_game is not None:
        print(f"  Выигрыш от кэша : {cold_game - warm_game:+.3f} с")


if __name__ == "__main__":
    main()