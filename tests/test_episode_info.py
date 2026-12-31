"""shshd-runtime: an episode's own description (resource 8, episode_info.py; owner, 2026-11-29): the record, the library
keeping it, the info card showing it in any game, and the Creator's Description writing and reading it."""
import os
import unittest
from types import SimpleNamespace

from exp_runtime import episode_info as info
from exp_runtime.content import ContentError
from exp_runtime.exp import ExpArchive, encode_exp

TEXT = "After Claire Hart's husband is accused of murder, it's up to Claire and her friends to find the real killer."


def archive(payload):
    return ExpArchive(encode_exp({25001: b'x', info.RESOURCE: payload}))


class RecordTests(unittest.TestCase):
    def test_a_record_round_trips_and_is_kept_in_the_library(self):
        found = archive(info.info_bytes(f'  {TEXT} ', {'fr': 'Une affaire.'}))
        self.assertEqual(info.episode_info(found)['description'], TEXT)          # (trimmed)
        self.assertEqual(info.import_fields(found), dict(description=TEXT, descriptions={'fr': 'Une affaire.'}))
        self.assertEqual(info.import_fields(archive(info.info_bytes(TEXT))), dict(description=TEXT))
        self.assertIsNone(info.episode_info(ExpArchive(encode_exp({25001: b'x'}))))
        self.assertIsNone(info.episode_info(archive(b'something else entirely')))   # (not ours: no magic)
        priced = archive(info.info_bytes(TEXT, price=' 60 Gems (Club: 20) '))
        self.assertEqual(info.import_fields(priced), dict(description=TEXT, price='60 Gems (Club: 20)'))

    def test_a_malformed_record_is_refused_and_the_episode_goes_without(self):
        for bad in (b'{"format":"shshd-info","version":2,"description":"x"}',
                    b'{"format":"shshd-info","version":1,"description":"  "}',
                    b'{"format":"shshd-info","version":1,"description":"x","rating":"PG"}',
                    b'{"format":"shshd-info","version":1,"description":"x","descriptions":{"f":"y"}}',
                    b'{"format":"shshd-info","version":1,"description":"x","price":"1\n2"}',
                    b'{"format":"shshd-info","version":1,"description":"x","price":7}', b'not json'):
            with self.assertRaises(ContentError):
                info.episode_info(archive(info.MAGIC + bad))
            self.assertEqual(info.import_fields(archive(info.MAGIC + bad)), {})
        with self.assertRaises(ValueError):
            info.info_bytes('x' * (info.MAX_LENGTH + 1))

    def test_the_players_language_picks_a_translation_where_there_is_one(self):
        record = dict(description=TEXT, descriptions={'fr': 'Une affaire.'})
        self.assertEqual([info.described(record, code) for code in (None, 'en', 'fr', 'de')],
                         [TEXT, TEXT, 'Une affaire.', TEXT])
        self.assertIsNone(info.described({'titles': ['Case 1']}, 'en'))


class InfoCardTests(unittest.TestCase):
    def model(self, store=None, airdates=None):
        os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')
        from exp_runtime.episode_picker import PickerModel
        model = PickerModel.__new__(PickerModel)
        model.store, model.cod, model.title_language, model.airdates = store, None, 'en', airdates
        model._has_info, model._has_rounds = {}, {}
        model.library = SimpleNamespace(directory='nowhere')
        model.label = lambda record: record['titles'][0]
        return model

    def test_any_game_shows_an_episodes_own_description_without_a_price(self):
        record = dict(id='a1', titles=['Case 1: Cloud of Suspicion'], description=TEXT)
        model = self.model(airdates={'a1': '2017-01-24'})
        card = model.info(record)
        self.assertEqual((card.title, card.description, card.price), ('Case 1: Cloud of Suspicion', TEXT, None))
        self.assertEqual(model.info(dict(record, price='160 Gems')).price, '160 Gems')
        self.assertTrue(card.airdate.startswith('Airdate: '))
        self.assertTrue(model.has_info(record))
        bare = dict(id='b2', titles=['Case 2'])
        self.assertIsNone(model.info(bare))
        self.assertFalse(model.has_info(bare))
        model.title_language = 'fr'
        self.assertEqual(model.info(dict(record, descriptions={'fr': 'Une affaire.'})).description, 'Une affaire.')

    def test_a_store_product_still_wins_and_its_absence_falls_back(self):
        product = {'desc': 'The store text.', 'price': 0.99}
        store = SimpleNamespace(product=lambda record: product if record['id'] == 'sold' else None)
        model = self.model(store=store)
        model.cod = SimpleNamespace(RELEASE_DATES={})
        sold = dict(id='sold', titles=['Volume Two'], description=TEXT)
        self.assertEqual(model.info(sold).description, 'The store text.')
        self.assertEqual(model.info(dict(id='own', titles=['Case 1'], description=TEXT)).description, TEXT)


class CreatorTests(unittest.TestCase):
    def test_the_description_and_its_translations_round_trip_through_an_export(self):
        from exp_runtime.creator import Node, Project, compile_project
        from exp_runtime.creator.native import import_exp
        project = Project(start='a', nodes=[Node('a', text='Hello.', next='end'), Node('end', 'end')])
        self.assertIsNone(info.episode_info(ExpArchive(compile_project(project))))       # (none: no resource)
        project.description, project.price = TEXT, '160 Gems'
        project.locales = {'fr': {'description': 'Une affaire.'}, 'de': {'description': ''}}
        data = compile_project(project)
        self.assertEqual(info.episode_info(ExpArchive(data)),
                         dict(format='shshd-info', version=1, description=TEXT, descriptions={'fr': 'Une affaire.'},
                              price='160 Gems'))
        from exp_runtime.episode_languages import episode_languages
        record = episode_languages(ExpArchive(data))
        self.assertTrue(record is None or 'une affaire' not in str(record.get('lines', {})).lower())   # (not a line)
        back = import_exp(data)
        self.assertEqual((back.description, back.locales['fr']['description'], back.price),
                         (TEXT, 'Une affaire.', '160 Gems'))
        self.assertEqual(compile_project(back), data)
