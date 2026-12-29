"""shshd-runtime: series of the Creator's episodes (creator_series.py; ROADMAP 3.87, owner 2026-12-28): the episodes of one
pack in episode order, named in the lists, each part offered by Up Next after the one before it."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from exp_runtime.authored import series_name
from exp_runtime.cod import episodes as cod_episodes
from exp_runtime.content import ExpArchive, authored_fields
from exp_runtime.creator.compiler import compile_details, compile_project
from exp_runtime.creator.diagnostics import diagnose
from exp_runtime.creator.model import Project, ProjectError, continue_series, project_from_record, project_record
from exp_runtime.creator.native import import_exp
from exp_runtime.creator_series import next_part, series_names
from exp_runtime.episode_index import USER_CREATED_LABEL, build_chronological_rows, build_rows
from exp_runtime.episode_sorting import reading_order_rows
from exp_runtime.up_next import next_episode


def part(number, title=None, pack=14321, **fields):
    title = title or f'Part {number}'
    return dict(id=f'{pack}-{number}-{fields.get("revision", 0)}', name=f'{title}.exp', pack_id=pack, episode_id=number,
                titles=[title] * 5, category=USER_CREATED_LABEL, **fields)


class NextPartTests(unittest.TestCase):
    def after(self, records, record):
        found = next_part(records, record)
        return found and (found['episode_id'], found.get('revision'))

    def test_by_episode_number_whatever_order_they_came_in_and_past_a_missing_one(self):
        parts = [part(4), part(1), part(2)]
        self.assertEqual(self.after(parts, parts[1]), (2, None))
        self.assertEqual(self.after(parts, parts[2]), (4, None))
        self.assertIsNone(self.after(parts, parts[0]))                          # (the last)

    def test_of_two_copies_the_newer_version_then_the_later_import(self):
        parts = [part(1), part(2, revision=3), part(2, revision=1)]
        self.assertEqual(self.after(parts, parts[0]), (2, 3))
        again = [part(1), dict(part(2), id='old'), dict(part(2), id='new')]
        self.assertEqual(next_part(again, again[0])['id'], 'new')

    def test_other_packs_the_games_own_and_the_shared_numbers_are_no_part_of_it(self):
        own = dict(part(2), category='Season 1')
        self.assertIsNone(self.after([part(1), part(2, pack=14322), own], part(1)))
        for pack in (30000, 30998, 30999):                          # (every project's before v1.3.0; the test episodes')
            self.assertIsNone(self.after([part(1, pack=pack), part(2, pack=pack)], part(1, pack=pack)))

    def test_up_next_asks_it_for_the_creators_episodes_in_any_game(self):
        library = Mock(episodes=[part(1), part(2), part(3)], game_id='cod')
        self.assertEqual(next_episode(library, library.episodes[0], lambda r: True)['episode_id'], 2)
        self.assertEqual(next_episode(library, library.episodes[0], lambda r: r['episode_id'] != 2)['episode_id'], 3)


class ListTests(unittest.TestCase):
    records = [part(2, series='Night School'), part(1, series='Night School'), part(1, pack=15000, title='Alone'),
               part(3), dict(part(1, title='Season One', pack=101), category='Season 1')]

    def check(self, rows):
        self.assertEqual([(row.title, [r['titles'][0] for r in row.episodes]) for row in rows][-2:],
                         [(USER_CREATED_LABEL, ['Alone']), ('Night School', ['Part 1', 'Part 2', 'Part 3'])])

    def test_every_list_gives_a_named_series_its_own_row_last(self):
        catalog = Mock(category=Mock(return_value=None), pack_title=Mock(return_value=None))
        self.check(build_rows(self.records, {r['id']: 'standard' for r in self.records}, catalog))
        self.check(cod_episodes.build_rows(self.records, catalog))
        self.check(build_chronological_rows(self.records, {}))
        self.check(reading_order_rows(self.records, {})[0])

    def test_the_first_part_that_gives_a_name_names_it(self):
        self.assertEqual(series_names([part(3, series='Later'), part(1), part(2, series='First')]), {14321: 'First'})
        self.assertEqual(series_names([part(1, pack=30000, series='Shared')]), {})
        self.assertEqual([series_name(v) for v in (' Two\n words ', '', None, 7, 'x' * 101)], ['Two words', None, None, None, None])


class CreatorTests(unittest.TestCase):
    def test_an_export_names_its_series_and_comes_back_with_it(self):
        project = Project(pack_id=14321, episode_id=2, series=' Night School ')
        self.assertEqual(authored_fields(ExpArchive(compile_project(project)), {}),
                         {'category': USER_CREATED_LABEL, 'series': 'Night School'})
        self.assertEqual(authored_fields(ExpArchive(compile_details(project, include_project=False).data), {})['series'], 'Night School')
        self.assertEqual(import_exp(compile_project(project)).series, ' Night School ')
        self.assertEqual(authored_fields(ExpArchive(compile_project(Project())), {}), {'category': USER_CREATED_LABEL})

    def test_a_project_saved_before_series_opens_without_one(self):
        record = project_record(Project(series='Kept'))
        self.assertEqual(project_from_record(record).series, 'Kept')
        del record['series']
        self.assertEqual(project_from_record(record).series, '')
        with self.assertRaises(ProjectError):
            project_from_record(dict(record, series='x' * 101))

    def test_continuing_takes_the_pack_the_next_number_and_the_name(self):
        project = Project(pack_id=17000, title='New')
        continue_series(project, Project(pack_id=14321, episode_id=4, series='Night School'))
        self.assertEqual((project.pack_id, project.episode_id, project.series, project.title), (14321, 5, 'Night School', 'New'))
        continue_series(project, Project(pack_id=15000))                        # (an unnamed one keeps the name typed)
        self.assertEqual((project.pack_id, project.episode_id, project.series), (15000, 2, 'Night School'))

    def test_what_cannot_be_continued_says_why_and_changes_nothing(self):
        project = Project(pack_id=17000)
        for earlier in (Project(), Project(pack_id=15000, game='cod'), Project(pack_id=15000, episode_id=32767)):
            with self.assertRaises(ProjectError):
                continue_series(project, earlier)
        self.assertEqual((project.pack_id, project.episode_id), (17000, 1))

    def test_a_named_series_on_the_shared_pack_is_warned_about(self):
        codes = lambda project: [i['code'] for i in diagnose(project)['issues']]
        self.assertIn('series_pack', codes(Project(series='Mine')))
        self.assertNotIn('series_pack', codes(Project(series='Mine', pack_id=14321)))
        self.assertNotIn('series_pack', codes(Project()))


if __name__ == '__main__':
    unittest.main()
