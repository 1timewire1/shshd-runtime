"""shshd-runtime: packs split into episodes (pack_split.py, episode_split.py; owner, 2026-12-05;
reference/PACK_SPLITTING_PLAN.md). Authored stories only: a pack whose menu script says a line, then asks which of its
two stories to play; the first ends on a "what next?" choice, the second by loading the menu again."""
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from exp_runtime import episode_split, pack_split
from exp_runtime.content import ContentError, ContentLibrary, digest, import_game
from exp_runtime.exp import ExpArchive, Metadata, encode_exp
from exp_runtime.menu import MenuState
from exp_runtime.runtime import Session
from test_content import FAKE_NATIVE, archive, make_apk, metadata
from test_runtime import Resources, answer_screen, host_call, text_words
from test_vm import program

PACK_SHA = 'c' * 64


def menu_script():
    words, (intro, title, options, prompt) = text_words('Two stories this week!', 'Which story?', 'First|Second', 'Pick.')
    return program(*host_call(13, intro, 0),
                   *host_call(1, title, options, prompt, 0, 1, -1, -1, 0), 0x21, (0x2a, 5),
                   *host_call(10, 25002, 0), 0x33,
                   *host_call(10, 25003, 0), 0x33, words=words, gap=2)


def first_story():
    words, (line, title, options, prompt) = text_words('Story one.', 'Next?', 'Play the other|Main menu', 'Done.')
    return program(*host_call(13, line, 0), *host_call(1, title, options, prompt, 0, 1, -1, -1, 0), 0x21, 0x33,
                   words=words, gap=2)


def second_story():
    words, (line, more) = text_words('Story two.', 'Still story two.')
    return program(*host_call(13, line, 0), *host_call(13, more, 0), *host_call(10, 25001, 0), 0x33, words=words)


PROGRAMS = {25001: menu_script, 25002: first_story, 25003: second_story}


class PackResources(Resources):
    def __init__(self, split=None, directory='.'):
        super().__init__(menu_script())
        self.programs = {key: make() for key, make in PROGRAMS.items()}
        self.library.directory = Path(directory)
        records = {25001: b'x'}
        if split is not None:
            records[episode_split.RESOURCE] = episode_split.split_bytes(split)
            self.identity = dict(self.identity, episode_sha256='d' * 64)
        self.archive = ExpArchive(encode_exp(records))


def pcs():
    """The request pcs of the menu's choice and of the first story's end choice, as the runtime sees them."""
    session = Session(PackResources())
    session.advance()
    answer_screen(session)                                  # the introduction
    menu = session.pending.request.pc
    answer_screen(session, 0)
    while session.pending.name != 'choice':
        answer_screen(session)
    return menu, session.pending.request.pc


def split(answers, ends=(), scripts=None, **extra):
    record = dict(pack=dict(sha256=PACK_SHA, name='pack.exp', pack_id=31000, episode_id=1),
                  answers=[list(a) for a in answers], ends=[list(e) for e in ends], **extra)
    if scripts is not None:
        record['scripts'] = list(scripts)
    return record


def shown(session, limit=20):
    """The lines shown until the episode ends or a choice comes up: (texts, the pending action's name)."""
    texts = []
    for _ in range(limit):
        action = session.pending
        if action is None or action.name != 'dialogue':
            return texts, getattr(action, 'name', None)
        texts.append(action.details['text'])
        answer_screen(session)
    return texts, session.pending.name


class SplitPlayTests(unittest.TestCase):
    def setUp(self):
        self.menu, self.end = pcs()

    def test_the_whole_pack_shows_its_introduction_and_asks(self):
        session = Session(PackResources())
        session.advance()
        self.assertEqual(shown(session), (['Two stories this week!'], 'choice'))

    def test_a_story_that_loads_the_menu_again_is_answered_for_and_ends_there(self):
        session = Session(PackResources(split([(25001, self.menu, 1)], scripts=[25003])))
        session.advance()
        self.assertEqual(shown(session), (['Story two.', 'Still story two.'], 'finished'))
        self.assertEqual(session.scene, 25003)

    def test_a_story_ends_at_the_choice_where_the_pack_offers_whats_next(self):
        session = Session(PackResources(split([(25001, self.menu, 0)], ends=[(25002, self.end)])))
        session.advance()
        self.assertEqual(shown(session), (['Story one.'], 'episode_exit'))

    def test_a_saved_game_in_the_story_plays_on_with_its_menu_already_answered(self):
        with tempfile.TemporaryDirectory() as directory:
            resources = PackResources(split([(25001, self.menu, 1)], scripts=[25003]), directory)
            session = Session(resources)
            session.advance()
            self.assertEqual(session.pending.details['text'], 'Story two.')
            path = session.save(Path(directory) / 'game.json')
            restored = Session.load(PackResources(split([(25001, self.menu, 1)], scripts=[25003]), directory), path)
            self.assertEqual(restored._split_given, 1)
            self.assertEqual(shown(restored), (['Story two.', 'Still story two.'], 'finished'))


