import math
import random
import sys
from collections import deque
from functools import lru_cache

import pygame

import combat
import dungeon_map
import monsters as monster_types
import touch_controls

SCREEN_WIDTH = 800
SCREEN_HEIGHT = 700
FPS = 60
MOBILE_RENDER_HEIGHT = 540
TITLE_POSITION = (36, 4)
HUD_STATUS_Y = 55
MESSAGE_CONTROL_GAP = 6
MESSAGE_DURATION = 1.5
PLAYER_SPEED = 190
PLAYER_SIZE = 26
PLAYER_COLLISION_INSET = 2
MAX_HP = combat.MAX_HP
BACKGROUND = (13, 15, 20)
FLOOR = (34, 36, 42)
FLOOR_LINE = (43, 45, 51)
WALL = (83, 75, 68)
WALL_EDGE = (130, 111, 87)
TEXT = (225, 219, 202)
MUTED_TEXT = (157, 157, 157)
HEART_COLOR = (224, 92, 92)
HEART_EMPTY = (92, 68, 68)
SUCCESS_TEXT = (255, 224, 161)
LASER_COLOR = (92, 210, 255)
KEY_COLOR = (255, 210, 74)
SPEED_COLOR = (82, 220, 190)
SHIELD_COLOR = (122, 154, 255)
LASER_SPEED = 520
LASER_COOLDOWN = 0.55
SPEED_DURATION = 8.0
SHIELD_DURATION = 8.0
ATTACK_ANIMATION_DURATION = 0.25
ATTACK_HITSTOP_DURATION = 0.045
SWORD_TRAIL_DURATION = 0.2
SWORD_TRAIL_SIZE = 96
_effect_timer_font = None
_sword_effect_surfaces = {}


@lru_cache(maxsize=512)
def render_text(font, text, color=TEXT):
    return font.render(text, True, color)


class AdaptiveFrameRate:
    """Keep 60 FPS when rendering can sustain it; otherwise use 30 FPS."""

    def __init__(self):
        self.target_fps = FPS
        self._slow_frames = deque(maxlen=45)
        self._fast_frames = 0

    def update(self, render_time_ms):
        if self.target_fps == FPS:
            self._slow_frames.append(render_time_ms > 18)
            if len(self._slow_frames) == self._slow_frames.maxlen and sum(self._slow_frames) >= 27:
                self.target_fps = 30
                self._slow_frames.clear()
            return self.target_fps

        if render_time_ms < 11:
            self._fast_frames += 1
            if self._fast_frames >= 300:
                self.target_fps = FPS
                self._fast_frames = 0
                self._slow_frames.clear()
        else:
            self._fast_frames = 0
        return self.target_fps


def get_mobile_render_size(display_size):
    width, height = display_size
    aspect_ratio = width / max(1, height)
    return round(MOBILE_RENDER_HEIGHT * aspect_ratio), MOBILE_RENDER_HEIGHT


def start_message(text):
    return text, MESSAGE_DURATION


def advance_message(message, remaining, delta_time):
    remaining = max(0.0, remaining - delta_time)
    if remaining <= 1e-6:
        return "", 0.0
    return message, remaining


class LaserProjectile:
    def __init__(self, position, direction, world_scale=1.0):
        self.world_scale = max(0.1, world_scale)
        self.direction = pygame.Vector2(direction)
        if self.direction.length_squared() == 0:
            self.direction.update(1, 0)
        else:
            self.direction.normalize_ip()
        size = max(4, round(8 * self.world_scale))
        self.rect = pygame.Rect(0, 0, size, size)
        self.rect.center = (round(position.x), round(position.y))
        self.active = True

    def update(self, delta_time, walls):
        if not self.active:
            return
        self.rect.x += round(self.direction.x * LASER_SPEED * self.world_scale * delta_time)
        self.rect.y += round(self.direction.y * LASER_SPEED * self.world_scale * delta_time)
        if any(self.rect.colliderect(wall) for wall in walls):
            self.active = False

    def collides_with(self, target_rect):
        return self.active and self.rect.colliderect(target_rect)

    def draw(self, screen):
        if self.active:
            pygame.draw.circle(screen, LASER_COLOR, self.rect.center, max(2, round(7 * self.world_scale)))
            pygame.draw.circle(screen, (210, 245, 255), self.rect.center, max(1, round(3 * self.world_scale)))


def create_synth_sound(kind):
    """Generate short game sounds at runtime, with no external audio files."""
    try:
        pygame.mixer.init(frequency=22050, size=-16, channels=1)
    except pygame.error:
        return None

    sample_rate = 22050
    duration = 0.16 if kind == "sword" else 0.11
    sample_count = int(sample_rate * duration)
    sound_buffer = bytearray()
    random.seed(kind)

    for index in range(sample_count):
        time = index / sample_rate
        decay = max(0.0, 1.0 - time / duration)
        if kind == "sword":
            frequency = 520 - time * 1700
            wave = math.sin(2 * math.pi * frequency * time)
            noise = random.uniform(-0.28, 0.28)
            value = int(2800 * decay * (0.72 * wave + 0.28 * noise))
        else:
            frequency = 950 - time * 5200
            wave = math.sin(2 * math.pi * max(180, frequency) * time)
            value = int(3600 * decay * (0.78 * wave + 0.22 * random.uniform(-1.0, 1.0)))
        value = max(-32767, min(32767, value))
        sound_buffer.extend(int(value).to_bytes(2, byteorder="little", signed=True))

    try:
        return pygame.mixer.Sound(buffer=bytes(sound_buffer))
    except (pygame.error, ValueError):
        return None


def draw_hearts(screen, small_font, hp=MAX_HP):
    width = screen.get_width()
    scale = get_ui_scale(screen.get_size())
    screen.blit(render_text(small_font, "체력"), (width - round(164 * scale), round(13 * scale)))
    for index in range(MAX_HP):
        x, y = width - round(105 * scale) + round(index * 25 * scale), round(25 * scale)
        color = HEART_COLOR if index < hp else HEART_EMPTY
        radius = max(4, round(7 * scale))
        half = max(3, round(5 * scale))
        pygame.draw.circle(screen, color, (x - half, y), radius)
        pygame.draw.circle(screen, color, (x + half, y), radius)
        pygame.draw.polygon(
            screen,
            color,
            ((x - round(12 * scale), y + round(2 * scale)),
             (x + round(12 * scale), y + round(2 * scale)),
             (x, y + round(13 * scale))),
        )
    screen.blit(
        render_text(small_font, f"{max(0, hp)}/{MAX_HP}"),
        (width - round(42 * scale), round(15 * scale)),
    )


