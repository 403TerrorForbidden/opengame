import time
import arcade
from arcade.shape_list import ShapeElementList, create_line, create_rectangle_filled, create_rectangle_outline

class W(arcade.Window):
    def on_draw(self):
        self.clear()
        if MODE == "shapes":
            for i in range(30):
                arcade.draw_line(10, 10+i*5, 600, 10+i*5, (200,100,50,120), 1)
            for i in range(4):
                arcade.draw_lrbt_rectangle_outline(10+i, 600-i, 10, 200, (100,80,40,180), 2)
        else:
            LST.draw()

w = W(640, 480, "bench", visible=False)
w.switch_to()

def build():
    sl = ShapeElementList()
    for i in range(30):
        sl.append(create_line(10, 10+i*5, 600, 10+i*5, (200,100,50,120), 1))
    for i in range(4):
        sl.append(create_rectangle_outline(305, 105, 590-2*i, 190-2*i, (100,80,40,180), 2))
    return sl

LST = build()

def bench(label, n=200):
    global MODE
    MODE = label
    for _ in range(5):
        w.switch_to(); w.dispatch_event("on_draw"); w.flip()
    t0=time.perf_counter()
    for _ in range(n):
        w.switch_to(); w.dispatch_event("on_draw"); w.flip()
    print(label, (time.perf_counter()-t0)/n*1000, "ms")

bench("shapes")
bench("list")
w.close()
