"""Each game's own Help, and Help in the words of the input in use (addon_help.py; ADDON_HELP_PLAN.md, owner 2026-12-17)."""
from pathlib import Path
import importlib.util
import json
import os
import re
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from exp_runtime import addon_help
from exp_runtime.addon_help import (CONTROLLER, MOUSE, TOUCH, HelpError, fill, game_pages, parse, problems, prompt,
                                    unknown_tokens)


class FakeLibrary:
    def __init__(self, resources):
        self.addons = [dict(addon=name) for name in resources]
        self.resources = resources
        self.reads = 0

    def addon_resource(self, addon, resource_id):
        self.reads += 1
        return self.resources[addon].get(resource_id)


def record(games):
    return json.dumps({'version': 1, 'games': games}).encode()


class InputTokenTests(unittest.TestCase):
    def test_named_phrases_and_three_forms(self):
        text = '{Tap} a choice, or {pause}. {Touch the screen|Click|Press A} to continue.'
        self.assertEqual(fill(text, TOUCH),
                         'Tap a choice, or tap the gear icon in the lower left corner of the screen. Touch the screen to continue.')
        self.assertEqual(fill(text, MOUSE), 'Click a choice, or press Escape or click the gear icon in the lower left corner. '
                                            'Click to continue.')
        self.assertEqual(fill(text, CONTROLLER), 'Press A a choice, or press Start. Press A to continue.')

    def test_other_braces_and_plain_text_pass_through(self):
        self.assertEqual(fill('{a|b} and {unknown}', TOUCH), '{a|b} and {unknown}')
        self.assertEqual(fill('No tokens here.', CONTROLLER), 'No tokens here.')
        self.assertEqual(fill('', TOUCH), '')
        self.assertEqual(fill('{tap}', 'something else'), 'click')       # (an unknown input reads as the mouse)

    def test_the_apps_own_prompts(self):
        self.assertEqual(prompt('Touch the screen to continue', TOUCH), 'Touch the screen to continue')
        self.assertEqual(prompt('Touch the screen to continue', MOUSE), 'Click to continue')
        self.assertEqual(prompt('Touch the screen to continue', CONTROLLER), 'Press A to continue')
        self.assertEqual(prompt('Touch choice before time runs out', CONTROLLER), 'Choose before time runs out')
        self.assertEqual(prompt('Press OK to start', TOUCH), 'Tap to start')
        self.assertEqual(prompt('Press OK to continue', MOUSE), 'Click to continue')
        self.assertEqual(prompt('Anything else', CONTROLLER), 'Anything else')
        self.assertIsNone(prompt(None, TOUCH))

    def test_the_chapter_cards_hint_names_the_input_in_use(self):
        # (it said `Touch the screen` with a mouse, beside every other screen's `Click`: the drawn walks, 2026-12-29)
        from types import SimpleNamespace
        from exp_runtime import desktop_title
        card = object.__new__(desktop_title.HdTitleRenderer)
        card.resources = SimpleNamespace(library=SimpleNamespace(hd_raw_resource=lambda number: b''))
        with patch.object(desktop_title.MenuStrings, 'parse', lambda data: {33: 'Touch the screen to continue'}):
            for kind, hint in ((TOUCH, 'Touch the screen to continue'), (MOUSE, 'Click to continue')):
                with patch.object(desktop_title.pygame, 'input_kind', lambda: kind):
                    self.assertEqual(card.footer(), hint)

    def test_every_prompt_and_phrase_has_three_forms_and_no_braces_left(self):
        for text in list(addon_help.PROMPTS.values()) + ['{%s}' % key for key in addon_help.WORDS]:
            for kind in addon_help.INPUTS:
                self.assertNotIn('{', fill(text, kind), (text, kind))

    def test_the_input_in_use(self):
        from exp_runtime import graphics
        with patch.object(graphics, 'controller_connected', return_value=False), patch.object(graphics, 'touch_screen', False):
            self.assertEqual(graphics.input_kind(), MOUSE)
        with patch.object(graphics, 'controller_connected', return_value=False), patch.object(graphics, 'touch_screen', True):
            self.assertEqual(graphics.input_kind(), TOUCH)
        with patch.object(graphics, 'controller_connected', return_value=True), patch.object(graphics, 'touch_screen', True):
            self.assertEqual(graphics.input_kind(), CONTROLLER)