def get_ui_scale(screen_size):
    width, _ = screen_size
    return max(0.65, min(width / SCREEN_WIDTH, 1.4))


def get_room_rect(screen_size):
    width, height = screen_size
    scale = get_ui_scale(screen_size)
    compact = width < 720
    margin = round((18 if compact else 36) * scale)
    if compact:
        top, bottom = round(154 * scale), round(166 * scale)
    elif width / max(1, height) >= 1.6:
        top, bottom = round(84 * scale), round(74 * scale)
    else:
        top, bottom = round(96 * scale), round(166 * scale)
    return pygame.Rect(
        margin,
        top,
        max(1, width - margin * 2),
        max(1, height - top - bottom),
    )


def get_world_scale(stage_index, floor_rect):
    return (
        dungeon_map.get_tile_size(stage_index, floor_rect)
        / dungeon_map.get_tile_size(stage_index)
    )


def draw_adventurer(screen, player_rect, facing_left=False, walking=False, animation_time=0.0,
                    attack_direction=None, attack_time_remaining=0.0):
    scale = max(0.35, player_rect.width / PLAYER_SIZE)
    body_color = (119, 31, 42) if facing_left else (190, 43, 55)
    body = pygame.Rect(0, 0, max(7, round(18 * scale)), max(9, round(24 * scale)))
    body.center = player_rect.center
    pygame.draw.ellipse(
        screen,
        (34, 28, 29),
        (body.left - round(3 * scale), body.bottom - round(scale),
         body.width + round(6 * scale), max(2, round(8 * scale))),
    )
    pygame.draw.rect(
        screen,
        (47, 28, 34),
        body.inflate(round(4 * scale), round(4 * scale)),
        border_radius=max(1, round(5 * scale)),
    )
    pygame.draw.rect(screen, body_color, body)
    pygame.draw.line(
        screen,
        (226, 180, 122),
        (body.centerx, body.top + round(9 * scale)),
        (body.centerx, body.bottom - round(4 * scale)),
        max(1, round(2 * scale)),
    )
    head_y = body.top + round(4 * scale)
    pygame.draw.circle(screen, (78, 43, 36), (body.centerx, head_y), max(2, round(6 * scale)))
    pygame.draw.circle(screen, (239, 184, 135), (body.centerx, head_y), max(2, round(5 * scale)))
    eye_x = body.centerx + round((-2 if facing_left else 2) * scale)
    pygame.draw.circle(screen, (45, 37, 34), (eye_x, head_y), max(1, round(scale)))
    foot_y = body.bottom - round(2 * scale)
    foot_shift = round(3 * scale) if walking and int(animation_time / 0.14) % 2 else 0
    pygame.draw.line(
        screen, (74, 48, 37),
        (body.left + round(4 * scale), foot_y),
        (body.left + foot_shift, foot_y + round(5 * scale)),
        max(1, round(3 * scale)),
    )
    pygame.draw.line(
        screen, (74, 48, 37),
        (body.right - round(5 * scale), foot_y),
        (body.right - round(4 * scale) - foot_shift, foot_y + round(5 * scale)),
        max(1, round(3 * scale)),
    )
    if attack_direction is not None and attack_time_remaining > 0:
        direction = pygame.Vector2(attack_direction)
        if direction.length_squared() == 0:
            direction.update(1, 0)
        direction.normalize_ip()
        end = pygame.Vector2(player_rect.center) + direction * 31 * scale
        pygame.draw.line(screen, (230, 230, 240), player_rect.center, end, max(1, round(4 * scale)))
    else:
        facing = -1 if facing_left else 1
        pygame.draw.line(
            screen, (220, 229, 232), body.center,
            (body.centerx + round(facing * 15 * scale), body.centery),
            max(1, round(3 * scale)),
        )


def draw_sword_energy(screen, player_rect, attack_direction, time_remaining):
    if time_remaining <= 0:
        return
    direction = pygame.Vector2(attack_direction)
    if direction.length_squared() == 0:
        direction.update(1, 0)
    direction.normalize_ip()
    alpha = max(0, min(255, round(255 * time_remaining / SWORD_TRAIL_DURATION)))
    scale = max(0.35, player_rect.width / PLAYER_SIZE)
    trail_size = max(34, round(SWORD_TRAIL_SIZE * scale))
    effect = _sword_effect_surfaces.get(trail_size)
    if effect is None:
        effect = pygame.Surface((trail_size, trail_size), pygame.SRCALPHA)
        _sword_effect_surfaces[trail_size] = effect
    effect.fill((0, 0, 0, 0))
    center = pygame.Vector2(trail_size / 2, trail_size / 2)
    points = [tuple(center + direction.rotate(angle) * radius) for angle, radius in
              [(-65, 34 * scale), (-35, 29 * scale), (0, 27 * scale), (35, 29 * scale),
               (65, 34 * scale), (45, 22 * scale), (0, 20 * scale), (-45, 22 * scale)]]
    pygame.draw.polygon(effect, (255, 174, 24, alpha), points)
    effect_rect = effect.get_rect(center=(player_rect.centerx + round(direction.x * 5 * scale),
                                          player_rect.centery + round(direction.y * 5 * scale)))
    screen.blit(effect, effect_rect)


def update_sprite_facing(facing_left, direction):
    if direction.x < 0:
        return True
    if direction.x > 0:
        return False
    return facing_left


def advance_attack_animation(delta_time, time_remaining, hitstop_remaining, hitstop_applied):
    if time_remaining <= 0:
        return 0.0, 0.0, hitstop_applied
    if hitstop_remaining > 0:
        return time_remaining, max(0.0, hitstop_remaining - delta_time), hitstop_applied
    next_time = max(0.0, time_remaining - delta_time)
    midpoint = ATTACK_ANIMATION_DURATION / 2
    if not hitstop_applied and time_remaining > midpoint >= next_time:
        return midpoint, ATTACK_HITSTOP_DURATION, True
    return next_time, 0.0, hitstop_applied


