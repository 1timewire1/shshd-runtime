"""The best-score trophy's and the bonus setting's exported lists (score_lines_data.py, tools/export_score_lines.py)."""
import json
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from exp_runtime import score_lines_data as data

DIGEST = re.compile('[0-9a-f]{16}')


class ListTests(unittest.TestCase):
    def test_every_trophy_entry_is_an_episode_file_with_digests_only(self):
        self.assertGreater(len(data.TROPHY), 350)
        for name, digests in data.TROPHY.items():
            self.assertTrue(name.endswith('.exp'), name)
            self.assertIsInstance(digests, frozenset)
            self.assertTrue(digests and all(DIGEST.fullmatch(d) for d in digests), name)

    def test_a_bundles_chapters_are_scripts_with_trophy_lines(self):
        for name, scripts in data.CHAPTERS.items():
            self.assertIn(name, data.TROPHY)
            self.assertGreater(len(scripts), 0)
            self.assertTrue(all(isinstance(s, int) and 25000 <= s < 26000 for s in scripts), name)
            self.assertEqual(list(scripts), sorted(set(scripts)))

    def test_a_gate_is_a_script_a_jump_its_test_and_its_side(self):
        self.assertGreater(len(data.GATES), 300)
        sides = set()
        for name, gates in data.GATES.items():
            for script, jump, test, on_true in gates:
                self.assertIsInstance(script, int)
                self.assertIsInstance(jump, int)
                self.assertTrue(test and test.split()[-1] in ('==', '!=', '>=', '>', '<=', '<', '&&', '||'), (name, test))
                sides.add(on_true)
        self.assertEqual(sides, {True, False})          # (64: The Kim-Provised First Date's bonus is on its false side)

    def test_an_arena_games_combo_and_a_mid_story_branch_are_not_bonus_tests(self):
        # ROADMAP 5.16: the scan had taken 41 for one, so Ask put its prompt in the middle of a mini-game or a quiz
        for name, gates in data.GATES.items():
            for script, jump, test, _on_true in gates:
                self.assertNotRegex(test, r'^ldg:\d+ push:2 / push:9 ==$', (name, script, jump))
        self.assertNotIn('NR_26_24__Road_Rules.exp', {n for n, g in data.GATES.items() if any('ldg:5544' in t for *_, t, _ in g)})
        for name, script, jump in (('52_Quiz-aster.exp', 25002, 1078), ('40_The_Graduation_List.exp', 25003, 480),
                                   ('3_10_President_Brian_SHS08.exp', 25002, 213)):
            self.assertNotIn((script, jump), [gate[:2] for gate in data.GATES.get(name, ())])

    def test_graduations_near_miss_hints_arent_bonus_tests(self):
        # 7.7 Graduation says which half to brush up on by tests like its bonus's
        self.assertEqual([gate[1] for gate in data.GATES['7_7_Graduation_SHS08.exp']], [3130])
        self.assertEqual([hint[1] for hint in data.HINTS['7_7_Graduation_SHS08.exp']], [3150, 3183, 3216])

    def test_every_chapter_of_a_bundle_has_its_bonus_test(self):
        # ROADMAP 5.16: the audit had kept three tests per episode, so a bundle's later chapters never asked
        for name, chapters in data.CHAPTERS.items():
            if name in ('SHS_Season_1.exp', 'Volume_One.exp'):      # (one bonus each)
                continue
            self.assertEqual(set(chapters) - {gate[0] for gate in data.GATES[name]}, set(), name)
        for name in ('NR_26_24__Road_Rules.exp', 'NR_28_26__Quest_Rewards.exp', 'NR_38_36__The_Break_Up.exp'):
            self.assertEqual(len(data.GATES[name]), 1, name)

    def test_verdicts_skip_or_keep_from_a_character_only_where_a_gate_is(self):
        for name, lines in data.VERDICTS.items():
            self.assertIn(name, data.GATES)
            for key, start in lines.items():
                self.assertTrue(DIGEST.fullmatch(key))
                self.assertTrue(start == -1 or start > 0, (name, key, start))


