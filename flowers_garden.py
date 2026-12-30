#!/usr/bin/env python3
"""
Digital Flower Garden — a real-time botanical art piece built with Pygame.

The original version drew every petal as a grid of coloured dots.  Dots have
no silhouette, no overlap and no shading, so the flowers read as particle
clouds instead of flowers.  This rebuild renders each flower head once into
cached, supersampled sprites made of filled, gradient-shaded petal shapes
(back layer, front layer and centre), then animates those sprites: stems
grow along a bezier curve, leaves unfurl, petal layers unfold with easing,
and the whole garden sways in a simulated wind with glowing pollen, ground
mist, grass and an optional quarter-resolution bloom pass.

Controls
    ESC    exit
    SPACE  pause / resume
    R      restart with a new garden
    F      toggle fullscreen
    S      save a screenshot to ./screenshots/
    B      toggle the bloom post-process
    Click  plant a new flower where you click

Run
    python3 flowers.py              # fullscreen
    python3 flowers.py --windowed   # 1280x800 window

Only dependency: pygame (pygame-ce works too).  No assets, no GPU needed.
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

# --------------------------------------------------------------------------
# Small maths / colour helpers
# --------------------------------------------------------------------------

Color = tuple[int, int, int]


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return lo if v < lo else hi if v > hi else v


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def smoothstep(t: float) -> float:
    t = clamp(t)
    return t * t * (3.0 - 2.0 * t)


def ease_out_back(t: float, strength: float = 1.35) -> float:
    t = clamp(t)
    return 1.0 + (strength + 1.0) * (t - 1.0) ** 3 + strength * (t - 1.0) ** 2


def mix(c1: Color, c2: Color, t: float) -> Color:
    t = clamp(t)
    return (
        int(lerp(c1[0], c2[0], t)),
        int(lerp(c1[1], c2[1], t)),
        int(lerp(c1[2], c2[2], t)),
    )


def shade(c: Color, factor: float) -> Color:
    return tuple(max(0, min(255, int(v * factor))) for v in c)  # type: ignore[return-value]


def rotate_point(x: float, y: float, cos_a: float, sin_a: float) -> tuple[float, float]:
    return x * cos_a - y * sin_a, x * sin_a + y * cos_a


# --------------------------------------------------------------------------
# Petal / leaf shape rendering (done once, cached as sprites)
# --------------------------------------------------------------------------


def petal_outline(length: float, width: float, shape: str, curl: float = 0.0):
    """Outline of one petal in local space: base at origin, tip at (0,-length)."""
    steps = 14
    right: list[tuple[float, float]] = []
    for i in range(steps + 1):
        u = i / steps
        if shape == "pointed":
            profile = math.sin(math.pi * (0.12 + 0.88 * u)) ** 1.15
            profile *= 1.0 - smoothstep((u - 0.82) / 0.18) * 0.92
        elif shape == "round":
            profile = math.sin(math.pi * (0.08 + 0.84 * u)) ** 0.72
        elif shape == "scallop":
            profile = math.sin(math.pi * (0.10 + 0.80 * u)) ** 0.8
            profile *= 1.0 + 0.10 * math.sin(u * math.pi * 5.0)
        else:  # "slim"
            profile = math.sin(math.pi * u) ** 0.9
        x = width * 0.5 * profile
        y = -length * u + curl * length * u * u
        right.append((x, y))
    left = [(-x, y) for x, y in reversed(right)]
    return right + left


def draw_petal(
    surface: pygame.Surface,
    center: tuple[float, float],
    angle_deg: float,
    length: float,
    width: float,
    base_color: Color,
    tip_color: Color,
    shape: str = "round",
    curl: float = 0.0,
    vein: bool = True,
) -> None:
    """Draw one gradient-shaded petal pointing away from `center`."""
    a = math.radians(angle_deg)
    cos_a, sin_a = math.cos(a), math.sin(a)
    # Nested, shrinking copies fake a base->tip gradient and a soft rim.
    layers = [(1.00, 0.50), (0.86, 0.70), (0.68, 0.87), (0.46, 1.00)]
    for scale, light in layers:
        color = mix(base_color, tip_color, 1.0 - scale)
        color = shade(color, light)
        pts = []
        for x, y in petal_outline(length * scale, width * (0.55 + 0.45 * scale), shape, curl):
            # Petal local space points up; rotate so angle 0 = up, clockwise.
            rx, ry = rotate_point(x, y, cos_a, sin_a)
            pts.append((center[0] + rx, center[1] + ry))
        pygame.draw.polygon(surface, color, pts)
    if vein and length > 26:
        tip_x, tip_y = rotate_point(0.0, -length * 0.82, cos_a, sin_a)
        pygame.draw.line(
            surface,
            shade(tip_color, 0.82),
            center,
            (center[0] + tip_x, center[1] + tip_y),
            max(1, int(length * 0.016)),
        )


def draw_center_disc(
    surface: pygame.Surface,
    center: tuple[float, float],
    radius: float,
    inner: Color,
    outer: Color,
    rng: random.Random,
    seed_dots: int = 90,
) -> None:
    cx, cy = center
    for i in range(5, 0, -1):
        r = radius * i / 5
        pygame.draw.circle(surface, mix(outer, inner, 1 - i / 5), (cx, cy), r)
    for _ in range(seed_dots):
        ang = rng.random() * math.tau
        rr = radius * math.sqrt(rng.random()) * 0.92
        x, y = cx + math.cos(ang) * rr, cy + math.sin(ang) * rr
        dot = shade(inner, rng.uniform(0.55, 1.25))
        pygame.draw.circle(surface, dot, (x, y), max(1.0, radius * rng.uniform(0.03, 0.07)))


@dataclass(frozen=True)
class Variety:
    name: str
    petal_shape: str
    layers: tuple[tuple[int, float, float], ...]  # (count, length, width) x size
    center_ratio: float
    center_inner: Color
    center_outer: Color
    cup: bool = False       # tulip-style upward cup instead of a radial head
    spike: bool = False     # lavender-style bud spike
    spiral: bool = False    # rose-style spiral heart


VARIETIES: dict[str, Variety] = {
    "daisy": Variety(
        "daisy", "round",
        ((16, 1.00, 0.38), (13, 0.82, 0.34)),
        0.30, (255, 214, 84), (214, 138, 24),
    ),
    "sunflower": Variety(
        "sunflower", "pointed",
        ((24, 1.00, 0.34), (18, 0.84, 0.31)),
        0.42, (146, 92, 38), (74, 44, 20),
    ),
    "peony": Variety(
        "peony", "round",
        ((12, 1.00, 0.62), (10, 0.80, 0.55), (8, 0.58, 0.46)),
        0.20, (255, 226, 140), (232, 164, 60),
    ),
    "rose": Variety(
        "rose", "scallop",
        ((9, 0.98, 0.72), (8, 0.76, 0.62), (6, 0.54, 0.50)),
        0.24, (255, 190, 200), (190, 60, 90),
        spiral=True,
    ),
    "poppy": Variety(
        "poppy", "round",
        ((7, 1.02, 0.88), (6, 0.80, 0.76)),
        0.22, (70, 60, 90), (24, 20, 38),
    ),
    "tulip": Variety(
        "tulip", "round",
        ((5, 1.05, 0.52), (4, 0.88, 0.46)),
        0.0, (0, 0, 0), (0, 0, 0),
        cup=True,
    ),
    "lavender": Variety(
        "lavender", "round",
        ((1, 1.0, 0.3),),
        0.0, (0, 0, 0), (0, 0, 0),
        spike=True,
    ),
}

# (base colour near the heart, tip colour) per bloom.
PALETTES: dict[str, list[tuple[Color, Color]]] = {
    "daisy": [((240, 236, 220), (255, 252, 244)), ((250, 190, 210), (255, 226, 238))],
    "sunflower": [((244, 158, 24), (255, 205, 52)), ((238, 132, 26), (252, 186, 44))],
    "peony": [
        ((218, 80, 128), (250, 148, 186)),
        ((232, 112, 148), (252, 176, 200)),
        ((214, 84, 120), (250, 158, 188)),
    ],
    "rose": [
        ((168, 26, 54), (236, 84, 112)),
        ((196, 44, 84), (255, 122, 150)),
        ((150, 60, 170), (206, 130, 236)),
    ],
    "poppy": [
        ((206, 52, 40), (255, 116, 78)),
        ((224, 96, 30), (255, 168, 84)),
        ((196, 44, 96), (248, 110, 160)),
    ],
    "tulip": [
        ((216, 44, 78), (255, 118, 146)),
        ((232, 150, 32), (255, 204, 92)),
        ((150, 84, 210), (198, 150, 248)),
        ((238, 110, 150), (255, 186, 208)),
    ],
    "lavender": [((92, 66, 168), (148, 118, 224)), ((82, 58, 156), (136, 106, 214))],
}

LEAF_DARK: Color = (15, 62, 33)
LEAF_LIGHT: Color = (50, 138, 72)
STEM_DARK: Color = (18, 70, 38)
STEM_LIGHT: Color = (62, 156, 84)


def make_leaf_sprite(length: float, rng: random.Random) -> pygame.Surface:
    """A leaf pointing right, base at the left-centre of the sprite."""
    ss = 2  # supersample for antialiasing
    w, h = int(length * ss), int(length * 0.52 * ss)
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    base = (2 * ss, h / 2)
    for scale, light in [(1.0, 0.62), (0.82, 0.84), (0.58, 1.05)]:
        pts = []
        for x, y in petal_outline(length * ss * scale, length * 0.44 * ss * scale, "pointed"):
            # Rotate petal (pointing up) to point right, with a gentle droop.
            pts.append((base[0] - y, base[1] + x + (length * ss * scale) * 0.10 * ((-y) / (length * ss)) ** 2))
        pygame.draw.polygon(surf, shade(mix(LEAF_DARK, LEAF_LIGHT, 1 - scale), light), pts)
    pygame.draw.line(
        surf, shade(LEAF_LIGHT, 1.15), base,
        (base[0] + length * ss * 0.94, base[1] + length * ss * 0.09),
        max(1, int(2 * ss)),
    )
    return pygame.transform.smoothscale(surf, (w // ss, h // ss))


def make_glow_sprite(radius: int, color: Color) -> pygame.Surface:
    """Soft radial glow with premultiplied colour.

    Additive blending adds RGB (scaled by alpha), so storing the full colour
    with a low alpha still blows out to white.  Premultiplying the colour by
    the falloff keeps the halo gentle; callers fade it further with
    ``set_alpha``.
    """
    surf = pygame.Surface((radius * 2, radius * 2), pygame.SRCALPHA)
    for i in range(radius, 0, -2):
        intensity = 0.34 * (1 - i / radius) ** 2.2
        rgb = tuple(int(c * intensity) for c in color)
        pygame.draw.circle(surf, (*rgb, 255), (radius, radius), i)
    return surf


# --------------------------------------------------------------------------
# Flower head sprites
# --------------------------------------------------------------------------


@dataclass
class HeadSprites:
    back: pygame.Surface
    front: pygame.Surface
    combined: pygame.Surface
    anchor: tuple[float, float]  # where the stem attaches, in sprite pixels


def _blank(canvas: int) -> pygame.Surface:
    return pygame.Surface((canvas, canvas), pygame.SRCALPHA)


def make_head_sprites(
    variety: Variety,
    palette: tuple[Color, Color],
    size_px: float,
    rng: random.Random,
) -> HeadSprites:
    """Render a flower head once, supersampled 2x, in three layers.

    `size_px` is the petal length of the outermost layer in final pixels.
    """
    ss = 2
    size = size_px * ss
    canvas = int(size * 2.9)
    center = (canvas / 2, canvas / 2)
    base_color, tip_color = palette
    back, front = _blank(canvas), _blank(canvas)

    if variety.spike:
        # Lavender: a tapering column of buds above the anchor point.
        anchor = (canvas / 2, canvas * 0.86)
        rows = 15
        for layer_surf, offset, light in ((back, 0.0, 0.72), (front, 0.5, 1.0)):
            for i in range(rows):
                u = i / (rows - 1)
                y = anchor[1] - u * size * 1.75
                spread = size * 0.40 * (1 - u * 0.72)
                buds = 3 if u < 0.75 else 2
                for b in range(buds):
                    frac = (b + offset) / max(1, buds - 1 + offset) if buds > 1 else 0.5
                    x = center[0] + (frac - 0.5) * 2 * spread + rng.uniform(-2, 2) * ss
                    r = size * rng.uniform(0.13, 0.18) * (1 - u * 0.32)
                    color = shade(mix(base_color, tip_color, u), light)
                    pygame.draw.ellipse(
                        layer_surf, color,
                        (x - r * 0.72, y - r * 1.25, r * 1.44, r * 2.5),
                    )
                    pygame.draw.ellipse(
                        layer_surf, shade(color, 1.25),
                        (x - r * 0.4, y - r * 1.15, r * 0.8, r * 1.3),
                    )
    elif variety.cup:
        # Tulip: petals fan upward from the anchor, forming a cup.
        anchor = (canvas / 2, canvas * 0.80)
        layer_specs = [
            (back, [-42, -20, 0, 20, 42], 1.16, 0.70),
            (front, [-28, -9, 9, 28], 1.06, 1.0),
        ]
        for surf, angles, len_scale, light in layer_specs:
            for ang in angles:
                draw_petal(
                    surf, anchor, ang + rng.uniform(-3, 3),
                    size * len_scale * rng.uniform(0.94, 1.05),
                    size * 0.46,
                    shade(base_color, light), shade(tip_color, light),
                    variety.petal_shape, curl=0.04,
                )
        # Green sepals hugging the base of the cup.
        for ang in (-55, 55):
            draw_petal(
                front, anchor, ang, size * 0.38, size * 0.20,
                LEAF_DARK, LEAF_LIGHT, "pointed", curl=0.16, vein=False,
            )
    else:
        anchor = center
        n_layers = len(variety.layers)
        for li, (count, len_scale, wid_scale) in enumerate(variety.layers):
            surf = back if li == 0 else front
            light = 0.66 + 0.34 * (li / max(1, n_layers - 1)) if n_layers > 1 else 1.0
            phase = rng.uniform(0, math.tau)
            for p in range(count):
                ang = math.degrees(phase + math.tau * p / count) + rng.uniform(-2.5, 2.5)
                draw_petal(
                    surf, center, ang,
                    size * len_scale * rng.uniform(0.93, 1.06),
                    size * wid_scale,
                    shade(base_color, light), shade(tip_color, light),
                    variety.petal_shape,
                    curl=0.05 if variety.name in ("peony", "rose") else 0.0,
                )
        if variety.spiral:
            # Rose heart: shrinking scalloped petals wound into a spiral.
            for i in range(9):
                u = i / 8
                ang = i * 137.5
                draw_petal(
                    front, center, ang,
                    size * lerp(0.46, 0.14, u), size * lerp(0.42, 0.20, u),
                    shade(base_color, lerp(0.85, 1.1, u)),
                    shade(tip_color, lerp(0.9, 1.12, u)),
                    "scallop", curl=0.22, vein=False,
                )
        elif variety.center_ratio > 0:
            draw_center_disc(
                front, center, size * variety.center_ratio,
                variety.center_inner, variety.center_outer, rng,
                seed_dots=110 if variety.name == "sunflower" else 70,
            )
            if variety.name == "poppy":
                # Ring of dark stamens around the poppy heart.
                for i in range(26):
                    ang = math.tau * i / 26
                    r0, r1 = size * 0.20, size * 0.30
                    pygame.draw.line(
                        front, (40, 34, 58),
                        (center[0] + math.cos(ang) * r0, center[1] + math.sin(ang) * r0),
                        (center[0] + math.cos(ang) * r1, center[1] + math.sin(ang) * r1),
                        max(1, int(2 * ss)),
                    )
                    pygame.draw.circle(
                        front, (24, 20, 38),
                        (center[0] + math.cos(ang) * r1, center[1] + math.sin(ang) * r1),
                        max(1.5, size * 0.022),
                    )

    combined = _blank(canvas)
    combined.blit(back, (0, 0))
    combined.blit(front, (0, 0))

    def downscale(s: pygame.Surface) -> pygame.Surface:
        return pygame.transform.smoothscale(s, (canvas // ss, canvas // ss))

    return HeadSprites(
        back=downscale(back),
        front=downscale(front),
        combined=downscale(combined),
        anchor=(anchor[0] / ss, anchor[1] / ss),
    )


# --------------------------------------------------------------------------
# Flowers
# --------------------------------------------------------------------------


@dataclass
class Flower:
    x_frac: float
    base_y_frac: float
    height_frac: float
    size_frac: float          # petal length as a fraction of min(screen w,h)
    depth: float              # 0 = far, 1 = near (drives size/brightness order)
    variety_name: str
    palette: tuple[Color, Color]
    delay: float
    phase: float
    lean: float               # sideways bow of the stem, fraction of height
    head: HeadSprites | None = None
    # (sprite, stem position, side, droop angle deg, anchor in sprite px)
    leaf_sprites: list[tuple[pygame.Surface, float, int, float, tuple[float, float]]] = field(
        default_factory=list
    )
    seed: int = 0

    def build_sprites(self, unit: float) -> None:
        rng = random.Random(self.seed)
        variety = VARIETIES[self.variety_name]
        self.head = make_head_sprites(variety, self.palette, self.size_frac * unit, rng)
        leaf_len = self.size_frac * unit * rng.uniform(0.85, 1.10)
        leaf = make_leaf_sprite(leaf_len, rng)
        self.leaf_sprites = []
        for side, t in ((-1, rng.uniform(0.30, 0.42)), (1, rng.uniform(0.50, 0.62))):
            droop = rng.uniform(16, 32)
            if side > 0:
                sprite = leaf
                anchor = (2.0, leaf.get_height() / 2)
            else:
                sprite = pygame.transform.flip(leaf, True, False)
                anchor = (leaf.get_width() - 2.0, leaf.get_height() / 2)
            self.leaf_sprites.append((sprite, t, side, droop, anchor))

    def growth(self, t: float) -> float:
        return smoothstep((t - self.delay) / 2.6)

    def bloom(self, t: float) -> float:
        return smoothstep((t - self.delay - 1.55) / 2.4)


# Curated composition: (x, base_y, height, size, depth, variety).
# Back row sits higher on screen and smaller; front row anchors the frame.
COMPOSITION: list[tuple[float, float, float, float, float, str]] = [
    (0.075, 0.905, 0.60, 0.070, 0.15, "lavender"),
    (0.185, 0.915, 0.64, 0.082, 0.25, "daisy"),
    (0.320, 0.900, 0.66, 0.088, 0.30, "tulip"),
    (0.470, 0.910, 0.58, 0.076, 0.20, "lavender"),
    (0.610, 0.900, 0.64, 0.086, 0.28, "poppy"),
    (0.745, 0.915, 0.62, 0.080, 0.24, "daisy"),
    (0.875, 0.905, 0.60, 0.074, 0.18, "tulip"),
    (0.125, 0.985, 0.52, 0.108, 0.70, "rose"),
    (0.300, 0.995, 0.58, 0.120, 0.85, "sunflower"),
    (0.500, 0.990, 0.54, 0.128, 1.00, "peony"),
    (0.685, 0.995, 0.56, 0.114, 0.80, "rose"),
    (0.855, 0.985, 0.50, 0.104, 0.65, "poppy"),
    (0.925, 0.975, 0.46, 0.088, 0.55, "daisy"),
]


def make_garden(seed: int) -> list[Flower]:
    rng = random.Random(seed)
    flowers: list[Flower] = []
    for i, (x, base_y, height, size, depth, variety) in enumerate(COMPOSITION):
        palette = rng.choice(PALETTES[variety])
        flowers.append(
            Flower(
                x_frac=clamp(x + rng.uniform(-0.012, 0.012), 0.04, 0.96),
                base_y_frac=base_y,
                height_frac=height * rng.uniform(0.95, 1.05),
                size_frac=size * rng.uniform(0.94, 1.06),
                depth=depth,
                variety_name=variety,
                palette=palette,
                delay=0.25 + i * 0.34 + rng.uniform(0, 0.25),
                phase=rng.uniform(0, math.tau),
                lean=rng.uniform(-0.17, 0.17),
                seed=seed * 1000 + i * 37,
            )
        )
    flowers.sort(key=lambda f: f.depth)
    return flowers


@dataclass
class Pollen:
    x: float
    y: float
    radius: float
    speed: float
    phase: float
    warm: bool


@dataclass
class GrassBlade:
    x: float
    height: float
    phase: float
    depth: float
    lean: float


class Garden:
    def __init__(self, seed: int = 7) -> None:
        self.seed = seed
        self.flowers = make_garden(seed)
        rng = random.Random(seed + 99)
        self.pollen = [
            Pollen(
                x=rng.random(), y=rng.random(),
                radius=rng.uniform(1.2, 3.4),
                speed=rng.uniform(0.008, 0.030),
                phase=rng.uniform(0, math.tau),
                warm=rng.random() < 0.72,
            )
            for _ in range(150)
        ]
        self.grass = [
            GrassBlade(
                x=rng.random(),
                height=rng.uniform(0.05, 0.16),
                phase=rng.uniform(0, math.tau),
                depth=rng.random(),
                lean=rng.uniform(-0.35, 0.35),
            )
            for _ in range(170)
        ]
        self.grass.sort(key=lambda g: g.depth)
        self._size: tuple[int, int] | None = None
        self._background: pygame.Surface | None = None
        self._glow_warm = make_glow_sprite(64, (255, 196, 110))
        self._glow_cool = make_glow_sprite(64, (150, 190, 255))
        self._head_glow = make_glow_sprite(128, (255, 210, 150))
        # Cached pollen glow sprites by (warm, pixel size); scaling a glow
        # sprite for every particle every frame is the hottest path.
        self._pollen_sprites: dict[tuple[bool, int], pygame.Surface] = {}
        for warm, glow in ((True, self._glow_warm), (False, self._glow_cool)):
            for size in range(6, 42, 2):
                self._pollen_sprites[(warm, size)] = pygame.transform.smoothscale(
                    glow, (size, size)
                )
        self._head_cache: dict[tuple[int, int], pygame.Surface] = {}

    # -- layout / caches ----------------------------------------------------
    def resize(self, width: int, height: int) -> None:
        if self._size == (width, height):
            return
        self._size = (width, height)
        unit = min(width, height)
        for flower in self.flowers:
            flower.build_sprites(unit)
        self._background = self._make_background(width, height)

    def _make_background(self, width: int, height: int) -> pygame.Surface:
        surf = pygame.Surface((width, height))
        top, mid, bottom = (4, 7, 18), (3, 10, 16), (1, 3, 5)
        for y in range(height):
            u = y / max(1, height - 1)
            color = mix(top, mid, u * 2) if u < 0.5 else mix(mid, bottom, (u - 0.5) * 2)
            pygame.draw.line(surf, color, (0, y), (width, y))
        rng = random.Random(1234)
        # Distant stars / bokeh dust.
        for _ in range(170):
            x, y = rng.random() * width, rng.random() * height * 0.72
            r = rng.choice((1, 1, 1, 2))
            alpha = rng.randint(28, 110)
            star = pygame.Surface((r * 2, r * 2), pygame.SRCALPHA)
            pygame.draw.circle(star, (200, 214, 255, alpha), (r, r), r)
            surf.blit(star, (x, y))
        # Horizon glow and ground mist.
        mist = pygame.transform.smoothscale(
            make_glow_sprite(128, (46, 130, 110)), (int(width * 1.15), int(height * 0.42))
        )
        mist.set_alpha(120)
        surf.blit(mist, (-width * 0.07, height * 0.72), special_flags=pygame.BLEND_ADD)
        moon_glow = pygame.transform.smoothscale(
            make_glow_sprite(128, (120, 150, 220)), (int(width * 0.55), int(height * 0.55))
        )
        moon_glow.set_alpha(90)
        surf.blit(moon_glow, (width * 0.62, -height * 0.28), special_flags=pygame.BLEND_ADD)
        # Soft vignette.
        vignette = pygame.Surface((width, height), pygame.SRCALPHA)
        edge = pygame.transform.smoothscale(
            make_glow_sprite(128, (0, 0, 0)), (int(width * 1.5), int(height * 1.5))
        )
        # Invert the glow into darkened corners by drawing translucent black
        # rings from the outside in.
        for i in range(26):
            alpha = int(9 * (1 - i / 26))
            rect = pygame.Rect(
                -width * 0.25 + i * width * 0.012,
                -height * 0.25 + i * height * 0.012,
                width * 1.5 - i * width * 0.024,
                height * 1.5 - i * height * 0.024,
            )
            pygame.draw.ellipse(vignette, (0, 0, 0, alpha), rect, width=max(2, width // 90))
        surf.blit(vignette, (0, 0))
        return surf

    # -- wind ----------------------------------------------------------------
    @staticmethod
    def wind(t: float) -> float:
        """Slow gusts in roughly [-1, 1]."""
        return 0.62 * math.sin(t * 0.45) + 0.38 * math.sin(t * 1.31 + 1.7)

    # -- drawing --------------------------------------------------------------
    def draw(self, screen: pygame.Surface, t: float, dt: float) -> None:
        width, height = screen.get_size()
        self.resize(width, height)
        assert self._background is not None
        screen.blit(self._background, (0, 0))
        wind = self.wind(t)

        self._draw_grass(screen, t, wind, back=True)
        for flower in self.flowers:
            self._draw_flower(screen, flower, t, wind)
        self._draw_grass(screen, t, wind, back=False)
        self._draw_pollen(screen, t, dt, wind)

    def _draw_grass(self, screen, t, wind, back: bool) -> None:
        width, height = screen.get_size()
        for blade in self.grass:
            if (blade.depth < 0.45) != back:
                continue
            base_y = height * (0.93 + blade.depth * 0.07)
            h = height * blade.height * (0.55 + blade.depth * 0.7)
            sway = (wind * 14 + math.sin(t * 1.6 + blade.phase) * 5) * (0.4 + blade.depth)
            x = blade.x * width
            tip = (x + blade.lean * h * 0.4 + sway, base_y - h)
            mid = (x + blade.lean * h * 0.12 + sway * 0.35, base_y - h * 0.55)
            color = mix((5, 20, 13), (20, 64, 36), blade.depth)
            pygame.draw.lines(
                screen, color, False,
                [(x, base_y), mid, tip],
                max(1, int(1 + blade.depth * 2.2)),
            )

    def _stem_point(self, flower, base, head, t_frac, sway_px):
        # Quadratic bezier: base -> control (bowed by lean+sway) -> head.
        ctrl_x = lerp(base[0], head[0], 0.35) + flower.lean * (base[1] - head[1]) * 0.55 + sway_px * 0.4
        ctrl_y = lerp(base[1], head[1], 0.45)
        u = t_frac
        x = (1 - u) ** 2 * base[0] + 2 * (1 - u) * u * ctrl_x + u * u * head[0]
        y = (1 - u) ** 2 * base[1] + 2 * (1 - u) * u * ctrl_y + u * u * head[1]
        return x, y

    def _draw_flower(self, screen, flower: Flower, t: float, wind: float) -> None:
        growth = flower.growth(t)
        if growth <= 0.001 or flower.head is None:
            return
        width, height = screen.get_size()
        unit = min(width, height)
        bloom = flower.bloom(t)
        base = (flower.x_frac * width, flower.base_y_frac * height)
        stem_h = flower.height_frac * height * growth
        sway_px = (wind * 0.022 + math.sin(t * 1.15 + flower.phase) * 0.009) * unit * growth
        head_pos = (base[0] + flower.lean * stem_h * 0.35 + sway_px, base[1] - stem_h)

        # Ground shadow / root glow.
        shadow_w = flower.size_frac * unit * 2.4
        shadow = pygame.transform.smoothscale(
            self._glow_cool, (int(shadow_w), int(shadow_w * 0.22))
        )
        shadow.set_alpha(int(20 * growth))
        screen.blit(
            shadow, (base[0] - shadow_w / 2, base[1] - shadow_w * 0.08),
            special_flags=pygame.BLEND_ADD,
        )

        # Stem: tapered segments with a lit edge.
        segments = 22
        points = [
            self._stem_point(flower, base, head_pos, i / segments, sway_px)
            for i in range(segments + 1)
        ]
        base_width = max(2.0, unit * 0.0075 * (0.55 + flower.depth * 0.7))
        for i in range(segments):
            u = i / segments
            wdt = max(1, int(base_width * (1 - u * 0.62)))
            color = mix(STEM_DARK, STEM_LIGHT, 0.25 + 0.75 * u)
            color = shade(color, 0.62 + flower.depth * 0.45)
            pygame.draw.line(screen, color, points[i], points[i + 1], wdt)
        highlight = [(x - base_width * 0.22, y) for x, y in points]
        pygame.draw.lines(
            screen, shade(STEM_LIGHT, 0.55 + flower.depth * 0.5), False,
            highlight, 1,
        )

        # Leaves unfurl as the stem grows.
        leaf_growth = smoothstep((growth - 0.32) / 0.45)
        if leaf_growth > 0.01:
            for sprite, t_frac, side, droop, anchor in flower.leaf_sprites:
                pos = self._stem_point(flower, base, head_pos, t_frac, sway_px)
                scale = ease_out_back(leaf_growth)
                if scale <= 0.02:
                    continue
                # Clockwise droop for right leaves, mirrored for left leaves.
                angle = -droop * side + wind * 2.5 * side
                img = pygame.transform.rotozoom(sprite, angle, max(0.02, scale))
                # Track the leaf base (anchor) through the same transform so
                # the leaf stays attached to the stem.
                cx = anchor[0] - sprite.get_width() / 2
                cy = anchor[1] - sprite.get_height() / 2
                a = math.radians(-angle)
                rx, ry = rotate_point(cx * scale, cy * scale, math.cos(a), math.sin(a))
                rect = img.get_rect(center=(pos[0] - rx, pos[1] - ry))
                screen.blit(img, rect)

        # Bud before the bloom opens.
        if bloom < 0.35:
            bud_scale = smoothstep((growth - 0.72) / 0.28) * (1 - bloom / 0.35)
            if bud_scale > 0.02:
                r = flower.size_frac * unit * 0.34 * bud_scale
                bud = pygame.Surface((int(r * 2) + 2, int(r * 2.6) + 2), pygame.SRCALPHA)
                pygame.draw.ellipse(
                    bud, shade(flower.palette[1], 0.92),
                    (r * 0.25, 0, r * 1.5, r * 2.3),
                )
                pygame.draw.ellipse(
                    bud, shade(flower.palette[0], 0.8),
                    (r * 0.55, r * 0.25, r * 0.9, r * 1.7),
                )
                for ang in (-38, 0, 38):
                    draw_petal(
                        bud, (r, r * 2.45), ang, r * 1.15, r * 0.62,
                        LEAF_DARK, LEAF_LIGHT, "pointed", curl=0.14, vein=False,
                    )
                screen.blit(bud, (head_pos[0] - r, head_pos[1] - r * 2.45))

        if bloom <= 0.001:
            return

        # Halo behind the open head.
        glow_size = int(flower.size_frac * unit * 3.6)
        glow = pygame.transform.smoothscale(self._head_glow, (glow_size, glow_size))
        glow.set_alpha(int(42 * bloom * (0.8 + 0.2 * math.sin(t * 1.8 + flower.phase))))
        screen.blit(
            glow, (head_pos[0] - glow_size / 2, head_pos[1] - glow_size / 2),
            special_flags=pygame.BLEND_ADD,
        )

        head = flower.head
        sway_angle = wind * 2.4 + math.sin(t * 1.15 + flower.phase) * 1.4

        def blit_layer(sprite: pygame.Surface, scale: float, angle: float) -> None:
            if scale <= 0.02:
                return
            img = pygame.transform.rotozoom(sprite, angle, scale)
            # Anchor scales/rotates with the sprite around its centre.
            cx = head.anchor[0] - sprite.get_width() / 2
            cy = head.anchor[1] - sprite.get_height() / 2
            a = math.radians(-angle)
            rx, ry = rotate_point(cx * scale, cy * scale, math.cos(a), math.sin(a))
            rect = img.get_rect(center=(head_pos[0] - rx, head_pos[1] - ry))
            screen.blit(img, rect)

        if bloom >= 0.999:
            key = (id(flower), round(sway_angle * 2))
            cached = self._head_cache.get(key)
            if cached is None:
                if len(self._head_cache) > 260:
                    self._head_cache.clear()
                cached = pygame.transform.rotozoom(
                    head.combined, round(sway_angle * 2) / 2, 1.0
                )
                self._head_cache[key] = cached
            rect = cached.get_rect(center=head_pos)
            # Combined sprite anchor is its centre for radial heads; for
            # tulip/lavender the anchor sits below centre, so shift by the
            # anchor offset (unrotated approximation is <2px at sway angles).
            rect.x += int(head.combined.get_width() / 2 - head.anchor[0])
            rect.y += int(head.combined.get_height() / 2 - head.anchor[1])
            screen.blit(cached, rect)
        else:
            back_scale = ease_out_back(smoothstep(bloom / 0.85))
            front_scale = ease_out_back(smoothstep((bloom - 0.18) / 0.82))
            blit_layer(head.back, back_scale, sway_angle - (1 - bloom) * 14)
            blit_layer(head.front, front_scale, sway_angle + (1 - bloom) * 18)

    def _draw_pollen(self, screen, t, dt, wind) -> None:
        width, height = screen.get_size()
        for p in self.pollen:
            p.y -= p.speed * dt
            p.x += (wind * 0.010 + math.sin(t * 0.9 + p.phase) * 0.006) * dt
            if p.y < -0.03:
                p.y = 1.03
                p.x = random.random()
            if p.x < -0.03:
                p.x = 1.03
            elif p.x > 1.03:
                p.x = -0.03
            x = p.x * width + math.sin(t * 1.7 + p.phase) * 9
            y = p.y * height + math.cos(t * 1.3 + p.phase) * 7
            twinkle = 0.55 + 0.45 * math.sin(t * 2.6 + p.phase * 3.0)
            size = max(6, min(40, int(p.radius * 9 * twinkle) + 4))
            size -= size % 2
            sprite = self._pollen_sprites[(p.warm, size)]
            sprite.set_alpha(int(150 * twinkle))
            screen.blit(
                sprite, (x - size / 2, y - size / 2),
                special_flags=pygame.BLEND_ADD,
            )
            core = (255, 226, 170) if p.warm else (205, 224, 255)
            pygame.draw.circle(screen, core, (x, y), max(1.0, p.radius * 0.55 * twinkle))

    def plant(self, x_frac: float, seed: int, now: float = 0.0) -> None:
        rng = random.Random(seed)
        variety = rng.choice(list(VARIETIES))
        depth = rng.uniform(0.55, 0.95)
        flower = Flower(
            x_frac=clamp(x_frac, 0.04, 0.96),
            base_y_frac=rng.uniform(0.97, 0.995),
            height_frac=rng.uniform(0.46, 0.66),
            size_frac=rng.uniform(0.085, 0.125),
            depth=depth,
            variety_name=variety,
            palette=rng.choice(PALETTES[variety]),
            delay=now,
            phase=rng.uniform(0, math.tau),
            lean=rng.uniform(-0.10, 0.10),
            seed=seed,
        )
        self.flowers.append(flower)
        self.flowers.sort(key=lambda f: f.depth)
        if len(self.flowers) > 20:
            self.flowers.pop(0)
        self._size = None  # force sprite rebuild at current resolution


# --------------------------------------------------------------------------
# Application
# --------------------------------------------------------------------------


def save_screenshot(screen: pygame.Surface, path: str | None = None) -> str:
    if path is None:
        os.makedirs("screenshots", exist_ok=True)
        path = os.path.join(
            "screenshots", time.strftime("flower-garden-%Y%m%d-%H%M%S.png")
        )
    pygame.image.save(screen, path)
    return path


def apply_bloom(screen: pygame.Surface, small: pygame.Surface) -> None:
    """Cheap bloom: blur by down/up-scaling a quarter-res copy, add it back."""
    pygame.transform.scale(screen, small.get_size(), small)
    blurred = pygame.transform.smoothscale(small, screen.get_size())
    blurred.set_alpha(26)
    screen.blit(blurred, (0, 0), special_flags=pygame.BLEND_ADD)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Digital Flower Garden")
    parser.add_argument("--windowed", action="store_true", help="run in a window")
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=800)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--no-bloom", action="store_true")
    parser.add_argument(
        "--screenshot-at", type=float, default=None,
        help="render until this many simulated seconds, save a screenshot, exit",
    )
    parser.add_argument("--screenshot-path", default="flower-garden.png")
    parser.add_argument(
        "--benchmark-frames", type=int, default=0,
        help="render N frames at fixed dt, print average FPS, exit",
    )
    args = parser.parse_args(argv)

    pygame.init()
    pygame.display.set_caption("Digital Flower Garden")
    fullscreen = not args.windowed and args.screenshot_at is None and not args.benchmark_frames
    if fullscreen:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
    else:
        screen = pygame.display.set_mode((args.width, args.height), pygame.RESIZABLE)
    clock = pygame.time.Clock()

    seed = args.seed
    garden = Garden(seed)
    sim_time = 0.0
    paused = False
    bloom_on = not args.no_bloom
    plant_counter = 0
    frame_times: list[float] = []
    frames_rendered = 0
    small = pygame.Surface(
        (max(1, screen.get_width() // 4), max(1, screen.get_height() // 4))
    )

    running = True
    while running:
        frame_start = time.perf_counter()
        if args.screenshot_at is not None or args.benchmark_frames:
            dt = 1.0 / 60.0  # fixed step; no frame pacing in test modes
        else:
            dt = min(clock.tick(60) / 1000.0, 0.05)

        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.VIDEORESIZE:
                small = pygame.Surface(
                    (max(1, event.w // 4), max(1, event.h // 4))
                )
            elif event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                elif event.key == pygame.K_SPACE:
                    paused = not paused
                elif event.key == pygame.K_r:
                    seed += 1
                    garden = Garden(seed)
                    sim_time = 0.0
                    paused = False
                elif event.key == pygame.K_f:
                    fullscreen = not fullscreen
                    if fullscreen:
                        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                    else:
                        screen = pygame.display.set_mode(
                            (args.width, args.height), pygame.RESIZABLE
                        )
                    small = pygame.Surface(
                        (max(1, screen.get_width() // 4),
                         max(1, screen.get_height() // 4))
                    )
                    garden._size = None
                elif event.key == pygame.K_s:
                    path = save_screenshot(screen)
                    print(f"Screenshot saved to {path}")
                elif event.key == pygame.K_b:
                    bloom_on = not bloom_on
            elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                plant_counter += 1
                garden.plant(
                    event.pos[0] / max(1, screen.get_width()),
                    seed * 7919 + plant_counter * 104729,
                    now=sim_time,
                )

        if not paused:
            sim_time += dt
            garden.draw(screen, sim_time, dt)
            if bloom_on:
                apply_bloom(screen, small)
        pygame.display.flip()
        frames_rendered += 1
        frame_times.append(time.perf_counter() - frame_start)

        # Adaptive quality: drop the bloom pass if we cannot hold ~50 FPS.
        if bloom_on and len(frame_times) == 240:
            avg = sum(frame_times[-180:]) / 180
            if avg > 0.020:
                bloom_on = False
                print("Bloom disabled to protect frame rate.")

        if args.screenshot_at is not None and sim_time >= args.screenshot_at:
            save_screenshot(screen, args.screenshot_path)
            print(f"Screenshot saved to {args.screenshot_path}")
            running = False
        if args.benchmark_frames and frames_rendered >= args.benchmark_frames:
            avg = sum(frame_times) / len(frame_times)
            print(
                f"Benchmark: {frames_rendered} frames at "
                f"{screen.get_width()}x{screen.get_height()}, "
                f"avg frame {avg * 1000:.2f} ms ({1 / avg:.1f} FPS uncapped)"
            )
            running = False

    pygame.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