def get_movement_direction(keys):
    horizontal = int(keys[pygame.K_RIGHT] or keys[pygame.K_d]) - int(keys[pygame.K_LEFT] or keys[pygame.K_a])
    vertical = int(keys[pygame.K_DOWN] or keys[pygame.K_s]) - int(keys[pygame.K_UP] or keys[pygame.K_w])
    direction = pygame.Vector2(horizontal, vertical)
    if direction.length_squared() > 0:
        direction.normalize_ip()
    return direction


def clamp_player_position(position, bounds, size):
    position.x = max(bounds.left + size / 2, min(position.x, bounds.right - size / 2))
    position.y = max(bounds.top + size / 2, min(position.y, bounds.bottom - size / 2))


def move_player(player, player_position, direction, delta_time, floor_rect, walls,
                speed=PLAYER_SPEED, monsters=()):
    if direction.length_squared() == 0:
        return
    movement = direction * speed * delta_time
    steps = max(1, math.ceil(max(abs(movement.x), abs(movement.y))))
    step_x = movement.x / steps
    step_y = movement.y / steps
    collision_rect = player.inflate(-2 * PLAYER_COLLISION_INSET, -2 * PLAYER_COLLISION_INSET)
    swept_rect = collision_rect.union(
        collision_rect.move(round(movement.x), round(movement.y))
    ).inflate(2, 2)
    nearby_walls = [wall for wall in walls if swept_rect.colliderect(wall)]
    nearby_monsters = [
        monster for monster in monsters
        if monster.alive and swept_rect.colliderect(monster.rect)
    ]

    for axis, step in ((0, step_x), (1, step_y)):
        if step == 0:
            continue
        for _ in range(steps):
            previous_position = player_position[axis]
            player_position[axis] += step
            clamp_player_position(player_position, floor_rect, player.width)
            player.center = (round(player_position.x), round(player_position.y))
            collision_rect.center = player.center
            blocked_by_wall = any(
                collision_rect.colliderect(wall) for wall in nearby_walls
            )
            blocked_by_monster = any(
                collision_rect.colliderect(monster.rect)
                for monster in nearby_monsters
            )
            if blocked_by_wall or blocked_by_monster:
                player_position[axis] = previous_position
                player.center = (round(player_position.x), round(player_position.y))
                collision_rect.center = player.center


def reset_game(player, player_position, start_rect):
    player.center = start_rect.center
    player_position.update(player.center)
    return False


def can_advance_from_exit(player_rect, exit_rect, stage_index, key_collected):
    return (
        exit_rect is not None
        and stage_index < dungeon_map.BOSS_STAGE_INDEX
        and key_collected
        and player_rect.colliderect(exit_rect)
    )


def format_clear_time(total_seconds):
    total_seconds = max(0, int(total_seconds))
    hours, remainder = divmod(total_seconds, 3600)
    minutes, seconds = divmod(remainder, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}" if hours else f"{minutes:02d}:{seconds:02d}"


def draw_key(screen, rect):
    center = rect.center
    scale = max(0.35, rect.width / 40)
    pygame.draw.circle(
        screen, KEY_COLOR,
        (center[0] - round(5 * scale), center[1] - round(4 * scale)),
        max(2, round(5 * scale)),
    )
    pygame.draw.line(
        screen, KEY_COLOR,
        (center[0], center[1] - round(scale)),
        (center[0] + round(9 * scale), center[1] + round(8 * scale)),
        max(1, round(4 * scale)),
    )
    pygame.draw.line(
        screen, KEY_COLOR,
        (center[0] + round(6 * scale), center[1] + round(5 * scale)),
        (center[0] + round(9 * scale), center[1] + round(2 * scale)),
        max(1, round(3 * scale)),
    )


def draw_item(screen, item_type, rect):
    cx, cy = rect.center
    scale = max(0.35, rect.width / 40)
    if item_type == "H":
        pygame.draw.circle(
            screen, HEART_COLOR, (cx - round(5 * scale), cy - round(3 * scale)),
            max(2, round(6 * scale)),
        )
        pygame.draw.circle(
            screen, HEART_COLOR, (cx + round(5 * scale), cy - round(3 * scale)),
            max(2, round(6 * scale)),
        )
        pygame.draw.polygon(
            screen, HEART_COLOR,
            ((cx - round(11 * scale), cy), (cx + round(11 * scale), cy),
             (cx, cy + round(13 * scale))),
        )
    elif item_type == "P":
        inset = round(8 * scale)
        pygame.draw.rect(
            screen, SPEED_COLOR, rect.inflate(-inset, -inset),
            border_radius=max(1, round(5 * scale)),
        )
        pygame.draw.polygon(
            screen, (235, 255, 245),
            ((cx - round(5 * scale), cy - round(8 * scale)),
             (cx + round(7 * scale), cy),
             (cx - round(scale), cy + round(8 * scale)),
             (cx - round(scale), cy + round(2 * scale)),
             (cx - round(8 * scale), cy + round(2 * scale))),
        )
    elif item_type == "B":
        inset = round(7 * scale)
        pygame.draw.rect(
            screen, SHIELD_COLOR, rect.inflate(-inset, -inset),
            border_radius=max(1, round(5 * scale)),
        )
        pygame.draw.polygon(
            screen, (210, 245, 255),
            ((cx, cy - round(10 * scale)), (cx + round(8 * scale), cy - round(6 * scale)),
             (cx + round(6 * scale), cy + round(6 * scale)),
             (cx, cy + round(11 * scale)),
             (cx - round(6 * scale), cy + round(6 * scale)),
             (cx - round(8 * scale), cy - round(6 * scale))),
        )
    elif item_type == "G":
        pygame.draw.rect(
            screen, (64, 78, 112),
            (cx - round(10 * scale), cy - round(5 * scale),
             max(2, round(23 * scale)), max(2, round(10 * scale))),
        )
        pygame.draw.rect(
            screen, LASER_COLOR,
            (cx + round(7 * scale), cy - round(2 * scale),
             max(1, round(9 * scale)), max(1, round(4 * scale))),
        )
        pygame.draw.rect(
            screen, (48, 58, 90),
            (cx - round(3 * scale), cy + round(4 * scale),
             max(1, round(7 * scale)), max(2, round(10 * scale))),
        )


