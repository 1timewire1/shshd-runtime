"""Mini-game replays (replays.py): a story's quiz, match or round kept as it opens and played again on its own."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from exp_runtime import mini_games, replays
from exp_runtime.replays import Replay, ReplayKeeper, ReplaySession, ReplayStore
from exp_runtime.runtime import SaveError, Session
from exp_runtime.x360_games import X360_LEASH, X360_SLOT
from test_runtime import Resources, host_call, text_words
from test_vm import program

QUIZ = 71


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


class ReplayTests(unittest.TestCase):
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

    def look(self, kind):
        keeper, kept = ReplayKeeper(), []
        keeper._keep = lambda session, *entry: kept.append(entry[0]) or True
        arena = SimpleNamespace(slots=[-1, -1], item_kind=kind)
        session = SimpleNamespace(arcade=None, ephemeral=False, transitioning=False, scene=1, nest_stack=[],
                                  snapshot=lambda: {}, vm=SimpleNamespace(pending=None, pc=9), engine=SimpleNamespace(nr_arena=arena))
        session.pending = SimpleNamespace(name='arena_entrance')
        self.assertFalse(keeper.look(session))
        session.pending = SimpleNamespace(name='arena_frame')
        self.assertFalse(keeper.look(session))                  # (nothing on its ring yet)
        arena.slots = [2, 3]
        session.pending = SimpleNamespace(name='arena_frame')
        keeper.look(session)
        return kept

    def test_only_its_word_games_are_kept(self):
        from exp_runtime.nr_arena import PICTURE, PORTRAIT, TEXT
        self.assertEqual(self.look(TEXT), [replays.RHYME])
        self.assertEqual(self.look(PICTURE) + self.look(PORTRAIT), [])


class OutcomeTests(unittest.TestCase):
    def test_how_each_reads(self):
        self.assertEqual(replays.outcome('football', SimpleNamespace(home=14, away=21)), (-7, '14\u201321'))
        self.assertEqual(replays.outcome('claire_round', SimpleNamespace(summary=lambda: dict(total=2000, half_stars=3))),
                         (2000, '2,000 points, 1.5 stars'))
        self.assertEqual(replays.outcome('x360_battle', SimpleNamespace(score=1)), (1, '1 point'))


if __name__ == '__main__':
    unittest.main()
