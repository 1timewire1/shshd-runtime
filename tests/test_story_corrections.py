"""Story Corrections (story_corrections.py): the shipped data's shape, and fixes applied per episode."""
import json
import unittest
from types import SimpleNamespace

from exp_runtime import story_corrections as corrections
from exp_runtime import story_corrections_data
from exp_runtime.engine import EngineState
from exp_runtime.runtime import Session
from exp_runtime.story_corrections import apply_edits, correct, digest, table
from test_runtime import Resources, answer_screen, host_call, text_words
from test_vm import program

LINE = 'Hey, here\'s a thought. Mrs. Lee is holding an `academic challenge`... Right here.'


def data(*rows, episodes=(('shs', 'one.exp'), ('shs', 'two.exp'), ('cod', 'one.exp'))):
    return SimpleNamespace(EPISODES=episodes, LINES=json.dumps([list(row) for row in rows]))


class EditsTest(unittest.TestCase):
    def test_edits_rebuild_the_fixed_line(self):
        edits = ((24, 25, ''), (70, 71, "r"))
        self.assertEqual(apply_edits(LINE, edits),
                         "Hey, here's a thought. Ms. Lee is holding an `academic challenge`... right here.")
        self.assertEqual(apply_edits(LINE, ()), LINE)

    def test_a_line_is_fixed_only_in_its_episodes(self):
        rows = data(['shs', digest(LINE), [[24, 25, '']], [0]])
        one, two = table('shs', 'one.exp', rows), table('shs', 'two.exp', rows)
        self.assertIn("Ms. Lee", correct(one, LINE))
        self.assertEqual(correct(two, LINE), LINE)                      # (not listed for it)
        self.assertEqual(correct(table('cod', 'one.exp', rows), LINE), LINE)    # (another game's same name)
        self.assertEqual(correct(table('shs', 'unknown.exp', rows), LINE), LINE)
        self.assertEqual(correct(one, LINE + ' '), LINE + ' ')          # (the exact text only)
        self.assertEqual(correct(one, ''), '')


SLIP, FIXED = 'Wait... Right here, Mrs. Lee.', 'Wait... right here, Ms. Lee.'
EDITS = ((8, 9, 'r'), (21, 22, ''))
THOUGHT = '(I shoud go.)'


def session(*lines, episode='authored.exp', on=True):
    """Dialogue lines in order in an episode whose table fixes SLIP and THOUGHT."""
    corrections._tables[('shs', 'authored.exp')] = {digest(SLIP): EDITS, digest(THOUGHT): ((7, 7, 'l'),)}
    words, refs = text_words(*lines)
    calls = [call for ref in refs for call in host_call(13, ref, 0)]
    resources = Resources(program(*calls, 0x33, words=words))
    resources.record['name'] = episode
    played = Session(resources)
    played.story_corrections = on
    return played


def shown(played, switch_after=None):
    seen = []
    while True:
        action = played.advance()
        if action.name == 'finished':
            return seen
        seen.append(action.details['text'])
        if switch_after is not None and len(seen) == switch_after:
            played.story_corrections = not played.story_corrections
        answer_screen(played)


