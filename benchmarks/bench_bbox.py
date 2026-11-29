from PIL import Image
from pathlib import Path
for p in sorted(Path("assets/desk_ready").glob("*.png")):
    with Image.open(p) as im:
        im = im.convert("RGBA")
        bbox = im.getchannel("A").getbbox()
        w,h = im.size
        if bbox:
            pad = (bbox[0], bbox[1], w-bbox[2], h-bbox[3])
            fill = (bbox[2]-bbox[0])*(bbox[3]-bbox[1])/(w*h)
            print(f"{p.name:28s} {w}x{h} bbox={bbox} pad={pad} fill={fill:.2f}")
        else:
            print(p.name, "EMPTY")