def draw_active_effects(screen, small_font, speed_remaining, shield_remaining, compact=False):
    global _effect_timer_font
    effects = (("P", speed_remaining), ("B", shield_remaining))
    scale = get_ui_scale(screen.get_size())
    for index, (kind, remaining) in enumerate(effects):
        if remaining <= 0:
            continue
        size = max(18, round(30 * scale))
        rect = pygame.Rect(0, 0, size, size)
        if compact:
            rect.center = (
                screen.get_width() // 2 + round((index * 48 - 24) * scale),
                round(116 * scale),
            )
        else:
            rect.center = (round((515 + index * 55) * scale), round(24 * scale))
        draw_item(screen, kind, rect)
        if _effect_timer_font is None:
            _effect_timer_font = touch_controls.load_ui_font(max(12, round(16 * scale)))
        label = render_text(_effect_timer_font, f"{remaining:.1f}초")
        screen.blit(label, label.get_rect(center=(rect.centerx, rect.bottom + round(5 * scale))))


def draw_dungeon_gate(screen, rect):
    frame = rect.inflate(-3, -3)
    opening = frame.inflate(-6, -6)
    pygame.draw.rect(screen, (120, 98, 72), frame, border_radius=5)
    pygame.draw.rect(screen, (30, 30, 33), opening, border_radius=4)
    door = opening.inflate(-3, -2)
    pygame.draw.rect(screen, (91, 58, 39), door)
    pygame.draw.line(screen, (139, 91, 53), (door.left + door.width // 3, door.top), (door.left + door.width // 3, door.bottom), 2)
    pygame.draw.line(screen, (62, 43, 34), (door.left + 2 * door.width // 3, door.top), (door.left + 2 * door.width // 3, door.bottom), 2)
    pygame.draw.line(screen, (190, 170, 130), (door.left, door.centery), (door.right, door.centery), 2)
    pygame.draw.circle(screen, KEY_COLOR, (door.right - 4, door.centery), 2)
    pygame.draw.rect(screen, (205, 179, 126), frame, 2, border_radius=5)


def draw_reward_chest(screen, rect):
    pygame.draw.rect(screen, (94, 52, 31), rect, border_radius=3)
    pygame.draw.rect(screen, (194, 127, 54), rect, 3, border_radius=3)
    pygame.draw.rect(screen, (218, 172, 76), (rect.centerx - 4, rect.centery - 3, 8, 10))
    pygame.draw.circle(screen, (255, 226, 130), (rect.centerx, rect.centery + 1), 2)


def draw_cave_tile(screen, rect, tile, column, row):
    seed = (column * 92821 + row * 68917) & 0xFFFFFFFF
    scale = max(0.35, min(rect.width, rect.height) / 40)

    def detail(value):
        return max(1, round(value * scale))

    def scaled(value):
        return round(value * scale)

    if tile == "#":
        pygame.draw.rect(screen, (47, 42, 42), rect)
        inset = detail(2 + seed % 4)
        points = ((rect.left + inset, rect.top + detail(4)),
                  (rect.left + rect.width // 3, rect.top + inset),
                  (rect.right - detail(4), rect.top + detail(3 + seed % 5)),
                  (rect.right - inset, rect.top + rect.height // 2),
                  (rect.right - detail(4), rect.bottom - detail(4)),
                  (rect.left + rect.width // 2, rect.bottom - inset),
                  (rect.left + detail(3), rect.bottom - detail(3)),
                  (rect.left + inset, rect.top + rect.height // 2))
        pygame.draw.polygon(screen, (78, 67, 59), points)
        pygame.draw.lines(screen, (119, 96, 73), True, points, detail(2))
        pygame.draw.line(
            screen,
            (48, 45, 43),
            (rect.left + detail(6), rect.top + rect.height // 2),
            (rect.left + rect.width // 2, rect.top + detail(8)),
            detail(2),
        )
        pygame.draw.polygon(screen, (56, 76, 52),
                            ((rect.left + detail(4), rect.bottom - detail(5)),
                             (rect.left + detail(12 + seed % 8), rect.bottom - detail(7)),
                             (rect.left + detail(17), rect.bottom - detail(2))))
        for i in range(3):
            margin_x = detail(5)
            margin_y = detail(5)
            x = rect.left + margin_x + (seed >> (i * 3) & 0xF) % max(1, rect.width - margin_x * 2)
            y = rect.top + margin_y + (seed >> (i * 5 + 2) & 0xF) % max(1, rect.height - margin_y * 2)
            pygame.draw.circle(screen, (104, 85, 68), (x, y), 1 + (seed >> i & 1))
    else:
        pygame.draw.rect(screen, (31, 39, 38), rect)
        inner_inset = detail(3)
        rect_inset = rect.inflate(-inner_inset, -inner_inset)
        pygame.draw.rect(screen, (42, 51, 47), rect_inset)
        pygame.draw.line(
            screen,
            (54, 63, 54),
            (rect.left + detail(5), rect.top + detail(9)),
            (rect.left + detail(12 + seed % 12), rect.top + detail(7 + seed % 5)),
            1,
        )
        pygame.draw.line(
            screen,
            (26, 33, 33),
            (rect.left + detail(9), rect.bottom - detail(5)),
            (rect.left + detail(15 + seed % 10), rect.bottom - detail(13)),
            1,
        )
        if seed % 7 == 0:
            pygame.draw.circle(
                screen,
                (52, 91, 72),
                (rect.centerx + scaled(seed % 9 - 4), rect.centery),
                detail(2),
            )
        if row > 0 and seed % 11 == 0:
            pygame.draw.polygon(screen, (73, 82, 68),
                                ((rect.centerx - detail(5), rect.top + detail(1)),
                                 (rect.centerx + detail(5), rect.top + detail(1)),
                                 (rect.centerx, rect.top + detail(9))))
    pygame.draw.rect(screen, (20, 25, 26), rect, 1)


def create_stage_tile_layer(floor_rect, stage_index):
    tile_layer = pygame.Surface(floor_rect.size, pygame.SRCALPHA)
    for row, line in enumerate(dungeon_map.get_stage_map(stage_index)):
        for column, tile in enumerate(line):
            rect = dungeon_map.tile_rect(column, row, floor_rect, stage_index)
            draw_cave_tile(
                tile_layer,
                rect.move(-floor_rect.left, -floor_rect.top),
                tile,
                column,
                row,
            )
    return tile_layer


def draw_cave_frame(screen, room_rect):
    pygame.draw.rect(screen, (12, 16, 18), room_rect, border_radius=12)
    pygame.draw.rect(screen, (67, 59, 49), room_rect, 3, border_radius=12)
    pygame.draw.rect(screen, (109, 87, 61), room_rect.inflate(-8, -8), 1, border_radius=9)
    for x, y in (
        (room_rect.left + 5, room_rect.top + 5),
        (room_rect.right - 6, room_rect.top + 5),
        (room_rect.left + 5, room_rect.bottom - 6),
        (room_rect.right - 6, room_rect.bottom - 6),
    ):
        pygame.draw.circle(screen, (29, 34, 33), (x, y), 5)
        pygame.draw.circle(screen, (116, 95, 67), (x, y), 2)


def draw_hud_chip(screen, font, text, rect, color=TEXT):
    pygame.draw.rect(screen, (28, 34, 34), rect, border_radius=8)
    pygame.draw.rect(screen, (72, 76, 65), rect, 1, border_radius=8)
    label = render_text(font, text, color)
    label_rect = label.get_rect(midleft=(rect.left + max(6, rect.height // 3), rect.centery))
    previous_clip = screen.get_clip()
    screen.set_clip(rect.inflate(-8, -4))
    screen.blit(label, label_rect)
    screen.set_clip(previous_clip)


def draw_cave_banner(screen, title, subtitle, center):
    title_rect = title.get_rect(center=center)
    subtitle_rect = subtitle.get_rect(midtop=(center[0], title_rect.bottom + 5))
    panel_rect = title_rect.union(subtitle_rect).inflate(28, 18)
    pygame.draw.rect(screen, (17, 22, 22), panel_rect, border_radius=12)
    pygame.draw.rect(screen, (123, 99, 65), panel_rect, 2, border_radius=12)
    screen.blit(title, title_rect)
    screen.blit(subtitle, subtitle_rect)


def draw_dungeon(screen, title_font, small_font, room_rect, hp=MAX_HP, game_over=False,
                 stage_index=0, key_collected=False, laser_collected=False,
                 speed_remaining=0.0, shield_remaining=0.0, message="",
                 final_cleared=False, elapsed_time=0.0, exit_rect=None,
                 screen_shake_x=0, screen_shake_y=0, stage_tile_layers=None):
    width, height = screen.get_size()
    scale = get_ui_scale((width, height))
    compact = width < 720
    header_height = round((150 if compact else 87) * scale)
    margin = max(12, round(18 * scale))
    screen.fill(BACKGROUND)
    header_rect = pygame.Rect(margin, 5, width - margin * 2, header_height)
    pygame.draw.rect(screen, (18, 22, 23), header_rect, border_radius=13)
    pygame.draw.rect(screen, (76, 69, 57), header_rect, 2, border_radius=13)
    screen.blit(
        render_text(title_font, "던전 탈출"),
        (round(TITLE_POSITION[0] * scale), round(TITLE_POSITION[1] * scale)),
    )
    draw_hearts(screen, small_font, hp)
    if compact:
        available_width = width - margin * 2
        chip_height = max(20, round(29 * scale))
        row_one_y = round(52 * scale)
        row_two_y = round(84 * scale)
        stage_rect = pygame.Rect(margin, row_one_y, round(available_width * 0.34), chip_height)
        objective_rect = pygame.Rect(
            stage_rect.right + round(6 * scale),
            row_one_y,
            available_width - stage_rect.width - round(6 * scale),
            chip_height,
        )
        weapon_rect = pygame.Rect(margin, row_two_y, round(available_width * 0.40), chip_height)
        time_rect = pygame.Rect(
            weapon_rect.right + round(6 * scale),
            row_two_y,
            available_width - weapon_rect.width - round(6 * scale),
            chip_height,
        )
    else:
        chip_height = round(29 * scale)
        stage_rect = pygame.Rect(round(32 * scale), round(HUD_STATUS_Y * scale),
                                 round(151 * scale), chip_height)
        objective_rect = pygame.Rect(round(192 * scale), round(HUD_STATUS_Y * scale),
                                     round(235 * scale), chip_height)
        weapon_rect = pygame.Rect(round(436 * scale), round(HUD_STATUS_Y * scale),
                                  round(142 * scale), chip_height)
        time_rect = pygame.Rect(round(586 * scale), round(HUD_STATUS_Y * scale),
                                round(180 * scale), chip_height)
    draw_hud_chip(
        screen, small_font,
        f"구역 {stage_index + 1} / {dungeon_map.get_stage_count()}",
        stage_rect,
    )
    if stage_index >= dungeon_map.BOSS_STAGE_INDEX:
        objective = "목표  마법사 처치"
        objective_color = SUCCESS_TEXT
    elif key_collected:
        objective = "목표  출구로 이동"
        objective_color = KEY_COLOR
    else:
        objective = "목표  열쇠 찾기"
        objective_color = TEXT
    draw_hud_chip(
        screen,
        small_font,
        objective,
        objective_rect,
        objective_color,
    )
    if stage_index < dungeon_map.BOSS_STAGE_INDEX:
        weapon = "장비  레이저" if laser_collected else "장비  검"
        weapon_color = LASER_COLOR if laser_collected else MUTED_TEXT
    else:
        weapon = "보스 전투"
        weapon_color = SUCCESS_TEXT
    draw_hud_chip(
        screen,
        small_font,
        weapon,
        weapon_rect,
        weapon_color,
    )
    draw_hud_chip(
        screen,
        small_font,
        f"시간  {format_clear_time(elapsed_time)}",
        time_rect,
    )
    draw_active_effects(screen, small_font, speed_remaining, shield_remaining, compact)

    draw_cave_frame(screen, room_rect.move(screen_shake_x, screen_shake_y))
    floor_inset = round(18 * scale)
    floor_base = room_rect.inflate(-floor_inset, -floor_inset)
    floor = floor_base.move(screen_shake_x, screen_shake_y)
    pygame.draw.rect(screen, (21, 28, 29), floor)
    if stage_tile_layers is None:
        for row, line in enumerate(dungeon_map.get_stage_map(stage_index)):
            for column, tile in enumerate(line):
                rect = dungeon_map.tile_rect(column, row, floor, stage_index)
                draw_cave_tile(
                    screen,
                    rect.move(-screen_shake_x, -screen_shake_y),
                    tile,
                    column,
                    row,
                )
    else:
        layer_index = max(0, min(stage_index, len(stage_tile_layers) - 1))
        screen.blit(stage_tile_layers[layer_index], floor_base.topleft)
    if exit_rect is not None:
        draw_dungeon_gate(screen, exit_rect.move(screen_shake_x, screen_shake_y))

    controls_text = (
        "조이스틱 이동   공격 버튼"
        if compact
        else "이동 WASD / 방향키   공격 SPACE   재시작 R   종료 ESC"
    )
    controls = render_text(small_font, controls_text)
    controls_rect = controls.get_rect(
        midbottom=(screen.get_width() // 2, screen.get_height() - 6)
    )
    pygame.draw.rect(
        screen,
        (18, 22, 23),
        controls_rect.inflate(22, 12),
        border_radius=9,
    )
    pygame.draw.rect(
        screen,
        (67, 59, 49),
        controls_rect.inflate(22, 12),
        1,
        border_radius=9,
    )
    screen.blit(controls, controls_rect)
    if final_cleared:
        title = render_text(title_font, "모든 구역 정복!", SUCCESS_TEXT)
        label = render_text(
            small_font,
            f"기록 시간: {format_clear_time(elapsed_time)}",
        )
        draw_cave_banner(
            screen,
            title,
            label,
            (screen.get_width() // 2, room_rect.top + 44),
        )
    elif game_over:
        title = render_text(title_font, "게임 오버", SUCCESS_TEXT)
        draw_cave_banner(
            screen,
            title,
            render_text(small_font, "R 다시 도전   ESC 나가기"),
            (screen.get_width() // 2, room_rect.top + 44),
        )
    if message:
        label = render_text(small_font, message, SUCCESS_TEXT)
        message_rect = label.get_rect(
            midbottom=(
                screen.get_width() // 2,
                controls_rect.top - MESSAGE_CONTROL_GAP,
            )
        )
        pygame.draw.rect(
            screen,
            (18, 24, 22),
            message_rect.inflate(24, 14),
            border_radius=10,
        )
        pygame.draw.rect(
            screen,
            (113, 101, 69),
            message_rect.inflate(24, 14),
            1,
            border_radius=10,
        )
        screen.blit(label, message_rect)


def main():
    global _effect_timer_font
    pygame.init()
    if sys.platform == "android":
        display_surface = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        screen = pygame.Surface(
            get_mobile_render_size(display_surface.get_size())
        ).convert()
    else:
        display_surface = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
        screen = display_surface
    pygame.display.set_caption("Dungeon Escape")
    clock = pygame.time.Clock()
    frame_rate = AdaptiveFrameRate()
    touch_input = touch_controls.TouchControls(screen.get_size())
    scale = get_ui_scale(screen.get_size())
    title_font = touch_controls.load_ui_font(max(24, round(36 * scale)), bold=True)
    small_font = touch_controls.load_ui_font(max(14, round(22 * scale)))
    _effect_timer_font = touch_controls.load_ui_font(max(12, round(16 * scale)))
    room_rect = get_room_rect(screen.get_size())
    floor_inset = round(18 * scale)
    floor_rect = room_rect.inflate(-floor_inset, -floor_inset)
    stage_tile_layers = tuple(
        create_stage_tile_layer(floor_rect, stage_index)
        for stage_index in range(dungeon_map.get_stage_count())
    )
    player = pygame.Rect(0, 0, PLAYER_SIZE, PLAYER_SIZE)
    player_position = pygame.Vector2()
    combat_system = combat.CombatSystem()
    world_scale = 1.0
    stage_index = 0
    key_collected = laser_collected = final_cleared = False
    speed_remaining = laser_cooldown = elapsed = 0.0
    projectiles = []
    hostile_projectiles = []
    message = ""
    message_remaining = 0.0
    attack_remaining = 0.0
    attack_direction = pygame.Vector2(1, 0)
    facing_left = False
    reward_chest = None
    screen_shake_remaining = 0.0
    screen_shake_seed = random.Random()
    sword_sound = create_synth_sound("sword")
    laser_sound = create_synth_sound("laser")

    def show_message(text):
        nonlocal message, message_remaining
        message, message_remaining = start_message(text)

    def load_stage():
        nonlocal start_rect, exit_rect, walls, key_rects, item_rects, stage_monsters
        nonlocal reward_chest, world_scale
        world_scale = get_world_scale(stage_index, floor_rect)
        combat_system.set_world_scale(world_scale)
        player.size = (max(10, round(PLAYER_SIZE * world_scale)),) * 2
        start_rect, exit_rect = dungeon_map.get_special_tiles(floor_rect, stage_index)
        walls = dungeon_map.get_wall_rects(floor_rect, stage_index)
        objects = dungeon_map.get_object_rects(floor_rect, stage_index)
        key_rects = list(objects.get("K", []))
        item_rects = {key: list(value) for key, value in objects.items() if key != "K"}
        stage_monsters = [
            monster_types.create_monster(kind, rect, world_scale)
            for kind, rect in dungeon_map.get_monster_spawns(floor_rect, stage_index)
        ]
        reward_chest = None
        player.center = start_rect.center
        player_position.update(player.center)

    start_rect = exit_rect = pygame.Rect(0, 0, 1, 1)
    walls, key_rects, item_rects, stage_monsters = [], [], {}, []
    load_stage()
    layout_size = screen.get_size()
    display_size = display_surface.get_size()

    def adapt_to_screen_size(new_size):
        nonlocal room_rect, floor_rect, stage_tile_layers, title_font, small_font
        nonlocal layout_size, key_rects, item_rects, reward_chest
        global _effect_timer_font
        if tuple(new_size) == layout_size:
            return

        old_tile_size = dungeon_map.get_tile_size(stage_index, floor_rect)
        old_origin = dungeon_map.get_tile_origin(floor_rect, stage_index)

        def map_position(point):
            return (
                (point[0] - old_origin.x) / old_tile_size,
                (point[1] - old_origin.y) / old_tile_size,
            )

        def map_cell(rect, origin=old_origin, tile_size=old_tile_size):
            position = (
                (rect.centerx - origin.x) / tile_size,
                (rect.centery - origin.y) / tile_size,
            )
            return round(position[0] - 0.5), round(position[1] - 0.5)

        player_map_position = map_position(player_position)
        remaining_key_cells = {map_cell(rect) for rect in key_rects}
        remaining_item_cells = {
            kind: {map_cell(rect) for rect in rects}
            for kind, rects in item_rects.items()
        }
        monster_hp = [monster.hp for monster in stage_monsters]
        chest_position = map_position(reward_chest.center) if reward_chest else None

        layout_size = tuple(new_size)
        touch_input.resize(layout_size)
        scale = get_ui_scale(layout_size)
        room_rect = get_room_rect(layout_size)
        floor_inset = round(18 * scale)
        floor_rect = room_rect.inflate(-floor_inset, -floor_inset)
        title_font = touch_controls.load_ui_font(max(24, round(36 * scale)), bold=True)
        small_font = touch_controls.load_ui_font(max(14, round(22 * scale)))
        _effect_timer_font = touch_controls.load_ui_font(max(12, round(16 * scale)))
        stage_tile_layers = tuple(
            create_stage_tile_layer(floor_rect, index)
            for index in range(dungeon_map.get_stage_count())
        )
        load_stage()

        new_tile_size = dungeon_map.get_tile_size(stage_index, floor_rect)
        new_origin = dungeon_map.get_tile_origin(floor_rect, stage_index)
        player_position.update(
            new_origin.x + player_map_position[0] * new_tile_size,
            new_origin.y + player_map_position[1] * new_tile_size,
        )
        player.center = (round(player_position.x), round(player_position.y))
        key_rects = [
            rect for rect in key_rects
            if map_cell(rect, new_origin, new_tile_size) in remaining_key_cells
        ]
        item_rects = {
            kind: [
                rect for rect in rects
                if map_cell(rect, new_origin, new_tile_size)
                in remaining_item_cells.get(kind, set())
            ]
            for kind, rects in item_rects.items()
        }
        for monster, hp in zip(stage_monsters, monster_hp):
            monster.hp = hp
        projectiles.clear()
        hostile_projectiles.clear()
        if chest_position is not None:
            reward_chest = pygame.Rect(
                0,
                0,
                max(12, round(34 * world_scale)),
                max(10, round(28 * world_scale)),
            )
            reward_chest.center = (
                round(new_origin.x + chest_position[0] * new_tile_size),
                round(new_origin.y + chest_position[1] * new_tile_size),
            )

    running = True
    game_started = False

    def present_frame():
        target = pygame.display.get_surface()
        if target is not None:
            if screen is not target:
                pygame.transform.scale(screen, target.get_size(), target)
            pygame.display.flip()

    def restart_run(return_to_intro=False):
        nonlocal stage_index, key_collected, laser_collected, final_cleared
        nonlocal speed_remaining, laser_cooldown, elapsed, message, message_remaining
        nonlocal game_started
        stage_index = 0
        combat_system.reset(stage_monsters)
        key_collected = laser_collected = final_cleared = False
        speed_remaining = laser_cooldown = elapsed = 0.0
        projectiles.clear()
        hostile_projectiles.clear()
        message = ""
        message_remaining = 0.0
        load_stage()
        if return_to_intro:
            touch_input.reset_intro()
            game_started = False

    while running:
        display_surface = pygame.display.get_surface()
        if display_surface is not None and display_surface.get_size() != display_size:
            display_size = display_surface.get_size()
            if sys.platform == "android":
                screen = pygame.Surface(
                    get_mobile_render_size(display_size)
                ).convert()
            else:
                screen = display_surface
            adapt_to_screen_size(screen.get_size())
        dt = min(clock.tick(frame_rate.target_fps) / 1000, 0.05)
        frame_rate.update(clock.get_rawtime())

        if not game_started:
            touch_input.draw_intro(screen)
            present_frame()
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    running = False
                elif touch_input.handle_intro_event(event):
                    game_started = True
            continue

        if final_cleared:
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                    running = False
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_r:
                    restart_run()
                elif touch_input.handle_clear_event(event):
                    restart_run(return_to_intro=True)
            if running and final_cleared:
                touch_input.draw_clear(screen, format_clear_time(elapsed))
                present_frame()
            continue

        attack_remaining = max(0.0, attack_remaining - dt)
        speed_remaining = max(0.0, speed_remaining - dt)
        laser_cooldown = max(0.0, laser_cooldown - dt)
        screen_shake_remaining = max(0.0, screen_shake_remaining - dt)
        message, message_remaining = advance_message(
            message,
            message_remaining,
            dt,
        )
        if not combat_system.game_over:
            elapsed += dt
        attack_requested = False
        for event in pygame.event.get():
            if touch_input.handle_event(event):
                attack_requested = True
            if event.type == pygame.QUIT:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
                running = False
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_SPACE:
                attack_requested = True
            elif event.type == pygame.KEYDOWN and event.key == pygame.K_r:
                restart_run()

        combat_system.update(dt)
        previous_hp = combat_system.hp
        if not final_cleared and not combat_system.game_over:
            direction = get_movement_direction(pygame.key.get_pressed()) + touch_input.direction
            if direction.length_squared() > 1:
                direction.normalize_ip()
            combat_system.face_direction(direction)
            facing_left = update_sprite_facing(facing_left, direction)
            blocking_monsters = [monster for monster in stage_monsters if monster.alive]
            move_player(player, player_position, direction, dt, floor_rect, walls,
                        PLAYER_SPEED * world_scale * (1.6 if speed_remaining > 0 else 1.0),
                        blocking_monsters)
            if attack_requested:
                if laser_collected:
                    if laser_cooldown == 0:
                        projectiles.append(
                            LaserProjectile(
                                pygame.Vector2(player.center),
                                combat_system.facing,
                                world_scale,
                            )
                        )
                        laser_cooldown = LASER_COOLDOWN
                        if laser_sound:
                            laser_sound.play()
                elif combat_system.attack(player, stage_monsters):
                    attack_remaining = ATTACK_ANIMATION_DURATION
                    attack_direction = combat_system.facing.copy()
                    if sword_sound:
                        sword_sound.play()
            contact_damage = combat_system.take_contact_damage(player, stage_monsters)
            area_damage = False
            monster_obstacles = stage_monsters + [
                player.inflate(-2 * PLAYER_COLLISION_INSET, -2 * PLAYER_COLLISION_INSET)
            ]
            for monster in stage_monsters:
                if not monster.alive:
                    continue
                if monster.update(dt, player, walls, floor_rect, PLAYER_SPEED * world_scale,
                                  monster_obstacles):
                    area_damage = combat_system.take_area_damage(monster_types.MAGE_AREA_DAMAGE)
                    if area_damage:
                        show_message("광역 마법에 맞았습니다!")
                hostile_projectiles.extend(monster.drain_projectiles())
            if contact_damage or area_damage:
                screen_shake_remaining = 0.5
            for rect in list(key_rects):
                if player.colliderect(rect):
                    key_rects.remove(rect)
                    key_collected = True
                    show_message("열쇠 획득!")
            for item_type, rects in item_rects.items():
                for rect in list(rects):
                    if not player.colliderect(rect):
                        continue
                    rects.remove(rect)
                    if item_type == "H":
                        combat_system.heal()
                        show_message("회복 아이템을 획득했습니다!")
                    elif item_type == "P":
                        speed_remaining = SPEED_DURATION
                        show_message("이동 속도가 증가했습니다!")
                    elif item_type == "B":
                        combat_system.activate_shield(SHIELD_DURATION)
                        show_message("보호막 활성화!")
                    elif item_type == "G":
                        laser_collected = True
                        show_message("레이저 건 획득!")
            if can_advance_from_exit(player, exit_rect, stage_index, key_collected):
                stage_index += 1
                key_collected = False
                projectiles.clear()
                hostile_projectiles.clear()
                load_stage()
                show_message(
                    "보스 등장!"
                    if stage_index == dungeon_map.BOSS_STAGE_INDEX
                    else f"스테이지 {stage_index + 1}"
                )

        for projectile in projectiles:
            projectile.update(dt, walls)
            for monster in stage_monsters:
                if monster.alive and projectile.collides_with(monster.rect):
                    projectile.active = False
                    monster.take_damage(combat.ATTACK_DAMAGE)
                    break
        projectiles = [projectile for projectile in projectiles if projectile.active]
        for projectile in hostile_projectiles:
            projectile.update(dt, walls, floor_rect)
            if projectile.collides_with(player):
                projectile.active = False
                if combat_system.take_area_damage(projectile.damage):
                    screen_shake_remaining = 0.5
                    show_message("원거리 공격에 맞았습니다!")
        hostile_projectiles = [projectile for projectile in hostile_projectiles if projectile.active]

        if stage_index == dungeon_map.BOSS_STAGE_INDEX and reward_chest is None:
            boss = next((monster for monster in stage_monsters
                         if isinstance(monster, monster_types.SkeletonMage)), None)
            if boss is not None and not boss.alive:
                reward_chest = pygame.Rect(0, 0, 34, 28)
                reward_chest.center = boss.rect.center
                show_message("보스를 처치했습니다! 보상 상자를 획득하세요.")
        if reward_chest is not None and player.colliderect(reward_chest):
            final_cleared = True
            show_message("보상을 획득했습니다! 던전을 정복했습니다.")

        screen_shake_x = 0
        screen_shake_y = 0
        if screen_shake_remaining > 0:
            strength = 2.0 * (screen_shake_remaining / 0.5)
            screen_shake_x = screen_shake_seed.randint(-2, 2) if strength >= 1 else 0
            screen_shake_y = screen_shake_seed.randint(-2, 2) if strength >= 1 else 0

        draw_dungeon(screen, title_font, small_font, room_rect, hp=combat_system.hp,
                     game_over=combat_system.game_over, stage_index=stage_index,
                     key_collected=key_collected, laser_collected=laser_collected,
                     speed_remaining=speed_remaining, shield_remaining=combat_system.shield_remaining,
                     message=message, final_cleared=final_cleared, elapsed_time=elapsed,
                     exit_rect=exit_rect, screen_shake_x=screen_shake_x,
                     screen_shake_y=screen_shake_y,
                     stage_tile_layers=stage_tile_layers)
        viewport = screen.get_rect()
        for rect in key_rects:
            shake_rect = rect.move(screen_shake_x, screen_shake_y)
            if viewport.colliderect(shake_rect):
                draw_key(screen, shake_rect)
        for item_type, rects in item_rects.items():
            for rect in rects:
                shake_rect = rect.move(screen_shake_x, screen_shake_y)
                if viewport.colliderect(shake_rect):
                    draw_item(screen, item_type, shake_rect)
        for monster in stage_monsters:
            visible_rect = monster.rect.inflate(
                round(256 * world_scale),
                round(256 * world_scale),
            ).move(screen_shake_x, screen_shake_y)
            if not viewport.colliderect(visible_rect):
                continue
            if isinstance(monster, (monster_types.Charger, monster_types.SkeletonMage)):
                monster.draw_telegraph(screen, (screen_shake_x, screen_shake_y))
            monster.draw(screen)
        if reward_chest is not None:
            shake_rect = reward_chest.move(screen_shake_x, screen_shake_y)
            if viewport.colliderect(shake_rect):
                draw_reward_chest(screen, shake_rect)
        for projectile in projectiles:
            if viewport.colliderect(projectile.rect):
                projectile.draw(screen)
        for projectile in hostile_projectiles:
            shake_rect = projectile.rect.move(screen_shake_x, screen_shake_y)
            if viewport.colliderect(shake_rect):
                projectile.draw(screen, (screen_shake_x, screen_shake_y))
        if combat_system.shield_remaining > 0:
            pygame.draw.circle(
                screen,
                SHIELD_COLOR,
                player.center,
                max(6, round(20 * world_scale)),
                max(1, round(3 * world_scale)),
            )
        draw_adventurer(screen, player.move(screen_shake_x, screen_shake_y), facing_left, False, 0,
                        attack_direction, attack_remaining)
        draw_sword_energy(screen, player.move(screen_shake_x, screen_shake_y), attack_direction,
                          attack_remaining)
        touch_input.draw(screen)
        present_frame()
    pygame.quit()


if __name__ == "__main__":
    main()
