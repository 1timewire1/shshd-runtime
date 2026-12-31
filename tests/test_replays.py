"""Mini-game replays (replays.py): a story's quiz, match or round kept as it opens and played again on its own."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from exp_runtime import mini_games, replays, rounds
from exp_runtime.replays import Replay, ReplayKeeper, ReplaySession, ReplayStore
from exp_runtime.runtime import SaveError, Session
from exp_runtime.x360_games import X360_LEASH, X360_SLOT
from test_runtime import Resources, host_call, text_words
from test_vm import program

QUIZ = 71
FIRST = 25001


def quizzes():
    """A story asking two quizzes, then a line."""
    words, (title, text, good, bad, other, line) = text_words('Make your choice!', 'Pick sounds!', 'Bark!|Meow!|Moo!',
                                                              'Red|Blue|Green', 'Pick colours!', 'On you go.')
    return program(*host_call(QUIZ, title, text, good, bad, 5000, -1, 0, 0),
                   0x21, *host_call(QUIZ, title, other, bad, good, 5000, -1, 0, 0),
                   0x21, *host_call(13, line, 0), 0x33, words=words, gap=2)


def finish(session, score=3):
    """The game on screen ends."""
    game = getattr(session.engine, session.pending.name)
    if session.pending.name == 'word_game':
        game.score = score
    session._complete_minigame()


def pick(session, option):
    """Answer the score's page."""
    for _ in range(50):
        if session.again or session.episode_ended:
            return
        session.answer(option) if session.choice_ready else session.tick(50)
    raise AssertionError('The page never took the answer')


def setUpModule():
    mini_games.offer(None)          # (as the app has them: mini_games.py)


def tearDownModule():
    mini_games.offer(None)


class StoryCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.resources = self.episode(quizzes())
        self.keeper = ReplayKeeper()

    def episode(self, code, record='one'):
        resources = Resources(code)
        resources.record = dict(id=record, titles=['A story'])
        resources.library = SimpleNamespace(directory=self.directory, episodes=[resources.record],
                                            open_episode=lambda _: resources)
        resources.check_addons = lambda: None
        return resources

    def story(self, resources=None):
        session = Session(resources or self.resources)
        session.advance()
        return session

    def store(self):
        return ReplayStore(self.directory)

    def replay(self, key=None):
        return replays.open_session(self.resources.library, key or next(iter(self.store().games)))


