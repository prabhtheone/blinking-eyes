#!/usr/bin/env python3
"""
One Flower — a single, near-photographic rose rendered in real time.

Everything is procedural Pygame: no image assets.  Each petal is its own
supersampled sprite with a ruffled outline, a base-to-tip colour gradient,
side shading (light falls from the upper left), a soft inner shadow, a
centre highlight, fanning veins and fine speckle.  Petals are layered
back-to-front with drop shadows, outer petals drooping open, inner petals
winding into the spiral heart of a rose.  A tapered stem with thorns and
two veined leaves with dew drops complete the plant, lit by a soft
spotlight against a dark bokeh background.

Controls
    ESC    exit
    SPACE  pause / resume
    R      replay the bloom
    F      toggle fullscreen
    S      save a screenshot to ./screenshots/
    B      toggle bloom post-process

Run
    python3 flowers.py              # fullscreen
    python3 flowers.py --windowed   # 1280x900 window

Only dependency: pygame (pygame-ce works too).
"""

from __future__ import annotations

import argparse
import math
import os
import random
import sys
import time
from dataclasses import dataclass, field

import pygame

Color = tuple[int, int, int]

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else hi if v > hi else v


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def smoothstep(t: float) -> float:
    t = clamp(t)
    return t * t * (3 - 2 * t)


def ease_out_cubic(t: float) -> float:
    t = clamp(t)
    return 1 - (1 - t) ** 3


def mix(c1: Color, c2: Color, t: float) -> Color:
    t = clamp(t)
    return tuple(int(lerp(c1[i], c2[i], t)) for i in range(3))  # type: ignore[return-value]


def shade(c: Color, f: float) -> Color:
    return tuple(max(0, min(255, int(v * f))) for v in c)  # type: ignore[return-value]


# Rose palette: deep crimson heart to velvet red rim, lit warm from upper left.
PETAL_DEEP: Color = (78, 5, 24)
PETAL_BASE: Color = (110, 8, 33)
PETAL_MID: Color = (156, 20, 50)
PETAL_TIP: Color = (194, 44, 72)
PETAL_RIM: Color = (240, 122, 148)
LEAF_DEEP: Color = (10, 44, 24)
LEAF_MID: Color = (16, 62, 33)
LEAF_LIGHT: Color = (36, 100, 55)
STEM_DEEP: Color = (16, 56, 30)
STEM_LIGHT: Color = (58, 128, 70)


# ---------------------------------------------------------------------------
# Petal sprite: the heart of the realism
# ---------------------------------------------------------------------------


def petal_outline(length: float, width: float, rng: random.Random, ruffle: float):
    """Petal outline, base at origin, tip at (0, -length), ruffled rim."""
    steps = 26
    right = []
    phase = rng.uniform(0, math.tau)
    for i in range(steps + 1):
        u = i / steps
        # Width profile: narrow foot, broad shoulder, rounded rolled tip.
        profile = math.sin(math.pi * (0.06 + 0.86 * u)) ** 0.78
        profile *= 1 - 0.35 * smoothstep((u - 0.86) / 0.14)
        x = width * 0.5 * profile
        y = -length * u
        if u > 0.72:  # ruffle only near the rim
            x += math.sin(phase + u * 22.0) * width * ruffle * (u - 0.72) / 0.28
            y += math.cos(phase * 1.3 + u * 19.0) * length * ruffle * 0.7 * (u - 0.72) / 0.28
        right.append((x, y))
    left = [(-x, y) for x, y in reversed(right)]
    return right + left


