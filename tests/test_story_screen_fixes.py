"""Story screens, the VM's services and mini-game saves (the 2026-12 audit's findings)."""
import importlib.util
import json
import os
from types import SimpleNamespace
import unittest

from exp_runtime import dsi
from exp_runtime.brew_catch import ANGLED, ORBIT
from exp_runtime.engine import EngineState
from exp_runtime.nr_arena import NRArena, PORTRAIT
from exp_runtime.runtime import SaveError, Session
from exp_runtime.vm import KiwiVM
from exp_runtime.x360_diss import X360_DISS
from exp_runtime.x360_games import X360_LEASH, X360_SLOT
from test_nr_arena import resources as arena_resources
from test_runtime import Resources, host_call, text_words
from test_vm import program
from test_vm_linked import linked


def again(session):
    return Session.from_snapshot(session.resources, json.loads(json.dumps(session.snapshot())))


class RefusedGames(unittest.TestCase):
    """A mini-game a script cannot mean to play stops with a reason, before anything opens."""
    def dispatch(self, *call, words=(0,)):
        session = Session(Resources(program(*call, 0x33, words=words)))
        return session, session.advance()

    def refused(self, *call, words=(0,), reason):
        session, action = self.dispatch(*call, words=words)
        self.assertEqual(action.name, 'unhandled_yield')
        self.assertIn(reason, action.details['reason'])
        for game in ('shs11_memory', 'shs11_reflex', 'brew_catch'):
            self.assertIsNone(getattr(session.engine, game))

    def memory(self, target=100, count=1, word='ELF'):
        words, (cue, answer) = text_words('Cue', word)
        table = len(words)
        return host_call(219, 60, target, count, table, 0), [*words, cue, answer, 20, 10, 600, 4000]

    def test_memory(self):
        call, words = self.memory()
        self.assertEqual(self.dispatch(*call, words=words)[1].name, 'shs11_memory')
        for change in (dict(target=0), dict(target=-5), dict(count=0), dict(word='')):
            with self.subTest(change):
                call, words = self.memory(**change)
                self.refused(*call, words=words, reason='Memory cannot be played')

    def test_reflex(self):
        for target, count in ((0, 0), (100, 0)):
            with self.subTest(target=target):
                self.refused(*host_call(220, 60, target, count, 0, 0), reason='Reflex cannot be played')

    def test_the_catch_game(self):
        words = [1, 0xFFFE, 151, 20, 133, 10, 10, 151, 10, 10]          # one kind of item, then two pictures' sizes
        good = (ORBIT, 45, 350, 350, 50, 0, 0, 133, 0, 4, 2)
        self.assertEqual(self.dispatch(*host_call(221, *good), words=words)[1].name, 'brew_catch')
        for at, value in ((0, 7), (1, 0), (2, 0), (4, 0)):
            with self.subTest(argument=at):
                call = list(good)
                call[at] = value
                self.refused(*host_call(221, *call), words=words, reason='catch game cannot be played')
        # (the other kinds have no use for the spread)
        self.assertEqual(self.dispatch(*host_call(221, ANGLED, *good[1:4], 0, *good[5:]), words=words)[1].name, 'brew_catch')


class TextTests(unittest.TestCase):
    def test_a_character_the_vm_cannot_hold_is_written_as_its_stand_in(self):
        vm = KiwiVM(program(0x33, words=[0] * 20))
        EngineState.write_text(vm, 0, 'S\u0153ur\u2026 \u20ac5, \u00e9t\u00e9')
        self.assertEqual(EngineState().read_text(vm, 0), 'Soeur... EUR5, \u00e9t\u00e9')

    def test_a_preview_does_not_move_the_storys_place_in_its_translation(self):
        from copy import deepcopy
        table = dict(lines={'sure': {'fr': 'Bien s\u00fbr.'}, 'are you coming': {'fr': 'Tu viens ?'}, 'no': {'fr': 'Non.'}},
                     context={'sure': {'are you coming': {'fr': "D'accord."}}})
        shared = dsi.Translation(table, 'fr')
        engine = EngineState()
        engine.hd_version, engine.translation_source = (1, 4), dsi.Source(lambda language=None: shared)
        self.assertEqual(engine.substitute('Are you coming?'), 'Tu viens ?')
        preview = deepcopy(engine)
        self.assertIs(preview.translation().lines, shared.lines)                # (the tables are never copied)
        self.assertEqual(preview.substitute('Sure.'), "D'accord.")              # it goes on from the story's place...
        self.assertEqual(preview.substitute('No.'), 'Non.')
        self.assertEqual(engine.substitute('Sure.'), "D'accord.")               # ...and leaves it there
        self.assertEqual(engine.substitute('Sure.'), 'Bien s\u00fbr.')


