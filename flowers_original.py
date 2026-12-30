
import math
import random
import sys
import pygame


# ============================================
# DIGITAL FLOWER GARDEN
# 3D PARTICLE FLOWER GENERATOR
# ============================================

pygame.init()

INFO = pygame.display.Info()
WIDTH = INFO.current_w
HEIGHT = INFO.current_h

screen = pygame.display.set_mode(
    (WIDTH, HEIGHT),
    pygame.FULLSCREEN
)

pygame.display.set_caption("Digital Flower Garden")
clock = pygame.time.Clock()

BLACK = (0, 0, 0)
GREEN = (55, 190, 95)
DARK_GREEN = (25, 100, 55)

PALETTE = [
    (255, 55, 85),
    (255, 120, 190),
    (255, 210, 65),
    (255, 245, 225),
    (175, 90, 255),
]

CENTER_X = WIDTH / 2
CENTER_Y = HEIGHT * 0.90

# Responsive scale: preserve the entire bouquet.
SCALE = min(HEIGHT * 0.235, WIDTH * 0.155)

CAMERA_DISTANCE = 7.5


# ============================================
# 3D PROJECTION
# ============================================

def project(point, rotation=0):

    x, y, z = point

    rx = (
        x * math.cos(rotation)
        - z * math.sin(rotation)
    )

    rz = (
        x * math.sin(rotation)
        + z * math.cos(rotation)
    )

    perspective = CAMERA_DISTANCE / (
        CAMERA_DISTANCE - rz
    )

    sx = CENTER_X + rx * SCALE * perspective
    sy = CENTER_Y - y * SCALE * perspective

    return int(sx), int(sy), perspective


# ============================================
# FLOWER GENERATOR
# ============================================

class Flower:

    def __init__(self, x, height, color, size, delay):

        self.x = x
        self.height = height
        self.color = color
        self.size = size
        self.delay = delay

        self.growth = 0.0
        self.bloom = 0.0

        self.phase = random.random() * math.tau

        self.petals = []
        self.generate_petals()

    def generate_petals(self):

        layers = 2

        for layer in range(layers):

            count = 13 + layer * 4

            for p in range(count):

                angle = (
                    math.tau * p / count
                    + layer * 0.18
                )

                length = self.size * (
                    0.78 if layer == 0 else 0.60
                )

                width = self.size * 0.23

                for i in range(15):

                    u = i / 14

                    for j in range(7):

                        v = -1 + j / 3

                        radial = u * length

                        side = (
                            v * width
                            * math.sin(math.pi * u)
                        )

                        curve = (
                            0.18 * math.sin(math.pi * u)
                        )

                        px = (
                            radial * math.cos(angle)
                            - side * math.sin(angle)
                        )

                        py = (
                            radial * math.sin(angle)
                            + side * math.cos(angle)
                        )

                        pz = curve + layer * 0.045

                        brightness = random.uniform(
                            0.78, 1.15
                        )

                        self.petals.append(
                            (
                                px,
                                py,
                                pz,
                                brightness,
                                layer
                            )
                        )

    def smooth(self, value):

        value = max(0, min(1, value))

        return value * value * (3 - 2 * value)

    def update(self, elapsed):

        local_time = elapsed - self.delay

        if local_time <= 0:
            self.growth = 0
            self.bloom = 0
            return

        self.growth = self.smooth(
            local_time / 2.8
        )

        self.bloom = self.smooth(
            (local_time - 1.7) / 2.5
        )

    def draw_leaf(self, surface, start, side, rotation):

        x, y, z = start

        end = (
            x + side * 0.38,
            y + 0.22,
            z
        )

        middle = (
            x + side * 0.20,
            y + 0.17,
            z + 0.06
        )

        a = project(start, rotation)
        b = project(end, rotation)
        m = project(middle, rotation)

        points = [
            a[:2],
            m[:2],
            b[:2],
        ]

        pygame.draw.polygon(
            surface,
            DARK_GREEN,
            points
        )

        pygame.draw.line(
            surface,
            GREEN,
            a[:2],
            b[:2],
            2
        )

    def draw(self, surface, elapsed, rotation):

        if self.growth <= 0:
            return

        sway = math.sin(
            elapsed * 1.1 + self.phase
        ) * 0.045

        stem_height = self.height * self.growth

        # Curved stem
        stem_points = []

        for i in range(20):

            t = i / 19

            point = (
                self.x + sway * t
                + math.sin(t * 2) * 0.035,
                stem_height * t,
                0
            )

            projected = project(point, rotation)

            stem_points.append(projected[:2])

        if len(stem_points) > 1:

            pygame.draw.lines(
                surface,
                GREEN,
                False,
                stem_points,
                3
            )

        # Leaves
        if self.growth > 0.4:

            for side, position in [
                (-1, 0.38),
                (1, 0.58),
            ]:

                leaf_start = (
                    self.x + sway * position,
                    stem_height * position,
                    0
                )

                self.draw_leaf(
                    surface,
                    leaf_start,
                    side,
                    rotation
                )

        if self.bloom <= 0:
            return

        flower_center = (
            self.x + sway,
            stem_height,
            0
        )

        # Petal particles
        for px, py, pz, brightness, layer in self.petals:

            opening = self.bloom * brightness

            world = (
                flower_center[0] + px * opening,
                flower_center[1] + py * opening,
                flower_center[2] + pz
            )

            sx, sy, perspective = project(
                world,
                rotation
            )

            if not (
                0 <= sx < WIDTH
                and 0 <= sy < HEIGHT
            ):
                continue

            factor = (
                0.75
                + 0.25 * (1 - abs(py) / (self.size + 0.001))
            )

            color = tuple(
                min(255, int(c * factor))
                for c in self.color
            )

            radius = max(
                1,
                int(1.7 * perspective)
            )

            pygame.draw.circle(
                surface,
                color,
                (sx, sy),
                radius
            )

        # Golden flower centre
        cx, cy, perspective = project(
            flower_center,
            rotation
        )

        if 0 <= cx < WIDTH and 0 <= cy < HEIGHT:

            pygame.draw.circle(
                surface,
                (255, 185, 45),
                (cx, cy),
                max(3, int(7 * perspective))
            )

            pygame.draw.circle(
                surface,
                (255, 245, 170),
                (cx, cy),
                max(1, int(3 * perspective))
            )