PERFECT = 'You got the authored perfect score!'
STORY = 'The authored story goes on.'


def tables(bundle=False):
    """A stand-in trophy list: PERFECT is the trophy line of 'scored.exp' (and, as a bundle, of its script 25001)."""
    from exp_runtime.promo_lines import digest
    return SimpleNamespace(TROPHY={'scored.exp': frozenset((digest(PERFECT),))},
                           CHAPTERS={'scored.exp': (25001, 25003)} if bundle else {})


def session(*texts, episode='scored.exp', bundle=False):
    from exp_runtime.runtime import Session
    from test_runtime import Resources, host_call, text_words
    from test_vm import program
    words, refs = text_words(*texts)
    calls = [call for ref in refs for call in host_call(13, ref, 0)]
    resources = Resources(program(*calls, 0x33, words=words))
    resources.record['name'] = episode
    played = Session(resources)
    played.trophy_tables = tables(bundle)
    return played


def play(played):
    from test_runtime import answer_screen
    while played.advance().name != 'finished':
        answer_screen(played)
    return played


class EarningTests(unittest.TestCase):
    def test_a_trophy_line_shown_earns_the_episode(self):
        from exp_runtime.score_lines import WHOLE
        self.assertEqual(play(session(STORY, PERFECT, STORY)).trophies, {WHOLE})
        self.assertEqual(play(session(STORY, STORY)).trophies, set())
        self.assertEqual(play(session(PERFECT, episode='elsewhere.exp')).trophies, set())     # (another episode's line)

    def test_a_bundles_line_earns_the_chapter_its_script_is(self):
        self.assertEqual(play(session(PERFECT, bundle=True)).trophies, {25001})

    def test_a_bonus_the_setting_opened_earns_nothing(self):
        played = session(PERFECT)
        played.bonus_forced = True
        self.assertEqual(play(played).trophies, set())

    def test_352_lists_lines_in_trophy_and_counts_only_for_its_own_episodes(self):
        self.assertTrue(data.ALL_LINES)
        for name, lines in data.ALL_LINES.items():
            self.assertIn(name, data.TROPHY)
            for line, times in lines:
                self.assertIn(line, data.TROPHY[name])
                self.assertTrue(DIGEST.fullmatch(line) and isinstance(times, int) and times >= 1, name)

    def test_352_every_listed_line_its_times_in_one_play_earns_it(self):
        from exp_runtime.promo_lines import digest
        from exp_runtime.score_lines import WHOLE
        first, verdict = 'You placed authored first!', 'An authored sweet verdict.'

        def both(*texts, times=1):
            played = session(*texts)
            played.trophy_tables = SimpleNamespace(
                TROPHY={'scored.exp': frozenset((digest(first), digest(verdict)))}, CHAPTERS={},
                ALL_LINES={'scored.exp': ((digest(first), times), (digest(verdict), 1))})
            return play(played).trophies
        self.assertEqual(both(STORY, first, STORY, verdict), {WHOLE})
        self.assertEqual(both(verdict, first), {WHOLE})                          # (in any order)
        self.assertEqual(both(first, STORY), set())                              # (one line alone earns nothing)
        self.assertEqual(both(first, verdict, times=2), set())                   # (a line wanted twice, shown once)
        self.assertEqual(both(first, verdict, first, times=2), {WHOLE})

    def test_352_counts_ride_in_the_engines_numbers(self):
        from exp_runtime.promo_lines import digest
        from exp_runtime.score_lines import LINE_COUNTS_OWNER, note_all_line
        engine = SimpleNamespace(numbers={}, number_key=lambda owner, key: (owner, key))
        listed = SimpleNamespace(ALL_LINES={'scored.exp': ((digest('A.'), 2),)})
        self.assertFalse(note_all_line(engine, 'scored.exp', 'A.', listed))
        self.assertFalse(note_all_line(engine, 'scored.exp', 'B.', listed))     # (not listed: not counted)
        self.assertTrue(note_all_line(engine, 'scored.exp', 'A.', listed))
        self.assertEqual(engine.numbers, {(LINE_COUNTS_OWNER, 0): 2})
        self.assertFalse(note_all_line(engine, 'other.exp', 'A.', listed))

    def test_merge_keeps_episodes_and_a_bundle_once_all_its_chapters_are_in(self):
        from exp_runtime.score_lines import WHOLE, merge
        trophies, chapters = set(), {}
        self.assertTrue(merge(trophies, chapters, 'id', 'scored.exp', {WHOLE}, tables()))
        self.assertFalse(merge(trophies, chapters, 'id', 'scored.exp', {WHOLE}, tables()))     # (nothing new)
        self.assertEqual(trophies, {'id'})
        bundle = tables(bundle=True)
        self.assertTrue(merge(trophies, chapters, 'set', 'scored.exp', {25001}, bundle))
        self.assertNotIn('set', trophies)
        self.assertTrue(merge(trophies, chapters, 'set', 'scored.exp', {25003}, bundle))     # (a later play, the last one)
        self.assertIn('set', trophies)
        self.assertEqual(chapters, {'set': {25001, 25003}})


class KeepingTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_player_json_keeps_them_and_ignores_what_it_cant_read(self):
        from exp_runtime.menu import MenuState, read_trophies
        from test_shared_settings import library
        shelf = library(self.root, 'shs', music_volume=50)
        state = MenuState(shelf)
        state.trophies, state.chapter_trophies = {'b', 'a'}, {'s': {25003, 25001}}
        state.persist()
        saved = json.loads((shelf.directory / 'player.json').read_text(encoding='utf-8'))
        self.assertEqual((saved['trophies'], saved['chapter_trophies']), (['a', 'b'], {'s': [25001, 25003]}))
        again = MenuState(shelf)
        self.assertEqual((again.trophies, again.chapter_trophies), ({'a', 'b'}, {'s': {25001, 25003}}))
        self.assertEqual(read_trophies(dict(trophies='x', chapter_trophies={'s': ['1', 2], 3: [4], 't': 'u'})),
                         (set(), {'s': {2}}))

    def test_a_checkpoint_keeps_the_live_games_trophies(self):
        from exp_runtime.menu import MenuState
        from exp_runtime.score_lines import WHOLE
        from test_shared_settings import library
        shelf = library(self.root, 'shs', music_volume=50)
        state = MenuState(shelf)
        live = SimpleNamespace(trophies={WHOLE}, pending=SimpleNamespace(name='dialogue'), resources=SimpleNamespace(record={'id': 'e1', 'name': 'x.exp'}),
                               save=lambda path: path)
        state.checkpoint(live)
        self.assertEqual(json.loads((shelf.directory / 'player.json').read_text(encoding='utf-8'))['trophies'], ['e1'])

    def test_the_app_keeps_them_at_once_and_a_newer_copy_has_its_old_copys(self):
        from exp_runtime.application import Application
        from exp_runtime.score_lines import WHOLE
        state = SimpleNamespace(trophies=set(), chapter_trophies={}, persist=Mock())
        state.keep_trophies = lambda session: MenuStateLike.keep(state, session)
        app = SimpleNamespace(state=state, _attempt=lambda work: work(),
                              library=SimpleNamespace(episodes=[{'id': 'old'}, {'id': 'new', 'carries': ['older']}]))
        app.trophy_ids = lambda library=None, state=None: Application.trophy_ids(app, library, state)
        app.game = SimpleNamespace(session=SimpleNamespace(trophies=set(),
                                                           resources=SimpleNamespace(record={'id': 'old', 'name': 'o.exp'})))
        Application.keep_trophies(app)
        state.persist.assert_not_called()                               # nothing earned yet
        app.game.session.trophies.add(WHOLE)
        Application.keep_trophies(app)
        Application.keep_trophies(app)
        state.persist.assert_called_once()                              # kept once, not every frame after
        self.assertEqual(app.trophies, {'old'})
        state.trophies.add('older')                                     # earned before a newer copy replaced it
        self.assertEqual(app.trophy_ids(), {'old', 'new'})

    def test_back_up_restore_and_sync_carry_them(self):
        from exp_runtime.application import Application
        from exp_runtime.progress_bundle import PLAYER_KEYS
        from exp_runtime.sync_flow import SyncFlow
        self.assertTrue({'trophies', 'chapter_trophies'} <= set(PLAYER_KEYS))
        bundle = tables(bundle=True)
        state = SimpleNamespace(names={}, name_sets={}, warp_unlocked=False, finished=set(), persist=Mock(),
                                trophies={'z'}, chapter_trophies={'s': {25001}})
        state.settle_trophies = lambda: MenuStateLike.settle(state, bundle)
        Application.restore_player(state, {'trophies': ['a'], 'chapter_trophies': {'s': [25003]}})
        self.assertEqual((state.trophies, state.chapter_trophies), ({'a'}, {'s': {25003}}))   # a restore puts back the backup's
        SyncFlow(SimpleNamespace(state=state)).apply({'trophies': ['b'], 'chapter_trophies': {'s': [25001]}}, None, state)
        self.assertEqual(state.trophies, {'a', 'b', 's'})              # a sync adds the sender's, and completes the bundle
        self.assertEqual(state.chapter_trophies, {'s': {25001, 25003}})


