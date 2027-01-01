"""Exercise the actual MCP stdio transport and filesystem edit boundaries."""
import asyncio
from importlib.util import find_spec
import inspect
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

from exp_runtime.creator.workspace import Workspace
from exp_runtime.creator import ProjectError


class CreatorWorkspaceTests(unittest.TestCase):
    def test_revisions_invalid_edits_and_export_replacement(self):
        with tempfile.TemporaryDirectory() as directory:
            w = Workspace(directory)
            first = w.create('story.expproj')
            with self.assertRaises(ProjectError): w.path('../escape.expproj')
            second = w.update('story.expproj', first['revision'], {'title': 'Changed'})
            with self.assertRaisesRegex(ProjectError, 'changed'):
                w.update('story.expproj', first['revision'], {'title': 'Stale'})
            with self.assertRaises(ProjectError):
                w.node('story.expproj', second['revision'], 'start', {'kind': 'unknown'})
            self.assertEqual(w.describe('story.expproj')['revision'], second['revision'])
            result = w.export('story.expproj', 'story.exp', second['revision'])
            with self.assertRaisesRegex(ProjectError, 'Export exists'):
                w.export('story.expproj', 'story.exp', second['revision'])
            self.assertEqual(w.export('story.expproj', 'story.exp', second['revision'],
                                      replace_revision=result['sha256']), result)
            changed = w.update('story.expproj', second['revision'], {'library': 'libraries/shs'})
            self.assertEqual(Path(changed['library']), (Path(directory) / 'libraries/shs').resolve())
            with tempfile.TemporaryDirectory() as outside:
                try: (Path(directory) / 'link').symlink_to(outside, target_is_directory=True)
                except OSError: return  # Windows can disallow unprivileged symlink creation.
                with self.assertRaises(ProjectError): w.path('link/escape.expproj')


@unittest.skipUnless(find_spec('mcp'), 'Install the creator-mcp extra for MCP transport checks')
class CreatorMCPMinigameTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_minigame_is_played_and_skipped_through_mcp(self):
        # Creator catch-up Stage 1 (2026-11-17): the translated mini-games through the same tools an agent uses.
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        from exp_runtime.creator.model import save_project
        sys.path.insert(0, str(Path(__file__).parent))
        from test_creator_playtest_minigames import project
        with tempfile.TemporaryDirectory() as directory:
            save_project(project('x360_leash'), Path(directory) / 'leash.expproj')
            params = StdioServerParameters(command=sys.executable,
                args=['-m', 'exp_runtime.creator.mcp_server', '--workspace', directory], env=dict(os.environ))
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as client:
                    await client.initialize()

                    async def call(name, **arguments):
                        result = await client.call_tool(name, arguments)
                        self.assertFalse(result.isError, result.content)
                        return json.loads(result.content[0].text)
                    for won in (True, False):
                        started = await call('playtest_start', path='leash.expproj', seed=1)
                        session = started['session']
                        state = await call('playtest_run', session=session)
                        self.assertEqual(state['minigame']['kind'], 'x360_leash')
                        options = await call('playtest_skip_options', session=session)
                        self.assertEqual([o['label'] for o in options['options']], ['Win', 'Lose', 'Play'])
                        if won:
                            state = await call('playtest_skip_minigame', session=session, option='Win')
                            self.assertEqual(state['variables']['leash_won'], 1)
                        else:
                            state = await call('playtest_skip_minigame', session=session, option=2)       # Play
                            self.assertTrue(state['minigame']['started'])
                            state = await call('playtest_minigame_input', session=session, action='tick', milliseconds=10000)
                            self.assertNotEqual(state['action'], 'x360_leash')                           # left to drain
                            self.assertEqual(state['variables']['leash_won'], 0)
                        await call('playtest_close', session=session)
                    off = await call('playtest_start', path='leash.expproj', minigames=False)
                    self.assertEqual((await call('playtest_run', session=off['session']))['variables']['real'], 0)

    async def test_a_calendar_is_previewed_and_played_through_mcp(self):
        # Creator catch-up Stage 3 (2026-11-17).
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        from exp_runtime.creator.model import save_project
        sys.path.insert(0, str(Path(__file__).parent))
        from test_creator_calendar import story
        with tempfile.TemporaryDirectory() as directory:
            save_project(story(), Path(directory) / 'term.expproj')
            params = StdioServerParameters(command=sys.executable,
                args=['-m', 'exp_runtime.creator.mcp_server', '--workspace', directory], env=dict(os.environ))
            async with stdio_client(params) as (read, write):
                async with ClientSession(read, write) as client:
                    await client.initialize()

                    async def call(name, **arguments):
                        result = await client.call_tool(name, arguments)
                        self.assertFalse(result.isError, result.content)
                        return json.loads(result.content[0].text)
                    preview = await call('calendar_preview', path='term.expproj')
                    days = preview['calendars'][0]['days']
                    self.assertEqual(days[0]['date'], 'Monday, September 13')
                    started = await call('playtest_start', path='term.expproj', seed=1)
                    session = started['session']
                    state = await call('playtest_run', session=session)
                    for _ in range(3):
                        await call('playtest_input', session=session, action='tick', milliseconds=3000)
                        await call('playtest_input', session=session, action='continue')
                        state = await call('playtest_run', session=session)
                    self.assertEqual(state['calendar']['date'], 'Monday, September 13')
                    self.assertEqual([e['name'] for e in state['calendar']['today']], ['Class', 'Lunch', 'Secret'])
                    calendars = preview['calendars']
                    project = await call('project_get', path='term.expproj', view='full')
                    changed = json.loads(json.dumps(project['calendars']))
                    changed[0]['week_cards'] = True
                    await call('project_update', path='term.expproj', revision=project['revision'], changes={'calendars': changed})
                    self.assertTrue((await call('project_get', path='term.expproj', view='full'))['calendars'][0]['week_cards'])
                    await call('playtest_close', session=session)
                    del calendars


