"""shshd-runtime: making an add-on through the Creator's MCP tools (creator/mcp_addons.py; CREATOR_ADDON_MAKER_PLAN.md
stage 5), over the real stdio transport."""
from importlib.util import find_spec
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

from PIL import Image


def png(path, size=(64, 48), colour=(20, 60, 90)):
    Image.new('RGB', size, colour).save(path)


@unittest.skipUnless(find_spec('mcp'), 'Install the creator-mcp extra for MCP transport checks')
class AddonMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_an_add_on_is_made_checked_packed_and_an_episode_moved_in(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        from exp_runtime.creator.model import save_project
        sys.path.insert(0, str(Path(__file__).parent))
        from test_creator_move_to_addon import story
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            png(root / 'Beach.png', (1024, 768))
            png(root / 'Ann.png', (128, 128), (200, 0, 0))
            (root / 'Waves.mp3').write_bytes(b'ID3\x03\x00\x00\x00\x00\x00\x00' + b'\xff\xfb\x90\x00' + b'\x00' * 400)
            save_project(story()[0], root / 'case.expproj')
            params = StdioServerParameters(command=sys.executable,
                args=['-m', 'exp_runtime.creator.mcp_server', '--workspace', directory], env=dict(os.environ))
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as client:
                    await client.initialize()
                    names = {tool.name for tool in (await client.list_tools()).tools}
                    for name in ('addon_create', 'addon_get', 'addon_check', 'addon_add_files', 'addon_change_file',
                                 'addon_set', 'addon_look', 'addon_speaker', 'addon_preview_file', 'addon_pack', 'addon_install',
                                 'project_move_to_addon'):
                        self.assertIn(name, names)

                    async def call(tool, **arguments):
                        result = await client.call_tool(tool, arguments)
                        self.assertFalse(result.isError, result.content)
                        return json.loads(result.content[0].text)
                    made = await call('addon_create', addon='made', id='made', title='Made', game='cod')
                    self.assertEqual(made['problems'], [])
                    added = await call('addon_add_files', addon='made', kind='backdrop', sources=['Beach.png'])
                    self.assertEqual(added['result'], [26000])
                    await call('addon_add_files', addon='made', kind='sound', sources=['Waves.mp3'])
                    faces = (await call('addon_add_files', addon='made', kind='portrait', sources=['Ann.png'],
                                        names=['Ann']))['result']
                    look = await call('addon_look', addon='made', action='add', name='Ann', faces=faces * 5)
                    self.assertEqual(look['result'], 30000)
                    typed = await call('addon_speaker', addon='made', type='pink', look=0)        # (G3, 2026-12-10)
                    self.assertEqual(typed['looks'][0]['speaker_type'], 'pink')
                    typed = await call('addon_speaker', addon='made', type='gray', name='Radio')
                    self.assertEqual(typed['speakers'], {'looks': {'Ann': 'pink'}, 'names': {'Radio': 'gray'}})
                    wrong = await client.call_tool('addon_speaker', dict(addon='made', type='person', look=0))
                    self.assertTrue(wrong.isError)                                    # ('person' is a name's only)
                    await call('addon_set', addon='made', part='slice', value={'backdrop': 26000, 'centre': 500})
                    await call('addon_set', addon='made', part='ambience',
                               value={'backdrop': 26000, 'sound': 26900, 'share': 0.3})
                    state = await call('addon_set', addon='made', part='tag', value={'code': 'MADE'})
                    self.assertEqual(state['manifest']['tag']['code'], 'MADE')
                    self.assertEqual(state['manifest']['backdrop_slices'], {'spec': 26998})
                    self.assertEqual((await call('addon_check', addon='made'))['problems'], [])
                    bad = await client.call_tool('addon_set', dict(addon='made', part='slice',
                                                                   value={'backdrop': 26900, 'centre': 1}))
                    self.assertTrue(bad.isError)                                     # (a sound isn't a backdrop)
                    preview = await client.call_tool('addon_preview_file', dict(addon='made', number=26000, size=64))
                    self.assertFalse(preview.isError, preview.content)
                    packed = await call('addon_pack', addon='made', out='made.exp')
                    self.assertIn('ambience', packed['declares'])
                    self.assertTrue((root / 'made.exp').exists())
                    # Audit CRE-7: another file under that name was replaced unasked.
                    again = await client.call_tool('addon_pack', dict(addon='made', out='made.exp'))
                    self.assertTrue(again.isError)
                    self.assertIn('current SHA-256', str(again.content))
                    await call('addon_pack', addon='made', out='made.exp', replace_revision=packed['revision'])
                    held = (root / 'made.exp').read_bytes()
                    wrong = await client.call_tool('addon_install', dict(addon='made', library='nowhere'))
                    self.assertTrue(wrong.isError)
                    self.assertEqual((root / 'made.exp').read_bytes(), held)
                    project = await call('project_get', path='case.expproj')
                    moved = await call('project_move_to_addon', path='case.expproj', revision=project['revision'],
                                       addon='made')
                    self.assertEqual(len(moved['moved']), 4)
                    self.assertEqual(moved['kept'], [])
                    renamed = await call('addon_change_file', addon='made', number=26000, action='rename', name='Shore')
                    self.assertEqual(renamed['files']['backdrop'][0]['name'], 'Shore')
                    png(root / 'Hall.png', (1024, 768))
                    Image.new('RGBA', (30, 20), (200, 0, 0, 255)).save(root / 'Cup.png')
                    Image.new('RGBA', (20, 30), (0, 200, 0, 255)).save(root / 'Pen.png')
                    await call('addon_round', addon='made', action='add_scene', name='Hall', source='Hall.png')
                    await call('addon_round', addon='made', action='add_objects', scene='Hall', sources=['Cup.png', 'Pen.png'])
                    await call('addon_round', addon='made', action='set_rules', rules={'list_size': 2, 'to_find': 2})
                    made = await call('addon_round', addon='made', action='add_round', scene='Hall', title='The Hall',
                                      always=[1])
                    self.assertEqual(made['rounds']['rounds'][0]['key'], made['result'])
                    self.assertEqual(made['manifest']['rounds']['spec'], 27000)
                    self.assertEqual(made['problems'], [])
                    skin = await call('addon_skin', addon='made', action='start', colours={'accent': [180, 60, 50]})
                    self.assertEqual(skin['manifest']['skin']['spec'], 29100)
                    spec = (await call('addon_skin', addon='made', action='get'))['result']
                    spec['pill_label'] = 'Next'
                    spec['font_names']['name'] = 'ArialRoundedMTBold18'
                    checked = await call('addon_skin', addon='made', action='set', spec=spec)
                    self.assertIn("name face 'ArialRoundedMTBold18'", ' '.join(checked['problems']))
                    drafts = await call('addon_help', addon='made', action='starter')      # (stage 6, 2026-12-17)
                    self.assertEqual(drafts['help']['pages'], ['How to Play', 'Rounds', 'Controls', 'About'])
                    await call('addon_help', addon='made', action='set', index=2, body='{Tap} here, then {pause}.')
                    shown = (await call('addon_help', addon='made', action='preview', index=2, input='controller'))['result']
                    self.assertEqual(shown['body'], 'Press A here, then press Start.')


if __name__ == '__main__':
    unittest.main()
