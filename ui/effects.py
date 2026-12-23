import io
import math
import random

import arcade

from data.procedural_assets import build_gunsmoke_puff_bytes


class PhysicalShell:
    """Физическое тело стреляной гильзы с гравитацией и упругим отскоком."""

    def __init__(self, x: float, y: float, floor_y: float):
        self.x = x
        self.y = y
        self.floor_y = floor_y
        self.vx = random.uniform(-140.0, -60.0)
        self.vy = random.uniform(160.0, 260.0)
        self.gravity = -780.0
        self.restitution = 0.52
        self.life = 2.4

    def update(self, dt: float) -> bool:
        self.life -= dt
        if self.life <= 0:
            return False
        self.vy += self.gravity * dt
        self.x += self.vx * dt
        self.y += self.vy * dt

        if self.y <= self.floor_y:
            self.y = self.floor_y
            self.vy = -self.vy * self.restitution
            self.vx *= 0.72
        return True

    def draw(self) -> None:
        alpha = int(min(255, max(0, (self.life / 0.6) * 255)))
        arcade.draw_lrbt_rectangle_filled(
            self.x - 6,
            self.x + 6,
            self.y - 3,
            self.y + 3,
            (205, 165, 65, alpha),
        )


class _SmokePlume:
    """Объёмный расширяющийся клуб порохового дыма с торможением в воздухе и завитками."""

    def __init__(
        self,
        tex: arcade.Texture,
        x: float,
        y: float,
        vx: float,
        vy: float,
        start_scale: float,
        grow_rate: float,
        lifetime: float,
        start_alpha: int,
        tint: tuple[int, int, int],
        drag: float = 1.9,
    ):
        self.sprite = arcade.Sprite(tex)
        self.sprite.center_x = x
        self.sprite.center_y = y
        self.sprite.scale = start_scale
        self.sprite.angle = random.uniform(0.0, 360.0)
        self.sprite.color = tint
        self.vx = vx
        self.vy = vy
        self.grow_rate = grow_rate
        self.lifetime = max(0.1, lifetime)
        self.age = 0.0
        self.start_alpha = start_alpha
        self.drag = drag
        self.spin = random.uniform(-34.0, 34.0)
        self.curl_phase = random.uniform(0.0, math.tau)
        self.curl_amp = random.uniform(12.0, 30.0)

    def update(self, dt: float) -> bool:
        self.age += dt
        if self.age >= self.lifetime:
            return False
        t = self.age / self.lifetime
        damp = math.exp(-self.drag * dt)
        self.vx *= damp
        self.vy = self.vy * damp + 22.0 * dt  # Тёплый дым мягко тянется вверх
        curl_vx = math.sin(self.age * 3.1 + self.curl_phase) * self.curl_amp

        self.sprite.center_x += (self.vx + curl_vx) * dt
        self.sprite.center_y += self.vy * dt
        self.sprite.scale = self.sprite.scale_x + self.grow_rate * dt * (1.0 - 0.35 * t)
        self.sprite.angle += self.spin * dt

        # Быстрое проявление у ствола и плавное рассеивание в конце
        fade_in = min(1.0, self.age / 0.07)
        fade_out = (1.0 - t) ** 1.45
        self.sprite.alpha = max(0, min(255, round(self.start_alpha * fade_in * fade_out)))
        return True


class _EmberSpark:
    """Раскалённая пороховая искра из ствола при выстреле."""

    def __init__(self, x: float, y: float):
        ang = random.uniform(2.35, 3.05)  # Влево-вверх от дульного среза
        spd = random.uniform(340.0, 740.0)
        self.x = x
        self.y = y
        self.px = x
        self.py = y
        self.vx = math.cos(ang) * spd
        self.vy = math.sin(ang) * spd
        self.life = random.uniform(0.14, 0.34)
        self.max_life = self.life

    def update(self, dt: float) -> bool:
        self.life -= dt
        if self.life <= 0:
            return False
        self.px, self.py = self.x, self.y
        self.vy -= 420.0 * dt
        self.vx *= math.exp(-3.2 * dt)
        self.x += self.vx * dt
        self.y += self.vy * dt
        return True

    def draw(self) -> None:
        alpha = max(0, min(255, round(255 * (self.life / self.max_life))))
        arcade.draw_line(self.px, self.py, self.x, self.y, (255, 198, 92, alpha), 2)


