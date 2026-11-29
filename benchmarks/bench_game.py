"""Бенчмарк реальных экранов игры: время update/draw по фазам (без arcade.run)."""

import time

import arcade

from main import DetectiveGameWindow


def measure(label: str, window, frames: int = 90, dt: float = 1 / 60) -> None:
    view = window.current_view
    window.switch_to()
    # прогрев одного кадра (ленивые текстуры/текст)
    view.on_update(dt)
    view.on_draw()
    window.flip()

    upd = 0.0
    drw = 0.0
    for _ in range(frames):
        t0 = time.perf_counter()
        view.on_update(dt)
        t1 = time.perf_counter()
        view.on_draw()
        window.flip()
        t2 = time.perf_counter()
        upd += t1 - t0
        drw += t2 - t1
    print(
        f"{label:24s} update {upd / frames * 1000:7.2f} ms   draw {drw / frames * 1000:7.2f} ms   "
        f"total {(upd + drw) / frames * 1000:7.2f} ms  ({frames} frames)"
    )


def main() -> None:
    w = DetectiveGameWindow()
    w.switch_to()
    measure("start_menu", w, frames=30)

    state = w.flow_ctrl.start_new_game(skip_intro=True)
    w._on_session_ready(state)
    measure("morning_report", w, frames=120)

    w._switch_to_phase("morning_council")
    measure("court", w, frames=60)

    w._switch_to_phase("day_duty")
    measure("duty_window", w, frames=120)

    duty = w.current_view
    duty._set_camera_to_desk(True)
    measure("duty_desk", w, frames=90)

    # блокнот
    w.desk_ctrl.on_desk_prop_clicked("notebook")
    measure("notebook", w, frames=60)
    duty.active_overlay = None

    # карта
    w.desk_ctrl.on_desk_prop_clicked("map")
    measure("map", w, frames=60)
    duty.active_overlay = None

    # телефон
    duty._set_camera_to_desk(False)
    w.desk_ctrl.on_desk_prop_clicked("phone")
    measure("phone", w, frames=60)
    duty.active_overlay = None

    w._switch_to_phase("evening")
    measure("evening", w, frames=60)

    w.close()


if __name__ == "__main__":
    main()
