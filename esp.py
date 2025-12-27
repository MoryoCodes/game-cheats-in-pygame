import math
import random
import pygame
from dataclasses import dataclass

# ----------------------------
# Config
# ----------------------------
W, H = 1100, 700
FOV_DEG = 90.0
NEAR = 0.05

DRAW_SNAPLINES = True
DRAW_NAMES = True
DRAW_DISTANCE = True
DRAW_BOX = True

# "Bot" body dimensions in world units (meters-ish)
BOT_HALF_WIDTH = 0.35
BOT_HEIGHT = 1.75

# ----------------------------
# Basic 3D math
# ----------------------------
@dataclass
class Vec3:
    x: float
    y: float
    z: float

    def __add__(self, o): return Vec3(self.x + o.x, self.y + o.y, self.z + o.z)
    def __sub__(self, o): return Vec3(self.x - o.x, self.y - o.y, self.z - o.z)
    def __mul__(self, s: float): return Vec3(self.x * s, self.y * s, self.z * s)

    def length(self) -> float:
        return math.sqrt(self.x*self.x + self.y*self.y + self.z*self.z)

def clamp(v, a, b): return max(a, min(b, v))

def rotate_y(v: Vec3, yaw_rad: float) -> Vec3:
    """Rotate around Y axis (up)."""
    c, s = math.cos(yaw_rad), math.sin(yaw_rad)
    return Vec3(v.x * c - v.z * s, v.y, v.x * s + v.z * c)

def rotate_x(v: Vec3, pitch_rad: float) -> Vec3:
    """Rotate around X axis (right)."""
    c, s = math.cos(pitch_rad), math.sin(pitch_rad)
    return Vec3(v.x, v.y * c - v.z * s, v.y * s + v.z * c)

# ----------------------------
# Camera + projection
# ----------------------------
@dataclass
class Camera:
    pos: Vec3
    yaw: float   # radians
    pitch: float # radians

def world_to_camera(p: Vec3, cam: Camera) -> Vec3:
    # translate into camera space, then apply inverse rotation
    v = p - cam.pos
    v = rotate_y(v, -cam.yaw)
    v = rotate_x(v, -cam.pitch)
    return v

def project(cam_p: Vec3) -> tuple[bool, tuple[int, int], float]:
    """
    Perspective projection.
    Returns: (visible, (sx,sy), depth_z)
    Camera looks down +Z in camera space here.
    """
    z = cam_p.z
    if z <= NEAR:
        return False, (0, 0), z

    fov_rad = math.radians(FOV_DEG)
    f = 1.0 / math.tan(fov_rad / 2.0)

    # Normalized device coords
    x_ndc = (cam_p.x * f) / z
    y_ndc = (cam_p.y * f) / z

    # Convert to screen (centered)
    sx = int((x_ndc * 0.5 + 0.5) * W)
    sy = int(((-y_ndc) * 0.5 + 0.5) * H)
    return True, (sx, sy), z

# ----------------------------
# Entities
# ----------------------------
@dataclass
class Bot:
    name: str
    pos: Vec3
    vel: Vec3

def bot_bbox_corners(bot: Bot) -> list[Vec3]:
    """
    Returns 8 corners of an upright axis-aligned bounding box for the bot:
    centered horizontally at bot.pos, with height upwards.
    """
    hw = BOT_HALF_WIDTH
    h = BOT_HEIGHT

    # Bottom at bot.pos.y, top at bot.pos.y + h
    y0 = bot.pos.y
    y1 = bot.pos.y + h
    x0, x1 = bot.pos.x - hw, bot.pos.x + hw
    z0, z1 = bot.pos.z - hw, bot.pos.z + hw

    return [
        Vec3(x0, y0, z0), Vec3(x1, y0, z0), Vec3(x0, y0, z1), Vec3(x1, y0, z1),
        Vec3(x0, y1, z0), Vec3(x1, y1, z0), Vec3(x0, y1, z1), Vec3(x1, y1, z1),
    ]

def screen_box_for_bot(bot: Bot, cam: Camera):
    """
    Project bbox corners. If any are visible, compute 2D bounding rect.
    """
    pts = []
    depths = []
    for c in bot_bbox_corners(bot):
        cam_p = world_to_camera(c, cam)
        ok, (sx, sy), z = project(cam_p)
        if ok and 0 <= sx < W and 0 <= sy < H:
            pts.append((sx, sy))
            depths.append(z)

    if len(pts) < 2:
        return None

    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    left, right = min(xs), max(xs)
    top, bottom = min(ys), max(ys)

    # A little padding helps readability
    pad = 2
    left -= pad; right += pad; top -= pad; bottom += pad

    avg_depth = sum(depths) / max(1, len(depths))
    return pygame.Rect(left, top, max(1, right - left), max(1, bottom - top)), avg_depth