class NestedScriptTests(unittest.TestCase):
    def test_a_nested_script_runs_beside_the_linked_segment_and_its_save_loads(self):
        library = linked(0x43, data_boundary=200, code_boundary=100)
        words, (line,) = text_words('Inside.')
        scripts = {25001: program(*host_call(223, 25002), 0x33), 25002: program(*host_call(13, line, 0), 0x33, words=words)}
        resources = arena_resources(None, library)
        resources.program = lambda scene: scripts[scene]
        session = Session(resources, start_script=25001)
        self.assertEqual(session.advance().name, 'dialogue')
        self.assertIs(session.vm.linked, library)
        loaded = again(session)
        self.assertEqual((loaded.vm.linked, loaded.nest_stack[0][1].linked), (library, library))


class FadeSaveTests(unittest.TestCase):
    """A save made while a scene change fades into any screen loads (it was set aside as corrupt)."""
    def fading(self, call, words, game='cod'):
        base, (line,) = text_words('Before.')
        story = Resources(program(*host_call(16, 1), *host_call(13, line, 0), *call(len(base)), 0x33, words=[*base, *words]))
        story.library.game_id = game
        session = Session(story)
        session.advance()
        session.tick(4000)
        session.answer()
        session.tick(1800)
        self.assertTrue(session.transitioning)
        self.assertEqual(session.engine.scene_transition.phase, 3)
        return session

    def test_games(self):
        text, (cue, answer) = text_words('Cue', 'ELF')
        table = len(text)
        calls = dict(
            shs11_memory=(lambda at: host_call(219, 60, 100, 1, at + table, 0), [*text, 0, 0, 20, 10, 600, 4000]),
            x360_diss=(lambda at: host_call(X360_DISS, 0), [0]),
            x360_slot=(lambda at: host_call(X360_SLOT), [0]), x360_leash=(lambda at: host_call(X360_LEASH), [0]))
        for name, (call, words) in calls.items():
            with self.subTest(name):
                if name == 'shs11_memory':
                    base = len(text_words('Before.')[0])
                    words = [*text, base + cue, base + answer, 20, 10, 600, 4000]
                session = self.fading(call, words)
                self.assertEqual(session.pending.name, name)
                loaded = again(session)
                self.assertEqual(loaded.pending.name, name)
                before = json.dumps(loaded.snapshot()['engine'][name])
                loaded.tick(1800, pause_minigame=True)
                self.assertFalse(loaded.transitioning)
                self.assertEqual(json.dumps(loaded.snapshot()['engine'][name]), before)     # it waited for the fade

    def test_an_ending_is_never_faded_into(self):
        session = self.fading(lambda at: host_call(X360_DISS, 0), [0])
        state = json.loads(json.dumps(session.snapshot()))
        state['pending']['name'] = 'finished'
        with self.assertRaises(SaveError):
            Session.from_snapshot(session.resources, state)

    def test_a_cutscene_under_the_closing_blinds(self):
        from test_cutscene import session_for, story
        session = session_for(story())
        session.cutscenes = True
        session.advance()
        session.tick(100)
        for _ in range(3):
            session.answer()
        self.assertEqual((session.pending.name, session.engine.scene_transition.phase), ('cutscene', 4))
        loaded = again(session)
        loaded.cutscenes = True
        for _ in range(400):
            action = loaded.tick(50)
            if not loaded.transitioning:
                break
        self.assertEqual((action.name, action.details['text']), ('dialogue', 'After'))


class ArenaTests(unittest.TestCase):
    def test_a_ring_stepped_onto_its_first_slot_can_be_saved_at_every_frame(self):
        arena = NRArena.opened(False, True)
        arena.set(0, 729, 4)
        arena.set(0, 740, 0)
        arena.set(0, 720, 1)                                # the arrows step it
        arena.set(0, 719, 1000)
        landed = 0
        for key in (-4, -3, -3, -4) * 4:
            arena.press(key)
            for _ in range(60):
                arena.tick(16)
                NRArena.from_data(json.loads(json.dumps(arena.to_data())))
                landed += arena.angle == 0 and not arena.direction
        self.assertGreater(landed, 0)

    def test_values_the_library_has_no_meaning_for_are_ignored(self):
        arena = NRArena.opened(False, True)
        before = arena.motion, arena.item_kind
        arena.set(0, 740, 5)
        arena.set(0, 723, 0)
        self.assertEqual((arena.motion, arena.item_kind), before)
        arena.set(0, 723, PORTRAIT)
        arena.validate()


class Layouts:
    """A layout bank of plain boxes, each 60 points high with 10-point margins."""
    def bank(self):
        class Every(dict):
            def __missing__(self, key):
                return SimpleNamespace(height=60)
        return SimpleNamespace(layouts=Every())

    def rectangle(self, layout, node, size):
        return 10, 5, size[0] - 20, size[1] - 10


