"""The app's own episode descriptions (owner, 2026-12-30) for SHS, its add-on games and CoD; an imported file's in place of SHS's
(`shs_mtxprods`), and the tool that makes one; and an add-on's for its episodes (its manifest's `descriptions`)."""
import json
from collections import Counter
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_shs_listing as tool

from exp_runtime.addon_features import ManifestError, contributions, parse
from exp_runtime.cod import profile as cod_profile
from exp_runtime.cod.episode_descriptions import DESCRIPTIONS as COD
from exp_runtime.cod.episodes import RELEASE_DATES as COD_DATES
from exp_runtime.content import ContentError, ContentLibrary, _store_listing, store_key
from exp_runtime.content_routing import sort_content
from exp_runtime.episode_dates import RELEASE_DATES
from exp_runtime.episode_picker import PickerModel
from exp_runtime.shs import profile
from exp_runtime.shs.addon_descriptions import DESCRIPTIONS as GAMES
from exp_runtime.shs.episode_descriptions import DESCRIPTIONS, OTHER_TITLES, SPLIT_DESCRIPTIONS
from exp_runtime.staged_import import STORE_NAMES, discover
from exp_runtime.store_listing import TitleStore, read_store

PAGE = '''<h2><span>Episodes</span></h2><table><tr><td>Previous Era: None</td></tr></table>
<h3>Season 1[<a>edit</a>]</h3><table><tr><th>#</th><th>Title</th><th>Description</th><th>Date Released</th></tr>
<tr><td>1</td><td><a>%s</a></td><td>What the page<br/>says &amp; more.
</td><td>May 3</td></tr><tr><td>2</td><td>Prom Night</td><td>N/A</td><td></td></tr>
<tr><td>3</td><td>Not An Episode</td><td>Text.</td><td></td></tr></table>'''


def pages(title='Road Rules'):
    return {era: dict(revid=7, html=PAGE % title if era == 'The Classics' else '') for era in tool.ERAS}


class OwnTests(unittest.TestCase):
    def test_every_episode_the_lists_know_has_one_in_the_same_style(self):
        self.assertEqual([title for title in RELEASE_DATES if title not in DESCRIPTIONS], [])
        self.assertLessEqual(set(SPLIT_DESCRIPTIONS), set(DESCRIPTIONS))
        for title, text in (*DESCRIPTIONS.items(), *SPLIT_DESCRIPTIONS.items()):
            self.assertTrue(text.isascii() and text == text.strip() and text[-1] in '.?!', title)
            self.assertTrue(12 <= len(text.split()) <= 45, title)
            self.assertNotIn('$', text.replace('$10,000', '').replace('$20,000', '').replace('$100,000', ''), title)
        self.assertEqual(len(set(DESCRIPTIONS.values())), len(DESCRIPTIONS) - len(OTHER_TITLES))

    def test_every_story_split_packs_makes_has_one(self):
        from exp_runtime.pack_split import tables
        for game, table in (('shs', DESCRIPTIONS), ('cod', COD)):
            for pack in tables(game)[0].values():
                for story in pack.stories:
                    self.assertIn(story.title, table)

    def test_the_add_on_games_and_cause_of_deaths_are_in_that_style_too(self):
        self.assertEqual({tag: len(table) for tag, table in GAMES.items()},
                         dict(SHS07=62, SHS08=63, SHSNR=51, SHS11=5, SHSX360=4, SHW=2))
        self.assertEqual([title for title in COD_DATES if title not in COD], [])
        texts = Counter(text for table in (DESCRIPTIONS, COD, *GAMES.values()) for text in table.values())
        self.assertEqual([text for text, times in texts.items() if times > 1 and text not in
                          {DESCRIPTIONS[title] for title in OTHER_TITLES}], [])
        for table in (COD, *GAMES.values()):
            for title, text in table.items():
                self.assertTrue(text.isascii() and text == text.strip() and text[-1] in '.?!' and '$' not in text, title)
                self.assertTrue(12 <= len(text.split()) <= 45, title)


