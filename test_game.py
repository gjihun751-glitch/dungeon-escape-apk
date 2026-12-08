import os
import sys
import unittest
from collections import deque
from unittest.mock import patch

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

import pygame

import combat
import dungeon_map
import main
import monsters


class DungeonEscapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((800, 600))
        cls.room_rect = pygame.Rect(36, 96, 728, 438)
        cls.floor_rect = cls.room_rect.inflate(-18, -18)
        cls.start_rect, cls.exit_rect = dungeon_map.get_special_tiles(
            cls.floor_rect
        )
        cls.walls = dungeon_map.get_wall_rects(cls.floor_rect)

    @classmethod
    def tearDownClass(cls):
        pygame.quit()

    def test_wasd_and_arrow_mappings(self):
        pairs = [
            (pygame.K_LEFT, (-1.0, 0.0)),
            (pygame.K_a, (-1.0, 0.0)),
            (pygame.K_RIGHT, (1.0, 0.0)),
            (pygame.K_d, (1.0, 0.0)),
            (pygame.K_UP, (0.0, -1.0)),
            (pygame.K_w, (0.0, -1.0)),
            (pygame.K_DOWN, (0.0, 1.0)),
            (pygame.K_s, (0.0, 1.0)),
        ]
        all_keys = [
            pygame.K_LEFT,
            pygame.K_a,
            pygame.K_RIGHT,
            pygame.K_d,
            pygame.K_UP,
            pygame.K_w,
            pygame.K_DOWN,
            pygame.K_s,
        ]

        for key, expected in pairs:
            state = {item: int(item == key) for item in all_keys}
            direction = main.get_movement_direction(state)
            self.assertEqual((direction.x, direction.y), expected)

    def test_diagonal_movement_is_normalized_in_all_directions(self):
        diagonals = (
            (pygame.K_w, pygame.K_d, (1, -1)),
            (pygame.K_w, pygame.K_a, (-1, -1)),
            (pygame.K_s, pygame.K_d, (1, 1)),
            (pygame.K_s, pygame.K_a, (-1, 1)),
        )

        for vertical_key, horizontal_key, expected_signs in diagonals:
            all_keys = (
                pygame.K_LEFT,
                pygame.K_a,
                pygame.K_RIGHT,
                pygame.K_d,
                pygame.K_UP,
                pygame.K_w,
                pygame.K_DOWN,
                pygame.K_s,
            )
            keys = {
                key: int(key in (vertical_key, horizontal_key))
                for key in all_keys
            }
            direction = main.get_movement_direction(keys)
            self.assertAlmostEqual(direction.length(), 1.0)
            self.assertEqual(
                (int(direction.x / abs(direction.x)), int(direction.y / abs(direction.y))),
                expected_signs,
            )

    def test_player_sprite_faces_and_animates_without_changing_hitbox(self):
        player = pygame.Rect(37, 37, main.PLAYER_SIZE, main.PLAYER_SIZE)
        original_rect = player.copy()

        def render(
            facing_left=False,
            walking=False,
            animation_time=0.0,
            attack_direction=None,
            attack_time_remaining=0.0,
        ):
            surface = pygame.Surface((100, 100))
            surface.fill((0, 0, 0))
            main.draw_adventurer(
                surface,
                player,
                facing_left,
                walking,
                animation_time,
                attack_direction,
                attack_time_remaining,
            )
            return tuple(
                tuple(surface.get_at((x, y)))
                for y in range(30, 70)
                for x in range(30, 70)
            )

        right_facing = render()
        left_facing = render(facing_left=True)
        self.assertNotEqual(right_facing, left_facing)
        self.assertNotEqual(
            render(walking=True, animation_time=0.0),
            render(walking=True, animation_time=0.14),
        )
        self.assertEqual(
            render(walking=False, animation_time=0.0),
            render(walking=False, animation_time=0.14),
        )
        self.assertNotEqual(
            render(
                attack_direction=pygame.Vector2(1, 0),
                attack_time_remaining=0.24,
            ),
            render(),
        )
        self.assertEqual(
            render(),
            render(attack_direction=pygame.Vector2(1, 0)),
        )
        self.assertEqual(player, original_rect)

    def test_vertical_movement_keeps_sprite_head_up_and_horizontal_facing(self):
        facing_left = main.update_sprite_facing(False, pygame.Vector2(-1, 0))
        self.assertTrue(facing_left)
        self.assertTrue(
            main.update_sprite_facing(facing_left, pygame.Vector2(0, -1))
        )
        self.assertTrue(
            main.update_sprite_facing(facing_left, pygame.Vector2(0, 1))
        )
        self.assertFalse(main.update_sprite_facing(True, pygame.Vector2(1, 0)))

    def test_attack_hitstop_pauses_swing_once_without_blocking_movement(self):
        time_remaining, hitstop_remaining, hitstop_applied = (
            main.advance_attack_animation(0.02, 0.14, 0.0, False)
        )

        self.assertEqual(time_remaining, main.ATTACK_ANIMATION_DURATION / 2)
        self.assertEqual(hitstop_remaining, main.ATTACK_HITSTOP_DURATION)
        self.assertTrue(hitstop_applied)

        paused_time, hitstop_remaining, hitstop_applied = (
            main.advance_attack_animation(
                0.02,
                time_remaining,
                hitstop_remaining,
                hitstop_applied,
            )
        )
        self.assertEqual(paused_time, time_remaining)
        self.assertGreater(hitstop_remaining, 0)
        self.assertTrue(hitstop_applied)

        paused_time, hitstop_remaining, hitstop_applied = main.advance_attack_animation(
            0.03,
            paused_time,
            hitstop_remaining,
            hitstop_applied,
        )
        self.assertEqual(paused_time, time_remaining)
        self.assertEqual(hitstop_remaining, 0.0)
        self.assertTrue(hitstop_applied)

        resumed_time, _, hitstop_applied = main.advance_attack_animation(
            0.02,
            paused_time,
            hitstop_remaining,
            hitstop_applied,
        )
        self.assertLess(resumed_time, paused_time)

        player = pygame.Rect(300, 300, main.PLAYER_SIZE, main.PLAYER_SIZE)
        old_x = player.x
        main.move_player(
            player,
            pygame.Vector2(player.center),
            pygame.Vector2(1, 0),
            0.1,
            pygame.Rect(0, 0, 800, 600),
            [],
        )
        self.assertGreater(player.x, old_x)

    def test_hp_hearts_render(self):
        surface = pygame.Surface((800, 600))
        font = main.touch_controls.load_ui_font(23)

        main.draw_hearts(surface, font, hp=2)

        red_pixels = sum(
            surface.get_at((x, y))[:3] == main.HEART_COLOR
            for x in range(680, 760)
            for y in range(15, 45)
        )
        empty_pixels = sum(
            surface.get_at((x, y))[:3] == main.HEART_EMPTY
            for x in range(680, 760)
            for y in range(15, 45)
        )
        self.assertGreater(red_pixels, 0)
        self.assertGreater(empty_pixels, 0)

    def test_bundled_font_supports_korean_game_text(self):
        font = main.touch_controls.load_ui_font(22)
        text = "던전 탈출"

        self.assertTrue(main.touch_controls.FONT_PATH.is_file())
        self.assertTrue(all(metric is not None for metric in font.metrics(text)))
        self.assertGreater(font.size(text)[0], 0)

    def test_mobile_layout_fits_landscape_and_portrait_screens(self):
        for screen_size in ((854, 393), (393, 854)):
            room = main.get_room_rect(screen_size)
            self.assertTrue(pygame.Rect((0, 0), screen_size).contains(room))
            inset = round(18 * main.get_ui_scale(screen_size))
            floor = room.inflate(-inset, -inset)
            for stage_index in range(dungeon_map.get_stage_count()):
                tile_size = dungeon_map.get_tile_size(stage_index, floor)
                self.assertGreater(tile_size, 0)
                self.assertLessEqual(
                    round(main.PLAYER_SIZE * main.get_world_scale(stage_index, floor))
                    - 2 * main.PLAYER_COLLISION_INSET,
                    tile_size,
                )
                for wall in dungeon_map.get_wall_rects(floor, stage_index):
                    self.assertTrue(floor.contains(wall))
            scale = main.get_ui_scale(screen_size)
            layers = tuple(
                main.create_stage_tile_layer(floor, stage_index)
                for stage_index in range(dungeon_map.get_stage_count())
            )
            main.draw_dungeon(
                pygame.Surface(screen_size),
                main.touch_controls.load_ui_font(max(24, round(36 * scale)), bold=True),
                main.touch_controls.load_ui_font(max(14, round(22 * scale))),
                room,
                stage_index=dungeon_map.BOSS_STAGE_INDEX,
                speed_remaining=3.0,
                shield_remaining=2.0,
                message="보스를 처치했습니다! 보상 상자를 획득하세요.",
                stage_tile_layers=layers,
            )

    def test_mobile_render_size_reduces_pixels_and_keeps_screen_aspect(self):
        render_size = main.get_mobile_render_size((2400, 1080))

        self.assertEqual(render_size, (1200, main.MOBILE_RENDER_HEIGHT))
        self.assertAlmostEqual(
            render_size[0] / render_size[1],
            2400 / 1080,
        )
        self.assertLess(
            render_size[0] * render_size[1],
            2400 * 1080,
        )

    def test_adaptive_frame_rate_uses_hysteresis_for_30_fps_fallback(self):
        frame_rate = main.AdaptiveFrameRate()

        for _ in range(45):
            frame_rate.update(20)
        self.assertEqual(frame_rate.target_fps, 30)

        for _ in range(299):
            frame_rate.update(10)
        self.assertEqual(frame_rate.target_fps, 30)

        frame_rate.update(10)
        self.assertEqual(frame_rate.target_fps, main.FPS)

    def test_intro_uses_requested_english_game_title(self):
        controls = main.touch_controls.TouchControls((393, 854), visible=True)
        controls.intro_started_at = (
            pygame.time.get_ticks() - main.touch_controls.INTRO_FADE_DURATION_MS
        )
        with patch.object(
            main.touch_controls,
            "_ornament_text",
            wraps=main.touch_controls._ornament_text,
        ) as ornament_text:
            controls.draw_intro(pygame.Surface((393, 854)))

        self.assertEqual(ornament_text.call_args.args[0], "Dungeon Escape")
        self.assertTrue(pygame.Rect((0, 0), (393, 854)).contains(controls.start_button_rect))

    def test_sword_energy_rotates_and_disappears_after_duration(self):
        player = pygame.Rect(67, 67, main.PLAYER_SIZE, main.PLAYER_SIZE)

        def render_energy(direction, time_remaining):
            surface = pygame.Surface((160, 160))
            surface.fill((0, 0, 0))
            main.draw_sword_energy(
                surface,
                player,
                direction,
                time_remaining,
            )
            return tuple(
                tuple(surface.get_at((x, y)))
                for y in range(32, 128)
                for x in range(32, 128)
            )

        east = render_energy(pygame.Vector2(1, 0), main.SWORD_TRAIL_DURATION)
        north = render_energy(pygame.Vector2(0, -1), main.SWORD_TRAIL_DURATION)
        faded = render_energy(pygame.Vector2(1, 0), 0.1)
        expired = render_energy(pygame.Vector2(1, 0), 0.0)

        self.assertNotEqual(east, north)
        self.assertNotEqual(east, faded)
        self.assertTrue(any(pixel[:3] != (0, 0, 0) for pixel in east))
        self.assertFalse(any(pixel[:3] != (0, 0, 0) for pixel in expired))

    def test_wall_collision_blocks_player(self):
        wall = dungeon_map.get_wall_rects(self.floor_rect)[0]
        player = pygame.Rect(0, 0, main.PLAYER_SIZE, main.PLAYER_SIZE)
        player.center = (wall.right + player.width // 2 + 1, wall.centery)
        position = pygame.Vector2(player.center)

        main.move_player(
            player,
            position,
            pygame.Vector2(-1, 0),
            0.1,
            self.floor_rect,
            self.walls,
        )

        self.assertFalse(player.colliderect(wall))

    def test_player_stops_at_monster_and_can_still_hit_with_sword(self):
        class TargetMonster:
            def __init__(self):
                self.rect = pygame.Rect(0, 0, 24, 24)
                self.rect.center = (115, 100)
                self.hp = 2
                self.alive = True

            def take_damage(self, amount):
                self.hp = max(0, self.hp - amount)
                self.alive = self.hp > 0

        floor = pygame.Rect(0, 0, 300, 200)
        player = pygame.Rect(0, 0, main.PLAYER_SIZE, main.PLAYER_SIZE)
        player.center = (80, 100)
        position = pygame.Vector2(player.center)
        monster = TargetMonster()

        main.move_player(
            player,
            position,
            pygame.Vector2(1, 0),
            0.1,
            floor,
            [],
            speed=1000,
            monsters=[monster],
        )

        player_collision = player.inflate(
            -2 * main.PLAYER_COLLISION_INSET,
            -2 * main.PLAYER_COLLISION_INSET,
        )
        self.assertFalse(player_collision.colliderect(monster.rect))
        self.assertTrue(player.colliderect(monster.rect))

        system = combat.CombatSystem()
        system.face_direction(pygame.Vector2(1, 0))
        self.assertTrue(system.attack(player, [monster]))
        self.assertEqual(monster.hp, 1)

    def test_player_slides_along_wall_and_does_not_tunnel_at_high_speed(self):
        wall = pygame.Rect(100, 50, 20, 100)
        floor = pygame.Rect(0, 0, 400, 300)
        player = pygame.Rect(0, 0, main.PLAYER_SIZE, main.PLAYER_SIZE)
        player.center = (80, 80)
        position = pygame.Vector2(player.center)

        main.move_player(
            player,
            position,
            pygame.Vector2(1, 1).normalize(),
            0.1,
            floor,
            [wall],
        )

        self.assertLess(player.centerx, 100)
        self.assertGreater(player.centery, 80)
        collision_rect = player.inflate(
            -2 * main.PLAYER_COLLISION_INSET,
            -2 * main.PLAYER_COLLISION_INSET,
        )
        self.assertFalse(collision_rect.colliderect(wall))
        self.assertLessEqual(player.centerx + 9, wall.left)

        player.center = (70, 100)
        position.update(player.center)
        main.move_player(
            player,
            position,
            pygame.Vector2(1, 0),
            0.1,
            floor,
            [wall],
            speed=1000,
        )

        collision_rect = player.inflate(
            -2 * main.PLAYER_COLLISION_INSET,
            -2 * main.PLAYER_COLLISION_INSET,
        )
        self.assertLessEqual(collision_rect.right, wall.left)
        self.assertLessEqual(player.centerx + 9, wall.left)

    def test_speed_boost_moves_through_narrow_corridor(self):
        floor = pygame.Rect(0, 0, 200, 132)
        walls = [pygame.Rect(0, 0, 200, 50), pygame.Rect(0, 82, 200, 50)]
        player = pygame.Rect(0, 0, main.PLAYER_SIZE, main.PLAYER_SIZE)
        player.center = (50, 66)
        position = pygame.Vector2(player.center)

        main.move_player(
            player,
            position,
            pygame.Vector2(1, 0),
            0.05,
            floor,
            walls,
            speed=main.PLAYER_SPEED * 1.6,
        )

        self.assertGreater(player.centerx, 50)
        self.assertTrue(all(not player.colliderect(wall) for wall in walls))

    def test_exit_collision_activates_success_state(self):
        player = pygame.Rect(0, 0, main.PLAYER_SIZE, main.PLAYER_SIZE)
        player.center = self.exit_rect.center
        self.assertTrue(player.colliderect(self.exit_rect))

    def test_exit_requires_key_and_cannot_advance_from_boss_stage(self):
        player = self.exit_rect.copy()
        for stage_index in range(dungeon_map.BOSS_STAGE_INDEX):
            with self.subTest(stage=stage_index + 1):
                self.assertFalse(
                    main.can_advance_from_exit(
                        player,
                        self.exit_rect,
                        stage_index,
                        key_collected=False,
                    )
                )
                self.assertTrue(
                    main.can_advance_from_exit(
                        player,
                        self.exit_rect,
                        stage_index,
                        key_collected=True,
                    )
                )
        self.assertFalse(
            main.can_advance_from_exit(
                player,
                self.exit_rect,
                dungeon_map.BOSS_STAGE_INDEX,
                key_collected=True,
            )
        )

    def test_hud_and_message_text_fit_without_overlapping(self):
        title_font = main.touch_controls.load_ui_font(36, bold=True)
        small_font = main.touch_controls.load_ui_font(22)
        title_rect = title_font.render(
            "던전 탈출",
            True,
            main.TEXT,
        ).get_rect(topleft=main.TITLE_POSITION)
        hud_rects = [
            title_rect,
            small_font.render("체력", True, main.TEXT).get_rect(topleft=(616, 13)),
            small_font.render(f"{main.MAX_HP}/{main.MAX_HP}", True, main.TEXT).get_rect(
                topleft=(800 - 42, 18)
            ),
            small_font.render("구역 3 / 4", True, main.TEXT).get_rect(
                topleft=(42, main.HUD_STATUS_Y + 3)
            ),
            small_font.render("목표  출구로 이동", True, main.TEXT).get_rect(
                topleft=(202, main.HUD_STATUS_Y + 3)
            ),
            small_font.render("장비  레이저", True, main.TEXT).get_rect(
                topleft=(446, main.HUD_STATUS_Y + 3)
            ),
            small_font.render("시간  99:59:59", True, main.TEXT).get_rect(
                topleft=(596, main.HUD_STATUS_Y + 3)
            ),
        ]

        for screen_height in (main.SCREEN_HEIGHT, 750):
            screen = pygame.Surface((main.SCREEN_WIDTH, screen_height))
            controls = small_font.render(
                "이동 WASD / 방향키   공격 SPACE   재시작 R   종료 ESC",
                True,
                main.TEXT,
            )
            controls_rect = controls.get_rect(
                midbottom=(screen.get_width() // 2, screen.get_height() - 6)
            )
            message = small_font.render(
                "보스를 처치했습니다! 보상 상자를 획득하세요.",
                True,
                main.SUCCESS_TEXT,
            )
            message_rect = message.get_rect(
                midbottom=(
                    screen.get_width() // 2,
                    controls_rect.top - main.MESSAGE_CONTROL_GAP,
                )
            )
            self.assertGreaterEqual(message_rect.top, self.room_rect.bottom)
            self.assertTrue(screen.get_rect().contains(message_rect))
            self.assertFalse(message_rect.colliderect(controls_rect))
            for index, rect in enumerate(hud_rects):
                self.assertTrue(screen.get_rect().contains(rect))
                self.assertFalse(message_rect.colliderect(rect))
                for other_rect in hud_rects[index + 1:]:
                    self.assertFalse(rect.colliderect(other_rect))

    def test_hud_objective_tracks_progress_and_health(self):
        class CaptureFont:
            def __init__(self):
                self.messages = []

            def render(self, message, antialias, color):
                self.messages.append(message)
                return pygame.Surface((10, 10))

        states = (
            (0, False, "목표  열쇠 찾기"),
            (0, True, "목표  출구로 이동"),
            (dungeon_map.BOSS_STAGE_INDEX, False, "목표  마법사 처치"),
        )
        for stage_index, key_collected, objective in states:
            title_font = CaptureFont()
            small_font = CaptureFont()
            main.draw_dungeon(
                pygame.Surface((800, 700)),
                title_font,
                small_font,
                self.room_rect,
                hp=2,
                stage_index=stage_index,
                key_collected=key_collected,
            )
            self.assertIn(objective, small_font.messages)
            self.assertIn("2/3", small_font.messages)

    def test_pickup_message_expires_after_one_and_a_half_seconds(self):
        message, remaining = main.start_message("열쇠 획득!")
        message, remaining = main.advance_message(message, remaining, 1.49)
        self.assertEqual(message, "열쇠 획득!")
        self.assertGreater(remaining, 0)

        message, remaining = main.advance_message(message, remaining, 0.02)
        self.assertEqual(message, "")
        self.assertEqual(remaining, 0.0)

    def test_touch_controls_are_expanded_and_anchored_to_bottom_corners(self):
        controls = main.touch_controls.TouchControls(
            (854, 393),
            visible=True,
        )
        joystick, joystick_radius, attack, attack_radius, _ = controls._layout()
        scale = controls._layout()[-1]
        screen_rect = pygame.Rect((0, 0), controls.screen_size)

        self.assertGreaterEqual(joystick_radius, round(54 * scale * 1.5))
        self.assertGreaterEqual(attack_radius, round(42 * scale * 1.5))
        self.assertTrue(screen_rect.contains(pygame.Rect(
            joystick[0] - joystick_radius,
            joystick[1] - joystick_radius,
            joystick_radius * 2,
            joystick_radius * 2,
        )))
        self.assertTrue(screen_rect.contains(pygame.Rect(
            attack[0] - attack_radius,
            attack[1] - attack_radius,
            attack_radius * 2,
            attack_radius * 2,
        )))
        self.assertLess(joystick[0], controls.screen_size[0] // 2)
        self.assertGreater(attack[0], controls.screen_size[0] // 2)
        self.assertEqual(joystick[1], attack[1])

    def test_multitouch_movement_and_attack_release_independently(self):
        controls = main.touch_controls.TouchControls((1200, 540), visible=True)
        controls.intro_active = False
        joystick, _, attack, _, _ = controls._layout()
        move_position = (joystick[0] + 30, joystick[1])

        def finger_event(event_type, finger_id, position):
            return pygame.event.Event(
                event_type,
                {
                    "finger_id": finger_id,
                    "x": position[0] / controls.screen_size[0],
                    "y": position[1] / controls.screen_size[1],
                },
            )

        self.assertFalse(controls.handle_event(
            finger_event(pygame.FINGERDOWN, 1, move_position)
        ))
        self.assertGreater(controls.direction.x, 0)
        self.assertTrue(controls.handle_event(
            finger_event(pygame.FINGERDOWN, 2, attack)
        ))
        self.assertFalse(controls.handle_event(
            finger_event(pygame.FINGERDOWN, 2, attack)
        ))
        self.assertFalse(controls.handle_event(
            finger_event(pygame.FINGERUP, 1, move_position)
        ))
        self.assertEqual(controls.direction.length_squared(), 0)
        self.assertIn(("finger", 2), controls._active_pointers)

        controls.handle_event(pygame.event.Event(pygame.WINDOWFOCUSLOST))
        self.assertFalse(controls._active_pointers)
        self.assertIsNone(controls._joystick_pointer)

    def test_text_rendering_reuses_cached_surface(self):
        font = main.touch_controls.load_ui_font(22)

        first = main.render_text(font, "캐시 테스트")
        second = main.render_text(font, "캐시 테스트")

        self.assertIs(first, second)

    def test_clear_screen_renders_restart_and_exit_guidance(self):
        controls = main.touch_controls.TouchControls(
            (main.SCREEN_WIDTH, main.SCREEN_HEIGHT),
            visible=False,
        )
        screen = pygame.Surface((main.SCREEN_WIDTH, main.SCREEN_HEIGHT))
        rendered_text = []
        original_load_font = main.touch_controls.load_ui_font

        class TrackingFont:
            def __init__(self, font):
                self.font = font

            def render(self, text, *args, **kwargs):
                rendered_text.append(text)
                return self.font.render(text, *args, **kwargs)

        def tracking_load_font(*args, **kwargs):
            return TrackingFont(original_load_font(*args, **kwargs))

        with patch.object(
            main.touch_controls,
            "load_ui_font",
            side_effect=tracking_load_font,
        ):
            controls.draw_clear(screen, "00:42")

        self.assertIn("던전 정복!", rendered_text)
        self.assertIn("기록 시간  00:42", rendered_text)
        self.assertIn(
            main.touch_controls.CLEAR_CONTROLS_TEXT,
            rendered_text,
        )
        self.assertTrue(screen.get_rect().contains(controls.clear_button_rect))

    def test_clear_screen_elements_do_not_overlap(self):
        controls = main.touch_controls.TouchControls(
            (main.SCREEN_WIDTH, main.SCREEN_HEIGHT),
            visible=False,
        )
        screen = pygame.Surface((main.SCREEN_WIDTH, main.SCREEN_HEIGHT))
        controls.draw_clear(screen, "00:42")
        center_x = main.SCREEN_WIDTH // 2
        center_y = main.SCREEN_HEIGHT // 2
        title_font = main.touch_controls.load_ui_font(72, bold=True)
        rects = [
            main.touch_controls._ornament_text(
                "던전 정복!",
                title_font,
            ).get_rect(center=(center_x, center_y - 128)),
            main.touch_controls.load_ui_font(
                28,
                bold=True,
            ).render("모든 구역을 돌파했습니다", True, (218, 210, 187)).get_rect(
                center=(center_x, center_y - 14)
            ),
            main.touch_controls.load_ui_font(
                23,
            ).render("기록 시간  00:42", True, (202, 202, 190)).get_rect(
                center=(center_x, center_y + 30)
            ),
            main.touch_controls.load_ui_font(
                20,
                bold=True,
            ).render(
                main.touch_controls.CLEAR_CONTROLS_TEXT,
                True,
                (232, 224, 199),
            ).get_rect(center=(center_x, center_y + 61)),
            controls.clear_button_rect,
        ]

        for index, rect in enumerate(rects):
            self.assertTrue(screen.get_rect().contains(rect))
            for other_rect in rects[index + 1:]:
                self.assertFalse(rect.colliderect(other_rect))

    def test_precomputed_stage_tiles_match_direct_rendering(self):
        screen_size = (main.SCREEN_WIDTH, main.SCREEN_HEIGHT)
        title_font = main.touch_controls.load_ui_font(36, bold=True)
        small_font = main.touch_controls.load_ui_font(22)
        tile_layers = tuple(
            main.create_stage_tile_layer(self.floor_rect, stage_index)
            for stage_index in range(dungeon_map.get_stage_count())
        )

        for stage_index, tile_layer in enumerate(tile_layers):
            with self.subTest(stage=stage_index + 1):
                direct = pygame.Surface(screen_size)
                cached = pygame.Surface(screen_size)
                _, exit_rect = dungeon_map.get_special_tiles(
                    self.floor_rect,
                    stage_index,
                )
                draw_args = {
                    "stage_index": stage_index,
                    "exit_rect": exit_rect,
                    "screen_shake_x": 2,
                    "screen_shake_y": -2,
                }
                main.draw_dungeon(
                    direct,
                    title_font,
                    small_font,
                    self.room_rect,
                    **draw_args,
                )
                main.draw_dungeon(
                    cached,
                    title_font,
                    small_font,
                    self.room_rect,
                    stage_tile_layers=tile_layers,
                    **draw_args,
                )

                self.assertEqual(
                    pygame.image.tobytes(cached, "RGB"),
                    pygame.image.tobytes(direct, "RGB"),
                )

    def test_active_effect_timer_font_is_created_once(self):
        previous_font = main._effect_timer_font
        main._effect_timer_font = None
        original_font = main.touch_controls.load_ui_font
        created_fonts = []
        small_font = main.touch_controls.load_ui_font(22)

        def create_font(*args, **kwargs):
            created_fonts.append(args)
            return original_font(*args, **kwargs)

        try:
            with patch.object(
                main.touch_controls,
                "load_ui_font",
                side_effect=create_font,
            ):
                for remaining in (8.0, 7.9, 7.8):
                    main.draw_active_effects(
                        pygame.Surface((main.SCREEN_WIDTH, main.SCREEN_HEIGHT)),
                        small_font,
                        remaining,
                        0.0,
                    )
        finally:
            main._effect_timer_font = previous_font

        self.assertEqual(len(created_fonts), 1)

    def test_stage_tiles_and_monster_spawns_fit_reachable_floor(self):
        for stage_index in range(dungeon_map.get_stage_count()):
            grid = dungeon_map.get_stage_map(stage_index)
            map_width, map_height = dungeon_map.get_map_size(stage_index)
            tile_size = dungeon_map.get_tile_size(stage_index)
            with self.subTest(stage=stage_index + 1):
                self.assertLessEqual(
                    map_width * tile_size,
                    self.floor_rect.width,
                )
                self.assertLessEqual(
                    map_height * tile_size,
                    self.floor_rect.height,
                )
                start_rect, _ = dungeon_map.get_special_tiles(
                    self.floor_rect,
                    stage_index,
                )
                walls = dungeon_map.get_wall_rects(
                    self.floor_rect,
                    stage_index,
                )
                self.assertFalse(any(start_rect.colliderect(wall) for wall in walls))

                start_cell = next(
                    (row, column)
                    for row, line in enumerate(grid)
                    for column, tile in enumerate(line)
                    if tile == "S"
                )
                reachable = {start_cell}
                queue = deque([start_cell])
                while queue:
                    row, column = queue.popleft()
                    for row_delta, column_delta in (
                        (1, 0),
                        (-1, 0),
                        (0, 1),
                        (0, -1),
                    ):
                        neighbor = (row + row_delta, column + column_delta)
                        next_row, next_column = neighbor
                        if (
                            0 <= next_row < len(grid)
                            and 0 <= next_column < len(grid[next_row])
                            and grid[next_row][next_column] != "#"
                            and neighbor not in reachable
                        ):
                            reachable.add(neighbor)
                            queue.append(neighbor)

                for _, spawn_rect in dungeon_map.get_monster_spawns(
                    self.floor_rect,
                    stage_index,
                ):
                    self.assertFalse(
                        any(spawn_rect.colliderect(wall) for wall in walls)
                    )
                    spawn_cell = next(
                        (row, column)
                        for row, line in enumerate(grid)
                        for column, _ in enumerate(line)
                        if dungeon_map.tile_rect(
                            column,
                            row,
                            self.floor_rect,
                            stage_index,
                        ) == spawn_rect
                    )
                    self.assertIn(spawn_cell, reachable)

    def test_monster_nearest_clear_cell_matches_manhattan_search(self):
        grid = (10, 0, 0, 5, 4, set())
        walls = [
            pygame.Rect(10, 10, 10, 10),
            pygame.Rect(30, 10, 10, 10),
            pygame.Rect(20, 20, 10, 10),
        ]

        for row in range(4):
            for column in range(5):
                start = (column, row)
                expected = min(
                    (
                        (abs(candidate_column - column) + abs(candidate_row - row),
                         (candidate_column, candidate_row))
                        for candidate_row in range(4)
                        for candidate_column in range(5)
                        if monsters.Monster._cell_is_clear(
                            (candidate_column, candidate_row),
                            grid,
                            walls,
                            1,
                        )
                    ),
                    default=(None, (None, None)),
                    key=lambda entry: entry[0],
                )[1]
                self.assertEqual(
                    monsters.Monster._nearest_clear_cell(start, grid, walls, 1),
                    expected,
                )

        checked_cells = []
        with patch.object(
            monsters.Monster,
            "_cell_is_clear",
            new=staticmethod(
                lambda cell, *_: checked_cells.append(cell) or True
            ),
        ):
            nearest = monsters.Monster._nearest_clear_cell((2, 2), grid, walls, 1)

        self.assertEqual(nearest, (2, 2))
        self.assertEqual(checked_cells, [(2, 2)])

    def test_all_stages_clear_message_is_rendered(self):
        class CaptureFont:
            def __init__(self):
                self.messages = []

            def render(self, message, antialias, color):
                self.messages.append(message)
                return pygame.Surface((10, 10))

        title_font = CaptureFont()
        small_font = CaptureFont()
        screen = pygame.Surface((800, 600))

        main.draw_dungeon(
            screen,
            title_font,
            small_font,
            self.room_rect,
            final_cleared=True,
        )

        self.assertIn("모든 구역 정복!", title_font.messages)

    def test_r_restarts_at_start_position(self):
        player = pygame.Rect(0, 0, main.PLAYER_SIZE, main.PLAYER_SIZE)
        player.center = self.exit_rect.center
        position = pygame.Vector2(player.center)

        escaped = main.reset_game(player, position, self.start_rect)

        self.assertFalse(escaped)
        self.assertEqual(player.center, self.start_rect.center)

    def test_map_border_and_shortest_path(self):
        grid = dungeon_map.DUNGEON_MAP
        start = next(
            (row, column)
            for row, line in enumerate(grid)
            for column, tile in enumerate(line)
            if tile == "S"
        )
        exit_tile = next(
            (row, column)
            for row, line in enumerate(grid)
            for column, tile in enumerate(line)
            if tile == "E"
        )

        self.assertTrue(all(tile == "#" for tile in grid[0]))
        self.assertTrue(all(tile == "#" for tile in grid[-1]))
        self.assertTrue(all(line[0] == "#" and line[-1] == "#" for line in grid))

        queue = deque([start])
        visited = {start}
        while queue:
            row, column = queue.popleft()
            if (row, column) == exit_tile:
                break
            for row_delta, column_delta in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                next_row = row + row_delta
                next_column = column + column_delta
                if (
                    0 <= next_row < len(grid)
                    and 0 <= next_column < len(grid[next_row])
                    and grid[next_row][next_column] != "#"
                    and (next_row, next_column) not in visited
                ):
                    visited.add((next_row, next_column))
                    queue.append((next_row, next_column))

        self.assertIn(exit_tile, visited)

    def test_playable_stages_have_reachable_key_and_exit(self):
        self.assertEqual(dungeon_map.get_stage_count(), 4)

        for stage_index in range(dungeon_map.BOSS_STAGE_INDEX):
            grid = dungeon_map.get_stage_map(stage_index)
            start = next(
                (row, column)
                for row, line in enumerate(grid)
                for column, tile in enumerate(line)
                if tile == "S"
            )
            key_tile = next(
                (row, column)
                for row, line in enumerate(grid)
                for column, tile in enumerate(line)
                if tile == "K"
            )
            exit_tile = next(
                (row, column)
                for row, line in enumerate(grid)
                for column, tile in enumerate(line)
                if tile == "E"
            )
            queue = deque([start])
            visited = {start}
            while queue:
                row, column = queue.popleft()
                for row_delta, column_delta in (
                    (1, 0),
                    (-1, 0),
                    (0, 1),
                    (0, -1),
                ):
                    next_row = row + row_delta
                    next_column = column + column_delta
                    if (
                        0 <= next_row < len(grid)
                        and 0 <= next_column < len(grid[next_row])
                        and grid[next_row][next_column] != "#"
                        and (next_row, next_column) not in visited
                    ):
                        visited.add((next_row, next_column))
                        queue.append((next_row, next_column))

            self.assertIn(key_tile, visited)
            self.assertIn(exit_tile, visited)

    def test_items_are_limited_reachable_and_clear_of_blocked_tiles(self):
        for stage_index in range(dungeon_map.get_stage_count()):
            grid = dungeon_map.get_stage_map(stage_index)
            objects = dungeon_map.get_object_rects(
                self.floor_rect,
                stage_index,
            )
            if stage_index == dungeon_map.BOSS_STAGE_INDEX:
                self.assertEqual(objects, {})
                self.assertFalse(any(
                    tile in ("K", "H", "P", "B", "G")
                    for line in grid
                    for tile in line
                ))
                continue

            for item_type in ("K", "H", "P", "B", "G"):
                with self.subTest(stage=stage_index + 1, item=item_type):
                    self.assertEqual(
                        sum(line.count(item_type) for line in grid),
                        1,
                    )
                    self.assertEqual(len(objects[item_type]), 1)

            start_tile = next(
                (row, column)
                for row, line in enumerate(grid)
                for column, tile in enumerate(line)
                if tile == "S"
            )
            distances = {start_tile: 0}
            queue = deque([start_tile])
            while queue:
                row, column = queue.popleft()
                for row_delta, column_delta in (
                    (1, 0),
                    (-1, 0),
                    (0, 1),
                    (0, -1),
                ):
                    neighbor = (row + row_delta, column + column_delta)
                    next_row, next_column = neighbor
                    if (
                        0 <= next_row < len(grid)
                        and 0 <= next_column < len(grid[next_row])
                        and grid[next_row][next_column] != "#"
                        and neighbor not in distances
                    ):
                        distances[neighbor] = distances[(row, column)] + 1
                        queue.append(neighbor)

            item_cells = []
            start_rect, exit_rect = dungeon_map.get_special_tiles(
                self.floor_rect,
                stage_index,
            )
            walls = dungeon_map.get_wall_rects(self.floor_rect, stage_index)
            spawn_rects = [
                rect
                for _, rect in dungeon_map.get_monster_spawns(
                    self.floor_rect,
                    stage_index,
                )
            ]
            for rects in objects.values():
                for rect in rects:
                    cell = next(
                        (row, column)
                        for row, line in enumerate(grid)
                        for column, _ in enumerate(line)
                        if dungeon_map.tile_rect(
                            column,
                            row,
                            self.floor_rect,
                            stage_index,
                        ) == rect
                    )
                    item_cells.append(cell)
                    self.assertIn(cell, distances)
                    self.assertGreaterEqual(distances[cell], 3)
                    self.assertFalse(any(rect.colliderect(wall) for wall in walls))
                    self.assertFalse(rect.colliderect(start_rect))
                    self.assertFalse(rect.colliderect(exit_rect))
                    self.assertFalse(any(rect.colliderect(spawn) for spawn in spawn_rects))

            for index, cell in enumerate(item_cells):
                for other in item_cells[index + 1:]:
                    self.assertGreaterEqual(
                        abs(cell[0] - other[0]) + abs(cell[1] - other[1]),
                        3,
                    )

    def test_laser_projectile_follows_direction_and_stops_at_wall(self):
        wall = pygame.Rect(200, 100, 40, 40)
        projectile = main.LaserProjectile(
            pygame.Vector2(180, 120),
            pygame.Vector2(1, 0),
        )

        projectile.update(0.1, [])
        self.assertGreater(projectile.rect.x, 176)
        self.assertTrue(projectile.active)

        projectile.rect.center = (190, 120)
        projectile.update(0.1, [wall])
        self.assertFalse(projectile.active)

    def test_clear_time_format(self):
        self.assertEqual(main.format_clear_time(0), "00:00")
        self.assertEqual(main.format_clear_time(65), "01:05")
        self.assertEqual(main.format_clear_time(3661), "01:01:01")

    def test_final_clear_screen_shows_clear_time(self):
        class CaptureFont:
            def __init__(self):
                self.messages = []

            def render(self, message, antialias, color):
                self.messages.append(message)
                return pygame.Surface((200, 30), pygame.SRCALPHA)

        title_font = CaptureFont()
        small_font = CaptureFont()
        screen = pygame.Surface((800, 600))

        main.draw_dungeon(
            screen,
            title_font,
            small_font,
            self.room_rect,
            final_cleared=True,
            elapsed_time=65,
        )

        self.assertIn("모든 구역 정복!", title_font.messages)
        self.assertIn("기록 시간: 01:05", small_font.messages)


if __name__ == "__main__":
    unittest.main()