class ChoiceFitTests(unittest.TestCase):
    def page(self, characters, scale=1, pitch=1, options=4, portrait=False):
        from exp_runtime.hd_choice import FontMetrics, hd_choice_page
        from exp_runtime.fonts import BitmapFont, Glyph
        glyphs = {code: Glyph(code, 0, 0, 9 * scale, 12 * scale, 0, 0, 9 * scale) for code in range(32, 127)}
        font = BitmapFont('test', 16, 18, 'test', glyphs, {})
        text = ('word ' * (characters // 5 + 1))[:characters]
        details = dict(title='Pick', text=text, options=['One', 'Two', 'Three', 'Four'][:options],
                       enabled=[True] * options, timeout_ms=0)
        metrics = FontMetrics(font, 12 * scale, 6 * pitch)
        return hd_choice_page(Layouts(), details, theme=1, has_portrait=portrait, title=FontMetrics(font, 12, 6), title_font='t',
                              description=metrics, description_font='d', option=metrics, color=(0, 0, 0), option_color=(0, 0, 0))

    def test_an_answer_always_stays_on_show(self):
        short = self.page(80)
        self.assertFalse(short.crowded)
        self.assertEqual(short.max_scroll, 0)
        for characters in (900, 2000):
            page = self.page(characters)
            self.assertTrue(page.crowded)
            self.assertGreater(page.table.height, 0)
            self.assertGreaterEqual(page.top, 0)
            self.assertGreater(page.max_scroll, 0)              # (the other three scroll)
        self.assertFalse(self.page(900, scale=.4, pitch=.4).crowded)

    @unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
    def test_a_crowded_choice_is_laid_out_smaller_from_the_games_own_size_down(self):
        from exp_runtime.desktop_choice import ChoiceRenderer
        renderer = ChoiceRenderer.__new__(ChoiceRenderer)
        tried = []

        def make(details, theme, has_portrait, **options):
            tried.append((renderer.text_scale, renderer.pitch()))
            return SimpleNamespace(crowded=len(tried) < 4)
        renderer.text_scale = 1.4
        self.assertFalse(renderer.fitting_page(make, {}, 1, False).crowded)
        self.assertEqual(tried, [(1.4, 1.4), (1, 1), (.85, 1), (.7, 1)])
        tried.clear()
        renderer.text_scale, make_once = 1, lambda *a, **k: SimpleNamespace(crowded=False)
        renderer.fitting_page(make_once, {}, 1, False)
        self.assertEqual((renderer.text_scale, renderer.text_pitch), (1, None))


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class DeliverTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        import pygame
        from exp_runtime.application import Application
        self.pg = pygame
        self.app = Application.__new__(Application)
        self.app.screen, self.app.message, self.app.update_prompt, self.app.quit_requested = 'menu', None, None, False
        self.app.guarded = lambda name, function, *args, default=None: function(*args)

    def delivered(self, *names, changes_at=0, **options):
        seen = []

        def handle(event):
            seen.append(event.name)
            if len(seen) == changes_at + 1:
                self.app.screen = 'other'
            return event.name != 'QUIT'
        events = [SimpleNamespace(type=getattr(self.pg, name), name=name) for name in names]
        return seen, self.app.deliver(events, handle, self.app.input_token(), **options)

    def test_a_press_is_not_passed_on_to_a_new_screen_but_the_rest_is(self):
        seen, running = self.delivered('MOUSEBUTTONDOWN', 'MOUSEBUTTONDOWN', 'KEYDOWN', 'TEXTINPUT', 'MOUSEMOTION',
                                       'MOUSEBUTTONUP', 'KEYUP', 'WINDOWFOCUSLOST')
        self.assertEqual(seen, ['MOUSEBUTTONDOWN', 'MOUSEBUTTONUP', 'KEYUP', 'WINDOWFOCUSLOST'])
        self.assertTrue(running)

    def test_the_windows_close_button_after_a_click_closes(self):
        self.assertEqual(self.delivered('MOUSEBUTTONDOWN', 'KEYDOWN', 'QUIT'), (['MOUSEBUTTONDOWN', 'QUIT'], False))

    def test_on_a_phone_the_apps_own_events_never_count_as_the_input(self):
        quiet = frozenset((self.pg.WINDOWFOCUSLOST, self.pg.FINGERDOWN))
        seen, _ = self.delivered('WINDOWFOCUSLOST', 'MOUSEBUTTONDOWN', 'FINGERDOWN', quiet=quiet)
        self.assertEqual(seen, ['WINDOWFOCUSLOST', 'MOUSEBUTTONDOWN', 'FINGERDOWN'])


if __name__ == '__main__':
    unittest.main()