class ListingTests(unittest.TestCase):
    def test_the_tool_reads_the_pages_and_its_file_reads_back(self):
        found, unmatched, missing = tool.products(pages())
        self.assertEqual(found, {'21: Road Rules': ('What the page says & more.', 'List of Episodes: The Classics', 7)})
        self.assertEqual(unmatched, [('The Classics', 'Season 1', 'Not An Episode')])
        self.assertIn('39: Prom Night', missing)
        store = read_store(tool.listing(found))
        product = TitleStore(store).product(dict(titles=['21: road rules']))
        self.assertEqual((product['desc'], product['licence']), ('What the page says & more.', tool.LICENCE))
        self.assertTrue(product['source'].endswith('List_of_Episodes:_The_Classics?oldid=7'))
        self.assertIsNone(TitleStore(store).product(dict(titles=['Prom Night'])))
        self.assertIsNone(TitleStore(store).product({}))

    def test_an_episode_page_gives_what_the_lists_leave_out(self):
        page = '<p>A page.</p><h2>Synopsis<span>[</span><a>edit</a>]</h2><p>Can <a>he</a> do\n it?</p><h2>Plot</h2><p>He can.</p>'
        read = dict(pages(), **{"Peter's Challenge": dict(revid=8, html=page), "Lauren's Story": dict(revid=9, html='<p>None.</p>')})
        found, _, missing = tool.products(read)
        self.assertEqual(found["Peter's Story"], ('Can he do it?', "Peter's Challenge", 8))
        self.assertIn("Lauren's Story", missing)
        source = TitleStore(read_store(tool.listing(found))).product(dict(titles=["Peter's Story"]))['source']
        self.assertEqual(source, 'https://shs.fandom.com/wiki/Peter%27s_Challenge?oldid=8')
        self.assertLessEqual(set(tool.SYNOPSES), set(DESCRIPTIONS))

    def test_the_titles_matched_by_hand_are_the_librarys(self):
        for (era, *_), titles in tool.BY_HAND.items():
            self.assertIn(era, tool.ERAS)
            self.assertLessEqual(set(titles), set(DESCRIPTIONS))

    def test_each_game_reads_its_own_file_kept_under_its_own_key(self):
        self.assertEqual(set(STORE_NAMES), {'mtxprods', 'shs_mtxprods'})
        self.assertEqual((store_key('shs'), store_key('cod')), ('descriptions', 'store'))    # (v1.2.2 refuses a `store` of SHS's)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / 'shs_mtxprods').write_bytes(tool.listing(tool.products(pages())[0]))
            self.assertIsNone(_store_listing([folder], game='cod'))
            self.assertIn('21: Road Rules', _store_listing([folder], game='shs').decode())
            # The chooser's Add Content sends each to its game by its name.
            (folder / 'mtxprods').write_bytes(b'x')
            files = [folder / 'mtxprods', folder / 'shs_mtxprods']
            self.assertEqual(sort_content(files, folder / 'stage'), dict(cod=files[:1], shs=files[1:]))
            (folder / 'shs_mtxprods').write_bytes(b'x')
            with self.assertRaisesRegex(ContentError, 'shs_mtxprods'):
                _store_listing([folder], game='shs')
        self.assertEqual((profile.STORE_FILENAME, cod_profile.STORE_FILENAME), ('shs_mtxprods', 'mtxprods'))

    def test_a_folder_takes_it_beside_the_apk(self):
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            (folder / 'game.apk').write_bytes(b'x')
            (folder / 'shs_mtxprods').write_bytes(b'x')
            (folder / 'mtxprods').write_bytes(b'x')                         # (CoD's, with no CoD here)
            staged = discover(folder)
            self.assertEqual((staged.episode_paths, staged.cod_episode_paths), ([folder / 'shs_mtxprods'], []))


class NoticeTests(unittest.TestCase):
    def test_the_notice_names_them(self):
        from exp_runtime.application import Application
        app = SimpleNamespace(library=SimpleNamespace(last_store_added=True))
        self.assertEqual(Application.added_text(app, 0), 'Added episode descriptions.')
        self.assertEqual(Application.added_text(app, 2), 'Added 2 episodes and episode descriptions.')
        app.library.last_store_added = False
        self.assertEqual(Application.added_text(app, 0), 'No new episodes were added.')


