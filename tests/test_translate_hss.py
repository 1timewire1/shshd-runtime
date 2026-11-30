"""tools/translate hss.py on authored data (no High School Story content): a made-up chain of quests and scenes in HSS's
Lua idiom, translated to a creator Project and played through the production Session."""
import importlib.util
import io
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))
import hss  # noqa: E402

HAS_PIL = importlib.util.find_spec('PIL') is not None
SCRIPT = '''require "hss"
function outro_test_1(co)
hss.dlg(co,hss.A,"Hi, {YOU}. This is ~big~ news.")
hss.dlgA(co,hss.U,"Tell me.",4)
hss.showQuestComplete(co)
local choice = hss.showTextMenu(co, "What now?", "Run.|Stay.")
if (choice == 0) then
hss.setQuestProperty("ran", 1)
hss.dlg(co,"COACH","Run, then!")
else
hss.dlg(co,"COACH","Stay, then.")
end
hss.evt(co,"Tap the Store to buy more!", "")
hss.evt(co,"The bell rings.", "")
end
function intro_test_2(co)
hss.checkEnvironment({"QUEST_CHAR_1_NAME"})
hss.dlgA(co,hss.Q1,"On my way!",1)
end
function outro_test_2(co)
hss.evt(co,"{QUEST_CHAR_1_NAME} is back.", "")
hss.emitPrimaryCheckpoint("01")
end
hss.runOpt()
'''


class FakeGame(hss.Game):
    def __init__(self, renders=None, script=SCRIPT):
        quests = [
            dict(id='test_1', title='Big News, Part 1', quote='Talk to Autumn! (Tap her to talk.)',
                 quest_giver_reference_name='AUTUMN', end_script=dict(script_name='test.lua', scene_name='outro_test_1')),
            dict(id='test_2', title='Big News, Part 2', quote='Send someone!', quest_giver_reference_name='COACH',
                 start_script=dict(script_name='test.lua', quest_autoname=True),
                 end_script=dict(script_name='test.lua', quest_autoname=True)),
        ]
        config = dict(quest_chain_list=[dict(id='test', quest_list=quests)],
                      game_maker_character_list=[dict(reference_name='AUTUMN', name='Autumn'),
                                                 dict(reference_name='COACH', name='Coach Hal')],
                      character=dict(female_starting_names=['Ann', 'Bea'], male_starting_names=['Cal', 'Dov']))
        super().__init__(Path('.'), config)
        self.renders = renders or {}
        self.source = script

    def script(self, name):
        return self.source

    def render(self, reference):
        return self.renders.get(reference)


def render_png():
    from PIL import Image
    out = io.BytesIO()
    Image.new('RGBA', (160, 400), (200, 120, 90, 255)).save(out, 'PNG')
    return out.getvalue()


class HssTranslateTests(unittest.TestCase):
    def test_text_takes_emphasis_the_name_key_and_quest_picks(self):
        self.assertEqual(hss.story_text('Hi, {YOU}. ~Wow~', {}), 'Hi, $HSS_YOU. `Wow`')
        self.assertEqual(hss.story_text('{QUEST_CHAR_2_NAME} ran.', {2: 'Bea'}), 'Bea ran.')
        with self.assertRaises(hss.TranslateError):
            hss.story_text('{CONNECTED_CHARACTER_NAME} waves.', {})          # (H3)
        self.assertEqual(hss.request_text('Buy a bench! (From the Decorations Store.) Now.'), 'Buy a bench! Now.')

    def test_a_quest_pick_is_the_same_every_build(self):
        first = hss.quest_pick('test_2', 1, ['Ann', 'Bea'], ['Cal', 'Dov'])
        self.assertEqual(first, hss.quest_pick('test_2', 1, ['Ann', 'Bea'], ['Cal', 'Dov']))
        self.assertIn(first, ('Cal', 'Dov'))                                  # (odd slots from the male list)

    def test_scene_names_come_from_the_invocation_or_the_quest(self):
        self.assertEqual(hss.scene_name(dict(scene_name='outro_x'), 'q', 'outro'), 'outro_x')
        self.assertEqual(hss.scene_name(dict(quest_autoname=True), 'test_2', 'intro'), 'intro_test_2')
        self.assertIsNone(hss.scene_name(None, 'q', 'intro'))

    def test_a_chain_translates_in_quest_order(self):
        project, report = hss.translate(FakeGame(), 'test')
        self.assertEqual(project.title, 'Big News')
        self.assertEqual((report['quests'], report['missing']), (2, []))
        self.assertEqual(report['dropped'], ['Tap the Store to buy more!'])
        kinds = [n.kind for n in project.nodes]
        self.assertEqual(kinds[:4], ['background', 'text_branch', 'input', 'title'])   # (no portraits: no badges)
        lines = [(n.speaker, n.text) for n in project.nodes if n.kind == 'dialogue']
        self.assertEqual(lines[0], ('Autumn', 'Talk to Autumn!'))              # the request, its note left out
        self.assertIn(('$HSS_YOU', 'Tell me.'), lines)                          # the player: a named line
        self.assertIn(('Coach Hal', 'Run, then!'), lines)
        self.assertEqual(sum(1 for n in project.nodes if n.kind == 'notice'), 1)
        self.assertEqual(project.characters, [])                                # (no renders: named lines only)

    def test_unknown_calls_stop_the_build(self):
        game = FakeGame(script='function outro_test_1(co)\nhss.showChallenge(co, 0)\nend\n')
        with self.assertRaises(hss.TranslateError):
            hss.translate(game, 'test')

    @unittest.skipUnless(HAS_PIL, 'Pillow')
    def test_a_render_gives_a_portrait_and_the_episode_plays_to_the_end(self):
        from exp_runtime.creator import compile_project
        import playthrough
        project, _ = hss.translate(FakeGame(renders={'AUTUMN': render_png()}), 'test')
        self.assertEqual([c.name for c in project.characters], ['Autumn'])
        autumn = project.characters[0]
        # (her relationship badge hidden first thing, as the X360's and Surviving Hollywood's are)
        first = project.node(project.start)
        self.assertEqual((first.kind, first.character, first.params['hide']), ('relationship', autumn.id, True))
        sizes = {a.id: a.data[16:24] for a in project.assets if a.data}
        self.assertIn(autumn.portrait, sizes)
        self.assertIn(autumn.portrait + hss.HIRES_OFFSET, sizes)
        data = compile_project(project)
        for answer, said in ((0, 'Run, then!'), (1, 'Stay, then.')):
            record = playthrough.play(data, answers=[answer], name='Sam')
            self.assertEqual(record[-1], dict(kind='exit'))
            lines = [(e['speaker'], e['text']) for e in record if e['kind'] == 'line']
            self.assertIn(('Coach Hal', said), lines)
            self.assertIn(('Sam', 'Tell me.'), lines)
            self.assertIn(('', 'The bell rings.'), lines)
            pick = hss.quest_pick('test_2', 1, ['Ann', 'Bea'], ['Cal', 'Dov'])
            self.assertIn((pick, 'On my way!'), lines)
            self.assertIn(('', f'{pick} is back.'), lines)


if __name__ == '__main__':
    unittest.main()
