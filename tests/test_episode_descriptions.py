"""SHS's episode descriptions (owner, 2026-12-30): the app's own, an imported file's in their place (`shs_mtxprods`), and the tool
that makes one."""
import json
from pathlib import Path
import sys
import tempfile
import unittest
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import build_shs_listing as tool

from exp_runtime.cod import profile as cod_profile
from exp_runtime.content import ContentError, ContentLibrary, _store_listing, store_key
from exp_runtime.content_routing import sort_content
from exp_runtime.episode_dates import RELEASE_DATES
from exp_runtime.episode_picker import PickerModel
from exp_runtime.shs import profile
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
        for pack in tables('shs')[0].values():
            for story in pack.stories:
                self.assertIn(story.title, DESCRIPTIONS)


class ListingTests(unittest.TestCase):
    def test_the_tool_reads_the_pages_and_its_file_reads_back(self):
        found, unmatched, missing = tool.products(pages())
        self.assertEqual(found, {'21: Road Rules': ('What the page says & more.', 'The Classics', 7)})
        self.assertEqual(unmatched, [('The Classics', 'Season 1', 'Not An Episode')])
        self.assertIn('39: Prom Night', missing)
        store = read_store(tool.listing(found))
        product = TitleStore(store).product(dict(titles=['21: road rules']))
        self.assertEqual((product['desc'], product['licence']), ('What the page says & more.', tool.LICENCE))
        self.assertTrue(product['source'].endswith('List_of_Episodes:_The_Classics?oldid=7'))
        self.assertIsNone(TitleStore(store).product(dict(titles=['Prom Night'])))
        self.assertIsNone(TitleStore(store).product({}))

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
    def model(self, listing=None, cod=None):
        model = PickerModel.__new__(PickerModel)
        model.cod = model.store = model.airdates = None
        model.title_language, model._has_info = 'en', {}
        model.library = SimpleNamespace(game_id='shs', store_listing=lambda: listing)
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


if __name__ == '__main__':
    unittest.main()
