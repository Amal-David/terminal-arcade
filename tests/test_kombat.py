import itertools
import random
import unittest
from unittest.mock import patch

import kombat_game.game as kombat


BASIC_ATTACKS = ("punch", "kick", "low_kick", "heavy", "sweep", "throw")


class FakeScreen:
    def __init__(self, height: int = 44, width: int = 132) -> None:
        self.height = height
        self.width = width
        self.drawn: list[str] = []

    def getmaxyx(self) -> tuple[int, int]:
        return self.height, self.width

    def erase(self) -> None:
        self.drawn.clear()

    def addstr(self, y: int, x: int, text: str, attr: int = 0) -> None:
        self.drawn.append(text)

    def refresh(self) -> None:
        pass


def walk_in(state: kombat.CombatState) -> None:
    while kombat.move_fighter(state, "player", 1):
        pass


def play_match(player_index: int, seed: int, policy) -> str | None:
    state = kombat.new_match(player_index)
    rng = random.Random(seed)
    policy_rng = random.Random(seed + 10_000)
    for frame in range(kombat.ROUND_FRAMES * 10):
        if state.phase == "match_over":
            break
        if state.phase == "round_over":
            kombat.start_next_round(state)
        policy(state, frame, policy_rng)
        kombat.update_state(state, rng)
    return state.match_winner


def scripted_player(state: kombat.CombatState, frame: int, rng: random.Random) -> None:
    """One input every 200 ms: walk fully in, mix attacks, block a fifth of the time."""
    if frame % 4:
        return
    offset = state.enemy.x - state.player.x
    if abs(offset) > kombat.MIN_FIGHTER_GAP:
        kombat.move_fighter(state, "player", 1 if offset > 0 else -1)
    elif rng.random() < 0.2:
        kombat.start_block(state, "player")
    else:
        kombat.start_attack(state, "player", rng.choice(BASIC_ATTACKS))


def masher(*attacks: str):
    """Hold the attack key as fast as the game reads it, stepping in when out of reach."""
    presses = itertools.cycle(attacks)

    def policy(state: kombat.CombatState, frame: int, rng: random.Random) -> None:
        if not kombat.can_control(state.player):
            return
        if abs(state.enemy.x - state.player.x) > kombat.MIN_FIGHTER_GAP:
            kombat.move_fighter(state, "player", 1 if state.enemy.x > state.player.x else -1)
        else:
            kombat.start_attack(state, "player", next(presses))

    return policy