class StoryTokenTests(unittest.TestCase):
    """Stage 4: a translated story's instruction lines carry `$[...]`, filled as each shows (braces are a story font's
    button pictures, so they stay)."""
    def test_the_token_by_input_and_named_words(self):
        line = '$[Tap] to reverse directions. Keep $USR and {braces}.'
        self.assertEqual(addon_help.story(line, TOUCH), 'Tap to reverse directions. Keep $USR and {braces}.')
        self.assertEqual(addon_help.story(line, MOUSE), 'Click to reverse directions. Keep $USR and {braces}.')
        self.assertEqual(addon_help.story(line, CONTROLLER), 'Press A to reverse directions. Keep $USR and {braces}.')
        self.assertEqual(addon_help.story('$[Tap|Click|Press A] to start', CONTROLLER), 'Press A to start')
        self.assertEqual(addon_help.story('$[Pick] an option', MOUSE), 'Click an option')
        self.assertEqual(addon_help.story('$[Pick] an option', CONTROLLER), 'Pick an option')
        self.assertEqual(addon_help.story('No token here.', TOUCH), 'No token here.')

    def test_the_minigame_librarys_keys_are_in_this_players_words(self):
        line = 'Dance Steps\n\nuse the number keys 1 to 6 to select the items in the sequences shown up top.'
        self.assertEqual(addon_help.library_line(line, TOUCH),
                         'Dance Steps\n\ntap the items on the ring to match the sequences up top.')
        self.assertEqual(addon_help.library_line('press ok to start', CONTROLLER), 'press A to start')
        self.assertEqual(addon_help.library_line('press ok to start', MOUSE), 'click to start')
        for line, kind, shown in (                              # (its tutorials': v1.2.3 smoke test)
                ("this is the game 'arena'.\npress ok to continue.", MOUSE, "this is the game 'arena'.\nclick to continue."),
                ('press ok now!', TOUCH, 'tap now!'), ('press ok to finish tutorial.', CONTROLLER, 'press A to finish tutorial.'),
                ('press ok to start practice.', MOUSE, 'click to start practice.'),
                ("for example, you'd select the heart by pressing '2'.", TOUCH,
                 "for example, you'd select the heart by tapping it."),
                ("to get heart, skull, skull you'd press '2', '1', '3'.  (or '2', '3', '1')", CONTROLLER,
                 "to get heart, skull, skull you'd pick the heart, then each skull.")):
            self.assertEqual(addon_help.library_line(line, kind), shown)
        self.assertEqual(addon_help.library_line('your score: 40', MOUSE), 'your score: 40')
        self.assertEqual(addon_help.library_line('', MOUSE), '')

    def test_the_input_source_and_its_fallback(self):
        with patch.object(addon_help, 'input_source', lambda: TOUCH):
            self.assertEqual(addon_help.story('$[Tap] to go on'), 'Tap to go on')
        def broken():
            raise RuntimeError('no display')
        with patch.object(addon_help, 'input_source', broken):
            self.assertEqual(addon_help.story('$[Tap] to go on'), 'Click to go on')      # (the mouse's words)

    def test_the_engine_fills_it_on_show_and_keeps_it_for_keys(self):
        from exp_runtime.engine import EngineState
        engine = EngineState()
        with patch.object(addon_help, 'input_source', lambda: CONTROLLER):
            self.assertEqual(engine.substitute('$[Tap] to continue.'), 'Press A to continue.')
            self.assertEqual(engine.shown_raw('$[Pick] the right name'), 'Pick the right name')
            self.assertEqual(engine.substitute('$[Tap] to continue.', display=False), '$[Tap] to continue.')

    def test_a_save_at_an_instruction_loads_with_any_input(self):
        """A catch game's Instructions page and a line, both with `$[Tap]`: saved with one input, loaded with another
        (none of these pages' saves could be loaded: the walks, 2026-12-29)."""
        from exp_runtime.runtime import Session
        from test_runtime import Resources, host_call, text_words
        from test_vm import program
        words, refs = text_words('Instructions', '$[Tap] to change direction.', 'Coach', '$[Tap] now, or $[wait|hold on|Press A]!')
        pages = {'message_panel': host_call(33, refs[0], refs[1], 0), 'dialogue': host_call(15, refs[2], refs[3])}
        ways = [(TOUCH, 'A'), (MOUSE, 'A'), *((CONTROLLER, label) for label in addon_help.CONFIRM_LABELS)]
        for name, call in pages.items():
            resources = Resources(program(*call, 0x21, (0x1f, 0xfe02), 0x33, words=words))
            for kind, label in ways:
                with patch.object(addon_help, 'input_source', lambda: kind), \
                        patch.object(addon_help, 'confirm_source', lambda: label):
                    session = Session(resources)
                    self.assertEqual(session.advance().name, name)
                    saved = session.snapshot()
                self.assertNotIn('$[', session.engine.message_panel.text if name == 'message_panel'
                                 else session.pending.details['text'])
                for other, mark in ways:
                    with self.subTest(name=name, saved=(kind, label), loaded=(other, mark)), \
                            patch.object(addon_help, 'input_source', lambda: other), \
                            patch.object(addon_help, 'confirm_source', lambda: mark):
                        self.assertEqual(Session.from_snapshot(resources, saved).snapshot(), saved)

    def test_the_confirm_buttons_marks_are_the_gamepads(self):
        from exp_runtime.gamepad import LABELS
        self.assertEqual({mark for marks in LABELS.values() for mark in marks.values()}, set(addon_help.CONFIRM_LABELS))

    def test_the_x360_arena_knows_its_start_bubble_in_every_input(self):
        from exp_runtime.desktop_nr_arena_x360 import START_PROMPTS
        for kind in addon_help.INPUTS:
            self.assertIn(addon_help.story('$[Tap] to start', kind).casefold(), START_PROMPTS)


