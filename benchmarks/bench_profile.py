"""Профилировка: сколько текстур текста рендерится в каждом экране."""

import time

import arcade

import ui.crisp_text as ct
from main import DetectiveGameWindow

_stats = {"renders": 0, "render_s": 0.0, "get_cached": 0, "get_cached_s": 0.0, "cache_miss": 0}
_orig_render = ct._render_rgba_text_image
_orig_get = ct.CrispText._get_cached_texture


def _render(*a, **kw):
    t0 = time.perf_counter()
    out = _orig_render(*a, **kw)
    _stats["renders"] += 1
    _stats["render_s"] += time.perf_counter() - t0
    return out


def _get(self):
    _stats["get_cached"] += 1
    t0 = time.perf_counter()
    out = _orig_get(self)
    _stats["get_cached_s"] += time.perf_counter() - t0
    return out


ct._render_rgba_text_image = _render
ct.CrispText._get_cached_texture = _get


def measure(label, window, frames=60, dt=1 / 60):
    view = window.current_view
    window.switch_to()
    view.on_update(dt)
    view.on_draw()
    window.flip()
    for k in _stats:
        _stats[k] = 0 if k != "render_s" and k != "get_cached_s" else 0.0

    drw = 0.0
    for _ in range(frames):
        t0 = time.perf_counter()
        view.on_update(dt)
        view.on_draw()
        window.flip()
        drw += time.perf_counter() - t0
    print(
        f"{label:18s} draw {drw / frames * 1000:6.2f}ms  renders/frame {_stats['renders'] / frames:5.2f}"
        f"  render_ms/frame {_stats['render_s'] / frames * 1000:6.2f}"
        f"  getcache_ms/frame {_stats['get_cached_s'] / frames * 1000:6.2f}"
    )


w = DetectiveGameWindow()
w.switch_to()
measure("start_menu", w, 20)

state = w.flow_ctrl.start_new_game(skip_intro=True)
w._on_session_ready(state)
measure("morning_typing", w, 120)

# добить печать
mr = w.current_view
mr.shown_chars = float(len(mr.full_report))
mr.report_txt.text = mr.full_report
measure("morning_done", w, 30)

w._switch_to_phase("morning_council")
measure("court", w, 30)

w._switch_to_phase("day_duty")
measure("duty_window", w, 60)

duty = w.current_view
duty._set_camera_to_desk(True)
measure("duty_desk", w, 30)

w.desk_ctrl.on_desk_prop_clicked("notebook")
measure("notebook", w, 30)
duty.active_overlay = None

w.desk_ctrl.on_desk_prop_clicked("map")
measure("map", w, 30)
duty.active_overlay = None

duty._set_camera_to_desk(False)
w.desk_ctrl.on_desk_prop_clicked("phone")
measure("phone", w, 30)
duty.active_overlay = None

w._switch_to_phase("evening")
measure("evening", w, 30)

w.close()
