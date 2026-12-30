"""High School Story's bubble game model (engine hss_bubbles.py), on an authored round."""
from dataclasses import asdict
import copy
import unittest

from exp_runtime import hss_bubbles as hb
from exp_runtime.hss_bubbles import BubbleGame, PTM
from exp_runtime.randomness import NativeRandom


def round_spec(**changes):
    spec = dict(
        word_packs=[dict(word='Big', synonyms=['Large', 'Huge']), dict(word='Small', synonyms=['Tiny', 'Little']),
                    dict(word='Fast', synonyms=['Quick', 'Rapid'])],
        spawn_configs=[dict(spawn_points=[dict(x=0.5, y=0.5)], target_points=[dict(x=0.5, y=0.0)],
                            target_variance=dict(x=0.0, y=0.0), force_min=3000.0, force_max=3000.0, probability=1.0)],
        num_targets=2, duration=40, points_per_bubble=5, target_max_matches=2, bad_match_penalty_time=6,
        bubble_expiration_time=7.0, bubble_warning_time=5.0, wave_duration_initial=7.0, wave_duration_multiplier=0.97,
        wave_duration_min=3.0, wave_burst_size_initial=1.0, wave_burst_size_multiplier=1.0, wave_burst_size_max=3,
        wave_burst_delay=0.6, timer_warning_time=5, intro_text='Match them!', bad_match_clear_bubbles=True,
        bad_match_spawn_delay=1.0, stars=[10, 20, 30], max_score=30)
    spec.update(changes)
    return spec


class RoundCheckTests(unittest.TestCase):
    def test_a_damaged_rounds_numbers_and_lists_are_refused_as_the_engine_expects(self):
        # audit TOOL-9: NaN and Infinity passed, and two malformed lists raised a TypeError the engine doesn't catch.
        from exp_runtime.hss_services import check_round
        check_round(round_spec())
        launch = round_spec()['spawn_configs'][0]
        for changes in (dict(wave_duration_initial=float('nan')), dict(wave_burst_size_initial=float('inf')),
                        dict(wave_burst_size_initial=1e12), dict(duration=10 ** 9), dict(duration=10 ** 400), dict(wave_duration_min=float('nan')),
                        dict(bad_match_spawn_delay=float('inf')),
                        dict(spawn_configs=[dict(launch, spawn_points='here')]),
                        dict(spawn_configs=[dict(launch, target_points={'x': 1})])):
            with self.subTest(changes), self.assertRaises(ValueError):
                check_round(round_spec(**changes))