class ShownTest(unittest.TestCase):
    def tearDown(self):
        corrections._tables.pop(('shs', 'authored.exp'), None)

    def test_the_edits_make_the_fixed_line(self):
        self.assertEqual(apply_edits(SLIP, EDITS), FIXED)

    def test_a_listed_line_shows_fixed_and_the_switch_shows_it_as_written(self):
        self.assertEqual(shown(session('Hello.', SLIP)), ['Hello.', FIXED])
        self.assertEqual(shown(session('Hello.', SLIP, on=False)), ['Hello.', SLIP])
        self.assertEqual(shown(session(SLIP, episode='other.exp')), [SLIP])     # (another episode: no table)

    def test_the_switch_takes_effect_from_the_next_line(self):
        self.assertEqual(shown(session(SLIP, SLIP), switch_after=1), [FIXED, SLIP])
        self.assertEqual(shown(session(SLIP, SLIP, on=False), switch_after=1), [SLIP, FIXED])

    def test_a_line_fixed_to_nothing_is_passed_unseen_and_counts_as_read(self):
        # (audit OG-7: Claire Hart's store sign-offs that were a whole line; an empty box would show in its place)
        for on, seen in ((True, ['Before.', 'After.']), (False, ['Before.', 'Members save!', 'After.'])):
            played = session('Before.', 'Members save!', 'After.', on=on)
            corrections._tables[('shs', 'authored.exp')][digest('Members save!')] = ((0, 13, ''),)
            played.read_lines = set()
            self.assertEqual(shown(played), seen)
            self.assertEqual(len(played.read_lines), 3)
            self.assertEqual([line[2] for line in played.history], seen)
            self.assertEqual(played.promo_skipped, 0)

    def test_the_script_and_the_records_keep_the_native_text(self):
        played = session(SLIP)
        action = played.advance()
        self.assertEqual(action.details['raw_text'], SLIP)
        self.assertEqual(played.engine.substitute(SLIP, display=False), SLIP)

    def test_a_save_shown_either_way_matches(self):
        for on in (True, False):
            played = session(SLIP, on=on)
            self.assertLessEqual({SLIP, FIXED}, played.engine.shown_forms(SLIP))

    def test_a_thought_and_choices_are_fixed_as_their_script_text(self):
        engine = EngineState()
        engine.correction_table = {digest(THOUGHT): ((7, 7, 'l'),), digest('Yes|No way|Mabye'): ((13, 15, 'yb'),)}
        self.assertEqual(engine.present_dialogue(-1, 0, 'I shoud go.', -2)['text'], '(I should go.)')
        self.assertEqual(engine.substitute('Yes|No way|Mabye').split('|'), ['Yes', 'No way', 'Maybe'])
        engine.corrections_on = False
        self.assertEqual(engine.substitute('Yes|No way|Mabye'), 'Yes|No way|Mabye')

    def test_a_thought_keyed_by_its_script_text(self):
        """The shipped data keys the script's text; the engine shows a thought in brackets and an emphasised line in
        backticks (L5, 2026-12-16)."""
        engine = EngineState()
        engine.correction_table = {digest('I shoud go.'): ((6, 6, 'l'),)}
        self.assertEqual(engine.present_dialogue(-1, 0, 'I shoud go.', -2)['text'], '(I should go.)')
        self.assertEqual(engine.present_dialogue(-1, 0, 'I shoud go.', -3)['text'], '`I should go.`')
        self.assertEqual(engine.present_dialogue(-1, 0, 'I shoud go.', 0)['text'], 'I should go.')
        self.assertEqual(engine.substitute('(I shoud go!)'), '(I shoud go!)')         # (another line: as it is)
        engine.corrections_on = False
        self.assertEqual(engine.present_dialogue(-1, 0, 'I shoud go.', -2)['text'], '(I shoud go.)')


SCORE = 'You have %d Points.'


def screens(*calls_of, words, on=True):
    """A session over `calls_of(refs)` in an episode whose table fixes SCORE ('Points' -> 'points') and SLIP."""
    corrections._tables[('shs', 'authored.exp')] = {digest(SCORE): ((12, 13, 'p'),), digest(SLIP): EDITS}
    resources = Resources(program(*calls_of, 0x33, words=words[0]))
    resources.record['name'] = 'authored.exp'
    played = Session(resources)
    played.story_corrections = on
    return played


