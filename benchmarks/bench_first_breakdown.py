"""Разбор первого кадра: рендер текста, создание Texture, загрузка в атлас."""

import time

import arcade
from arcade.texture_atlas.atlas_default import DefaultTextureAtlas

import ui.crisp_text as ct
from main import DetectiveGameWindow

stats = {"render_n": 0, "render_s": 0.0, "tex_n": 0, "tex_s": 0.0, "add_n": 0, "add_s": 0.0}
_orig_render = ct._render_rgba_text_image
_orig_tex_init = arcade.Texture.__init__
_orig_add = DefaultTextureAtlas.add


def _render(*a, **kw):
    t0 = time.perf_counter()
    out = _orig_render(*a, **kw)
    stats["render_n"] += 1
    stats["render_s"] += time.perf_counter() - t0
    return out


def _tex_init(self, *a, **kw):
    t0 = time.perf_counter()
    _orig_tex_init(self, *a, **kw)
    stats["tex_n"] += 1
    stats["tex_s"] += time.perf_counter() - t0


def _add(self, texture):
    t0 = time.perf_counter()
    out = _orig_add(self, texture)
    stats["add_n"] += 1
    stats["add_s"] += time.perf_counter() - t0
    return out


ct._render_rgba_text_image = _render
arcade.Texture.__init__ = _tex_init
DefaultTextureAtlas.add = _add


def reset():
    for k in stats:
        stats[k] = 0 if k.endswith("_n") else 0.0


def report(label, build_s, draw_s):
    print(
        f"{label:20s} build {build_s * 1000:7.1f}ms  first_draw {draw_s * 1000:7.1f}ms | "
        f"render {stats['render_n']:2d}={stats['render_s'] * 1000:6.1f}ms  "
        f"Texture {stats['tex_n']:2d}={stats['tex_s'] * 1000:6.1f}ms  "
        f"atlas {stats['add_n']:3d}={stats['add_s'] * 1000:6.1f}ms"
    )


def first_frame(label, make_view, window):
    reset()
    t0 = time.perf_counter()
    make_view()
    t1 = time.perf_counter()
    window.switch_to()
    view = window.current_view
    view.on_update(1 / 60)
    t2 = time.perf_counter()
    view.on_draw()
    window.flip()
    t3 = time.perf_counter()
    report(label, t1 - t0, t3 - t2)


w = DetectiveGameWindow()
w.switch_to()
time.sleep(1.2)

state = w.flow_ctrl.start_new_game(skip_intro=True)
w._on_session_ready(state)

first_frame("morning_report", lambda: w._switch_to_phase("morning_report"), w)
first_frame("court", lambda: w._switch_to_phase("morning_council"), w)
first_frame("duty", lambda: w._switch_to_phase("day_duty"), w)
first_frame("evening", lambda: w._switch_to_phase("evening"), w)

w._switch_to_phase("day_duty")
duty = w.current_view
first_frame("overlay notebook", lambda: w.desk_ctrl.on_desk_prop_clicked("notebook"), w)
duty.active_overlay = None
first_frame("overlay map", lambda: w.desk_ctrl.on_desk_prop_clicked("map"), w)
duty.active_overlay = None
first_frame("overlay phone", lambda: w.desk_ctrl.on_desk_prop_clicked("phone"), w)

w.close()
