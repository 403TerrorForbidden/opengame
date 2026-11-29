import time, arcade
from arcade.shape_list import ShapeElementList, create_line

w = arcade.Window(1280, 720, "bench", visible=False)
w.switch_to()
w.clear(); w.flip()

def bench(label, fn, n=30):
    fn()
    w.ctx.finish()
    t0=time.perf_counter()
    for _ in range(n):
        fn()
    w.ctx.finish()
    print(f"{label:30s} {(time.perf_counter()-t0)/n*1000:7.3f} ms")

def many_lines():
    for i in range(200):
        arcade.draw_line(10, 10+i*3, 1200, 10+i*3, (200,100,50,120), 1)

sl = ShapeElementList()
for i in range(200):
    sl.append(create_line(10, 10+i*3, 1200, 10+i*3, (200,100,50,120), 1))

def list_draw():
    sl.draw()

def tex_draw():
    for i in range(100):
        arcade.draw_lrbt_rectangle_filled(10, 300, 10+i, 40+i, (120, 90, 60, 200))

bench("200 draw_line", many_lines)
bench("shape list 200 lines", list_draw)
bench("100 rect filled", tex_draw)
w.close()
