import time, arcade
w = arcade.Window(320,240,"x", visible=False)
t0=time.perf_counter()
w.ctx.default_atlas.resize((2048,2048))
print("resize ms", (time.perf_counter()-t0)*1000, w.ctx.default_atlas.size)
w.close()
