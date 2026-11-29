import time
import arcade
from arcade.shape_list import ShapeElementList, create_line, create_rectangle_filled, create_rectangle_outline

MODE = "shapes"

class W(arcade.Window):
    def on_draw(self):
        self.clear()
        if MODE == "shapes":
            for i in range(300):
                arcade.draw_line(10, 10+(i%400)*1.1, 900, 10+(i%400)*1.1, (200,100,50,120), 1)
            for i in range(100):
                arcade.draw_lrbt_rectangle_outline(10+i, 900-i, 10, 400, (100,80,40,180), 2)
        else:
            LST.draw()

w = W(960, 540, "bench", visible=False)
w.switch_to()

def build():
    sl = ShapeElementList()
    for i in range(300):
        sl.append(create_line(10, 10+(i%400)*1.1, 900, 10+(i%400)*1.1, (200,100,50,120), 1))
    for i in range(100):
        sl.append(create_rectangle_outline(455, 205, 890-2*i, 390-2*i, (100,80,40,180), 2))
    return sl

LST = build()

def bench(label, n=60):
    global MODE
    MODE = label
    for _ in range(5):
        w.switch_to(); w.dispatch_event("on_draw"); w.ctx.finish(); w.flip()
    t0=time.perf_counter()
    for _ in range(n):
        w.switch_to(); w.dispatch_event("on_draw"); w.ctx.finish(); w.flip()
    print(label, (time.perf_counter()-t0)/n*1000, "ms")

bench("shapes")
bench("list")
w.close()
