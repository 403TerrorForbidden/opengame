from PIL import Image
from pathlib import Path
import time
root = Path("assets")
total_px = 0
count = 0
t0 = time.perf_counter()
for sub in ("game_ready","game_ready_recolored","desk_ready","props_ready"):
    folder = root/sub
    if not folder.exists(): continue
    for p in folder.rglob("*.png"):
        with Image.open(p) as im:
            im.load()
            total_px += im.width*im.height
            count += 1
print("files", count, "pixels", total_px, "RGBA MB", round(total_px*4/1024/1024,1), "decode_s", round(time.perf_counter()-t0,2))