class ReplayTests(StoryCase):
    def test_a_replay_has_the_storys_song_or_the_mini_games(self):
        from exp_runtime.games import GAMES
        song = GAMES['shs'].MINIGAME_MUSIC
        for number, (kept, heard) in enumerate((((-1, False), (song, True)), ((8224, False), (song, True)),
                                                ((8207, True), (8207, True)))):
            session = self.story(self.episode(quizzes(), record=f'song{number}'))
            session.engine.music_id, session.engine.music_flag = kept
            self.assertTrue(self.keeper.look(session))
            games = self.store().games
            key = next(key for key in games if games[key]['record'] == f'song{number}')
            resources = self.episode(quizzes(), record=f'song{number}')
            engine = replays.open_session(resources.library, key).engine
            self.assertEqual((engine.music_id, engine.music_flag), heard)

    def test_a_storys_games_are_kept_once_each(self):
        session = self.story()
        self.assertTrue(self.keeper.look(session))
        self.assertFalse(self.keeper.look(session))
        finish(session)
        self.assertTrue(self.keeper.look(session))
        self.assertEqual([entry['name'] for entry in self.store().games.values()], ['Pick sounds!', 'Pick colours!'])
        self.assertFalse(ReplayKeeper().look(self.story()))                 # (met again: it has it)
        self.assertEqual(len(self.store().games), 2)

    def test_nothing_is_kept_while_mini_games_is_off(self):
        mini_games.offer(False)
        self.addCleanup(mini_games.offer, None)
        self.assertFalse(self.keeper.look(self.story()))
        self.assertFalse((self.directory / 'replays').exists())

    def test_nothing_is_kept_of_a_preview_or_a_replay(self):
        session = self.story()
        session.ephemeral = True
        self.assertFalse(self.keeper.look(session))
        self.keeper.look(self.story())
        self.assertFalse(ReplayKeeper().look(self.replay()))
        self.assertEqual(len(self.store().games), 1)

    def test_a_game_that_cant_be_kept_leaves_the_story_alone(self):
        session = self.story()
        session.snapshot = Mock(side_effect=SaveError('no'))
        with self.assertLogs(level='WARNING'):
            self.assertFalse(self.keeper.look(session))
        self.assertEqual(self.store().games, {})

    def test_a_replay_deals_the_game_afresh_and_ends_on_its_score(self):
        self.keeper.look(self.story())
        session = self.replay()
        game = session.engine.word_game
        self.assertEqual((session.pending.name, game.score, game.round, game.remaining_ms), ('word_game', 0, 1, 5000))
        finish(session, 3)
        details = session.pending.details
        self.assertEqual((details['options'], details['text']), (['Play Again', 'Done'], '3 points\n\nA new best!'))
        pick(session, 1)
        self.assertTrue(session.episode_ended)
        self.assertEqual([entry['best']['text'] for entry in self.store().games.values()], ['3 points'])

    def test_play_again_and_a_lower_score(self):
        self.keeper.look(self.story())
        session = self.replay()
        finish(session, 3)
        pick(session, 0)
        self.assertTrue(session.again)
        session = session.reopened()
        self.assertEqual((session.pending.name, session.engine.word_game.score), ('word_game', 0))
        finish(session, 1)
        self.assertEqual(session.pending.details['text'], '1 point\n\nBest: 3 points')

    def test_a_replay_starts_differently_each_time(self):
        self.keeper.look(self.story())
        self.assertGreater(len({tuple(self.replay().engine.word_game.options) for _ in range(12)}), 1)

    def test_a_replay_writes_nothing_of_the_storys(self):
        self.keeper.look(self.story())
        session = self.replay()
        self.assertTrue(session.ephemeral)
        self.assertIsNotNone(session.arcade)                    # (what the app looks at: application.plays_arcade)
        self.assertFalse(session.engine.dt_view.enabled)
        finish(session)
        self.assertEqual(sorted(path.name for path in self.directory.iterdir()), [replays.FOLDER])

    def test_the_slot_machine_and_the_leash_play_again(self):
        for service, text in ((X360_SLOT, '0 of 5'), (X360_LEASH, 'Lost')):
            with self.subTest(service=service):
                self.resources = self.episode(program(*host_call(service), 0x21, 0x33), record=str(service))
                self.assertTrue(ReplayKeeper().look(self.story()))
                key = next(key for key, entry in self.store().games.items() if entry['record'] == str(service))
                session = self.replay(key)
                self.assertFalse(getattr(session.engine, session.pending.name).started)
                if service == X360_LEASH:
                    session.engine.x360_leash.level = 0
                finish(session)
                self.assertTrue(session.pending.details['text'].startswith(text))

    def test_an_episodes_games_go_with_it_or_to_the_build_that_replaces_it(self):
        self.keeper.look(self.story())
        self.store().move('one', 'two')
        self.assertTrue(self.store().has('two', next(iter(self.store().games.values()))['place']))
        self.store().forget('two')
        self.assertEqual([path.name for path in (self.directory / replays.FOLDER).iterdir()], [replays.FILE])

    def test_games_of_an_episode_the_library_lacks_wait_for_it(self):
        self.keeper.look(self.story())
        library = self.resources.library
        self.assertEqual([row['record'] for row in replays.listing(library)], ['one'])
        library.episodes = []
        self.assertEqual(replays.listing(library), [])
        self.assertEqual(len(self.store().games), 1)

    def test_a_game_that_cant_be_played_says_so(self):
        self.keeper.look(self.story())
        key = next(iter(self.store().games))
        (self.directory / replays.FOLDER / (key + replays.SUFFIX)).write_bytes(b'damaged')
        with self.assertRaises(SaveError):
            self.replay(key)
        with self.assertRaises(SaveError):
            self.replay('gone')

    def test_a_damaged_list_starts_afresh_and_bests_reset(self):
        self.keeper.look(self.story())
        store = self.store()
        key = next(iter(store.games))
        self.assertTrue(store.keep_best(key, 4, '4 points'))
        self.assertFalse(store.keep_best(key, 4, '4 points'))
        store.reset_bests()
        self.assertIsNone(self.store().games[key]['best'])
        path = self.directory / replays.FOLDER / replays.FILE
        games = json.loads(path.read_text('utf-8'))
        games['games']['bad'] = dict(kind='chess', record='one', place='', name='')
        path.write_text(json.dumps(games), 'utf-8')
        self.assertEqual(list(self.store().games), [key])
        path.write_text('{', 'utf-8')
        with self.assertLogs(level='WARNING'):
            self.assertEqual(self.store().games, {})

    def test_a_list_that_cant_be_read_now_keeps_its_games(self):
        """Audit MINI-8: the next game kept was written as a list of one."""
        self.keeper.look(self.story())
        path = self.directory / replays.FOLDER / replays.FILE
        kept, read = path.read_bytes(), Path.read_text

        def busy(self, *args, **options):
            if self == path:
                raise PermissionError(13, 'in use')
            return read(self, *args, **options)
        with patch.object(Path, 'read_text', busy), self.assertLogs(level='WARNING'):
            self.assertFalse(ReplayKeeper().look(self.story(self.episode(quizzes(), record='two'))))
            self.store().keep('two', 'a', {}, kind='word_game')
            self.store().forget('one')
        self.assertEqual(path.read_bytes(), kept)
        self.assertEqual(sorted(p.name for p in path.parent.iterdir()), sorted([replays.FILE, next(iter(self.store().games)) + replays.SUFFIX]))


