"""v1.3.0's features by the way a player gets to them, in a real `Application` over an authored library: their own tests use
stand-ins, which hold each feature's logic but not that the app leads to it (audit TEST-13, 2026-12-30)."""
from concurrent.futures import Future
import importlib.util
import json
import os
import unittest

os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
from exp_runtime import dark_mode, menu_text, text_size
from exp_runtime.content import ContentLibrary
from exp_runtime.problem_report import Outbox
from test_runtime import host_call, text_words
import test_save_fixes


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class FeatureEntries(unittest.TestCase):
    make = test_save_fixes.InALibrary.make

    def setUp(self):
        import pygame
        self.addCleanup(pygame.quit)
        self.addCleanup(dark_mode.set_on, False)
        self.addCleanup(text_size.set_size, 'normal')
        self.addCleanup(menu_text.set_size, 'normal')
        words, (first, second) = text_words('The first line.', 'Next.')
        self.make((*host_call(13, first, 0), *host_call(13, second, 0), 0x33), words).close()

    def app(self):
        from exp_runtime.application import Application
        from exp_runtime.menu import MenuState
        app = Application(self.root / 'empty', audio=False, check_updates=False, settings_path=self.root / 'settings.json')
        self.addCleanup(app.executor.shutdown)
        app.outbox = Outbox(self.root / 'reports', None)            # (nothing here is ever sent)
        # (as `open_library` leaves it, but for the menus' art, which an authored library has none of)
        app.library = library = ContentLibrary(self.root / 'library')
        self.addCleanup(library.close)
        app.directory, app.state = library.directory, MenuState(library, shared=app.settings)
        app.selected, app.favorites = app.state.selected, app.favorite_ids()
        app.sync_motion()
        return app

    def paused(self, app):
        app.start(resume=False)
        for _ in range(3):
            app.render()
            app.tick(50)
        app.game.open_pause(sound=False)                            # (not drawn: its art is the game's own)
        return app.game

    def test_report_a_problem_from_a_storys_pause_menu(self):
        app, sent = self.app(), []

        def transport(address, body, path=None):
            sent.append(json.loads(body))
            answer = Future()
            answer.set_result(201)
            return answer
        app.outbox = Outbox(self.root / 'reports', 'http://127.0.0.1:9', transport)
        game = self.paused(app)
        game.command(('report',))
        page = app.report
        self.assertIsNotNone(page)                                  # (the story was given the page: application `on_report`)
        page.typed('It stopped.')
        app.render()
        page.command(('send',))
        if page.stage == 'ask':
            page.command(('without',))
        for _ in range(30):
            app.tick(50)                                            # (only the app's own clock takes the answer)
            app.render()
        self.assertEqual(len(sent), 1)
        self.assertIn('It stopped.', json.dumps(sent[0]))
        self.assertIn('Sent', page.text)
        self.assertEqual(app.outbox.waiting(), [])
        self.assertIs(app.game, game)

    def test_the_display_choices_made_in_a_story_are_kept(self):
        app = self.app()
        game = self.paused(app)
        game.command(('pause_toggle', 'dark_mode'))
        game.command(('pause_cycle', 'text_size', 'extra_large'))
        game.command(('pause_cycle', 'menu_text_size', 'large'))
        app.tick(50)
        self.assertEqual((dark_mode.on(), text_size.size(), menu_text.size()), (True, 'extra_large', 'large'))
        dark_mode.set_on(False)
        text_size.set_size('normal')
        menu_text.set_size('normal')
        self.app()                                                  # (the app opened again)
        self.assertEqual((dark_mode.on(), text_size.size(), menu_text.size()), (True, 'extra_large', 'large'))

    def test_a_star_is_there_when_the_app_opens_again(self):
        app = self.app()
        episode = app.library.episodes[0]['id']
        self.assertEqual(app.favorites, set())
        app.star(app.state, episode, True)
        app.state.persist()
        self.assertEqual(set(self.app().favorites), {episode})


if __name__ == '__main__':
    unittest.main()
