import arcade
w = arcade.Window(100,100,"x", visible=False)
info = w.ctx.info
for k in ("GL_RENDERER","GL_VENDOR","GL_VERSION","MAX_TEXTURE_SIZE"):
    try:
        print(k, "=", info.get(k))
    except Exception as e:
        print(k, "err", e)
print([n for n in dir(info) if not n.startswith("_")])
w.close()