class ArenaTests(unittest.TestCase):
    """New Rules' arena: which game it is shows once its ring is dealt."""

    def look(self, kind, said='`Dance!` Then dance again.'):
        keeper, kept = ReplayKeeper(), []
        keeper._keep = lambda session, *entry: kept.append((entry[0], entry[3])) or True
        arena = SimpleNamespace(slots=[-1, -1], item_kind=kind, labels=[None])
        session = SimpleNamespace(arcade=None, ephemeral=False, transitioning=False, scene=1, nest_stack=[],
                                  snapshot=lambda: {}, resources=SimpleNamespace(record={}), vm=SimpleNamespace(pending=None, pc=9), engine=SimpleNamespace(nr_arena=arena))
        session.pending = SimpleNamespace(name='arena_entrance')
        self.assertFalse(keeper.look(session))
        for text in ('welcome to the `rhythm` game.', said):
            session.pending = SimpleNamespace(name='arena_info', details=dict(text=text))
            self.assertFalse(keeper.look(session))
        session.pending = SimpleNamespace(name='arena_frame')
        self.assertFalse(keeper.look(session))                  # (nothing on its ring yet)
        arena.slots = [2, 3]
        session.pending = SimpleNamespace(name='arena_frame')
        keeper.look(session)
        return kept

    def test_each_is_kept_as_the_game_it_is(self):
        from exp_runtime.nr_arena import PICTURE, PORTRAIT, TEXT
        self.assertEqual(self.look(TEXT), [(replays.RHYME, 'Dance!')])
        self.assertEqual(self.look(PICTURE) + self.look(PORTRAIT), [(replays.RHYTHM, 'Dance!')] * 2)
        self.assertEqual(self.look(PICTURE, 'match the sequences'), [(replays.SEQUENCES, 'match the sequences')])


