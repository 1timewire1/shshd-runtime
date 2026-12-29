"""shshd-runtime: the save a problem report takes along (report_save.py; owner, 2026-12-28)."""
import gzip
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest

from exp_runtime import report_save
from exp_runtime.report_save import AUTOSAVE, KEPT, NOW, UNDO, cleaned, private_names, stand_in, stand_ins, story_save, without_names


def words(text):
    data = text.encode('latin-1') + b'\0'
    data += b'\0' * (len(data) % 2)
    return [int.from_bytes(data[at:at + 2], 'big', signed=True) for at in range(0, len(data), 2)]


def save(strings, **engine):
    return dict(format='shs-runtime-save', engine=dict(strings=strings, last_input='', **engine), vm=dict(data=[None, 7], stack=[]),
                history=[], pending=None)


class NamesTests(unittest.TestCase):
    def test_stand_ins_keep_each_names_shape(self):
        self.assertEqual(stand_in('Pat', 0), 'Aaa')
        self.assertEqual(stand_in('Zoë Ann', 1), 'Bbb bbb')
        found = stand_ins(['Pat', 'Maria'])
        self.assertEqual(found, {'Maria': 'Aaaaa', 'MARIA': 'AAAAA', 'Pat': 'Bbb', 'PAT': 'BBB'})

    def test_names_go_from_every_text_and_from_the_machines_memory(self):
        state = save({'$USR': 'Pat', '$ZOE': 'Zoe'}, dynamic_strings=['Hi Pat!', ''])
        state['history'] = [['line', 'Pat', "Pat's here. PAT! Patrick pats Zoe."]]
        state['pending'] = dict(name='dialogue', details=dict(text='Pat?', page_end=4, character_id=3))
        state['vm'] = dict(data=[None, 300, *words('Pat'), *words('a Pat'), *words('Patrick'), None, -2], stack=words('xPat'))
        out = cleaned(state)
        self.assertEqual(out['engine']['strings'], {'$USR': 'Aaa', '$ZOE': 'Zoe'})
        self.assertEqual(out['engine']['dynamic_strings'], ['Hi Aaa!', ''])
        self.assertEqual(out['history'], [['line', 'Aaa', "Aaa's here. AAA! Patrick pats Zoe."]])
        self.assertEqual(out['pending']['details'], dict(text='Aaa?', page_end=4, character_id=3))
        self.assertEqual(out['vm']['data'], [None, 300, *words('Aaa'), *words('a Aaa'), *words('Patrick'), None, -2])
        self.assertEqual(out['vm']['stack'], words('xPat'))             # (part of a word is another word)
        self.assertEqual(state['engine']['strings']['$USR'], 'Pat')     # (the story's own is as it was)

    def test_the_last_thing_typed_and_one_letter_names_go_too(self):
        state = save({'$USR': 'Q', '$ZOE': 'Zoe', '$P': 'she'})
        state['engine']['last_input'] = 'Kim'
        state['history'] = [['line', '', 'Q and A with Kim']]
        out = cleaned(state)
        self.assertEqual((out['engine']['strings'], out['engine']['last_input']), ({'$USR': 'X', '$ZOE': 'Zoe', '$P': 'she'}, 'Aaa'))
        self.assertEqual(out['history'][0][2], 'Q and A with Aaa')
        state['engine']['last_input'] = 'Zoe'
        self.assertEqual(private_names(state)[0], set())

    def test_without_a_typed_name_nothing_changes(self):
        state = save({'$ZOE': 'Zoe'})
        self.assertIs(without_names(state, set()), state)
        self.assertEqual(cleaned(state), state)


class WhichSaveTests(unittest.TestCase):
    def app(self, folder, *, broken=False, pending=True, undo=False, auto=False, kept=False, fails=False):
        def snapshot():
            if fails:
                raise KeyError('step')
            return save({'$USR': 'Pat'}, which='now')
        for which, wanted in (('auto', auto), ('kept', kept)):
            if wanted:
                (Path(folder) / which).write_text(json.dumps(save({'$USR': 'Pat'}, which=which)), encoding='utf-8')
        session = SimpleNamespace(broken=broken, pending=object() if pending else None, snapshot=snapshot, arcade=None,
                                  resources=SimpleNamespace(record=dict(id='ab')))
        chain = SimpleNamespace(numbers=lambda: [3, 4] if undo else [], _read=lambda number: dict(save=save({'$USR': 'Pat'}, which=number)))
        state = SimpleNamespace(save_path=lambda _id, automatic: Path(folder) / ('auto' if automatic else 'kept'))
        return SimpleNamespace(game=SimpleNamespace(session=session, _undo_for=lambda _session: chain), state=state)

    def found(self, **more):
        with tempfile.TemporaryDirectory() as folder:
            which, data = story_save(self.app(folder, **more))
        if data is None:
            return which, None
        engine = json.loads(gzip.decompress(data))['engine']
        self.assertEqual(engine['strings'], {'$USR': 'Aaa'})
        return which, engine['which']

    def test_the_story_as_it_is_else_the_save_before_it_stopped(self):
        self.assertEqual(self.found(undo=True, auto=True), (NOW, 'now'))
        self.assertEqual(self.found(broken=True, undo=True, auto=True), (UNDO, 4))
        self.assertEqual(self.found(pending=False, auto=True, kept=True), (AUTOSAVE, 'auto'))
        self.assertEqual(self.found(broken=True, kept=True), (KEPT, 'kept'))
        self.assertEqual(self.found(broken=True), (None, None))
        with self.assertLogs(level='WARNING'):
            self.assertEqual(self.found(fails=True, auto=True), (AUTOSAVE, 'auto'))

    def test_a_large_picture_leaves_the_save_behind(self):
        from unittest import mock
        from exp_runtime import problem_report
        app = SimpleNamespace(game=SimpleNamespace(), library=None)
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(problem_report, 'story_save', return_value=(NOW, b'x' * 300)), \
                self.assertLogs(level='WARNING'):
            for picture, kept in ((b'p' * 1000, True), (b'p' * 975_000, False)):
                report = problem_report.build(app, folder, picture=picture)
                self.assertEqual(('save' in report, 'save' in report['story']), (kept, kept))

    def test_no_story_or_one_too_large_goes_without(self):
        self.assertEqual(story_save(SimpleNamespace(game=None)), (None, None))
        most, report_save.MOST = report_save.MOST, 10
        try:
            self.assertEqual(self.found(), (None, None))
        finally:
            report_save.MOST = most


if __name__ == '__main__':
    unittest.main()
