"""An episode's own Story Corrections (resource 11, episode_corrections; owner, 2026-12-17): the Creator writes them, the
player shows them while Story Corrections is on, and the script keeps every line as written."""
from pathlib import Path
from types import SimpleNamespace
import unittest

from exp_runtime.content import digest as file_digest
from exp_runtime.creator import Choice, Node, Project, ProjectError, compile_project
from exp_runtime.creator.diagnostics import diagnose
from exp_runtime.creator.graph import rename_node
from exp_runtime.creator.model import project_from_record, project_record
from exp_runtime.episode_corrections import (RESOURCE, corrections_bytes, corrections_from_bytes, edits_between,
                                             episode_corrections)
from exp_runtime.exp import ContentError, ExpArchive
from exp_runtime.runtime import Session
from exp_runtime import story_corrections
from test_runtime import answer_screen


def project(**corrections):
    return Project(title='Fixes', start='a', nodes=[
        Node('a', text='Hello their, freind.', next='ask'),
        Node('ask', 'choice', text='Which way?', options=[Choice('Go hoem', 'b'), Choice('Stay', 'b')]),
        Node('b', text='You have {money} dollars, freind.', next='end'),
        Node('set', 'set', variable='money', value=5, next='a'),
        Node('end', 'end'),
    ], corrections=dict(corrections))


def session(data, on=True):
    archive = ExpArchive(data)
    resources = SimpleNamespace(library=SimpleNamespace(game_id='shs', directory=Path('.')),
                                identity=dict(profile='authored', episode_sha256=file_digest(data)),
                                program=archive.programs().__getitem__, exists=lambda key: key in archive.entries,
                                corrections=episode_corrections(archive))
    s = Session(resources)
    s.story_corrections = on
    s.advance()
    return s


def shown(s, steps=12):
    out = []
    for _ in range(steps):
        p = s.pending
        if p is None or p.name in ('finished', 'episode_exit'):
            break
        if p.name == 'dialogue':
            out.append(p.details['text'])
        elif p.name == 'choice':
            out.append(tuple(o if isinstance(o, str) else o.get('text', o) for o in p.details['options']))
        answer_screen(s, 0 if p.name == 'choice' else None)
    return out


class LibraryTests(unittest.TestCase):
    def test_an_imported_episode_shows_its_fixes_and_a_save_loads_with_the_switch_either_way(self):
        import tempfile
        from unittest.mock import patch
        from exp_runtime.content import ContentLibrary, import_game
        from exp_runtime.creator import export_project
        from exp_runtime.creator.preview import preview_resources
        from test_content import FAKE_NATIVE, make_apk
        p = Project(title='Fixes', start='ask', nodes=[    # (the test game has no dialogue layout: choices only)
            Node('ask', 'choice', text='Which way?', options=[Choice('Go hoem', 'again'), Choice('Stay', 'again')]),
            Node('again', 'choice', text='And now?', options=[Choice('Go hoem', 'end'), Choice('Stay', 'end')]),
            Node('end', 'end')], corrections={'node.ask.option.0': ['Go hoem', 'Go home'],
                                               'node.again.option.0': ['Go hoem', 'Go home']})
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            make_apk(root / 'game.apk', compile_project(Project()))
            with patch('exp_runtime.shs.content.NATIVE_SHA256', file_digest(FAKE_NATIVE)):
                import_game(root / 'game.apk', [], root / 'library')
                export_project(p, root / 'fixes.exp')
                with ContentLibrary(root / 'library') as library:
                    library.add_episodes([root / 'fixes.exp'])
                    self.assertEqual(len(library.open_episode('Fixes').corrections), 1)
                with preview_resources((root / 'fixes.exp').read_bytes(), root / 'library', 'shs') as resources:
                    def options(session):
                        return [o if isinstance(o, str) else o.get('text') for o in session.pending.details['options']]
                    s = Session(resources)
                    s.advance()
                    self.assertEqual(options(s), ['Go home', 'Stay'])
                    saved = s.save(s.save_path)
                    for on, expected in ((False, 'Go hoem'), (True, 'Go home')):
                        Session._story_corrections = on
                        try:
                            loaded = Session.load(resources, saved)
                        finally:
                            Session._story_corrections = True
                        loaded.story_corrections = on                              # (as the player sets it: desktop)
                        self.assertEqual(options(loaded), ['Go home', 'Stay'])     # (the screen as it was saved)
                        answer_screen(loaded, 1)
                        self.assertEqual(options(loaded), [expected, 'Stay'])