def ins(*pairs):
    """Stand-in instructions: (opcode, operand) pairs, as chapter_options reads them."""
    return [SimpleNamespace(opcode=op, operand=arg) for op, arg in pairs]


def branch(value, script):
    """One branch of a chapter menu: `answer == value` (0 and 1 as push0 / push1), then service 10 with `script`."""
    test = [(0x5A, None)] if value == 0 else [(0x5B, None)] if value == 1 else [(0x1A, value)]
    return [(0x5F, None), (0x3F, None), *test, (0x0A, None), (0x2B, 9), (0x1A, script), (0x5A, None), (0x1F, 10 << 8 | 2)]


def menu(*scripts, last_falls_through=True):
    """A chapter menu's code: the choice call (service 1) at 0, then a branch per script, the last one the fall-through."""
    code = [(0x1F, 1 << 8 | 8)]
    for value, script in enumerate(scripts):
        if last_falls_through and value == len(scripts) - 1:
            code += [(0x1A, script), (0x5A, None), (0x1F, 10 << 8 | 2)]
        else:
            code += branch(value, script)
    return ins(*code, (0x22, None), (0x43, None))


class ChapterMenuTests(unittest.TestCase):
    CHAPTERS = (25004, 25008, 25011, 25013)           # (Set 10's first four: a chapter's trophy script)

    def test_a_menu_reads_each_option_to_the_chapter_it_starts(self):
        from exp_runtime.score_lines import chapter_options
        code = menu(25002, 25005, 25009, 25012)
        self.assertEqual(chapter_options(code, 0, self.CHAPTERS), {0: 25004, 1: 25008, 2: 25011, 3: 25013})

    def test_start_menus_a_chapters_replay_menu_and_a_lone_branch_are_not_chapter_menus(self):
        from exp_runtime.score_lines import chapter_options
        self.assertIsNone(chapter_options(menu(25002), 0, self.CHAPTERS))                      # Start from the beginning
        self.assertIsNone(chapter_options(menu(25009, 25005, 25002), 0, self.CHAPTERS))        # Play next / Replay / Select

    def test_a_part_without_a_trophy_line_has_no_chapter(self):
        # Volume 15's page: two Holiday Interludes (no tally of their own), then chapters 7 and 8.
        from exp_runtime.score_lines import chapter_options
        code = menu(25011, 25012, 25013, 25014, last_falls_through=False)
        self.assertEqual(chapter_options(code, 0, (25010, 25013, 25015)), {2: 25013, 3: 25015})

    def test_marks_follow_show_trophies(self):
        from exp_runtime.score_lines import chapter_marks
        options = ['Episode One', 'Episode Two', 'Episode Three', 'Go to previous menu.']
        bundle = SimpleNamespace(TROPHY={}, CHAPTERS={'set.exp': self.CHAPTERS})

        def marks(mode, earned=frozenset({25004}), this_play=()):
            played = SimpleNamespace(
                show_trophies=mode, earned_chapters=earned, trophies=set(this_play),
                resources=SimpleNamespace(record={'name': 'set.exp'}),
                vm=SimpleNamespace(program=SimpleNamespace(instructions=menu(25002, 25005, 25009, 25000))),
                pending=SimpleNamespace(name='choice', request=SimpleNamespace(pc=0),
                                        details={'options': options, 'values': [0, 1, 2, 3]}))
            return chapter_marks(played, bundle)
        self.assertEqual(marks('earned'), {0: 'earned'})
        self.assertEqual(marks('earned', this_play={25011}), {0: 'earned', 2: 'earned'})   # (one earned this play)
        self.assertEqual(marks('all'), {0: 'earned', 1: 'eligible', 2: 'eligible'})          # (not "Go to previous menu")
        self.assertIsNone(marks('off'))
        self.assertIsNone(marks('earned', earned=frozenset()))

    def test_a_list_shows_earned_ones_or_all_eligible(self):
        from exp_runtime.trophy_icon import shown
        trophies, eligible = {'a'}, {'a', 'b'}
        self.assertEqual([shown('earned', i, trophies, eligible) for i in 'abc'], ['earned', None, None])
        self.assertEqual([shown('all', i, trophies, eligible) for i in 'abc'], ['earned', 'unearned', None])
        self.assertEqual([shown('off', i, trophies, eligible) for i in 'abc'], [None, None, None])

    def test_a_trophy_is_drawn_once_per_size_and_kind(self):
        # (g54, 2026-11-29: the tile grid rebuilt one a tile a frame)
        import os
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        import pygame
        from unittest import mock
        from exp_runtime import trophy_icon
        trophy_icon._MADE.clear()
        layer = pygame.Surface((200, 100), pygame.SRCALPHA)
        with mock.patch.object(trophy_icon, 'trophy_surface', wraps=trophy_icon.trophy_surface) as made:
            for x in range(0, 200, 20):
                trophy_icon.draw_trophy(layer, x, 50, 22, True)
                trophy_icon.draw_trophy(layer, x, 50, 22, False)
            trophy_icon.draw_trophy(layer, 50, 50, 30, True)
        self.assertEqual(made.call_count, 3)
        self.assertEqual(layer.get_at((100, 50)).a > 0, True)


