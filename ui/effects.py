import math
import random
import arcade
from arcade.particles import Emitter, EmitBurst, FadeParticle


class PhysicalShell:
    """Физическое тело стреляной гильзы с гравитацией и упругим отскоком"""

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
            self.x - 6, self.x + 6, self.y - 3, self.y + 3,
            (205, 165, 65, alpha),
        )


class FirstPersonRevolverEffect:
    """Револьвер от 1-го лица: дрожь руки, отдача, плотный пороховой дым (Emitter) и физика гильз"""

    def __init__(self, texture: arcade.Texture | None, screen_w: int, screen_h: int):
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
            self.sprite.texture = arcade.make_soft_square_texture(120, (55, 50, 48, 255), outer_alpha=255)
        self.sprite.center_x = self.base_x
        self.sprite.center_y = self.base_y
        self.sprite_list.append(self.sprite)

        self.smoke_tex = arcade.make_soft_circle_texture(64, (225, 220, 210, 220), outer_alpha=0)
        self.emitters: list[Emitter] = []
        self.shells: list[PhysicalShell] = []

    def _spawn_smoke_burst(self, count: int, speed_scale: float = 1.0, life: float = 2.2) -> None:
        muzzle_x = self.sprite.center_x - 65
        muzzle_y = self.sprite.center_y + 52
        emitter = Emitter(
            center_xy=(muzzle_x, muzzle_y),
            emit_controller=EmitBurst(count),
            particle_factory=lambda _e: FadeParticle(
                filename_or_texture=self.smoke_tex,
                change_xy=(random.uniform(-65, 35) * speed_scale, random.uniform(45, 145) * speed_scale),
                lifetime=random.uniform(life * 0.7, life * 1.25),
                scale=random.uniform(0.75, 1.65),
                start_alpha=225,
                end_alpha=0,
            ),
        )
        self.emitters.append(emitter)

    def trigger_shot(self) -> None:
        self.recoil_offset = 48.0
        self.shake_timer = 0.42
        self.flash_timer = 0.09
        self.after_smoke_timer = 3.2

        self.shells.append(PhysicalShell(self.sprite.center_x + 15, self.sprite.center_y + 20, floor_y=165.0))
        self._spawn_smoke_burst(45, speed_scale=1.0, life=2.4)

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
            if self.smoke_acc >= 0.14:
                self.smoke_acc = 0.0
                self._spawn_smoke_burst(4, speed_scale=0.45, life=1.6)

        for em in list(self.emitters):
            em.update(dt)
            if em.can_reap():
                self.emitters.remove(em)

        self.shells = [sh for sh in self.shells if sh.update(dt)]

    def draw(self, active: bool) -> None:
        if self.flash_timer > 0:
            arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (255, 225, 150, 95))
        if active:
            self.sprite_list.draw()
        for sh in self.shells:
            sh.draw()
        for em in self.emitters:
            em.draw()
