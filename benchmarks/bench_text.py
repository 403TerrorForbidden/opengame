import time
from ui.crisp_text import _render_rgba_text_image, resolve_font_path, wrap_text_by_pixel_width

text = ("Ночь прошла без происшествий. " * 20).strip()
print("chars", len(text))
font_path = resolve_font_path(("PT Serif","Oranienbaum","DejaVu Serif"))
# warm
lines = wrap_text_by_pixel_width(text, max_width=900, font_name=("PT Serif","Oranienbaum","DejaVu Serif"), font_size=14)
print("lines", len(lines))
t0=time.perf_counter()
for _ in range(10):
    _render_rgba_text_image(text, font_path, 14, 18, (30,25,20), 900, "left", True, 1.0, ("PT Serif","Oranienbaum","DejaVu Serif"), False, False)
print("render full 10x ms", (time.perf_counter()-t0)*100)
# one line render
line = lines[3]
t0=time.perf_counter()
for _ in range(30):
    _render_rgba_text_image(line, font_path, 14, 18, (30,25,20), None, "left", False, 1.0, ("PT Serif","Oranienbaum","DejaVu Serif"), False, False)
print("render line 30x ms", (time.perf_counter()-t0)*100)
# wrap timing
t0=time.perf_counter()
for i in range(10):
    wrap_text_by_pixel_width(text[:200+i*50], max_width=900, font_name=("PT Serif","Oranienbaum","DejaVu Serif"), font_size=14)
print("wrap 10x ms", (time.perf_counter()-t0)*100)
