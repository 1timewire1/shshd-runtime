"""An add-on's hint-only power-ups and its own round art (CUSTOM_ADDONS_PLAN.md B4: User Test's rounds without ch2rounds):
rules.powerups 'hint' gives one Hint refilling over rules.hint_refill_s; the sequel's screen reads the add-on's own fonts,
sounds and colours and draws its own Menu / Hint buttons."""
import io
import json
import os
from types import SimpleNamespace
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
os.environ.setdefault('SDL_AUDIODRIVER', 'dummy')

import pygame

from exp_runtime import addon_features as features
from exp_runtime import shadows_rounds as sr
from exp_runtime.randomness import Random48
from test_addon_manifest import MANIFEST, Library, manifest_bytes, AddonRoundTests
from test_shadows_round_renderer import KINDS, an_addon, png


def opened(**options):
    return sr.ShadowsRound.opened('Bedroom', [f'Thing {i}' for i in range(len(KINDS))], KINDS, {15: [13, 14]}, [15],
                                  Random48(1), source='ust', scoring=False, **options)


class HintOnlyRoundTests(unittest.TestCase):
    def test_one_hint_refilling(self):
        game = opened(hint_refill_ms=45000)
        game.validate()
        self.assertTrue(game.hint_only)
        self.assertFalse(game.sensor_ready)                       # (no Psychic Sensor)
        self.assertEqual((game.uses_left(sr.TIME_WARP), game.uses_left(sr.CLAIRVOYANCE)), (0, 0))
        self.assertFalse(game.can_use(sr.CLAIRVOYANCE))
        self.assertEqual(game.uses_left(sr.HINT), 1)
        self.assertTrue(game.hint())
        self.assertEqual((game.uses_left(sr.HINT), game.hint_charge), (0, 0.0))
        self.assertFalse(game.hint())
        game.tick(22500)
        self.assertAlmostEqual(game.hint_charge, 0.5)
        game.tick(22500)
        self.assertEqual(game.uses_left(sr.HINT), 1)
        self.assertTrue(game.hint())                              # (again, on another object)

    def test_the_power_ups_setting(self):
        unlimited = opened(hint_refill_ms=45000, powerups=sr.UNLIMITED)
        self.assertTrue(unlimited.hint())
        self.assertIsNone(unlimited.uses_left(sr.HINT))           # (Unlimited never waits)
        self.assertTrue(unlimited.can_use(sr.HINT))
        off = opened(hint_refill_ms=45000, powerups=sr.OFF)
        self.assertFalse(off.can_use(sr.HINT))

    def test_the_sequel_s_without_it(self):
        game = opened()
        self.assertFalse(game.hint_only)
        self.assertEqual(game.hint_charge, 1.0)
        self.assertTrue(game.sensor_ready)

    def test_no_spam_lock(self):
        game = opened(spam=False)
        for _ in range(12):
            game.tap([])
        self.assertEqual(game.lock_ms, 0)
        self.assertGreater(opened().spam_check and self._spammed(opened()), 0)

    @staticmethod
    def _spammed(game):
        for _ in range(12):
            game.tap([])
        return game.lock_ms

    def test_it_survives_a_save(self):
        from dataclasses import asdict
        game = opened(hint_refill_ms=45000)
        game.hint()
        game.tick(1000)
        saved = json.loads(json.dumps(asdict(game)))
        again = sr.ShadowsRound(**saved)
        again.validate()
        self.assertEqual((again.hint_refill_ms, again.hint_wait_ms), (45000, 44000))
        saved['hint_wait_ms'] = 50000
        with self.assertRaises(ValueError):
            sr.ShadowsRound(**saved).validate()


class HintOnlySourceTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(features._active.clear)
        self.addCleanup(features._merged.clear)

    def data(self, held=('ch2rounds',), **rules):
        from exp_runtime.runtime import claire_round_source
        lib = Library({'ust': {features.FEATURES: manifest_bytes(), 26000: json.dumps(dict(
            AddonRoundTests.SPEC, rules=dict(list_size=9, scoring=False, **rules))).encode()},
            **{addon: {} for addon in held}})
        features.activate(lib)
        self.lib = lib
        return claire_round_source(SimpleNamespace(library=lib))(31005)

    def test_rules_give_the_refill(self):
        from exp_runtime.claire_round_style import CLASSIC, OWN, SHADOWS, open_round
        data = self.data(powerups='hint', hint_refill_s=20, spam=False)
        self.assertEqual((data.options['hint_refill_ms'], data.options['spam']), (20000, False))
        self.assertFalse(open_round(data, Random48(1), 'once', OWN).spam_check)
        self.assertTrue(open_round(data, Random48(1), 'once', OWN).hint_only)
        self.assertFalse(open_round(data, Random48(1), 'once', SHADOWS).hint_only)   # (Round Style: the sequel's)
        open_round(data, Random48(1), 'once', CLASSIC).validate()
        self.assertEqual(self.data(powerups='hint').options['hint_refill_ms'], 45000)
        self.assertNotIn('hint_refill_ms', self.data().options)

    def test_claire_hart_s_power_ups_setting_doesn_t_reach_it(self):
        """Owner, 2026-12-01: under a Power-Ups setting left at Unlimited (or Off) from the Claire Hart games, the add-on's
        own Hint still recharges, and is there: the setting isn't offered for it."""
        from exp_runtime.claire_round_style import OWN, open_round
        data = self.data(powerups='hint', hint_refill_s=20)
        for setting in ('unlimited', 'off', 'once'):
            game = open_round(data, Random48(1), setting, OWN)
            self.assertEqual(game.powerups, sr.ONCE_EACH, setting)
            self.assertTrue(game.hint(), setting)
            self.assertEqual(game.uses_left(sr.HINT), 0, setting)           # (waits for its refill)
        plain = self.data()
        self.assertEqual(open_round(plain, Random48(1), 'unlimited', OWN).powerups, sr.UNLIMITED)   # (no Hint rules: the setting's)

    def test_the_unlimited_hints_switch(self):
        """Owner, 2026-12-01: an add-on declaring `hint_setting` offers Unlimited Hints (off by default) for its game; on,
        its own Hint never waits, and a round being played takes it at once; the Options row shows for its add-on game."""
        from exp_runtime.claire_round_style import OWN, open_round
        from exp_runtime.game_chooser import addon_rows
        from exp_runtime.menu import PER_GAME_PREFERENCES
        lib = Library({'ust': {features.FEATURES: manifest_bytes(hint_setting=True), 26000: json.dumps(dict(
            AddonRoundTests.SPEC, rules=dict(list_size=9, scoring=False, powerups='hint'))).encode()}})
        features.activate(lib)
        self.assertEqual(features.game_table('cod', 'UNLIMITED_HINTS', {}), {31950: None})
        self.assertIn('unlimited_hints', addon_rows('cod', 'usertest'))
        from exp_runtime.runtime import claire_round_source
        data = claire_round_source(SimpleNamespace(library=lib))(31005)
        on = open_round(data, Random48(1), 'off', OWN, unlimited_hints=True)
        self.assertEqual(on.powerups, sr.UNLIMITED)
        self.assertTrue(on.hint())
        self.assertIsNone(on.uses_left(sr.HINT))                         # (never waits)
        self.assertEqual(open_round(data, Random48(1), 'unlimited', OWN).powerups, sr.ONCE_EACH)
        self.assertIn('unlimited_hints', PER_GAME_PREFERENCES)
        with self.assertRaises(features.ManifestError):
            features.parse(manifest_bytes(hint_setting='yes'), 'cod')
        features.activate(Library({'ust': {features.FEATURES: manifest_bytes()}}))
        self.assertEqual(features.game_table('cod', 'UNLIMITED_HINTS', {}), {})          # (not declared: not offered)

    def test_the_sequel_s_need_its_art(self):
        from exp_runtime.claire_round_style import SHADOWS, open_round
        data = self.data(held=(), powerups='hint')
        self.assertTrue(open_round(data, Random48(1), 'once', SHADOWS).hint_only)    # (no ch2rounds: still the Hint)


class OwnArtTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        pygame.display.set_mode((1, 1))

    def renderer(self, own_changes, with_ch2=True):
        from exp_runtime.desktop_shadows_round import ShadowsRoundRenderer
        resources, spec, _ = an_addon()
        own = json.loads(json.dumps(spec, default=dict))
        resources[29001] = png((120, 52), (0, 200, 0, 255))
        resources[29002] = png((120, 52), (90, 90, 90, 255))
        resources[29003] = png((67, 43), (200, 200, 200, 255))          # (a wide arrow, User Test's shape)
        own.update(own_changes)
        library = SimpleNamespace(addon_resource=lambda addon, resource: resources.get(resource))
        r = ShadowsRoundRenderer(SimpleNamespace(library=library))
        r._specs['ust'] = own
        if with_ch2:
            r._specs['ch2rounds'] = spec
        return r

    def test_hint_only_buttons(self):
        r = self.renderer({'hud': {'cmp_backing_Top': 28000, 'cmp_backing_bottom': 28000, 'btn_hint_full': 29001,
                                   'btn_hint_empty': 29002, 'btn_menu': 29001},
                           'fonts': {'Bree': 28800}, 'colours': {'text': [20, 20, 20], 'count': [1, 2, 3]},
                           'sounds': {'GS_Hint_Power_Up': 7}, 'tutorial': None}, with_ch2=False)
        game = opened(hint_refill_ms=45000)
        r.draw_game(game, 16)
        self.assertEqual((r.CREAM, r.COUNT), ((20, 20, 20), (1, 2, 3)))
        self.assertEqual(r.sound_resource('GS_Hint_Power_Up'), 7)
        self.assertEqual(r.sound_addon(), 'ust')
        self.assertEqual(r.font('RobotoSlab-Bold', 12), r.font('Bree', 12))     # (a face it lacks: its first)
        self.assertFalse(r.has_tutorial())
        hint, menu = r.hint_rect(game), r.menu_rect()
        self.assertAlmostEqual(hint.width / hint.height, 120 / 52, delta=0.1)
        self.assertEqual((hint.centery, hint.height), (menu.centery, menu.height))     # (level with the Menu)
        self.assertAlmostEqual((hint.centerx + menu.centerx) / 2, r.bottom(-21, 0)[0], delta=1)   # (mirrored)
        self.assertEqual(r.hit(game, *hint.center), ('powerup', sr.HINT))
        self.assertEqual(r.hit(game, *r.menu_rect().center), ('menu',))
        self.assertIsNone(r.hit(game, *r.small_rect((359.3, 28)).center))        # (no eye)
        game.hint()
        game.tick(10000)
        r.draw_game(game, 16)                                                     # (refilling: drawn part full)

    def test_its_own_places_and_bottom_art(self):
        r = self.renderer({'hud': {'cmp_backing_bottom': 28000, 'btn_hint_full': 29001, 'btn_menu': 29001,
                                   'bar_back': 29002},
                           'fonts': {'Bree': 28800}, 'tutorial': None,
                           'buttons': {'menu': [-353, 22, 40], 'hint': [311, 22, 40]},
                           'bottom_art': [{'frame': 'bar_back', 'x': -21, 'width': 783}]}, with_ch2=False)
        game = opened(hint_refill_ms=45000)
        r.draw_game(game, 16)
        centre, wanted = r.hint_rect(game).center, r.bottom(311, 22)
        self.assertTrue(all(abs(a - b) <= 1 for a, b in zip(centre, wanted)), (centre, wanted))
        self.assertEqual(r.menu_rect().height, round(40 * r.kb))
        self.assertIn(('hud scaled', 'ust', 'bar_back', (round(783 * r.kb), round(783 * r.kb * 52 / 120)), False),
                      r._images)

    def test_its_own_arrows_are_drawn_at_claire_hart_s_weight(self):
        """Owner, 2026-12-01: a wide arrow of the add-on's own fitted Claire Hart's narrow tab and came out tiny; it is
        drawn OWN_ARROW_BOX across its longer side, and taps where it's drawn."""
        from exp_runtime.desktop_claire_round import ARROW_SIZE, OWN_ARROW_BOX
        plain = self.renderer({'hud': {'cmp_backing_bottom': 28000, 'btn_hint_full': 29001, 'btn_menu': 29001},
                               'fonts': {'Bree': 28800}, 'tutorial': None}, with_ch2=False)
        own = self.renderer({'hud': {'cmp_backing_bottom': 28000, 'btn_hint_full': 29001, 'btn_menu': 29001,
                                     'btn_arrow': 29003}, 'fonts': {'Bree': 28800}, 'tutorial': None}, with_ch2=False)
        for r in (plain, own):
            r.draw_game(opened(hint_refill_ms=45000), 16)
        f = own.k * 800 / 768
        left, right = own.arrows()
        self.assertAlmostEqual(left.width, OWN_ARROW_BOX * f, delta=1)
        self.assertAlmostEqual(left.height, ARROW_SIZE[1] * f, delta=1)
        self.assertEqual(right.right, own.canvas.get_width())
        self.assertAlmostEqual(plain.arrows()[0].width, ARROW_SIZE[0] * f, delta=1)     # (the tab keeps its size)

    def test_it_never_borrows_the_sequel_s_how_to_play(self):
        """Owner, 2026-12-01: rounds of an add-on's own (no tutorial in its spec) showed the sequel's How To Play "?" when
        ch2rounds was held; a game's tutorial is its own."""
        r = self.renderer({'hud': {'cmp_backing_bottom': 28000, 'btn_hint_full': 29001, 'btn_menu': 29001},
                           'fonts': {'Bree': 28800}})
        r._specs['ust'].pop('tutorial', None)
        self.assertTrue(r._specs['ch2rounds'].get('tutorial'))
        r.draw_game(opened(hint_refill_ms=45000), 16)
        self.assertFalse(r.has_tutorial())
        r.open_tutorial()
        self.assertIsNone(r.tutorial)

    def test_it_reads_ahead_without_the_sequel_s_add_on(self):
        """Owner, 2026-12-01 (H8c): read ahead under its skip prompt, before its first frame, an add-on's round looked for the
        sequel's HUD (its own add-on unknown yet) and, without ch2rounds, wasn't read ahead at all."""
        r = self.renderer({'hud': {'cmp_backing_Top': 28000, 'cmp_backing_bottom': 28000, 'btn_hint_full': 29001,
                                   'btn_hint_empty': 29002, 'btn_menu': 29001},
                           'fonts': {'Bree': 28800}, 'tutorial': None}, with_ch2=False)
        game = opened(hint_refill_ms=45000)
        self.assertIsNone(r._hud_source)
        for _ in r.preload_steps(game):
            self.assertEqual(r._hud_source, 'ust')
        r.draw_game(game, 16)

    def test_hint_only_on_the_sequel_s_art(self):
        r = self.renderer({})
        game = opened(hint_refill_ms=45000)
        r.draw_game(game, 16)
        self.assertEqual(r.hint_rect(game), r.sensor_rect())
        self.assertEqual(r.hit(game, *r.sensor_rect().center), ('powerup', sr.HINT))
        self.assertEqual(r.CREAM, (239, 236, 226))                                # (its own spec has no colours)


if __name__ == '__main__':
    unittest.main()
