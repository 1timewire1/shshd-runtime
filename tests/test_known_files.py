"""Which episodes and add-ons the project has (known_files.py, tools/known_files.py; ROADMAP 3.88, owner 2026-12-28)."""
import base64
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock
import zipfile

from exp_runtime import known_files, known_files_data
from exp_runtime.split_art import ADDON as PACKS_ART
from test_content import archive
from test_episode_categories import episode

TOOL = Path(__file__).resolve().parents[1] / 'tools' / 'known_files.py'


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


class LibraryStandIn:
    def __init__(self, sizes, addons=(), requires=()):
        self.sizes, self.addons, self.requires = sizes, list(addons), requires

    def episode_requires(self, _record):
        return self.requires

    def episode_bytes(self, record):
        return bytes(self.sizes[record['sha256']])


def record(name, **more):
    return dict(sha256=sha(name), titles=[name] * 5, **more)


def addon(name, **more):
    return dict(sha256=sha(name), addon=name, title=name, revision=1, **more)


class KnownTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(mock.patch.object(known_files, 'digests', return_value={bytes.fromhex(sha('ours')[:16])}))

    def found(self, library, wanted):
        return [(file['name'], file['goes']) for file in known_files.unknown_files(library, wanted)]

    def test_a_file_is_known_by_its_digest_and_a_split_episode_by_its_packs(self):
        self.assertTrue(known_files.known(record('ours')))
        self.assertFalse(known_files.known(record('theirs')))
        self.assertTrue(known_files.known(record('theirs', split=dict(sha256=sha('ours')))))

    def test_one_the_project_has_is_not_offered(self):
        self.assertEqual(self.found(LibraryStandIn({sha('ours'): 9}), record('ours')), [])
        self.assertEqual(known_files.unknown_files(None, record('theirs')), [])

    def test_its_own_addons_go_with_it_but_not_ours_nor_ones_it_does_not_use(self):
        addons = [addon('ours'), addon('mine'), addon('stands-in', supersedes={'old': 2}), addon('unused'), addon(PACKS_ART)]
        library = LibraryStandIn({sha(name): 9 for name in ('theirs', 'ours', 'mine', 'stands-in', 'unused', PACKS_ART)}, addons,
                                 [(name, 1) for name in ('ours', 'mine', 'old', PACKS_ART)])
        self.assertEqual(self.found(library, record('theirs')), [('theirs', True), ('mine', True), ('stands-in', True)])

    def test_the_addons_have_a_limit_of_their_own_together(self):
        most, names = 100, ('a', 'b', 'c')
        library = LibraryStandIn({sha('theirs'): 100, sha('a'): 60, sha('b'): 50, sha('c'): 40}, map(addon, names),
                                 [(name, 1) for name in names])
        with mock.patch.object(known_files, 'MOST', most):
            self.assertEqual(self.found(library, record('theirs')), [('theirs', True), ('a', True), ('b', False), ('c', True)])
            library.sizes[sha('theirs')] = 101
            self.assertEqual({goes for _, goes in self.found(library, record('theirs'))}, {False})

    def test_a_file_that_cannot_be_read_is_not_offered(self):
        self.assertEqual(self.found(LibraryStandIn({}), record('theirs')), [])


class ListTests(unittest.TestCase):
    def test_the_apps_list_is_whole_and_in_order(self):
        data = base64.b64decode(''.join(known_files_data.DIGESTS.split()))
        self.assertEqual(len(data) % 8, 0)
        found = [data[at:at + 8] for at in range(0, len(data), 8)]
        self.assertEqual(found, sorted(set(found)))
        self.assertGreater(len(found), 1000)


class ToolTests(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location('known_files_tool', TOOL)
        self.tool = importlib.util.module_from_spec(spec)
        with mock.patch.object(sys, 'path', list(sys.path)):
            spec.loader.exec_module(self.tool)
        self.folder = Path(self.enterContext(tempfile.TemporaryDirectory()))

    def zipped(self, **members):
        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as packed:
            for name, data in members.items():
                packed.writestr(name, data)
        return stream.getvalue()

    def test_every_exp_is_found_by_its_first_bytes_archives_in_archives_too(self):
        one, two, three = (episode(number=n, title=f'Story {n}') for n in (1, 2, 3))
        root = self.folder / 'root'
        (root / 'left out').mkdir(parents=True)
        (root / 'a.exp').write_bytes(one)
        (root / 'app.ipa').write_bytes(self.zipped(no_extension=two, inner=self.zipped(deep=three), note=b'text'))
        (root / 'notes.txt').write_bytes(b'nothing')
        (root / 'broken.zip').write_bytes(b'PK\x03\x04broken')
        (root / 'left out' / 'b.exp').write_bytes(archive({5: b'x'}))
        index = self.folder / 'index.json'
        with mock.patch('builtins.print') as told:
            self.tool.scan(index, [str(root)], ['Left Out'])
        self.assertIn('broken.zip', str(told.call_args_list))
        found = json.loads(index.read_text(encoding='utf-8'))['found']
        self.assertEqual(set(found), {hashlib.sha256(data).hexdigest() for data in (one, two, three)})
        entry = found[hashlib.sha256(three).hexdigest()]
        self.assertEqual((entry['title'], entry['places'][0].replace('\\', '/').rpartition('/')[2]), ('Story 3', 'app.ipa!inner!deep'))
        (root / 'a.exp').unlink()
        with mock.patch('builtins.print'):
            self.tool.scan(index, [str(root)], [])                          # (what has gone since is still known)
            out = self.folder / 'data.py'
            self.tool.write([index], out)
        space = {}
        exec(out.read_text(encoding='utf-8'), space)
        self.assertEqual(len(base64.b64decode(''.join(space['DIGESTS'].split()))), 4 * 8)
        whole, other = out.read_bytes(), self.folder / 'other.json'     # (audit REP-17: an index left out takes files off the list)
        other.write_text(json.dumps(dict(found={})), encoding='utf-8')
        with mock.patch('builtins.print') as told, self.assertRaises(SystemExit):
            self.tool.write([other], out)
        self.assertIn('0 new, 4 gone', str(told.call_args_list))
        self.assertEqual(out.read_bytes(), whole)
        with mock.patch('builtins.print'):
            self.tool.write([other], out, force=True)
        self.assertNotEqual(out.read_bytes(), whole)


if __name__ == '__main__':
    unittest.main()