class HelpRecordTests(unittest.TestCase):
    def test_tokens_the_player_cannot_read_are_reported(self):
        self.assertEqual(unknown_tokens('{tap} {glow} {a|b|c} {a|b} {Pause}'), ['{glow}', '{a|b}'])
        good = json.dumps({'version': 1, 'games': {'x': [{'title': 'T', 'body': '{Tap} it.'}]}}).encode()
        self.assertEqual(problems(good), [])
        bad = json.dumps({'version': 1, 'games': {'x': [{'title': 'T', 'body': '{glow}{glow}'}]}}).encode()
        self.assertEqual(len(problems(bad)), 1)
        self.assertIn("page 1 (T): {glow}", problems(bad)[0])
        self.assertEqual(problems(b'nope')[0][:8], 'not JSON')

    def test_parse(self):
        pages = parse(record({'nr': [{'title': 'Instructions', 'body': 'Read.'}, {'title': 'Controls', 'body': '{Tap}.'}]}))
        self.assertEqual(pages, {'nr': (('Instructions', 'Read.'), ('Controls', '{Tap}.'))})
        for bad in (b'not json', json.dumps({'version': 2, 'games': {}}).encode(), record({}), record({'nr': []}),
                    record({'nr': [{'title': '', 'body': 'x'}]}), record({'nr': [{'title': 'T'}]}), json.dumps([1]).encode()):
            with self.assertRaises(HelpError):
                parse(bad)

    def test_the_first_add_on_with_a_games_pages_wins_and_a_broken_one_is_skipped(self):
        library = FakeLibrary({'broken': {addon_help.HELP: b'{'},
                               'none': {},
                               'a': {addon_help.HELP: record({'nr': [{'title': 'A', 'body': ''}]})},
                               'b': {addon_help.HELP: record({'nr': [{'title': 'B', 'body': ''}],
                                                              'shw': [{'title': 'S', 'body': ''}]})}})
        with self.assertLogs(level='WARNING'):
            self.assertEqual(game_pages(library, 'nr'), (('A', ''),))
        self.assertEqual(game_pages(library, 'shw'), (('S', ''),))
        self.assertIsNone(game_pages(library, 'x360'))
        reads = library.reads
        game_pages(library, 'nr')                        # (kept until the add-on list changes)
        self.assertEqual(library.reads, reads)
        library.addons = [dict(addon='b')]
        self.assertEqual(game_pages(library, 'nr'), (('B', ''),))
        self.assertIsNone(game_pages(None, 'nr'))
        self.assertIsNone(game_pages(library, None))

    def test_a_game_not_from_a_phone_says_so(self):
        made = json.dumps({'version': 1, 'games': {'made': [{'title': 'A', 'body': ''}]}, 'phone_original': False}).encode()
        library = FakeLibrary({'a': {addon_help.HELP: made},
                               'b': {addon_help.HELP: record({'nr': [{'title': 'N', 'body': ''}]})}})
        self.assertFalse(addon_help.from_phone(library, 'made'))
        self.assertTrue(addon_help.from_phone(library, 'nr'))
        self.assertTrue(addon_help.from_phone(library, 'x360'))             # (no pages: this player's usual page)


