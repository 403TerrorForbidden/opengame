import time, io
from PIL import Image
import arcade
from arcade.hitbox import algo_simple

for p in ["assets/desk_ready/phone.png","assets/props_ready/TIcket_WIndow_209.png"]:
    print("==", p)
    raw = open(p,'rb').read()
    def b(label, fn, n=3):
        fn()
        t0=time.perf_counter()
        for _ in range(n): fn()
        print(f"  {label:35s} {(time.perf_counter()-t0)/n*1000:8.1f} ms")
    b("load_texture(BytesIO)", lambda: arcade.load_texture(io.BytesIO(raw)))
    b("load_texture(path)", lambda: arcade.load_texture(p))
    b("load_texture(path,hash)", lambda: arcade.load_texture(p, hash=p))
    b("load_texture(path,simple)", lambda: arcade.load_texture(p, hit_box_algorithm=algo_simple))
    def pil_texture():
        im = Image.open(io.BytesIO(raw)); im.load()
        if im.mode != "RGBA": im = im.convert("RGBA")
        return arcade.Texture(im, hash=p, hit_box_algorithm=algo_simple)
    b("PIL decode + Texture hash/simple", pil_texture)
    def pil_texture_full():
        im = Image.open(io.BytesIO(raw)); im.load()
        if im.mode != "RGBA": im = im.convert("RGBA")
        return arcade.Texture(im)
    b("PIL decode + Texture default", pil_texture_full)
    def pil_texture_hash():
        im = Image.open(io.BytesIO(raw)); im.load()
        if im.mode != "RGBA": im = im.convert("RGBA")
        return arcade.Texture(im, hash=p)
    b("PIL decode + Texture hash", pil_texture_hash)
    def pil_texture_points():
        im = Image.open(io.BytesIO(raw)); im.load()
        if im.mode != "RGBA": im = im.convert("RGBA")
        w,h = im.size
        return arcade.Texture(im, hash=p, hit_box_points=((-w/2,-h/2),(w/2,-h/2),(w/2,h/2),(-w/2,h/2)))
    b("PIL decode + Texture points", pil_texture_points)
