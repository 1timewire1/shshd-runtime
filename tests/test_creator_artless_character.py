"""A Creator character with no art says its own name (HSS translation, 2026-11-30): its lines compile as named lines
(service 76), since the native panel draws a line by a character with no portrait in the no-portrait layout but keeps
the name the line before left on it."""
import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))

from exp_runtime.creator import compile_project  # noqa: E402
from exp_runtime.creator.compiler import artless_characters  # noqa: E402
from exp_runtime.creator.model import Asset, Character, Node, Project  # noqa: E402


def portrait_png():
    from PIL import Image
    out = io.BytesIO()
    Image.new('RGBA', (113, 128), (90, 120, 200, 255)).save(out, 'PNG')
    return out.getvalue()


def project(extra=()):
    nodes = [Node('n', 'set_text', text='Sam', params={'key': '$USR'}, next='a'),
             Node('a', 'dialogue', text='Hey.', character='jules', next='b'),
             Node('b', 'dialogue', text='Hi there.', character='max', next='c'),
             Node('c', 'dialogue', text='Morning.', character='you', next='d'),
             Node('d', 'end'), *extra]
    data = portrait_png()
    return Project(title='t', game='shs', pack_id=30000, episode_id=1, nodes=nodes, start='n',
                   characters=[Character('jules', 'Julian', 26200, 2, [26200 + i for i in range(5)]),
                               Character('max', 'Max', None, 2, []), Character('you', '$USR', None, 1, [])],
                   assets=[Asset(26200 + i, f'j{i}', data) for i in range(5)])


class ArtlessCharacterTests(unittest.TestCase):
    def test_which_characters_have_no_art(self):
        self.assertEqual(sorted(artless_characters(project())), ['max', 'you'])
        # (given art or a name mid-episode, a character keeps the native path)
        art = Node('x', 'character_art', character='max', asset=26200)
        self.assertEqual(sorted(artless_characters(project([art]))), ['you'])

    def test_their_lines_carry_their_own_names(self):
        import playthrough
        record = playthrough.play(compile_project(project()), name='Sam')
        lines = [(e['speaker'], e['text']) for e in record if e['kind'] == 'line']
        self.assertEqual(lines, [('Julian', 'Hey.'), ('Max', 'Hi there.'), ('Sam', 'Morning.')])


if __name__ == '__main__':
    unittest.main()