class OtherScreensTest(unittest.TestCase):
    """L5 (2026-12-16): the screens besides dialogue and choices that show a script's text."""

    def tearDown(self):
        corrections._tables.pop(('shs', 'authored.exp'), None)

    def test_a_formatted_line(self):
        words = text_words(SCORE)
        (pattern,) = words[1]
        for on, expected in ((True, 'You have 7 points.'), (False, 'You have 7 Points.')):
            with self.subTest(on=on):
                played = screens(*host_call(0, pattern, 7), *host_call(13, 0x7ff5, 0), words=words, on=on)
                action = played.advance()
                self.assertEqual(action.details['text'], expected)
                self.assertEqual(played.engine.dynamic_strings[0], 'You have 7 Points.')     # (as the script keeps it)

    def test_a_message_page_and_a_word_game(self):
        words = text_words(SLIP, SLIP)
        title, text = words[1]
        for on, expected in ((True, FIXED), (False, SLIP)):
            with self.subTest(on=on):
                played = screens(*host_call(33, title, text, 4000), words=words, on=on)
                played.advance()
                self.assertEqual((played.engine.message_panel.title, played.engine.message_panel.text), (expected, expected))
                self.assertEqual(played.engine.shown_raw(SLIP), expected)

    def test_lines_the_script_builds_from_listed_parts(self):
        # A quiz's question joined to its answer (service 25) and a text formatted into memory (service 22): the VM keeps
        # the script's text, the screen shows the corrected twin (L5: Best Party Ever's "The Aspen tree.", 2026-12-16).
        buffer = ' ' * 90
        words = text_words('Q: ', buffer, SLIP, 'He said: %s', buffer)
        question, _, answer, pattern, into = words[1]
        for on, expected in ((True, FIXED), (False, SLIP)):
            with self.subTest(on=on):
                played = screens(*host_call(25, question, answer), *host_call(13, question, 0),
                                 *host_call(22, into, pattern, answer), *host_call(13, into, 0), words=words, on=on)
                self.assertEqual(played.advance().details['text'], 'Q: ' + expected)
                self.assertEqual(played.engine.read_text(played.vm, question), 'Q: ' + SLIP)
                self.assertEqual(answer_screen(played).details['text'], 'He said: ' + expected)
                self.assertEqual(played.engine.read_text(played.vm, into), 'He said: ' + SLIP)
                for loaded_on in (True, False):         # (a save here loads, the switch either way)
                    snapshot = json.loads(json.dumps(played.snapshot()))
                    Session._story_corrections = loaded_on
                    try:
                        loaded = Session.from_snapshot(played.resources, snapshot)
                    finally:
                        Session._story_corrections = True
                    self.assertEqual(loaded.pending.details['text'], 'He said: ' + expected)

    def test_a_listed_line_kept_under_a_name(self):
        words = text_words('$ESSAY', SLIP, 'She reads: $ESSAY')
        key, value, line = words[1]
        for on, expected in ((True, FIXED), (False, SLIP)):
            with self.subTest(on=on):
                played = screens(*host_call(46, key, value), *host_call(13, line, 0), words=words, on=on)
                self.assertEqual(played.advance().details['text'], 'She reads: ' + expected)
                self.assertEqual(played.engine.strings['$ESSAY'], SLIP)

    def test_a_word_list_the_script_joins_from_listed_words(self):
        # BREW '07 builds a word game's lists word by word (service 25): each word's fix shows in the game, the VM
        # keeps the script's text (Trick or Treat's "Moth ball", 2026-12-17).
        buffer = ' ' * 40
        words = text_words('Treats!', 'Pick the candy!', 'Lemon|', buffer, 'Moth ball', 'Rocks!|Mud!')
        title, text, listed, _, moth, other = words[1]        # (the list's room runs on into the spare buffer)
        for on, expected in ((True, ['Lemon', 'Moth Ball']), (False, ['Lemon', 'Moth ball'])):
            with self.subTest(on=on):
                played = screens(*host_call(25, listed, moth),
                                 *host_call(71, title, text, listed, other, 20000, -1, 1, 3000), words=words, on=on)
                corrections._tables[('shs', 'authored.exp')] = {digest('Moth ball'): ((5, 6, 'B'),)}
                played.advance()
                self.assertEqual(sorted(played.engine.word_game.good), expected)
                self.assertEqual(played.engine.read_text(played.vm, listed), 'Lemon|Moth ball')

    def test_a_word_games_word_lists(self):
        good, fixed = 'Bicycles!|Dirty Clothes!', 'Bicycles!|Dirty clothes!'
        words = text_words('Make your choice!', 'What do rich people have?', good, 'Rocks!|Mud!')
        title, text, listed, other = words[1]
        corrections_table = {digest(good): ((16, 17, 'c'),)}
        for on, expected in ((True, ['Bicycles!', 'Dirty clothes!']), (False, ['Bicycles!', 'Dirty Clothes!'])):
            with self.subTest(on=on):
                played = screens(*host_call(71, title, text, listed, other, 20000, -1, 1, 3000), words=words, on=on)
                corrections._tables[('shs', 'authored.exp')] = corrections_table
                played = Session(played.resources)
                played.story_corrections = on
                played.advance()
                self.assertEqual(sorted(played.engine.word_game.good), expected)

    def test_a_save_at_a_title_card_or_message_page_loads_either_way(self):
        words = text_words(SLIP, SLIP)
        title, text = words[1]
        for calls in (host_call(8, title, text, -1, 0), host_call(33, title, text, 4000)):
            for on in (True, False):
                with self.subTest(service=calls, on=on):
                    played = screens(*calls, words=words, on=on)
                    played.advance()
                    snapshot = json.loads(json.dumps(played.snapshot()))
                    Session._story_corrections = not on
                    try:
                        loaded = Session.from_snapshot(played.resources, snapshot)
                    finally:
                        Session._story_corrections = True
                    self.assertEqual(loaded.pending.name, played.pending.name)


