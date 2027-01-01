import os
os.environ['SDL_VIDEODRIVER'] = os.environ['SDL_AUDIODRIVER'] = 'dummy'       # (before pygame: no window opens, wherever this runs)
import collections
import tempfile
import unittest

import pygame

from exp_runtime.desktop_episode_list_hd import (BLUE_HEADER, HEADER_HEIGHT, ORANGE_HEADER, PANEL_BOTTOM,
                                                  PANEL_RADIUS, PANEL_TOP, ROW_HEIGHT, ROW_WHITE, S, TITLE_HEIGHT,
                                                  HdEpisodeList)
from exp_runtime.episode_catalog import CatalogEntry, EpisodeCatalog
from exp_runtime.episode_picker import PickerModel
from test_episode_index import record
from test_episode_picker import library_with


def most_apart(one, other):
    """The widest step of any colour between two pictures of a size (numpy, which pygame.surfarray needs, isn't in CI)."""
    found = 0
    for brighter, darker in ((one, other), (other, one)):
        left = brighter.copy()
        left.blit(darker, (0, 0), special_flags=pygame.BLEND_RGB_SUB)
        found = max(found, max(pygame.image.tobytes(left, 'RGB')))
    return found


class ListTests(unittest.TestCase):
    def setUp(self):
        pygame.display.init()
        pygame.display.set_mode((1, 1))
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        records = []
        for season in (1, 2, 3):
            for episode in range(1, 4 if season == 1 else 2):
                records.append(record(season * 100 + episode, season * 100 + 1, season * 10 + episode,
                                      f'E{season}{episode}', variant='hd'))
        catalog = EpisodeCatalog(CatalogEntry(r['pack_id'], r['episode_id'], r['titles'][0], f'SEASON {r["pack_id"] // 100}', '', 'hd')
                                 for r in records)
        library = library_with(self.temporary.name, records, catalog, previews={})
        self.model = PickerModel(library)
        self.list = HdEpisodeList(library, self.model, lambda r: None)

    def test_every_row_starts_expanded_and_lists_every_episode_under_its_header(self):
        entries, total = self.list.entries()
        headers = [record for _, _, row, record in entries if record is None]
        self.assertEqual(len(headers), len(self.model.rows))
        episodes = [record for _, _, _, record in entries if record is not None]
        self.assertEqual({r['id'] for r in episodes}, {r['id'] for row in self.model.rows for r in row.episodes})
        self.assertGreater(total, 0)

    def test_collapsing_a_row_hides_its_episodes_but_keeps_its_header(self):
        key = self.model.rows[0].key
        self.list.expanded.discard(key)
        entries, _ = self.list.entries()
        shown = {row.key for _, _, row, record in entries if record is not None}
        self.assertNotIn(key, shown)
        headers = [row.key for _, _, row, record in entries if record is None]
        self.assertIn(key, headers)

    def test_the_layout_is_kept_and_the_visible_rows_found_as_a_walk_finds_them(self):
        # (All Episodes, owner 2026-12-09: rough on the g54 with 1,300 entries built a few times a frame)
        def walk(top, bottom):
            out, alternate = [], True
            for entry in self.list.entries()[0]:
                if entry[0] + entry[1] > top and entry[0] < bottom:
                    out.append((entry, alternate))
                if entry[3] is not None:
                    alternate = not alternate
            return out
        first = self.list.entries()
        self.assertIs(self.list.entries(), first)
        total = first[1]
        for top in range(0, total + 40, 7):
            for height in (1, ROW_HEIGHT, 3 * ROW_HEIGHT + 5):
                self.assertEqual(self.list.visible(top, top + height), walk(top, top + height), (top, height))
        self.list.expanded.discard(self.model.rows[1].key)           # (a fold: laid out afresh)
        self.assertIsNot(self.list.entries(), first)
        self.assertLess(self.list.entries()[1], total)
        self.assertEqual(self.list.visible(0, total), walk(0, total))

    def test_a_choice_lists_only_its_episodes_and_ticks_them_by_tap_and_key(self):
        from exp_runtime.desktop_episode_list_hd import CHOICE_ACT, EpisodeChoice
        first, *rest = [r for row in self.model.rows for r in row.episodes]
        allowed = {first['id'], rest[-1]['id']}
        self.list.choosing = EpisodeChoice('Delete Episodes', 'Delete', allowed)
        self.assertEqual(self.list.title_text(), 'Delete Episodes')
        entries, _ = self.list.entries()
        self.assertEqual({record['id'] for _, _, _, record in entries if record is not None}, allowed)
        self.assertEqual(sum(1 for *_, record in entries if record is None), 2)    # groups with nothing are left out
        rect = pygame.Rect(0, 0, 700, 72)
        self.list.hits = [(rect, ('pick', first['id']))]
        self.list.pointer_down(rect.center)
        self.assertIsNone(self.list.pointer_up(rect.center))                      # a tick, not an app command
        self.assertEqual(self.list.choosing.chosen, {first['id']})
        for key in (pygame.K_DOWN, pygame.K_DOWN, pygame.K_RETURN):               # highlight, the second row, tick
            self.assertIsNone(self.list.key(key))
        self.assertEqual(self.list.choosing.chosen, allowed)
        self.list.key(pygame.K_DOWN)                                               # past the last row: the verb
        self.assertTrue(self.list.act_focus)
        self.assertEqual(self.list.key(pygame.K_RETURN), CHOICE_ACT)
        self.list.choosing.chosen.clear()
        self.assertIsNone(self.list.key(pygame.K_RETURN))                          # nothing ticked: inert
        self.list.key(pygame.K_UP)
        self.assertFalse(self.list.act_focus)
        self.list.choosing.toggle('not offered')
        self.assertEqual(self.list.choosing.chosen, set())

    def test_mark_as_finished_starts_ticked_and_saves_with_none_ticked(self):
        """Owner, 2026-11-21: the finished episodes start ticked, and Save also clears the last one."""
        from exp_runtime.desktop_episode_list_hd import CHOICE_ACT, EpisodeChoice
        first, *rest = [r for row in self.model.rows for r in row.episodes]
        allowed = {first['id'], rest[-1]['id']}
        self.list.choosing = EpisodeChoice('Mark as Finished', 'Save', allowed, chosen={first['id'], 'not listed'},
                                           act_when_empty=True)
        self.assertEqual(self.list.choosing.chosen, {first['id']})
        self.list.choosing.toggle(first['id'])
        self.assertTrue(self.list.choosing.can_act())
        self.list.act_focus = True
        self.assertEqual(self.list.key(pygame.K_RETURN), CHOICE_ACT)

    def test_a_scroll_puts_back_kept_rows_exactly_as_drawing_them_again(self):
        # (g54, 2026-12-10: every visible row drawn again each scrolling frame was ~10 ms of All Episodes' frame)
        records = [record(500 + n, 501 + n // 6, 40 + n, f'Long list {n}', variant='hd') for n in range(40)]
        catalog = EpisodeCatalog(CatalogEntry(r['pack_id'], r['episode_id'], r['titles'][0], f'SEASON {r["pack_id"]}',
                                              '', 'hd') for r in records)
        library = library_with(self.temporary.name + '/long', records, catalog, previews={})
        model = PickerModel(library)
        kept, fresh = (HdEpisodeList(library, model, lambda r: None) for _ in range(2))
        fresh.row_store = lambda key: None
        for picker in (kept, fresh):
            picker.strings = lambda: collections.defaultdict(str)     # (no HD string bank here)
        kept.saved = fresh.saved = {records[3]['id']}
        kept.finished = fresh.finished = {records[7]['id']}
        for scroll in (0, 37, 140, 141, 400, 140, 0, 900, 37):
            for picker in (kept, fresh):
                picker.scroll_y = scroll
                picker.clamp()
            a, b = kept.draw(backdrop=False).copy(), fresh.draw(backdrop=False).copy()
            self.assertEqual(kept.scroll_y, fresh.scroll_y)
            self.assertEqual(pygame.image.tobytes(a, 'RGBA'), pygame.image.tobytes(b, 'RGBA'), scroll)
            self.assertEqual([(tuple(rect), command) for rect, command in kept.hits],
                             [(tuple(rect), command) for rect, command in fresh.hits], scroll)
        self.assertTrue(kept._row_store[1])
        kept.finished = {records[3]['id']}                  # (what a row shows changed: drawn afresh)
        fresh.finished = {records[3]['id']}
        kept.scroll_y = fresh.scroll_y = 0
        self.assertEqual(pygame.image.tobytes(kept.draw(backdrop=False), 'RGBA'),
                         pygame.image.tobytes(fresh.draw(backdrop=False), 'RGBA'))

    def test_a_list_at_rest_is_drawn_right_on_the_choosers_backdrop(self):
        # (All Episodes on the g54, 2026-12-30: a clear layer blended over the backdrop was a third of a frame)
        from types import SimpleNamespace
        from unittest.mock import patch
        from exp_runtime.desktop_app_hd import AppScreens
        clock, looks = [100.], []
        with patch('exp_runtime.desktop_app_hd.time.monotonic', lambda: clock[0]):
            for flat in (True, False):
                clock[0] = 100.
                screens, shown, laid = AppScreens(), [], []
                screens.choice = SimpleNamespace(picker=HdEpisodeList(self.list.model.library, self.list.model, lambda r: None))
                screens.choice.picker.strings = lambda: collections.defaultdict(str)
                screens.draw_games = lambda app, layer: None
                if not flat:
                    screens.lies_flat = lambda screen: False
                app = SimpleNamespace(screen='games', pressed=None, busy=False, message='', update_prompt=None)
                for app.screen, passed in (('games', 1.), ('choice', .05), ('choice', 1.), ('choice', .1), ('choice', .1),
                                           ('games', .05), ('games', 1.), ('games', .1)):
                    shown.append(screens.draw(app).convert(24))
                    laid.append(screens.flat is not None)
                    clock[0] += passed
                looks.append(shown)
                self.assertEqual(laid, [False] * 4 + [flat] + [False] * 3)
        for n, (one, other) in enumerate(zip(*looks)):
            self.assertLessEqual(most_apart(one, other), 4, n)              # (blended in one step or in two)
        self.assertEqual(most_apart(looks[0][5], looks[1][5]), 0)           # sliding out: the kiwi stays put behind it

    def test_the_list_under_an_open_card_is_kept_until_it_changes(self):
        # (An episode's mini-games scrolling over it: 23 ms a frame on the g54, 2026-12-30)
        from unittest.mock import patch
        for flat in (False, True):
            picker, clock = HdEpisodeList(self.list.model.library, self.list.model, lambda r: None), [1000]
            picker.strings = lambda: collections.defaultdict(str)
            menu = pygame.Surface(picker.canvas.get_size())
            picker.backdrop = picker.plain_backdrop = lambda *height: menu
            if flat:
                picker.under = pygame.Surface(picker.canvas.get_size())
                picker.under.fill((30, 60, 90))
            shade = [10]
            picker.draw_message = lambda layer: (layer.fill((250, 250, 250), (100, 100, 60, shade[0])),
                                                 picker.hits.append((pygame.Rect(1, 2, 3, 4), ('dismiss',))))
            with patch('exp_runtime.desktop_episode_picker.pygame.time.get_ticks', lambda: clock[0]), \
                    patch.object(picker, 'title_text', wraps=picker.title_text) as whole:
                def frame():
                    clock[0] += 16
                    count = whole.call_count
                    layer = picker.draw(backdrop=not flat)
                    return pygame.image.tobytes(layer, 'RGB'), whole.call_count > count, list(picker.hits)
                picker.alert = ('A Story', 'Words')
                frame()
                clock[0] += 1000
                opened = frame()
                frame()
                kept = frame()
                self.assertEqual((opened[1], kept[1]), (True, False), flat)
                self.assertEqual((kept[0], kept[2]), (opened[0], opened[2]), flat)
                shade[0] = 60                                       # (the card itself moves on, over the kept list)
                moved = frame()
                self.assertFalse(moved[1])
                self.assertNotEqual(moved[0], kept[0])
                with patch.object(type(self.model), 'counted', 99):
                    self.assertTrue(frame()[1])                     # (a read count came in: its row's percentage)
                picker.alert = None
                self.assertTrue(frame()[1])
                self.assertIsNone(picker._held)

    def test_a_header_tap_toggles_its_row_and_is_never_forwarded_as_an_app_command(self):
        key = self.model.rows[0].key
        rect = pygame.Rect(0, 0, 700, 52)
        self.list.hits = [(rect, ('toggle', key))]
        self.list.pointer_down(rect.center)
        self.assertIsNone(self.list.pointer_up(rect.center))
        self.assertNotIn(key, self.list.expanded)
        self.list.hits = [(rect, ('toggle', key))]
        self.list.pointer_down(rect.center)
        self.assertIsNone(self.list.pointer_up(rect.center))
        self.assertIn(key, self.list.expanded)

    def test_a_row_tap_is_a_normal_tile_command_not_swallowed_like_a_toggle(self):
        episode_id = self.model.rows[0].episodes[0]['id']
        rect = pygame.Rect(0, 60, 700, 64)
        self.list.hits = [(rect, ('tile', episode_id))]
        self.list.pointer_down(rect.center)
        self.assertEqual(self.list.pointer_up(rect.center), ('tile', episode_id))

    def test_reveal_scrolls_a_far_down_episode_into_view_above_the_footer(self):
        last_row = self.model.rows[-1]
        last_episode = last_row.episodes[-1]['id']
        self.list.reveal(last_episode)
        entries, _ = self.list.entries()
        top, height = next((top, height) for top, height, _, record in entries
                           if record is not None and record['id'] == last_episode)
        self.assertGreaterEqual(top - self.list.scroll_y, 0)
        self.assertLessEqual(top + height - self.list.scroll_y, self.list.list_height())

    def test_reveal_does_nothing_for_an_episode_hidden_in_a_collapsed_row(self):
        key = self.model.rows[0].key
        episode_id = self.model.rows[0].episodes[0]['id']
        self.list.expanded.discard(key)
        self.list.scroll_y = 123
        self.list.reveal(episode_id)
        self.assertEqual(self.list.scroll_y, 123)          # no matching visible entry, so nothing moves

    def test_keys_move_between_visible_episodes_in_order_and_enter_opens(self):
        episodes = [r for row in self.model.rows for r in row.episodes]
        self.assertIsNone(self.list.key(pygame.K_DOWN))          # first press only shows the focus
        self.assertEqual(self.list.selected, episodes[0]['id'])
        self.list.key(pygame.K_DOWN)
        self.assertEqual(self.list.selected, episodes[1]['id'])
        self.list.key(pygame.K_UP)
        self.assertEqual(self.list.selected, episodes[0]['id'])
        self.assertEqual(self.list.key(pygame.K_RETURN), ('tile', episodes[0]['id']))

    def test_keys_skip_episodes_in_a_collapsed_row(self):
        first_key = self.model.rows[0].key
        self.list.expanded.discard(first_key)
        self.list.key(pygame.K_DOWN)
        self.assertNotIn(self.list.selected, {r['id'] for r in self.model.rows[0].episodes})

    def test_content_height_shrinks_when_every_row_collapses(self):
        expanded_height = self.list.content_height()
        self.list.expanded = set()
        self.assertLess(self.list.content_height(), expanded_height)
        self.assertEqual(self.list.content_height(), len(self.model.rows) * HEADER_HEIGHT)   # all collapsed

    def test_row_at_reports_no_row_so_a_drag_is_always_vertical(self):
        self.assertIsNone(self.list.row_at((100, 100)))

    def test_list_height_matches_the_clip_rect_draw_actually_uses(self):
        # `list_height()` (the scroll-clamping math's idea of the visible area) used to overstate the rect
        # `draw()` actually clips rows to by 24px -- the 2px gap under the title divider, plus `PANEL_RADIUS`
        # inset from the panel's own rounded bottom corners, that the clip rect is built with but this method
        # left out. Recomputed independently here (not via `draw()`, which now shares this same method and so
        # could no longer disagree with it even if the formula regressed) to pin the actual pixel figure down.
        divider_y = PANEL_TOP + TITLE_HEIGHT
        expected = PANEL_BOTTOM - divider_y - 2 - PANEL_RADIUS
        self.assertEqual(self.list.list_height(), expected)

    def test_a_subtitle_adds_a_second_duller_line_below_the_title(self):
        record_ = self.model.rows[0].episodes[0]
        rect = pygame.Rect(0, 0, 400, ROW_HEIGHT)

        def painted_lower_third(subtitle):
            layer = pygame.Surface((rect.width * S, rect.height * S))
            layer.fill(ROW_WHITE)
            self.list.model.subtitle = lambda record: subtitle
            self.list.draw_row(layer, record_, rect, True)
            lower = pygame.Rect(18 * S, (rect.height * 2 // 3) * S, 200 * S, (rect.height // 3 - 4) * S)
            return sum(1 for x in range(lower.x, lower.right) for y in range(lower.y, lower.bottom)
                      if layer.get_at((x, y))[:3] != ROW_WHITE)

        self.assertEqual(painted_lower_third(None), 0)                      # single-line title stays centered
        self.assertGreater(painted_lower_third('A Category - Airdate: 01/01/2010'), 0)

    def test_only_the_mega_packs_header_is_orange_the_rest_are_blue(self):
        # `PickerModel.mega_label` keeps whatever raw string it was constructed with (here the APK's own all-caps
        # string), but `episode_index.build_rows()` title-cases every row's own label before storing it -- so an
        # exact `==` between the two never matched, even for the real Mega Packs row, and every header drew blue.
        mega = dict(record(900, 900, 1, 'Mega Ep', variant='hd'), apk_member='fake_bundled.exp')
        catalog = EpisodeCatalog(CatalogEntry(r['pack_id'], r['episode_id'], r['titles'][0],
                                              f'SEASON {r["pack_id"] // 100}', '', 'hd')
                                 for r in self.model.records)
        library = library_with(self.temporary.name, list(self.model.records) + [mega], catalog, previews={})
        model = PickerModel(library, mega_label='MEGA PACKS')
        episode_list = HdEpisodeList(library, model, lambda r: None)
        mega_row = next(row for row in model.rows if row.title.casefold() == 'mega packs')
        other_row = next(row for row in model.rows if row.title.casefold() != 'mega packs')
        layer = pygame.Surface((HEADER_HEIGHT * 10, HEADER_HEIGHT * 4))
        rect = pygame.Rect(0, 0, HEADER_HEIGHT * 10, HEADER_HEIGHT)
        episode_list.draw_header(layer, mega_row, rect)
        self.assertEqual(layer.get_at((4, 4))[:3], ORANGE_HEADER)
        layer.fill((0, 0, 0))
        episode_list.draw_header(layer, other_row, rect)
        self.assertEqual(layer.get_at((4, 4))[:3], BLUE_HEADER)


if __name__ == '__main__':
    unittest.main()