class BubbleGameTests(unittest.TestCase):
    def game(self, **changes):
        game = BubbleGame.opened(round_spec(**changes), NativeRandom(5))
        self.random = NativeRandom(9)
        return game

    def play(self, game):
        """Past the goals and 3-2-1-GO, to the first frame of play."""
        game.tap()
        self.assertEqual(game.phase, hb.INTRO)
        self.tick(game, 3000)
        self.assertEqual(game.phase, hb.PLAY)

    def tick(self, game, ms):
        for _ in range(ms // 16):
            game.tick(16, self.random)
        game.tick(ms % 16, self.random)

    def until_bubble(self, game):
        for _ in range(2000):
            live = [b for b in game.bubbles if not b.get('gone')]
            if live:
                return live[-1]
            game.tick(16, self.random)
        self.fail('no bubble came')

    def drop(self, game, bubble, target):
        x, y = game.target_place(target['corner'])
        self.assertEqual(game.bubble_at(bubble['x'] * PTM, bubble['y'] * PTM), bubble['id'])
        self.assertTrue(game.grab(bubble['id']))
        self.assertTrue(game.drag(bubble['id'], x - bubble['x'] * PTM, y - bubble['y'] * PTM))
        game.tick(100, self.random)                         # (held: asleep, so no match yet)
        self.assertFalse(bubble.get('gone'))
        self.assertTrue(game.release(bubble['id']))
        game.tick(20, self.random)

    def test_targets_open_in_the_top_corners_and_deal_their_words_once_open(self):
        game = self.game()
        self.play(game)
        self.assertEqual([t['corner'] for t in game.targets], [0, 1])
        self.assertEqual(game.target_place(0), (-(hb.FRAME_W - 128) / 2, (hb.FRAME_H - 62) / 2))
        self.assertTrue(all(t['pack'] >= 0 for t in game.targets))
        self.assertEqual(game.words, [])                    # (opening: 0.75 + 0.25 a match)
        self.tick(game, 1300)
        dealt = sorted(w for t in game.targets for w in game.pack_of(t)['synonyms'])
        self.assertEqual(sorted(set(game.words) | {b['word'] for b in game.bubbles}), dealt)
        self.assertEqual(len(game.bubbles), 1)              # (the first wave at once: nothing on screen)
        self.assertEqual([t['colour'] for t in game.targets], [0, 1])

    def test_a_taller_frame_makes_a_taller_world_before_the_first_bubble_only(self):
        game = self.game()
        self.assertEqual(game.height, 512.0)
        self.assertTrue(game.fit(853.3))                    # (a 9:20 phone's frame, 384 points wide)
        self.assertEqual((game.height, game.H), (853.0, 85.3))
        self.assertEqual(game.target_place(1), ((hb.FRAME_W - 128) / 2, (853 - 62) / 2))     # (still in the corners)
        self.assertFalse(game.fit(853))                     # (no change)
        self.assertTrue(game.fit(300))
        self.assertEqual(game.height, 512.0)                # (never shorter than HD's 3:4)
        game.fit(2000)
        self.assertEqual(game.height, float(hb.TALLEST))    # (nor taller than 9:21)
        self.play(game)
        self.tick(game, 1300)
        self.assertTrue(game.bubbles)
        self.assertFalse(game.fit(600))                     # (a round under way keeps its world)
        self.assertEqual(game.height, float(hb.TALLEST))
        self.assertTrue(all(abs(b['y']) <= game.H / 2 for b in game.bubbles))

    def test_a_bubble_dropped_on_its_target_scores_and_a_full_target_reopens_with_the_next_pack(self):
        game = self.game()
        self.play(game)
        bubble = self.until_bubble(game)
        right = game._answer(bubble['word'])
        self.drop(game, bubble, right)
        self.assertEqual(game.score, 5)
        self.assertIn(hb.GOOD_SOUND, game.sounds)
        self.assertEqual(right['matches'], 1)
        self.assertIn(hb.PIP, [e['kind'] for e in game.effects])
        bubble = self.until_bubble(game)
        while game._answer(bubble['word']) is not right:
            bubble['age'] = 99                              # (expire the other target's ones)
            game.tick(16, self.random)
            bubble = self.until_bubble(game)
        first_pack = right['pack']
        self.drop(game, bubble, right)
        self.assertEqual(game.score, 10)
        self.assertNotEqual(right['pack'], first_pack)
        self.assertEqual(right['colour'], 2)                # (the colours go round)
        self.assertGreater(right['timer'], 2.0)             # (closing 1.5 s, then opening again)
        self.assertIn(hb.CLOSE, [e['kind'] for e in game.effects])

    def test_a_touched_bubble_on_the_wrong_target_costs_time_and_clears_the_screen(self):
        game = self.game()
        self.play(game)
        bubble = self.until_bubble(game)
        wrong = next(t for t in game.targets if t is not game._answer(bubble['word']))
        before = game.elapsed
        self.drop(game, bubble, wrong)
        self.assertEqual(game.score, 0)
        self.assertIn(hb.BAD_SOUND, game.sounds)
        self.assertAlmostEqual(game.elapsed - before, 6 + 8 / 60, delta=0.02)    # (6 s and the 8 steps of the drop)
        self.assertTrue(game.hold_after_bad)
        self.assertEqual(game.wave_duration, 1.0)
        self.assertFalse([b for b in game.bubbles if not b.get('gone')])
        self.tick(game, 900)
        self.assertFalse(game.bubbles)                      # (the wave is held 1 s)
        self.tick(game, 200)
        self.assertTrue(game.bubbles)
        self.assertEqual(game.wave_duration, 3.0)           # (and the pace stays at its quickest: HSS's quirk)

    def test_an_untouched_bubble_drifting_onto_the_wrong_target_just_fizzles(self):
        game = self.game()
        self.play(game)
        bubble = self.until_bubble(game)
        wrong = next(t for t in game.targets if t is not game._answer(bubble['word']))
        x, y = game.target_place(wrong['corner'])
        bubble.update(x=x / PTM, y=y / PTM)
        before = game.elapsed
        game.tick(20, self.random)
        self.assertTrue(bubble.get('gone'))
        self.assertEqual(game.sounds, [])
        self.assertAlmostEqual(game.elapsed - before, 0.0333, delta=0.01)
        self.assertEqual(game.effects[-1]['kind'], hb.FIZZLE)

    def test_a_bubble_left_alone_turns_its_answers_colour_then_expires(self):
        game = self.game()
        self.play(game)
        bubble = self.until_bubble(game)
        self.tick(game, 5050)
        self.assertTrue(bubble['warned'])
        self.assertEqual(bubble['hint'], game._answer(bubble['word'])['colour'])
        self.tick(game, 2050)
        self.assertTrue(bubble.get('gone'))
        self.assertTrue(any(e['kind'] == hb.FIZZLE and e['word'] == bubble['word'] for e in game.effects))

    def test_a_boss_round_adds_its_third_target_at_its_score(self):
        game = self.game(additional_target_score=5)
        self.play(game)
        bubble = self.until_bubble(game)
        self.drop(game, bubble, game._answer(bubble['word']))
        self.assertTrue(game.boss_added)
        self.assertEqual([t['corner'] for t in game.targets], [0, 1, 2])
        self.assertEqual(len({t['pack'] for t in game.targets}), 3)

    def test_the_round_ends_when_its_time_is_up(self):
        game = self.game(duration=5)
        self.play(game)
        self.tick(game, 5050)
        self.assertEqual(game.phase, hb.TIME_UP)
        self.assertEqual(game.time_shown, 0)
        self.tick(game, 1300)
        self.assertTrue(game.over)
        self.assertEqual(game.result, game.score)

    def test_the_tutorial_asks_shows_five_slides_and_can_be_seen_again(self):
        game = BubbleGame.opened(round_spec(), NativeRandom(5), tutorial=True)
        self.assertEqual(game.phase, hb.ASK)
        game.answer(True)
        for slide in range(1, hb.SLIDES + 1):
            self.assertEqual((game.phase, game.slide), (hb.SLIDE, slide))
            game.tap()
        self.assertEqual(game.phase, hb.READY)
        game.answer(False)
        self.assertEqual((game.phase, game.slide), (hb.SLIDE, 1))
        for _ in range(hb.SLIDES):
            game.tap()
        game.answer(True)
        self.assertEqual(game.phase, hb.GOALS)
        self.assertFalse(game.tutorial)
        thrown_in = BubbleGame.opened(round_spec(), NativeRandom(5), tutorial=True)
        thrown_in.answer(False)
        self.assertEqual(thrown_in.phase, hb.GOALS)

    def test_the_back_arrow_ends_the_round_with_its_score(self):
        game = self.game()
        self.play(game)
        game.score = 15
        game.leave()
        self.assertTrue(game.over and game.quit)
        self.assertEqual(game.result, 15)

    def test_a_saved_round_goes_on_as_the_same_round(self):
        game = self.game()
        self.play(game)
        self.tick(game, 4000)
        copy_ = BubbleGame(**copy.deepcopy(asdict(game)))
        copy_.validate()
        random_a, random_b = NativeRandom(3), NativeRandom(3)
        for _ in range(300):
            game.tick(16, random_a)
            copy_.tick(16, random_b)
        self.assertEqual(asdict(game), asdict(copy_))

    def test_a_thrown_bubble_keeps_about_a_fifth_of_the_fingers_speed_and_bounces_off_the_walls(self):
        game = self.game()
        self.play(game)
        bubble = self.until_bubble(game)
        game.grab(bubble['id'])
        game.drag(bubble['id'], -bubble['x'] * PTM, -bubble['y'] * PTM - 100)
        game.release(bubble['id'], 0.0, -1000.0)            # (1000 points a second, down)
        game.tick(17, self.random)
        self.assertAlmostEqual(bubble['vy'] * PTM, -1000 * 0.204, delta=5)
        self.tick(game, 1500)
        self.assertGreater(bubble['vy'], 0)                 # (off the bottom wall)

    def test_a_round_must_be_playable(self):
        for bad in (dict(word_packs=[]), dict(num_targets=4), dict(stars=[1, 2]), dict(spawn_configs=[]),
                    dict(duration='40')):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                BubbleGame.opened(round_spec(**bad), NativeRandom(5))


if __name__ == '__main__':
    unittest.main()
