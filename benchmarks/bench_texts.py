import time
import ui.crisp_text as ct
from main import DetectiveGameWindow

_records = []
_orig = ct._render_rgba_text_image

def _render(text, font_path, font_size, px_size, rgb, wrap_width, align, multiline, scale, font_name, bold, italic):
    t0 = time.perf_counter()
    out = _orig(text, font_path, font_size, px_size, rgb, wrap_width, align, multiline, scale, font_name, bold, italic)
    dt = (time.perf_counter()-t0)*1000
    img = out[0]
    _records.append((dt, len(text), font_size, multiline, img.size if img is not None else None, text[:40].replace("\n"," ")))
    return out

ct._render_rgba_text_image = _render

w = DetectiveGameWindow(); w.switch_to(); time.sleep(1.2)
state = w.flow_ctrl.start_new_game(skip_intro=True)
w._on_session_ready(state)

def first(label, fn):
    _records.clear()
    fn()
    w.switch_to(); v = w.current_view
    v.on_update(1/60); v.on_draw(); w.flip()
    print(f"== {label}: {len(_records)} renders, {sum(r[0] for r in _records):.1f} ms")
    for r in sorted(_records, reverse=True)[:8]:
        print(f"   {r[0]:6.2f}ms len={r[1]:4d} size={r[2]:2d} multi={r[3]} tex={r[4]} :: {r[5]}")

first("morning", lambda: w._switch_to_phase("morning_report"))
first("court", lambda: w._switch_to_phase("morning_council"))
first("duty", lambda: w._switch_to_phase("day_duty"))
first("evening", lambda: w._switch_to_phase("evening"))
w.close()
