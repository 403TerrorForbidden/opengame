"""Реальные (без cProfile) замеры по частям кадра на каждом экране."""

import time
from collections import defaultdict

import arcade

from main import DetectiveGameWindow

ACC = defaultdict(float)
FRAMES = 0


def wrap(obj, name, label):
    orig = getattr(obj, name)

    def inner(*a, **kw):
        t0 = time.perf_counter()
        out = orig(*a, **kw)
        ACC[label] += time.perf_counter() - t0
        return out

    setattr(obj, name, inner)


def measure(label, window, frames=40, dt=1 / 60):
    view = window.current_view
    window.switch_to()
    view.on_update(dt)
    view.on_draw()
    window.flip()
    ACC.clear()
    t_all = 0.0
    for _ in range(frames):
        t0 = time.perf_counter()
        view.on_update(dt)
        view.on_draw()
        window.flip()
        t_all += time.perf_counter() - t0
    print(f"\n== {label}: total {t_all / frames * 1000:.2f} ms/frame ({frames} frames)")
    for k, v in sorted(ACC.items(), key=lambda kv: -kv[1]):
        if v / frames * 1000 > 0.05:
            print(f"     {k:28s} {v / frames * 1000:6.2f} ms/frame")


def main() -> None:
    w = DetectiveGameWindow()
    w.switch_to()
    time.sleep(1.4)

    state = w.flow_ctrl.start_new_game(skip_intro=True)
    w._on_session_ready(state)

    # меню
    measure("start_menu", w, 20)

    w._switch_to_phase("morning_report")
    mv = w.current_view
    measure("morning_report", w)

    w._switch_to_phase("morning_council")
    cv = w.current_view
    measure("court", w)

    w._switch_to_phase("day_duty")
    dv = w.current_view
    wrap(dv.scene, "draw", "scene.draw")
    wrap(dv.hud, "draw", "hud.draw")
    wrap(dv.hud, "draw_modals", "hud.modals")
    wrap(dv.hud, "draw_visitor_header_strip", "hud.visitor_header")
    wrap(dv.drawer, "draw", "drawer.draw")
    wrap(dv.dialogue_box, "draw", "dialogue.draw")
    wrap(dv.ink_stamp, "draw", "ink_stamp.draw")
    measure("duty(visitor)", w)

    dv._set_camera_to_desk(True)
    measure("duty(window/desk view)", w)

    w.desk_ctrl.on_desk_prop_clicked("notebook")
    nb = dv.active_overlay
    wrap(nb, "draw", "notebook.draw")
    measure("notebook", w)
    dv.active_overlay = None

    w.desk_ctrl.on_desk_prop_clicked("map")
    mp = dv.active_overlay
    wrap(mp, "draw", "map.draw")
    measure("map", w)
    dv.active_overlay = None

    w.desk_ctrl.on_desk_prop_clicked("phone")
    ph = dv.active_overlay
    wrap(ph, "draw", "phone.draw")
    measure("phone", w)
    dv.active_overlay = None

    w._switch_to_phase("evening")
    ev = w.current_view
    measure("evening", w)

    w.close()


if __name__ == "__main__":
    main()