class SmartphoneHelpTests(unittest.TestCase):
    # The apps' own Controls text (the string banks') is not in the project; these are its touch sentences.
    SHS = ('BASICS\n\nTouch the screen to fast forward text. \n\nTouch the screen again to continue. \n\nOccasionally... '
           'Touch the appropriate menu option to make a selection. \nTouch the desired menu option to select it.\n'
           'For portrait selection, touch your desired portrait and then touch the confirmation checkmark.\n'
           'Touch the gear icon in the lower left corner of the screen to pause the game\n'
           'Find target words by dragging your finger across the appropriate letters in the grid.\nSelect icons by touching them. ')

    def test_the_controls_pages_name_each_input(self):
        from exp_runtime.help_text_overrides import controls_text
        body = controls_text(self.SHS)
        self.assertEqual(fill(body, TOUCH), self.SHS)              # (a touch screen reads the app's own words)
        mouse, pad = fill(body, MOUSE), fill(body, CONTROLLER)
        for text in (mouse, pad):
            self.assertNotRegex(text, r'(?i)\btouch|\{')
        self.assertIn('Click to fast forward text.', mouse)
        self.assertIn('Press A to fast forward text.', pad)
        self.assertIn('Press Start to pause the game', pad)
        self.assertIn('Press Escape, or click the gear icon', mouse)
        self.assertIn('Select icons by clicking them.', mouse)

    def test_the_add_on_pages_fill_for_each_input(self):
        from exp_runtime.help_text_overrides import ADDON_GAME_HELP
        for _, body in ADDON_GAME_HELP.values():
            for kind in addon_help.INPUTS:
                self.assertIsNone(re.search(r'\{[^{}]*\}', fill(body, kind)), (body[:40], kind))


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra is not installed')
class PauseHelpTests(unittest.TestCase):
    def setUp(self):
        os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'
        from exp_runtime import desktop_pause_hd as module
        self.module = module
        self.menu = module.HdPauseMenu.__new__(module.HdPauseMenu)
        self.menu.state = module.PauseState()
        self.menu.main_menu = False
        self.library = FakeLibrary({'shsnr': {addon_help.HELP: record({'nr': [
            {'title': 'Instructions', 'body': 'Play ~game~.'}, {'title': 'Controls', 'body': '{Tap} a key.'}]})}})
        self.menu.resources = SimpleNamespace(library=self.library)
        strings = [''] * 273
        strings[133], strings[134], strings[16] = 'Introduction', 'Controls', 'About'
        self.strings = strings
        from exp_runtime import graphics
        for item in (patch.object(graphics, 'controller_connected', return_value=False),
                     patch.object(graphics, 'touch_screen', False)):
            item.start()
            self.addCleanup(item.stop)

    def test_shs_and_cod_leave_out_network_and_push(self):
        self.assertEqual(self.menu.help_order(), ('intro', 'controls', 'airing', 'demand', 'player', 'about'))
        self.menu.main_menu = True
        self.assertEqual(self.menu.help_order(), ('intro', 'controls', 'airing', 'demand', 'player', 'about', 'privacy'))

    def test_shs_and_cod_have_this_players_page_before_about(self):
        """Owner, 2026-12-29: the features this player adds, named as the menus name them."""
        from exp_runtime import desktop_pause_hd as hd, graphics
        self.assertEqual(self.menu.help_label('player', self.strings), 'In This Player')
        for base, game in (('shs', 'Surviving High School'), ('cod', 'Cause of Death')):
            self.menu.ABOUT_BASE = base
            for kind, words in (('touch', 'Tap the magnifier'), ('mouse', 'Click the magnifier, or press F,'),
                                ('controller', 'Press Back, View or Share')):
                with patch.object(graphics, 'input_kind', return_value=kind):
                    title, body = self.menu.text_lines('player')
                self.assertEqual(title, 'In This Player')
                self.assertTrue(body.startswith(f"You're playing {game} in SHSHD Runtime"), body[:60])
                self.assertIn(words, body)
                self.assertFalse(set('~{}|') & set(body))
            self.assertEqual('Edit Names' in body, base == 'shs')      # (no name of its own episodes' to edit in CoD)
            for label in (*(hd.SWITCH_LABELS[key] for key in ('choice_hints', 'dark_mode', 'skip_ahead', 'disable_choice_timer',
                                                              'skip_minigames', 'autoplay')),
                          hd.TEXT_SIZE_LABEL, hd.MENU_TEXT_SIZE_LABEL, hd.ALLOW_UNDO_LABEL, hd.UP_NEXT_LABEL, hd.HISTORY_LABEL,
                          hd.SAVE_PROGRESS_LABEL, hd.LOAD_PROGRESS_LABEL, hd.REPORT_ROW[0], 'My Stats', 'Reading Order',
                          *(label for page, label, _ in hd.DATA_PAGES if page == 'data:sync'), dict(hd.OPTION_CATEGORIES)['data']):
                self.assertIn(label, body)

    def test_an_add_on_games_own_pages_then_this_players(self):
        self.menu.help_game, self.menu.help_game_title = 'nr', 'New Rules'
        self.assertEqual(self.menu.help_order(), ('help:0', 'help:1', 'player'))
        self.assertEqual(self.menu.text_lines('help:0'), ('Instructions', 'Play New Rules.'))
        self.assertEqual(self.menu.text_lines('help:1'), ('Controls', 'Click a key.'))
        self.assertEqual(self.menu.help_label('help:1', self.strings), 'Controls')
        title, body = self.menu.text_lines('player')
        self.assertEqual(title, 'In This Player')
        self.assertTrue(body.startswith('New Rules plays here in SHSHD Runtime'))
        self.assertIsNone(self.menu.help_page('help:9'))
        self.assertEqual(self.menu.help_label('intro', self.strings), 'Introduction')

    def test_a_game_without_its_own_has_this_players_page_and_an_about(self):
        self.menu.help_game, self.menu.help_game_title = 'x360', 'Xbox 360'
        self.assertEqual(self.menu.help_order(), ('player', 'help:about'))
        title, body = self.menu.text_lines('help:about')
        self.assertEqual(title, 'About')
        self.assertTrue(body.startswith("Xbox 360's stories are translated"))
        self.assertTrue(body.endswith(f'Version: {self.module.VERSION}\nUpstream EXP Runtime: {self.module.UPSTREAM_VERSION}\n\n'
                                      + 'Open-source components and their licences are listed in THIRD_PARTY_NOTICES.txt, '
                                      'which comes with the app.'))

    def test_a_games_about_takes_this_projects_blocks_after_its_copyright(self):
        from exp_runtime.help_text_overrides import COD_THANKS, LINKS, NOTICE, SHS_THANKS
        self.library.resources['shsnr'][addon_help.HELP] = record({'nr': [
            {'title': 'About', 'body': '© EA.\n\nCredits\nSomeone'}],
            'x360': [{'title': 'About', 'body': 'A prototype.\n\n© EA.\n\n~ours~'}]})
        self.library.addons = list(self.library.addons)                 # (a new add-on list: read again)
        self.menu.help_game = 'nr'
        body = self.menu.text_lines('help:0')[1].split('\n\n')
        self.assertEqual(body[:5], ['© EA.', NOTICE, LINKS, SHS_THANKS, 'Credits\nSomeone'])
        self.assertTrue(body[5].startswith(f'Version: {self.module.VERSION}'))
        self.menu.help_game = 'x360'
        body = self.menu.text_lines('help:0')[1].split('\n\n')
        self.assertEqual(body[:5], ['A prototype.', '© EA.', NOTICE, LINKS, SHS_THANKS])
        self.menu.ABOUT_BASE = 'cod'
        self.assertIn(COD_THANKS, self.menu.text_lines('help:0')[1])
        self.assertNotIn('~', self.menu.text_lines('help:0')[1])

    def test_a_game_by_another_maker_names_them_in_the_notice(self):
        from exp_runtime.help_text_overrides import NOTICE
        self.library.resources['shsnr'][addon_help.HELP] = record({'hss': [
            {'title': 'About', 'body': '© Pixelberry Studios.\n\n~ours~'}]})
        self.library.addons = list(self.library.addons)
        self.menu.help_game = 'hss'
        body = self.menu.text_lines('help:0')[1].split('\n\n')
        self.assertEqual(body[1], 'This is an unofficial fan preservation project, not affiliated with or endorsed by '
                                  'Electronic Arts, Centerscore Inc. or Pixelberry Studios.')
        self.assertNotIn(NOTICE, body)

    def test_layout_reads_the_game_from_its_settings(self):
        with patch.object(self.module.HdPauseMenu, 'screen_layout', lambda *a, **k: (None, [])):
            self.menu.slide = None
            self.menu.layout(dict(help_game='nr', help_game_title='New Rules'))
            self.assertEqual((self.menu.help_game, self.menu.help_game_title), ('nr', 'New Rules'))
            self.menu.layout({})
            self.assertIsNone(self.menu.help_game)

    def test_a_game_page_steps_back_to_help(self):
        self.menu.help_game = 'nr'
        self.menu.state.screen = 'help:1'
        self.assertFalse(self.menu.back())
        self.assertEqual(self.menu.state.screen, 'help')


