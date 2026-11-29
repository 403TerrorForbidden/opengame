"""Счётчик: сколько времени реально уходит на каждый вид arcade-примитива."""

import time
from collections import defaultdict

import arcade

from main import DetectiveGameWindow

ACC = defaultdict(float)
CNT = defaultdict(int)


def patch(name):
    orig = getattr(arcade, name)

    def inner(*a, **kw):
        t0 = time.perf_counter()
        out = orig(*a, **kw)
        ACC[name] += time.perf_counter() - t0
        CNT[name] += 1
        return out

    setattr(arcade, name, inner)


for _n in (
    "draw_lrbt_rectangle_filled",
    "draw_lrbt_rectangle_outline",
    "draw_line",
    "draw_circle_filled",
    "draw_circle_outline",
    "draw_triangle_filled",
    "draw_polygon_filled",
    "draw_texture_rect",
    "draw_ellipse_outline",
):
    patch(_n)


def report(label, frames=30):
    print(f"\n== {label} ({frames} frames)")
    for k in sorted(ACC, key=lambda k: -ACC[k]):
        per_frame = ACC[k] / frames * 1000
        if per_frame > 0.01:
            print(f"     {k:30s} {per_frame:6.2f} ms/frame  {CNT[k] / frames:6.1f} calls")


def measure(label, window, frames=30, dt=1 / 60):
    view = window.current_view
    window.switch_to()
    view.on_update(dt)
    view.on_draw()
    window.flip()
    ACC.clear()
    CNT.clear()
    for _ in range(frames):
        view.on_update(dt)
        view.on_draw()
        window.flip()
    report(label, frames)


def main():
    w = DetectiveGameWindow()
    w.switch_to()
    time.sleep(1.4)
    state = w.flow_ctrl.start_new_game(skip_intro=True)
    w._on_session_ready(state)
    w._switch_to_phase("day_duty")
    dv = w.current_view

    measure("duty visitor", w)
    dv._set_camera_to_desk(True)
    measure("duty desk", w)

    for name in ("notebook", "phone", "map"):
        w.desk_ctrl.on_desk_prop_clicked(name)
        measure(name, w)
        dv.active_overlay = None

    w._switch_to_phase("evening")
    measure("evening", w)

    w._switch_to_phase("morning_report")
    measure("morning_report", w)

    w._switch_to_phase("morning_council")
    measure("court", w)

    w.open_main_menu()
    measure("start_menu", w)
    w.close()


if __name__ == "__main__":
    main()