def make_petal_sprite(
    length: float,
    width: float,
    rng: random.Random,
    light: float = 1.0,
    curl: float = 0.0,
) -> tuple[pygame.Surface, tuple[float, float]]:
    """One shaded petal pointing up. Returns (sprite, base anchor px)."""
    ss = 2  # supersample, then downscale for smooth edges
    L, W = length * ss, width * ss
    pad = int(0.16 * W) + 4
    surf = pygame.Surface((int(W) + pad * 2, int(L) + pad * 2), pygame.SRCALPHA)
    anchor = (surf.get_width() / 2, surf.get_height() - pad)
    outline = petal_outline(L, W, rng, ruffle=0.035)

    def place(pts, scale_x=1.0, scale_y=1.0, dx=0.0):
        return [
            (anchor[0] + x * scale_x + dx, anchor[1] + y * scale_y - curl * L * (abs(y) / L) ** 2)
            for x, y in pts
        ]

    # Gradient body: horizontal strips coloured base->tip, with light
    # falling from the left flank and a soft sheen near the spine.
    row_step = 4
    cols = 14
    asym = rng.uniform(-0.10, 0.10) * W
    for iy in range(0, int(L), row_step):
        u = 1.0 - iy / L                      # 0 at foot, 1 at tip
        profile = math.sin(math.pi * (0.06 + 0.86 * u)) ** 0.78
        profile *= 1 - 0.35 * smoothstep((u - 0.86) / 0.14)
        half = W * 0.5 * profile
        if half < 1:
            continue
        y = anchor[1] - L + iy
        bend = curl * L * u * u + asym * math.sin(math.pi * u)
        if u < 0.5:
            row_color = mix(PETAL_BASE, PETAL_MID, u / 0.5)
        else:
            row_color = mix(PETAL_MID, PETAL_TIP, (u - 0.5) / 0.5)
        for c in range(cols):
            fx = c / (cols - 1)               # 0 left edge, 1 right edge
            x0 = anchor[0] - half + 2 * half * fx + bend
            side_light = 1.04 - 0.36 * fx     # lit left, shadowed right
            sheen = 0.08 * math.exp(-((fx - 0.42) ** 2) / 0.02)
            foot_shadow = 0.55 + 0.45 * smoothstep(u / 0.35)
            color = shade(row_color, light * side_light * foot_shadow + sheen)
            pygame.draw.rect(
                surf, color,
                (x0, y, 2 * half / cols + 1.5, row_step + 1),
            )

    # All translucent detail goes on an overlay: pygame.draw replaces alpha
    # instead of blending, which would punch holes in the petal.
    overlay = pygame.Surface(surf.get_size(), pygame.SRCALPHA)

    # Inner shadow pooling at the foot of the petal.
    for i in range(9, 0, -1):
        r = W * 0.34 * i / 9
        alpha = int(15 * (1 - i / 10))
        pygame.draw.ellipse(
            overlay, (30, 0, 12, alpha),
            (anchor[0] - r, anchor[1] - r * 0.9, r * 2, r * 1.5),
        )

    # Fanning veins, darker than the body, curving toward the rim.
    for k in range(-2, 3):
        if k == 0:
            continue
        pts = []
        for i in range(13):
            u = i / 12
            spread = math.sin(math.pi * (0.10 + 0.80 * u)) ** 0.8
            x = anchor[0] + k * W * 0.115 * spread + k * W * 0.02 * u
            y = anchor[1] - L * (0.06 + 0.86 * u)
            pts.append((x, y))
        pygame.draw.lines(
            overlay, (*shade(PETAL_DEEP, light), 16), False, pts, max(1, int(ss * 0.9))
        )

    # Fine speckle for a velvet, organic surface.
    for _ in range(int(L * W / 3200)):
        u = rng.random() ** 0.7
        spread = math.sin(math.pi * (0.06 + 0.86 * u)) ** 0.78
        x = anchor[0] + rng.uniform(-1, 1) * W * 0.44 * spread
        y = anchor[1] - L * u
        alpha = rng.randint(10, 40)
        col = (255, 200, 210) if rng.random() < 0.5 else (70, 4, 24)
        pygame.draw.circle(overlay, (*col, alpha), (x, y), rng.uniform(0.7, 1.9) * ss * 0.6)

    surf.blit(overlay, (0, 0))

    final = pygame.transform.smoothscale(
        surf, (surf.get_width() // ss, surf.get_height() // ss)
    )
    return final, (anchor[0] / ss, anchor[1] / ss)


def make_shadow_sprite(sprite: pygame.Surface) -> pygame.Surface:
    """Soft dark silhouette of a sprite, for petal drop shadows."""
    mask = pygame.mask.from_surface(sprite)
    shadow = mask.to_surface(setcolor=(8, 0, 6, 120), unsetcolor=(0, 0, 0, 0))
    small = pygame.transform.smoothscale(
        shadow, (max(1, shadow.get_width() // 3), max(1, shadow.get_height() // 3))
    )
    return pygame.transform.smoothscale(small, shadow.get_size())


# ---------------------------------------------------------------------------
# Leaf sprite
# ---------------------------------------------------------------------------


def make_leaf_sprite(length: float, rng: random.Random):
    """Veined leaf pointing right; anchor at its left-centre base."""
    ss = 3
    L, W = length * ss, length * 0.46 * ss
    pad = int(0.1 * W) + 4
    surf = pygame.Surface((int(L) + pad * 2, int(W) + pad * 2), pygame.SRCALPHA)
    anchor = (pad, surf.get_height() / 2)

    def outline(scale=1.0):
        pts = []
        steps = 30
        for i in range(steps + 1):
            u = i / steps
            profile = math.sin(math.pi * (0.05 + 0.90 * u)) ** 0.85
            profile *= 1 - 0.55 * smoothstep((u - 0.88) / 0.12)
            serration = 1 + 0.045 * math.sin(u * 90.0)  # toothed edge
            x = anchor[0] + L * scale * u
            y = anchor[1] - W * 0.5 * scale * profile * serration + L * 0.10 * u * u
            pts.append((x, y))
        for i in range(steps, -1, -1):
            u = i / steps
            profile = math.sin(math.pi * (0.05 + 0.90 * u)) ** 0.85
            profile *= 1 - 0.55 * smoothstep((u - 0.88) / 0.12)
            serration = 1 + 0.045 * math.sin(u * 90.0 + 1.5)
            x = anchor[0] + L * scale * u
            y = anchor[1] + W * 0.5 * scale * profile * serration + L * 0.10 * u * u
            pts.append((x, y))
        return pts

    for i in range(22):
        u = i / 21
        color = mix(LEAF_LIGHT, LEAF_DEEP, u ** 0.8)
        pygame.draw.polygon(surf, color, outline(1.0 - u * 0.82))
    # Shadowed lower half, lit upper half.
    lower = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    pygame.draw.polygon(
        lower, (0, 20, 8, 80),
        [(anchor[0], anchor[1])] + [p for p in outline() if p[1] >= anchor[1] - 1],
    )
    surf.blit(lower, (0, 0))

    # Translucent detail on an overlay (draw replaces alpha, blit blends).
    overlay = pygame.Surface(surf.get_size(), pygame.SRCALPHA)
    # Midrib and branching veins.
    midrib = [
        (anchor[0] + L * u, anchor[1] + L * 0.10 * u * u) for u in
        [i / 20 for i in range(21)]
    ]
    pygame.draw.lines(overlay, (*shade(LEAF_LIGHT, 1.25), 210), False, midrib, max(1, int(1.6 * ss)))
    for k in range(1, 9):
        u = k / 9.5
        bx, by = anchor[0] + L * u, anchor[1] + L * 0.10 * u * u
        reach = W * 0.40 * math.sin(math.pi * (0.08 + 0.84 * u))
        for side in (-1, 1):
            pts = [
                (bx + L * 0.16 * (i / 8), by + side * reach * (i / 8) ** 0.8)
                for i in range(9)
            ]
            pygame.draw.lines(
                overlay, (*shade(LEAF_LIGHT, 1.1), 120), False, pts, max(1, ss)
            )
    # Dew drops: dark bead, bright specular dot.
    for _ in range(7):
        u = rng.uniform(0.2, 0.9)
        x = anchor[0] + L * u
        y = anchor[1] + rng.uniform(-0.3, 0.3) * W * math.sin(math.pi * u) + L * 0.10 * u * u
        r = rng.uniform(2.2, 4.6) * ss * 0.7
        pygame.draw.circle(overlay, (16, 40, 30, 120), (x, y + r * 0.25), r)
        pygame.draw.circle(overlay, (215, 240, 255, 165), (x, y), r * 0.82)
        pygame.draw.circle(overlay, (255, 255, 255, 235), (x - r * 0.3, y - r * 0.35), r * 0.28)

    surf.blit(overlay, (0, 0))
    final = pygame.transform.smoothscale(
        surf, (surf.get_width() // ss, surf.get_height() // ss)
    )
    return final, (anchor[0] / ss, anchor[1] / ss)


# ---------------------------------------------------------------------------
# The rose
# ---------------------------------------------------------------------------


@dataclass
class Petal:
    sprite: pygame.Surface
    shadow: pygame.Surface
    anchor: tuple[float, float]
    angle: float            # final direction, degrees clockwise from up
    base_offset: float      # distance of petal foot from head centre, px
    delay: float
    duration: float
    sway_phase: float


@dataclass
class Rose:
    seed: int = 11
    petals: list[Petal] = field(default_factory=list)
    sepals: list[tuple[pygame.Surface, tuple[float, float], float]] = field(default_factory=list)
    leaves: list[tuple[pygame.Surface, tuple[float, float], float, float]] = field(default_factory=list)
    size: float = 0.0       # outer petal length in px at current resolution
    _cache: dict[tuple[int, int, int], pygame.Surface] = field(default_factory=dict)

    def build(self, unit: float) -> None:
        rng = random.Random(self.seed)
        self.size = unit * 0.265
        self.petals = []
        self._cache = {}
        # (count, length, width, base offset, light, delay) — outer to inner.
        layers = [
            (8, 1.00, 0.86, 0.30, 0.76, 1.55),
            (9, 0.88, 0.80, 0.24, 0.92, 2.05),
            (9, 0.74, 0.72, 0.18, 1.00, 2.55),
            (8, 0.58, 0.62, 0.12, 1.05, 3.05),
            (7, 0.43, 0.52, 0.07, 1.08, 3.50),
        ]
        for li, (count, len_s, wid_s, offset, light, delay) in enumerate(layers):
            phase = rng.uniform(0, 360)
            for i in range(count):
                angle = phase + 360.0 * i / count + rng.uniform(-7, 7)
                sprite, anchor = make_petal_sprite(
                    self.size * len_s * rng.uniform(0.94, 1.06),
                    self.size * wid_s * rng.uniform(0.92, 1.08),
                    rng, light=light * rng.uniform(0.94, 1.05),
                    curl=0.05 + li * 0.02,
                )
                self.petals.append(Petal(
                    sprite=sprite,
                    shadow=make_shadow_sprite(sprite),
                    anchor=anchor,
                    angle=angle,
                    base_offset=self.size * offset,
                    delay=delay + rng.uniform(0, 0.35),
                    duration=2.3,
                    sway_phase=rng.uniform(0, math.tau),
                ))
        # Spiral heart: small curled petals wound by the golden angle.
        for i in range(13):
            u = i / 12
            sprite, anchor = make_petal_sprite(
                self.size * lerp(0.34, 0.13, u),
                self.size * lerp(0.40, 0.20, u),
                rng, light=lerp(1.02, 0.88, u), curl=0.16,
            )
            self.petals.append(Petal(
                sprite=sprite,
                shadow=make_shadow_sprite(sprite),
                anchor=anchor,
                angle=i * 137.5 + rng.uniform(-6, 6),
                base_offset=self.size * lerp(0.05, 0.008, u),
                delay=3.8 + u * 0.7,
                duration=1.9,
                sway_phase=rng.uniform(0, math.tau),
            ))
        # Sepals peeking out behind the bloom.
        self.sepals = []
        for angle in (118, 152, 186, 220, 254):
            sprite, anchor = make_leaf_sprite(self.size * rng.uniform(0.52, 0.66), rng)
            self.sepals.append((sprite, anchor, angle + rng.uniform(-6, 6)))
        # Two big leaves on the stem: (sprite, anchor, stem t, side)
        self.leaves = []
        for t_frac, side, scale in ((0.34, -1, 0.92), (0.48, 1, 0.80)):
            sprite, anchor = make_leaf_sprite(self.size * scale, rng)
            if side < 0:
                sprite = pygame.transform.flip(sprite, True, False)
                anchor = (sprite.get_width() - anchor[0], anchor[1])
            self.leaves.append((sprite, anchor, t_frac, side))

    # -- transform with caching ----------------------------------------------
    def _transformed(self, petal: Petal, sprite: pygame.Surface,
                     angle: float, scale: float) -> pygame.Surface:
        key = (id(sprite), round(angle / 2), round(scale * 50))
        img = self._cache.get(key)
        if img is None:
            if len(self._cache) > 600:
                self._cache.clear()
            img = pygame.transform.rotozoom(
                sprite, -round(angle / 2) * 2, max(0.02, round(scale * 50) / 50)
            )
            self._cache[key] = img
        return img

    @staticmethod
    def _blit_anchored(screen, img, sprite, anchor, pos, angle, scale):
        cx = anchor[0] - sprite.get_width() / 2
        cy = anchor[1] - sprite.get_height() / 2
        a = math.radians(angle)
        rx = (cx * math.cos(a) - cy * math.sin(a)) * scale
        ry = (cx * math.sin(a) + cy * math.cos(a)) * scale
        rect = img.get_rect(center=(pos[0] - rx, pos[1] - ry))
        screen.blit(img, rect)

    # -- drawing ---------------------------------------------------------------
    def draw(self, screen: pygame.Surface, t: float) -> None:
        width, height = screen.get_size()
        unit = min(width, height)
        if abs(self.size - unit * 0.265) > 2:
            self.build(unit)
        wind = 0.62 * math.sin(t * 0.45) + 0.38 * math.sin(t * 1.31 + 1.7)
        growth = smoothstep(t / 2.3)
        sway_x = (wind * 0.012 + math.sin(t * 0.9) * 0.005) * unit * growth
        sway_angle = wind * 1.6 + math.sin(t * 0.9) * 0.8

        head = (width * 0.52 + sway_x, height * 0.42)
        base = (width * 0.46, height * 1.01)
        neck = (head[0], head[1] + self.size * 0.30)
        stem_top = (lerp(base[0], neck[0], growth), lerp(base[1], neck[1], growth))

        self._draw_stem(screen, base, stem_top, head, growth, wind, t)
        if growth < 0.55:
            return

        # Sepals behind the head.
        sepal_open = smoothstep((t - 1.2) / 1.6)
        for sprite, anchor, angle in self.sepals:
            scale = ease_out_cubic(sepal_open)
            if scale <= 0.02:
                continue
            img = pygame.transform.rotozoom(sprite, -(angle - 90) + sway_angle, scale)
            # Leaf sprite points right; rotate its anchor accordingly.
            cx = anchor[0] - sprite.get_width() / 2
            cy = anchor[1] - sprite.get_height() / 2
            a = math.radians(angle - 90 - sway_angle)
            rx = (cx * math.cos(a) - cy * math.sin(a)) * scale
            ry = (cx * math.sin(a) + cy * math.cos(a)) * scale
            pos = (head[0], head[1] + self.size * 0.16)
            screen.blit(img, img.get_rect(center=(pos[0] - rx, pos[1] - ry)))

        # Petals, outer layer first so inner layers overlap them.
        for petal in self.petals:
            open_t = ease_out_cubic((t - petal.delay) / petal.duration)
            if open_t <= 0.001:
                continue
            scale = lerp(0.22, 1.0, open_t)
            angle = lerp(petal.angle * 0.45, petal.angle, open_t)
            angle += sway_angle + math.sin(t * 1.2 + petal.sway_phase) * 0.7 * open_t
            offset = petal.base_offset * lerp(0.25, 1.0, open_t)
            a = math.radians(angle)
            pos = (head[0] + math.sin(a) * offset, head[1] - math.cos(a) * offset)
            shadow_img = self._transformed(petal, petal.shadow, angle, scale)
            shadow_img.set_alpha(int(150 * open_t))
            self._blit_anchored(
                screen, shadow_img, petal.shadow, petal.anchor,
                (pos[0] + self.size * 0.028, pos[1] + self.size * 0.042),
                angle, scale,
            )
            img = self._transformed(petal, petal.sprite, angle, scale)
            self._blit_anchored(screen, img, petal.sprite, petal.anchor, pos, angle, scale)

    def _draw_stem(self, screen, base, top, head, growth, wind, t) -> None:
        if growth <= 0.001:
            return
        unit = self.size / 0.265
        # Quadratic bezier stem with a gentle S-curve.
        ctrl = (
            lerp(base[0], top[0], 0.4) - unit * 0.045,
            lerp(base[1], top[1], 0.5),
        )

        def point(u):
            return (
                (1 - u) ** 2 * base[0] + 2 * (1 - u) * u * ctrl[0] + u * u * top[0],
                (1 - u) ** 2 * base[1] + 2 * (1 - u) * u * ctrl[1] + u * u * top[1],
            )

        segments = 34
        points = [point(i / segments) for i in range(segments + 1)]
        for i in range(segments):
            u = i / segments
            wdt = max(2, int(unit * 0.020 * (1 - u * 0.55)))
            color = mix(STEM_DEEP, STEM_LIGHT, u * 0.8)
            pygame.draw.line(screen, color, points[i], points[i + 1], wdt)
        # Lit edge on the left, shadow edge on the right.
        for dx, color in ((-unit * 0.004, shade(STEM_LIGHT, 1.2)),
                          (unit * 0.004, shade(STEM_DEEP, 0.8))):
            pygame.draw.lines(
                screen, color, False,
                [(x + dx, y) for x, y in points], max(1, int(unit * 0.0035)),
            )
        # Thorns.
        for u, side in ((0.30, 1), (0.46, -1), (0.62, 1), (0.78, -1)):
            if growth < u + 0.12:
                continue
            x, y = point(u)
            size = unit * 0.030 * (1 - u * 0.4)
            tip = (x + side * size, y + size * 0.55)
            pygame.draw.polygon(
                screen, (122, 74, 52),
                [(x, y - size * 0.32), (x, y + size * 0.32), tip],
            )
            pygame.draw.line(screen, (196, 140, 96), (x, y - size * 0.3), tip, 1)
        # Leaves.
        leaf_growth = smoothstep((growth - 0.35) / 0.5)
        if leaf_growth <= 0.01:
            return
        for sprite, anchor, t_frac, side in self.leaves:
            pos = point(t_frac)
            droop = 24 * side - wind * 3 * side
            scale = ease_out_cubic(leaf_growth)
            img = pygame.transform.rotozoom(sprite, -droop, scale)
            cx = anchor[0] - sprite.get_width() / 2
            cy = anchor[1] - sprite.get_height() / 2
            a = math.radians(droop)
            rx = (cx * math.cos(a) - cy * math.sin(a)) * scale
            ry = (cx * math.sin(a) + cy * math.cos(a)) * scale
            screen.blit(img, img.get_rect(center=(pos[0] - rx, pos[1] - ry)))


# ---------------------------------------------------------------------------
# Scene: background, pollen, bloom
# ---------------------------------------------------------------------------


def make_glow(radius: int, color: Color, strength: float = 0.34) -> pygame.Surface:
    surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    for i in range(radius, 0, -2):
        intensity = strength * (1 - i / radius) ** 2.2
        rgb = tuple(int(c * intensity) for c in color)
        pygame.draw.circle(surf, (*rgb, 255), (radius, radius), i)
    return surf


class Scene:
    def __init__(self, seed: int = 11) -> None:
        self.rose = Rose(seed)
        rng = random.Random(seed + 5)
        self.pollen = [
            (rng.random(), rng.random(), rng.uniform(1.0, 2.6),
             rng.uniform(0.006, 0.02), rng.uniform(0, math.tau))
            for _ in range(46)
        ]
        self._bg: pygame.Surface | None = None
        self._bg_size: tuple[int, int] | None = None
        self._glow = make_glow(64, (255, 214, 170))
        self._pollen_cache = {
            size: pygame.transform.smoothscale(self._glow, (size, size))
            for size in range(4, 30, 2)
        }

    def background(self, width: int, height: int) -> pygame.Surface:
        if self._bg is not None and self._bg_size == (width, height):
            return self._bg
        surf = pygame.Surface((width, height))
        for y in range(height):
            u = y / max(1, height - 1)
            color = mix((7, 9, 20), (2, 3, 7), u)
            pygame.draw.line(surf, color, (0, y), (width, y))
        # Spotlight halo behind the bloom.
        halo = pygame.transform.smoothscale(
            make_glow(160, (255, 196, 170), 0.20),
            (int(width * 0.95), int(height * 0.95)),
        )
        halo.set_alpha(140)
        surf.blit(
            halo, (width * 0.52 - width * 0.475, height * 0.40 - height * 0.475),
            special_flags=pygame.BLEND_ADD,
        )
        # Out-of-focus bokeh.
        rng = random.Random(42)
        for _ in range(26):
            r = rng.randint(14, 64)
            color = rng.choice([(255, 190, 170), (170, 190, 255), (255, 220, 180)])
            blob = pygame.transform.smoothscale(make_glow(64, color, 0.16), (r * 2, r * 2))
            blob.set_alpha(rng.randint(40, 110))
            surf.blit(
                blob, (rng.random() * width - r, rng.random() * height * 0.85 - r),
                special_flags=pygame.BLEND_ADD,
            )
        # Ground shadow pool.
        pool = pygame.transform.smoothscale(
            make_glow(128, (90, 130, 110), 0.22),
            (int(width * 0.62), int(height * 0.16)),
        )
        pool.set_alpha(130)
        surf.blit(pool, (width * 0.20, height * 0.90), special_flags=pygame.BLEND_ADD)
        # Vignette.
        vignette = pygame.Surface((width, height), pygame.SRCALPHA)
        for i in range(24):
            alpha = int(7 * (1 - i / 24))
            rect = pygame.Rect(
                -width * 0.22 + i * width * 0.011,
                -height * 0.22 + i * height * 0.011,
                width * 1.44 - i * width * 0.022,
                height * 1.44 - i * height * 0.022,
            )
            pygame.draw.ellipse(vignette, (0, 0, 0, alpha), rect, width=max(2, width // 80))
        surf.blit(vignette, (0, 0))
        self._bg, self._bg_size = surf, (width, height)
        return surf

    def draw(self, screen: pygame.Surface, t: float, dt: float) -> None:
        width, height = screen.get_size()
        screen.blit(self.background(width, height), (0, 0))
        self.rose.draw(screen, t)
        # Drifting pollen motes in the light.
        wind = 0.62 * math.sin(t * 0.45) + 0.38 * math.sin(t * 1.31 + 1.7)
        updated = []
        for x, y, r, speed, phase in self.pollen:
            y -= speed * dt
            x += (wind * 0.008 + math.sin(t + phase) * 0.004) * dt
            if y < -0.03:
                y, x = 1.03, random.random()
            if x < -0.03:
                x = 1.03
            elif x > 1.03:
                x = -0.03
            updated.append((x, y, r, speed, phase))
            px = x * width + math.sin(t * 1.6 + phase) * 8
            py = y * height + math.cos(t * 1.25 + phase) * 6
            twinkle = 0.5 + 0.5 * math.sin(t * 2.4 + phase * 3)
            size = max(4, min(28, int(r * 8 * twinkle) + 4))
            size -= size % 2
            sprite = self._pollen_cache[size]
            sprite.set_alpha(int(130 * twinkle))
            screen.blit(sprite, (px - size / 2, py - size / 2),
                        special_flags=pygame.BLEND_ADD)
            pygame.draw.circle(screen, (255, 232, 196), (px, py), max(0.8, r * 0.5 * twinkle))
        self.pollen = updated


def apply_bloom(screen: pygame.Surface, small: pygame.Surface) -> None:
    pygame.transform.scale(screen, small.get_size(), small)
    blurred = pygame.transform.smoothscale(small, screen.get_size())
    blurred.set_alpha(15)
    screen.blit(blurred, (0, 0), special_flags=pygame.BLEND_ADD)


def save_screenshot(screen: pygame.Surface, path: str | None = None) -> str:
    if path is None:
        os.makedirs("screenshots", exist_ok=True)
        path = os.path.join("screenshots", time.strftime("one-flower-%Y%m%d-%H%M%S.png"))
    pygame.image.save(screen, path)
    return path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="One Flower — a procedural rose")
    parser.add_argument("--windowed", action="store_true")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=900)
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--no-bloom", action="store_true")
    parser.add_argument("--screenshot-at", type=float, default=None)
    parser.add_argument("--screenshot-path", default="one-flower.png")
    parser.add_argument("--benchmark-frames", type=int, default=0)
    args = parser.parse_args(argv)

    pygame.init()
    pygame.display.set_caption("One Flower")
    test_mode = args.screenshot_at is not None or bool(args.benchmark_frames)
    fullscreen = not args.windowed and not test_mode
    if fullscreen:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    else:
        screen = pygame.display.set_mode((args.width, args.height), pygame.RESIZABLE)
    clock = pygame.time.Clock()

    seed = args.seed
    scene = Scene(seed)
    # Build sprites up front so the first visible frame is already complete
    # (and benchmarks measure rendering, not one-time sprite generation).
    scene.rose.build(min(screen.get_size()))
    scene.background(screen.get_width(), screen.get_height())
    sim_time = 9.0 if args.benchmark_frames else 0.0
    paused = False
    bloom_on = not args.no_bloom
    frames = 0
    frame_times: list[float] = []
    small = pygame.Surface((max(1, screen.get_width() // 4), max(1, screen.get_height() // 4)))

    def refresh_small():
        return pygame.Surface(
            (max(1, screen.get_width() // 4), max(1, screen.get_height() // 4))
        )

    running = True
    while running:
        frame_start = time.perf_counter()
        dt = 1 / 60 if test_mode else min(clock.tick(60) / 1000.0, 0.05)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.VIDEORESIZE:
                small = refresh_small()
                scene.rose.size = 0  # rebuild sprites at the new size
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_SPACE:
                    paused = not paused
                elif event.key == pygame.K_r:
                    seed += 1
                    scene = Scene(seed)
                    sim_time = 0.0
                    paused = False
                elif event.key == pygame.K_f:
                    fullscreen = not fullscreen
                    screen = pygame.display.set_mode(
                        (0, 0) if fullscreen else (args.width, args.height),
                        pygame.FULLSCREEN if fullscreen else pygame.RESIZABLE,
                    )
                    small = refresh_small()
                    scene.rose.size = 0
                elif event.key == pygame.K_s:
                    print(f"Screenshot saved to {save_screenshot(screen)}")
                elif event.key == pygame.K_b:
                    bloom_on = not bloom_on

        if not paused:
            sim_time += dt
            scene.draw(screen, sim_time, dt)
            if bloom_on:
                apply_bloom(screen, small)
        pygame.display.flip()
        frames += 1
        frame_times.append(time.perf_counter() - frame_start)

        if bloom_on and len(frame_times) == 600:
            if sum(frame_times[-240:]) / 240 > 0.020:
                bloom_on = False
                print("Bloom disabled to protect frame rate.")
        if args.screenshot_at is not None and sim_time >= args.screenshot_at:
            save_screenshot(screen, args.screenshot_path)
            print(f"Screenshot saved to {args.screenshot_path}")
            running = False
        if args.benchmark_frames and frames >= args.benchmark_frames:
            avg = sum(frame_times) / len(frame_times)
            print(
                f"Benchmark: {frames} frames at {screen.get_width()}x"
                f"{screen.get_height()}, avg frame {avg * 1000:.2f} ms "
                f"({1 / avg:.1f} FPS uncapped)"
            )
            running = False

    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
