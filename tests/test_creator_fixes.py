"""The Creator's fixes from the 2026-12 audit (CRE-1, 2, 4, 8, 9, 10, 11) and the translators' versions (TRN-1)."""
import io
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

from PIL import Image

from exp_runtime.creator import cutscenes
from exp_runtime.creator.addon_folder import AddonFolder, AddonFolderError
from exp_runtime.creator.compiler import compile_project, validate
from exp_runtime.creator.debugger import DebugSession
from exp_runtime.creator.diagnostics import diagnose
from exp_runtime.creator.features import languages_record
from exp_runtime.creator.media import inspect_asset
from exp_runtime.creator.model import Choice, Node, Project, ProjectError, project_from_record, project_record
from exp_runtime.creator.move_to_addon import move_to_addon
from exp_runtime.creator.playtest import Playtest, run_scenario

TRANSLATE = str(Path(__file__).resolve().parents[1] / 'tools' / 'translate')


def sound(rate=8000):
    out = io.BytesIO()
    with wave.open(out, 'wb') as file:
        file.setnchannels(1), file.setsampwidth(2), file.setframerate(rate), file.writeframes(bytes(800))
    return out.getvalue()


def png(colour):
    out = io.BytesIO()
    Image.new('RGB', (24, 32), colour).save(out, 'PNG')
    return out.getvalue()


def codes(project):
    return {issue['code'] for issue in diagnose(project)['issues']}


class AppendTextTests(unittest.TestCase):
    def log(self, piece, times):
        """A stored text grown by `piece` for each of `times` answers, shown after each."""
        return Project(title='T', start='more', nodes=[
            Node('more', 'append_text', text=piece, params={'key': 'log'}, next='ask'),
            Node('ask', 'choice', text='Again?', options=[Choice('Yes', 'more'), Choice('No', 'say')]),
            Node('say', text='The rest of the scene.', next='end'), Node('end', 'end')])

    def grow(self, piece, times):
        debugger = DebugSession(self.log(piece, times), seed=1)
        self.addCleanup(debugger.close)
        test = Playtest(debugger)
        for _ in range(times - 1):
            state = test.run(until='choice', max_operations=200)
            if state['stop_reason'] == 'error':
                return debugger, state
            test.choose('ask:0')
        return debugger, test.run(until='choice', max_operations=200)

    def test_a_text_up_to_the_limit_is_kept_whole(self):
        debugger, state = self.grow('A' * 341, 3)                       # 1,023 characters
        self.assertNotEqual(state['stop_reason'], 'error')
        self.assertEqual(debugger.session.engine.strings, {'{log}': 'A' * 1023})

    def test_past_it_the_story_stops_there_and_nothing_is_written_over(self):
        debugger, state = self.grow('A' * 400, 3)
        self.assertEqual(state['stop_reason'], 'error')
        self.assertIn('exceeds writable VM memory', state['error'])
        self.assertEqual(debugger.session.engine.strings, {'{log}': 'A' * 800})

    def test_validate_warns_of_pieces_that_come_to_too_much(self):
        project = self.log('A' * 400, 1)
        self.assertNotIn('long_stored_text', codes(project))
        for k in range(2):
            project.nodes.insert(0, Node(f'n{k}', 'append_text', text='B' * 400, params={'key': 'log'}, next=project.start))
            project.start = f'n{k}'
        self.assertIn('long_stored_text', codes(project))


class LanguageTests(unittest.TestCase):
    def story(self):
        return Project(title='T', start='a', nodes=[
            Node('a', text='Right.', next='b'), Node('b', text='Right!', next='end'), Node('end', 'end')])

    def test_validate_says_when_two_lines_with_the_same_words_differ(self):
        project = self.story()
        project.locales['fr'] = {'node.a.text': 'A droite.', 'node.b.text': 'Exact !'}
        issue = next(i for i in diagnose(project)['issues'] if i['code'] == 'shared_translation')
        self.assertEqual((issue['node_id'], issue['severity']), ('b', 'warning'))
        self.assertIn('A droite.', issue['message'])
        project.locales['fr']['node.b.text'] = 'A droite !'              # (only punctuation: nothing to say)
        self.assertNotIn('shared_translation', codes(project))
        project.locales['fr']['node.b.text'] = 'Right!'                  # (left as it is, on purpose)
        self.assertIn('shared_translation', codes(project))

    def test_a_memory_word_is_played_in_the_language_picked(self):
        from exp_runtime.dsi import Translation
        from exp_runtime.creator.features import DEFAULTS
        project = Project(title='T', start='ask', addons=[dict(id='shs11', revision=1)], nodes=[
            Node('ask', 'minigames_available', params={'for': 'shs11'}, next='memory', otherwise='end'),
            Node('memory', 'shs11_memory', next='end'), Node('end', 'end')])
        word = DEFAULTS['shs11_memory']['rounds'][0]['word']
        project.locales['fr'] = {'node.memory.param.rounds.0.word': 'LUTIN'}
        record = languages_record(project)
        self.assertEqual((record['words'], record['lines']), ({word.lower(): {'fr': 'LUTIN'}}, {}))
        debugger = DebugSession(project, seed=1)
        self.addCleanup(debugger.close)
        debugger.session.engine.translation = lambda language=None: Translation(record, 'fr')
        Playtest(debugger).run(until='input', max_operations=200)
        self.assertEqual(debugger.session.engine.shs11_memory.rounds[0][1], 'LUTIN')


