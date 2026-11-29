import time, arcade

class W(arcade.Window):
    def on_draw(self):
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, 100, 0, 100, (255,0,0))
        arcade.draw_text("test", 10, 10, (255,255,255), 12)

w = W(320, 240, "bench", visible=False)
t0=time.perf_counter()
for _ in range(30):
    w.switch_to()
    w.dispatch_event("on_draw")
    w.flip()
print("draw ms", (time.perf_counter()-t0)/30*1000)
w.close()
