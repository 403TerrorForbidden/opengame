"""
Предзагрузка и прогрев всех ресурсов до старта окна: байткод, импорты, шрифты, текст, БД.

Запускается из main.py до создания окна (или вручную: ``python -m data.precache --force``).
Маркер ``.precache.json`` хранит версию Python, свежайший mtime .py и список выполненных
этапов, чтобы при повторном запуске не повторять тяжёлую работу.
"""

from __future__ import annotations

import argparse
import compileall
import json
import os
import sys
import time
from pathlib import Path

from core.logging_config import get_logger

logger = get_logger(__name__)

_MARKER_NAME = ".precache.json"

_PRECACHE_STAGES = ("bytecode", "imports", "fonts", "text_engine", "database")

# Модульная карта прогрева импортов: тяжёлые библиотеки + все пакеты игры
# (включая легаси-фасады core.* — диалоги и правила доступны по двойным путям).
_WARM_MODULES: tuple[str, ...] = (
    "arcade",
    "arcade.sound",
    "pyglet.media",
    "pytiled_parser",
    "core",
    "core.audio",
    "core.audio.manager",
    "core.audio.synth",
    "core.dialogue",
    "core.dialogue.arc_handler",
    "core.dialogue.engine",
    "core.dialogue.memory",
    "core.dialogue.special_topics",
    "core.dialogue.topics",
    "core.logging",
    "core.logging.config",
    "core.models",
    "core.models.entities",
    "core.night",
    "core.night.cult_actions",
    "core.night.detectives",
    "core.night.gromov_story",
    "core.night.incidents",
    "core.night.morning",
    "core.night.phase",
    "core.night.ritual",
    "core.night.schedules",
    "core.night.sightings",
    "core.night.story_director",
    "core.night.world",
    "core.rules",
    "core.world",
    "core.audio_manager",
    "core.entities",
    "core.event_bus",
    "core.generator",
    "core.investigation_rules",
    "core.dialogue_engine",
    "core.logging_config",
    "core.night_sim",
    "core.sound_synth",
    "core.text_utils",
    "data",
    "data.asset_loader",
    "data.config_defaults",
    "data.config_loader",
    "data.db_manager",
    "data.dialogue_db",
    "data.dialogues",
    "data.dialogues.arcs",
    "data.dialogues.reactions",
    "data.dialogues.stories",
    "data.dialogues.topics",
    "data.dialogues.voices",
    "data.procedural_assets",
    "data.repositories",
    "data.roster_db",
    "controllers",
    "controllers.clue_interrogation_service",
    "controllers.desk_and_evening_ctrl",
    "controllers.game_flow_ctrl",
    "controllers.incident_service",
    "controllers.interrogation_ctrl",
    "controllers.social_tactic_service",
    "controllers.tactic_service",
    "controllers.visitor_queue_service",
    "ui",
    "ui.crisp_text",
    "ui.duty_desk_scene",
    "ui.effects",
    "ui.evidence_drawer",
    "ui.layout",
    "ui.widgets",
    "ui.hud.duty_hud",
    "ui.notebook.overlay",
    "ui.map_overlay",
    "ui.phone_overlay",
    "ui.radio_overlay",
    "ui.views.court_view",
    "ui.views.duty_view",
    "ui.views.ending_view",
    "ui.views.evening_view",
    "ui.views.hayloft_view",
    "ui.views.intro_view",
    "ui.views.menu_and_ending_view",
    "ui.views.morning_report_view",
    "ui.views.raid_view",
    "ui.views.start_menu_view",
    "main",
)


def _find_project_root(explicit: Path | None = None) -> Path:
    if explicit is not None:
        return Path(explicit).resolve()
    return Path(__file__).resolve().parent.parent


def precompile_bytecode(root: Path) -> bool:
    """Компилирует все .py проекта в __pycache__ (до 4 воркеров, без принудительной пересборки)."""
    workers = min(4, os.cpu_count() or 1)
    try:
        return bool(compileall.compile_dir(str(root), quiet=2, max_workers=workers, force=False))
    except Exception as exc:
        logger.warning("precompile_bytecode: %s", exc)
        return False


def warm_imports() -> int:
    """Импортирует все игровые модули в текущий процесс (заполняет sys.modules)."""
    import importlib

    warmed = 0
    for mod in _WARM_MODULES:
        try:
            importlib.import_module(mod)
            warmed += 1
        except Exception as exc:
            logger.debug("warm_imports пропустил %s: %s", mod, exc)
    return warmed


def warm_fonts(root: Path) -> int:
    """Регистрирует советские шрифты и возвращает число загруженных TTF."""
    try:
        from data.repositories import SceneRepository
        from ui.widgets import register_soviet_fonts

        repo = SceneRepository(root)
        return int(register_soviet_fonts(repo.get_font_dir()) or 0)
    except Exception as exc:
        logger.warning("warm_fonts: %s", exc)
        return 0


