import time
from PIL import Image
im = Image.open("assets/props_ready/TIcket_WIndow_209.png").convert("RGBA")
print(im.size)
for name, fn in [
    ("LANCZOS 2048", lambda: im.resize((2048,1365), Image.Resampling.LANCZOS)),
    ("BICUBIC 2048", lambda: im.resize((2048,1365), Image.Resampling.BICUBIC)),
    ("BILINEAR 2048", lambda: im.resize((2048,1365), Image.Resampling.BILINEAR)),
    ("reduce2+bilinear", lambda: im.reduce(2).resize((2048,1365), Image.Resampling.BILINEAR)),
    ("reduce2+lanczos", lambda: im.reduce(2).resize((2048,1365), Image.Resampling.LANCZOS)),
    ("thumbnail", lambda: im.copy().thumbnail((2048,2048), Image.Resampling.LANCZOS)),
]:
    t0=time.perf_counter(); out=fn(); dt=(time.perf_counter()-t0)*1000
    print(f"{name:22s} {dt:7.1f} ms -> {out.size}")
