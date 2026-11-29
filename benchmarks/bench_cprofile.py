"""cProfile по построению и отрисовке экранов."""

import cProfile
import pstats

from main import DetectiveGameWindow


def show(label: str, prof: cProfile.Profile, top: int = 18) -> None:
    print(f"\n=== {label} ===")
    stats = pstats.Stats(prof)
    stats.sort_stats("tottime")
    stats.print_stats(top)
    stats.sort_stats("cumulative")
    print("--- cumulative ---")
    stats.print_stats(top)


def profile_call(fn, *args, **kwargs):
    prof = cProfile.Profile()
    prof.enable()
    out = fn(*args, **kwargs)
    prof.disable()
    return out, prof


def main() -> None:
    w = DetectiveGameWindow()
    w.switch_to()
    state = w.flow_ctrl.start_new_game(skip_intro=True)
    w._on_session_ready(state)

    # прогрев меню/текстур
    view = w.current_view
    view.on_update(1 / 60)
    view.on_draw()
    w.flip()

    _, prof = profile_call(w._switch_to_phase, "morning_report")
    show("build morning_report", prof)

    view = w.current_view
    view.on_update(1 / 60)
    view.on_draw()
    w.flip()
    prof = cProfile.Profile()
    prof.enable()
    for _ in range(10):
        view.on_update(1 / 60)
        view.on_draw()
        w.flip()
    prof.disable()
    show("draw morning_report x10", prof)

    _, prof = profile_call(w._switch_to_phase, "morning_council")
    show("build court", prof)
    view = w.current_view
    view.on_update(1 / 60)
    view.on_draw()
    w.flip()
    prof = cProfile.Profile()
    prof.enable()
    for _ in range(10):
        view.on_update(1 / 60)
        view.on_draw()
        w.flip()
    prof.disable()
    show("draw court x10", prof)

    _, prof = profile_call(w._switch_to_phase, "day_duty")
    show("build duty", prof)
    view = w.current_view
    view.on_update(1 / 60)
    view.on_draw()
    w.flip()
    prof = cProfile.Profile()
    prof.enable()
    for _ in range(10):
        view.on_update(1 / 60)
        view.on_draw()
        w.flip()
    prof.disable()
    show("draw duty x10", prof)

    w.desk_ctrl.on_desk_prop_clicked("notebook")
    view = w.current_view
    view.on_update(1 / 60)
    view.on_draw()
    w.flip()
    prof = cProfile.Profile()
    prof.enable()
    for _ in range(10):
        view.on_update(1 / 60)
        view.on_draw()
        w.flip()
    prof.disable()
    show("draw notebook x10", prof)
    view.active_overlay = None

    w.desk_ctrl.on_desk_prop_clicked("map")
    view = w.current_view
    view.on_update(1 / 60)
    view.on_draw()
    w.flip()
    prof = cProfile.Profile()
    prof.enable()
    for _ in range(10):
        view.on_update(1 / 60)
        view.on_draw()
        w.flip()
    prof.disable()
    show("draw map x10", prof)
    view.active_overlay = None

    w._switch_to_phase("evening")
    view = w.current_view
    view.on_update(1 / 60)
    view.on_draw()
    w.flip()
    prof = cProfile.Profile()
    prof.enable()
    for _ in range(10):
        view.on_update(1 / 60)
        view.on_draw()
        w.flip()
    prof.disable()
    show("draw evening x10", prof)

    w.close()


if __name__ == "__main__":
    main()