if __name__ == '__main__':
    unittest.main()


class PagesPackerTests(unittest.TestCase):
    """tools/translate/addon_help_pages.py: pages read from Markdown, packed into an add-on's next revision a record at a
    time (ROADMAP 3.72 stage 3)."""

    def setUp(self):
        import sys, tempfile
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))
        self.addCleanup(sys.path.remove, sys.path[0])
        import addon_help_pages
        self.tool = addon_help_pages
        self.dir = Path(tempfile.mkdtemp())
        self.addCleanup(__import__('shutil').rmtree, self.dir, True)
        (self.dir / 'nr.md').write_text('<!-- a note -->\nignored\n\n## Instructions\n\n<!-- original -->\nPlay it.\n\n\n'
                                        '{Tap} on.\n\n## About\n\n\u00a9 EA.\n', encoding='utf-8')

    def test_reads_pages_without_notes(self):
        self.assertEqual(self.tool.read_pages(self.dir / 'nr.md'),
                         [('Instructions', 'Play it.\n\n{Tap} on.'), ('About', '\u00a9 EA.')])

    def test_patch_adds_the_record_raises_the_revision_and_keeps_the_rest(self):
        from exp_runtime.addons import RESOURCE as ADDON_RECORD, addon_record, provides_bytes
        from exp_runtime.exp import LazyExpArchive, encode_exp
        source, target = self.dir / 'in.exp', self.dir / 'out.exp'
        source.write_bytes(encode_exp({ADDON_RECORD: provides_bytes('shsnr', 'New Rules', 6, [('old', 2)]),
                                       100: b'kept', 26000: b'spec'}))
        self.assertEqual(self.tool.patch(source, target, ['nr'], self.dir, replace={26000: b'new spec'}), ('shsnr', 6, 7))
        out = LazyExpArchive(target)
        self.assertEqual(addon_record(out)[1]['revision'], 7)
        self.assertEqual(addon_record(out)[1]['supersedes'], addon_record(LazyExpArchive(source))[1]['supersedes'])
        self.assertEqual((out.read(100), out.read(26000)), (b'kept', b'new spec'))
        self.assertEqual(addon_help.parse(out.read(addon_help.HELP))['nr'][0][0], 'Instructions')
        again = self.dir / 'again.exp'                      # (a revision never given out, rebuilt: kept)
        self.assertEqual(self.tool.patch(target, again, ['nr'], self.dir, same_revision=True), ('shsnr', 7, 7))
        self.assertEqual(addon_record(LazyExpArchive(again))[1]['revision'], 7)