class ShapeTests(unittest.TestCase):
    def test_a_table_of_the_wrong_shape_is_an_issue_not_a_crash(self):
        for rounds in ([5], 5, [{'target': 'cat', 'words': 5}], [{'target': 'cat', 'words': [1, 2, 3, 4]}],
                       [{'target': 5, 'words': ['a', 'b', 'c', 'd']}], ['cat'], {'target': 'cat'}):
            project = Project(title='T', start='q', addons=[dict(id='shsx360', revision=1)], nodes=[
                Node('q', 'minigames_available', params={'for': 'x360_battle'}, next='b', otherwise='end'),
                Node('b', 'x360_battle', params={'rounds': rounds}, next='end'), Node('end', 'end')])
            with self.subTest(rounds=rounds):
                with self.assertRaises(ProjectError):
                    validate(project)
                self.assertEqual({i['node_id'] for i in diagnose(project)['issues'] if i['severity'] == 'error'}, {'b'})

    def test_every_table_takes_a_number_where_a_record_belongs(self):
        from exp_runtime.creator.features import DEFAULTS
        for kind, defaults in DEFAULTS.items():
            for key in ('rounds', 'problems', 'tutorials', 'words', 'answers', 'results', 'items'):
                if key not in defaults:
                    continue
                for value in ([5], 5, None):
                    project = Project(title='T', start='n', nodes=[Node('n', kind, params={key: value}, next='end'),
                                                                   Node('end', 'end')])
                    with self.subTest(kind=kind, key=key, value=value):
                        diagnose(project)
                        try:
                            validate(project)
                        except ProjectError:
                            pass

    def test_a_project_file_with_a_string_for_a_record(self):
        good = project_record(Project(title='T', nodes=[Node('start', 'end')]))
        project_from_record(good)
        for field, value in (('addons', ['shsnr']), ('nodes', ['x']), ('assets', [[1]]), ('assets', ['x']), ('nodes', 5)):
            with self.subTest(field=field), self.assertRaises(ProjectError):
                project_from_record(dict(good, **{field: value}))


class AddonFolderSaveTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'made'
        self.folder = AddonFolder.create(self.path, 'made', 'Made', 'cod')
        self.folder.add_help_page('Stars', 'Find the star.')

    def held(self):
        return {file.name: file.read_bytes() for file in self.path.iterdir()}

    def test_a_save_cut_short_keeps_what_was_there(self):
        before = self.held()
        for stop in range(1, 4):
            folder, calls = AddonFolder.open(self.path), []

            def full(source, target):
                calls.append(target)
                if len(calls) >= stop:
                    raise OSError(28, 'No space left on device')
                return replace(source, target)
            replace = Path.replace
            folder.about['title'] = f'Made {stop}'
            folder.help[0]['body'] = f'Find star {stop}.'
            folder.manifest['pack'] = 32301 + stop
            with patch.object(Path, 'replace', full), self.assertRaises(OSError):
                folder.save()
            again = AddonFolder.open(self.path)
            self.assertEqual(again.help[0]['title'], 'Stars')
            self.assertEqual(set(self.held()), set(before))              # no file gone, none left half written

    def test_only_what_changed_is_written(self):
        folder = AddonFolder.open(self.path)
        with patch('exp_runtime.creator.addon_folder.atomic_write') as write:
            folder.save()
            write.assert_not_called()
            folder.about['title'] = 'Other'
            folder.save()
        self.assertEqual([call.args[0].name for call in write.call_args_list], ['addon.json'])

    def test_a_damaged_spec_is_named_and_kept(self):
        spec = next(self.path.glob('26*help.json'))
        spec.write_text('{"version": 1, "ga')
        with self.assertRaisesRegex(AddonFolderError, 'help.json: not JSON'):
            AddonFolder.open(self.path)
        self.assertTrue(spec.is_file())

    def test_a_spec_a_script_named_otherwise_gives_way(self):
        spec = next(self.path.glob('26*help.json'))
        spec.rename(spec.with_name(spec.name.split()[0] + '.json'))
        folder = AddonFolder.open(self.path)
        self.assertEqual(folder.help[0]['title'], 'Stars')
        folder.save()
        self.assertEqual([file.name for file in self.path.glob(spec.name.split()[0] + '*')], [spec.name])


