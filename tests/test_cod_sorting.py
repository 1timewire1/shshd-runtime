"""shshd-runtime: Cause of Death's Episodes On Demand sorts (cod/reading_order.py, episode_sorting.py;
reference/COD_SPLIT_SORT_PLAN.md, owner 2026-12-05): the reading order's titles, a header per Volume, the Claire Hart
cases last, and A-Z filing chapters by their names."""
import os
os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'       # (before pygame: no window opens, wherever this runs)
from pathlib import Path
import tempfile
import unittest

import pygame

from exp_runtime import pack_split
from exp_runtime.cod import episodes as cod_episodes
from exp_runtime.cod.reading_order import READING_ORDER, STORYLINES, VOLUMES, volume_title
from exp_runtime.episode_sorting import COD_NUMBERING, alphabetical_key, reading_order_rows


def rec(key, title, pack=7, episode=1, **extra):
    return dict(id=key, titles=[title], pack_id=pack, episode_id=episode, name=f'{key}.exp', **extra)


def rows(records):
    return reading_order_rows(records, cod_episodes.RELEASE_DATES, order=READING_ORDER, storylines=STORYLINES,
                              opens=lambda storyline: True, titled=str,
                              legacy_label=lambda record: record.get('category') or 'Legacy Game Episodes')


class DataTests(unittest.TestCase):
    def test_every_title_is_listed_once_and_dated(self):
        self.assertEqual(len(READING_ORDER), len(set(READING_ORDER)))
        self.assertEqual([t for t in READING_ORDER if t not in cod_episodes.RELEASE_DATES], [])
        self.assertLessEqual(set(STORYLINES), set(READING_ORDER) | {'April Fools: The Break-Up'})

    def test_every_split_story_is_in_the_order_but_the_one_it_leaves_out(self):
        # (Split Packs' titles: the spreadsheet names every chapter and collection; April Fools goes in by its date)
        stories = {story.title for pack in pack_split.tables('cod')[0].values() for story in pack.stories}
        self.assertEqual(stories - set(READING_ORDER), {'April Fools: The Break-Up'})
        self.assertIn('April Fools: The Break-Up', cod_episodes.RELEASE_DATES)

    def test_the_volumes_come_in_order_each_with_its_name(self):
        self.assertEqual(sorted(VOLUMES), list(range(1, 17)))
        firsts = []
        for title in READING_ORDER:
            if title in STORYLINES and STORYLINES[title] not in firsts:
                firsts.append(STORYLINES[title])
        self.assertEqual(firsts, [volume_title(n) for n in range(1, 17)])
        self.assertEqual(volume_title(7), 'Volume 7: The Ladykiller')
        # a set's own title just before its first chapter; the Volume 8 Preview just before Volume 8's
        at = READING_ORDER.index('Volume 2 Set')
        self.assertEqual(READING_ORDER[at + 1], 'Chapter One: Tough Love')
        at = READING_ORDER.index('Chapter One: Tendrils')
        self.assertEqual(READING_ORDER[at - 2:at], ('Volume 8 Preview', 'Volume 8: The Kraken'))
        self.assertEqual(STORYLINES['Volume 8 Preview'], volume_title(8))
        at = READING_ORDER.index('Chapter One: Joint Forces')
        self.assertEqual(READING_ORDER[at - 1], 'Volume 14 Prologue')

    def test_a_collection_and_its_stories_share_a_place(self):
        at = READING_ORDER.index('Love and Bullets')
        self.assertEqual(READING_ORDER[at:at + 5], ('Love and Bullets', 'Now Airing Special',
                                                   'All Alone, Under the Stars', 'The Veritox Incident',
                                                   'Mysterious Ways'))
        self.assertNotIn('Love and Bullets', STORYLINES)            # (read inside Volume 6, under its header)


class RowsTests(unittest.TestCase):
    def test_a_header_per_volume_side_stories_inside_and_claire_hart_last(self):
        records = [rec('ch1', 'Case 1', 31500, 10, legacy='CHC', category='Claire Hart'),
                   rec('ss', 'Side Stories: Detective Kalaba, Part 1', 20000, 1),
                   rec('v3c1', 'Chapter One: Prey', 201, 1), rec('v1', 'Volume One', 101, 1),
                   rec('v2c2', 'Chapter Two: Head Case', 101, 2), rec('v2c1', 'Chapter One: Tough Love', 101, 1),
                   rec('sh1', 'Bitter Revenge', 31900, 10, legacy='CH2',
                       category='Claire Hart: Secret in the Shadows'),
                   rec('v4', 'Volume 4 Set', 101, 30), rec('fool', 'April Fools: The Break-Up', 1201, 46),
                   rec('v13c4', 'Chapter Four: Predator Unseen', 1201, 40),
                   rec('v13i', 'Interlude: Perfect Getaway', 1201, 45)]
        got, away = rows(records)
        self.assertEqual([(row.title, [r['id'] for r in row.episodes]) for row in got], [
            ('Volume 1: The Maskmaker', ['v1']), ('Volume 2: The Connoisseur', ['v2c1', 'v2c2']),
            ('Volume 3: The Hunter', ['v3c1', 'ss']), ('Volume 4: Zero', ['v4']),
            ('Volume 13: Spinnerette', ['v13c4', 'fool', 'v13i']),
            ('Claire Hart', ['ch1']), ('Claire Hart: Secret in the Shadows', ['sh1'])])
        self.assertEqual(away, {'ss': None})     # (it names its category on its second line)
        self.assertEqual(len({row.key for row in got}), len(got))


class AlphabeticalTests(unittest.TestCase):
    def test_chapters_are_filed_by_their_names(self):
        self.assertEqual(alphabetical_key('Chapter Three: Sins of the Fathers', COD_NUMBERING),
                         ('S', 'sins of the fathers'))
        self.assertEqual(alphabetical_key('Interlude: Perfect Getaway', COD_NUMBERING)[0], 'I')
        self.assertEqual(alphabetical_key('Chapter Three: Sins of the Fathers')[0], 'C')    # (SHS's rule keeps it)


class ModelTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def model(self, sort):
        from exp_runtime.episode_picker import PickerModel
        from test_episode_picker import library_with
        library = library_with(self.root, [
            rec('a', 'Chapter Two: Head Case', 101, 2, category='VOLUME TWO'),
            rec('b', 'Chapter One: Tough Love', 101, 1, category='VOLUME TWO'),
            rec('c', 'Side Stories: Detective Kalaba, Part 1', 20000, 1, category='Side Stories')], previews={})
        library.game_id = 'cod'
        library.store_listing = lambda: None
        return PickerModel(library, sort=sort)

    def test_cods_list_takes_the_sorts(self):
        def ids(model):
            return [(row.title, [r['id'] for r in row.episodes]) for row in model.rows]
        # (a side story opens no header: with no Volume 3 chapter here, it is read after Volume 2's)
        self.assertEqual(ids(self.model('reading')), [('Volume 2: The Connoisseur', ['b', 'a', 'c'])])
        self.assertEqual(ids(self.model('az')), [('H', ['a']), ('S', ['c']), ('T', ['b'])])
        reading = self.model('reading')
        self.assertTrue(reading.subtitle(reading.by_id['c']).startswith('SIDE STORIES - '))
        self.assertEqual(ids(self.model('categories')), ids(self.model(None)))


if __name__ == '__main__':
    unittest.main()
