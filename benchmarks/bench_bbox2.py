import time
from PIL import Image
from pathlib import Path
for p in ["assets/desk_ready/phone.png","assets/props_ready/TIcket_WIndow_209.png","assets/desk_ready/gun.png"]:
    raw = open(p,'rb').read()
    im = Image.open(__import__('io').BytesIO(raw)); im.load(); im = im.convert("RGBA")
    t0=time.perf_counter()
    for _ in range(5): bb = im.getchannel("A").getbbox()
    print(p, im.size, bb, "getbbox", round((time.perf_counter()-t0)/5*1000,2), "ms")
# memory per folder
for sub in ("game_ready","game_ready_recolored","desk_ready","props_ready"):
    folder=Path("assets")/sub
    px=0; n=0
    for f in folder.rglob("*.png"):
        with Image.open(f) as im: px+=im.width*im.height; n+=1
    print(f"{sub:22s} files={n:3d} rgba={px*4/1024/1024:6.1f} MB")
