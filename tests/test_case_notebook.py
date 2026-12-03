"""The journal as its game's notebook (desktop_case_notebook.py; owner, 2026-12-02, V120_PLAN.md I3): the notes on its
pages, opened at the newest; the whole book where the frame is no taller than 2:3, a page at a time in a taller one (twice
the text); the corners turn, anything else closes. Authored pictures only."""
import io
import json
import os
import unittest

os.environ.setdefault('SDL_VIDEODRIVER', 'dummy')

from exp_runtime import graphics as pygame
from exp_runtime.desktop_case_notebook import CaseNotebook, blocks, paginate

SPEC = 29300


def png(size, colour):
    surface = pygame.Surface(size, pygame.SRCALPHA)
    surface.fill(colour)
    out = io.BytesIO()
    pygame.image.save(surface, out, 'notebook.png')
    return out.getvalue()


class Library:
    """An add-on's notebook: the spec and its authored pictures (no fonts: the default font stands in)."""
    def __init__(self, with_spec=True):
        self.resources = {}
        if with_spec:
            pictures = {'book': [29301, 683, 510], 'btn_secondary_round': [29302, 35, 34],
                        'icn_arrow_left': [29303, 13, 25], 'icn_arrow_right': [29304, 13, 25], 'icn_close': [29305, 13, 14]}
            for name, (resource, w, h) in pictures.items():
                self.resources[resource] = png((w, h), (200, 30, 80, 255))
            self.resources[SPEC] = json.dumps({
                'version': 1, 'stage': [1066, 600], 'dim': 166, 'pictures': pictures, 'flip': 29306,
                'font': 29190, 'bold': 29191, 'text': {'size': 18, 'line': 23, 'colour': [33, 33, 33]},
                'pages': [[-265.5, 188.5, 230, 325], [35.5, 188.5, 230, 325]],
                'corners': [[-339, 0], [339, 0]], 'close': [336, 258], 'spine': 341.5}).encode()

    def addon_resource(self, addon, resource):
        return self.resources.get(resource)


def journal(parts=3, lines=20):
    return [(f'Part {p + 1}: The Case', '\n'.join(f'A note of part {p + 1}, number {n}.' for n in range(lines)))
            for p in range(parts)]


class NotebookTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.display.init()
        pygame.font.init()
        pygame.display.set_mode((8, 8))

    def opened(self, notes=None):
        played = []
        book = CaseNotebook(Library(), 'ch2', SPEC, notes if notes is not None else journal(), play=played.append)
        return book, played

    def test_the_notes_are_each_parts_title_then_its_lines(self):
        self.assertEqual(blocks([('Part 1: A', 'one\ntwo'), ('Part 2: B', 'three')]),
                         [('Part 1: A', True), ('one', False), ('two', False), ('', False), ('Part 2: B', True),
                          ('three', False)])
        font = pygame.font.Font(None, 18)
        pages = paginate([('word ' * 200, False)], {False: font, True: font}, 230, 14)
        self.assertGreater(len(pages), 1)
        self.assertTrue(all(len(page) <= 14 for page in pages))
        self.assertTrue(all(font.size(line)[0] <= 230 for page in pages for line, _ in page))

    def test_a_tall_frame_shows_a_page_at_a_time_twice_the_size(self):
        book, _ = self.opened()
        spread_scale, spread = book.layout(pygame.Rect(0, 0, 768, 1024))           # (3:4: the iPad's frame)
        self.assertFalse(book.single)
        single_scale, page = book.layout(pygame.Rect(0, 0, 432, 960))              # (9:20: a phone's)
        self.assertTrue(book.single)
        self.assertLess(page.width, page.height)                                    # (a page: taller than wide)
        self.assertGreater(single_scale / (432 * 0.94 / 683), 1.9)                  # (twice the whole book's size there)

    def test_it_opens_at_the_newest_and_turns_within_its_pages(self):
        book, played = self.opened()
        book.layout(pygame.Rect(0, 0, 768, 1024))
        last = len(book.pages) - 1
        self.assertGreaterEqual(last, 2)
        newest = book.newest()                                                      # (the page with Part 3's title)
        self.assertIn(('Part 3: The Case', True), book.pages[newest])
        self.assertFalse(any(bold for page in book.pages[newest + 1:] for _, bold in page))
        self.assertEqual(book.first(), newest - newest % 2)                         # (the spread where it begins)
        book.page = last
        self.assertFalse(book.turn(1))                                              # (nothing after the last)
        self.assertTrue(book.turn(-1))
        self.assertEqual(book.first(), last - last % 2 - 2)
        self.assertEqual(played, [29306])                                           # (a turn's page-flip sound)
        book.page = 0
        self.assertFalse(book.turn(-1))
        book.layout(pygame.Rect(0, 0, 432, 960))                                    # (single: one page a step)
        self.assertTrue(book.turn(1))
        self.assertEqual(book.first(), 1)

    def test_the_corners_turn_and_anything_else_closes(self):
        book, _ = self.opened()
        frame = pygame.Rect(0, 0, 1066, 800)
        scale, rect = book.layout(frame)
        book.page = 2
        places = book._places(scale, rect)
        self.assertTrue(book.tap(places['prev'].center, frame))
        self.assertEqual(book.first(), 0)
        self.assertTrue(book.tap(places['next'].center, frame))
        self.assertEqual(book.first(), 2)
        self.assertFalse(book.tap(places['close'].center, frame))
        self.assertFalse(book.tap((5, 5), frame))                                    # (outside the book)
        self.assertEqual(book.hit(rect.center, frame), None)                         # (the page itself closes too)

    def test_the_release_of_the_press_that_opened_it_is_not_a_tap(self):
        # (owner's g54 review, 2026-12-03: the pause menu's row opens it on the press, whose release closed it at once)
        from exp_runtime.desktop import Desktop
        book, _ = self.opened()
        desktop = Desktop.__new__(Desktop)
        desktop.notebook, desktop.bg_viewport = book, pygame.Rect(0, 0, 1066, 800)
        up = pygame.event.Event(pygame.MOUSEBUTTONUP, button=1, pos=(5, 5))
        desktop._notebook_event(up)
        self.assertIs(desktop.notebook, book)
        desktop._notebook_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=(5, 5)))
        desktop._notebook_event(up)                                                  # (a tap of its own closes it)
        self.assertIsNone(desktop.notebook)

    def test_few_pages_show_no_corners_and_it_draws_in_both_shapes(self):
        book, _ = self.opened(journal(parts=1, lines=3))
        frame = pygame.Rect(0, 0, 768, 1024)
        scale, rect = book.layout(frame)
        self.assertEqual(len(book.pages), 1)
        self.assertIsNone(book.hit(book._places(scale, rect)['next'].center, frame))   # (no corners under three pages)
        window = pygame.Surface((800, 1100))
        for shape in (pygame.Rect(16, 38, 768, 1024), pygame.Rect(16, 38, 432, 960)):
            book.draw(window, shape)
            self.assertEqual(book.report()['single'], shape.height > shape.width * 1.5)

    def test_two_pages_a_page_at_a_time_open_where_the_part_begins_with_a_way_back(self):
        # (owner's g54 review, 2026-12-03: Bitter Revenge's two pages opened on the second, mid-part, with no corners)
        book, _ = self.opened(journal(parts=1, lines=14))
        frame = pygame.Rect(0, 0, 432, 960)
        scale, rect = book.layout(frame)
        self.assertTrue(book.single)
        self.assertEqual(len(book.pages), 2)
        self.assertEqual(book.first(), 0)                                           # (the part's title page)
        self.assertTrue(book.corners())
        self.assertEqual(book.hit(book._places(scale, rect)['next'].center, frame), 'next')
        self.assertTrue(book.turn(1))
        self.assertEqual(book.hit(book._places(scale, rect)['prev'].center, frame), 'prev')
        book.layout(pygame.Rect(0, 0, 768, 1024))                                  # (a spread shows both: no corners)
        self.assertFalse(book.corners())

    def test_the_story_stays_paused_under_it_and_closing_it_shows_the_pause_menu(self):
        # (owner's g54 review, 2026-12-03: it resumed the story, music and all)
        from types import SimpleNamespace
        from unittest import mock
        from exp_runtime.desktop import Desktop
        desktop = Desktop.__new__(Desktop)
        desktop.notebook, desktop.sound_enabled, desktop.menu_open = None, False, True
        library = Library()
        desktop.session = SimpleNamespace(resources=SimpleNamespace(record={'pack_id': 31900}, library=library))
        desktop.command = mock.Mock()
        with mock.patch('exp_runtime.desktop.game_id', return_value='cod'), \
                mock.patch('exp_runtime.desktop.GAMES', {'cod': SimpleNamespace(NOTEBOOKS={31900: ('ch2', SPEC)})}):
            self.assertTrue(desktop._open_notebook(journal()))
        desktop.command.assert_not_called()                                         # (no Resume)
        self.assertTrue(desktop.menu_open)
        desktop.bg_viewport = pygame.Rect(0, 0, 1066, 800)
        desktop._notebook_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_ESCAPE))
        self.assertIsNone(desktop.notebook)
        self.assertTrue(desktop.menu_open)                                          # (the pause menu again)

    def test_the_close_button_stays_on_screen_when_the_height_limits_the_book(self):
        # (iPad landscape, 2026-12-03: the close's top was cut by the screen's edge)
        book, _ = self.opened()
        for size in ((2048, 1536), (1024, 768), (1536, 2048), (432, 960)):
            frame = pygame.Rect((0, 0), size)
            scale, rect = book.layout(frame)
            self.assertTrue(frame.contains(book._places(scale, rect)['close']), size)

    def test_an_add_on_without_the_notebook_says_so(self):
        with self.assertRaisesRegex(ValueError, 'no notebook'):
            CaseNotebook(Library(with_spec=False), 'ch2', SPEC, journal())


if __name__ == '__main__':
    unittest.main()