def switching(*, calls=None, lines=None, on=True):
    """Lines 'One.', then a switch to player 1, then 'Two.' and 'Three.': the player at each line shown."""
    corrections.SWITCHES[('shs', 'switching.exp')] = dict(calls=calls or {}, lines=lines or {})
    words, (one, two, three) = text_words('One.', 'Two.', 'Three.')
    resources = Resources(program(*host_call(74, 0), *host_call(13, one, 0), *host_call(74, 1), *host_call(13, two, 0),
                                  *host_call(13, three, 0), 0x33, words=words))
    resources.record['name'] = 'switching.exp'
    played = Session(resources)
    played.story_corrections = on
    players = []
    while True:
        action = played.advance()
        if action.name == 'finished':
            return players
        players.append(played.engine.ui_defaults.get(74))
        answer_screen(played)


class SwitchTest(unittest.TestCase):
    SECOND = 6          # (the second switch's call: after one switch and one line, at its own pc)

    def tearDown(self):
        corrections.SWITCHES.pop(('shs', 'switching.exp'), None)

    def test_the_call_position(self):
        from exp_runtime.decode.bytecode import decode_program
        words, refs = text_words('One.', 'Two.', 'Three.')
        code = program(*host_call(74, 0), *host_call(13, refs[0], 0), *host_call(74, 1), 0x33, words=words)
        calls = [i.pc for i in code.instructions if i.opcode == 0x1F and i.operand >> 8 == 74]
        self.assertEqual(calls[1], self.SECOND)

    def test_a_switch_is_skipped_or_redirected(self):
        self.assertEqual(switching(), [0, 1, 1])
        self.assertEqual(switching(calls={(25001, self.SECOND): None}), [0, 0, 0])
        self.assertEqual(switching(calls={(25001, self.SECOND): 4}), [0, 4, 4])
        self.assertEqual(switching(calls={(25002, self.SECOND): None}), [0, 1, 1])     # (another script's call)
        self.assertEqual(switching(calls={(25001, self.SECOND): None}, on=False), [0, 1, 1])

    def test_a_line_makes_its_player(self):
        self.assertEqual(switching(lines={digest('Three.'): 7}), [0, 1, 7])
        self.assertEqual(switching(lines={digest('Three.'): 7}, on=False), [0, 1, 1])

    def test_the_shipped_switches_are_well_formed(self):
        for (game, episode), entry in corrections.SWITCHES.items():
            if episode == 'switching.exp':
                continue
            self.assertIn(game, ('shs', 'cod'))
            self.assertTrue(set(entry) <= {'calls', 'lines'} and entry)
            for (script, pc), player in entry.get('calls', {}).items():
                self.assertTrue(25001 <= script <= 25099 and pc >= 0 and (player is None or player >= 0))
            for line, player in entry.get('lines', {}).items():
                self.assertRegex(line, r'^[0-9a-f]{16}$')
                self.assertGreaterEqual(player, 0)


