from functools import lru_cache
from pathlib import Path
import sys

import pygame


INTRO_FADE_DURATION_MS = 1800
CLEAR_CONTROLS_TEXT = "R 다시 시작   ESC 나가기"
FONT_PATH = Path(__file__).resolve().parent / "assets" / "GowunDodum-Regular.ttf"


@lru_cache(maxsize=None)
def load_ui_font(size, bold=False):
    if not FONT_PATH.is_file():
        raise FileNotFoundError(
            f"Bundled UI font is missing: {FONT_PATH}. "
            "Include the assets directory when packaging the game."
        )
    font = pygame.font.Font(str(FONT_PATH), size)
    if bold:
        font.set_bold(True)
    return font


@lru_cache(maxsize=16)
def _ornament_text(text, font):
    """Render carved stone lettering with cracks and small moss patches."""
    glyph = font.render(text, True, (255, 255, 255))
    pad = max(10, glyph.get_height() // 4)
    canvas = pygame.Surface((glyph.get_width() + pad * 2, glyph.get_height() + pad * 2), pygame.SRCALPHA)
    rect = glyph.get_rect(topleft=(pad, pad))

    def masked_tint(tint):
        layer = pygame.Surface(glyph.get_size(), pygame.SRCALPHA)
        layer.fill(tint)
        layer.blit(glyph, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        return layer

    canvas.blit(masked_tint((7, 8, 11, 235)), rect.move(6, 8))
    canvas.blit(masked_tint((42, 48, 47, 255)), rect.move(3, 4))
    canvas.blit(masked_tint((177, 174, 151, 255)), rect.move(-2, -2))
    stone = pygame.Surface(glyph.get_size(), pygame.SRCALPHA)
    height = max(1, glyph.get_height())
    for y in range(height):
        shade = 176 - round(49 * y / height)
        pygame.draw.line(stone, (shade, shade - 3, shade - 12, 255), (0, y), (glyph.get_width(), y))
    stone.blit(glyph, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
    canvas.blit(stone, rect)

    seed = sum(map(ord, text))
    for i in range(max(3, glyph.get_width() // 145)):
        x = (seed * (i + 11) + 37 * i) % max(1, glyph.get_width())
        y = (seed * (i + 5) + 19 * i) % height
        if glyph.get_at((x, y)).a:
            pygame.draw.lines(canvas, (65, 53, 43, 230), False,
                              ((pad + x, pad + y), (pad + x + 2, pad + y + 4), (pad + x, pad + y + 7)), 1)
    for i in range(max(5, glyph.get_width() // 24)):
        x = (seed * (i + 3) + i * 41) % max(1, glyph.get_width())
        y = (seed * (i + 7) + i * 17) % max(1, height)
        if glyph.get_at((x, y)).a:
            pygame.draw.circle(canvas, (63, 117, 61, 255), (pad + x, pad + y), 1 + i % 2)
            if i % 3 == 0:
                pygame.draw.circle(canvas, (107, 151, 76, 255), (pad + x + 2, pad + y - 1), 1)
    return canvas


@lru_cache(maxsize=512)
def _render_text(font, text, color):
    return font.render(text, True, color)


class TouchControls:
    """시작/클리어 메뉴와 화면 터치 조작."""

    def __init__(self, screen_size, visible=None):
        self.screen_size = tuple(screen_size)
        self.visible = sys.platform == "android" if visible is None else visible
        self._active_pointers = {}
        self._joystick_pointer = None
        self._joystick_direction = pygame.Vector2()
        self._attack_requested = False
        self.intro_active = True
        self.intro_started_at = pygame.time.get_ticks()
        self._menu_background = None
        self._overlay_surface = None
        self._knob_surface = None
        self.start_button_rect = pygame.Rect(0, 0, 1, 1)
        self.clear_button_rect = pygame.Rect(0, 0, 1, 1)

    def resize(self, screen_size):
        self.screen_size = tuple(screen_size)
        self._menu_background = None
        self._overlay_surface = None
        self._knob_surface = None

    @staticmethod
    def _draw_button(screen, rect, label):
        pygame.draw.rect(screen, (39, 43, 37), rect, border_radius=18)
        pygame.draw.rect(screen, (177, 143, 87), rect, 3, border_radius=18)
        pygame.draw.rect(screen, (91, 82, 61), rect.inflate(-10, -10), 1, border_radius=13)
        font = load_ui_font(27, bold=True)
        text = _render_text(font, label, (240, 231, 199))
        screen.blit(text, text.get_rect(center=rect.center))

    def _draw_cave_background(self, screen):
        width, height = screen.get_size()
        if self._menu_background is not None and self._menu_background.get_size() == (width, height):
            screen.blit(self._menu_background, (0, 0))
            return

        background = pygame.Surface((width, height))
        for y in range(height):
            shade = y / max(1, height - 1)
            color = (
                round(10 + 13 * shade),
                round(13 + 12 * shade),
                round(17 + 10 * shade),
            )
            pygame.draw.line(background, color, (0, y), (width, y))

        pygame.draw.polygon(
            background,
            (18, 21, 21),
            ((0, 0), (round(width * 0.18), 0), (round(width * 0.13), round(height * 0.16)),
             (round(width * 0.09), round(height * 0.24)), (round(width * 0.06), round(height * 0.17)),
             (0, round(height * 0.29))),
        )
        pygame.draw.polygon(
            background,
            (18, 21, 21),
            ((width, 0), (round(width * 0.82), 0), (round(width * 0.87), round(height * 0.16)),
             (round(width * 0.91), round(height * 0.24)), (round(width * 0.94), round(height * 0.17)),
             (width, round(height * 0.29))),
        )
        panel = pygame.Rect(0, 0, round(width * 0.76), round(height * 0.52))
        panel.center = (width // 2, height // 2)
        pygame.draw.rect(background, (13, 17, 19), panel, border_radius=20)
        pygame.draw.rect(background, (75, 65, 50), panel, 2, border_radius=20)
        pygame.draw.line(
            background,
            (123, 94, 58),
            (panel.left + 38, panel.top + 16),
            (panel.right - 38, panel.top + 16),
            1,
        )
        for x in (round(width * 0.16), round(width * 0.84)):
            pygame.draw.circle(background, (100, 54, 30), (x, round(height * 0.43)), 12)
            pygame.draw.circle(background, (190, 105, 46), (x, round(height * 0.43)), 5)
        self._menu_background = background
        screen.blit(background, (0, 0))

    def draw_intro(self, screen):
        self._draw_cave_background(screen)
        width, height = screen.get_size()
        elapsed = max(0, pygame.time.get_ticks() - self.intro_started_at)
        progress = min(1.0, elapsed / INTRO_FADE_DURATION_MS)
        title_font = load_ui_font(max(28, min(70, width // 15)), bold=True)
        title = _ornament_text("Dungeon Escape", title_font)
        title.set_alpha(round(255 * progress))
        screen.blit(title, title.get_rect(center=(width // 2, height // 2 - round(height * 0.11))))
        if progress >= 1.0:
            scale = max(0.65, min(width / 800, height / 600))
            self.start_button_rect = pygame.Rect(
                0,
                0,
                min(round(310 * scale), width - 32),
                round(68 * scale),
            )
            self.start_button_rect.center = (width // 2, height // 2 + round(height * 0.08))
            self._draw_button(screen, self.start_button_rect, "게임 시작")
        else:
            self.start_button_rect = pygame.Rect(0, 0, 1, 1)

    def handle_intro_event(self, event):
        if not self.intro_active or pygame.time.get_ticks() - self.intro_started_at < INTRO_FADE_DURATION_MS:
            return False
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            if self.start_button_rect.collidepoint(event.pos):
                self.intro_active = False
                return True
        if event.type == pygame.FINGERDOWN and self.start_button_rect.collidepoint(self._finger_position(event, self.screen_size)):
            self.intro_active = False
            return True
        return False

    def reset_intro(self):
        self.intro_active = True
        self.intro_started_at = pygame.time.get_ticks()
        self.start_button_rect = pygame.Rect(0, 0, 1, 1)
        self.clear_button_rect = pygame.Rect(0, 0, 1, 1)
        self._active_pointers.clear()
        self._joystick_pointer = None
        self._joystick_direction.update(0, 0)

    def draw_clear(self, screen, clear_time):
        self._draw_cave_background(screen)
        width, height = screen.get_size()
        title_font = load_ui_font(max(40, min(72, width // 9)), bold=True)
        title = _ornament_text("던전 정복!", title_font)
        screen.blit(title, title.get_rect(center=(width // 2, height // 2 - 128)))
        subtitle_font = load_ui_font(28, bold=True)
        subtitle = _render_text(subtitle_font, "모든 구역을 돌파했습니다", (218, 210, 187))
        screen.blit(subtitle, subtitle.get_rect(center=(width // 2, height // 2 - 14)))
        time_font = load_ui_font(23)
        time_label = _render_text(time_font, f"기록 시간  {clear_time}", (202, 202, 190))
        screen.blit(time_label, time_label.get_rect(center=(width // 2, height // 2 + 30)))
        controls_font = load_ui_font(20, bold=True)
        controls = _render_text(controls_font, CLEAR_CONTROLS_TEXT, (232, 224, 199))
        screen.blit(controls, controls.get_rect(center=(width // 2, height // 2 + 61)))
        self.clear_button_rect = pygame.Rect(0, 0, min(310, width - 48), 68)
        self.clear_button_rect.center = (width // 2, height // 2 + 112)
        self._draw_button(screen, self.clear_button_rect, "메인 화면")

    def handle_clear_event(self, event):
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            return self.clear_button_rect.collidepoint(event.pos)
        if event.type == pygame.FINGERDOWN:
            return self.clear_button_rect.collidepoint(self._finger_position(event, self.screen_size))
        return False

    def _layout(self):
        width, height = self.screen_size
        scale = max(0.65, min(width / 800, height / 600, 1.4))
        joystick_radius = round(54 * scale * 1.6)
        attack_radius = round(42 * scale * 1.6)
        margin = max(8, round(16 * scale))
        joystick_center = (
            margin + joystick_radius,
            height - margin - joystick_radius,
        )
        attack_center = (
            width - margin - attack_radius,
            joystick_center[1],
        )
        return joystick_center, joystick_radius, attack_center, attack_radius, scale

    def _update_joystick(self, position):
        center, radius, _, _, _ = self._layout()
        offset = pygame.Vector2(position) - pygame.Vector2(center)
        if offset.length() > radius:
            offset.scale_to_length(radius)
        direction = offset / radius
        if direction.length() < 0.12:
            direction.update(0, 0)
        self._joystick_direction = direction

    def _pointer_down(self, pointer_id, position):
        if pointer_id in self._active_pointers:
            return
        joystick_center, joystick_radius, attack_center, attack_radius, _ = self._layout()
        point = pygame.Vector2(position)
        if (
            self._joystick_pointer is None
            and point.distance_to(joystick_center) <= joystick_radius * 1.3
        ):
            self.visible = True
            self._joystick_pointer = pointer_id
            self._active_pointers[pointer_id] = "joystick"
            self._update_joystick(position)
            return
        if point.distance_to(attack_center) <= attack_radius * 1.4:
            self.visible = True
            self._active_pointers[pointer_id] = "attack"
            self._attack_requested = True

    def _pointer_motion(self, pointer_id, position):
        if self._active_pointers.get(pointer_id) == "joystick":
            self._update_joystick(position)

    def _pointer_up(self, pointer_id):
        pointer_type = self._active_pointers.pop(pointer_id, None)
        if pointer_type == "joystick" and self._joystick_pointer == pointer_id:
            self._joystick_pointer = None
            self._joystick_direction.update(0, 0)

    @staticmethod
    def _finger_position(event, screen_size):
        return event.x * screen_size[0], event.y * screen_size[1]

    def handle_event(self, event):
        if event.type == pygame.WINDOWFOCUSLOST:
            self._active_pointers.clear()
            self._joystick_pointer = None
            self._joystick_direction.update(0, 0)
            self._attack_requested = False
            return False
        if self.intro_active:
            return False
        attack_was_requested = False
        if event.type == pygame.FINGERDOWN:
            pointer_id = ("finger", event.finger_id)
            self._pointer_down(pointer_id, self._finger_position(event, self.screen_size))
        elif event.type == pygame.FINGERMOTION:
            pointer_id = ("finger", event.finger_id)
            self._pointer_motion(pointer_id, self._finger_position(event, self.screen_size))
        elif event.type == pygame.FINGERUP:
            self._pointer_up(("finger", event.finger_id))
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
            pointer_id = ("mouse", 1)
            self._pointer_down(pointer_id, event.pos)
            attack_was_requested = self._attack_requested
            self._attack_requested = False
        elif event.type == pygame.MOUSEMOTION:
            pointer_id = ("mouse", 1)
            if pointer_id in self._active_pointers:
                self._pointer_motion(pointer_id, event.pos)
        elif event.type == pygame.MOUSEBUTTONUP and event.button == 1:
            self._pointer_up(("mouse", 1))
        if event.type in (pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN):
            attack_was_requested = attack_was_requested or self._attack_requested
            self._attack_requested = False
        return attack_was_requested

    @property
    def direction(self):
        return self._joystick_direction.copy()

    def draw(self, screen):
        if not self.visible or self.intro_active:
            return
        joystick_center, joystick_radius, attack_center, attack_radius, scale = self._layout()
        knob_radius = round(25 * scale)
        knob_offset = self._joystick_direction * (joystick_radius * 0.58)
        knob_center = (round(joystick_center[0] + knob_offset.x), round(joystick_center[1] + knob_offset.y))
        screen_size = screen.get_size()
        if self._overlay_surface is None or self._overlay_surface.get_size() != screen_size:
            self._overlay_surface = pygame.Surface(screen_size, pygame.SRCALPHA)
            self._overlay_surface.fill((0, 0, 0, 0))
            pygame.draw.circle(self._overlay_surface, (194, 179, 145, 75), joystick_center, joystick_radius)
            pygame.draw.circle(self._overlay_surface, (211, 190, 148, 150), joystick_center, joystick_radius, max(2, round(3 * scale)))
            pygame.draw.circle(self._overlay_surface, (171, 67, 43, 150), attack_center, attack_radius)
            pygame.draw.circle(self._overlay_surface, (235, 171, 108, 220), attack_center, attack_radius, max(2, round(3 * scale)))
            label_font = load_ui_font(max(18, round(25 * scale)), bold=True)
            attack_label = _render_text(label_font, "공격", (255, 255, 255))
            self._overlay_surface.blit(
                attack_label,
                attack_label.get_rect(center=attack_center),
            )
        if self._knob_surface is None or self._knob_surface.get_width() != knob_radius * 2 + 2:
            self._knob_surface = pygame.Surface(
                (knob_radius * 2 + 2, knob_radius * 2 + 2),
                pygame.SRCALPHA,
            )
        overlay = self._overlay_surface
        self._knob_surface.fill((0, 0, 0, 0))
        knob_rect = self._knob_surface.get_rect(center=knob_center)
        pygame.draw.circle(
            self._knob_surface,
            (211, 193, 157, 145),
            (knob_rect.width // 2, knob_rect.height // 2),
            knob_radius,
        )
        screen.blit(overlay, (0, 0))
        screen.blit(self._knob_surface, knob_rect)
