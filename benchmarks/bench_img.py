from PIL import Image
from pathlib import Path
import time
for p in ["assets/props_ready/TIcket_WIndow_209.png","assets/desk_ready/phone.png","assets/desk_ready/book.png","assets/desk_ready/gun.png","assets/desk_ready/desk.png","assets/desk_ready/court_bg.png","assets/desk_ready/evidence_drawer.png","assets/desk_ready/map_final.png"]:
    t0=time.perf_counter()
    im=Image.open(p); im.load()
    dt=(time.perf_counter()-t0)*1000
    print(f"{p:45s} {im.size} mode={im.mode} decode={dt:.1f}ms")