class ShowTrophiesTests(unittest.TestCase):
    def test_it_is_kept_with_the_players_settings_and_earned_is_the_default(self):
        from exp_runtime.menu import SHARED_PREFERENCES, MenuState
        from test_shared_settings import library
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        shelf = library(Path(temporary.name), 'shs', music_volume=50)
        state = MenuState(shelf)
        self.assertEqual(state.show_trophies, 'earned')
        state.show_trophies = 'all'
        state.persist()
        self.assertEqual(MenuState(shelf).show_trophies, 'all')
        self.assertEqual(SHARED_PREFERENCES['show_trophies'], ('off', 'earned', 'all'))

    def test_its_row_is_a_marks_choice(self):
        from exp_runtime.desktop_pause_hd import CHOICE_PARENTS, SHOW_TROPHIES_LABEL, SHOW_TROPHIES_NAMES, HdPauseMenu
        self.assertEqual(list(SHOW_TROPHIES_NAMES.values()), ['Off', 'Show Earned', 'Show All'])
        self.assertEqual(CHOICE_PARENTS['show_trophies'], 'options:marks')
        rows = HdPauseMenu.option_rows(HdPauseMenu.__new__(HdPauseMenu), 'marks', {'show_trophies': 'Show Earned'}, {})
        self.assertIn(('choice', SHOW_TROPHIES_LABEL, 'show_trophies'), rows)


PERFECT_BONUS = 'In fact, you were authored perfect! Enjoy your bonus scene!'
PRAISE = 'You played an authored perfect game!'
BONUS = 'The authored bonus scene plays.'
AFTER = 'See you next time.'


