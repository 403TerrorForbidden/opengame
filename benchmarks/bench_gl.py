import arcade
w = arcade.Window(100,100,"x",visible=False)
ctx = w.ctx
print("GL_VERSION", ctx.info.get("GL_VERSION"))
print("GL_RENDERER", ctx.info.get("GL_RENDERER"))
print("GL_VENDOR", ctx.info.get("GL_VENDOR"))
w.close()