class TableTests(StoryCase):
    """An episode of rounds.py's table: its rounds are open from the start, the app playing the story up to each."""

    def setUp(self):
        super().setUp()
        self.resources.record['sha256'] = 'ab' * 32
        self.library = self.resources.library
        session = self.story()
        places = [replays.place_of('word_game', session)]
        finish(session)
        places.append(replays.place_of('word_game', session))
        self.table([['word_game', places[0], [1, session.engine.word_game and 9], 1, '', 1],
                    ['word_game', places[1], None, 1, '0', 2]])

    def table(self, entries):
        line = json.dumps([[], entries])
        patched = patch.multiple(rounds, _lines={rounds.episode_key(self.resources.record): line}, _stories={})
        patched.start()
        self.addCleanup(patched.stop)
        self.entries = entries

    def rows(self):
        return replays.listing(self.library)

    def test_every_round_is_open_from_the_start(self):
        rows = self.rows()
        self.assertEqual([(row['kind'], row['best'], row['screens']) for row in rows], [('word_game', None, 1), ('word_game', None, 2)])
        for row, good in zip(rows, ('Bark!', 'Red')):
            self.assertTrue(replays.waits(self.library, row['key']))
            session = replays.open_session(self.library, row['key'], replays.reach(self.library, row['key']))
            self.assertIn(good, session.engine.word_game.good)
            self.assertTrue(session.ephemeral)
        self.assertFalse((self.directory / replays.FOLDER).exists())    # (nothing kept until there's a best)
        finish(session, 4)
        self.assertEqual([row['best'] for row in self.rows()], [None, dict(value=4, text='4 points')])
        self.assertEqual(sorted(path.name for path in (self.directory / replays.FOLDER).iterdir()), [replays.FILE])
        pick(session, 0)
        again = session.reopened()
        finish(again, 2)
        self.assertEqual(again.pending.details['text'], '2 points\n\nBest: 4 points')

    def test_a_story_keeps_only_what_the_table_lacks(self):
        self.assertFalse(ReplayKeeper().look(self.story()))
        self.table(self.entries[1:])
        self.assertTrue(ReplayKeeper().look(self.story()))
        self.assertEqual([row['name'] for row in self.rows()], ['', 'Pick sounds!'])
        self.table([[*self.entries[0], [replays.place_of('word_game', self.story())]]])
        self.assertEqual(len(self.rows()), 1)                           # (the same round, opened from another place)

    def test_a_long_ways_save_is_kept(self):
        with patch.object(replays, 'SLOW', -1):
            replays.reach(self.library, self.rows()[0]['key'])
        key = self.rows()[0]['key']
        self.assertFalse(replays.waits(self.library, key))
        session = replays.open_session(self.library, key)
        finish(session, 2)
        entry, = self.store().games.values()
        self.assertEqual((entry['way'], entry['best']['value']), (True, 2))

    def test_a_first_try_without_a_point_is_no_new_best(self):
        key = self.rows()[0]['key']
        session = replays.open_session(self.library, key, replays.reach(self.library, key))
        finish(session, 0)
        self.assertEqual(session.pending.details['text'], '0 points')
        self.assertEqual(self.rows()[0]['best']['value'], 0)

    def test_a_random_ones_page_says_whose_it_is(self):
        key = self.rows()[0]['key']
        session = replays.open_session(self.library, key, replays.reach(self.library, key), 'Caf\u00e9 \u2019n\u2019 Stars \u2603')
        for session in (session, None):
            session = session or again
            finish(session, 2)
            self.assertTrue(session.pending.details['text'].startswith("Caf\u00e9 'n' Stars ?\n\n2 points"))
            again = session.reopened()

    def test_an_answer_out_of_place_is_a_lost_way(self):
        self.table([['word_game', self.entries[1][1], None, 1, rounds.TIMED_OUT, 2]])
        with self.assertRaises(rounds.LostWay):
            replays.reach(self.library, self.rows()[0]['key'])

    def test_giving_up_and_a_way_that_leads_elsewhere(self):
        words, (title, good, bad, line) = text_words('Pick!', 'Bark!|Meow!', 'Red|Blue', 'A line.')
        story = self.episode(program(*host_call(13, line, 0), 0x21, *host_call(QUIZ, title, title, good, bad, 5000, -1, 0, 0), 0x33,
                                     words=words, gap=2))
        self.resources.record = story.record = dict(story.record, sha256='ab' * 32)
        self.library.episodes, self.library.open_episode = [story.record], lambda _: story
        key, asked = self.rows()[0]['key'], []
        with patch.object(rounds, 'STOP_EVERY', 1), self.assertRaisesRegex(rounds.LostWay, 'Given up'):
            replays.reach(self.library, key, lambda *at: asked.append(at) or True)
        self.assertEqual(asked, [(1, 1)])
        self.table([['word_game', 'elsewhere', None, 1, '', 1]])
        with self.assertRaises(rounds.LostWay):
            replays.reach(self.library, self.rows()[0]['key'])

    def test_its_bests_travel_without_a_save(self):
        from io import BytesIO
        from zipfile import ZipFile
        from exp_runtime import minigame_progress
        key = self.rows()[0]['key']
        finish(replays.open_session(self.library, key), 5)
        data, files = minigame_progress.collect(self.directory)
        self.assertEqual((files, len(data['replays'])), ([], 1))
        with tempfile.TemporaryDirectory() as other, ZipFile(BytesIO(), 'w') as bundle:
            bundle.writestr(minigame_progress.DATA, json.dumps(data))
            minigame_progress.take(other, bundle, merge=True)
            self.assertEqual([entry['best']['value'] for entry in ReplayStore(other).games.values()], [5])
            self.assertEqual(ReplayStore(other).marks(), self.store().marks())

    def test_names_are_read_from_the_story(self):
        words = self.resources.program(FIRST).main_words
        at = next(at for at in range(len(words)) if rounds.text_at(self.resources, FIRST, at) == 'Pick sounds!')
        self.table([[*self.entries[0][:2], [FIRST, at], *self.entries[0][3:]]])
        self.assertEqual(rounds.names(self.library, self.resources.record), {self.entries[0][1]: 'Pick sounds!'})
        self.assertEqual(rounds.names(self.library, self.resources.record, {'sounds': 'songs'}), {self.entries[0][1]: 'Pick songs!'})
        self.assertEqual(rounds.names(self.library, dict(id='x', sha256='cd' * 32)), {})


class OutcomeTests(unittest.TestCase):
    def test_how_each_reads(self):
        self.assertEqual(replays.outcome('football', SimpleNamespace(home=14, away=21)), (-7, '14\u201321'))
        self.assertEqual(replays.outcome('claire_round', SimpleNamespace(summary=lambda: dict(total=2000, half_stars=3))),
                         (2000, '2,000 points, 1.5 stars'))
        self.assertEqual(replays.outcome('x360_battle', SimpleNamespace(score=1)), (1, '1 point'))
        self.assertEqual(replays.outcome('word_grid', SimpleNamespace(score=300, target=1200)), (300, '300 of 1,200 points'))
        self.assertEqual(replays.outcome('brew_catch', SimpleNamespace(result=4, target=9)), (4, '4 of 9'))


if __name__ == '__main__':
    unittest.main()
