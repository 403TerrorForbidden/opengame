with open(r'D:\Redmi\Documents\Программирование\Питон\детектив яндекс\ui\notebook\overlay.py', 'r', encoding='utf-8') as f:
    content = f.read()

# Find the exact position
idx = content.find('\n\n    # ---')
if idx >= 0:
    new_method = '''

    def _build_static_bg(self) -> arcade.shape_list.ShapeElementList:
        """Строит статичный фон один раз и кэширует в ShapeElementList.

        Устраняет 40+ вызовов draw_line/draw_circle/draw_rect на кадр.
        """
        from arcade.shape_list import (
            ShapeElementList,
            create_line,
            create_rectangle_filled,
            create_rectangle_outline,
            create_circle_filled,
        )

        sl = ShapeElementList()

        # Затемнение экрана
        cx, cy = self.screen_w // 2, self.screen_h // 2
        sl.append(create_rectangle_filled(cx, cy, self.screen_w, self.screen_h, (12, 10, 8, 200)))

        # Основная папка
        sl.append(
            create_rectangle_filled(
                (self.screen_w - 36) / 2, (self.screen_h - 36) / 2, self.screen_w - 36, self.screen_h - 36, PALETTE["folder"]
            )
        )
        sl.append(
            create_rectangle_outline(
                (self.screen_w - 36) / 2, (self.screen_h - 36) / 2, self.screen_w - 36, self.screen_h - 36, PALETTE["folder_dark"], 2
            )
        )
        # Левая полоса
        sl.append(
            create_rectangle_filled(30, (self.screen_h - 36) / 2, 24, self.screen_h - 36, (148, 126, 88))
        )
        sl.append(create_line(42, 18, 42, self.screen_h - 18, PALETTE["folder_dark"], 1))

        # draw_dossier_panel (34, 30, screen_w-64, screen_h-60, title_bar=True, ruled=True, margin_line=True)
        dx, dy, dw, dh = 34, 30, self.screen_w - 64, self.screen_h - 60
        sl.append(create_rectangle_filled(dx + 3 + dw / 2, dy - 3 + dh / 2, dw, dh, (*PALETTE["shadow"], 155)))
        sl.append(create_rectangle_filled(dx + dw / 2, dy + dh / 2, dw, dh, (*PALETTE["paper"], 252)))
        sl.append(
            create_rectangle_outline(dx + 2 + dw / 2, dy + 2 + dh / 2, dw - 4, dh - 4, (*PALETTE["paper_dark"], 185), 3)
        )
        sl.append(create_rectangle_outline(dx + dw / 2, dy + dh / 2, dw, dh, PALETTE["folder_dark"], 2))
        sl.append(
            create_rectangle_outline(dx + 6 + dw / 2, dy + 6 + dh / 2, dw - 12, dh - 12, (*PALETTE["ink_soft"], 120), 1)
        )
        # Рюлировка
        ry = dy + dh - 42
        while ry > dy + 18:
            sl.append(create_line(dx + 14, ry, dx + dw - 14, ry, (*PALETTE["paper_rule"], 78), 1))
            ry -= 28
        # Маржинальная линия
        sl.append(create_line(dx + 26, dy + 8, dx + 26, dy + dh - 38, (*PALETTE["margin_red"], 135), 1))
        # Заголовок title_bar
        sl.append(
            create_rectangle_filled(dx + 2 + dw / 2, dy + dh - 18, dw - 4, 32, PALETTE["paper_dark"])
        )
        sl.append(create_line(dx + 8, dy + dh - 34, dx + dw - 8, dy + dh - 34, PALETTE["folder_dark"], 2))

        # 4 кружочка на полосе
        for ry in (140, 290, 440, 590):
            sl.append(create_circle_filled(40, ry, 7, PALETTE["ink_soft"]))
            sl.append(create_circle_filled(40, ry, 3, PALETTE["shadow"]))
            sl.append(create_line(30, ry, 46, ry, PALETTE["paper_dark"], 2))

        return sl
'''
    new_content = content[:idx] + new_method + content[idx:]
    with open(r'D:\Redmi\Documents\Программирование\Питон\детектив яндекс\ui\notebook\overlay.py', 'w', encoding='utf-8') as f:
        f.write(new_content)
    print('Done')
else:
    print('Not found')