class RecordTests(unittest.TestCase):
    def test_the_record_round_trips_and_its_edits_rebuild_the_corrected_line(self):
        before, after = 'Hello their, freind.', 'Hello there, friend!'
        edits = edits_between(before, after)
        self.assertEqual(story_corrections.apply_edits(before, edits), after)
        data = corrections_bytes({story_corrections.digest(before): edits})
        table = corrections_from_bytes(data)
        self.assertEqual(story_corrections.correct(table, before), after)
        self.assertIsNone(corrections_from_bytes(b'something else'))

    def test_a_broken_record_is_refused(self):
        import json
        from exp_runtime.episode_corrections import MAGIC
        for lines in ({'not-a-digest': [[0, 1, 'x']]}, {'0123456789abcdef': [[3, 1, 'x']]},
                      {'0123456789abcdef': [[0, 4, 'x'], [2, 5, 'y']]}, {'0123456789abcdef': []}):
            data = MAGIC + json.dumps(dict(format='shshd-corrections', version=1, lines=lines)).encode()
            with self.assertRaises(ContentError):
                corrections_from_bytes(data)

    def test_the_digest_is_the_layers(self):
        from exp_runtime.episode_corrections import digest
        self.assertEqual(digest('A line, $USR.'), story_corrections.digest('A line, $USR.'))


class CreatorTests(unittest.TestCase):
    def test_no_corrections_no_record(self):
        self.assertNotIn(RESOURCE, ExpArchive(compile_project(project())).entries)

    def test_the_script_keeps_the_lines_as_written_and_the_player_shows_the_fixes_while_the_switch_is_on(self):
        p = project(**{'node.a.text': ['Hello their, freind.', 'Hello there, friend.'],
                       'node.ask.option.0': ['Go hoem', 'Go home'],
                       'node.b.text': ['You have {money} dollars, freind.', 'You have {money} dollars, friend.']})
        p.start = 'set'
        data = compile_project(p)
        written = project()
        written.start = 'set'
        plain = compile_project(written)
        self.assertIn(RESOURCE, ExpArchive(data).entries)
        self.assertEqual(ExpArchive(data).programs()[25001], ExpArchive(plain).programs()[25001])   # the script as written
        self.assertEqual(shown(session(data, on=True)),
                         ['Hello there, friend.', ('Go home', 'Stay'), 'You have 5 dollars, friend.'])
        self.assertEqual(shown(session(data, on=False)),
                         ['Hello their, freind.', ('Go hoem', 'Stay'), 'You have 5 dollars, freind.'])

    def test_a_correction_for_a_line_changed_since_is_kept_but_not_exported(self):
        p = project(**{'node.a.text': ['Hello thier, freind.', 'Hello there, friend.']})
        self.assertNotIn(RESOURCE, ExpArchive(compile_project(p)).entries)
        codes = {issue['code'] for issue in diagnose(p)['issues']}
        self.assertIn('stale_correction', codes)
        p.corrections = {'node.gone.text': ['x', 'y']}
        self.assertIn('unused_correction', {issue['code'] for issue in diagnose(p)['issues']})

    def test_a_correction_keeps_the_lines_placeholders(self):
        p = project(**{'node.b.text': ['You have {money} dollars, freind.', 'You have {money + 1} dollars, friend.']})
        p.start = 'set'
        with self.assertRaises(ProjectError):
            compile_project(p)

    def test_one_text_in_two_lines_takes_one_fix(self):
        p = project(**{'node.a.text': ['Hello their, freind.', 'Hello there, friend.']})
        p.nodes.append(Node('c', text='Hello their, freind.', next='end'))
        p.corrections['node.c.text'] = ['Hello their, freind.', 'Hello, their friend.']
        with self.assertRaises(ProjectError):
            compile_project(p)
        p.corrections['node.c.text'] = ['Hello their, freind.', 'Hello there, friend.']
        self.assertIn(RESOURCE, ExpArchive(compile_project(p)).entries)

    def test_the_project_keeps_its_corrections_and_a_renamed_node_keeps_its_fix(self):
        p = project(**{'node.a.text': ['Hello their, freind.', 'Hello there, friend.']})
        again = project_from_record(project_record(p))
        self.assertEqual(again.corrections, p.corrections)
        record = project_record(p)
        del record['corrections']                                   # (a project saved before corrections)
        self.assertEqual(project_from_record(record).corrections, {})
        rename_node(p, 'a', 'opening')
        self.assertEqual(p.corrections, {'node.opening.text': ['Hello their, freind.', 'Hello there, friend.']})

    def test_fixes_by_text_reach_every_field_with_that_text(self):
        from exp_runtime.creator.features import correct_texts
        p = project()
        p.nodes.append(Node('c', text='Hello their, freind.', next='end'))
        missing = correct_texts(p, {'Hello their, freind.': 'Hello there, friend.', 'Stay': 'Stay', 'Gone.': 'Went.'})
        self.assertEqual(missing, {'Stay', 'Gone.'})
        self.assertEqual(p.corrections, {'node.a.text': ['Hello their, freind.', 'Hello there, friend.'],
                                         'node.c.text': ['Hello their, freind.', 'Hello there, friend.']})
        self.assertIn(RESOURCE, ExpArchive(compile_project(p)).entries)

    def test_a_correction_must_change_the_text(self):
        p = project(**{'node.a.text': ['Hello their, freind.', 'Hello their, freind.']})
        with self.assertRaises(ProjectError):
            project_from_record(project_record(p))


if __name__ == '__main__':
    unittest.main()