def gated(passed, *, mode='off', bracketed=False, hint=None, named=False, shifted=0):
    """STORY, then a bonus test (its value `passed`), its branch PRAISE / PERFECT_BONUS / BONUS, then AFTER. `bracketed`
    keys the lists by the lines in parentheses, as an '07/'08 translation's script strings have them (its script blanks
    them before showing the line). `hint`: a line a later test of the script's shows (HINTS), before AFTER.
    `named`: a speaker says the lines (service 15). `shifted`: the lists are another copy's, whose test was that many
    instructions earlier."""
    from exp_runtime.promo_lines import digest as plain

    def digest(text):
        return plain('(' + text + ')' if bracketed else text)
    from exp_runtime.runtime import Session
    from test_runtime import Resources, host_call, text_words
    from test_vm import program
    words, (story, praise, perfect, bonus, after, hinted, who) = text_words(STORY, PRAISE, PERFECT_BONUS, BONUS, AFTER, hint or '-', 'Coach')
    say = (lambda line: host_call(15, who, line)) if named else (lambda line: host_call(13, line, 0))
    branch_calls = say(praise) + say(perfect) + say(bonus)
    head = say(story) + [0x5B if passed else 0x5A]
    jump = len(head)
    code = head + [(0x2B, len(branch_calls) + 1)] + branch_calls
    hint_jump = len(code) + 1
    if hint:
        shown = say(hinted)
        code += [0x5B, (0x2B, len(shown) + 1)] + shown
    code += say(after) + [0x33]
    resources = Resources(program(*code, words=words))
    resources.record['name'] = 'gated.exp'
    played = Session(resources)
    played.trophy_tables = SimpleNamespace(
        TROPHY={'gated.exp': frozenset((digest(PERFECT_BONUS),))}, CHAPTERS={},
        GATES={'gated.exp': ((25001, jump - shifted, 'push0', True),)},
        HINTS={'gated.exp': ((25001, hint_jump, 'push1'),)} if hint else {},
        VERDICTS={'gated.exp': {digest(PRAISE): -1, digest(PERFECT_BONUS): PERFECT_BONUS.index('Enjoy') + bracketed}})
    played.bonus_scenes = mode
    return played


def lines(played, answers=()):
    """Every screen to the end: a line's text, or 'prompt' (answered from `answers` in turn)."""
    from test_runtime import answer_screen
    seen, answers = [], list(answers)
    while True:
        action = played.advance()
        if action.name == 'finished':
            return seen
        if action.name == 'bonus_prompt':
            seen.append('prompt')
            played.answer(answers.pop(0))
            continue
        seen.append(action.details['text'])
        answer_screen(played)


