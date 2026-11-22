import numpy as np
from PIL import Image, ImageEnhance, ImageFilter, ImageOps

PALETTES = {
    "lamp": ((18, 12, 8), (235, 200, 145)),
    "dark_wood": ((12, 8, 5), (165, 135, 95)),
    "noir": ((12, 12, 12), (225, 225, 225)),
    "sepia": ((28, 16, 8), (240, 210, 155)),
}

def stylize_prop_with_shadow(rgba_img: Image.Image, cfg: dict) -> Image.Image:
    w, h = rgba_img.size

    if cfg.get("style_on", True):
        r, g, b, a = rgba_img.split()
        gray = Image.merge("RGB", (r, g, b)).convert("L")
        gray = ImageEnhance.Brightness(gray).enhance(cfg.get("brightness", 1.0))
        gray = ImageEnhance.Contrast(gray).enhance(cfg.get("contrast", 1.75))

        nw = max(64, int(cfg.get("pixel_width", 260)))
        nh = max(64, int(nw * (h / max(1, w))))
        small = gray.resize((nw, nh), Image.Resampling.BILINEAR)
        small_a = a.resize((nw, nh), Image.Resampling.NEAREST)

        colors = max(2, int(cfg.get("colors", 6)))
        dith = small.convert("P", palette=Image.Palette.ADAPTIVE, colors=colors).convert("L")
        dark_c, light_c = PALETTES.get(cfg.get("palette", "lamp"), PALETTES["lamp"])
        colored = ImageOps.colorize(dith, black=dark_c, white=light_c)

        colored = colored.resize((w, h), Image.Resampling.NEAREST)
        final_a = small_a.resize((w, h), Image.Resampling.NEAREST)

        if cfg.get("scanlines", True):
            arr = np.array(colored, dtype=np.float32)
            arr[::3, :, :] *= 0.75
            colored = Image.fromarray(arr.astype(np.uint8))

        rr, gg, bb = colored.split()
        styled_rgba = Image.merge("RGBA", (rr, gg, bb, final_a))
    else:
        styled_rgba = rgba_img.copy()

    shadow_op = cfg.get("shadow_opacity", 0.75)
    if shadow_op <= 0.01:
        return styled_rgba

    pad = 48
    canvas = Image.new("RGBA", (w + pad * 2, h + pad * 2), (0, 0, 0, 0))
    _, _, _, alpha = styled_rgba.split()

    # Двойная тень: плотная контактная прямо под предметом + мягкая от лампы
    tight_alpha = alpha.filter(ImageFilter.GaussianBlur(radius=4))
    soft_alpha = alpha.filter(ImageFilter.GaussianBlur(radius=14))

    s_tight = (np.array(tight_alpha, dtype=np.float32) * min(1.0, shadow_op * 1.15)).astype(np.uint8)
    s_soft = (np.array(soft_alpha, dtype=np.float32) * shadow_op).astype(np.uint8)

    black_r = Image.new("L", (w, h), 4)
    black_g = Image.new("L", (w, h), 2)
    black_b = Image.new("L", (w, h), 1)

    tight_layer = Image.merge("RGBA", (black_r, black_g, black_b, Image.fromarray(s_tight)))
    soft_layer = Image.merge("RGBA", (black_r, black_g, black_b, Image.fromarray(s_soft)))

    canvas.paste(soft_layer, (pad + 16, pad + 20))
    canvas.alpha_composite(tight_layer, (pad + 5, pad + 7))
    canvas.alpha_composite(styled_rgba, (pad, pad))
    return canvas
