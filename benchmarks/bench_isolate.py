"""Изоляция затрат внутри notebook/phone/evening: текст vs примитивы."""

import time

import arcade

import ui.crisp_text as ct
import ui.widgets.primitives as prim
from main import DetectiveGameWindow

orig_text_draw = ct.CrispText.draw
orig_panel = prim.draw_dossier_panel
orig_tabs = prim.draw_folder_with_tabs
orig_slip = prim.draw_paper_slip

noop = lambda *a, **kw: None  # noqa: E731


def timeit(label, fn, frames=30):
    fn()
    t0 = time.perf_counter()
    for _ in range(frames):
        fn()
    print(f"   {label:34s} {(time.perf_counter() - t0) / frames * 1000:6.2f} ms")


def main() -> None:
    w = DetectiveGameWindow()
    w.switch_to()
    time.sleep(1.4)
    state = w.flow_ctrl.start_new_game(skip_intro=True)
    w._on_session_ready(state)
    w._switch_to_phase("day_duty")
    dv = w.current_view
    dv._set_camera_to_desk(True)

    for name in ("notebook", "phone", "map"):
        w.desk_ctrl.on_desk_prop_clicked(name)
        ov = dv.active_overlay
        w.switch_to()
        ov.draw()
        print(f"\n== {name}")
        timeit("полный draw", ov.draw)

        ct.CrispText.draw = noop
        timeit("без текста", ov.draw)
        ct.CrispText.draw = orig_text_draw

        prim.draw_dossier_panel = noop
        prim.draw_paper_slip = noop
        prim.draw_folder_with_tabs = noop
        prim.draw_bakelite_casing = noop
        prim.draw_ledger_panel = noop
        prim.draw_soviet_calendar = noop
        timeit("без панелей/примитивов", ov.draw)
        prim.draw_dossier_panel = orig_panel
        prim.draw_paper_slip = orig_slip
        prim.draw_folder_with_tabs = orig_tabs
        dv.active_overlay = None

    w._switch_to_phase("evening")
    ev = w.current_view
    w.switch_to()
    ev.on_draw()
    print("\n== evening")
    timeit("полный on_draw", ev.on_draw)
    ct.CrispText.draw = noop
    timeit("без текста", ev.on_draw)
    ct.CrispText.draw = orig_text_draw
    prim.draw_dossier_panel = noop
    prim.draw_paper_slip = noop
    timeit("без панелей", ev.on_draw)
    prim.draw_dossier_panel = orig_panel
    prim.draw_paper_slip = orig_slip

    w._switch_to_phase("morning_report")
    mv = w.current_view
    w.switch_to()
    mv.on_draw()
    print("\n== morning_report")
    timeit("полный on_draw", mv.on_draw)
    ct.CrispText.draw = noop
    timeit("без текста", mv.on_draw)
    ct.CrispText.draw = orig_text_draw

    w.close()


if __name__ == "__main__":
    main()