# ============================================
# FLOATING PARTICLES
# ============================================

class Particle:

    def __init__(self):

        self.reset(initial=True)

    def reset(self, initial=False):

        self.x = random.uniform(-3, 3)

        self.y = (
            random.uniform(0, 4)
            if initial
            else -0.2
        )

        self.z = random.uniform(-1.5, 1.5)

        self.speed = random.uniform(0.08, 0.35)

        self.size = random.randint(1, 3)

        self.phase = random.random() * math.tau

    def update(self, dt, elapsed):

        self.y += self.speed * dt

        self.x += (
            math.sin(elapsed + self.phase)
            * 0.035 * dt
        )

        if self.y > 4.5:
            self.reset()

    def draw(self, surface, rotation):

        sx, sy, perspective = project(
            (self.x, self.y, self.z),
            rotation
        )

        if 0 <= sx < WIDTH and 0 <= sy < HEIGHT:

            pygame.draw.circle(
                surface,
                (145, 145, 165),
                (sx, sy),
                max(1, int(self.size * perspective))
            )


# ============================================
# CREATE FLOWER GARDEN
# ============================================

flowers = [

    Flower(-1.65, 2.3, PALETTE[0], 0.58, 0.2),

    Flower(-0.85, 2.9, PALETTE[2], 0.62, 0.8),

    Flower(0.0, 2.55, PALETTE[1], 0.65, 1.3),

    Flower(0.85, 2.85, PALETTE[3], 0.60, 1.8),

    Flower(1.55, 2.35, PALETTE[4], 0.57, 2.2),
]

particles = [
    Particle() for _ in range(130)
]


# ============================================
# MAIN ANIMATION
# ============================================

start_time = pygame.time.get_ticks() / 1000

running = True
paused = False

rotation = 0.0

while running:

    dt = min(clock.tick(60) / 1000, 0.05)

    elapsed = (
        pygame.time.get_ticks() / 1000
        - start_time
    )

    for event in pygame.event.get():

        if event.type == pygame.QUIT:
            running = False

        if event.type == pygame.KEYDOWN:

            if event.key == pygame.K_ESCAPE:
                running = False

            elif event.key == pygame.K_SPACE:
                paused = not paused

            elif event.key == pygame.K_r:

                start_time = (
                    pygame.time.get_ticks() / 1000
                )

                for flower in flowers:
                    flower.growth = 0
                    flower.bloom = 0

    if not paused:

        screen.fill(BLACK)

        rotation = math.sin(
            elapsed * 0.15
        ) * 0.10

        # Floating particles
        for particle in particles:

            particle.update(dt, elapsed)
            particle.draw(screen, rotation)

        # Draw flowers
        for flower in flowers:

            flower.update(elapsed)

            flower.draw(
                screen,
                elapsed,
                rotation
            )

    pygame.display.flip()

pygame.quit()
sys.exit()