class FirstPersonRevolverEffect:
    """Револьвер от 1-го лица: направленная дульная вспышка, искры, многослойный объёмный пороховой дым и гильзы."""

    def __init__(
        self,
        texture: arcade.Texture | None,
        screen_w: int,
        screen_h: int,
        smoke_tex: arcade.Texture | None = None,
    ):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.base_x = screen_w - 220
        self.base_y = 215
        self.recoil_offset = 0.0
        self.shake_timer = 0.0
        self.flash_timer = 0.0
        self.after_smoke_timer = 0.0
        self.smoke_acc = 0.0
        self.time_acc = 0.0

        self.sprite_list = arcade.SpriteList()
        self.sprite = arcade.Sprite()
        if texture:
            self.sprite.texture = texture
            self.sprite.scale = 0.56
        else:
            self.sprite.texture = arcade.make_soft_square_texture(
                120, (55, 50, 48, 255), outer_alpha=255
            )
        self.sprite.center_x = self.base_x
        self.sprite.center_y = self.base_y
        self.sprite_list.append(self.sprite)

        if smoke_tex is not None:
            self.smoke_tex = smoke_tex
        else:
            try:
                self.smoke_tex = arcade.load_texture(io.BytesIO(build_gunsmoke_puff_bytes(128)))
            except Exception:
                self.smoke_tex = arcade.make_soft_circle_texture(
                    96, (224, 219, 208, 200), outer_alpha=0
                )

        self._smoke_sprites = arcade.SpriteList()
        self._plumes: list[_SmokePlume] = []
        self._sparks: list[_EmberSpark] = []
        self.shells: list[PhysicalShell] = []

    def _muzzle_pos(self) -> tuple[float, float]:
        return self.sprite.center_x - 68, self.sprite.center_y + 54

    def _spawn_blast_plume(self) -> None:
        mx, my = self._muzzle_pos()
        # 1) Направленный выброс вперёд-влево из ствола (горячий светлый дым)
        for _ in range(18):
            ang = random.uniform(2.30, 3.12)
            spd = random.uniform(130.0, 360.0)
            pl = _SmokePlume(
                self.smoke_tex,
                mx + random.uniform(-10, 10),
                my + random.uniform(-8, 10),
                math.cos(ang) * spd,
                math.sin(ang) * spd + random.uniform(20, 60),
                start_scale=random.uniform(0.32, 0.62),
                grow_rate=random.uniform(0.55, 1.05),
                lifetime=random.uniform(1.8, 3.1),
                start_alpha=random.randint(155, 210),
                tint=random.choice([(236, 224, 198), (218, 214, 205), (196, 194, 188)]),
                drag=2.3,
            )
            self._plumes.append(pl)
            self._smoke_sprites.append(pl.sprite)

        # 2) Боковой прорыв пороховых газов из зазора барабана Нагана
        bx, by = self.sprite.center_x - 24, self.sprite.center_y + 30
        for _ in range(8):
            pl = _SmokePlume(
                self.smoke_tex,
                bx + random.uniform(-6, 6),
                by + random.uniform(-6, 6),
                random.uniform(-65.0, 45.0),
                random.uniform(45.0, 125.0),
                start_scale=random.uniform(0.24, 0.44),
                grow_rate=random.uniform(0.45, 0.80),
                lifetime=random.uniform(1.6, 2.6),
                start_alpha=random.randint(125, 175),
                tint=(205, 202, 196),
                drag=1.7,
            )
            self._plumes.append(pl)
            self._smoke_sprites.append(pl.sprite)

        # 3) Искры выстрела
        for _ in range(16):
            self._sparks.append(_EmberSpark(mx, my))

    def _spawn_barrel_wisp(self, count: int = 2) -> None:
        mx, my = self._muzzle_pos()
        for _ in range(count):
            pl = _SmokePlume(
                self.smoke_tex,
                mx + random.uniform(-5, 5),
                my + random.uniform(-4, 6),
                random.uniform(-24.0, 18.0),
                random.uniform(38.0, 74.0),
                start_scale=random.uniform(0.20, 0.34),
                grow_rate=random.uniform(0.28, 0.52),
                lifetime=random.uniform(1.7, 2.5),
                start_alpha=random.randint(85, 130),
                tint=(214, 212, 206),
                drag=0.85,
            )
            self._plumes.append(pl)
            self._smoke_sprites.append(pl.sprite)

    def trigger_shot(self) -> None:
        self.recoil_offset = 48.0
        self.shake_timer = 0.42
        self.flash_timer = 0.095
        self.after_smoke_timer = 3.6
        self.smoke_acc = 0.0

        self.shells.append(
            PhysicalShell(self.sprite.center_x + 15, self.sprite.center_y + 20, floor_y=165.0)
        )
        self._spawn_blast_plume()

    def update(self, dt: float) -> None:
        self.time_acc += dt
        tremor_x = math.sin(self.time_acc * 34.0) * 2.5 + math.cos(self.time_acc * 51.0) * 1.5
        tremor_y = math.cos(self.time_acc * 29.0) * 2.1

        if self.recoil_offset > 0:
            self.recoil_offset = max(0.0, self.recoil_offset - 165.0 * dt)
        if self.shake_timer > 0:
            self.shake_timer = max(0.0, self.shake_timer - dt)
        if self.flash_timer > 0:
            self.flash_timer = max(0.0, self.flash_timer - dt)

        self.sprite.center_x = self.base_x + tremor_x + self.recoil_offset * 0.4
        self.sprite.center_y = self.base_y + tremor_y + self.recoil_offset
        self.sprite.angle = -12.0 - self.recoil_offset * 0.65

        if self.after_smoke_timer > 0:
            self.after_smoke_timer = max(0.0, self.after_smoke_timer - dt)
            self.smoke_acc += dt
            if self.smoke_acc >= 0.09:
                self.smoke_acc = 0.0
                self._spawn_barrel_wisp(count=2)

        alive_plumes: list[_SmokePlume] = []
        for pl in self._plumes:
            if pl.update(dt):
                alive_plumes.append(pl)
            else:
                pl.sprite.remove_from_sprite_lists()
        self._plumes = alive_plumes

        self._sparks = [sp for sp in self._sparks if sp.update(dt)]
        self.shells = [sh for sh in self.shells if sh.update(dt)]

    def draw(self, active: bool) -> None:
        if self.flash_timer > 0:
            frac = min(1.0, self.flash_timer / 0.095)
            arcade.draw_lrbt_rectangle_filled(
                0, self.screen_w, 0, self.screen_h, (255, 220, 145, round(72 * frac))
            )
            mx, my = self._muzzle_pos()
            # Направленный факел дульной вспышки
            outer_pts = [
                (mx + 6, my + 8),
                (mx - 145 * frac, my + 78 * frac),
                (mx - 175 * frac, my + 34 * frac),
                (mx - 120 * frac, my - 12 * frac),
            ]
            inner_pts = [
                (mx + 2, my + 4),
                (mx - 88 * frac, my + 48 * frac),
                (mx - 102 * frac, my + 20 * frac),
                (mx - 72 * frac, my - 4 * frac),
            ]
            arcade.draw_polygon_filled(outer_pts, (255, 168, 56, round(200 * frac)))
            arcade.draw_polygon_filled(inner_pts, (255, 246, 210, round(240 * frac)))

        if active:
            self.sprite_list.draw()
        for sh in self.shells:
            sh.draw()
        self._smoke_sprites.draw()
        for sp in self._sparks:
            sp.draw()