class CutSceneTest(unittest.TestCase):
    """Restore SD Scenes' cut scenes (content.EpisodeResources: program, _cut_scene_resource, script_as_saved): an HD
    script played as the SD add-on's rebuilt one, and its sound read from the add-on, while the switch is on; a save keeps
    the script it was made with either way."""

    @staticmethod
    def script(*opcodes):
        from exp_runtime.decode.bytecode import BytecodeInstruction, KiwiProgram
        return KiwiProgram(2, 0, None, None, 0, (), 0, (), tuple(
            BytecodeInstruction(pc, 0, opcode, None) for pc, opcode in enumerate(opcodes))).to_bytes()

    def setUp(self):
        from types import SimpleNamespace
        from exp_runtime.content import EpisodeResources
        from exp_runtime.hd_twins import fingerprint
        self.shipped, self.restored = self.script(0x33), self.script(0x5A, 0x33)
        if not hasattr(self, "saved"):
            self.saved = dict(corrections.CUT_SCENES), dict(corrections.CUT_SCENE_RESOURCES)
        corrections.CUT_SCENES.clear(); corrections.CUT_SCENE_RESOURCES.clear()
        corrections.CUT_SCENES['ep.exp'] = {25002: {'hd': fingerprint(self.shipped), 'sd': 'x',
                                                    'restored': fingerprint(self.restored), 'from': 1}}
        corrections.CUT_SCENE_RESOURCES['ep.exp'] = {26100: fingerprint(b'RIFF crash')}
        addon = SimpleNamespace(entries={25999: 1, 26000: 1, 26001: 1, 26002: 1},
                                read={26000: b'picture', 26001: self.restored, 26002: b'RIFF crash'}.__getitem__)
        own = SimpleNamespace(entries={25002: 1, 26000: 1}, read={25002: self.shipped, 26000: b'own'}.__getitem__)
        self.library = SimpleNamespace(restore_sd_scenes=True, game_id='shs',
                                       addon=lambda id: ({'id': 'r4', 'revision': 4}, addon))
        resources = object.__new__(EpisodeResources)
        resources.library, resources.record, resources.archive = self.library, {'name': 'ep.exp', 'variant': 'hd'}, own
        resources.programs = own_programs = {}
        from exp_runtime.decode.bytecode import decode_program
        own_programs[25002] = decode_program(self.shipped)
        self.resources = resources

    def tearDown(self):
        corrections.CUT_SCENES.clear(); corrections.CUT_SCENES.update(self.saved[0])
        corrections.CUT_SCENE_RESOURCES.clear(); corrections.CUT_SCENE_RESOURCES.update(self.saved[1])

    def test_played_from_the_add_on_while_on(self):
        self.assertEqual(self.resources.program(25002).to_bytes(), self.restored)
        self.assertEqual(self.resources._cut_scene_resource(26100), b'RIFF crash')
        self.library.restore_sd_scenes = False
        self.assertEqual(self.resources.program(25002).to_bytes(), self.shipped)
        self.assertIsNone(self.resources._cut_scene_resource(26100))

    def test_only_where_it_applies(self):
        for revision in (None, 3):
            self.library.addon = (lambda id: None) if revision is None else (lambda id: ({'id': 'r3', 'revision': 3}, None))
            self.assertEqual(self.resources.program(25002).to_bytes(), self.shipped)
        self.setUp()
        self.resources.record = {'name': 'ep.exp', 'variant': 'standard'}
        self.assertEqual(self.resources.program(25002).to_bytes(), self.shipped)
        self.setUp()
        self.resources.archive.read = lambda resource_id: self.script(0x5B, 0x33)     # (another build: left alone)
        self.assertEqual(self.resources.program(25002).to_bytes(), self.shipped)

    def test_a_save_keeps_its_script(self):
        from exp_runtime.content import digest
        for on in (True, False):
            self.library.restore_sd_scenes = on
            self.assertEqual(self.resources.script_as_saved(25002, digest(self.restored)).to_bytes(), self.restored)
            self.assertEqual(self.resources.script_as_saved(25002, digest(self.shipped)).to_bytes(), self.shipped)
            self.assertIsNone(self.resources.script_as_saved(25002, digest(b'other')))

    def test_the_shipped_table(self):
        self.assertEqual(sorted(self.saved[0]), ['MTX_The_Storm_Part_1.exp', 'The_New_Girl.exp'])
        for scripts in self.saved[0].values():
            for entry in scripts.values():
                for key in ('hd', 'sd', 'restored'):
                    self.assertRegex(entry[key], r'^[0-9a-f]{20}$')
                self.assertTrue(('from' in entry) != ('insert' in entry))


