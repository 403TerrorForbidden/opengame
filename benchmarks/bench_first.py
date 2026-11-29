"""Замер первых кадров и синхронных загрузок текстур по экранам."""

import time

import arcade

import data.asset_loader as al
from main import DetectiveGameWindow

_orig_get = al.AsyncAssetLoader.get_texture
_loads = []


def _get(self, rel_path):
    t0 = time.perf_counter()
    out = _orig_get(self, rel_path)
    dt = (time.perf_counter() - t0) * 1000
    if dt > 2.0:
        _loads.append((rel_path, round(dt, 1), out is not None))
    return out


al.AsyncAssetLoader.get_texture = _get


def first_frame(label, make_view, window, frames=3):
    _loads.clear()
    t0 = time.perf_counter()
    make_view()
    t_build = (time.perf_counter() - t0) * 1000
    window.switch_to()
    view = window.current_view
    view.on_update(1 / 60)
    t1 = time.perf_counter()
    view.on_draw()
    window.flip()
    t_first = (time.perf_counter() - t1) * 1000
    total_load = sum(x[1] for x in _loads)
    print(
        f"{label:20s} build {t_build:7.1f}ms  first_draw {t_first:7.1f}ms  "
        f"sync_loads {len(_loads):2d} = {total_load:7.1f}ms"
    )
    for p, ms, ok in _loads[:8]:
        print(f"    {p:45s} {ms:7.1f}ms ok={ok}")


w = DetectiveGameWindow()
w.switch_to()
time.sleep(1.2)  # имитация времени, пока игрок читает меню

state = w.flow_ctrl.start_new_game(skip_intro=True)
w._on_session_ready(state)

first_frame("morning_report", lambda: w._switch_to_phase("morning_report"), w)
first_frame("court", lambda: w._switch_to_phase("morning_council"), w)
first_frame("duty", lambda: w._switch_to_phase("day_duty"), w)
first_frame("evening", lambda: w._switch_to_phase("evening"), w)

# оверлеи на дневной смене
w._switch_to_phase("day_duty")
duty = w.current_view
first_frame("overlay notebook", lambda: w.desk_ctrl.on_desk_prop_clicked("notebook"), w)
duty.active_overlay = None
first_frame("overlay map", lambda: w.desk_ctrl.on_desk_prop_clicked("map"), w)
duty.active_overlay = None
first_frame("overlay phone", lambda: w.desk_ctrl.on_desk_prop_clicked("phone"), w)

w.close()
