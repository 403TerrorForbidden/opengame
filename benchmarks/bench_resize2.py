import time
from PIL import Image
im = Image.open("assets/props_ready/TIcket_WIndow_209.png").convert("RGBA")
print("colors", len(im.getcolors(maxcolors=1000000) or []))
for name, fn in [
    ("reduce2", lambda: im.reduce(2)),
    ("reduce3", lambda: im.reduce(3)),
    ("BOX 2048", lambda: im.resize((2048,1365), Image.Resampling.BOX)),
    ("HAMMING 2048", lambda: im.resize((2048,1365), Image.Resampling.HAMMING)),
    ("NEAREST 2048", lambda: im.resize((2048,1365), Image.Resampling.NEAREST)),
    ("reduce2+box", lambda: im.reduce(2).resize((2048,1365), Image.Resampling.BOX)),
]:
    t0=time.perf_counter(); out=fn(); dt=(time.perf_counter()-t0)*1000
    print(f"{name:18s} {dt:7.1f} ms -> {out.size}")
