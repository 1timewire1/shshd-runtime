"""The BREW games' catch game: its rules (brew_catch.py, shs08.5.mod's own code), and the translator's call (brew.py catch_game)."""
from dataclasses import asdict
import random
import unittest

from exp_runtime.brew_catch import (ANGLED, CIRCLE_POINTS, END_MS, FIELD_HEIGHT, FIELD_WIDTH, ORBIT, SIDEWAYS, TICK_MS, CatchGame)
from exp_runtime.runtime import _typed_value
from exp_runtime.vm import KiwiVM, StopKind

import test_translate
from test_translate import HAS_PIL, Rewriter, call, program

SIZES = {133: (29, 26), 151: (30, 30), 152: (30, 30)}
ITEMS = [(-2, 151, 20), (4, 152, 30)]


class Rng:
    def __init__(self, seed=1):
        self.random = random.Random(seed)

    def next(self):
        return self.random.getrandbits(31)

    def below(self, bound):
        return self.random.randrange(bound)


def opened(mode=ORBIT, target=45, items=ITEMS, rng=None, chance=0, angle=0):
    return CatchGame.opened(mode, target, 350, 350, 50 if mode == ORBIT else 0, chance, angle, 133, items, SIZES, rng or Rng())


def play(game, rng, ms=60000, step=33):
    for elapsed in range(0, ms, step):
        if game.tick(step, rng):
            return elapsed
    raise AssertionError('the game never finished')