class CardTests(unittest.TestCase):
    def model(self, listing=None, game='shs', cod=None, store=None):
        model = PickerModel.__new__(PickerModel)
        model.cod, model.store, model.airdates = cod, store, None
        model.title_language, model._has_info = 'en', {}
        model.library = SimpleNamespace(game_id=game, store_listing=lambda: listing)
        model.has_rounds = lambda record: False
        model.label = lambda record: record['titles'][0]
        model.read_descriptions(model.library)
        return model

    def record(self, title, **values):
        return dict(dict(id=title, titles=[title], pack_id=1), **values)

    def test_a_card_has_the_apps_own_or_the_files(self):
        rules, prom = self.record('21: Road Rules'), self.record('39: Prom Night')
        model = self.model()
        self.assertTrue(model.has_info(rules))
        self.assertEqual(model.card_info(rules).description, DESCRIPTIONS['21: Road Rules'])
        self.assertIsNone(model.card_info(rules).price)
        model = self.model(json.loads(json.dumps(read_store(tool.listing(tool.products(pages())[0])))))
        self.assertEqual(model.card_info(rules).description, 'What the page says & more.')
        self.assertEqual(model.card_info(prom).description, DESCRIPTIONS['39: Prom Night'])     # (none on the page)
        for odd in (dict(format='x'), dict(read_store(tool.listing(tool.products(pages())[0])), products={'1': {}})):
            self.assertEqual(self.model(odd).card_info(rules).description, DESCRIPTIONS['21: Road Rules'])

    def test_a_split_story_has_its_own_and_an_authors_comes_first(self):
        title = next(iter(SPLIT_DESCRIPTIONS))
        model = self.model()
        self.assertEqual(model.card_info(self.record(title)).description, DESCRIPTIONS[title])
        self.assertEqual(model.card_info(self.record(title, split=dict(name='x'))).description, SPLIT_DESCRIPTIONS[title])
        self.assertEqual(model.card_info(self.record(title, description='Mine.')).description, 'Mine.')

    def test_an_add_on_games_episode_and_an_unknown_one_have_none(self):
        model = self.model()
        self.assertFalse(model.has_info(self.record('A Story Of Mine')))
        self.assertFalse(model.has_info(self.record('Prom', legacy='nr')))
        self.assertIsNone(model.card_info(self.record('Homecoming Queen', legacy='nr')))

    def test_an_add_on_games_episode_has_its_games_not_the_files_nor_the_base_games(self):
        model = self.model(json.loads(json.dumps(read_store(tool.listing(tool.products(pages('Lost Recipe'))[0])))))
        lost = {tag: model.card_info(self.record('Lost Recipe', legacy=tag)) for tag in ('SHS11', 'SHS07')}
        self.assertEqual(lost['SHS11'].description, GAMES['SHS11']['Lost Recipe'])
        self.assertIsNone(lost['SHS07'])
        self.assertEqual(model.card_info(self.record('Lost Recipe', legacy='SHS11', description='Its own.')).description,
                         'Its own.')

    def test_a_creator_story_takes_none_whatever_its_title(self):
        from exp_runtime.creator.model import NEW_PACKS
        from exp_runtime.episode_info import from_creator
        self.assertEqual({pack for pack in range(65536) if from_creator(pack)}, {*NEW_PACKS, 30000})
        self.assertFalse(from_creator(None))
        for pack in (30000, NEW_PACKS[0]):
            self.assertFalse(self.model().has_info(self.record('21: Road Rules', pack_id=pack)))
            self.assertFalse(self.model(game='cod').has_info(self.record('First Date', pack_id=pack)))

    def test_cause_of_deaths_stand_in_for_its_store_listing(self):
        from exp_runtime.cod import episodes
        first = self.record('First Date')
        self.assertEqual(self.model(game='cod', cod=episodes).card_info(first).description, COD['First Date'])
        self.assertIsNone(self.model(game='cod', cod=episodes).card_info(first).price)
        for product, text in ((dict(desc='Theirs.'), 'Theirs.'), (dict(desc=' '), COD['First Date']), (None, COD['First Date'])):
            store = SimpleNamespace(product=lambda record, product=product: product)
            with patch('exp_runtime.cod.store.price_label', return_value='$0.99'):
                info = self.model(game='cod', cod=episodes, store=store).card_info(first)
            self.assertEqual((info.description, info.price), (text, '$0.99' if product else None))


class ManifestTests(unittest.TestCase):
    def manifest(self, descriptions):
        return json.dumps({'version': 1, 'game': 'shs', 'pack': 31650, 'descriptions': descriptions}).encode()

    def test_an_add_on_describes_its_episodes(self):
        table = contributions('shshss', parse(self.manifest({'12': ' A day out. '})))['EPISODE_DESCRIPTIONS']
        self.assertEqual(table, {31650: {12: 'A day out.'}})
        with patch('exp_runtime.addon_features.game_table', lambda game, name, default=None:
                   table if name == 'EPISODE_DESCRIPTIONS' else default):
            model = CardTests.model(self)
        record = dict(id='a', titles=['21: Road Rules'], pack_id=31650, episode_id=12)
        self.assertEqual(model.card_info(record).description, 'A day out.')
        self.assertEqual(model.card_info(dict(record, description='Its own.')).description, 'Its own.')

    def test_a_bad_one_is_refused(self):
        from exp_runtime.episode_info import MAX_LENGTH
        for odd in ({}, [], {'x': 'Text.'}, {'70000': 'Text.'}, {'1': ' '}, {'1': 2}, {'1': 'x' * (MAX_LENGTH + 1)}):
            with self.subTest(odd=str(odd)[:20]), self.assertRaises(ManifestError):
                parse(self.manifest(odd))


if __name__ == '__main__':
    unittest.main()