class SdSceneTest(unittest.TestCase):
    """Restore SD Scenes (content.EpisodeResources._sd_scene): another resource, a standard picture's HD version, the
    standard picture itself, else the HD picture as shipped; only in SHS HD episodes, only the expected HD picture."""

    def resources(self, *, twins=None, originals=None, on=True, game='shs', variant='hd', name='MTX_The_Storm_Part_2.exp',
                  revision=4):
        from types import SimpleNamespace
        from exp_runtime.content import EpisodeResources
        from exp_runtime.hd_twins import fingerprint
        store = lambda found: SimpleNamespace(twin_by_key=lambda key: (found or {}).get(key))
        sd_store = SimpleNamespace(pictures=store(originals), scaled=lambda data: b'2x:' + data)
        resources = object.__new__(EpisodeResources)
        resources.record = {'name': name, 'variant': variant}
        resources.library = SimpleNamespace(restore_sd_scenes=on, game_id=game, twin_store=lambda: store(twins),
                                            sd_portraits_store=lambda: sd_store,
                                            addon=lambda id: None if revision is None else ({'revision': revision}, None))
        shipped = {26093: b'sunny drive', 26090: b'sunny cliff', 1061: b'night'}
        resources.raw_asset = shipped.__getitem__
        resources._read_asset = lambda resource_id: b'read:' + shipped[resource_id]
        self.fingerprint = fingerprint
        return resources

    def setUp(self):
        self.saved = dict(corrections.SD_SCENES)
        from exp_runtime.hd_twins import fingerprint
        corrections.SD_SCENES['MTX_The_Storm_Part_2.exp'] = {
            26093: (fingerprint(b'sunny drive'), ('sd', 'rain')), 26090: (fingerprint(b'sunny cliff'), ('id', 1061))}

    def tearDown(self):
        corrections.SD_SCENES.clear(); corrections.SD_SCENES.update(self.saved)

    def test_the_order(self):
        self.assertEqual(self.resources(twins={'rain': b'hd rain'}, originals={'rain': b'rain'})._sd_scene(26093), b'hd rain')
        self.assertEqual(self.resources(originals={'rain': b'rain'})._sd_scene(26093), b'2x:rain')
        self.assertIsNone(self.resources()._sd_scene(26093))                        # (no copy: HD as shipped)
        self.assertEqual(self.resources()._sd_scene(26090), b'read:night')

    def test_only_where_it_applies(self):
        self.assertIsNone(self.resources(on=False, originals={'rain': b'rain'})._sd_scene(26093))
        self.assertIsNone(self.resources(variant='standard', originals={'rain': b'rain'})._sd_scene(26093))
        self.assertIsNone(self.resources(game='cod', originals={'rain': b'rain'})._sd_scene(26093))
        self.assertIsNone(self.resources(name='other.exp', originals={'rain': b'rain'})._sd_scene(26093))
        self.assertIsNone(self.resources()._sd_scene(1061))
        other = self.resources(originals={'rain': b'rain'})
        other.raw_asset = lambda resource_id: b'another build'
        self.assertIsNone(other._sd_scene(26093))

    def test_only_with_the_sd_add_on_that_carries_every_scene(self):
        # (owner, 2026-12-16: offered with revision 4 on, so no scene is half restored; the fortress's HD version would
        # be there without it, the rain would not)
        for revision in (None, 3):
            self.assertIsNone(self.resources(revision=revision, twins={'rain': b'hd rain'})._sd_scene(26093))
            self.assertIsNone(self.resources(revision=revision)._sd_scene(26090))
        self.assertEqual(self.resources(revision=5)._sd_scene(26090), b'read:night')

    def test_the_shipped_table(self):
        self.assertEqual(len(self.saved_pictures()), 6)          # (the rain, two beaches, Spring Break, fortress, dining room)
        for episode, table in self.saved.items():
            self.assertTrue(episode.endswith('.exp'))
            for resource_id, (expected, (kind, target)) in table.items():
                self.assertRegex(expected, r'^[0-9a-f]{20}$')
                self.assertIn(kind, ('id', 'sd'))
                if kind == 'sd':
                    self.assertRegex(target, r'^[0-9a-f]{20}$')
                else:
                    self.assertNotEqual(target, resource_id)
        self.assertNotIn('1_2_Magic_School.exp', self.saved)              # (Brian and Pietro: Story Corrections now)

    def test_brian_and_pietro_with_story_corrections(self):
        from exp_runtime.content import EpisodeResources
        swaps = corrections.PORTRAIT_SWAPS['1_2_Magic_School.exp']
        self.assertEqual(len(swaps), 10)
        for resource_id, (expected, target) in swaps.items():
            self.assertRegex(expected, r'^[0-9a-f]{20}$')
            self.assertEqual(swaps[target][1], resource_id)                # (each the other's)
        brian = swaps[26113][0]

        def resources(on=True, variant='hd', shipped=None):
            resources = object.__new__(EpisodeResources)
            resources.record = {'name': '1_2_Magic_School.exp', 'variant': variant}
            resources.library = SimpleNamespace(story_corrections=on, game_id='shs')
            resources.raw_asset = lambda resource_id: shipped
            resources._read_asset = lambda resource_id: f'read {resource_id}'
            return resources
        from unittest import mock
        with mock.patch('exp_runtime.hd_twins.fingerprint', lambda data: data):
            self.assertEqual(resources(shipped=brian)._swapped(26113), 'read 26118')
            self.assertIsNone(resources(shipped=brian, on=False)._swapped(26113))
            self.assertIsNone(resources(shipped=brian, variant='standard')._swapped(26113))
            self.assertIsNone(resources(shipped='another build')._swapped(26113))

    def saved_pictures(self):
        return {target for table in self.saved.values() for _, (kind, target) in table.values() if kind == 'sd'}


