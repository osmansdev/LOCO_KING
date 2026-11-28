import unittest
from collections import Counter

from app.game import dice
from app.game.board import FINISHED, HOME, abs_pos, seats_for
from app.game.bot import choose_token
from app.game.engine import Game, IllegalAction


def game(seq, n=4):
    it = iter(seq)
    return Game(n, dice_fn=lambda: next(it))


class EngineTests(unittest.TestCase):
    def test_initial_state(self):
        g = game([])
        self.assertEqual(g.state.current, 0)
        self.assertTrue(all(p == HOME for t in g.state.tokens.values() for p in t))

    def test_seats(self):
        self.assertEqual(seats_for(2), [0, 2])
        self.assertEqual(seats_for(3), [0, 1, 2])
        with self.assertRaises(ValueError):
            seats_for(5)

    def test_dice_range_and_distribution(self):
        c = Counter(dice.roll() for _ in range(6000))
        self.assertEqual(set(c), {1, 2, 3, 4, 5, 6})
        self.assertTrue(all(700 < v < 1300 for v in c.values()))

    def test_no_six_passes_turn(self):
        g = game([3])
        ev = g.roll(0)
        self.assertEqual(ev[1]["type"], "no_moves")
        self.assertEqual(g.state.current, 1)

    def test_six_leaves_home_and_rolls_again(self):
        g = game([6])
        g.roll(0)
        self.assertEqual(g.state.legal, [0, 1, 2, 3])
        ev = g.move(0, 2)
        self.assertEqual(g.state.tokens[0][2], 0)
        self.assertEqual(ev[-1]["type"], "extra_turn")
        self.assertEqual(g.state.current, 0)
        self.assertEqual(g.state.phase, "roll")

    def test_wrong_turn_and_phase_rejected(self):
        g = game([6])
        with self.assertRaises(IllegalAction):
            g.roll(1)
        with self.assertRaises(IllegalAction):
            g.move(0, 0)
        g.roll(0)
        with self.assertRaises(IllegalAction):
            g.roll(0)  # duplicate roll
        with self.assertRaises(IllegalAction):
            g.move(1, 0)
        g.move(0, 0)
        with self.assertRaises(IllegalAction):
            g.move(0, 0)  # duplicate move

    def test_illegal_token_rejected(self):
        g = game([4])
        g.state.tokens[0] = [10, HOME, HOME, HOME]
        g.roll(0)
        with self.assertRaises(IllegalAction):
            g.move(0, 1)  # in yard, rolled 4

    def test_step_by_step_path(self):
        g = game([4])
        g.state.tokens[0] = [10, HOME, HOME, HOME]
        g.roll(0)
        ev = g.move(0, 0)
        self.assertEqual(ev[0]["path"], [11, 12, 13, 14])

    def test_capture(self):
        g = game([3])
        g.state.tokens[0] = [7, HOME, HOME, HOME]
        g.state.tokens[1] = [49, HOME, HOME, HOME]  # abs 10
        self.assertEqual(abs_pos(1, 49), 10)
        g.roll(0)
        ev = g.move(0, 0)
        types = [e["type"] for e in ev]
        self.assertIn("captured", types)
        self.assertEqual(g.state.tokens[1][0], HOME)
        self.assertEqual(g.state.current, 0)  # extra roll for capture
        self.assertEqual(ev[1]["message"], "Red captured Green's token!")

    def test_safe_square_no_capture(self):
        g = game([3])
        g.state.tokens[0] = [5, HOME, HOME, HOME]
        g.state.tokens[1] = [47, HOME, HOME, HOME]  # abs 8 (star)
        g.roll(0)
        g.move(0, 0)
        self.assertEqual(g.state.tokens[1][0], 47)
        self.assertEqual(g.state.current, 1)

    def test_start_square_safe(self):
        g = game([6])
        g.state.tokens[1] = [39, HOME, HOME, HOME]  # abs 0 = red start
        g.roll(0)
        g.move(0, 0)
        self.assertEqual(g.state.tokens[1][0], 39)

    def test_home_lane_not_capturable(self):
        g = game([5])
        g.state.tokens[0] = [48, HOME, HOME, HOME]
        g.roll(0)
        g.move(0, 0)
        self.assertEqual(g.state.tokens[0][0], 53)
        self.assertIsNone(abs_pos(0, 53))

    def test_cannot_overshoot(self):
        g = game([4, 3])
        g.state.tokens[0] = [54, HOME, HOME, HOME]
        ev = g.roll(0)
        self.assertEqual(ev[1]["type"], "no_moves")

    def test_win(self):
        g = game([3])
        g.state.tokens[0] = [FINISHED, FINISHED, FINISHED, 53]
        g.roll(0)
        ev = g.move(0, 3)
        self.assertEqual(ev[-1]["type"], "win")
        self.assertEqual(g.state.winner, 0)
        with self.assertRaises(IllegalAction):
            g.roll(0)

    def test_triple_six_forfeit(self):
        g = game([6, 6, 6])
        for _ in range(2):
            g.roll(0)
            g.move(0, 0 if _ == 0 else 1)
        ev = g.roll(0)
        self.assertEqual(ev[1]["type"], "triple_six")
        self.assertEqual(g.state.current, 1)

    def test_two_player_turn_order(self):
        g = game([1, 1], n=2)
        g.roll(0)
        self.assertEqual(g.state.current, 2)
        g.roll(2)
        self.assertEqual(g.state.current, 0)

    def test_bot_prefers_capture(self):
        g = game([3])
        g.state.tokens[0] = [7, 20, HOME, HOME]
        g.state.tokens[1] = [49, HOME, HOME, HOME]
        g.roll(0)
        self.assertEqual(choose_token(g), 0)

    def test_bot_plays_full_game(self):
        g = Game(4)
        for _ in range(20000):
            if g.state.phase == "finished":
                break
            seat = g.state.current
            g.roll(seat)
            if g.state.phase == "move" and g.state.current == seat:
                g.move(seat, choose_token(g))
        self.assertEqual(g.state.phase, "finished")


if __name__ == "__main__":
    unittest.main()