class CatchRulesTests(unittest.TestCase):
    def test_a_lap_of_the_orbit_takes_two_seconds_whatever_the_frame_rate(self):
        for step in (16, 33, 50, 100):
            game = opened(items=[(4, 152, 1)])
            game.spawn_ms = -10 ** 6
            start = game.orbit_at
            for _ in range(2000 // step):
                game.tick(step, Rng())
            game.tick(2000 % step, Rng())
            self.assertEqual(game.orbit_at, start, step)
        self.assertEqual(TICK_MS * CIRCLE_POINTS, 2000)

    def test_turning_back_goes_the_other_way_round(self):
        game = opened(items=[(4, 152, 1)])
        game.spawn_ms = -10 ** 6                # nothing comes, and it isn't over
        start, direction = game.orbit_at, game.direction
        game.press()
        game.tick(TICK_MS, Rng())
        self.assertEqual(game.orbit_at, (start - direction) % CIRCLE_POINTS)

    def test_an_item_touching_the_player_scores_its_value_and_goes(self):
        game = opened(items=[(4, 152, 1), (-2, 151, 1)])
        game.objects = [[game.x, game.y, 0, 0, 0], [game.x, game.y, 0, 0, 1]]
        game.spawn_ms = -10 ** 6                # nothing new
        game.tick(11, Rng())
        self.assertEqual((game.score, game.objects), (2, []))

    def test_the_score_stays_between_nothing_and_the_target(self):
        game = opened(items=[(-2, 151, 1)])
        game.objects = [[game.x, game.y, 0, 0, 0]]
        game.spawn_ms = -10 ** 6
        game.tick(11, Rng())
        self.assertEqual(game.score, 0)
        game = opened(target=3, items=[(4, 152, 1)])
        game.objects = [[game.x, game.y, 0, 0, 0]]
        game.tick(11, Rng())
        self.assertEqual((game.score, game.result, game.over, game.out_of_items), (3, 3, True, False))

    def test_every_kind_ends_once_its_items_are_gone_and_a_second_after(self):
        for mode in (ORBIT, ANGLED, SIDEWAYS):
            rng = Rng(mode)
            game = opened(mode, target=500, rng=rng, chance=50, angle=40)
            play(game, rng)
            self.assertEqual((game.remaining, game.objects, game.digit), (0, [], 0), mode)
            self.assertTrue(game.out_of_items and 0 <= game.result <= 500)
            self.assertGreater(game.end_ms, END_MS)

    def test_items_stay_in_play_only_inside_the_field(self):
        rng = Rng(3)
        game = opened(ANGLED, target=500, rng=rng, chance=100, angle=40)
        for _ in range(300):
            game.tick(33, rng)
            for item in game.objects:
                # (one step past an edge at most: the next step takes it away)
                self.assertTrue(-60 <= item[0] >> 8 <= FIELD_WIDTH + 10 and -60 <= item[1] >> 8 <= FIELD_HEIGHT + 10)
            self.assertTrue(0 < game.x >> 8 < FIELD_WIDTH)

    def test_the_ring_counts_down_from_nine(self):
        game = opened(items=[(4, 152, 9)])
        self.assertEqual(game.digit, 9)
        game.remaining = 0
        game.objects = [[0, 0, 0, 0, 0]]
        self.assertEqual(game.digit, 1)            # not over yet: an item's still in play
        game.objects = []
        self.assertEqual(game.digit, 0)

    def test_a_game_in_progress_saves_and_comes_back(self):
        rng = Rng(5)
        game = opened(rng=rng)
        for _ in range(40):
            game.tick(33, rng)
        back = _typed_value(asdict(game), CatchGame)
        back.validate()
        self.assertEqual(back, game)
        broken = _typed_value(dict(asdict(game), direction=0), CatchGame)
        with self.assertRaises(ValueError):
            broken.validate()


class CatchSkipTests(unittest.TestCase):
    def test_a_game_with_a_middle_band_offers_each_and_finishes_with_its_score(self):
        """Most of the Campaign's catch games part at the target only; about 30 also at 30 (0-29, 30-44, 45)."""
        from exp_runtime.choice_hints import brew_catch_outcomes
        from exp_runtime.runtime import Session
        from test_runtime import Resources, host_call, text_words
        from test_vm import program as vm_program
        words, refs = text_words('High.', 'Middle.', 'Low.')
        high, mid, low = refs
        items = len(words)
        words += [1, 4, 152, 30, 133, 29, 26, 152, 30, 30]          # one kind of item; sizes: the player's picture, then the item's
        sizes = items + 4
        def body(halt):
            return [*host_call(221, ORBIT, 45, 350, 350, 50, 0, 0, 133, items, sizes, 2),
                    0x21, (0x1a, 45), 0x0d, (0x2b, 5),         # score >= 45, else on to the next test
                    *host_call(13, high, 0), (0x29, halt),
                    0x21, (0x1a, 30), 0x0d, (0x2b, 5),         # score >= 30, else on to the low line
                    *host_call(13, mid, 0), (0x29, halt),
                    *host_call(13, low, 0), 0x33]
        source = vm_program(*body(len(body(0)) - 1), words=words)
        session = Session(Resources(source))
        action = session.advance()
        self.assertEqual(action.name, 'brew_catch')
        before = session.snapshot()
        outcomes = brew_catch_outcomes(session)
        self.assertEqual(outcomes, [(0, 29), (30, 44), (45, None)])
        self.assertEqual(session.snapshot(), before)
        from exp_runtime.desktop import brew_catch_skip_options
        self.assertEqual(brew_catch_skip_options(outcomes, 45),
                         (('Score 45', 'Score 30 to 44', 'Score 0 to 29', 'Play'), (45, 30, 0)))
        self.assertEqual(brew_catch_skip_options([(0, 44), (45, None)], 45), (('Win', 'Lose', 'Play'), (45, 0)))
        with self.assertRaises(ValueError):
            session.skip_brew_catch(46)
        action = session.skip_brew_catch(30)
        self.assertEqual((action.name, action.details['text']), ('dialogue', 'Middle.'))

    def test_with_the_translators_cut_offs_it_previews_one_score_per_stretch(self):
        # Faster on the phone (owner, 2026-11-06: the prompt took 1-2.3 s on the g54 trying every fifth score).
        from unittest import mock
        from exp_runtime import choice_hints
        from exp_runtime.runtime import Session
        from test_runtime import Resources, host_call, text_words
        from test_vm import program as vm_program
        words, (high, mid, low) = text_words('High.', 'Middle.', 'Low.')
        items = len(words)
        words += [1, 4, 152, 30, 133, 29, 26, 152, 30, 30]
        sizes, cuts = items + 4, items + 10
        words += [2, 30, 45]                                        # the translator's table: two cut-offs

        def body(halt):
            return [*host_call(221, ORBIT, 45, 350, 350, 50, 0, 0, 133, items, sizes, 2, cuts),
                    0x21, (0x1a, 45), 0x0d, (0x2b, 5), *host_call(13, high, 0), (0x29, halt),
                    0x21, (0x1a, 30), 0x0d, (0x2b, 5), *host_call(13, mid, 0), (0x29, halt),
                    *host_call(13, low, 0), 0x33]
        session = Session(Resources(vm_program(*body(len(body(0)) - 1), words=words)))
        session.advance()
        self.assertEqual(choice_hints.brew_catch_cuts(session), [30, 45])
        tried, real = [], choice_hints._preview_story

        def counted(s, finish, value, *args, **kwargs):
            tried.append(value)
            return real(s, finish, value, *args, **kwargs)
        with mock.patch.object(choice_hints, '_preview_story', counted):
            outcomes = choice_hints.brew_catch_outcomes(session)
        self.assertEqual((outcomes, tried), ([(0, 29), (30, 44), (45, None)], [0, 30, 45]))


@unittest.skipUnless(HAS_PIL, 'needs Pillow for the translator')
class CatchCutTests(unittest.TestCase):
    def test_the_cut_offs_are_read_from_each_comparison_of_the_stored_score(self):
        import brew
        catch = (0x1f, 19 << 8 | 6)
        store = [(0x21, None), (0x3e, None), (0x15, None)]
        load = [(0x5f, None), (0x3f, None)]
        code = [catch, *store, *load, (0x1a, 45), (0x0d, None), *load, (0x1a, 30), (0x0e, None),
                *load, (0x5a, None), (0x0a, None), (0x33, None)]
        self.assertEqual(brew.catch_cuts(code, 0), [1, 30, 45])        # >= 45, < 30, == 0
        summed = [catch, *store, *load, (0x1a, 45), (0x0d, None), *load, (0x50, None), (0x33, None)]
        self.assertIsNone(brew.catch_cuts(summed, 0))                  # a sum: the prompt tries every score instead
        self.assertIsNone(brew.catch_cuts([catch, (0x33, None)], 0))    # the result never kept

    def test_a_helpers_own_local_is_read_only_within_the_helper(self):
        # Classic and M.A.S.H. keep the score in a local of the helper the catch game is in (owner, 2026-11-07: their skip
        # prompts were slow on the g54). The local is the frame address pushed before the call's arguments.
        import brew
        args = [(0x1a, 45), (0x1a, 350), (0x1a, 350), (0x1a, 50), (0x40, 900), (0x1a, 152)]
        call = [(0x5f, None), *args, (0x1f, 19 << 8 | 6), (0x21, None), (0x3e, None), (0x15, None)]
        other = [(0x22, None), (0x43, None), (0x48, None), (0x4a, None), (0x5f, None), (0x3f, None), (0x50, None)]
        at = 7
        # Compared as itself, as `0x41 0`, and the other way round (`30 <= score`); another function's local 0 isn't it.
        code = [*call, (0x5f, None), (0x3f, None), (0x1a, 45), (0x0d, None), (0x41, 0), (0x1a, 20), (0x0e, None),
                (0x1a, 30), (0x5f, None), (0x3f, None), (0x0f, None), *other]
        self.assertEqual(brew.catch_cuts(code, at), [20, 30, 45])
        # Never read back: it changes nothing.
        self.assertEqual(brew.catch_cuts([*call, (0x5b, None), *other], at), [])
        # Never taken, and a service answering in R (random, 6) replaces it before anything reads R.
        untaken = [*args, (0x1f, 19 << 8 | 6), (0x5b, None), (0x1a, 4), (0x1f, 6 << 8 | 1), (0x21, None), (0x33, None)]
        self.assertEqual(brew.catch_cuts(untaken, 6), [])
        # A service that answers nothing (a line, 72) leaves R: the next read may be the score.
        kept = [*args, (0x1f, 19 << 8 | 6), (0x1a, 4), (0x1f, 72 << 8 | 1), (0x21, None), (0x33, None)]
        self.assertIsNone(brew.catch_cuts(kept, 6))


@unittest.skipUnless(HAS_PIL, 'needs Pillow for the translator')
class CatchCallTests(unittest.TestCase):
    def run_call(self, query, word_result=5, game_result=40, page=None, items=None):
        import brew
        words = list(items or [2, -2 & 0xffff, 151, 20, 4, 152, 30])
        code = [(0x1A, 45), (0x1A, 350), (0x1A, 350), (0x1A, 50), (0x1A, 0), (0x1A, 133), call(19, 6), 0x21, call(99, 1), 0x33]
        if page is not None:                # BREW's page before the game: (title, text) to 12
            title, text = len(words), len(words) + len(test_translate.text_words(page[0]))
            words += test_translate.text_words(page[0]) + test_translate.text_words(page[1])
            code = [(0x1A, title), (0x1A, text), call(12, 2)] + code
        prog = program(*code, words=words)
        rewriter = Rewriter(prog)
        context = brew.script_context(rewriter, 25001, {}, True, prog, SIZES)
        for pc, service, argc in rewriter.calls():
            if service == 19:
                brew.catch_game(rewriter, pc, argc, context)
            elif service == 12:
                brew.game_page(rewriter, pc, argc, context)
        vm = KiwiVM(rewriter.finish())
        seen, store = {}, {}

        def read(address):
            out = bytearray()
            for w in vm.data[address:]:
                w &= 0xffff
                for c in (w >> 8, w & 255):
                    if not c:
                        return out.decode()
                    out.append(c)
        for _ in range(20000):
            stop = vm.run()
            if stop.kind == StopKind.HALT:
                return seen
            args, answer = stop.args, 0
            if stop.yield_id == 70:
                answer = query
            elif stop.yield_id == 25:
                test_translate.BrewShimTests.brew_append(vm, args)
            elif stop.yield_id == 71:
                seen[71] = (read(args[0]), read(args[1]), read(args[2]), read(args[3]))
                answer = word_result
            elif stop.yield_id == 33:
                seen[33] = (read(args[0]), read(args[1]))
            elif stop.yield_id == 221:
                seen[221] = list(args[:8]) + [list(vm.data[args[8]:args[8] + 7])]
                answer = game_result
            elif stop.yield_id == 99:
                seen[99] = args[0]
            elif stop.yield_id == 52:
                store[args[0], args[1]] = args[2]
            elif stop.yield_id == 53:
                answer = store.get((args[0], args[1]), 0)
            vm.resume(answer)
        self.fail('did not halt')

    def test_with_the_switch_on_it_plays_the_catch_game_and_returns_its_score(self):
        seen = self.run_call(1)
        self.assertNotIn(71, seen)
        self.assertEqual(seen[221][:8], [ORBIT, 45, 350, 350, 50, 0, 0, 133])
        self.assertEqual(seen[221][8], [2, -2, 151, 20, 4, 152, 30])
        self.assertEqual(seen[99], 40)

    def test_with_it_off_it_plays_a_word_game_and_scales_its_result_onto_the_target(self):
        for result, score in ((6, 45), (9, 45), (5, 37), (4, 30), (0, 0)):
            seen = self.run_call(0, result)
            self.assertNotIn(221, seen)
            self.assertEqual(seen[71][2:], ('Happy|Smile', 'Scared|Nervous'))
            self.assertEqual(seen[99], score, result)

    def test_the_word_game_drops_the_catch_games_points_and_its_generic_title(self):
        page = ('Instructions', 'Dodge the scared faces to keep fear out of your heart! Try to stay happy. 45 pts to pass.')
        seen = self.run_call(0, 6, page=page)
        self.assertEqual(seen[71][:2], ('Think fast!', 'Dodge the scared faces to keep fear out of your heart! Try to stay happy.'))
        seen = self.run_call(0, 6, page=('Bowl right!', 'Knock down the pins! 55 points to win!'))
        self.assertEqual(seen[71][:2], ('Bowl right!', 'Knock down the pins!'))

    def test_a_game_won_by_the_lowest_score_turns_its_word_game_around(self):
        page = ('Instructions', "Don't hit the pows! Get the lowest score you can!")
        for result, score in ((6, 0), (5, 8), (0, 45)):
            seen = self.run_call(0, result, page=page)
            self.assertEqual(seen[71], ('Think fast!', "Don't hit the pows!", 'Scared|Nervous', 'Happy|Smile'))
            self.assertEqual(seen[99], score, result)

    def test_two_kinds_with_one_picture_add_its_words_once(self):
        items = [(4, 152, 20), (2, 152, 10), (-2, 151, 5)]
        words = [len(items)] + [v & 0xffff for item in items for v in item]
        seen = self.run_call(0, 6, items=words)
        self.assertEqual(seen[71][2:], ('Happy|Smile', 'Scared|Nervous'))

    def test_the_real_game_keeps_brews_page_as_it_is(self):
        page = ('Instructions', 'Dodge the scared faces. 45 pts to pass.')
        self.assertEqual(self.run_call(1, page=page)[33], page)

    def test_every_picture_has_two_words(self):
        import brew
        self.assertTrue(all(len(pair) == 2 and all(pair) for pair in brew.CATCH_WORDS.values()))
        self.assertEqual(set(SIZES) - set(brew.CATCH_WORDS), set())

    def test_a_story_catching_a_late_picture_is_found(self):
        # 3.4 Valentine's Day dodges apples (101), added in the add-on's revision 17 (2026-12-18)
        import brew
        self.assertTrue(set(brew.CATCH_LATE) <= set(brew.CATCH_WORDS))
        late = [2, 4, 133, 20, -2 & 0xffff, 101, 30]
        plain = [2, 4, 133, 20, -2 & 0xffff, 151, 30]
        self.assertTrue(brew.catches_late({25002: program(0x33, words=late).to_bytes()}))
        self.assertFalse(brew.catches_late({25002: program(0x33, words=plain).to_bytes(), 3: b'not a script'}))


if __name__ == '__main__':
    unittest.main()


class UnknownPictures(unittest.TestCase):
    def test_a_picture_the_add_on_doesnt_draw_is_left_out_not_an_error(self):
        # An episode made in the Creator may name a catch picture its add-on lacks (Stage 6, 2026-11-17: a Hollywood
        # episode given BREW's numbers stopped the player with a KeyError). The game plays on, that picture unseen.
        import os
        from types import SimpleNamespace
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        import pygame
        pygame.init()
        self.addCleanup(pygame.quit)
        pygame.display.set_mode((64, 64))
        from exp_runtime.desktop_brew_catch import BrewCatchRenderer
        game = CatchGame.opened(ANGLED, 45, 350, 350, 0, 50, 40, 133, [(3, 151, 20), (-3, 152, 20)], SIZES, Rng())
        game.objects.append([0, 0, 0, 0, 0])
        renderer = BrewCatchRenderer(SimpleNamespace(library=None))
        drawn = []
        spec = dict(frame=1, ring=2, digits=list(range(10, 20)), captions=[3, 4],
                    pictures={'151': [7, 30, 30]})                        # neither the player (133) nor 152
        renderer._spec = lambda: (spec, None)
        renderer.skin = lambda spec: None
        renderer.java_look = lambda: False
        renderer.image = lambda resource: (drawn.append(resource), pygame.Surface((30, 30)))[1]
        renderer.draw(SimpleNamespace(engine=SimpleNamespace(brew_catch=game)))
        self.assertNotIn(133, drawn)
