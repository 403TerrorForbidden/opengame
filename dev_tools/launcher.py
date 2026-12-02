"""Единый лаунчер графических редакторов и инструментов dev_tools."""

from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys
from typing import Dict, List

TOOLS_CATALOG: List[Dict[str, str]] = [
    {
        "id": "window_layout",
        "title": "Окошко дежурного и диалог (Drag & Move)",
        "script": "window_layout_editor.py",
        "output": "assets/window_layout.json",
        "desc": "Позиция посетителя, окошко,dialogue_box, папка действий, карточка происшествия и кнопки HUD.",
    },
    {
        "id": "desk_layout",
        "title": "Оперативный стол и предметы (Drag & Move)",
        "script": "5_desk_layout_editor.py",
        "output": "assets/desk_layout.json",
        "desc": "Расстановка карты, блокнота, телефона, револьвера, патронов, тени и стилизация (с сохранением _meta).",
    },
    {
        "id": "courtroom",
        "title": "Зал Совета и суд (Drag & Move)",
        "script": "6_courtroom_editor.py",
        "output": "assets/court_layout.json + assets/ui_layout.json",
        "desc": "Рассадка 11 жителей, обрезка по трибуне, освещение и направляющие консоли суда.",
    },
    {
        "id": "village_map",
        "title": "Топографическая карта «Заря-12»",
        "script": "7_map_editor.py",
        "output": "assets/village_map.json + assets/desk_ready/map_final.png",
        "desc": "Избы, лучи дорог, точки фракций и культа на карте посёлка.",
    },
    {
        "id": "ui_layout",
        "title": "Универсальный редактор UI экранов (Drag & Move)",
        "script": "ui_layout_editor.py",
        "output": "assets/ui_layout.json",
        "desc": "Прямоугольники и координаты для меню, интро, сводки, суда, вечера, рейда, сеновала, концовки и оверлеев.",
    },
    {
        "id": "ending_images",
        "title": "Редактор картинок концовок и сцен (Tkinter)",
        "script": "ending_image_editor.py",
        "output": "assets/endings/*.png + assets/desk_ready/*.png + endings_config.json",
        "desc": "Кадрирование под бланк концовки, советская тонировка, зерно, рамка и правка заголовков/подписей.",
    },
    {
        "id": "bed_scene",
        "title": "Постельная сцена: фото на сеновале (Tkinter)",
        "script": "bed_scene_editor.py",
        "output": "assets/desk_ready/bed/*.png + assets/bed_scenes.json",
        "desc": "Для каждой жительницы: фото, фильтры и кадрирование как в редакторе концовок, раскладка головы на фоне сеновала и живая настройка покачивания.",
    },
    {
        "id": "window_sim",
        "title": "Быстрая проверка анимации окошка",
        "script": "test_window_sim.py",
        "output": "assets/window_layout.json",
        "desc": "Предпросмотр выезда посетителей через дежурное окошко.",
    },
    {
        "id": "drawer_tuner",
        "title": "Настройка выдвижного ящика улик",
        "script": "drawer_tuner.py",
        "output": "assets/drawer_layout.json",
        "desc": "Координаты открытого/закрытого ящика и сетки улик.",
    },
]


def launch_tool(tool_id: str) -> int:
    dev_dir = Path(__file__).resolve().parent
    project_root = dev_dir.parent
    match = next((t for t in TOOLS_CATALOG if t["id"] == tool_id), None)
    if match is None:
        raise ValueError(f"Неизвестный инструмент: {tool_id}")
    script_path = dev_dir / match["script"]
    return subprocess.call([sys.executable, str(script_path)], cwd=str(project_root))


def _run_tk_hub() -> None:
    import tkinter as tk
    from tkinter import messagebox

    root = tk.Tk()
    root.title("Панель редакторов — Свидетели Колобка")
    root.geometry("840x700")
    root.configure(bg="#201d19")

    tk.Label(
        root,
        text="ИНСТРУМЕНТЫ РАЗМЕТКИ И ГРАФИКИ (dev_tools)",
        fg="#eadbb8",
        bg="#201d19",
        font=("Arial", 13, "bold"),
        pady=10,
    ).pack(fill=tk.X)

    container = tk.Frame(root, bg="#201d19")
    container.pack(fill=tk.BOTH, expand=True, padx=10, pady=(0, 10))

    canvas = tk.Canvas(container, bg="#201d19", highlightthickness=0)
    scrollbar = tk.Scrollbar(container, orient="vertical", command=canvas.yview)
    frame = tk.Frame(canvas, bg="#201d19", padx=6)

    frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas_win = canvas.create_window((0, 0), window=frame, anchor="nw")
    canvas.bind("<Configure>", lambda e: canvas.itemconfig(canvas_win, width=e.width))
    canvas.configure(yscrollcommand=scrollbar.set)

    canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
    scrollbar.pack(side=tk.RIGHT, fill=tk.Y)

    def _on_mousewheel(event):
        canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    canvas.bind_all("<MouseWheel>", _on_mousewheel)

    def _spawn(tid: str):
        try:
            dev_dir = Path(__file__).resolve().parent
            match = next(t for t in TOOLS_CATALOG if t["id"] == tid)
            subprocess.Popen([sys.executable, str(dev_dir / match["script"])], cwd=str(dev_dir.parent))
        except Exception as exc:
            messagebox.showerror("Ошибка запуска", str(exc))

    for tool in TOOLS_CATALOG:
        card = tk.Frame(frame, bg="#2b2620", highlightbackground="#5a4c3b", highlightthickness=1, pady=6, padx=10)
        card.pack(fill=tk.X, pady=4)

        tk.Button(
            card,
            text="Открыть",
            command=lambda tid=tool["id"]: _spawn(tid),
            bg="#356847",
            fg="#ffffff",
            width=10,
        ).pack(side=tk.RIGHT, padx=(10, 0), anchor="n")

        left = tk.Frame(card, bg="#2b2620")
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        tk.Label(left, text=tool["title"], fg="#f4e6c2", bg="#2b2620", font=("Arial", 10, "bold"), anchor="w").pack(fill=tk.X)
        tk.Label(
            left,
            text=f"{tool['desc']}  →  {tool['output']}",
            fg="#b8aa8f",
            bg="#2b2620",
            font=("Arial", 8),
            anchor="w",
            wraplength=640,
            justify=tk.LEFT,
        ).pack(fill=tk.X)

    root.mainloop()


def main(argv: List[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Лаунчер редакторов dev_tools")
    parser.add_argument("tool", nargs="?", help="ID инструмента (см. --list)")
    parser.add_argument("--list", action="store_true", help="Вывести список доступных редакторов")
    args = parser.parse_args(argv)

    if args.list:
        for t in TOOLS_CATALOG:
            print(f"{t['id']:16s} | {t['script']:26s} | {t['output']}")
        return 0
    if args.tool:
        return launch_tool(args.tool)
    _run_tk_hub()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
