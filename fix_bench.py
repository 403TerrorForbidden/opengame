import re, pathlib
p = pathlib.Path("bench_parts.py")
s = p.read_text(encoding="utf-8")
s = s.replace('    wrap(mv, "on_draw", "morning.on_draw")\n', '')
s = s.replace('    wrap(cv, "on_draw", "court.on_draw")\n', '')
s = s.replace('    wrap(dv, "on_draw", "duty.on_draw")\n', '')
s = s.replace('    wrap(ev, "on_draw", "evening.on_draw")\n', '')
p.write_text(s, encoding="utf-8")
print("patched")
