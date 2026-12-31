"""shshd-runtime: Up Next (up_next.py; ROADMAP 3.80, owner 2026-12-28): which episode follows the one just finished, and the
end-of-episode window's row for it."""
from pathlib import Path
import tempfile
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import pygame

from exp_runtime import game_chooser, menu_text, up_next
from exp_runtime.application import Application
from exp_runtime.episode_dates import REDUNDANT_BUNDLES, VOTE_PACKAGES
from exp_runtime.episode_reading_order import (BATTLE_OF_THE_SCHOOLS, FOOTBALL, MAGIC_SCHOOL, READING_ORDER, READ_THROUGH,
                                               STORYLINES)
from exp_runtime.hd_scale import S
from exp_runtime.menu import MenuState, SHARED_PREFERENCES
from exp_runtime.up_next import UP_NEXT_ACTION, UpNext, next_episode, order
from test_episode_index import record
from test_episode_picker import library_with


def everything(entry):
    return True


class Shelf(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def library(self, episodes):
        library = library_with(self.root, episodes, previews={})
        library.game_id = 'shs'
        return library

    def titled(self, *titles):
        return self.library([record(n, 900, n, title, variant='hd') for n, title in enumerate(titles, 1)])

    def after(self, library, title, keep=everything, **options):
        ended = next(r for r in library.episodes if r['titles'][0] == title)
        found = next_episode(library, ended, keep, **options)
        return found and found['titles'][0]


class ReadingOrderTests(Shelf):
    def test_every_offered_episode_of_the_whole_order_is_reached_once(self):
        library = self.titled(*READING_ORDER)
        found = order(library, everything)
        titles = [r['titles'][0] for r in found.records]
        whole = {place or story[0]: story for story, place in READ_THROUGH.items()}
        moved = {t for story in READ_THROUGH for t in story} - set(whole)
        self.assertEqual(titles, [t for one in READING_ORDER if one not in moved for t in whole.get(one, (one,))])
        offered = [t for t in titles if t not in VOTE_PACKAGES]
        self.assertEqual({r['titles'][0] for r in found.records if r['id'] in found.offered}, set(offered))
        reached, seen = [offered[0]], {offered[0]}
        while (title := self.after(library, reached[-1])) is not None:
            self.assertNotIn(title, seen)
            seen.add(title)
            reached.append(title)
        self.assertEqual(reached, offered)

    def test_the_football_episodes_lead_to_each_other_and_the_main_stories_pass_over_them(self):
        # (one story of its own, though the order has its parts by date; owner, 2026-12-30)
        self.assertEqual(set(FOOTBALL), {t for t, (era, _) in STORYLINES.items() if era == 'Football'})
        library = self.titled(*READING_ORDER)
        for one, other in zip(FOOTBALL, FOOTBALL[1:]):
            self.assertEqual(self.after(library, one), other)
        last = FOOTBALL[-1]
        self.assertEqual(self.after(library, last), '01: Summer Fling')
        done = {r['id'] for r in library.episodes if r['titles'][0] in (*FOOTBALL, '01: Summer Fling', '02: As Time Goes By')}
        self.assertEqual(self.after(library, last, finished=done), '01: Making Some Dough')     # (back to where they were)
        self.assertEqual(self.after(library, FOOTBALL[0], finished=done), FOOTBALL[1])          # (played again: as any other)
        self.assertEqual(self.after(library, "25: Tom Prince's Carol"), "26: New Year's Kiss")
        self.assertEqual(self.after(library, "69: Wilson High's Demise"), '70: The New Regime')
        # A library without them all: the last it has leads back, and Football Star alone goes on as it did.
        library = self.titled('Football Star', '01: Summer Fling', 'Football: Halloween', '50: Surviving Pet Society')
        self.assertEqual(self.after(library, 'Football Star'), 'Football: Halloween')
        self.assertEqual(self.after(library, 'Football: Halloween'), '01: Summer Fling')
        library = self.titled('Football Star', '01: Summer Fling')
        done = {r['id'] for r in library.episodes}
        self.assertEqual(self.after(library, 'Football Star', finished=done), '01: Summer Fling')

    def test_magic_school_and_battle_of_the_schools_are_read_through_too(self):
        library = self.titled(*READING_ORDER)
        chain = lambda library, title, count: [title := self.after(library, title) for _ in range(count)]
        self.assertEqual(chain(library, '8: A Clash of Queens', 7), [*MAGIC_SCHOOL, '1: Troublemakers'])
        self.assertEqual(self.after(library, "4: Paige's Thanksgiving Party"), '5: The Snow Ball, Part 1')    # (no season broken off)
        self.assertEqual(chain(library, '4: Prom', 7), [*BATTLE_OF_THE_SCHOOLS, 'Series Finale'])
        for one, other in (('7: A Fallon Family Christmas', '8: Holiday Special'),
                           ('College Scavenger Hunt', '1: The Tutors')):
            self.assertEqual(self.after(library, one), other)
        self.assertIsNone(self.after(library, 'Series Finale'))
        done = {r['id'] for r in library.episodes if r['titles'][0] in (*MAGIC_SCHOOL, '1: Troublemakers')}
        self.assertEqual(self.after(library, MAGIC_SCHOOL[-1], finished=done), '2: Dog Days')
        # Packs not split: the books alone, their side stories inside the episodes they came with. No vote ticket either way.
        apart = ('The Christmas Curse', 'Magic School Homecoming')
        library = self.titled(*(t for t in READING_ORDER if t not in apart), 'Story Vote Ticket')
        self.assertEqual(chain(library, 'Magic School: Book 1', 4),
                         [f'Magic School: Book {n}' for n in (2, 3, 4)] + ['1: Troublemakers'])
        # The place holds without Book 3, and for a book alone.
        library = self.titled("4: Paige's Thanksgiving Party", 'Magic School: Book 1', '8: A Clash of Queens', '1: Troublemakers')
        self.assertEqual(chain(library, "4: Paige's Thanksgiving Party", 3), ['8: A Clash of Queens', 'Magic School: Book 1', '1: Troublemakers'])

    def test_the_story_vote_ticket_is_a_ballot_too(self):
        library = self.titled('The Super New Girl 2', 'Story Vote Ticket', '5: The Spartan Games, Part 3')
        self.assertEqual(self.after(library, 'The Super New Girl 2'), '5: The Spartan Games, Part 3')
        self.assertEqual(self.after(library, 'Story Vote Ticket'), '5: The Spartan Games, Part 3')

    def test_an_episode_not_in_the_library_is_passed_over(self):
        library = self.titled('01: Making Some Dough', '03: Assembling the Team')
        self.assertEqual(self.after(library, '01: Making Some Dough'), '03: Assembling the Team')
        self.assertIsNone(self.after(library, '03: Assembling the Team'))

    def test_the_next_is_offered_even_if_it_was_finished_before(self):
        library = self.titled('01: Making Some Dough', '02: A Float Is Born', '03: Assembling the Team')
        done = {r['id'] for r in library.episodes}
        self.assertEqual(self.after(library, '01: Making Some Dough', finished=done), '02: A Float Is Born')

    def test_a_vote_package_is_never_offered_and_leads_to_the_first_not_finished(self):
        at = READING_ORDER.index('Sam Small Vote Package')
        later = [t for t in READING_ORDER[at:] if t not in VOTE_PACKAGES][:2]
        library = self.titled(READING_ORDER[at - 1], 'Sam Small Vote Package', *later)
        self.assertEqual(self.after(library, READING_ORDER[at - 1]), later[0])
        self.assertEqual(self.after(library, 'Sam Small Vote Package'), later[0])
        done = {r['id'] for r in library.episodes if r['titles'][0] == later[0]}
        self.assertEqual(self.after(library, 'Sam Small Vote Package', finished=done), later[1])

    def test_every_set_sold_again_leads_past_its_own_episodes(self):
        library = self.titled(*READING_ORDER, *sorted(REDUNDANT_BUNDLES))
        for title in REDUNDANT_BUNDLES:
            with self.subTest(title=title):
                self.assertIsNotNone(self.after(library, title))
        self.assertEqual(self.after(library, 'Set 9: Colt, Reformed'), "1: 300's A Crowd")
        # (by its season's end, so too where the library holds only later episodes)
        later = self.titled("1: 300's A Crowd", 'Set 9: Colt, Reformed')
        self.assertEqual(self.after(later, 'Set 9: Colt, Reformed'), "1: 300's A Crowd")
        self.assertIsNone(self.after(later, "1: 300's A Crowd"))

    def test_a_pack_passes_over_its_own_stories_and_a_set_held_apart_is_passed_over(self):
        from exp_runtime.pack_split import PACKS
        name = 'Troublemakers_Season_2.exp'
        chapters = [record(10 + n, *story.key, story.title, variant='hd') for n, story in enumerate(PACKS[name].stories)]
        whole = record(1, 2001, 22000, 'Troublemakers 2: Holiday Hearts', variant='hd', name=name)
        after = record(3, 2201, 10, '1: The Date', variant='hd')
        library = self.library([whole, *chapters, after])
        self.assertEqual(self.after(library, whole['titles'][0]), '1: The Date')
        self.assertEqual(self.after(library, '6: Christmas Stories'), '1: The Date')
        library = self.library([whole, *chapters[:-1], after])                          # (one only the set has)
        self.assertEqual(self.after(library, '5: Getaway'), whole['titles'][0])

    def test_a_set_before_its_stories_leads_past_them(self):
        from exp_runtime.pack_split import PACKS
        name = 'Troublemakers_Season_3.exp'
        story = PACKS[name].stories[0]
        library = self.library([record(1, 2001, 24000, 'Troublemakers 3: Secrets Exposed', variant='hd', name=name),
                                record(2, *story.key, story.title, variant='hd'),
                                record(3, 900, 1, '1: The Kimi Dates', variant='hd')])
        self.assertEqual(self.after(library, 'Troublemakers 3: Secrets Exposed'), '1: The Kimi Dates')
        self.assertEqual(self.after(library, story.title), '1: The Kimi Dates')

    def test_one_with_no_place_has_no_next(self):
        library = self.titled('01: Making Some Dough', '02: A Float Is Born')
        stray = dict(record(9, 40000, 1, 'My Own Story', variant='hd'), created=True)
        self.assertIsNone(next_episode(library, stray, everything))


class AddonOrderTests(Shelf):
    @staticmethod
    def view(sub, pack):
        return dict(sub=sub, packs={pack})

    def test_an_untagged_story_of_an_add_on_game_is_followed_by_its_list(self):
        # (audit NEW-4: Book 1's last part, filed under User Created for want of a tag, offered nothing)
        library = self.library([dict(record(n, 32000, n, f'Part {n}', variant='hd'), category=up_next.USER_CREATED_LABEL) for n in (1, 2)])
        with patch.object(up_next, 'next_part', return_value=None):
            self.assertEqual(self.after(library, 'Part 1', view=self.view('novels', 32000)), 'Part 2')
            self.assertIsNone(self.after(library, 'Part 1'))                # (in SHS's own lists: a Creator story's series only)

    def test_high_school_story_offers_three_of_its_lists_in_story_order(self):
        # (the add-on's own table's shape: its lists, and each episode's list, place in it and place in the story)
        labels = ('Main Story', 'Side Stories', 'Dates', 'Guest Stories', 'Events', 'Clique Stories', 'Extras')
        table = dict(labels=labels, story_order='Story Order',
                     episodes={n: ((n * 3) % 7, n, n) for n in range(1, 40)})
        patcher = patch.object(game_chooser, 'episode_groups', lambda game, packs: {31650: table})
        patcher.start()
        self.addCleanup(patcher.stop)
        library = self.library([record(n, 31650, n, f'Story {n}', variant='hd') for n in table['episodes']])
        view = self.view('hss', 31650)
        found = order(library, everything, view)
        lists = {r['id']: labels[table['episodes'][r['episode_id']][0]] for r in library.episodes}
        self.assertEqual({lists[i] for i in found.offered}, {'Main Story', 'Side Stories', 'Guest Stories'})
        self.assertEqual({lists[r['id']] for r in found.records}, set(labels) - {'Extras'})
        event = next(r for r in found.records if lists[r['id']] == 'Events')
        offered = next_episode(library, event, everything, view=view)
        self.assertIn(offered['id'], found.offered)
        done = frozenset({offered['id']})
        self.assertNotEqual(next_episode(library, event, everything, view=view, finished=done)['id'], offered['id'])
        extra = next(r for r in library.episodes if lists[r['id']] == 'Extras')
        self.assertIsNone(next_episode(library, extra, everything, view=view))

    def test_two_games_never_have_it(self):
        library = self.library([record(1, 1, 1, 'One'), record(2, 1, 2, 'Two')])
        for sub in ('shw', 'x360'):
            self.assertIsNone(next_episode(library, library.episodes[0], everything, view=self.view(sub, 1)))

    def test_new_rules_quiz_game_and_demos(self):
        library = self.library([record(n, 31300, n, title, variant='hd') for n, title in (
            (1, 'One'), (23, 'Train That Brain!'), (24, 'Three'), (48, 'Demos'), (100, 'Lite'))])
        view = self.view('nr', 31300)
        found = order(library, everything, view)
        numbers = {r['id']: r['episode_id'] for r in library.episodes}
        self.assertEqual(sorted(numbers[i] for i in found.offered), [1, 24])
        self.assertEqual(sorted(numbers[r['id']] for r in found.records), [1, 23, 24])
        for lone in ('Demos', 'Lite'):
            self.assertIsNone(self.after(library, lone, view=view))


class PictureTests(Shelf):
    def test_the_middle_of_the_scene_behind_the_card(self):
        scene = pygame.Surface((40, 80), pygame.SRCALPHA)
        scene.fill((10, 200, 30, 255))
        scene.fill((200, 0, 0, 255), (0, 0, 40, 20))            # (above the square the row shows)
        session = SimpleNamespace(vm=SimpleNamespace(step_hook=None), resources='resources',
                                  engine=SimpleNamespace(panel=SimpleNamespace(background_id=5)),
                                  pending=SimpleNamespace(name='presentation', details={'asset_id': 7}))
        asked = []
        library = SimpleNamespace(open_episode=lambda key: key)
        with patch('exp_runtime.runtime.Session', lambda *a, **k: session), \
                patch('exp_runtime.episode_thumbnails.run_to_title_card', lambda s: True), \
                patch.object(up_next, 'decoded', lambda resources, asset: asked.append(asset) or scene):
            picture = up_next.title_card_picture(library, {'id': 'a'})
            session.pending.name = 'dialogue'                   # (an episode that opens on a conversation: its scene)
            up_next.title_card_picture(library, {'id': 'a'})
        self.assertEqual(asked, [7, 5])
        self.assertEqual(picture.get_size(), (up_next.PICTURE_POINTS * S,) * 2)
        self.assertEqual(tuple(picture.get_at((2, 2)))[:3], (10, 200, 30))

    def test_an_episode_that_cannot_be_read_costs_only_the_picture(self):
        def fail(key):
            raise OSError('gone')
        offer = UpNext(SimpleNamespace(open_episode=fail), {'id': 'a'}, 'Next')
        with self.assertLogs(level='WARNING'):
            offer.start()
            deadline = time.monotonic() + 10
            while not offer.settled and time.monotonic() < deadline:
                time.sleep(.01)
        self.assertTrue(offer.settled)
        offer.draw_picture(pygame.Surface((400, 400)), pygame.Rect(0, 0, 216, 216))


class WindowTests(Shelf):
    def setUp(self):
        super().setUp()
        from exp_runtime.desktop_hd_menu import HdMenuWindows
        from exp_runtime.menu_engine import BACK, MenuEngineData
        from test_hd_menus import FakeLibrary, NO, engine_data
        actions = [(6, (0xff, 0xff), [(BACK, 0xffff)]), (7, (0xff, 0xff), [(BACK, 0xffff)]), (0, (1, 0xff), [(BACK, 0xffff)])]
        self.windows = HdMenuWindows(FakeLibrary(), MenuEngineData(engine_data([(1, NO, 7, (0, 1, 2))] * 2, actions)), None)
        self.windows.END_MENU, self.windows.MISS_MENU = 1, 0
        self.addCleanup(menu_text.set_size, 'normal')

    def offer(self, title='Party Fowl', saved=False):
        self.windows.up_next = UpNext(None, {'id': 'a'}, title, saved)

    def test_the_row_comes_first_taller_and_only_with_an_offer(self):
        plain = self.windows.layout(0)
        self.offer()
        shown = self.windows.layout(0)
        self.assertEqual(shown['items'][1:], plain['items'])
        first, second = shown['rows'][:2]
        self.assertEqual((first.kind, first.lines, first.height), ('up_next', ['Party Fowl'], up_next.PICTURE_POINTS + 28))
        self.assertEqual(second.top, first.top + first.height)
        self.assertEqual(shown['total'], plain['total'] + first.height)
        self.assertEqual(self.windows.item_label(first.action, None), 'Up Next: Party Fowl')

    def test_a_saved_game_says_continue(self):
        self.offer(saved=True)
        self.assertEqual(self.windows.item_label(self.windows.items(0)[0], None), 'Up Next: Continue: Party Fowl')

    def test_a_long_title_at_the_largest_size_keeps_inside_its_row(self):
        from exp_runtime.desktop_hd_menu import BODY_PITCH
        menu_text.set_size('extra_large')
        self.offer('The Very Long Title of an Episode About a Dance That Never Seems to Come to Its End at All')
        shown = self.windows.layout(0)
        row = shown['rows'][0]
        with menu_text.at(shown['scale']):
            self.assertGreaterEqual(row.height, menu_text.px(BODY_PITCH) * (len(row.lines) + 1))
        self.assertLessEqual(shown['total'], 1024)

    def test_a_skins_list_gives_it_a_taller_row_first(self):
        from exp_runtime.desktop_skin_windows import StorySkinWindows
        from exp_runtime.menu_engine import NO_STRING
        drawn = []
        ui = SimpleNamespace(row_edges=lambda height, s: (6 * S, 8 * S), ROW_TEXT=(255,) * 3, ROW_LIT_TEXT=(250,) * 3,
                             font=lambda px: pygame.font.Font(None, 20),
                             text=lambda layer, line, px, color, **k: drawn.append((line, color)))
        pause = SimpleNamespace(
            ui=ui, SKIN_ROW_GAP=4, SKIN_ART=.9, SKIN_TEXT=.9, LIST_ROOM=530, row_gold=lambda: (1, 2, 3),
            row_height=lambda count, room: 88, panel=lambda layer, top, bottom, title: top + 100,
            label_lines=lambda label, px, room: ([label], 30), rows_body=lambda *a, **k: None,
            row=lambda layer, top, label, **k: drawn.append((label, top)))
        pygame.font.init()
        windows = object.__new__(type('Windows', (StorySkinWindows, type(self.windows)), {}))
        windows.__dict__.update(self.windows.__dict__)
        self.offer()
        windows.up_next = self.windows.up_next
        windows.list_menu = lambda: pause
        menu = SimpleNamespace(id=0, title=1, message=NO_STRING)
        windows.data = SimpleNamespace(menu=lambda number: menu, items=self.windows.data.items)
        rows = windows.items(0)[:3]
        with patch.object(windows, 'items', lambda menu_id: rows, create=True):
            windows.draw_list(pygame.Surface((768 * S, 1024 * S)), 0, None, ('item', rows[0].id))
        first, second, third = (rect for rect, _ in windows.hits)
        self.assertEqual(first.height, up_next.PICTURE_POINTS + 28 + 4 + 14)          # (the picture, the gap, the rim)
        self.assertEqual((second.y, second.height, third.y), (first.bottom, 88, second.bottom))
        self.assertEqual(drawn[:2], [('Up Next', (1, 2, 3)), ('Party Fowl', (250,) * 3)])

    def test_its_action_is_found_by_the_menu_engine(self):
        self.offer()
        row = self.windows.items(0)[0]
        self.assertIs(self.windows.data.action(row.id), row)
        self.assertEqual([number for _, number in row.steps], [UP_NEXT_ACTION])


class ApplicationTests(Shelf):
    def app(self, **values):
        library = self.titled('01: Making Some Dough', '02: A Float Is Born')
        first, second = library.episodes
        windows = SimpleNamespace(up_next=None)
        return SimpleNamespace(**{**dict(
            state=SimpleNamespace(up_next=True, title_language='en'), library=library, end_record=first['id'], game_view=None,
            episode_filter=lambda: everything, finished_ids=lambda: set(), saved=set(), shell=SimpleNamespace(windows=windows)),
            **values}), second, windows

    def test_the_offer_and_its_switch(self):
        app, second, windows = self.app()
        Application.offer_up_next(app)
        self.assertEqual((windows.up_next.record, windows.up_next.title, windows.up_next.saved),
                         (second, 'A Float Is Born', False))
        app, second, windows = self.app()
        app.saved = {second['id']}
        Application.offer_up_next(app)
        self.assertEqual(windows.up_next.caption, 'Up Next: Continue')
        app, second, windows = self.app()
        app.state.up_next = False
        Application.offer_up_next(app)
        self.assertIsNone(windows.up_next)

    def test_a_list_that_cannot_be_made_leaves_the_window_as_it_was(self):
        def fail():
            raise ValueError('bad')
        app, _, windows = self.app(episode_filter=fail)
        with self.assertLogs(level='ERROR'):
            Application.offer_up_next(app)
        self.assertIsNone(windows.up_next)

    def test_picking_it_starts_the_episode_or_goes_on_from_its_save(self):
        entered = []
        app = SimpleNamespace(game='ended', selected='first', enter_episode=lambda **options: entered.append(options))
        Application.leave_end_menu(app, up_next=UpNext(None, {'id': 'next'}, 'Next'))
        self.assertEqual((app.game, app.selected, entered), (None, 'next', [dict(resume=False, paused=False)]))
        Application.leave_end_menu(app, up_next=UpNext(None, {'id': 'next'}, 'Next', saved=True))
        self.assertEqual(entered[1], dict(resume=True, paused=True))

    def test_the_switch_is_kept_and_shared(self):
        from test_shared_settings import library
        shelf = library(self.root, 'shs')
        state = MenuState(shelf)
        self.assertTrue(state.up_next)
        state.up_next = False
        state.persist()
        self.assertFalse(MenuState(shelf).up_next)
        self.assertIs(SHARED_PREFERENCES['up_next'], bool)
        from exp_runtime.desktop_pause_hd import OPTION_PAGE_KEYS, SWITCH_LABELS
        self.assertIn('up_next', OPTION_PAGE_KEYS['reading'])
        self.assertEqual(SWITCH_LABELS['up_next'], 'Up Next')


class NoPictureTests(unittest.TestCase):
    def test_an_episode_without_a_picture_gets_a_play_mark(self):
        from exp_runtime.desktop_hd_menu import HdMenuWindows
        side = up_next.PICTURE_POINTS * S

        def middle(result, done=True):
            row = UpNext(None, {}, 'Part 2')
            row._job = SimpleNamespace(done=lambda: done, result=lambda: result)
            layer = pygame.Surface((side, side))
            HdMenuWindows.draw_up_next_picture(SimpleNamespace(up_next=row), layer, 0, up_next.PICTURE_POINTS / 2, (0, 90, 200))
            return tuple(layer.get_at((side // 2, side // 2)))[:3]
        self.assertEqual(middle(None), (0, 90, 200))
        self.assertEqual(middle(None, done=False), (0, 0, 0))               # (still being made: the edge alone)


if __name__ == '__main__':
    unittest.main()