# ----------------------------
# Demo world
# ----------------------------
def make_bots(n=8):
    bots = []
    for i in range(n):
        bots.append(Bot(
            name=f"BOT_{i+1}",
            pos=Vec3(random.uniform(-8, 8), 0.0, random.uniform(6, 22)),
            vel=Vec3(random.uniform(-0.6, 0.6), 0.0, random.uniform(-0.3, 0.3)),
        ))
    return bots

def main():
    pygame.init()
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Python ESP-style Overlay Demo (Safe)")

    font = pygame.font.SysFont("consolas", 18)
    clock = pygame.time.Clock()

    cam = Camera(pos=Vec3(0.0, 1.0, 0.0), yaw=0.0, pitch=0.0)
    bots = make_bots(10)

    running = True
    while running:
        dt = clock.tick(60) / 1000.0

        # ----- Input
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                running = False

        keys = pygame.key.get_pressed()

        # Camera look
        look_speed = 1.7  # rad/sec
        if keys[pygame.K_LEFT]:  cam.yaw -= look_speed * dt
        if keys[pygame.K_RIGHT]: cam.yaw += look_speed * dt
        if keys[pygame.K_UP]:    cam.pitch += look_speed * dt
        if keys[pygame.K_DOWN]:  cam.pitch -= look_speed * dt
        cam.pitch = clamp(cam.pitch, math.radians(-75), math.radians(75))

        # Camera move (WASD + QE)
        move_speed = 6.0
        forward = Vec3(math.sin(cam.yaw), 0.0, math.cos(cam.yaw))
        right = Vec3(math.cos(cam.yaw), 0.0, -math.sin(cam.yaw))

        move = Vec3(0, 0, 0)
        if keys[pygame.K_w]: move += forward
        if keys[pygame.K_s]: move -= forward
        if keys[pygame.K_d]: move += right
        if keys[pygame.K_a]: move -= right
        if keys[pygame.K_e]: move.y += 1.0
        if keys[pygame.K_q]: move.y -= 1.0
        cam.pos += move * (move_speed * dt)

        # ----- Update bots (simple wander + bounds)
        for b in bots:
            b.pos += b.vel * dt
            # keep them in a box
            if b.pos.x < -10 or b.pos.x > 10: b.vel.x *= -1
            if b.pos.z < 4 or b.pos.z > 26:   b.vel.z *= -1

        # ----- Draw background
        screen.fill((15, 15, 18))

        # Crosshair
        cx, cy = W // 2, H // 2
        pygame.draw.line(screen, (200, 200, 200), (cx - 8, cy), (cx + 8, cy), 2)
        pygame.draw.line(screen, (200, 200, 200), (cx, cy - 8), (cx, cy + 8), 2)

        # ----- Compute and draw ESP for visible bots
        overlays = []
        for b in bots:
            box_info = screen_box_for_bot(b, cam)
            if not box_info:
                continue
            rect, depth = box_info
            overlays.append((depth, b, rect))

        # Sort far -> near so nearer boxes draw on top
        overlays.sort(key=lambda t: t[0], reverse=True)

        for depth, b, rect in overlays:
            # Distance from camera to bot "chest" point
            chest_world = Vec3(b.pos.x, b.pos.y + BOT_HEIGHT * 0.6, b.pos.z)
            dist = (chest_world - cam.pos).length()

            # Box
            if DRAW_BOX:
                pygame.draw.rect(screen, (235, 235, 235), rect, 2)
                # A tiny "health bar" placeholder just to show UI ideas
                hb_h = rect.height
                hb_x = rect.left - 6
                hb_y = rect.top
                pygame.draw.rect(screen, (80, 80, 80), pygame.Rect(hb_x, hb_y, 4, hb_h), 0)

            # Snapline (bottom center screen -> box bottom center)
            if DRAW_SNAPLINES:
                x = rect.centerx
                y = rect.bottom
                pygame.draw.line(screen, (180, 180, 180), (W//2, H), (x, y), 1)

            # Label
            label_parts = []
            if DRAW_NAMES:
                label_parts.append(b.name)
            if DRAW_DISTANCE:
                label_parts.append(f"{dist:0.1f}m")
            if label_parts:
                text = "  ".join(label_parts)
                surf = font.render(text, True, (240, 240, 240))
                screen.blit(surf, (rect.left, rect.top - 20))

        # HUD
        hud = [
            "Controls: WASD move | QE up/down | Arrow keys look",
            f"Camera: pos=({cam.pos.x:0.1f},{cam.pos.y:0.1f},{cam.pos.z:0.1f})  yaw={math.degrees(cam.yaw)%360:0.0f}  pitch={math.degrees(cam.pitch):0.0f}",
            "This is a SAFE simulated ESP overlay demo (no game access).",
        ]
        for i, line in enumerate(hud):
            screen.blit(font.render(line, True, (170, 170, 170)), (12, 12 + i*20))

        pygame.display.flip()

    pygame.quit()

if __name__ == "__main__":
    main()
