import time, io
import arcade
from PIL import Image

w = arcade.Window(320, 240, "x", visible=False)
atlas = w.ctx.default_atlas
print("atlas size", getattr(atlas, "size", None), type(atlas))
for p in ["assets/props_ready/TIcket_WIndow_209.png","assets/desk_ready/phone.png","assets/desk_ready/gun.png","assets/desk_ready/desk.png","assets/desk_ready/map_final.png"]:
    with Image.open(p) as im: img = im.convert("RGBA")
    ww, hh = img.size
    pts = ((-ww/2,-hh/2),(ww/2,-hh/2),(ww/2,hh/2),(-ww/2,hh/2))
    tex = arcade.Texture(img, hash=p, hit_box_points=pts)
    t0=time.perf_counter()
    atlas.add(tex)
    print(f"{p:45s} {img.size} add { (time.perf_counter()-t0)*1000:.1f} ms")
w.close()