class RecordTests(unittest.TestCase):
    def test_category_and_order_are_kept_with_the_pack_it_came_from(self):
        data = episode_split.split_bytes(split([(25001, 3, 1)], scripts=[25003], category='Magic School', order=9001.5))
        found = ExpArchive(encode_exp({25001: b'x', episode_split.RESOURCE: data}))
        self.assertEqual(episode_split.import_fields(found),
                         dict(split=dict(sha256=PACK_SHA, name='pack.exp', pack_id=31000, episode_id=1),
                              category='Magic School', order=9001.5))
        self.assertEqual(episode_split.table_name(dict(name='own.exp', split=dict(name='pack.exp'))), 'pack.exp')
        for bad in (dict(category=''), dict(category=7), dict(order='1'), dict(order=-1), dict(rating=1)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                episode_split.normalize(dict(split([(25001, 3, 1)]), format='shshd-split', version=1, **bad))
        with self.assertRaises(ContentError):
            episode_split.split_record(ExpArchive(encode_exp({episode_split.RESOURCE: episode_split.MAGIC + b'{no'})))

    def test_the_table_answers_menus_its_stories_never_share(self):
        for pack in pack_split.PACKS.values():
            keys = [story.key for story in pack.stories]
            self.assertEqual(len(keys), len(set(keys)), pack.name)
            for story in pack.stories:
                self.assertTrue(story.answers and story.scripts, story.title)
                episode_split.normalize(dict(split(story.answers, story.ends, story.scripts), format='shshd-split',
                                             version=1))
            starts = [story.answers for story in pack.stories]
            self.assertEqual(len(starts), len(set(starts)), pack.name)


def pack_archive():
    return archive({1: Metadata(31000, 1, ('A Pack',) * 5).to_bytes(),
                    **{key: make().to_bytes() for key, make in PROGRAMS.items()}, 26000: b'art'})


class LibraryTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        profile = patch('exp_runtime.shs.content.NATIVE_SHA256', digest(FAKE_NATIVE))
        profile.start()
        self.addCleanup(profile.stop)
        apk = self.root / 'user.apk'
        make_apk(apk, archive({1: metadata(), 25001: program(0x33).to_bytes()}))
        self.target = self.root / 'library'
        import_game(apk, [], self.target)
        self.data = pack_archive()
        menu, end = pcs()
        digest16 = pack_split.menu_digest(ExpArchive(self.data))
        self.pack = pack_split.Pack('pack.exp', digest16, 'side', (
            pack_split.Story('One', 31000, 1, 'pack.exp', (25002,), ((25001, menu, 0),), ((25002, end),), 'main'),
            pack_split.Story('Two', 31000, 2, 'two.exp', (25003,), ((25001, menu, 1),), role='side',
                             category='Specials', order=1.5)))
        table = patch.dict(pack_split.PACKS, {'pack.exp': self.pack})
        table.start()
        self.addCleanup(table.stop)
        path = self.root / 'pack.exp'
        path.write_bytes(self.data)
        with ContentLibrary(self.target) as library:
            library.add_episodes([path])
            self.pack_record = next(r for r in library.episodes if r['name'] == 'pack.exp')

    def test_a_pack_becomes_its_stories_and_its_saved_game_moves_to_the_one_it_is_in(self):
        saves = self.target / 'saves'
        with ContentLibrary(self.target) as library:
            resources = PackResources()                         # (the fake app has no dialogue layout to play with)
            resources.identity = library.open_episode(self.pack_record['id']).identity
            session = Session(resources)
            session.advance()
            answer_screen(session)
            answer_screen(session, 1)                           # the second story
            self.assertEqual(session.scene, 25003)
            saves.mkdir(exist_ok=True)
            session.save(saves / (self.pack_record['id'] + '.shs-auto.json'))
        with ContentLibrary(self.target) as library:
            plan = pack_split.plan(library)
            self.assertEqual([r['id'] for r in plan.packs], [self.pack_record['id']])
            self.assertEqual([(row.title, row.missing, row.copies[row.pick].saved) for row in plan.rows],
                             [('One', True, False), ('Two', True, True)])
            result = pack_split.apply(library, plan)
            self.assertEqual(len(result.added), 2)
            self.assertNotIn(self.pack_record['id'], [r['id'] for r in library.episodes])
            self.assertFalse((self.target / self.pack_record['file']).exists())
            two = next(r for r in library.episodes if r['titles'][0] == 'Two')
            self.assertEqual((two['pack_id'], two['episode_id'], two['category'], two['order'], two['name']),
                             (31000, 2, 'Specials', 1.5, 'two.exp'))
            self.assertEqual(two['split']['sha256'], self.pack_record['sha256'])
            self.assertNotIn(25002, ExpArchive((self.target / two['file']).read_bytes()).entries)
            self.assertEqual([(old['id'], new['id']) for old, new in result.moved], [(self.pack_record['id'], two['id'])])
            saved = json.loads((saves / (two['id'] + '.shs-auto.json')).read_text(encoding='utf-8'))
            self.assertTrue(library.open_episode(two['id']).same_content(saved['content']))
            one = next(r for r in library.episodes if r['titles'][0] == 'One')
            self.assertFalse(library.open_episode(one['id']).same_content(dict(saved['content'], episode_sha256='e' * 64)))
            self.assertFalse(pack_split.plan(library).changes)          # nothing left to split

    def test_a_held_copy_is_kept_with_keep_only_missing_and_replaced_with_replace_all(self):
        held = archive({1: Metadata(31000, 1, ('One',) * 5).to_bytes(), 25001: first_story().to_bytes()})
        path = self.root / 'one.exp'
        path.write_bytes(held)
        with ContentLibrary(self.target) as library:
            library.add_episodes([path])
            plan = pack_split.plan(library)
            one = plan.rows[0]
            self.assertEqual([copy.held for copy in one.copies], [True, False])
            self.assertEqual(one.pick, 0)
            self.assertEqual(pack_split.plan(library, replace=True).rows[0].pick, 0)    # a tie: the held copy
            result = pack_split.apply(library, plan, {one.key: 1})
            self.assertEqual(sorted(r['titles'][0] for r in result.added), ['One', 'Two'])
            self.assertNotIn(digest(held), [r['id'] for r in library.episodes])


class ProgressTests(unittest.TestCase):
    def state(self):
        state = MenuState.__new__(MenuState)
        state.finished, state.trophies, state.chapter_trophies = set(), set(), {}
        state.read_lines, state.played = {}, {}
        return state

    def test_a_packs_marks_follow_its_stories(self):
        state = self.state()
        pack, one, two, held = (dict(id=name) for name in ('pack', 'one', 'two', 'held'))
        state.finished.add('pack')
        state.trophies.add('pack')
        state.chapter_trophies['pack'] = {25003}
        state.read_lines['pack'] = {'25002:1', '25003:1'}
        state.played['pack'] = 50.
        state.trophies.add('held')
        self.assertTrue(state.adopt_split([(pack, one, (25002,), 'main'), (pack, two, (25003,), 'side'),
                                           (held, two, None, None)]))
        self.assertEqual(state.finished, {'pack', 'one'})
        self.assertEqual(state.trophies, {'pack', 'held', 'one', 'two'})
        self.assertEqual((state.read_lines['one'], state.read_lines['two']), ({'25002:1'}, {'25003:1'}))
        self.assertEqual((state.played['one'], state.played['two']), (50., 50.))
        self.assertFalse(state.adopt_split([(pack, one, (25002,), 'main')]))


class AppTests(unittest.TestCase):
    def test_the_once_only_offer_is_remembered_in_player_json(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            record = dict(id='a' * 64, pack_id=31000, episode_id=1, titles=['t'] * 5, name='x.exp')
            library = SimpleNamespace(directory=Path(directory), episodes=[record], select=lambda selector: record)
            state = MenuState(library)
            self.assertFalse(state.split_offered)
            state.split_offered = True
            state.persist()
            self.assertTrue(MenuState(library).split_offered)

    def test_a_rows_copies_are_named_for_the_player(self):
        import os
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        from exp_runtime.application import Application
        label = Application.split_copy_label
        story = pack_split.PACKS['amanda_valentines.exp'].stories[0]
        pack = dict(name='amanda_valentines.exp', titles=["Amanda's Valentine's Day"])
        held = pack_split.Copy(dict(name='own.exp'), 'standard', False)
        alone = pack_split.Row(story.key, story.title, [pack_split.Copy(pack, 'hd', False, story)])
        self.assertEqual(label(alone, alone.copies[0]), 'Without Its Side Story')
        side = pack_split.PACKS['amanda_valentines.exp'].stories[1]
        new = pack_split.Row(side.key, side.title, [pack_split.Copy(pack, 'hd', False, side)])
        self.assertEqual(label(new, new.copies[0]), "New, from Amanda's Valentine's Day")
        both = pack_split.Row(side.key, side.title, [held, pack_split.Copy(pack, 'hd', False, side)])
        self.assertEqual([label(both, copy) for copy in both.copies],
                         ['Keep Yours (Standard)', "HD, from Amanda's Valentine's Day"])
        self.assertEqual(pack_split.preselect(both.copies, False), 0)
        self.assertEqual(pack_split.preselect(both.copies, True), 1)


class ClaireHartCastTests(unittest.TestCase):
    """"Claire Hart Portraits" (decision 8): Soul Searching's cast in their Claire Hart faces, from CoD's `chc` add-on in
    the other library (the SHS profile's BORROWED_PORTRAITS), found by the hash of the episode's own picture."""

    TABLE = dict(switch='ch_cast', game='cod', addon='chc', spec=26998, ids=range(26005, 26008), portraits={})

    def setUp(self):
        import hashlib
        self.own = {26005: b'shs claire normal', 26006: b'shs claire angry', 26007: b'a background'}
        key = lambda data: hashlib.sha1(data).hexdigest()[:20]
        self.table = dict(self.TABLE, portraits={key(self.own[26005]): ('faces/Claire_Normal', 0),
                                                 key(self.own[26006]): ('faces/Claire_Normal', 1)})
        spec = dict(pictures={'faces/Claire_Normal': [1, 0, 28001]},
                    looks=[[28000] * 5, [28001, 28002, 28003, 28004, 28001]])
        pictures = {26998: json.dumps(spec).encode(), 28001: b'ch normal', 28002: b'ch angry'}
        self.addon = SimpleNamespace(read=pictures.__getitem__)

    def other_library(self, held=True):
        return SimpleNamespace(addon=lambda name: (dict(revision=3), self.addon) if held and name == 'chc' else None)

    def resources(self, on=True, held=True):
        from exp_runtime.content import EpisodeResources, read_borrowed_portraits
        library = SimpleNamespace(game_id='shs', ch_cast=on,
                                  borrowed_portraits=read_borrowed_portraits(self.other_library(held), self.table))
        resources = object.__new__(EpisodeResources)
        resources.library, resources._borrowed_keys = library, {}
        resources.raw_asset = self.own.__getitem__
        return resources

    def test_each_face_comes_from_its_slot_in_the_characters_look(self):
        from exp_runtime.content import read_borrowed_portraits
        found = read_borrowed_portraits(self.other_library(), self.table)
        self.assertEqual(sorted(found.values()), [b'ch angry', b'ch normal'])
        self.assertEqual(read_borrowed_portraits(self.other_library(held=False), self.table), {})

    def test_the_story_shows_them_while_the_switch_is_on(self):
        with patch.dict('exp_runtime.content.GAMES', {'shs': SimpleNamespace(BORROWED_PORTRAITS=self.table)}):
            on = self.resources()
            self.assertEqual([on._borrowed_portrait(r) for r in (26005, 26006, 26007)], [b'ch normal', b'ch angry', None])
            self.assertTrue(on.borrows_portraits())
            self.assertIsNone(self.resources(on=False)._borrowed_portrait(26005))
            self.assertIsNone(on._borrowed_portrait(26100))                 # (outside where the story keeps them)
            missing = self.resources(held=False)
            self.assertIsNone(missing._borrowed_portrait(26005))
            self.assertFalse(missing.borrows_portraits())

    def test_the_table_names_five_faces_for_each_of_the_three(self):
        from exp_runtime.games import GAMES
        table = GAMES['shs'].BORROWED_PORTRAITS
        self.assertEqual((table['game'], table['addon'], table['switch'], len(table['portraits'])), ('cod', 'chc', 'ch_cast', 15))
        faces = sorted(table['portraits'].values())
        self.assertEqual(len({face for face, _ in faces}), 3)
        self.assertEqual(sorted({slot for _, slot in faces}), [0, 1, 2, 3, 4])

    def test_the_switch_is_kept_in_player_json(self):
        with tempfile.TemporaryDirectory() as directory:
            record = dict(id='a' * 64, pack_id=7, episode_id=20041, titles=['t'] * 5, name='x.exp')
            library = SimpleNamespace(directory=Path(directory), episodes=[record], select=lambda selector: record)
            state = MenuState(library)
            self.assertTrue(state.ch_cast)
            state.ch_cast = False
            state.persist()
            self.assertFalse(MenuState(library).ch_cast)


    def test_the_row_is_shs_own_in_extras(self):
        import os
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        from exp_runtime.desktop_pause_hd import HdPauseMenu
        from exp_runtime.game_chooser import addon_rows
        self.assertIn('ch_cast', addon_rows('shs', None))
        self.assertNotIn('ch_cast', addon_rows('cod', None))
        rows = HdPauseMenu.option_rows(HdPauseMenu.__new__(HdPauseMenu), 'extras', {'ch_cast': True}, {})
        self.assertIn(('switch', 'Claire Hart Portraits', 'ch_cast'), rows)


if __name__ == '__main__':
    unittest.main()