def warm_text_engine(root: Path) -> int:
    """Прогревает текстовый движок: FreeType-объекты шрифтов, измерения и рендер-конвейер.

    Рендерит эталонные строки по всем семействам/размерам в кэш текстур CrispText.
    arcade.Texture собирается из PIL-образа без обращения к GPU, поэтому прогрев
    безопасен до создания окна и переносится в игру без перерендера.
    """
    warmed = 0
    try:
        import ui.crisp_text as ct

        families = tuple(ct.FONT_FILE_MAP.keys())
        sizes = [10, 12, 13, 14, 15, 16, 18, 20, 22, 24, 26]
        for family in families:
            warmed += ct.prewarm_font((family,), font_sizes=sizes)

        pangram = "Съешь же ещё этих мягких французских булок, да выпей чаю. 0123456789 №«»—"
        for family in families:
            for size in (12, 13, 14, 15):
                if ct.prewarm_text(pangram, font_name=(family,), font_size=size):
                    warmed += 1
            if ct.prewarm_text(pangram, font_name=(family,), font_size=14, multiline=True, width=520):
                warmed += 1
    except Exception as exc:
        logger.warning("warm_text_engine: %s", exc)
    return warmed


def ensure_database(root: Path) -> bool:
    """Создаёт/проверяет SQLite-схему заранее (первый запрос к БД больше не создаёт таблицы)."""
    try:
        from data.db_manager import DatabaseManager

        db = DatabaseManager(root / "data" / "game.db")
        close = getattr(db, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass
        return True
    except Exception as exc:
        logger.warning("ensure_database: %s", exc)
        return False


def _newest_py_mtime(root: Path) -> float:
    newest = 0.0
    for p in root.rglob("*.py"):
        try:
            if "__pycache__" in p.parts:
                continue
            newest = max(newest, p.stat().st_mtime)
        except OSError:
            continue
    return newest


def _load_marker(root: Path) -> dict:
    marker = root / _MARKER_NAME
    try:
        if marker.exists():
            return json.loads(marker.read_text(encoding="utf-8"))
    except Exception:
        pass
    return {}


def _write_marker(root: Path, stages: list[str]) -> None:
    marker = root / _MARKER_NAME
    payload = {
        "py_version": sys.version_info[:3],
        "newest_py_mtime": _newest_py_mtime(root),
        "stages": stages,
        "completed_at": time.time(),
    }
    try:
        marker.write_text(json.dumps(payload), encoding="utf-8")
    except Exception as exc:
        logger.warning("marker write: %s", exc)


def _marker_fresh(root: Path) -> bool:
    data = _load_marker(root)
    if not data:
        return False
    if tuple(data.get("py_version", ())) != tuple(sys.version_info[:3]):
        return False
    try:
        if float(data.get("newest_py_mtime", 0.0)) < _newest_py_mtime(root) - 0.001:
            return False
    except Exception:
        return False
    return all(s in data.get("stages", []) for s in _PRECACHE_STAGES)


def ensure_precached(root: Path | None = None, force: bool = False) -> dict:
    """Гарантирует, что всё тяжёлое прогрето до старта окна. Возвращает сводку по этапам."""
    project_root = _find_project_root(root)
    summary: dict[str, object] = {"root": str(project_root), "stages": {}}

    if not force and _marker_fresh(project_root):
        logger.info("Прекэш актуален, пропускаем (%s)", _MARKER_NAME)
        summary["skipped"] = True
        return summary

    done: list[str] = []
    t_all = time.perf_counter()

    t0 = time.perf_counter()
    precompile_bytecode(project_root)
    dt = (time.perf_counter() - t0) * 1000.0
    summary["stages"] = {"bytecode": round(dt, 1)}
    logger.info("Прекэш [bytecode]: %.1f мс", dt)
    done.append("bytecode")

    t0 = time.perf_counter()
    warmed = warm_imports()
    dt = (time.perf_counter() - t0) * 1000.0
    summary["stages"]["imports"] = {"ms": round(dt, 1), "modules": warmed}
    logger.info("Прекэш [imports]: %.1f мс (%d модулей)", dt, warmed)
    done.append("imports")

    t0 = time.perf_counter()
    fonts = warm_fonts(project_root)
    text_n = warm_text_engine(project_root)
    dt = (time.perf_counter() - t0) * 1000.0
    summary["stages"]["fonts"] = {"ms": round(dt, 1), "fonts": fonts, "text_items": text_n}
    logger.info("Прекэш [fonts+text]: %.1f мс (шрифтов %d, прогрето %d)", dt, fonts, text_n)
    done.append("fonts")
    done.append("text_engine")

    t0 = time.perf_counter()
    ensure_database(project_root)
    dt = (time.perf_counter() - t0) * 1000.0
    summary["stages"]["database"] = round(dt, 1)
    logger.info("Прекэш [database]: %.1f мс", dt)
    done.append("database")

    summary["total_ms"] = round((time.perf_counter() - t_all) * 1000.0, 1)
    logger.info("Прекэш завершён за %.1f мс", summary["total_ms"])
    _write_marker(project_root, done)
    return summary


def run_precache_cli() -> None:
    parser = argparse.ArgumentParser(description="Прогрев ресурсов игры Заря-12 до запуска.")
    parser.add_argument("--force", action="store_true", help="Игнорировать маркер .precache.json")
    parser.add_argument("--root", type=str, default="", help="Корень проекта (по умолчанию — авто)")
    args = parser.parse_args()
    root = Path(args.root).resolve() if args.root else None
    ensure_precached(root=root, force=args.force)


if __name__ == "__main__":
    run_precache_cli()