class DamagedSoundTests(unittest.TestCase):
    def broken(self):
        whole = sound()
        return whole[:20], whole[:30], whole[:24] + struct.pack('<I', 0) + whole[28:]

    def test_a_damaged_wav_is_reported_not_raised(self):
        for data in self.broken():
            self.assertIn('preview_error', inspect_asset(data))
        self.assertEqual(inspect_asset(sound())['duration_ms'], 50)

    def test_it_is_refused_as_it_is_added(self):
        project = Project(title='T')
        for data in self.broken():
            with self.assertRaisesRegex(ProjectError, 'damaged'):
                project.add_audio('Door.wav', data)
        project.add_audio('Door.wav', sound())
        whole = sound()
        project.add_audio('Packed.wav', whole[:20] + struct.pack('<H', 2) + whole[22:])     # (ADPCM: not Python's to judge)
        self.assertEqual(len(project.assets), 2)


class MovedCutsceneTests(unittest.TestCase):
    def test_a_cutscene_follows_a_picture_that_takes_a_new_number(self):
        project = Project(title='T', game='shs', start='start', nodes=[
            Node('start', 'background', next='c'), Node('c', 'cutscene', next='end'), Node('end', 'end')])
        room = project.add_image('Room', png((10, 20, 30)))
        door = project.add_audio('Door', sound())
        project.nodes[0].asset = room.id
        spec, shot = cutscenes.blank_spec(), cutscenes.blank_shot()
        shot.update(image=room.id, end=2000)
        spec['shots'].append(shot)
        spec['overlays'] = [dict(cutscenes.blank_overlay(), image=room.id)]
        spec['sounds'] = [dict(at=0, sound=door.id)]
        scene = cutscenes.save_cutscene(project, 'Intro', spec)
        project.nodes[1].params = {'spec': scene.id}
        validate(project)
        with tempfile.TemporaryDirectory() as temporary:
            folder = AddonFolder.create(Path(temporary) / 'made', 'made', 'Made', 'shs')
            folder.add('backdrop', png((200, 0, 0)), '.png', 'Other', number=room.id)
            folder.add('sound', sound(4000), '.wav', 'Other', number=door.id)
            moved = {old: new for old, new, _ in move_to_addon(project, folder)['moved']}
        self.assertNotEqual(moved[room.id], room.id)
        self.assertNotEqual(moved[door.id], door.id)
        held = cutscenes.read_project_spec(scene)
        self.assertEqual((held['shots'][0]['image'], held['overlays'][0]['image'], held['sounds'][0]['sound']),
                         (moved[room.id], moved[room.id], moved[door.id]))
        validate(project)


class EndingValueTests(unittest.TestCase):
    def test_the_variables_are_there_after_the_end(self):
        for split in (False, True):
            project = Project(title='T', start='start', nodes=[
                Node('start', 'set', variable='a', value=7, next='line'),
                Node('line', text='Line {a}', next='last', scene=25002 if split else 25001),
                Node('last', 'set', variable='b', value=9, next='end', scene=25002 if split else 25001),
                Node('end', 'end', scene=25002 if split else 25001)])
            debugger = DebugSession(project, seed=1)
            self.addCleanup(debugger.close)
            result = run_scenario(debugger, {'steps': [{'action': 'run', 'until': 'choice'}], 'assertions': [
                {'kind': 'ended'}, {'kind': 'variable', 'name': 'a', 'equals': 7}, {'kind': 'variable', 'name': 'b', 'equals': 9}]})
            with self.subTest(several_scenes=split):
                self.assertEqual((result['passed'], result['failures']), (True, []))


class StoryVersionTests(unittest.TestCase):
    def test_no_reason_takes_a_new_rules_story_below_the_rest(self):
        sys.path.insert(0, TRANSLATE)
        self.addCleanup(sys.path.remove, TRANSLATE)
        import newrules
        plain = newrules.story_version()
        for edited in (False, True):
            for named in (False, True):
                self.assertGreaterEqual(newrules.story_version(edited, named), plain)
        self.assertEqual(newrules.story_version(True), max(plain, newrules.INPUT_VERSION))


class TooMuchInOneGroupTests(unittest.TestCase):
    def test_the_message_names_the_scene_group_and_the_cure(self):
        """Audit CRE-3: "split the episode", where another scene group is all it takes."""
        nodes = [Node('first', text='Hello', next='n0', scene=25001)]
        for index in range(900):
            nodes.append(Node(f'n{index}', text=f'{index:04} ' + 'x' * 70, next=f'n{index + 1}', scene=25002))
        nodes.append(Node('n900', 'end', scene=25002))
        with self.assertRaisesRegex(ProjectError, r'Scene group 25002 holds too much text .*another Scene group'):
            compile_project(Project('Long', nodes=nodes, start='first'))


if __name__ == '__main__':
    unittest.main()
