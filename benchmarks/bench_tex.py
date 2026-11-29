import time
from PIL import Image
import arcade
from arcade.hitbox import algo_simple

img = Image.open("assets/desk_ready/desk.png").convert("RGBA")
print("size", img.size)

def bench(label, fn, n=8):
    fn()
    t0=time.perf_counter()
    for _ in range(n): fn()
    print(label, round((time.perf_counter()-t0)/n*1000, 2), "ms")

bench("Texture default", lambda: arcade.Texture(img.copy()))
bench("Texture hash+simple", lambda: arcade.Texture(img.copy(), hash="x", hit_box_algorithm=algo_simple))
bench("Texture hash only", lambda: arcade.Texture(img.copy(), hash="x"))
bench("Texture simple only", lambda: arcade.Texture(img.copy(), hit_box_algorithm=algo_simple))
bench("load_texture default", lambda: arcade.load_texture("assets/desk_ready/desk.png"))
bench("load_texture hash", lambda: arcade.load_texture("assets/desk_ready/desk.png", hash="y"))
bench("load_texture simple", lambda: arcade.load_texture("assets/desk_ready/desk.png", hit_box_algorithm=algo_simple))