def png(pixels, size=(3, 2)):
    """A small PNG of `pixels` (RGBA tuples, row by row)."""
    import io
    from PIL import Image
    image = Image.new('RGBA', size)
    image.putdata(pixels)
    out = io.BytesIO()
    image.save(out, 'PNG')
    return out.getvalue()


class FlippedPortraitTest(unittest.TestCase):
    """Story Corrections' flipped portraits (content.EpisodeResources._facing): a listed picture drawn mirrored, by its own
    fingerprint or by the standard picture drawn at twice its size in its place; only SHS, only while the switch is on."""
    RED, BLUE, GREEN = (255, 0, 0, 255), (0, 0, 255, 255), (0, 255, 0, 255)

    def setUp(self):
        from exp_runtime.hd_twins import fingerprint
        self.listed = png([self.RED, self.GREEN, self.BLUE] * 2)
        self.other = png([self.BLUE, self.BLUE, self.RED] * 2)
        self.saved = corrections.FLIPPED_PORTRAITS
        corrections.FLIPPED_PORTRAITS = frozenset({fingerprint(self.listed)})

    def tearDown(self):
        corrections.FLIPPED_PORTRAITS = self.saved

    def resources(self, served, source=None, on=True, game='shs'):
        from exp_runtime.content import EpisodeResources
        resources = object.__new__(EpisodeResources)
        resources.record = {'name': 'one.exp', 'variant': 'hd'}
        resources.library = SimpleNamespace(story_corrections=on, game_id=game, restore_sd_scenes=False)

        def read(resource_id):
            resources._shown_from = source
            return served
        resources._read_asset = read
        return resources

    def pixels(self, data):
        import io
        from PIL import Image
        return list(Image.open(io.BytesIO(data)).convert('RGBA').getdata())[:3]

    def test_a_listed_picture_is_mirrored(self):
        self.assertEqual(self.pixels(self.resources(self.listed).read_asset(26000)), [self.BLUE, self.GREEN, self.RED])
        self.assertEqual(self.resources(self.other).read_asset(26000), self.other)

    def test_only_with_the_switch_and_in_shs(self):
        self.assertEqual(self.resources(self.listed, on=False).read_asset(26000), self.listed)
        self.assertEqual(self.resources(self.listed, game='cod').read_asset(26000), self.listed)

    def test_by_the_standard_picture_drawn_in_its_place(self):
        # SD Portraits draws a listed standard picture at twice its size: mirrored; an unlisted one in a listed HD
        # picture's place (Ben's standard pictures already face the centre): as it is
        doubled = png([self.RED, self.RED, self.GREEN] * 2)
        self.assertEqual(self.pixels(self.resources(doubled, source=self.listed).read_asset(26000)),
                         [self.GREEN, self.RED, self.RED])
        self.assertEqual(self.resources(doubled, source=self.other).read_asset(26000), doubled)
        resources = self.resources(self.other, source=self.listed)
        resources.read_asset(26000)
        self.assertIsNone(resources._shown_from)          # (not carried to the next picture)

    def test_backgrounds_are_left_alone(self):
        from exp_runtime.hd_twins import fingerprint
        wide = png([self.RED] * 300 + [self.BLUE] * 300, size=(300, 2))
        corrections.FLIPPED_PORTRAITS = frozenset({fingerprint(wide)})
        self.assertEqual(self.resources(wide).read_asset(1000), wide)

    def test_the_shipped_table(self):
        from exp_runtime.shs.hd_twin_map import TWINS
        self.assertEqual(len(self.saved), 55)
        for key in self.saved:
            self.assertRegex(key, r'^[0-9a-f]{20}$')
            if key in TWINS:            # (a standard picture is listed only with the HD version a twin store draws for it)
                self.assertIn(TWINS[key][0], self.saved)