@unittest.skipUnless(find_spec('mcp'), 'Install the creator-mcp extra for MCP transport checks')
class CreatorMCPTests(unittest.IsolatedAsyncioTestCase):
    async def test_initialize_tools_resources_edit_export_debug_and_shutdown(self):
        from mcp import ClientSession, StdioServerParameters
        from mcp.client.stdio import stdio_client
        with tempfile.TemporaryDirectory() as directory:
            async def check():
                params = StdioServerParameters(command=sys.executable,
                    args=['-m', 'exp_runtime.creator.mcp_server', '--workspace', directory], env=dict(os.environ))
                async with stdio_client(params) as (read, write):
                    async with ClientSession(read, write) as client:
                        info = await client.initialize()
                        self.assertEqual(info.serverInfo.name, 'SHSHD Runtime Creator')    # this fork's own app name
                        tools = await client.list_tools()
                        self.assertIn('project_export_exp', {tool.name for tool in tools.tools})
                        for tool in tools.tools:
                            self.assertRegex(tool.name, r'^[a-z]+(?:_[a-z]+)+$')
                            # Python before 3.13 keeps a docstring's indentation: counted on every version
                            text = inspect.cleandoc(tool.description)
                            self.assertLess(len(text.encode()) + 8 * text.count('\n'), 1000, tool.name)
                            self.assertLess(len(json.dumps(tool.inputSchema).encode()), 5000)
                            self.assertIsNotNone(tool.annotations.readOnlyHint)
                            self.assertIsNotNone(tool.annotations.destructiveHint)
                            self.assertFalse(tool.annotations.openWorldHint)
                        schema = await client.read_resource('creator://schema')
                        self.assertIn('football', schema.contents[0].text)
                        async def call(name, **arguments):
                            result = await client.call_tool(name, arguments)
                            self.assertFalse(result.isError, result.content)
                            data = json.loads(result.content[0].text)
                            self.assertEqual(data, result.structuredContent)
                            return data
                        created = await call('project_create', path='story.expproj', game='cod')
                        edited = await call('graph_edit_node', path='story.expproj', revision=created['revision'],
                                            node_id='start', changes={'text': 'Created through MCP.'})
                        exported = await call('project_export_exp', path='story.expproj', destination='story.exp',
                                              revision=edited['revision'])
                        self.assertGreater(exported['bytes'], 100)
                        debug = await call('playtest_start', path='story.expproj')
                        result = await call('playtest_debug_step', session=debug['session'], step_node=False)
                        self.assertEqual(result['details']['text'], 'Created through MCP.')
                        await call('playtest_close', session=debug['session'])
                        example = await call('schema_get', example=True)
                        preview = await call('project_preview_edits', path='story.expproj', revision=edited['revision'],
                                             operations=example['operations'])
                        self.assertTrue(preview['validation']['valid'])
                        self.assertFalse(preview['applied'])
                        applied = await call('project_apply_edits', path='story.expproj', revision=edited['revision'],
                                             operations=example['operations'])
                        report = await call('playtest_run_scenario', path='story.expproj', scenario=example['scenario'])
                        self.assertTrue(report['passed'], report)
                        saved = await call('playtest_save_scenario', destination='branch.exptest', scenario=example['scenario'])
                        scenario = await call('playtest_get_scenario', path='branch.exptest')
                        self.assertEqual(scenario['scenario'], example['scenario'])
                        self.assertEqual(saved['revision'], scenario['revision'])
                        replay = await call('playtest_replay_scenario', path='story.expproj', scenario_path='branch.exptest')
                        self.assertEqual(replay, report)
                        protected = await client.call_tool('playtest_save_scenario',
                            dict(destination='branch.exptest', scenario=example['scenario']))
                        self.assertTrue(protected.isError)
                        await call('playtest_save_scenario', destination='branch.exptest', scenario=example['scenario'],
                                   replace_revision=saved['revision'])
                        invalid = await client.call_tool('playtest_save_scenario',
                            dict(destination='invalid.exptest', scenario=dict(seed=-1, steps=[])))
                        self.assertTrue(invalid.isError)
                        self.assertFalse((Path(directory) / 'invalid.exptest').exists())
                        stale = await client.call_tool('project_update', dict(path='story.expproj', revision=edited['revision'], changes={'title': 'old'}))
                        self.assertTrue(stale.isError)
                        self.assertEqual(json.loads(stale.content[0].text), stale.structuredContent)
                        self.assertEqual(stale.structuredContent['error']['code'], 'stale_revision')
                        # Oversized output remains fully retrievable, with its revision available immediately.
                        applied = await call('graph_edit_node', path='story.expproj', revision=applied['revision'],
                                             node_id='start', changes={'text': 'A' * 24000})
                        full = await call('graph_get_subgraph', path='story.expproj', node_id='start', depth=0)
                        self.assertTrue(full['truncated'])
                        self.assertEqual(full['revision'], applied['revision'])
                        pieces, offset = [], 0
                        while offset is not None:
                            piece = await call('result_read', result_id=full['result_id'], offset=offset)
                            pieces.append(piece['text']); offset = piece['next_offset']
                        self.assertEqual(json.loads(''.join(pieces))['nodes'][0]['text'], 'A' * 24000)
                        # Native candidate pages use the same object/result contract.
                        from exp_runtime.creator.compiler import _Assembler
                        from exp_runtime.exp import Metadata, encode_exp
                        assembler = _Assembler(); address = assembler.text('Native dialogue.'); assembler.emit(0x33)
                        (Path(directory) / 'native.exp').write_bytes(encode_exp({
                            1: Metadata(30000, 1, ('Native',) * 5).to_bytes(), 25001: assembler.finish()}))
                        await call('project_import_exp', source='native.exp', destination='native.expproj')
                        candidates = await call('native_find_text', path='native.expproj', script=25001, query='dialogue', limit=1)
                        self.assertEqual(candidates['candidates'][0]['address'], address)
                        self.assertEqual(candidates['total'], 1)
                        # Media remains an MCP image block, not a giant JSON/base64 string.
                        from test_creator import image_bytes
                        (Path(directory) / 'portrait.png').write_bytes(image_bytes())
                        await call('asset_import_image', path='story.expproj', revision=applied['revision'], source='portrait.png')
                        assets = await call('asset_list_project', path='story.expproj')
                        preview = await client.call_tool('asset_preview_image',
                            dict(path='story.expproj', resource=assets['assets'][0]['id'], size=32))
                        self.assertFalse(preview.isError, preview.content)
                        self.assertEqual(json.loads(preview.content[0].text), preview.structuredContent)
                        self.assertEqual(preview.content[1].type, 'image')
                        self.assertEqual(preview.content[1].mimeType, 'image/png')
                        bad = await client.call_tool('project_create', {'path': '../escape.expproj'})
                        self.assertTrue(bad.isError)
            await asyncio.wait_for(check(), 30)