class BonusSceneTests(unittest.TestCase):
    def test_off_leaves_a_missed_bonus_and_a_passed_test_needs_no_setting(self):
        self.assertEqual(lines(gated(False)), [STORY, AFTER])
        played = gated(True, mode='ask')
        self.assertEqual(lines(played), [STORY, PRAISE, PERFECT_BONUS, BONUS, AFTER])
        self.assertEqual(played.trophies, {0})                            # (earned: the trophy line, no setting)

    def test_always_opens_it_without_a_trophy_and_cuts_its_praise(self):
        played = gated(False, mode='always')
        self.assertEqual(lines(played), [STORY, 'Enjoy your bonus scene!', BONUS, AFTER])
        self.assertEqual(played.trophies, set())
        self.assertTrue(played.bonus_forced)

    def test_a_test_that_isnt_where_the_list_says_is_never_taken_for_one(self):
        # (audit TOOL-3: the lists go by instruction number, and a rebuilt story's instructions move)
        from exp_runtime.score_lines import expression, fits
        for mode in ('always', 'ask'):
            played = gated(False, mode=mode, shifted=1)
            self.assertEqual(lines(played), [STORY, AFTER])
            self.assertFalse(played.bonus_forced)
        played = gated(True, mode='always')                               # (another test at that very jump)
        program, jump = played.vm.program, played.trophy_tables.GATES['gated.exp'][0][1]
        self.assertEqual(expression(program, jump), 'push1')
        self.assertFalse(fits(program, jump, 'push0'))
        self.assertTrue(fits(program, jump, 'push1'))
        self.assertFalse(fits(program, 10 ** 6, 'push1'))
        hinted = gated(False, mode='always', hint='Nearly!')              # one row off: none of the script's is used
        hinted.trophy_tables.HINTS = {'gated.exp': ((25001, 2, 'push1'),)}
        self.assertEqual(lines(hinted), [STORY, 'Nearly!', AFTER])

    def test_another_episode_under_a_listed_storys_file_name_has_no_trophy(self):
        # (The Super New Girl showed one that nothing in it can earn)
        from exp_runtime.score_lines import NAMESAKES, listed
        name = 'MTX_Super_New_Girl.exp'
        self.assertIn(name, data.TROPHY)
        self.assertTrue(listed({'id': '4f2c', 'name': name}, data.TROPHY))
        for other in NAMESAKES:
            self.assertFalse(listed({'id': other, 'name': name}, data.TROPHY))
            self.assertFalse(listed({'id': other, 'name': name}, data.GATES, name))

    def test_lines_listed_in_brackets_their_script_blanks_still_count(self):
        played = gated(True, bracketed=True)
        self.assertEqual(lines(played), [STORY, PRAISE, PERFECT_BONUS, BONUS, AFTER])
        self.assertEqual(played.trophies, {0})
        self.assertEqual(lines(gated(False, mode='always', bracketed=True)), [STORY, 'Enjoy your bonus scene!', BONUS, AFTER])

    def test_a_split_episodes_pause_menu_has_the_setting(self):
        # (its bonus tests are kept under its pack's name)
        from exp_runtime.desktop import Desktop
        split = {'name': 'a_split_chapter.exp', 'split': {'name': 'Volume_3.exp'}}
        for record, there in ((split, True), ({'name': 'Volume_3.exp'}, True), ({'name': 'a_split_chapter.exp'}, False)):
            game = SimpleNamespace(session=SimpleNamespace(resources=SimpleNamespace(record=record)))
            self.assertEqual(Desktop.bonus_scenes_switch(game), there, record)

    def test_a_hint_for_a_missed_bonus_is_left_out_of_one_the_setting_opened(self):
        # ('08's 7.7 Graduation: its hint ends the episode, so Show It showed no bonus after a near miss)
        hint = "You didn't quite have a perfect game!"
        self.assertEqual(lines(gated(False, hint=hint)), [STORY, hint, AFTER])
        self.assertEqual(lines(gated(False, mode='ask', hint=hint), [False]), [STORY, 'prompt', hint, AFTER])
        self.assertEqual(lines(gated(False, mode='ask', hint=hint), [True]),
                         [STORY, 'prompt', 'Enjoy your bonus scene!', BONUS, AFTER])
        self.assertEqual(lines(gated(False, mode='always', hint=hint)), [STORY, 'Enjoy your bonus scene!', BONUS, AFTER])

    def test_a_save_in_a_bonus_the_setting_opened_keeps_it_one(self):
        from exp_runtime.runtime import Session
        from test_runtime import answer_screen
        hint = "You didn't quite have a perfect game!"
        played = gated(False, mode='always', hint=hint)
        played.advance()
        self.assertNotIn('bonus_forced', played.snapshot())
        answer_screen(played)
        played.advance()
        loaded = Session.from_snapshot(played.resources, json.loads(json.dumps(played.snapshot())))
        loaded.trophy_tables, loaded.bonus_scenes = played.trophy_tables, 'always'
        self.assertTrue(loaded.bonus_forced)
        answer_screen(loaded)
        self.assertEqual(lines(loaded), [BONUS, AFTER])
        self.assertEqual(loaded.trophies, set())

    def test_a_save_on_a_named_speakers_cut_line_loads(self):
        # (audit WLK-2, 2026-12-30: "Named dialogue does not match its VM arguments", so Continue lost the place)
        from exp_runtime.runtime import SaveError, Session
        from test_runtime import answer_screen
        played = gated(False, mode='always', named=True)
        played.advance()
        for _ in range(3):
            if played.pending.details.get('raw_text') == 'Enjoy your bonus scene!':
                break
            answer_screen(played)
            played.advance()
        self.assertEqual(played.pending.details['raw_text'], 'Enjoy your bonus scene!')
        saved = json.loads(json.dumps(played.snapshot()))
        loaded = Session.from_snapshot(played.resources, saved)
        self.assertEqual(loaded.pending.details['text'], played.pending.details['text'])
        saved['pending']['details']['raw_text'] = 'Another line.'
        with self.assertRaises(SaveError):
            Session.from_snapshot(played.resources, saved)

    def test_a_corrected_line_is_still_cut(self):
        # (5.16, 2026-12-20: Trapped in the Classroom's "... That you were perfect!" shown as "that" kept all its praise)
        played = gated(False, mode='always')
        native = played.engine.substitute
        played.engine.substitute = lambda text, **kw: (native(text, **kw) if kw.get('corrected') is False
                                                       else native(text, **kw).replace('In fact', 'in fact'))
        self.assertEqual(lines(played), [STORY, 'Enjoy your bonus scene!', BONUS, AFTER])
        played = gated(False, mode='always', bracketed=True)
        native2 = played.engine.substitute
        played.engine.substitute = lambda text, **kw: native2(text, **kw).replace('Enjoy your', 'enjoy your')
        self.assertEqual(lines(played), [STORY, 'enjoy your bonus scene!', BONUS, AFTER])

    def test_ask_asks_and_the_answer_decides(self):
        self.assertEqual(lines(gated(False, mode='ask'), [True]), [STORY, 'prompt', 'Enjoy your bonus scene!', BONUS, AFTER])
        self.assertEqual(lines(gated(False, mode='ask'), [False]), [STORY, 'prompt', AFTER])

    def test_a_save_made_while_it_asks_asks_again_when_loaded(self):
        from exp_runtime.runtime import Session
        from test_runtime import answer_screen
        played = gated(False, mode='ask')
        played.advance()
        answer_screen(played)
        self.assertEqual(played.advance().name, 'bonus_prompt')
        state = played.snapshot()
        self.assertIsNone(state['pending'])
        loaded = Session.from_snapshot(played.resources, state)
        loaded.trophy_tables, loaded.bonus_scenes = played.trophy_tables, 'ask'
        self.assertEqual(lines(loaded, [True]), ['prompt', 'Enjoy your bonus scene!', BONUS, AFTER])

    def test_a_copy_of_the_machine_alone_leaves_the_sessions_call(self):
        # (g54, 2026-11-29: the survey's probe deep-copies the VM, whose gate call is the session's; it copied the whole
        # session, open files too, and the app closed at Photo Op's survey)
        from copy import deepcopy
        played = gated(False, mode='ask')
        played.advance()
        self.assertIsNotNone(played.vm.gate_decide)
        with open(__file__, 'rb') as handle:
            played.resources.handle = handle                      # (the library's open files: can't be copied)
            probe = deepcopy(played.vm)
            self.assertIsNone(probe.gate_decide)
            self.assertEqual(probe.gates, played.vm.gates)
            copy = deepcopy(played, {id(played.resources): played.resources, id(played.vm.program): played.vm.program})
            self.assertIs(copy.vm.gate_decide.__self__, copy)

    def test_a_preview_copy_never_asks(self):
        played = gated(False, mode='ask')
        played.ephemeral = True
        self.assertEqual(lines(played), [STORY, AFTER])


class MenuStateLike:
    """The two MenuState methods the stand-in states above borrow (they take the library from a stub)."""
    @staticmethod
    def keep(state, session):
        from exp_runtime.menu import MenuState
        return MenuState.keep_trophies(state, session)

    @staticmethod
    def settle(state, bundle):
        from exp_runtime import score_lines
        for record_id, chapters in state.chapter_trophies.items():
            if score_lines.complete('scored.exp', chapters, bundle):
                state.trophies.add(record_id)


if __name__ == '__main__':
    unittest.main()
