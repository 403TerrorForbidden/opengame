from PIL import Image
from pathlib import Path
for sub in ("game_ready","desk_ready","props_ready"):
    for p in sorted((Path("assets")/sub).rglob("*.png")):
        with Image.open(p) as im:
            if max(im.size) > 1600:
                print(f"{p} {im.size} {p.stat().st_size/1024/1024:.1f}MB")
