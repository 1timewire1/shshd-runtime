"""ROADMAP 3.72 stage 4: the translators put the add-on games' phone-key instructions in this player's words (the story
token `$[...]`, filled as each line shows), and SHS '11's stale network prompt goes."""
from dataclasses import dataclass
import importlib.util
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))
HAS_PIL = importlib.util.find_spec('PIL') is not None

from exp_runtime import addon_help  # noqa: E402


@dataclass
class Program:
    """Just what the string rewriters read: the main data bank's words."""
    main_words: tuple


def program_of(*texts):
    data = b''.join(text + b'\0' + (b'\0' if len(text) % 2 == 0 else b'') for text in texts)
    return Program(struct.unpack(f'>{len(data) // 2}H', data))


def data_of(program):
    return struct.pack(f'>{len(program.main_words)}H', *program.main_words)


class EditsTests(unittest.TestCase):
    def check(self, edits):
        for old, new in edits:
            old, new = (x.encode('latin-1') if isinstance(x, str) else x for x in (old, new))
            self.assertLessEqual(len(new), len(old), new)          # (written in place)
            self.assertIn(b'$[', new)
            for kind in addon_help.INPUTS:
                shown = addon_help.story(new.decode('latin-1'), kind)
                self.assertNotIn('$[', shown)
                self.assertNotRegex(shown.lower(), r'\bok\b|d-pad to choose|number keys|number pad')

    @unittest.skipUnless(HAS_PIL, 'brew.py needs Pillow')
    def test_brew(self):
        import brew
        self.check(brew.INPUT_EDITS)
        self.assertTrue(brew.CATCH_REVERSE.search(b'Dodge the pows. $[Tap] to reverse directions.'))

    @unittest.skipUnless(HAS_PIL, 'shw_full.py needs Pillow')
    def test_surviving_hollywood(self):
        import shw_full
        self.check([(old, new) for old, new in shw_full.INPUT_EDITS])
        self.assertTrue(shw_full.CHANGE_DIRECTION.startswith(shw_full.INPUT_EDITS[1][1]))

    def test_new_rules(self):
        import newrules
        self.check([(old, new) for old, new in newrules.INPUT_EDITS if '$[' in new])
        before = program_of(b'Press OK to start', b'Hi there', b'`Name entry`\n\nUse the number pad to type out a name. '
                                                                b'Press the back key to erase letters.')
        after = newrules.input_words(before)
        self.assertEqual(len(after.main_words), len(before.main_words))
        data = data_of(after)
        self.assertIn(b'$[Tap] to start\0', data)
        self.assertIn(b'Hi there', data)
        self.assertIn(b'`Name entry`\n\nType out a name.\0', data)
        unchanged = program_of(b'Nothing to change here')
        self.assertIs(newrules.input_words(unchanged), unchanged)


class Shs11Tests(unittest.TestCase):
    def test_the_network_prompt_goes_and_the_rest_stays(self):
        import shs11_story
        prompt = (b'This poll requires network usage. Network fees may be applied. Are you sure you want to use the '
                  b'network?')
        before = program_of(b'Hello', prompt, b'Goodbye')
        after = shs11_story.without_network_prompt(before)
        data = data_of(after)
        self.assertEqual(len(after.main_words), len(before.main_words))
        self.assertNotIn(b'network', data)
        self.assertIn(b'Hello\0', data)
        self.assertIn(b'Goodbye\0', data)
        plain = program_of(b'Hello')
        self.assertIs(shs11_story.without_network_prompt(plain), plain)


if __name__ == '__main__':
    unittest.main()