class ShippedDataTest(unittest.TestCase):
    def test_every_fix_is_well_formed(self):
        episodes = story_corrections_data.EPISODES
        self.assertTrue(all(game in ('shs', 'cod') and name.endswith('.exp') for game, name in episodes))
        self.assertEqual(len(set(episodes)), len(episodes))
        rows = json.loads(story_corrections_data.LINES)
        self.assertGreater(len(rows), 19000)
        seen = set()
        for game, line, edits, indexes in rows:
            self.assertIn(game, ('shs', 'cod'))
            self.assertRegex(line, r'^[0-9a-f]{16}$')
            self.assertNotIn((game, line), seen)
            seen.add((game, line))
            self.assertTrue(edits and indexes)
            at = 0
            for start, end, replacement in edits:
                self.assertTrue(at <= start <= end, (line, edits))
                self.assertIsInstance(replacement, str)
                self.assertTrue(start < end or replacement, (line, edits))
                at = end
            self.assertTrue(all(0 <= index < len(episodes) and episodes[index][0] == game for index in indexes))

    def test_the_tables_hold_no_story_text(self):
        """Only digests and the corrected pieces (no piece longer than a short phrase)."""
        rows = json.loads(story_corrections_data.LINES)
        self.assertLess(max(len(replacement) for *_, edits, _ in rows for _, _, replacement in edits), 60)

    def test_an_episodes_table_is_kept(self):
        corrections._tables.pop(('shs', 'none.exp'), None)
        self.assertEqual(table('shs', 'none.exp'), {})
        self.assertIs(table('shs', 'none.exp'), table('shs', 'none.exp'))


if __name__ == '__main__':
    unittest.main()