class TerminalKombatRulesTests(unittest.TestCase):
    def test_roster_has_distinct_original_fighters(self) -> None:
        roster = kombat.build_roster()

        self.assertEqual(["volt", "nyx", "kade"], [fighter.id for fighter in roster])
        self.assertEqual(len({fighter.special_name for fighter in roster}), 3)
        self.assertTrue(all(kombat.sprite_height(fighter.animations["idle"]) >= 18 for fighter in roster))
        self.assertTrue(all(kombat.sprite_width(fighter.animations["punch"]) >= 40 for fighter in roster))
        self.assertTrue(all(fighter.max_health > 0 for fighter in roster))

    def test_sprites_have_human_anatomy_markers(self) -> None:
        volt = kombat.build_roster()[0]
        idle = "\n".join(volt.animations["idle"])

        self.assertIn("/  o  o  \\", idle)
        self.assertIn("|VOLT|", idle)
        self.assertIn("O O", idle)
        self.assertIn("/___\\        /___\\", idle)

        for action, sprite in volt.animations.items():
            text = "\n".join(sprite)
            with self.subTest(action=action):
                self.assertGreaterEqual(kombat.sprite_height(sprite), 18)
                self.assertGreaterEqual(kombat.sprite_width(sprite), 38)
                self.assertIn("VOLT", text)
                self.assertIn("O", text)

        self.assertIn("________________O", "\n".join(volt.animations["punch"]))
        self.assertIn("==========O", "\n".join(volt.animations["kick"]))
        self.assertNotEqual(volt.animations["punch"], volt.animations["kick"])

    def test_fighter_name_reads_forwards_when_facing_left(self) -> None:
        for name, spec in zip(("VOLT", "NYX", "KADE"), kombat.build_roster()):
            for action, sprite in spec.animations.items():
                with self.subTest(fighter=name, action=action):
                    self.assertIn(name, "\n".join(kombat.mirror_sprite(sprite)))

    def test_new_match_sets_up_best_of_three_round(self) -> None:
        state = kombat.new_match(player_index=2)

        self.assertEqual("Kade", state.player.spec.name)
        self.assertEqual("Volt", state.enemy.spec.name)
        self.assertEqual("playing", state.phase)
        self.assertEqual(1, state.round_number)
        self.assertLess(state.player.x, state.enemy.x)

    def test_punch_in_range_deals_damage_and_builds_meter(self) -> None:
        state = kombat.new_match()
        walk_in(state)
        starting_health = state.enemy.health

        self.assertTrue(kombat.start_attack(state, "player", "punch"))

        self.assertLess(state.enemy.health, starting_health)
        self.assertGreater(state.player.meter, 0)
        self.assertEqual("hit", state.enemy.action)

    def test_every_basic_attack_connects_after_walking_in_and_whiffs_from_the_start(self) -> None:
        for index, spec in enumerate(kombat.build_roster()):
            for attack in BASIC_ATTACKS:
                with self.subTest(fighter=spec.id, attack=attack):
                    state = kombat.new_match(index)
                    kombat.start_attack(state, "player", attack)
                    self.assertEqual(state.enemy.spec.max_health, state.enemy.health)

                    state = kombat.new_match(index)
                    walk_in(state)
                    kombat.start_attack(state, "player", attack)
                    self.assertLess(state.enemy.health, state.enemy.spec.max_health)

    def test_longer_attacks_connect_from_further_out(self) -> None:
        def lands_after(steps: int, attack: str) -> bool:
            state = kombat.new_match()
            for _ in range(steps):
                kombat.move_fighter(state, "player", 1)
            kombat.start_attack(state, "player", attack)
            return state.enemy.health < state.enemy.spec.max_health

        first_step = {
            attack: next(steps for steps in range(20) if lands_after(steps, attack))
            for attack in ("sweep", "punch", "throw")
        }

        self.assertLess(first_step["sweep"], first_step["punch"])
        self.assertLess(first_step["punch"], first_step["throw"])

    def test_cpu_is_beatable_but_not_by_standing_still(self) -> None:
        matches = [(index, seed) for index in range(3) for seed in range(40)]

        wins = sum(play_match(index, seed, scripted_player) == "player" for index, seed in matches)
        idle_winners = {play_match(index, seed, lambda *_: None) for index, seed in matches}

        self.assertGreaterEqual(wins / len(matches), 0.2)
        self.assertLessEqual(wins / len(matches), 0.5)
        self.assertEqual({"enemy"}, idle_winners)

    def test_repeating_one_or_two_moves_loses(self) -> None:
        for attacks in [*((a,) for a in BASIC_ATTACKS), ("low_kick", "sweep"), ("heavy", "throw")]:
            with self.subTest(attacks=attacks):
                wins = sum(
                    play_match(index, seed, masher(*attacks)) == "player"
                    for index in range(3)
                    for seed in range(5)
                )
                self.assertLessEqual(wins, 1)

    def test_cpu_counters_a_repeated_move_but_not_a_varied_one(self) -> None:
        def third_hit(*attacks: str) -> kombat.CombatState:
            state = kombat.new_match()
            for attack in attacks:
                state.player.action_timer = state.player.cooldown = 0
                walk_in(state)
                self.assertTrue(kombat.start_attack(state, "player", attack))
            with patch("kombat_game.game.CPU_DECISION_CHANCE", 0):
                kombat.update_state(state)
            return state

        repeated = third_hit("low_kick", "low_kick", "low_kick")
        self.assertIn("reads your low kick", repeated.message)
        self.assertLess(repeated.player.health, repeated.player.spec.max_health)

        varied = third_hit("low_kick", "low_kick", "kick")
        self.assertEqual(varied.player.spec.max_health, varied.player.health)
        self.assertGreater(varied.enemy.hit_stun, 0)

    def test_block_reduces_incoming_damage_and_builds_defender_meter(self) -> None:
        unblocked = kombat.new_match()
        walk_in(unblocked)
        kombat.start_attack(unblocked, "player", "kick")
        unblocked_damage = unblocked.enemy.spec.max_health - unblocked.enemy.health

        blocked = kombat.new_match()
        walk_in(blocked)
        self.assertTrue(kombat.start_block(blocked, "enemy"))
        kombat.tick_fighter(blocked.enemy)
        self.assertTrue(kombat.start_attack(blocked, "player", "kick"))
        blocked_damage = blocked.enemy.spec.max_health - blocked.enemy.health

        self.assertLess(blocked_damage, unblocked_damage)
        self.assertGreater(blocked.enemy.meter, 0)

    def test_special_requires_and_consumes_meter(self) -> None:
        state = kombat.new_match()
        walk_in(state)

        self.assertFalse(kombat.start_attack(state, "player", "special"))
        state.player.meter = kombat.ATTACKS["special"].meter_cost
        self.assertTrue(kombat.start_attack(state, "player", "special"))

        self.assertEqual(0, state.player.meter)
        self.assertLess(state.enemy.health, state.enemy.spec.max_health)

    def test_finisher_requirement_message_reports_actual_thresholds(self) -> None:
        state = kombat.new_match()
        state.enemy.health = kombat.FINISHER_HEALTH + 1

        self.assertFalse(kombat.start_attack(state, "player", "finisher"))

        self.assertIn(str(kombat.FINISHER_HEALTH), state.message)
        self.assertIn(str(kombat.ATTACKS["finisher"].meter_cost), state.message)

    def test_expanded_actions_include_crouch_jump_throw_sweep_and_finisher(self) -> None:
        state = kombat.new_match()

        self.assertTrue(kombat.start_crouch(state, "player"))
        self.assertEqual("crouch", state.player.action)
        for _ in range(10):
            kombat.tick_fighter(state.player)

        self.assertTrue(kombat.start_jump(state, "player"))
        self.assertEqual("jump", state.player.action)
        kombat.tick_fighter(state.player)
        self.assertGreaterEqual(state.player.y_offset, 0)
        for _ in range(kombat.JUMP_FRAMES + 1):
            kombat.tick_fighter(state.player)

        self.assertTrue(kombat.start_attack(state, "player", "sweep"))
        self.assertEqual("sweep", state.player.action)
        for _ in range(kombat.ATTACKS["sweep"].frames + kombat.ATTACKS["sweep"].cooldown):
            kombat.tick_fighter(state.player)

        walk_in(state)
        self.assertTrue(kombat.start_attack(state, "player", "throw"))
        self.assertLess(state.enemy.health, state.enemy.spec.max_health)
        for _ in range(kombat.ATTACKS["throw"].frames + kombat.ATTACKS["throw"].cooldown):
            kombat.tick_fighter(state.player)

        state.enemy.health = kombat.FINISHER_HEALTH
        state.player.meter = kombat.ATTACKS["finisher"].meter_cost
        self.assertTrue(kombat.start_attack(state, "player", "finisher"))
        self.assertEqual("finisher", state.player.action)

    def test_round_and_match_end_when_fighter_is_knocked_out(self) -> None:
        state = kombat.new_match()
        walk_in(state)
        state.enemy.health = 1

        kombat.start_attack(state, "player", "punch")

        self.assertEqual("round_over", state.phase)
        self.assertEqual(1, state.player.wins)
        self.assertTrue(kombat.start_next_round(state))
        self.assertEqual("playing", state.phase)

        state.enemy.health = 1
        walk_in(state)
        kombat.start_attack(state, "player", "punch")

        self.assertEqual("match_over", state.phase)
        self.assertEqual("player", state.match_winner)

    def test_cpu_advances_when_out_of_range(self) -> None:
        state = kombat.new_match()
        state.player.x = 15
        state.enemy.x = 80

        action = kombat.choose_cpu_action(state, random.Random(1))
        moved = kombat.apply_cpu_action(state, action)

        self.assertEqual("advance", action)
        self.assertTrue(moved)
        self.assertLess(state.enemy.x, 80)

    def test_unmetered_cpu_advances_beyond_its_best_basic_reach(self) -> None:
        state = kombat.new_match()
        state.player.x = 30
        state.enemy.x = 30 + kombat.BODY_WIDTH + 15
        state.enemy.meter = 0

        action = kombat.choose_cpu_action(state, random.Random(0))

        self.assertEqual("advance", action)

    def test_cpu_can_choose_richer_close_range_actions(self) -> None:
        state = kombat.new_match()
        walk_in(state)

        actions = {kombat.choose_cpu_action(state, random.Random(seed)) for seed in range(20)}

        self.assertTrue(actions & {"throw", "low_kick", "kick", "heavy", "sweep", "punch"})

    def test_title_and_game_render_without_curses_colors(self) -> None:
        title_screen = FakeScreen()
        kombat.render_title(title_screen, 0, kombat.build_roster(), has_color=False)

        self.assertTrue(any("Volt" in text for text in title_screen.drawn))
        self.assertTrue(any("Enter/Space fight" in text for text in title_screen.drawn))

        game_screen = FakeScreen()
        state = kombat.new_match()
        kombat.render_game(game_screen, state, has_color=False)

        self.assertTrue(any("ROUND 1" in text for text in game_screen.drawn))
        self.assertTrue(any("A/D move" in text for text in game_screen.drawn))

    def test_run_wraps_curses_main(self) -> None:
        with patch("kombat_game.game.curses.wrapper") as wrapper:
            kombat.run()

        wrapper.assert_called_once_with(kombat.main)

    def test_fixed_timestep_catch_up_is_capped_and_resynchronized(self) -> None:
        state = kombat.new_match()
        rng = random.Random(0)
        last_tick = 10.0
        now = last_tick + kombat.FRAME_TIME * 100

        with patch("kombat_game.game.update_state") as update_state:
            next_tick = kombat._advance_fixed_timestep(state, rng, last_tick, now)

        self.assertEqual(kombat.MAX_CATCH_UP_STEPS, update_state.call_count)
        self.assertEqual(now, next_tick)

    def test_fight_stops_while_terminal_is_too_small(self) -> None:
        screen = FakeScreen()
        clock = [0.0]
        ticks_by_width: dict[int, int] = {132: 0, 80: 0}
        script = [(132, 10)] + [(132, -1)] * 5 + [(80, ord("j"))] * 50 + [(132, -1)] * 5 + [(80, ord("q"))]

        def getch() -> int:
            screen.width, key = script.pop(0)
            clock[0] += kombat.FRAME_TIME
            return key

        def count_tick(state, rng) -> None:
            self.assertEqual("idle", state.player.action)
            ticks_by_width[screen.width] += 1

        screen.keypad = screen.timeout = lambda _: None
        screen.getch = getch
        with (
            patch("kombat_game.game.prepare_screen"),
            patch("kombat_game.game.init_colors", return_value=False),
            patch("kombat_game.game.time.monotonic", lambda: clock[0]),
            patch("kombat_game.game.time.sleep"),
            patch("kombat_game.game.update_state", count_tick),
        ):
            kombat.main(screen)

        self.assertEqual(0, ticks_by_width[80])
        self.assertIn(ticks_by_width[132], range(8, 12))
        self.assertEqual([], script)


if __name__ == "__main__":
    unittest.main()
