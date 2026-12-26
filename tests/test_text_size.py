"""Display's Text Size (owner, 2026-12-25; text_size.py): a story's text smaller or larger, the game's own page in a save."""
import unittest
from types import SimpleNamespace

from exp_runtime import text_size
from exp_runtime.runtime import Session
from test_label_layout import authored_dialogue
from test_runtime import Resources, answer_screen, host_call, text_words
from test_vm import program


class TextSizeTests(unittest.TestCase):
    def test_sizes_and_names(self):
        self.assertEqual(list(text_size.SIZES), ['small', 'normal', 'large', 'extra_large'])
        self.assertEqual(set(text_size.SIZES), set(text_size.NAMES))
        self.addCleanup(text_size.set_size, 'normal')
        self.assertTrue(text_size.set_size('large'))
        self.assertFalse(text_size.set_size('large'))
        self.assertEqual(text_size.scale(), 1.2)
        text_size.set_size('huge')
        self.assertEqual(text_size.size(), 'normal')
        self.assertEqual(text_size.sized_name('ArialRoundedMTBold16', 1), 'ArialRoundedMTBold16')
        name = text_size.sized_name('ArialRoundedMTBold16@15', 1.2)
        self.assertEqual(text_size.split_name(name), ('ArialRoundedMTBold16@15', 1.2))
        self.assertEqual(text_size.split_name('ArialRoundedMTBold16@15'), ('ArialRoundedMTBold16@15', 1))

    def test_rows_and_spacing(self):
        self.assertEqual([text_size.rows(3, k) for k in (.85, 1, 1.2, 1.4)], [3, 3, 3, 4])
        self.assertEqual([text_size.rows(0, k) for k in (.85, 1, 1.2, 1.4)], [0, 0, 1, 2])
        self.assertEqual([text_size.spacing(k) for k in (.85, 1, 1.4)], [1, 1, 1.4])

    def test_long_words_stay_whole(self):
        font = SimpleNamespace(glyph=lambda c: SimpleNamespace(advance=10))
        self.assertEqual(text_size.fitting(font, 'a congratulations b', 210, 1.4), 1.4)
        self.assertEqual(text_size.fitting(font, 'a congratulations b', 160, 1.4), 1.05)
        self.assertEqual(text_size.fitting(font, 'a congratulations b', 100, 1.4), 1)     # (never under the game's own)
        self.assertEqual(text_size.fitting(font, 'a congratulations b', 100, .85), .85)

    def test_the_setting(self):
        from exp_runtime.desktop_pause_hd import CHOICE_NAMES, OPTION_PAGE_KEYS
        from exp_runtime.menu import SHARED_PREFERENCES, accepted_preferences, preference_defaults
        from exp_runtime.sync_flow import DEVICE_OPTIONS
        self.assertEqual(preference_defaults()['text_size'], 'normal')
        self.assertIn('text_size', SHARED_PREFERENCES)
        self.assertEqual(accepted_preferences(dict(text_size='large')), dict(text_size='large'))
        self.assertEqual(accepted_preferences(dict(text_size='huge')), {})
        self.assertIn('text_size', DEVICE_OPTIONS)
        self.assertIn('text_size', OPTION_PAGE_KEYS['display'])
        self.assertEqual(CHOICE_NAMES['text_size'], text_size.NAMES)


class PageAgainTests(unittest.TestCase):
    """A line the display laid out its own way (extra rows, Text Size) loads from a save at any size."""
    def session(self, mode='letters'):
        text = 'A long line of speech that runs on and on across the bubble. ' * 12
        words, (ref,) = text_words(text)
        resources = Resources(program(*host_call(13, ref, 1), 0x33, words=words))
        resources.library.kind = 'ipa'
        resources.library.text_animation = mode
        layout = authored_dialogue(outline=True)
        resources.dialogue_layout = lambda: layout
        session = Session(resources)
        session.engine.character_names[1] = 'Avery'
        session.engine.character_art_variants[1] = [100] * 5
        session.advance()
        answer_screen(session)
        return session, resources

    def test_a_lengthened_page_saves_and_loads(self):
        for mode in ('letters', 'wipe', 'instant'):
            for ms in (0, 900, 60000):
                with self.subTest(mode=mode, ms=ms):
                    session, resources = self.session(mode)
                    session.dialogue_extra_rows = 2
                    if ms:
                        session.tick(ms)
                    motion = session.engine.dialogue_animation
                    revealed, complete = motion.revealed, motion.complete
                    saved = session.snapshot()
                    self.assertEqual((motion.revealed, motion.complete), (revealed, complete))   # (the save took a copy)
                    restored = Session.from_snapshot(resources, saved)
                    restored.dialogue_extra_rows = 2
                    self.assertEqual(restored.pending.details['page_end'], session.pending.details['page_end'])

    def test_a_finished_page_stays_finished(self):
        session, _ = self.session()
        session.tick(60000)
        self.assertTrue(session.engine.dialogue_animation.complete)
        session.dialogue_extra_rows = 2
        motion = session.engine.dialogue_animation
        self.assertTrue(motion.complete)
        self.assertEqual(motion.revealed, motion.text_length)
        self.assertEqual(motion.text_length, session._typed_length(session.pending.details))
        motion.validate()

    def test_a_save_from_before_the_fix_loads(self):
        session, resources = self.session()
        session.dialogue_extra_rows = 2
        session.tick(60000)
        saved = session.snapshot()
        longer = session.engine.dialogue_animation
        from dataclasses import asdict
        saved['engine']['dialogue_animation'] = asdict(longer)          # (the shown page's length beside HD's page)
        restored = Session.from_snapshot(resources, saved)
        self.assertEqual(restored.engine.dialogue_animation.text_length, restored._typed_length(restored.pending.details))


if __name__ == '__main__':
    unittest.main()
