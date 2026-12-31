"""tools/translate hss.py on authored data (no High School Story content): made-up quest chains in HSS's Lua idiom,
translated to creator Projects and played through the production Session with the game store shared."""
import importlib.util
import io
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools' / 'translate'))
import hss  # noqa: E402

HAS_PIL = importlib.util.find_spec('PIL') is not None
SCRIPTS = {
    'one.lua': '''require "hss"
function outro_one_1(co)
hss.dlg(co,hss.A,"Hi, {YOU}. This is ~big~ news.")
hss.dlgA(co,hss.U,"Tell me.",4)
hss.showQuestComplete(co)
local choice = hss.showTextMenu(co, "What now?", "Run.|Stay.")
if (choice == 0) then
hss.setQuestProperty("ran", 1)
hss.dlg(co,"COACH","Run, then!")
else
hss.setQuestProperty("ran", 0)
hss.dlg(co,"COACH","Stay, then.")
end
if (hss.getCharacterGender("YOU") == hss.Gender.MALE) then
hss.dlg(co,hss.A,"Nice shirt, dude.")
end
hss.evt(co,"Tap the Store to buy more!", "")
hss.evt(co,"The bell rings.", "")
end
function intro_one_2(co)
hss.dlgA(co,hss.Q1,"On my way!",1)
end
function outro_one_2(co)
if (hss.getCharacterReferenceNameByProperty("QUEST_CHAR_1") == "AUTUMN") then
hss.evt(co,"Autumn is back.", "")
else
hss.evt(co,"{QUEST_CHAR_1_NAME} is back.", "")
end
local quick = hss.showTextMenu(co, "Quick!", "Duck!|Jump!", false, 4)
if (quick == 0) then
hss.evt(co,"You duck.", "")
elseif (quick == 1) then
hss.evt(co,"You jump.", "")
else
hss.evt(co,"Too slow.", "")
end
local roll = math.random(3)
if (helper_is_three(roll)) then
hss.evt(co,"A three!", "")
end
end
function helper_is_three(n)
if (n == 3) then
return true
end
return false
end
hss.runOpt()
''',
    'two.lua': '''require "hss"
function outro_two_1(co)
if (hss.getGameProperty("one_1", "ran") == 1) then
hss.evt(co,"You ran, back then.", "")
else
hss.evt(co,"You stayed, back then.", "")
end
if (hss.tutorialIsQuestFinished("one_2")) then
hss.evt(co,"One is done.", "")
end
if (hss.getDatingPartnerReferenceName("YOU") == "AUTUMN") then
hss.dlg(co,hss.A,"Hi, sweetie.")
end
end
hss.runOpt()
''',
}


def sent(**fields):
    return dict(type='COMPLETION_REQUIREMENT_SENT_CHARACTER', sent_character_requirement=dict(min_count=1, **fields))


class FakeGame(hss.Game):
    def __init__(self):
        one = [dict(id='one_1', title='Big News, Part 1', quote='Talk to Autumn! (Tap her to talk.)',
                    quest_giver_reference_name='AUTUMN', end_script=dict(script_name='one.lua', scene_name='outro_one_1')),
               dict(id='one_2', title='Big News, Part 2', quote='Send someone!', quest_giver_reference_name='COACH',
                    completion_requirements_list=dict(requirements=[
                        sent(requirement_type='CHAR_REQUIREMENT_TYPE_SEND_ON_QUEST_TYPED', type='JOCK')]),
                    start_script=dict(script_name='one.lua', quest_autoname=True),
                    end_script=dict(script_name='one.lua', quest_autoname=True))]
        two = [dict(id='two_1', title='Later', quote='', end_script=dict(script_name='two.lua', scene_name='outro_two_1'))]
        date = [dict(id='date_0001_walk_1', title='A Walk', quote='',
                     end_script=dict(script_name='two.lua', scene_name='outro_two_1'))]
        config = dict(quest_chain_list=[dict(id='one', quest_list=one), dict(id='two', quest_list=two),
                                        dict(id='date_0001_walk', quest_list=date, dating_reference_name='AUTUMN')],
                      game_maker_character_list=[dict(reference_name='AUTUMN', name='Autumn', gender='FEMALE', type='ARTIST'),
                                                 dict(reference_name='COACH', name='Coach Hal', gender='MALE', type='JOCK')],
                      character=dict(female_starting_names=['Ann', 'Bea'], male_starting_names=['Cal', 'Dov']))
        super().__init__(Path('.'), config)

    def script(self, name):
        if name not in SCRIPTS:
            raise hss.TranslateError(f'no script {name}')
        return SCRIPTS[name]

    def types(self):
        return ['UNASSIGNED', 'JOCK', 'NERD', 'PREP', 'ARTIST']


def keys_for(game):
    keys = hss.StoreKeys()
    keys.add(hss.scan(game))
    return keys


def bust_png(size):
    from PIL import Image
    out = io.BytesIO()
    Image.new('RGBA', size, (200, 120, 90, 255)).save(out, 'PNG')
    return out.getvalue()


class FakeArt:
    """hss_art.Art's place: the config's looks, and plain busts for each (what was asked for kept)."""

    def __init__(self, config):
        import hss_art
        self.looks, self.made = hss_art.Looks(config), []

    def busts(self, look):
        self.made.append(look)
        return [(bust_png((113, 128)), bust_png((226, 256)))] * 5


def play(project, answers, store=None):
    import playthrough
    from exp_runtime.creator import compile_project
    session = playthrough.session(compile_project(project))
    session.share_store(store if store is not None else {})
    record = []
    playthrough.steps(session, list(answers), 'Sam', 5000, record)
    return record


class HssTextTests(unittest.TestCase):
    def test_text_takes_emphasis_the_name_key_and_tokens(self):
        self.assertEqual(hss.story_text('Hi, {YOU}. ~Wow~'), 'Hi, $HSS_YOU. `Wow`')
        self.assertEqual(hss.story_text('{QUEST_CHAR_2_NAME} ran.', {'QUEST_CHAR_2_NAME': '$HSS_Q2'}), '$HSS_Q2 ran.')
        with self.assertRaises(hss.TranslateError):
            hss.story_text('{SOMEONE_NAME} waves.')
        self.assertEqual(hss.request_text('Buy a bench! (From the Decorations Store.) Now.'), 'Buy a bench! Now.')

    def test_the_games_store_is_an_instruction_and_a_story_store_is_not(self):
        self.assertTrue(hss.INSTRUCTION.search('Tap the Store to buy more!'))
        self.assertTrue(hss.INSTRUCTION.search('Click here.'))
        self.assertFalse(hss.INSTRUCTION.search('One quick trip to the toy store later...'))
        self.assertFalse(hss.INSTRUCTION.search('At the store...'))
        # (the game's buttons, but not a tap or click in the story)
        for note in ("To buy a plot of land, just tap on one of the For Sale signs!", "Tap the button below to go there!",
                     "Tap 'Go Now' to leave the game!", "For more information, click the link below!",
                     "To check this feature out, tap on a person, then tap the 'Clothing' button!"):
            self.assertTrue(hss.INSTRUCTION.search(note), note)
        for line in ('When the song ends, you feel someone tap you on the shoulder.', 'You feel a tap on your shoulder.',
                     'You steel yourself as you tap out a text to Mia.', 'With a click, sparks fly!',
                     'Nishan reaches over to tap the eject button.', 'You tap your foot on the UP button!'):
            self.assertFalse(hss.INSTRUCTION.search(line), line)

    def test_scene_names_come_from_the_invocation_or_the_quest(self):
        self.assertEqual(hss.scene_name(dict(scene_name='outro_x'), 'q', 'outro'), 'outro_x')
        self.assertEqual(hss.scene_name(dict(quest_autoname=True), 'one_2', 'intro'), 'intro_one_2')
        self.assertIsNone(hss.scene_name(None, 'q', 'intro'))

    def test_a_draft_chain_is_its_sources_quests_playing_the_drafts_scenes(self):
        send = {'type': 'COMPLETION_REQUIREMENT_SENT_CHARACTER',
                'sent_character_requirement': {'requirement_type': 'CHAR_REQUIREMENT_TYPE_SEND_ON_QUEST_NAMED',
                                               'character_reference_name': 'YOU', 'min_count': 1}}
        script = {'script_name': 'real.lua', 'quest_autoname': True}
        real = {'id': 'real', 'quest_list': {'quests': [
            dict(id=f'real_{n}', title=f'Real, Part {n}', start_script=script, end_script=script,
                 viewing_requirements={'completed_quests': [f'real_{n - 1}']},
                 completion_requirements_list={'requirements': [send]}) for n in (1, 2, 3)]}}
        draft = hss.draft_chain([real], 'draft', 'real', range(2, 4), 'draft.lua', 'The Draft', no_outro={2},
                                extra_picks={3: 1})
        first, second = draft['quest_list']['quests']
        self.assertEqual((first['id'], first['title'], second['title']), ('draft_2', 'The Draft, Part 1', 'The Draft, Part 2'))
        self.assertEqual(first['start_script'], {'script_name': 'draft.lua', 'quest_autoname': True})
        self.assertNotIn('end_script', first)
        self.assertNotIn('viewing_requirements', first)
        self.assertEqual(hss.scene_name(second['end_script'], second['id'], 'outro'), 'outro_draft_3')
        self.assertEqual(len(second['completion_requirements_list']['requirements']), 2)
        self.assertEqual(len(real['quest_list']['quests'][2]['completion_requirements_list']['requirements']), 1)
        self.assertEqual(hss.chain_title(draft['quest_list']['quests']), 'The Draft')

    def test_a_classmates_name_is_the_same_every_build(self):
        names = {'female': ['Ann', 'Bea'], 'male': ['Cal', 'Dov']}
        first = hss.classmate_name('one_2/1', 'male', names)
        self.assertEqual(first, hss.classmate_name('one_2/1', 'male', names))
        self.assertIn(first, ('Cal', 'Dov'))


class StoreKeyTests(unittest.TestCase):
    def test_a_scan_finds_what_other_chains_read_and_keys_only_grow(self):
        game = FakeGame()
        scan = hss.scan(game)
        self.assertEqual((scan.flags, scan.finished), ({('one_1', 'ran')}, {'one_2'}))
        self.assertEqual(scan.partners, ['AUTUMN'])
        keys = hss.StoreKeys()
        keys.add(scan)
        flag, autumn = keys.flag('one_1', 'ran'), keys.code('AUTUMN')
        later = hss.Scan(flags={('aaa_1', 'x')}, references={'AARON'})     # (sorts first, but comes after)
        self.assertEqual(keys.add(later), 2)
        self.assertEqual((keys.flag('one_1', 'ran'), keys.code('AUTUMN')), (flag, autumn))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'keys.json'
            keys.save(path)
            again = hss.StoreKeys.load(path)
        self.assertEqual((again.flags, again.codes, again.partners), (keys.flags, keys.codes, keys.partners))
        self.assertEqual((keys.code('YOU'), keys.code('')), (hss.CODE_YOU, hss.CODE_NONE))


class TranslateTests(unittest.TestCase):
    def setUp(self):
        self.game = FakeGame()
        self.keys = keys_for(self.game)

    def translate(self, chain):
        return hss.translate(self.game, chain, keys=self.keys, art=False)

    def test_a_paid_answers_price_in_rings_is_left_out(self):
        # audit TRN-8: two answers showed it. Another of the game's marks stops the build.
        from unittest import mock
        for answer, stops in (('[rings:15]Run.', False), (' [rings:10] Run.', False), ('[gems:3]Run.', True)):
            scripts = dict(SCRIPTS, **{'one.lua': SCRIPTS['one.lua'].replace('"Run.|Stay."', f'"{answer}|Stay."')})
            self.game = FakeGame()                                  # (it keeps the scripts it has read)
            with self.subTest(answer), mock.patch.dict(SCRIPTS, scripts):
                if stops:
                    with self.assertRaisesRegex(hss.TranslateError, 'a mark of the game'):
                        self.translate('one')
                else:
                    options = [[o['text'] if isinstance(o, dict) else o.text for o in n.options]
                               for n in self.translate('one')[0].nodes if n.text == 'What now?']
                    self.assertEqual(options, [['Run.', 'Stay.']])

    def test_a_scene_missing_from_its_script_is_told_from_the_ones_that_never_were(self):
        report = dict(missing=['intro_autumn_4', 'outro_x'])                     # audit TRN-7
        self.assertEqual(hss.unknown_missing('sec_autumn', report), ['outro_x'])
        self.assertEqual(hss.unknown_missing('one', report), ['intro_autumn_4', 'outro_x'])

    def test_a_chain_opens_with_the_setup_and_plays_its_quests_in_order(self):
        project, report = self.translate('one')
        self.assertEqual(project.title, 'Big News')
        self.assertEqual((report['quests'], report['missing'], report['dropped']), (2, [], ['Tap the Store to buy more!']))
        choices = [n.text for n in project.nodes if n.kind == 'choice']
        # gender, then each gender's type and each type's look (no art: a choice of five); no partner (the date nights',
        # or a main chapter's past the first: DateNightTests)
        self.assertEqual(choices[:3], [hss.SETUP_GENDER[0], hss.SETUP_TYPE, hss.SETUP_LOOK])
        self.assertEqual((choices.count(hss.SETUP_TYPE), choices.count(hss.SETUP_LOOK)), (2, 6))
        self.assertNotIn(hss.SETUP_PARTNER, choices)
        lines = [(n.speaker, n.text) for n in project.nodes if n.kind == 'dialogue']
        self.assertEqual(lines[0], ('Autumn', 'Talk to Autumn!'))              # the request, its note left out
        self.assertIn(('$HSS_YOU', 'Tell me.'), lines)                          # the player: a named line
        self.assertIn(('$HSS_Q1', 'On my way!'), lines)                         # a pick: its name key
        self.assertEqual(project.characters, [])                                # (no art: named lines only)

    def test_a_chains_corrections_file_is_carried_and_the_script_kept_as_written(self):
        import tempfile
        from exp_runtime.creator import compile_project
        from exp_runtime.episode_corrections import RESOURCE, digest, episode_corrections
        from exp_runtime.exp import ExpArchive
        project, _ = self.translate('one')
        plain = ExpArchive(compile_project(project))
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(hss.add_corrections(project, 'one', None), [])
            self.assertEqual(hss.add_corrections(project, 'one', folder), [])            # (no file for the chain)
            self.assertEqual(project.corrections, {})
            Path(folder, 'one.json').write_text(json.dumps({'Tell me.': 'Tell me!', 'Gone since.': 'Gone.'}), encoding='utf-8')
            self.assertEqual(hss.add_corrections(project, 'one', folder), ['Gone since.'])     # reported
            Path(folder, 'two.json').write_text(json.dumps({'Tell me.': 'Tell me\u2026'}), encoding='utf-8')
            with self.assertRaisesRegex(hss.TranslateError, 'two.json'):                       # (audit TRN-3)
                hss.add_corrections(project, 'two', folder)
        fixed = ExpArchive(compile_project(project))
        self.assertEqual(episode_corrections(fixed), {digest('Tell me.'): ((7, 8, '!'),)})
        self.assertIsNone(episode_corrections(plain))
        for resource in plain.entries:
            if resource != 2:                                                            # (2: the Creator's own record)
                self.assertEqual(plain.read(resource), fixed.read(resource), resource)

    def test_a_property_another_chain_reads_is_stored_and_read_back(self):
        flag = self.keys.flag('one_1', 'ran')
        one, _ = self.translate('one')
        self.assertTrue(any(n.kind == 'score' and n.params['key'] == flag for n in one.nodes))
        finished = self.keys.finished['one_2']
        self.assertTrue(any(n.kind == 'score' and n.params['key'] == finished for n in one.nodes))
        two, _ = self.translate('two')
        branches = [n.params['expression'] for n in two.nodes if n.kind == 'branch']
        self.assertIn(f'({hss.prop(flag)} == 1)', branches)
        self.assertIn(hss.prop(finished), branches)

    def test_a_timed_menu_times_out_to_a_hidden_answer_and_math_random_rolls(self):
        project, _ = self.translate('one')
        quick = next(n for n in project.nodes if n.kind == 'choice' and n.text == 'Quick!')
        self.assertEqual((quick.timeout_ms, quick.timeout_option, len(quick.options)), (4000, 2, 3))
        self.assertEqual(quick.options[2].condition, '0')
        roll = next(n for n in project.nodes if n.kind == 'random')
        self.assertEqual(roll.params['bound'], 3)

    def test_a_staged_menu_take_answers_a_menu_without_asking(self):
        # (2026-12-05: 12 Angry Classmates' "Have you met Kallie?" is about the game, not the story)
        staging = {'scenes': {'outro_one_2': {'menu_take': {'Quick!': 'Jump!'}}}}
        project, _ = hss.translate(self.game, 'one', keys=self.keys, art=False, staging=staging)
        self.assertFalse([n for n in project.nodes if n.kind == 'choice' and n.text == 'Quick!'])
        record = play(project, [1, 2, 3, 1, 1, 1], {})
        lines = [e['text'] for e in record if e['kind'] == 'line']
        self.assertIn('You jump.', lines)
        self.assertNotIn('You duck.', lines)
        with self.assertRaises(hss.TranslateError):
            hss.translate(self.game, 'one', keys=self.keys, art=False,
                          staging={'scenes': {'outro_one_2': {'menu_take': {'Quick!': 'Hide!'}}}})

    def test_a_staged_as_pick_sends_an_earlier_quests_classmate(self):
        # (2026-12-05: The Transfer Student's Part 4 goes on with Part 3's actor and emo)
        seed = 'earlier_3/2'
        staging = {'picks': {'one_2': {'1': {'as': seed}}, 'earlier_3': {'2': {'gender': 'female'}}}}
        project, _ = hss.translate(self.game, 'one', keys=self.keys, art=False, staging=staging)
        names = {n.text for n in project.nodes if n.kind == 'set_text' and n.params.get('key') == '$HSS_Q1'}
        expected = hss.classmate_name(seed, 'female', {g: self.game.names(g) for g in ('female', 'male')})
        self.assertIn(expected, names)
        self.assertNotIn('Cal', names)

    def test_a_typed_pick_the_scene_tests_by_name_is_a_choice(self):
        project, _ = self.translate('one')
        who = next(n for n in project.nodes if n.kind == 'choice' and n.text == hss.WHO_GOES)
        # (the other option names the classmate it sends, and what they are: owner, 2026-12-01)
        self.assertEqual([o.text for o in who.options], ['Autumn', 'Cal (a Jock)'])
        name = next(n.text for n in project.nodes if n.kind == 'set_text' and n.params.get('key') == '$HSS_Q1'
                    and n.text != 'Autumn')
        self.assertEqual(name, 'Cal')                                           # (the one the option named)

    def test_a_staged_choose_pick_is_the_players_answer(self):
        # (owner, 2026-12-04: a prompt to choose a person, Mia's "cutest in school", shouldn't pick one for the player)
        staging = {'picks': {'one_2': {'1': {'choose': True, 'ask': 'Who goes long?'}}}}
        project, _ = hss.translate(self.game, 'one', keys=self.keys, art=False, staging=staging)
        who = next(n for n in project.nodes if n.kind == 'choice' and n.text == 'Who goes long?')
        labels = [o.text for o in who.options]
        # the name the scene tests, then two classmates of the slot's type, a guy and a girl
        self.assertEqual(labels[0], 'Autumn')
        self.assertEqual(len(labels), 3)
        self.assertTrue(all(label.endswith(' (a Jock)') for label in labels[1:]))
        self.assertEqual(len(set(labels)), 3)
        self.assertFalse([n for n in project.nodes if n.kind == 'choice' and n.text == hss.WHO_GOES])
        # each classmate answer sets the name it showed
        names = {n.text for n in project.nodes if n.kind == 'set_text' and n.params.get('key') == '$HSS_Q1'}
        self.assertEqual(names, {'Autumn'} | {label.split(' (')[0] for label in labels[1:]})
        # (it plays: the second answer's classmate is the one the outro names)
        record = play(project, [1, 2, 3, 1, 1, 1], {})
        lines = [e['text'] for e in record if e['kind'] == 'line']
        self.assertIn(f"{labels[1].split(' (')[0]} is back.", lines)

    def test_the_school_members_are_whom_the_main_chapters_reward(self):
        game = FakeGame()
        game.config['quest_chain_list'].append(dict(id='prim_0002_x', quest_list=[
            dict(id='prim_0002_x_1', title='X', quote='', reward_list=[
                dict(reward_type='NAMED_CHARACTER', character_reference_name='COACH')])]))
        game = hss.Game(Path('.'), game.config)
        self.assertEqual(hss.school_members(game), {'AUTUMN': (0, 0), 'COACH': (2, 0)})

    def test_a_long_choice_pages_six_at_a_time(self):
        builder = hss.Builder.__new__(hss.Builder)
        nodes = []

        def choice(title, answers, **_):
            nodes.append(list(answers))
            return [[(len(nodes), ('option', i))] for i in range(len(answers))]
        builder.choice, builder.link, builder.pending = choice, lambda target: None, []
        exits = hss.paged_choice(builder, 'Who?', [f'P{i}' for i in range(9)])
        self.assertEqual(nodes, [['P0', 'P1', 'P2', 'P3', 'P4', 'P5', hss.MORE], ['P6', 'P7', 'P8', hss.MORE]])
        self.assertEqual(len(exits), 9)
        self.assertEqual(exits[7], [(2, ('option', 1))])

    def test_a_date_chain_no_longer_asks_to_start_dating(self):
        # (a named date counts for real only while you date them: HSS_SIDE_CONTENT_PLAN.md 5a, owner 2026-12-04)
        project, _ = self.translate('date_0001_walk')
        self.assertFalse([n for n in project.nodes if n.kind == 'choice' and n.text.startswith('Start dating')])

    def test_a_shuffled_timed_menu_is_shuffled_at_build_time(self):
        # (the native shuffle keeps the rows' shown flags in place: the timer's hidden "..." took a real answer's row in
        # The Cybersmiler; owner, 2026-12-08)
        SCRIPTS['one.lua'], before = SCRIPTS['one.lua'].replace('"Duck!|Jump!", false, 4', '"Duck!|Jump!", true, 4'), \
            SCRIPTS['one.lua']
        try:
            project, _ = self.translate('one')
        finally:
            SCRIPTS['one.lua'] = before
        quick = next(n for n in project.nodes if n.kind == 'choice' and n.text == 'Quick!')
        self.assertFalse(quick.params['shuffle'])
        self.assertEqual(sorted(o.text for o in quick.options[:2]), ['Duck!', 'Jump!'])
        self.assertEqual((quick.options[2].text, quick.options[2].condition, quick.timeout_option), ('...', '0', 2))
        jump = [o.text for o in quick.options].index('Jump!')
        record = play(project, [1, 2, 3, 1, 0, jump])
        self.assertIn('You jump.', [e['text'] for e in record if e['kind'] == 'line'])

    def test_a_date_is_titled_with_whom_and_opens_with_what_if_unless_you_date_them(self):
        # (owner, 2026-12-08: "The Art of Love: A Date With Autumn" in the lists, the title card the title alone; a Date
        # whose script has no "what if" opening of its own gets HSS's, unless you date them)
        project, _ = self.translate('date_0001_walk')
        self.assertEqual(project.title, 'A Walk: A Date With Autumn')
        self.assertEqual([n.text for n in project.nodes if n.kind == 'title'], ['A Walk'])
        opening = hss.story_text(hss.WHAT_IF.format(name='Autumn'))

        def lines(store):
            store.update({hss.KEY_GENDER: 1, hss.KEY_TYPE: 1, hss.KEY_LOOK: 1})
            return [e['text'] for e in play(project, [], store) if e['kind'] == 'line']
        self.assertEqual(lines({})[0], opening)
        self.assertNotIn(opening, lines({hss.KEY_PARTNER: self.keys.code('AUTUMN')}))
        self.assertEqual(self.translate('one')[0].title, 'Big News')       # (not a Date)

    def test_the_story_offers_dates_only_with_those_at_your_school(self):
        # (owner, 2026-12-08: The Party Girl offered Max, Mia and Kara, Hearst's; Mia once she joins, Max and Kara once
        # their own Date has come)
        import types
        from unittest import mock
        episode = types.SimpleNamespace(game=self.game, keys=types.SimpleNamespace(partners=['AUTUMN', 'MIA', 'MAX']),
                                        chain=self.game.chain('one'))
        with mock.patch.object(hss, 'first_chapters', return_value={'AUTUMN': 1, 'MIA': 2, 'MAX': 2}), \
                mock.patch.object(hss, 'school_members', return_value={'AUTUMN': (0, 0), 'MIA': (7, 4)}), \
                mock.patch.object(hss, 'own_date_chapters', return_value={'MAX': 53}):
            self.assertEqual(hss.date_candidates(episode, 4), ['AUTUMN'])
            self.assertEqual(hss.date_candidates(episode, 8), ['AUTUMN', 'MIA'])
            self.assertEqual(hss.date_candidates(episode, 54), ['AUTUMN', 'MIA', 'MAX'])

    def test_episodes_play_to_the_end_and_carry_the_store(self):
        store = {}
        # setup: Guy, Prep, the fourth look; then Stay; the pick: Autumn; the quick menu: Jump
        record = play(self.translate('one')[0], [1, 2, 3, 1, 0, 1], store)
        self.assertEqual(record[-1], dict(kind='exit'))
        lines = [(e['speaker'], e['text']) for e in record if e['kind'] == 'line']
        self.assertIn(('Coach Hal', 'Stay, then.'), lines)
        self.assertIn(('Autumn', 'Nice shirt, dude.'), lines)                   # (a guy: the gender asked)
        self.assertIn(('', 'Autumn is back.'), lines)
        self.assertIn(('', 'You jump.'), lines)
        self.assertEqual(store[hss.KEY_GENDER], 2)
        self.assertNotIn(hss.KEY_PARTNER, store)                                # (single until a date night)
        self.assertEqual(store[hss.KEY_TYPE], self.game.types().index('PREP'))
        self.assertEqual(store[hss.KEY_LOOK], 28)                               # (the guys' Prep row: 25-29)
        store[hss.KEY_PARTNER] = self.keys.code('AUTUMN')                       # (as a date night would)
        record = play(self.translate('two')[0], [], store)               # (no setup the second time)
        lines = [(e['speaker'], e['text']) for e in record if e['kind'] == 'line']
        self.assertEqual(lines[:3], [('', 'You stayed, back then.'), ('', 'One is done.'), ('Autumn', 'Hi, sweetie.')])
        self.assertFalse([e for e in record if e['kind'] == 'choice'])

    def test_unknown_calls_stop_the_build(self):
        SCRIPTS['bad.lua'] = 'function outro_bad(co)\nhss.showChallenge(co, 0)\nend\n'
        try:
            game = FakeGame()
            game.config['quest_chain_list'][0]['quest_list'][0]['end_script'] = dict(script_name='bad.lua',
                                                                                     scene_name='outro_bad')
            with self.assertRaises(hss.TranslateError):
                hss.translate(game, 'one', keys=self.keys, art=False)
        finally:
            del SCRIPTS['bad.lua']

    @unittest.skipUnless(HAS_PIL, 'Pillow')
    def test_with_art_the_player_picks_a_look_and_speaks_over_it(self):
        game = FakeGame()
        game.cast()['AUTUMN'].update(skin='female_skin_pink.png', face='female_face_cute.png',
                                     outfit='female_outfit_autumn.png', hair_style='female_hair_x.png', hair_color='red')
        art = FakeArt(game.config)
        project, _ = hss.translate(game, 'one', keys=self.keys, art=art)
        names = {c.id: c.name for c in project.characters}
        self.assertEqual((names['you'], names['autumn']), ('$HSS_YOU', 'Autumn'))
        # (the player on the left and turned, as SHS shows its player: the episode names them its player, service 74)
        speakers = [n for n in project.nodes if n.kind == 'speakers']
        self.assertEqual([(n.params['player'], n.params['narrator']) for n in speakers], [('you', '')])
        self.assertEqual(sum(1 for key in names if key.startswith('look')), 30)     # (the six pickers' looks)
        self.assertNotIn('coach', names)                    # (no look in the config: a named line)
        pickers = [n for n in project.nodes if n.kind == 'picker']
        self.assertEqual([len(n.params['characters']) for n in pickers], [5] * 6)
        # the player's portrait follows the stored look: one character_art per preset, each its bank
        arts = [n for n in project.nodes if n.kind == 'character_art' and n.character == 'you']
        self.assertEqual([n.asset for n in arts], [hss.PORTRAIT_BASE + 5 * i for i in range(30)])
        # a pick speaks over a portrait too: each pick turns its slot's character to whoever went (one_2's typed Jock
        # pick: Autumn, or a classmate of the type, whose clique has no look here: one of the dates' pool)
        picks = [n for n in project.nodes if n.kind == 'character_art' and n.character == 'q1']
        self.assertEqual(len(picks), 2)
        self.assertEqual(picks[0].asset, hss.PORTRAIT_BASE + 5 * 30)                # (Autumn's)
        line = next(n for n in project.nodes if n.kind == 'dialogue' and n.text == 'On my way!')
        self.assertEqual((line.character, names['q1']), ('q1', '$HSS_Q1'))
        # every portrait is the HSS add-on's (H4e): named, not carried, and the episode needs the add-on
        self.assertFalse([a for a in project.assets if a.data])
        held = {a.id for a in project.assets if a.addon == hss.ADDON_ID}
        autumn = next(c for c in project.characters if c.id == 'autumn')
        self.assertEqual(autumn.portrait, hss.PORTRAIT_BASE + 5 * 30)                # (the first dressed cast after the presets)
        self.assertTrue({autumn.portrait + i for i in range(5)} <= held)
        self.assertEqual(project.addons, [{'id': hss.ADDON_ID, 'revision': hss.ADDON_REVISION}])
        self.assertEqual(art.made, [])                                               # (no portrait drawn for an episode)
        # badges hidden for the speakers only
        badges = [n.character for n in project.nodes if n.kind == 'relationship']
        self.assertEqual(sorted(badges), ['autumn', 'q1', 'you'])
        store = {}
        record = play(project, [1, 2, 1, 0, 1], store)    # (the picker takes its first look)
        self.assertEqual(record[-1], dict(kind='exit'))
        self.assertEqual(store[hss.KEY_LOOK], 25)
        you = next(e for e in record if e['kind'] == 'line' and e['text'] == 'Tell me.')
        self.assertEqual((you['speaker'], you['expression']), ('Sam', 4))


class QuestPickTests(unittest.TestCase):
    """The owner's quest-pick review (2026-12-01): one name a look, and a quest's picks each a different face."""

    def episode(self, pick_looks):
        game = FakeGame()
        game.config['character'].update(male_customization_config=dict(
            skins=['male_skin_a.png'], faces=['male_face_x.png'], hair_styles=['male_hair_y.png']),
            female_customization_config=dict(skins=['female_skin_a.png'], faces=['female_face_x.png'],
                                             hair_styles=['female_hair_y.png']),
            female_starting_names=[f'Ann{n}' for n in range(30)],
            male_starting_names=['Hal'] + [f'Cal{n}' for n in range(30)])
        game.cast()['AUTUMN'].update(skin='female_skin_a.png', face='female_face_x.png',
                                     outfit='female_outfit_autumn.png', hair_style='female_hair_y.png', hair_color='red')
        keys = keys_for(game)
        keys.generics, keys.pick_looks = ['_JOCK_'], list(pick_looks)
        return hss.Episode(game, keys, game.chain('one'), FakeArt(game.config))

    def test_each_look_goes_by_one_name(self):
        episode = self.episode(['JOCK/male/0', 'JOCK/female/0'])
        names = episode.look_names
        self.assertEqual(names['AUTUMN'], 'Autumn')
        jock = hss.classmate_name('_JOCK_', hss.generic_gender('_JOCK_'), episode.game_names)
        self.assertEqual(names['_JOCK_'], jock)                     # (the clique classmate's own name)
        # (the pool's and the picks' looks: names nobody else has, while the two a gender last)
        pooled = [names[k] for k, _, _ in episode.table.entries if k.startswith(('date/', 'pick/'))]
        self.assertEqual(len(set(pooled[:3])), 3)
        self.assertNotIn(jock, pooled[:3])
        # (nobody takes a word of a cast member's name: Coach Hal, though he has no look)
        self.assertNotIn('Hal', names.values())

    def test_the_owners_swaps_trade_two_looks_names(self):
        episode = self.episode([])
        a, b = (episode.look_names[f'date/female/{n}'] for n in (0, 1))
        swaps = hss.NAME_SWAPS
        try:
            hss.NAME_SWAPS = ((a, b),)
            names = hss.look_names(episode.table, episode.game_names)
        finally:
            hss.NAME_SWAPS = swaps
        self.assertEqual((names['date/female/0'], names['date/female/1']), (b, a))

    def test_past_the_starting_names_the_looks_take_more_names_then_share(self):
        game = FakeGame()
        game.config['character'].update(male_customization_config=dict(
            skins=['male_skin_a.png'], faces=['male_face_x.png'], hair_styles=['male_hair_y.png']),
            female_starting_names=['Ann'], male_starting_names=['Cal', 'Dov'])
        keys = keys_for(game)
        episode = hss.Episode(game, keys, game.chain('one'), FakeArt(game.config))
        male = [episode.look_names[k] for k, _, _ in episode.table.entries if k.startswith('date/male/')]
        more = list(hss.MORE_NAMES['male'])
        # (the game's two first, then the owner's names in order, then the fewest-used again)
        self.assertEqual(sorted(male[:2]), ['Cal', 'Dov'])
        self.assertEqual(male[2:2 + len(more)], more)
        self.assertEqual(len(set(male)), 2 + len(more))

    @unittest.skipUnless(HAS_PIL, 'Pillow')
    def test_a_pick_that_is_the_player_speaks_on_the_players_side(self):
        # (owner, 2026-12-08: The Party Girl's "Are these girls bothering you, Payton?" is HSS sending the player, but
        # its line stood on the right, the pick's side; a pick that can be the player, whoever dates someone, branches)
        def lines(requirement):
            game = FakeGame()
            quest = game.chain('one')['quest_list'][1]
            quest['completion_requirements_list'] = dict(requirements=[requirement])
            project, _ = hss.translate(game, 'one', keys=keys_for(game), art=FakeArt(game.config))
            return [n.character for n in project.nodes if n.kind == 'dialogue' and n.text == 'On my way!']
        self.assertEqual(lines(sent(requirement_type='CHAR_REQUIREMENT_TYPE_SEND_ON_QUEST_NAMED',
                                    character_reference_name='YOU')), ['you'])
        self.assertEqual(sorted(lines(sent(requirement_type='CHAR_REQUIREMENT_TYPE_SEND_ON_QUEST_DATING',
                                           dating_reference_name='AUTUMN'))), ['q1', 'you'])
        self.assertEqual(lines(sent(requirement_type='CHAR_REQUIREMENT_TYPE_SEND_ON_QUEST_TYPED', type='JOCK')), ['q1'])

    @staticmethod
    def star_game(*slots):
        """FakeGame with two JOCK All-Stars (Blake, Jade), each with a recruit part, and chain 'three' sending for
        `slots`: (part, gender or None[, 'generic'])"""
        game = FakeGame()
        game.config['game_maker_character_list'] += [
            dict(reference_name='BLAKE', name='Blake', gender='MALE', type='JOCK'),
            dict(reference_name='JADE', name='Jade', gender='FEMALE', type='JOCK')]
        game.config['quest_chain_list'] += [
            dict(id=f'upsell_0002_{who}recruit', quest_list=[dict(
                id=f'upsell_0002_{who}recruit_1', title='Joins', quote='', completion_requirements_list=dict(
                    requirements=[dict(type='COMPLETION_REQUIREMENT_HAS_CHARACTER', character_requirement=dict(
                        requirement_type='CHAR_REQUIREMENT_TYPE_NAMED', character_reference_name=who.upper()))]),
                end_script=dict(script_name='two.lua', scene_name='outro_two_1'))]) for who in ('blake', 'jade')]

        def requirement(gender, kind='typed'):
            fields = {'gender': gender} if gender else {}
            if kind == 'typed':
                return sent(requirement_type='CHAR_REQUIREMENT_TYPE_SEND_ON_QUEST_TYPED', type='JOCK', **fields)
            return sent(requirement_type='CHAR_REQUIREMENT_TYPE_SEND_ON_QUEST_GENERIC', **fields)
        quests = [dict(id=f'three_{slot[0]}', title=f'Three, Part {slot[0]}', quote='',
                       completion_requirements_list=dict(requirements=[requirement(*slot[1:])]),
                       start_script=dict(script_name='one.lua', scene_name='intro_one_2')) for slot in slots]
        game.config['quest_chain_list'].append(dict(id='three', quest_list=quests))
        game.config.pop('_cast', None)
        return game

    def star_speakers(self, game, joined):
        keys = keys_for(game)
        project, report = hss.translate(game, 'three', keys=keys, art=FakeArt(game.config))
        store = {hss.KEY_GENDER: 1, hss.KEY_TYPE: 1, hss.KEY_LOOK: 1}
        store.update({keys.finished[hss.all_stars(game)[r]]: 1 for r in joined})
        return [e['speaker'] for e in play(project, [], store) if e['kind'] == 'line' and e['text'] == 'On my way!'], report

    def test_an_all_star_who_joined_goes_in_a_classmates_place_once_an_episode(self):
        # (owner, 2026-12-08: a recruited All-Star of the slot's clique goes, as HSS let you send them; automatic, once an
        # episode each, only after their guest story's recruit part; a slot whose quest asks a gender keeps it)
        game_with, speakers = self.star_game, self.star_speakers
        game = game_with((1, None), (2, None), (3, None))
        self.assertEqual(list(hss.all_stars(game)), ['BLAKE', 'JADE'])
        said, report = speakers(game, [])
        self.assertEqual(len(said), 3)
        self.assertFalse({'Blake', 'Jade'} & set(said))                 # (nobody has joined: the classmates)
        self.assertEqual([s[2] for s in report['star_slots']], ['BLAKE', 'JADE'] * 3)
        said, _ = speakers(game, ['BLAKE'])
        self.assertEqual(said[0], 'Blake')
        self.assertNotIn('Blake', said[1:])                              # (once an episode)
        said, _ = speakers(game, ['BLAKE', 'JADE'])
        self.assertEqual(said[:2], ['Blake', 'Jade'])
        self.assertNotIn(said[2], ('Blake', 'Jade'))
        # (a quest that asks for a girl takes Jade only)
        said, report = speakers(game_with((1, 'FEMALE')), ['BLAKE', 'JADE'])
        self.assertEqual((said, [s[2] for s in report['star_slots']]), (['Jade'], ['JADE']))
        # (HSS's cameo check answers whether they've joined)
        episode = hss.Episode(game, keys_for(game), game.chain('three'), art=False)
        self.assertIn('prop(', episode.admitted('BLAKE'))
        self.assertEqual(episode.admitted('AUTUMN'), '1')

    def test_one_all_star_an_episode_goes_for_any_student(self):
        # (owner, 2026-12-08: a slot for any student tries the All-Stars too, but only one such an episode, those of
        # the cliques the game sends for least first, turned by the episode, so they aren't overused)
        game = self.star_game((1, None, 'generic'), (2, None, 'generic'), (3, None))
        said, report = self.star_speakers(game, [])
        self.assertFalse({'Blake', 'Jade'} & set(said))
        self.assertEqual({s[3] for s in report['star_slots']}, {'generic', 'typed'})
        said, _ = self.star_speakers(game, ['BLAKE'])
        self.assertEqual(said[0], 'Blake')
        self.assertNotIn('Blake', said[1:])                              # (one any-student swap; Blake once)
        said, _ = self.star_speakers(game, ['BLAKE', 'JADE'])
        self.assertIn(said[0], ('Blake', 'Jade'))
        self.assertNotIn(said[1], ('Blake', 'Jade'))                     # (the episode's any-student swap is used)
        self.assertEqual({said[0], said[2]}, {'Blake', 'Jade'})          # (the clique slot takes the other)
        said, _ = self.star_speakers(self.star_game((1, 'FEMALE', 'generic')), ['BLAKE', 'JADE'])
        self.assertEqual(said, ['Jade'])
        # (a slot the list keeps from them: none, or not those named)
        from unittest import mock
        game = self.star_game((1, None, 'generic'))
        with mock.patch.dict(hss.STAR_FREE_SLOTS, {('three_1', 1): None}):
            self.assertNotIn(self.star_speakers(game, ['BLAKE', 'JADE'])[0][0], ('Blake', 'Jade'))
        with mock.patch.dict(hss.STAR_FREE_SLOTS, {('three_1', 1): {'BLAKE'}}):
            self.assertEqual(self.star_speakers(game, ['BLAKE', 'JADE'])[0], ['Jade'])
        # (the order: the rarely sent cliques' All-Stars first, each group shuffled by the chain)
        orders = {tuple(hss.star_order(game, f'chain_{i}')) for i in range(20)}
        self.assertEqual({frozenset(o) for o in orders}, {frozenset(['BLAKE', 'JADE'])})
        self.assertEqual(len(orders), 2)

    def test_a_quests_picks_take_different_looks_and_the_names_they_go_by(self):
        own = hss.generic_gender('_JOCK_')
        episode = self.episode([f'JOCK/{own}/0', f'JOCK/{own}/1'])
        spec = dict(kind='typed', type='JOCK', gender=own.upper())
        episode.quest_looks, episode.quest_picks = set(), {}
        picks = [hss.quest_classmate(episode, 'q_1', n, spec) for n in (1, 2, 3, 4)]
        self.assertEqual(len({p['key'] for p in picks}), 4)
        self.assertEqual(sorted(p['key'] for p in picks[:3]), ['_JOCK_', f'pick/JOCK/{own}/0', f'pick/JOCK/{own}/1'])
        self.assertTrue(picks[3]['key'].startswith(f'date/{own}/'))  # (the clique's looks used up: the pool's)
        self.assertEqual([p['name'] for p in picks], [episode.look_name(p['key']) for p in picks])
        self.assertIs(hss.quest_classmate(episode, 'q_1', 1, spec), picks[0])          # (once a quest)
        self.assertEqual(episode.typed_picks, [('q_1', 'JOCK', own)] * 4)


class BackgroundTests(unittest.TestCase):
    """H5: each scene over the background its words name: the add-on's (Choices'), or without it the shared bank's."""

    def test_the_narration_sets_the_place_and_lines_never_name_a_narration_only_one(self):
        import hss_backgrounds as bg
        self.assertEqual(bg.choose(['You step onto the fairgrounds at night.'], []), ('fair', 'night', 'narration'))
        # (a line naming a narration-only place is talk: the place the lines name wins, else the quad)
        self.assertEqual(bg.choose(['Later...'], ['The county fair was fun.', 'See you in the cafeteria!'])[:2],
                         ('cafeteria', 'day'))
        self.assertEqual(bg.choose([], ['Meet me at the county fair.'])[0], bg.DEFAULT_PLACE)
        # (without the add-on, only the places the shared bank has)
        self.assertEqual(bg.choose(['You step onto the fairgrounds.'], [], addon=False)[0], bg.DEFAULT_PLACE)

    def test_the_add_on_backgrounds_are_numbered_in_order_and_each_place_has_its_pictures(self):
        import hss_backgrounds as bg
        import hss_art
        self.assertEqual(len(set(bg.ADDON_BACKGROUNDS)), len(bg.ADDON_BACKGROUNDS))
        ids = bg.addon_backgrounds()
        self.assertEqual(min(ids), bg.ADDON_BG_BASE)
        self.assertGreater(bg.ADDON_BG_BASE, hss_art.PORTRAIT_END + hss_art.HIRES_OFFSET)    # (past the HD portraits)
        self.assertLess(max(ids), 29100)                                 # (below the Story UI skin, hss_dialogue_skin)
        for place, (pictures, _) in bg.PLACES.items():
            self.assertEqual(len(pictures), 3, place)
            for picture in pictures:
                self.assertIn(bg.resource_id(picture), ids, place)
        for place, pictures in bg.BANK.items():
            self.assertIn(place, bg.PLACES)
            self.assertTrue(all(1000 <= p <= 1138 for p in pictures), place)
        self.assertTrue(bg.NARRATION_ONLY <= set(bg.PLACES))
        night = bg.PLACES['fair'][0][1]
        self.assertEqual(bg.bank_id('fair', 'night'), bg.ADDON_BG_BASE + bg.ADDON_BACKGROUNDS.index(night))
        self.assertEqual(bg.bank_id('cafeteria', addon=False), bg.BANK['cafeteria'][0])

    def game(self):
        SCRIPTS['bg.lua'] = '''require "hss"
function outro_bg_1(co)
hss.evt(co,"You and Autumn walk into the fairgrounds as the sun sets.", "")
hss.dlg(co,hss.A,"Look!")
end
function outro_bg_2(co)
hss.evt(co,"Autumn wins a prize.", "")
end
function intro_bg_3(co)
hss.evt(co,"The next day, you find Autumn in the cafeteria.", "")
end
function outro_bg_3(co)
hss.evt(co,"Autumn nods.", "")
end
'''
        game = FakeGame()
        game.config['quest_chain_list'].append(dict(id='bg', quest_list=[
            dict(id='bg_1', title='Fair', quote='', end_script=dict(script_name='bg.lua', scene_name='outro_bg_1')),
            dict(id='bg_2', title='Fair', quote='', end_script=dict(script_name='bg.lua', scene_name='outro_bg_2')),
            dict(id='bg_3', title='Lunch', quote='', start_script=dict(script_name='bg.lua', quest_autoname=True),
                 end_script=dict(script_name='bg.lua', quest_autoname=True))]))
        return game

    def tearDown(self):
        SCRIPTS.pop('bg.lua', None)

    @unittest.skipUnless(HAS_PIL, 'Pillow')
    def test_a_scene_changes_the_background_only_when_its_place_does(self):
        import hss_backgrounds as bg
        game = self.game()
        keys = keys_for(game)
        project, _ = hss.translate(game, 'bg', keys=keys, art=FakeArt(game.config))
        shown = [n.asset for n in project.nodes if n.kind == 'background']
        fair, cafeteria, quad = bg.bank_id('fair', 'sunset'), bg.bank_id('cafeteria'), bg.bank_id('quad')
        # the opening's school, the fair (outro_bg_2 names no place: a new quest, the quad), the cafeteria (its outro
        # names none: it stays); all the add-on's
        self.assertEqual(shown, [bg.bank_id(hss.OPENING_PLACE), fair, quad, cafeteria])
        assets = {a.id: a for a in project.assets}
        self.assertTrue(all(assets[i].addon == hss.ADDON_ID for i in shown))
        self.assertFalse(any(a.data for a in assets.values()))
        # without the add-on, the bank's places only
        plain, _ = hss.translate(game, 'bg', keys=keys, art=False)
        plain_shown = [n.asset for n in plain.nodes if n.kind == 'background']
        # (the fair isn't the bank's: its scene falls back to the quad, at its sunset)
        self.assertEqual(plain_shown, [hss.PLACEHOLDER_BACKGROUND, bg.BANK['quad'][2], bg.BANK['quad'][0],
                                       bg.BANK['cafeteria'][0]])
        self.assertFalse(any(a.addon for a in plain.assets))

    def test_an_override_puts_a_scene_where_the_file_says(self):
        import hss_backgrounds as bg
        game = self.game()
        episode_overrides = {'bg/outro_bg_1': 'beach', 'bg/intro_bg_3': 1123}
        original = bg.overrides
        bg.overrides = lambda path=None: episode_overrides
        try:
            project, _ = hss.translate(game, 'bg', keys=keys_for(game), art=False)
        finally:
            bg.overrides = original
        shown = [n.asset for n in project.nodes if n.kind == 'background']
        self.assertEqual(shown[1], bg.bank_id('beach', 'sunset', addon=False))
        self.assertIn(1123, shown)


class MusicTests(unittest.TestCase):
    """H5 (D15): the episode's own track, a mood's where a scene calls for one (hss_music), with the add-on only."""

    def test_a_scene_takes_its_places_mood_else_its_words(self):
        import hss_music as hm
        self.assertEqual(hm.mood_of(['Music thumps.'], [], 'party'), 'party')
        self.assertEqual(hm.mood_of(['Autumn is in tears.'], [], 'cafeteria'), 'sad')
        # (talk alone is weak: three lines, or narration and a line, make the scene's mood)
        self.assertIsNone(hm.mood_of(['Later...'], ['Did he kiss you?', 'He kissed me!'], 'quad'))
        self.assertEqual(hm.mood_of(['Later...', 'Then he kisses you.'], ['He kissed me!'], 'quad'), 'romantic')
        # (a place its lines guessed doesn't set the music)
        self.assertIsNone(hm.mood_of(['Later...'], [], 'party', how='lines'))
        # (the first-day song only for the story's opening and a first day's scenes: owner, 2026-12-01)
        self.assertEqual(hm.own_track('prim_0001_julian'), 'music_hss_firstday')
        self.assertEqual(hm.own_track('prim_0014_heist'), 'music_hss_bgm')
        self.assertEqual(hm.own_track('date_0001_walk'), 'music_hss_bgm')
        self.assertEqual(hm.mood_of(["It's your first day at Berry High."], [], 'quad'), 'first_day')
        self.assertEqual(len(set(hm.MUSIC_TRACKS)), len(hm.MUSIC_TRACKS))
        self.assertTrue(all(track in hm.MUSIC_TRACKS for track, _, _ in hm.MOODS.values()))
        import hss_backgrounds as bg
        ids = bg.addon_backgrounds()                                           # (between the backgrounds' spans)
        self.assertFalse(set(ids) & set(range(hm.MUSIC_BASE, hm.MUSIC_BASE + len(hm.MUSIC_TRACKS))))
        self.assertTrue(all(any(a <= i < b for a, b in bg.ADDON_BG_SPANS) for i in ids))
        self.assertTrue(all(place in bg.PLACES for _, places, _ in hm.MOODS.values() for place in places))

    @unittest.skipUnless(HAS_PIL, 'Pillow')
    def test_the_music_changes_with_the_mood_and_a_quest_starts_on_the_episodes_own(self):
        import hss_music as hm
        try:
            game = BackgroundTests.game(self)          # (its chain: the fair at sunset, then the cafeteria)
            keys = keys_for(game)
            project, _ = hss.translate(game, 'bg', keys=keys, art=FakeArt(game.config))
            played = [n.params['resource'] for n in project.nodes if n.kind == 'music']
            own, fun = hm.resource('music_hss_bgm'), hm.resource(hm.track_of('fun'))
            # the opening silent (SHS never plays music under a title card: owner, 2026-12-04); the fair's quest its
            # fun; the next quest on the episode's own
            self.assertEqual(played, [fun, own])
            title = next(i for i, n in enumerate(project.nodes) if n.kind == 'title')
            self.assertFalse(any(n.kind == 'music' for n in project.nodes[:title + 1]))
            assets = {a.id: a for a in project.assets}
            self.assertTrue(all(assets[i].addon == hss.ADDON_ID for i in played))
            plain, _ = hss.translate(game, 'bg', keys=keys, art=False)
            self.assertFalse([n for n in plain.nodes if n.kind == 'music'])
        finally:
            SCRIPTS.pop('bg.lua', None)


class StagingTests(unittest.TestCase):
    """H6b (owner, 2026-12-03): an episode staged by hand (hss_staging): each scene's picture, track and narration, changes
    before a scene's line n, and the box colours by gender."""

    def tearDown(self):
        SCRIPTS.pop('bg.lua', None)

    @unittest.skipUnless(HAS_PIL, 'Pillow')
    def test_a_staged_chain_takes_its_pictures_music_and_narration_from_the_file(self):
        import hss_backgrounds as bg
        import hss_music as hm
        import hss_staging
        game = BackgroundTests.game(self)
        keys = keys_for(game)
        staging = {'scenes': {
            'outro_bg_1': {'bg': 'park', 'music': 'music_romance_friendly', 'narration': ['A week later...'],
                           'lines': {'1': {'bg': 'hearst_front/night', 'music': 'music_romance_drama'}}},
            'outro_bg_3': {'narration': ['Afterwards...']}}}
        project, _ = hss.translate(game, 'bg', keys=keys, art=FakeArt(game.config), staging=staging)
        nodes = project.nodes
        texts = [n.text for n in nodes if n.kind == 'dialogue']
        shown = [n.asset for n in nodes if n.kind == 'background']
        played = [n.params['resource'] for n in nodes if n.kind == 'music']
        # the opening's school, no music under its card; outro_bg_1 in the park, then Hearst High at night before its
        # line 1 ("Look!"); the unstaged scenes keep what was shown and playing (a staged chain is set by hand throughout)
        self.assertEqual(shown, [bg.bank_id(hss.OPENING_PLACE), bg.bank_id('park'), bg.bank_id('hearst_front', 'night')])
        self.assertEqual(played, [hm.resource('music_romance_friendly'), hm.resource('music_romance_drama')])
        self.assertLess(texts.index('A week later...'), texts.index('You and Autumn walk into the fairgrounds as the sun '
                                                                     'sets.'))
        order = [n.kind for n in nodes]
        look = next(i for i, n in enumerate(nodes) if n.text == 'Look!')
        self.assertEqual(order[look - 2:look], ['background', 'music'])
        self.assertEqual(texts.index('Autumn nods.') - texts.index('Afterwards...'), 1)
        # problems are reported, not built
        with self.assertRaises(hss.TranslateError):
            hss.translate(game, 'bg', keys=keys, art=False, staging={'scenes': {'outro_bg_1': {'lines': {'9': {}}}}})
        with self.assertRaises(hss.TranslateError):
            hss.translate(game, 'bg', keys=keys, art=False, staging={'scenes': {'outro_bg_1': {'lines': {'0': {'after': ['x']}}}}})
        with self.assertRaises(hss_staging.StagingError):
            hss_staging.picture_id('ch:not_in_the_add_on')
        self.assertTrue(hss_staging.check({'scenes': {'nowhere': {}}}, {'outro_bg_1': 2}))

    def test_the_title_card_shows_the_storys_own_place(self):
        # (owner, 2026-12-30: every card showed the school front; SHS's show where the story is. The setup before the card
        # stays over the school, and the first scene's picture is its own)
        import hss_backgrounds as bg
        import hss_staging
        game = BackgroundTests.game(self)
        keys = keys_for(game)

        def pictures(staging, art=None):
            nodes = hss.translate(game, 'bg', keys=keys, art=art, staging=staging)[0].nodes
            return (next(n.params['background'] for n in nodes if n.kind == 'title'),
                    [n.asset for n in nodes if n.kind == 'background'])

        scenes = {'outro_bg_1': {'bg': 'park'}}
        school, plain = pictures({'scenes': scenes}, FakeArt(game.config))
        self.assertEqual(school, bg.bank_id(hss.OPENING_PLACE))
        card, shown = pictures({'card': 'field/night', 'scenes': scenes}, FakeArt(game.config))
        self.assertEqual((card, shown), (bg.bank_id('field', 'night'), plain))
        # without the add-on, an add-on picture falls back to the opening's
        self.assertEqual(pictures({'card': bg.ADDON_BACKGROUNDS[0], 'scenes': scenes}, False)[0], hss.PLACEHOLDER_BACKGROUND)
        with self.assertRaises(hss_staging.StagingError):
            pictures({'card': 'nowhere', 'scenes': scenes}, FakeArt(game.config))

    def test_every_staged_story_names_a_title_card_the_add_on_has(self):
        import hss_staging
        without = set()
        for path in sorted(Path(hss_staging.__file__).with_name('hss_staging').glob('*.json')):
            card = json.loads(path.read_text(encoding='utf-8')).get('card')
            if card is None:
                without.add(path.stem)
            else:
                self.assertTrue(hss_staging.picture_id(card), path.stem)
        # (The Ambush is no episode of its own: School Overnight plays it)
        self.assertLessEqual(without, {'premium_0003_julian'})

    def test_a_staged_chain_speaks_no_cards_and_its_lines_can_be_left_out_or_reworded(self):
        # (owner, 2026-12-03, on The Mean Girl: the quest cards' captions said again what the scenes say; a line about the
        # game's quests is left out or said in the story's words, its cue playing all the same; narration after the last)
        game = BackgroundTests.game(self)
        game.quests(game.chain('bg'))[0]['quote'] = "Let's go to the fair! (Go to the Fair Grounds)"
        keys = keys_for(game)
        texts = lambda staging: [n.text for n in hss.translate(game, 'bg', keys=keys, art=False,     # noqa: E731
                                                               staging=staging)[0].nodes if n.kind == 'dialogue']
        plain = texts({})
        told = texts({'scenes': {'outro_bg_1': {'lines': {'0': {'narration': ['Later...'], 'skip': True},
                                                          '1': {'text': 'See, {YOU}?'}},
                                                'after': ['You walk on.']}}})
        self.assertIn("Let's go to the fair!", plain)
        self.assertNotIn("Let's go to the fair!", told)
        walk = 'You and Autumn walk into the fairgrounds as the sun sets.'
        self.assertEqual([t for t in plain if t in (walk, 'Look!')], [walk, 'Look!'])
        self.assertEqual(told[:3], ['Later...', f'See, {hss.NAME_KEY}?', 'You walk on.'])
        # (a typo fixed in place, owner 2026-12-04; a fix whose text isn't in the line is an error, not a silent no-op)
        fixed = texts({'scenes': {'outro_bg_1': {'lines': {'1': {'fix': {'Look!': 'Look over there!'}}}}}})
        self.assertIn('Look over there!', fixed)
        with self.assertRaises(hss.TranslateError):
            texts({'scenes': {'outro_bg_1': {'lines': {'1': {'fix': {'Lookk': 'Look'}}}}}})
        import hss_staging
        self.assertTrue(any(re.search(p, 'Find out in our next quest, The Showdown!') for p, _ in hss_staging.TYPO_PATTERNS))
        self.assertTrue(any(re.search(p, 'Wow.!') for p, _ in hss_staging.TYPO_PATTERNS))
        self.assertFalse(any(re.search(p, 'Wait... what?! B.A.N.G.? No!') and k != 'punctuation doubled'
                             for p, k in hss_staging.TYPO_PATTERNS))

    def test_a_detour_plays_a_side_story_whose_outcome_the_main_story_reads_later(self):
        # (ROADMAP 4.5a, owner 2026-12-04: a side story the game branched to from a scene, played there as a choice;
        # going plays its quests and "back", staying the scene's "after"; a later scene reads what was played here)
        SCRIPTS['main.lua'] = '''require "hss"
function outro_main_1(co)
hss.dlg(co,"COACH","Will you help?")
end
function outro_main_2(co)
if (hss.getGameProperty("one_1", "ran") == 1) then
hss.evt(co,"You ran, back then.", "")
else
hss.evt(co,"You stayed, back then.", "")
end
end
hss.runOpt()
'''
        self.addCleanup(SCRIPTS.pop, 'main.lua')
        game = FakeGame()
        game.config['quest_chain_list'].append(dict(id='main', quest_list=[
            dict(id=f'main_{n}', title=f'Main, Part {n}', quote='', end_script=dict(script_name='main.lua',
                                                                                  scene_name=f'outro_main_{n}'))
            for n in (1, 2)]))
        keys = keys_for(game)
        staging = {'scenes': {'outro_main_1': {
            'after': ['You say no.'],
            'detour': {'chain': 'one', 'go': 'Sure.', 'stay': 'Not now.', 'back': ['Back at last.']}}}}
        project, _ = hss.translate(game, 'main', keys=keys, art=False, staging=staging)
        detour = next(n for n in project.nodes if n.kind == 'choice' and n.text == 'What do you say?')
        self.assertEqual([o.text for o in detour.options], ['Sure.', 'Not now.'])

        def lines(answers):
            record = play(project, answers)
            self.assertEqual(record[-1], dict(kind='exit'))
            return [e['text'] for e in record if e['kind'] == 'line']
        # setup: Guy, Prep, the fourth look; Sure; the side story: Run, the pick Autumn, Jump
        went = lines([1, 2, 3, 0, 0, 0, 1])
        self.assertIn('Run, then!', went)
        self.assertEqual(went[-2:], ['Back at last.', 'You ran, back then.'])
        self.assertNotIn('You say no.', went)
        stayed = lines([1, 2, 3, 1])
        self.assertEqual(stayed[-2:], ['You say no.', 'You stayed, back then.'])
        self.assertNotIn('Run, then!', stayed)
        import hss_staging
        self.assertTrue(hss_staging.check({'scenes': {'outro_main_1': {'detour': {'chain': 'one', 'go': 'Sure.'}}}},
                                          {'outro_main_1': 1}))
        back = {'chain': 'one', 'go': 'Sure.', 'stay': 'Not now.', 'back': ['Back at last.']}
        self.assertFalse(hss_staging.check({'scenes': {'outro_main_1': {'detour': {**back, 'back_bg': 'quad'}}}},
                                           {'outro_main_1': 1}))
        self.assertTrue(hss_staging.check({'scenes': {'outro_main_1': {'detour': {**back, 'back_bg': 'moon'}}}},
                                          {'outro_main_1': 1}))
        staging['scenes']['outro_main_1']['detour']['back_bg'] = 'quad'
        project, _ = hss.translate(game, 'main', keys=keys, art=False, staging=staging)
        self.assertEqual(lines([1, 2, 3, 0, 0, 0, 1])[-2:], ['Back at last.', 'You ran, back then.'])

    def test_a_prologue_keeps_the_story_of_another_script_and_requests_can_be_reworded(self):
        # (a script's functions played first, its lines and menus only: no UI steps, no how-to-play notes; and a quest's
        # request in the story's words, or none: '' as the game's "Buy a Party Central" requests)
        SCRIPTS['pro.lua'] = '''require "hss"
function opening(co)
hss.tutorialAddArrow(1)
local kind = hss.getCharacterType("YOU")
hss.dlg(co,hss.U,"Hello? Is anyone here?")
hss.evt(co,"You'll need an Admissions Office to enroll other Classmates.", "")
hss.dlg(co,hss.A,"Hi! Come on in.")
end
'''
        game = BackgroundTests.game(self)
        try:
            staging = {'prologue': [{'script': 'pro.lua', 'function': 'opening'}],
                       'requests': {'bg_1': 'Shall we go to the fair?'},
                       'scenes': {'prologue/opening': {'narration': ['Today is the first day.']}}}
            project, report = hss.translate(game, 'bg', keys=keys_for(game), art=False, staging=staging, keep_episode=True)
            # ("from"/"to": a stretch of it, as a side story's invitation cut from the main story: owner, 2026-12-04)
            for stretch, kept, cut in (({'from': 1}, 'Hi! Come on in.', 'Hello? Is anyone here?'),
                                       ({'to': 0}, 'Hello? Is anyone here?', 'Hi! Come on in.')):
                part, _ = hss.translate(game, 'bg', keys=keys_for(game), art=False, staging=dict(
                    staging, prologue=[dict(staging['prologue'][0], **stretch)]))
                said = [n.text for n in part.nodes if n.kind == 'dialogue']
                self.assertIn(kept, said)
                self.assertNotIn(cut, said)
                self.assertIn('Today is the first day.', said)
        finally:
            SCRIPTS.pop('pro.lua', None)
        texts = [n.text for n in project.nodes if n.kind == 'dialogue']
        start = texts.index('Today is the first day.')
        self.assertEqual(texts[start:start + 4],
                         ['Today is the first day.', 'Hello? Is anyone here?', 'Hi! Come on in.', 'Shall we go to the fair?'])
        self.assertFalse(any('Admissions Office' in t for t in texts))
        self.assertEqual(report['episode'].scene_auto['prologue/opening']['quest'], 'prologue')
        self.assertEqual(report['dropped'], ["You'll need an Admissions Office to enroll other Classmates."])
        # (a quest with no override keeps its own; an unknown function is an error)
        with self.assertRaises(hss.TranslateError):
            hss.translate(game, 'bg', keys=keys_for(game), art=False,
                          staging={'prologue': [{'script': 'bg.lua', 'function': 'nowhere'}]})

    @unittest.skipUnless(HAS_PIL, 'Pillow')
    def test_boxes_take_the_speakers_gender_and_the_players_as_it_is_set(self):
        game = FakeGame()
        keys = keys_for(game)
        project, _ = hss.translate(game, 'one', keys=keys, art=FakeArt(game.config))
        # (the fixture's cast have no art: named lines, coloured by their gender)
        named = {n.speaker: n.theme for n in project.nodes if n.kind == 'dialogue' and n.speaker}
        self.assertEqual((named['Autumn'], named['Coach Hal']), (hss.THEME_FEMALE, hss.THEME_MALE))
        numbers = {c.id: i + 1 for i, c in enumerate(project.characters)}
        themes = [n for n in project.nodes if n.kind == 'score' and n.params['key'] == hss.THEME_PROPERTY]
        if hss.PLAYER in numbers:
            player = [n for n in themes if n.params['owner'] == numbers[hss.PLAYER]]
            self.assertEqual(len(player), 1)
            self.assertIn(hss.prop(hss.KEY_GENDER), player[0].params['expression'])
        self.assertTrue(all(n.params['owner'] > 0 for n in themes))


class CastCouplesTests(unittest.TestCase):
    """D17 (owner, 2026-12-01): the cast couples date where Cast Couples is on and the player dates neither."""

    def setUp(self):
        SCRIPTS['cp.lua'] = '''require "hss"
function outro_cp_1(co)
if (hss.getDatingPartnerReferenceName("AUTUMN") == "JULIAN") then
hss.evt(co,"Autumn and Julian hold hands.", "")
else
hss.evt(co,"Autumn is single.", "")
end
end
function outro_cp_2(co)
if (hss.getDatingPartnerReferenceNameByProperty("QUEST_CHAR_1") == "JULIAN") then
hss.evt(co,"The one sent dates Julian.", "")
else
hss.evt(co,"The one sent is single.", "")
end
end
'''
        self.game = FakeGame()
        self.game.config['game_maker_character_list'].append(dict(reference_name='JULIAN', name='Julian', gender='MALE',
                                                                  type='NERD'))
        self.game.config['quest_chain_list'].append(dict(id='cp', quest_list=[
            dict(id='cp_1', title='Couple', quote='', end_script=dict(script_name='cp.lua', scene_name='outro_cp_1')),
            # (a pick's partner: Autumn sent, by name)
            dict(id='cp_2', title='Sent', quote='Send Autumn!', end_script=dict(script_name='cp.lua', scene_name='outro_cp_2'),
                 completion_requirements_list=dict(requirements=[
                     sent(requirement_type='CHAR_REQUIREMENT_TYPE_SEND_ON_QUEST_NAMED', character_reference_name='AUTUMN')]))]))
        self.keys = keys_for(self.game)
        self.keys.codes.setdefault('JULIAN', max(self.keys.codes.values()) + 1)

    def tearDown(self):
        SCRIPTS.pop('cp.lua', None)

    def lines(self, couples, partner):
        import playthrough
        from exp_runtime.creator import compile_project
        project, _ = hss.translate(self.game, 'cp', keys=self.keys, art=False)
        self.assertTrue([n for n in project.nodes if n.kind == 'minigames_available'
                         and n.params['for'] == 'cast_couples'])
        session = playthrough.session(compile_project(project))
        session.cast_couples = couples
        # (set up already: a guy, his partner as given)
        session.share_store({hss.KEY_GENDER: 2, hss.KEY_TYPE: 1, hss.KEY_LOOK: 25, hss.KEY_PARTNER: partner})
        record = []
        playthrough.steps(session, [], 'Sam', 5000, record)
        return [e['text'] for e in record if e['kind'] == 'line']

    def test_a_couple_dates_with_the_switch_on_and_the_player_dating_neither(self):
        self.assertIn('Autumn and Julian hold hands.', self.lines(True, hss.CODE_NONE))
        self.assertIn('Autumn is single.', self.lines(False, hss.CODE_NONE))
        # (the player dating one of them: that one dates the player)
        self.assertIn('Autumn is single.', self.lines(True, self.keys.code('JULIAN')))

    def test_a_picks_couple_is_known_from_its_pick(self):
        # (getDatingPartnerReferenceNameByProperty: the pick's other half, set with the pick, keeps the expression small)
        self.assertIn('The one sent dates Julian.', self.lines(True, hss.CODE_NONE))
        self.assertIn('The one sent is single.', self.lines(False, hss.CODE_NONE))
        self.assertIn('The one sent is single.', self.lines(True, self.keys.code('JULIAN')))

class DateNightTests(unittest.TestCase):
    """The date nights (HSS_SIDE_CONTENT_PLAN.md 5a; owner, 2026-12-04): who the story has brought in, HSS's dates at the
    couple's level and odds, a level a good date night, "Start dating X?", the Date Salvage switch, "only_single"."""

    def setUp(self):
        SCRIPTS['meet.lua'] = 'require "hss"\nfunction outro_meet_1(co)\nhss.dlg(co,hss.J,"I\'m Julian.")\nend\n'
        SCRIPTS['party.lua'] = 'require "hss"\nfunction outro_party_1(co)\nhss.dlg(co,hss.A,"Payton has a date!")\nend\n'
        SCRIPTS['date_basic.lua'] = '\n'.join([
            'require "hss"',
            'function date_beach_success(co)', 'hss.dlg(co,hss.D1,"{DATE_CHAR_2_NAME} took me to the beach.")',
            'hss.dlgA(co,hss.D2,"Great waves!",1)', 'hss.showDateComplete(co)', 'end',
            'function date_beach_failure(co)', 'hss.dlg(co,hss.D2,"A sea lion chased us.")', 'hss.showDateComplete(co)', 'end',
            'function date_beach_salvage(co)', 'hss.dlg(co,hss.D1,"An air horn saved the day.")', 'end',
            'function date_bowl_success(co)', 'hss.dlg(co,hss.D1,"Strike!")', 'end',
            'function date_bowl_failure(co)', 'hss.dlg(co,hss.D1,"Gutter.")', 'end',
            'function date_bowl_salvage(co)', 'hss.dlg(co,hss.D1,"Spare!")', 'end', ''])
        self.game = FakeGame()
        config = self.game.config
        config['game_maker_character_list'] += [dict(reference_name='JULIAN', name='Julian', gender='MALE', type='JOCK'),
                                                dict(reference_name='MAX', name='Max', gender='MALE', type='JOCK')]

        def chain(chain_id, script, scene):
            return dict(id=chain_id, quest_list=[dict(id=f'{chain_id}_1', title='Part', quote='',
                                                      end_script=dict(script_name=script, scene_name=scene))])
        config['quest_chain_list'] += [chain('prim_0001_meet', 'meet.lua', 'outro_meet_1'),
                                       chain('prim_0003_party', 'party.lua', 'outro_party_1'),
                                       chain('prim_0005_later', 'meet.lua', 'outro_meet_1'),
                                       dict(id='date_0002_jog', quest_list=[], dating_reference_name='JULIAN'),
                                       dict(id='date_0003_tea', quest_list=[], dating_reference_name='MAX')]

        def date(n, title, scene, level):
            return dict(id=f'date.basic.{n}', title=title, min_relationship_level=level, max_relationship_level=level,
                        **{f'end_{k}_script': dict(script_name='date_basic.lua', scene_name=f'date_{scene}_{k}')
                           for k in ('success', 'failure', 'salvage')})
        config['date_list'] = dict(dates=[date(1, 'Beach Date', 'beach', 0), date(2, 'Bowling Date', 'bowl', 0),
                                          date(3, 'Beach Date 2', 'beach', 0), date(4, 'Bowling Date', 'bowl', 1)])
        self.levels(90)
        self.keys = keys_for(self.game)

    def levels(self, first_rate):
        self.game.config['relationship_levels'] = [
            dict(strength=0, success_rate=first_rate / 100,
                 dialog_text='News flash! {CHARACTER_1} and {CHARACTER_2} are now flirting!'),
            dict(strength=5, success_rate=0.85,
                 dialog_text='News flash! {CHARACTER_1} and {CHARACTER_2} are now crushing!')]

    def tearDown(self):
        for name in ('meet.lua', 'party.lua', 'date_basic.lua'):
            SCRIPTS.pop(name, None)

    def translate(self, **night):
        staging = {'scenes': {'outro_party_1': {'date_night': dict(intro=['That night...'], back=['Back home.'], **night)}}}
        return hss.translate(self.game, 'prim_0003_party', keys=self.keys, art=False, staging=staging)[0]

    def run_night(self, answers, store, salvage=False, **night):
        import playthrough
        from exp_runtime.creator import compile_project
        session = playthrough.session(compile_project(self.translate(**night)))
        session.date_salvage = salvage
        session.share_store(store)
        record = []
        playthrough.steps(session, list(answers), 'Sam', 5000, record)
        return record

    def setup_store(self, partner=hss.CODE_NONE, first=False):
        # (set up already: a guy, his partner as given; a couple somewhere before, unless this is the `first` date)
        store = {hss.KEY_GENDER: 2, hss.KEY_TYPE: 1, hss.KEY_LOOK: 25, hss.KEY_PARTNER: partner}
        if not first:
            store[hss.KEY_ANY_COUPLE] = 1
        return store

    def test_the_first_date_of_all_always_goes_well(self):
        # (DateLogic::createDateAction skips the roll while the player has no couple: owner, 2026-12-05, "Both")
        self.levels(0)
        store = self.setup_store(first=True)
        record = self.run_night([0, 0, 0, 1], store)          # (Ask, Julian, Beach; Start dating? No)
        self.assertIn('Julian took me to the beach.', [e['text'] for e in record if e['kind'] == 'line'])
        self.assertEqual(store[hss.KEY_ANY_COUPLE], 1)
        record = self.run_night([0, 0, 0], store)              # (the next one rolls: 0 %)
        self.assertIn('A sea lion chased us.', [e['text'] for e in record if e['kind'] == 'line'])

    def test_the_night_asks_whom_the_story_has_brought_in_and_offers_this_levels_places(self):
        self.assertEqual(hss.first_chapters(self.game)['JULIAN'], 1)
        episode = hss.Episode(self.game, self.keys, self.game.chain('prim_0003_party'), False)
        # (not Max: never in the story; Autumn once her chapter's scene has played, not at its start)
        self.assertEqual(hss.date_candidates(episode, 3), ['JULIAN'])
        self.assertEqual(hss.date_candidates(episode, 3, 'outro_party_1'), ['JULIAN', 'AUTUMN'])
        project = self.translate()
        choices = [n for n in project.nodes if n.kind == 'choice']
        who = [[o.text for o in n.options] for n in choices if n.text == hss.DATE_WHO]
        # (each partner first, then the plain order)
        self.assertEqual(who, [['Julian', 'Autumn'], ['Autumn', 'Julian'], ['Julian', 'Autumn']])
        where = [[o.text for o in n.options] for n in choices if n.text == hss.DATE_WHERE]
        self.assertEqual(where, [['Beach', 'Bowling']])     # (the first night: level 0 only; one "Beach")
        self.assertFalse([n for n in project.nodes if n.kind == 'notice' and n.text == hss.DATE_COMPLETE])
        self.assertTrue([n for n in project.nodes if n.kind == 'minigames_available' and n.params['for'] == 'date_salvage'])

    def test_a_lines_date_night_comes_before_that_line(self):
        # (2026-12-05: The Final Tally's evening falls inside a scene, before "On the day of the party")
        import playthrough
        from exp_runtime.creator import compile_project
        self.levels(100)
        staging = {'scenes': {'outro_party_1': {'lines': {'0': {'date_night': dict(intro=['That night...'],
                                                                                    back=['Back home.'])}}}}}
        project = hss.translate(self.game, 'prim_0003_party', keys=self.keys, art=False, staging=staging)[0]
        session = playthrough.session(compile_project(project))
        session.share_store(self.setup_store())
        record = []
        playthrough.steps(session, [0, 0, 0, 0], 'Sam', 5000, record)
        lines = [e['text'] for e in record if e['kind'] == 'line']
        self.assertLess(lines.index('Julian took me to the beach.'), lines.index('Payton has a date!'))
        self.assertLess(lines.index('Back home.'), lines.index('Payton has a date!'))

    def test_a_good_date_raises_the_level_and_asks_to_start_dating(self):
        self.levels(100)
        store = self.setup_store()
        record = self.run_night([0, 0, 0, 0], store)        # (Ask someone out, Julian, Beach; Start dating? Yes)
        lines = [e['text'] for e in record if e['kind'] == 'line']
        self.assertIn('Julian took me to the beach.', lines)
        self.assertIn('You and Julian are now flirting!', lines)
        self.assertEqual(lines[-1], 'Back home.')
        self.assertIn('Start dating Julian?', [e['text'] for e in record if e['kind'] == 'choice'])
        self.assertEqual(store[hss.KEY_PARTNER], self.keys.code('JULIAN'))
        self.assertEqual(store[hss.level_key(self.keys, 'JULIAN')], 1)

    def test_a_failed_date_stays_failed_unless_date_salvage_is_on(self):
        self.levels(0)
        store = self.setup_store()
        record = self.run_night([0, 1, 0], store)           # (Ask, Autumn, Beach)
        self.assertIn('A sea lion chased us.', [e['text'] for e in record if e['kind'] == 'line'])
        self.assertNotIn(hss.SALVAGE_ASK, [e['text'] for e in record if e['kind'] == 'choice'])
        self.assertFalse(store.get(hss.level_key(self.keys, 'AUTUMN')))
        self.assertEqual(store[hss.KEY_PARTNER], hss.CODE_NONE)
        store = self.setup_store()
        record = self.run_night([0, 1, 0, 0, 0], store, salvage=True)      # (...Save the date; Start dating? Yes)
        self.assertIn('An air horn saved the day.', [e['text'] for e in record if e['kind'] == 'line'])
        self.assertEqual(store[hss.level_key(self.keys, 'AUTUMN')], 1)
        self.assertEqual(store[hss.KEY_PARTNER], self.keys.code('AUTUMN'))

    def test_only_single_skips_a_taken_player_and_lets_a_single_one_try_again(self):
        store = self.setup_store(self.keys.code('AUTUMN'))
        record = self.run_night([], store, only_single=True)
        self.assertNotIn(hss.DATE_ASK, [e['text'] for e in record if e['kind'] == 'choice'])
        self.levels(0)
        store = self.setup_store()
        # Ask, Julian, Beach (fails), Ask someone else, Autumn, Beach (fails), Go on
        record = self.run_night([0, 0, 0, 0, 1, 0, 1], store, only_single=True)
        asked = [e['text'] for e in record if e['kind'] == 'choice']
        self.assertEqual((asked.count(hss.DATE_WHO), asked.count(hss.RETRY_ASK)), (2, 2))
        self.assertEqual(record[-1], dict(kind='exit'))

    def test_a_main_chapter_past_the_first_night_asks_whom_you_date_among_those_it_has_brought_in(self):
        project = hss.translate(self.game, 'prim_0005_later', keys=self.keys, art=False, staging={})[0]
        setup = [[o.text for o in n.options] for n in project.nodes if n.kind == 'choice' and n.text == hss.SETUP_PARTNER]
        self.assertEqual(setup, [['Julian', 'Autumn', hss.NOBODY]])

    def test_a_date_night_outside_its_chapters_or_with_unknown_keys_is_refused(self):
        import hss_staging
        self.assertTrue(hss_staging.check({'scenes': {'outro_party_1': {'date_night': {'dance': 1}}}}, {'outro_party_1': 1}))
        with self.assertRaises(hss.TranslateError):
            hss.translate(self.game, 'prim_0001_meet', keys=self.keys, art=False,
                          staging={'scenes': {'outro_meet_1': {'date_night': {}}}})

    def free(self, chain_id, answers, store):
        """Plays an Extras evening of generic dates (D11) from a game whose assets have date_basic.lua."""
        import playthrough
        from exp_runtime.creator import compile_project
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        (Path(folder.name) / 'assets').mkdir()
        (Path(folder.name) / 'assets' / hss.DATE_SCRIPT).write_text('')
        self.game.apk = Path(folder.name)
        self.game._parsed.pop(('drafts',), None)
        # (a date of crushing's own: the fixture's level-1 bowling repeats level 0's scenes)
        SCRIPTS['date_basic.lua'] += '\n'.join(['function date_lanes_success(co)', 'hss.dlg(co,hss.D1,"Strike!")', 'end',
                                                'function date_lanes_failure(co)', 'hss.dlg(co,hss.D1,"Gutter.")', 'end',
                                                'function date_lanes_salvage(co)', 'hss.dlg(co,hss.D1,"Spare!")', 'end', ''])
        self.game.config['date_list']['dates'].append(dict(
            id='date.basic.5', title='Lanes Date', min_relationship_level=1, max_relationship_level=1,
            **{f'end_{k}_script': dict(script_name='date_basic.lua', scene_name=f'date_lanes_{k}')
               for k in ('success', 'failure', 'salvage')}))
        SCRIPTS['date_basic.lua'] += '\n'.join(['function breakup_meta(co)',
                                                'hss.dlg(co,hss.D1,"It is not working out, {DATE_CHAR_2_NAME}.")',
                                                'hss.showBreakup(co)', 'end', ''])
        self.game.config['date_list']['breakups'] = [dict(
            min_relationship_level=0, max_relationship_level=1,
            end_breakup_script=dict(script_name='date_basic.lua', scene_name='breakup_meta'))]
        project = hss.translate(self.game, chain_id, keys=self.keys, art=False, staging={})[0]
        session = playthrough.session(compile_project(project))
        session.share_store(store)
        record = []
        playthrough.steps(session, list(answers), 'Sam', 5000, record)
        return project, record

    def test_date_night_in_extras_asks_anyone_anywhere_at_your_level_until_you_call_it_a_night(self):
        self.levels(100)
        self.game.config['relationship_levels'][1]['success_rate'] = 1.0   # (not left to the 85 % roll)
        store = self.setup_store()
        store[hss.level_key(self.keys, 'AUTUMN')] = 2                       # (crushing: two good dates in the story)
        # Julian, Beach; Start dating? No; Go out again, Autumn (her one level-1 date), Start dating? Yes; Call it a night
        project, record = self.free('extra_dates_1', [0, 0, 1, 0, 1, 0, 1], store)
        self.assertEqual(project.title, 'Date Night 1')
        who = next(e for e in record if e['kind'] == 'choice' and e['text'] == hss.DATE_WHO)
        self.assertEqual(who['options'], ['Julian', 'Autumn', 'Max'])      # (in the story's order, Max never in it)
        lines = [e['text'] for e in record if e['kind'] == 'line']
        self.assertIn('Julian took me to the beach.', lines)
        self.assertIn('Strike!', lines)
        self.assertEqual(lines[-1], hss.FREE_END['player'])
        self.assertEqual((store[hss.level_key(self.keys, 'JULIAN')], store[hss.level_key(self.keys, 'AUTUMN')]), (1, 3))
        self.assertEqual(store[hss.KEY_PARTNER], self.keys.code('AUTUMN'))

    def couple(self, a, b, strength):
        """A Matchmaker couple as the store keeps it."""
        place = self.keys.partners.index
        return {hss.MATCH_PARTNER_BASE + place(a): place(b) + 1, hss.MATCH_PARTNER_BASE + place(b): place(a) + 1,
                hss.MATCH_STRENGTH_BASE + place(a): strength, hss.MATCH_STRENGTH_BASE + place(b): strength}

    def test_matchmaker_sets_two_singles_up_and_keeps_the_couple(self):
        # (HSS's DateLogic: a good date makes them a couple and adds one to its strength; 5 a level)
        self.levels(100)
        store = self.setup_store()
        # Set up two singles, Julian, then (not Julian again) Max, Beach; Send them out again, Surprise; Call it a night
        project, record = self.free('extra_matchmaker_1', [0, 0, 2, 1, 0, 0, 2], store)
        lines = [e['text'] for e in record if e['kind'] == 'line']
        self.assertTrue({'Max took me to the beach.', 'Julian took me to the beach.'} & set(lines))
        self.assertEqual([t for t in lines if ' are now ' in t][0] in ('Julian and Max are now flirting!',
                                                                     'Max and Julian are now flirting!'), True)
        self.assertEqual(len([t for t in lines if ' are now ' in t]), 1)      # (a second good date: strength 2)
        couple = self.couple('JULIAN', 'MAX', 2)
        self.assertEqual({k: store[k] for k in couple}, couple)
        self.assertFalse(store.get(hss.level_key(self.keys, 'JULIAN')))    # (the story's levels are yours alone)
        where = next(e for e in record if e['kind'] == 'choice' and e['text'] == hss.MATCH_WHERE)
        self.assertEqual(where['options'][0], hss.SURPRISE)
        second = next(e for e in record if e['kind'] == 'choice' and e['text'].startswith('And who should '))
        self.assertEqual(second['enabled'][:2], [False, True])                # (not Julian again)

    def test_matchmaker_couples_level_up_every_fifth_good_date_and_can_break_up(self):
        self.levels(100)
        store = self.setup_store()
        store.update(self.couple('JULIAN', 'MAX', 4))
        first = min(self.keys.partners.index('JULIAN'), self.keys.partners.index('MAX'))
        hss_key = hss.MATCH_COUPLE_KEY.format(self.keys.partners[first])
        # Check on a couple, Julian & Max, Send them on a date, Surprise them; Help someone else; Call it a night
        _, record = self.free('extra_matchmaker_1', [1, 0, 0, 0, 1, 2], store)
        which = next(e for e in record if e['kind'] == 'choice' and e['text'] == hss.MATCH_WHICH)
        self.assertIn(f'{self.keys.partners[first].title()} & {hss_key}', which['options'])
        lines = [e['text'] for e in record if e['kind'] == 'line']
        self.assertEqual(len([t for t in lines if t.endswith(' are now crushing!')]), 1)
        self.assertEqual(store[hss.MATCH_STRENGTH_BASE + self.keys.partners.index('MAX')], 5)
        # Check on a couple, Julian & Max, Break them up; Call it a night
        _, record = self.free('extra_matchmaker_1', [1, 0, 1, 2], store)
        lines = [e['text'] for e in record if e['kind'] == 'line']
        self.assertTrue([t for t in lines if t.startswith('It is not working out, ')])
        self.assertTrue([t for t in lines if t.endswith(' called it quits!')])
        self.assertEqual({k: store[k] for k in self.couple('JULIAN', 'MAX', 0)},
                         {k: 0 for k in self.couple('JULIAN', 'MAX', 0)})


class ExtraCreditTests(unittest.TestCase):
    """Extra Credit (D10): a vocab question asks again after a wrong answer, scores by the try, and the part's stars are
    said at its end."""
    SCRIPT = '''require "hss"
function script_challenge_1_intro(co)
hss.startChallenge()
local score = 0
score = hss.showChallenge(co, score,
"AUTUMN", "That was ^redundant^.", hss.ANIMATION_HAPPY,
"YOU", "You mean it was...", "repetitive", "sad", "new", "icy")
score = hss.showChallenge(co, score,
"AUTUMN", "A ^paragon^!", hss.ANIMATION_HAPPY,
"YOU", "A __ of style.", "model", "ghost", "leech", "polygon")
hss.endChallenge(score)
end
'''

    def setUp(self):
        SCRIPTS['edu.lua'] = self.SCRIPT
        self.addCleanup(SCRIPTS.pop, 'edu.lua')
        self.game = FakeGame()
        self.game.config['education_config'] = {'map_configs': [{'node_configs': [
            {'challenge_script': {'script_name': 'edu.lua', 'scene_name': 'script_challenge_1_intro'},
             'star_1_score': 12, 'star_2_score': 24, 'star_3_score': 40, 'max_score': 40},
            {'type': 'MINIGAME'}]}]}
        self.game._parsed[('drafts',)] = hss.extra_credit_chains(self.game.config)

    def play(self, picks, store=None):
        """Plays the episode answering each quiz question with the next of `picks` (by its text), anything else 0, with
        the game store `store` (a fresh one by default)."""
        import playthrough
        from exp_runtime.creator import compile_project
        project, report = hss.translate(self.game, 'edu_challenge_1', keys=keys_for(self.game), art=False,
                                          staging={})
        self.assertEqual(report['missing'], [])
        record, picks = [], list(picks)

        class Answers(list):
            def pop(self, index=0):
                options = [o if isinstance(o, str) else o.get('text') for o in record[-1].get('options') or []]
                if picks and picks[0] in options:
                    return options.index(picks.pop(0))
                return 0

        session = playthrough.session(compile_project(project))
        session.share_store({} if store is None else store)
        playthrough.steps(session, Answers([0] * 50), 'Sam', 5000, record)
        self.assertEqual(picks, [])
        return project, record

    def test_the_chain_is_titled_and_its_part_carries_the_stars(self):
        chain = self.game.chain('edu_challenge_1')
        quest = chain['quest_list']['quests'][0]
        self.assertEqual(quest['title'], 'Extra Credit 1, Part 1')
        self.assertEqual(quest['challenge'], {'stars': [12, 24, 40], 'most': 40, 'node': 0, 'classmates': []})

    def test_a_wrong_answer_asks_again_for_fewer_points_and_the_stars_are_said(self):
        project, record = self.play(['sad', 'repetitive', 'model'])          # 12 + 20
        texts = [e.get('text') for e in record]
        self.assertIn('That was `redundant`.', texts)                        # (the ^word^ emphasised)
        self.assertEqual(texts.count(hss.TRY_AGAIN), 1)
        self.assertIn('You mean it was... repetitive.', texts)
        self.assertIn('A model of style.', texts)
        notices = {n.text for n in project.nodes if n.kind == 'notice'}
        self.assertEqual(notices, {f'+{p} points!' for p in hss.CHALLENGE_POINTS})
        self.assertEqual(self.result(record), (hss.CHALLENGE_DONE, '32 points! 2 stars!'))

    def test_a_blank_of_any_length_takes_the_answer_once(self):
        question = self.SCRIPT[self.SCRIPT.rindex('score = hss.showChallenge'):self.SCRIPT.index('hss.endChallenge')]
        SCRIPTS['edu.lua'] = self.SCRIPT.replace(question, ''.join(
            question.replace('A __ of style.', blank) for blank in ('A ___ of style.', 'A ____ of taste.', 'A real __ !')))
        _, record = self.play(['repetitive', 'model', 'model', 'model'])
        texts = [e.get('text') for e in record]
        for said in ('A model of style.', 'A model of taste.', 'A real model!'):
            self.assertIn(said, texts)

    @staticmethod
    def result(record):
        shown = [(e['title'], e['text']) for e in record if e['kind'] == 'message' and e['title'] == hss.CHALLENGE_DONE]
        return shown[-1] if len(shown) == 1 else shown

    def test_all_right_first_time_is_three_stars_and_the_most(self):
        _, record = self.play(['repetitive', 'model'])
        self.assertEqual(self.result(record), (hss.CHALLENGE_DONE, '40 points! 3 stars! A perfect 40 points!'))

    def test_a_wrong_answer_is_not_offered_again_so_the_last_try_is_the_right_one(self):
        # (HSS crosses a wrong answer out and disables it: ScriptChallenge::markButtonWrong)
        _, record = self.play(['sad', 'new', 'icy', 'repetitive', 'ghost', 'model'])   # 6 + 12
        self.assertEqual([e.get('text') for e in record].count(hss.TRY_AGAIN), 4)
        asked = [e for e in record if e['kind'] == 'choice' and e['text'] == 'You mean it was...']
        self.assertEqual(len({tuple(e['options']) for e in asked}), 1)          # (each answer keeps its place)
        offered = [sorted(o for o, on in zip(e['options'], e['enabled']) if on) for e in asked]
        self.assertEqual(offered, [['icy', 'new', 'repetitive', 'sad'], ['icy', 'new', 'repetitive'],
                                   ['icy', 'repetitive'], ['repetitive']])
        self.assertEqual(self.result(record), (hss.CHALLENGE_DONE, '18 points! 1 star!'))

    def test_right_only_on_the_last_try_still_scores_its_points(self):
        _, record = self.play(['sad', 'new', 'icy', 'repetitive', 'ghost', 'leech', 'polygon', 'model'])   # 6 + 6
        self.assertEqual(self.result(record), (hss.CHALLENGE_DONE, '12 points! 1 star!'))

    def test_the_best_score_is_kept_and_the_stars_are_the_bests(self):
        # (EducationLogic keeps a node's high score; its stars are the high score's)
        store = {}
        self.play(['repetitive', 'model'], store)
        self.assertEqual(store[hss.EDU_BEST_BASE], 40)
        _, record = self.play(['sad', 'new', 'icy', 'repetitive', 'ghost', 'leech', 'polygon', 'model'], store)
        self.assertEqual(self.result(record),
                         (hss.CHALLENGE_DONE, '12 points this time; your best is 40. 3 stars! A perfect 40 points!'))
        self.assertEqual(store[hss.EDU_BEST_BASE], 40)

    def test_the_classmates_scores_are_ranked_with_the_best(self):
        node = self.game.config['education_config']['map_configs'][0]['node_configs'][0]
        node['game_maker_high_scores'] = [{'reference_name': 'NISHAN', 'score': 40},
                                          {'reference_name': 'AUTUMN', 'score': 32},
                                          {'reference_name': 'JULIAN', 'score': 10}]
        self.game._parsed[('drafts',)] = hss.extra_credit_chains(self.game.config)
        _, record = self.play(['sad', 'repetitive', 'model'])                     # 32: above Autumn's equal score
        shown = [e['text'] for e in record if e['kind'] == 'message' and e['title'] == hss.RANKINGS]
        self.assertEqual(shown, [f'1. Nishan: 40\n2. {hss.RANKED_YOU}: 32\n3. Autumn: 32\n4. Julian: 10'])

    def test_a_part_with_no_star_yet_offers_to_try_again(self):
        node = self.game.config['education_config']['map_configs'][0]['node_configs'][0]
        node['star_1_score'] = 30
        self.game._parsed[('drafts',)] = hss.extra_credit_chains(self.game.config)
        _, record = self.play(['sad', 'new', 'icy', 'repetitive', 'ghost', 'leech', 'polygon', 'model',   # 12
                               hss.RETRY_PART[1][0], 'repetitive', 'model'])                          # then 40
        asked = [e for e in record if e['kind'] == 'choice' and e['text'] == hss.RETRY_PART[0]]
        self.assertEqual(len(asked), 1)
        self.assertEqual(self.result(record), [(hss.CHALLENGE_DONE, f'12 points! {hss.NO_STARS}'),
                                               (hss.CHALLENGE_DONE, '40 points! 3 stars! A perfect 40 points!')])


def bubble_round(**changes):
    config = dict(
        word_packs=[dict(word='Big', synonyms=['Large', 'Huge']), dict(word='Small', synonyms=['Tiny', 'Little']),
                    dict(word='Fast', synonyms=['Quick', 'Rapid'])],
        spawn_configs=[dict(spawn_points=[dict(x=0.5, y=0.5)], target_points=[dict(x=0.5, y=0.0)],
                            target_variance=dict(x=0.019999999552965164, y=0.0), force_min=3000.0, force_max=3000.0,
                            probability=1.0)],
        num_targets=2, enable_hints=True, duration=20, points_per_bubble=5, target_max_matches=2,
        bad_match_penalty_time=6, bubble_expiration_time=7.0, bubble_warning_time=5.0, wave_duration_initial=3.0,
        wave_duration_multiplier=0.9700000286102295, wave_duration_min=3.0, wave_burst_size_initial=1.0,
        wave_burst_size_multiplier=1.0, wave_burst_size_max=3, wave_burst_delay=0.6000000238418579, timer_warning_time=5,
        intro_text='Match them!', bad_match_clear_bubbles=True, bad_match_spawn_delay=1.0)
    config.update(changes)
    return config


class ExtraCreditRoundTests(unittest.TestCase):
    """Extra Credit's bubble rounds (the bubble game, H7b): the map's rounds between a story's parts and the Boss after it,
    each ended as a part is, for a player with Use Translated Mini-Games on."""
    SCRIPT = ExtraCreditTests.SCRIPT + '''function script_challenge_1_outro(co)
hss.startChallenge()
local score = 0
score = hss.showChallenge(co, score,
"AUTUMN", "So ^redundant^.", hss.ANIMATION_HAPPY,
"YOU", "Yes, it was...", "repetitive", "sad", "new", "icy")
hss.endChallenge(score)
end
'''

    def setUp(self):
        SCRIPTS['edu.lua'] = self.SCRIPT
        self.addCleanup(SCRIPTS.pop, 'edu.lua')
        self.game = FakeGame()
        part = lambda scene: {'type': 'INTRO', 'challenge_script': {'script_name': 'edu.lua', 'scene_name': scene},
                              'star_1_score': 12, 'star_2_score': 24, 'star_3_score': 40, 'max_score': 40}
        self.game.config['education_config'] = {'map_configs': [{'node_configs': [
            part('script_challenge_1_intro'),
            {'type': 'MINIGAME', 'minigame_config': bubble_round(), 'star_1_score': 5, 'star_2_score': 10,
             'star_3_score': 15, 'max_score': 20,
             'game_maker_high_scores': [{'reference_name': 'NISHAN', 'score': 15}]},
            part('script_challenge_1_outro'),
            {'type': 'MINIGAME', 'minigame_config': bubble_round(additional_target_score=10), 'star_1_score': 500,
             'star_2_score': 600, 'star_3_score': 700, 'max_score': 700}]}]}
        self.game._parsed[('drafts',)] = hss.extra_credit_chains(self.game.config)

    def play(self, arena=True, store=None, picks=('repetitive', 'model', 'repetitive', hss.RETRY_PART[1][0], hss.RETRY_PART[1][1])):
        import playthrough
        from exp_runtime.creator import compile_project
        project, report = hss.translate(self.game, 'edu_challenge_1', keys=keys_for(self.game), art=False, staging={})
        self.assertEqual(report['missing'], [])
        record, picks = [], list(picks)

        class Answers(list):
            def pop(self, index=0):
                options = [o if isinstance(o, str) else o.get('text') for o in record[-1].get('options') or []]
                if picks and picks[0] in options:
                    return options.index(picks.pop(0))
                return 0

        session = playthrough.session(compile_project(project), arena=arena)
        session.share_store({} if store is None else store)
        playthrough.steps(session, Answers([0] * 50), 'Sam', 5000, record)
        return record

    def test_a_storys_rounds_come_between_its_parts_and_its_boss_after_them(self):
        quests = self.game.chain('edu_challenge_1')['quest_list']['quests']
        self.assertEqual([q['id'] for q in quests], ['edu_challenge_1_1', 'edu_challenge_1_round_1', 'edu_challenge_1_2',
                                                     'edu_challenge_1_boss'])
        self.assertEqual([q['title'] for q in quests[1::2]], ['Extra Credit 1, Round 1', 'Extra Credit 1, Boss Round'])
        spec = quests[1]['bubble_round']
        self.assertEqual((spec['wave_duration_multiplier'], spec['wave_burst_delay'],
                          spec['spawn_configs'][0]['target_variance']['x']), (0.97, 0.6, 0.02))   # (as written)
        self.assertEqual((spec['stars'], spec['max_score']), ([5, 10, 15], 20))
        self.assertEqual(quests[1]['challenge'], {'stars': [5, 10, 15], 'most': 20, 'node': 1,
                                                  'classmates': [['NISHAN', 15]]})

    def test_the_rounds_are_played_and_ended_as_parts_are(self):
        store = {}
        record = self.play(store=store)
        rounds = [e for e in record if e['kind'] == 'hss_bubbles']
        self.assertEqual(len(rounds), 3)                    # (the round, the Boss, and the Boss again: no star)
        self.assertEqual([r['tutorial'] for r in rounds], [True, False, False])
        score = rounds[0]['score']
        self.assertGreaterEqual(score, 15)                  # (played well: three stars)
        done = [e['text'] for e in record if e['kind'] == 'message' and e['title'] == hss.CHALLENGE_DONE]
        self.assertEqual(done[:3], ['40 points! 3 stars! A perfect 40 points!', f'{score} points! 3 stars!',
                                    '20 points! 1 star!'])
        self.assertTrue(done[3].endswith(hss.NO_STARS))     # (the Boss's stars are out of reach here)
        self.assertEqual(store[hss.EDU_BEST_BASE + 1], score)
        self.assertEqual(store[hss.EDU_TUTORIAL], 1)
        ranked = [e['text'] for e in record if e['kind'] == 'message' and e['title'] == hss.RANKINGS]
        self.assertIn(f'1. {hss.RANKED_YOU}: {score}\n2. Nishan: 15', ranked)
        asked = [e for e in record if e['kind'] == 'choice' and e['text'] == hss.RETRY_PART[0]]
        self.assertEqual(len(asked), 2)                     # (the Boss offered again, then Move on)

    def test_without_translated_mini_games_the_story_is_its_parts(self):
        record = self.play(arena=False, picks=('repetitive', 'model', 'repetitive'))
        self.assertFalse([e for e in record if e['kind'] == 'hss_bubbles'])
        done = [e['text'] for e in record if e['kind'] == 'message' and e['title'] == hss.CHALLENGE_DONE]
        self.assertEqual(done, ['40 points! 3 stars! A perfect 40 points!', '20 points! 1 star!'])


class SelectTests(unittest.TestCase):
    def test_reruns_join_their_first_run_and_the_last_run_is_the_episode(self):
        game = FakeGame()
        quest = lambda chain: [dict(id=f'{chain}_1', title='T', end_script=dict(script_name='x.lua', scene_name='s'))]
        lines = ['hss.evt(co,"Line number %d here.", "")' % i for i in range(10)]
        SCRIPTS['x.lua'] = 'function s(co)\n' + '\n'.join(lines) + '\nend\n'
        try:
            game.config['quest_chain_list'] = [dict(id=c, quest_list=quest(c)) for c in
                                               ('seasonal_0001_fair2016', 'seasonal_0002_fair2015', 'prim_0003_work',
                                                'prim_0003_trial', 'tutorial_jock')]
            episodes = hss.select(game)
        finally:
            del SCRIPTS['x.lua']
        self.assertEqual(len(episodes), 1)          # (all the same lines; the copy and the variant left out)
        episode = episodes[0]
        self.assertEqual((episode['chain'], episode['first_run'], episode['episode']),
                         ('seasonal_0001_fair2016', 'prim_0003_work', 1))
        self.assertEqual(episode['runs'], ['prim_0003_work', 'seasonal_0002_fair2015', 'seasonal_0001_fair2016'])

    def test_an_edited_rerun_still_joins_and_a_different_story_does_not(self):
        # (2026-12-05: the re-releases add ~emphasis~, commas and case changes; HSS_SIDE_CONTENT_PLAN.md 4)
        game = FakeGame()
        quest = lambda chain, script: [dict(id=f'{chain}_1', title='T',
                                            end_script=dict(script_name=script, scene_name='s'))]
        plain = ['Line number %d here.' % i for i in range(20)]
        edited = [t.replace('Line', '~line~,') for t in plain[:18]] + ['A new line one.', 'A new line two.']
        other = plain[:10] + ['Something else %d entirely.' % i for i in range(10)]
        for name, texts in (('a.lua', plain), ('b.lua', edited), ('c.lua', other)):
            SCRIPTS[name] = 'function s(co)\n' + '\n'.join('hss.evt(co,"%s", "")' % t for t in texts) + '\nend\n'
            self.addCleanup(SCRIPTS.pop, name)
        game.config['quest_chain_list'] = [dict(id='seasonal_0001_cupid', quest_list=quest('seasonal_0001_cupid', 'a.lua')),
                                           dict(id='seasonal_0002_cupid2016', quest_list=quest('seasonal_0002_cupid2016', 'b.lua')),
                                           dict(id='seasonal_0003_other', quest_list=quest('seasonal_0003_other', 'c.lua'))]
        episodes = hss.select(game)
        self.assertEqual([e['chain'] for e in episodes], ['seasonal_0002_cupid2016', 'seasonal_0003_other'])
        self.assertEqual(episodes[0]['runs'], ['seasonal_0001_cupid', 'seasonal_0002_cupid2016'])

    def test_notices_and_feature_tutorials_are_no_episodes(self):
        game = FakeGame()
        game.config['quest_chain_list'] = [dict(id=c, quest_list=[]) for c in ('tert_polling', 'tert_0060_story')]
        self.assertEqual([e['chain'] for e in hss.select(game)], ['tert_0060_story'])

    def test_a_guests_recruit_offer_ends_their_episode(self):
        # (2026-12-05: upsell_0004_beckettrecruit, "Do you have a place for me?", after upsell_0003_beckett)
        game = FakeGame()
        SCRIPTS['g.lua'] = ('function outro_g_1(co)\nhss.evt(co,"Beckett tells his story.", "")\nend\n'
                            'function outro_r_1(co)\nhss.evt(co,"Do you have a place for me?", "")\nend\n')
        self.addCleanup(SCRIPTS.pop, 'g.lua')
        game.config['quest_chain_list'] = [
            dict(id='upsell_0003_beckett', quest_list=[dict(id='g_1', title='The Hedgehog, Part 1',
                                                            end_script=dict(script_name='g.lua', scene_name='outro_g_1'))]),
            dict(id='upsell_0004_beckettrecruit', quest_list=[dict(id='r_1', title='Recruit Beckett',
                                                                   end_script=dict(script_name='g.lua', scene_name='outro_r_1'))])]
        self.assertEqual([e['chain'] for e in hss.select(game)], ['upsell_0003_beckett'])
        project, report = hss.translate(game, 'upsell_0003_beckett', keys=keys_for(game), art=False, staging={})
        self.assertEqual(report['quests'], 2)
        texts = [e['text'] for e in play(project, [1, 2, 3, 0]) if e['kind'] == 'line']
        self.assertEqual(texts[-2:], ['Beckett tells his story.', 'Do you have a place for me?'])

    def test_a_chain_another_joins_plays_in_that_ones_episode_and_is_none_of_its_own(self):
        # (The Wild Wes: the game split Part 1 from Parts 2-9; staging's "joins" makes them one episode, owner 2026-12-04)
        from unittest import mock
        import hss_staging
        game = FakeGame()
        SCRIPTS['w.lua'] = '''function outro_w_1(co)
hss.evt(co,"Wes moves in.", "")
end
function outro_w_2(co)
if hss.tutorialIsQuestFinished("w_1") then
hss.evt(co,"The plan begins.", "")
end
end
'''
        self.addCleanup(SCRIPTS.pop, 'w.lua')
        game.config['quest_chain_list'] += [
            dict(id='w', quest_list=[dict(id='w_1', title='Wes, Part 1', end_script=dict(script_name='w.lua',
                                                                                        scene_name='outro_w_1'))]),
            dict(id='w_b', quest_list=[dict(id='w_2', title='Wes, Part 2', end_script=dict(script_name='w.lua',
                                                                                          scene_name='outro_w_2'))])]
        staging = {'joins': ['w_b'], 'scenes': {'outro_w_2': {'narration': ['On Monday...']}}}
        project, report = hss.translate(game, 'w', keys=keys_for(game), art=False, staging=staging)
        self.assertEqual((project.title, report['quests']), ('Wes', 2))
        record = play(project, [1, 2, 3, 0])
        self.assertEqual(record[-1], dict(kind='exit'))
        texts = [e['text'] for e in record if e['kind'] == 'line']
        self.assertEqual(texts[-3:], ['Wes moves in.', 'On Monday...', 'The plan begins.'])
        with mock.patch.object(hss_staging, 'load', lambda c: staging if c == 'w' else {}):
            chains = [e['chain'] for e in hss.select(game)]
        self.assertIn('w', chains)
        self.assertNotIn('w_b', chains)


class ListsTests(unittest.TestCase):
    """hss_lists (owner, 2026-12-05; HSS_SIDE_CONTENT_PLAN.md §3 step 4): lists by kind and the story order, reworked
    2026-12-08 (release order, spread over the chapters, the milestones)."""
    MAINS = ('tutorial', 'prim_0001_a', 'prim_0002_b', 'prim_0003_payton', 'prim_0004_c', 'prim_0011_game')
    RELEASED = {'sec_jock': '2013-09', 'tert_y': '2013-10', 'seasonal_0001_fall': '2013-11',
                'premium_0001_story': '2014-01', 'tert_x_1': '2014-02', 'tert_x_2': '2014-03', 'date_0001_d': '2013-08',
                'upsell_0001_g': '2015-01', 'date_0002_g': '2015-02', 'prim_0012_late': '2017-01-01',
                'tert_0080_late': '2017-02-01', **{m: '2013-08-01' for m in MAINS}}

    def game(self, extra=()):
        def chain(id, *quests):
            return dict(id=id, quest_list=[dict(id=q, viewing_requirements=v) for q, v in quests])
        after = lambda *quests: dict(completed_quests=list(quests))
        game = FakeGame()
        game.config['quest_chain_list'] = [
            *(chain(m, (f'{m}_1', None)) for m in self.MAINS),
            chain('tert_x_1', ('x1_1', after('prim_0002_b_1'))), chain('tert_x_2', ('x2_1', after('x1_1'))),
            chain('date_0001_d', ('d_1', after('prim_0001_a_1'))), chain('tert_y', ('y_1', after('tutorial_1'))),
            chain('premium_0001_story', ('s_1', after('prim_0001_a_1'))),
            chain('seasonal_0001_fall', ('f_1', dict(completed_quests=['tutorial_1'],
                                                      game_state_property=dict(key='hss.m10')))),
            chain('upsell_0001_g', ('g_1', after('prim_0001_a_1'))), chain('date_0002_g', ('dg_1', after('g_1'))),
            chain('sec_jock', ('j_1', None)), chain('tert_hwu', ('h_1', after('tutorial_1'))),
            chain('prim_0012_late', ('l_1', None)),
            chain('seasonal_0002_feb2018', ('w_1', dict(completed_quests=['prim_0002_b_1'],
                                                         game_state_property=dict(key='hss.m2')))),
            chain('tert_0080_late', ('t80_1', None)), *extra]
        return game

    def groups(self, staging=lambda chain: {}, game=None, released=None):
        import hss_lists
        game = game or self.game()
        episodes = [dict(chain=c['id'], episode=n + 1, first_run=c['id'], runs=[c['id']])
                    for n, c in enumerate(game.chains())]
        out = hss_lists.episode_groups(game, episodes, staging=staging,
                                       released=self.RELEASED if released is None else released)
        chain = {str(e['episode']): e['chain'] for e in episodes}
        lists = {label: [chain[k] for k, v in sorted(out['episodes'].items(), key=lambda kv: kv[1][1]) if v[0] == n]
                 for n, label in enumerate(out['labels'])}
        story = [chain[k] for k, _ in sorted(out['episodes'].items(), key=lambda kv: kv[1][2])]
        return out, lists, story

    @staticmethod
    def after(story, chain):
        """The main chapter an episode follows in the story."""
        import hss_lists
        return [c for c in story[:story.index(chain)] if hss_lists.list_of(c) == hss_lists.MAIN][-1]

    def test_each_kind_has_its_list_in_hss_numbering(self):
        out, lists, story = self.groups()
        self.assertEqual(out['labels'], ['Main Story', 'Side Stories', 'Dates', 'Guest Stories', 'Events',
                                         'Clique Stories', 'Extras'])
        self.assertEqual(out['story_order'], 'Story Order')
        self.assertEqual(lists['Main Story'], [*self.MAINS, 'prim_0012_late'])
        self.assertEqual(lists['Side Stories'], ['tert_x_1', 'tert_x_2', 'tert_y', 'tert_0080_late'])  # (the config's)
        self.assertEqual(lists['Dates'], ['date_0001_d', 'date_0002_g'])
        # (the story premiums, then the holidays by month)
        self.assertEqual(lists['Events'], ['premium_0001_story', 'seasonal_0002_feb2018', 'seasonal_0001_fall'])
        self.assertEqual(lists['Extras'], ['tert_hwu'])
        from exp_runtime.addon_features import parse
        import json
        parse(json.dumps({'version': 1, 'game': 'shs', 'pack': hss.PACK_ID, 'episode_groups': out}).encode())

    def test_the_older_side_content_is_spread_over_the_chapters_in_release_order(self):
        # (owner, 2026-12-08: release order, about even over the chapters, never before its floor)
        _, _, story = self.groups()
        side = [c for c in story if c in self.RELEASED and c not in self.MAINS and 'late' not in c]
        # (the date, out first, waits for The Party Girl and then goes ahead of what came out after it)
        self.assertEqual(side, ['sec_jock', 'tert_y', 'seasonal_0001_fall', 'premium_0001_story', 'date_0001_d',
                                'tert_x_1', 'tert_x_2', 'upsell_0001_g', 'date_0002_g'])
        self.assertEqual(self.after(story, 'sec_jock'), 'prim_0001_a')     # (the spread starts after Footbrawl)
        self.assertGreater(len({self.after(story, c) for c in side}), 3)
        self.assertEqual(self.after(story, 'tert_x_1'), self.after(story, 'tert_x_2'))   # (a series reads on together)
        self.assertEqual(story[-1], 'tert_hwu')                             # (the Extras last)

    def test_the_milestones_hold_dates_and_guests_back(self):
        # (a Date only after The Party Girl, a Guest Story only after The Final Challenge, a guest's date after them)
        _, _, story = self.groups()
        self.assertGreater(story.index('date_0001_d'), story.index('prim_0003_payton'))
        self.assertGreater(story.index('upsell_0001_g'), story.index('prim_0011_game'))
        self.assertGreater(story.index('date_0002_g'), story.index('upsell_0001_g'))

    def test_content_released_with_the_later_chapters_follows_the_chapter_out_before_it(self):
        _, _, story = self.groups()
        # (by release: the 2017 side story, then February 2018's event, dated by its name and month)
        self.assertEqual(story[story.index('prim_0012_late'):], ['prim_0012_late', 'tert_0080_late',
                                                                 'seasonal_0002_feb2018', 'tert_hwu'])

    def test_a_staged_place_is_a_floor(self):
        _, _, story = self.groups(lambda chain: {'place': 'prim_0004_c'} if chain == 'tert_y' else {})
        self.assertGreater(story.index('tert_y'), story.index('prim_0004_c'))
        with self.assertRaises(hss.TranslateError):
            self.groups(lambda chain: {'place': 'tert_x_1'} if chain == 'tert_y' else {})
        import hss_lists
        self.assertEqual(hss_lists.list_of('v0050_prim_0043_quiz2'), hss_lists.MAIN)
        self.assertEqual(hss_lists.list_of('v0049_tert_ezra_6'), hss_lists.SIDE)
        self.assertEqual(hss_lists.list_of('upsell_0003_beckett'), hss_lists.GUESTS)

    def test_someone_a_chapter_introduced_first_holds_a_side_story_back(self):
        # (Ezra speaks in a main chapter out before his side stories: they follow it; Koh's side story came first)
        SCRIPTS['cast.lua'] = (
            'function outro_c4(co)\n' + 'hss.dlg(co,"EZRA","Hi.")\n' * 3 + 'end\n'
            'function outro_ez(co)\n' + 'hss.dlg(co,"EZRA","Again.")\n' * 2 + 'end\n'
            'function outro_g(co)\n' + 'hss.dlg(co,"KOH","Yo.")\n' * 3 + 'end\n')
        self.addCleanup(SCRIPTS.pop, 'cast.lua')
        game = self.game()
        quest = lambda q, scene: dict(id=q, end_script=dict(script_name='cast.lua', scene_name=scene))
        by_id = {c['id']: c for c in game.config['quest_chain_list']}
        by_id['prim_0004_c']['quest_list'] = [quest('prim_0004_c_1', 'outro_c4')]
        by_id['prim_0011_game']['quest_list'] = [quest('prim_0011_game_1', 'outro_g')]
        by_id['tert_y']['quest_list'] = [dict(quest('y_1', 'outro_ez'))]
        by_id['sec_jock']['quest_list'] = [dict(quest('j_1', 'outro_g'))]
        released = dict(self.RELEASED, prim_0011_game='2014-06')
        _, _, story = self.groups(game=game, released=released)
        self.assertGreater(story.index('tert_y'), story.index('prim_0004_c'))
        self.assertLess(story.index('sec_jock'), story.index('prim_0011_game'))

    def test_a_guests_own_story_holds_back_the_stories_they_speak_in(self):
        # (Ellie speaks in The Cookie Crumbles, out a week after her Who's That Girl?: it follows hers; so does her
        # sequel, though HSS dated it first and doesn't unlock it by hers: Janey's)
        SCRIPTS['guest.lua'] = (
            'function outro_g(co)\n' + 'hss.dlg(co,"ELLIE","Hi.")\n' * 10 + 'end\n'
            'function outro_y(co)\n' + 'hss.dlg(co,"ELLIE","Cookies!")\n' * 2 + 'end\n')
        self.addCleanup(SCRIPTS.pop, 'guest.lua')
        quest = lambda q, scene: dict(id=q, end_script=dict(script_name='guest.lua', scene_name=scene))
        game = self.game([dict(id='special_0001_g2', quest_list=[quest('g2_1', 'outro_g')])])
        by_id = {c['id']: c for c in game.config['quest_chain_list']}
        by_id['upsell_0001_g']['quest_list'] = [quest('g_1', 'outro_g')]
        by_id['tert_y']['quest_list'] = [quest('y_1', 'outro_y')]
        released = dict(self.RELEASED, tert_y='2015-01-08', special_0001_g2='2014-12')
        _, _, story = self.groups(game=game, released=released)
        self.assertGreater(story.index('tert_y'), story.index('upsell_0001_g'))
        self.assertGreater(story.index('special_0001_g2'), story.index('upsell_0001_g'))
        # (the guest's own story doesn't wait for its sequel)
        _, _, before = self.groups(released=released)
        self.assertEqual(self.after(story, 'upsell_0001_g'), self.after(before, 'upsell_0001_g'))

    def test_all_star_date_is_a_date(self):
        # (owner, 2026-12-08: listed in Events, though it's a "what if" date with Julian as every Date is)
        import hss_lists
        self.assertEqual(hss_lists.list_of('premium_0048_boardwalk'), hss_lists.DATES)
        self.assertEqual(hss_lists.list_of('premium_0055_city'), hss_lists.EVENTS)

    def test_a_guest_placed_by_reading_goes_there_on_top_of_the_spread(self):
        # (owner, 2026-12-08: the guests' introductions as early as their text allows, so the All-Stars join early)
        import hss_lists
        from unittest import mock
        _, _, before = self.groups()
        with mock.patch.dict(hss_lists.GATES, {hss_lists.GUESTS: 'prim_0001_a'}):
            _, _, unplaced = self.groups()
            with mock.patch.dict(hss_lists.GUEST_PLACES, {'upsell_0001_g': 'prim_0002_b'}):
                _, _, story = self.groups()
                self.assertEqual(self.after(story, 'upsell_0001_g'), 'prim_0002_b')
                self.assertGreater(story.index('date_0002_g'), story.index('upsell_0001_g'))
                # (the other side episodes keep their order; the share they spread by just no longer counts the guest,
                # so one may follow a chapter later)
                side = lambda order: [c for c in order if c != 'upsell_0001_g' and hss_lists.list_of(c) != hss_lists.MAIN]
                self.assertEqual(side(story), side(unplaced))
                self.assertLess(story.index('upsell_0001_g'), unplaced.index('upsell_0001_g'))
            with mock.patch.dict(hss_lists.GUEST_PLACES, {'upsell_0001_g': 'tert_y'}):
                with self.assertRaises(hss.TranslateError):
                    self.groups()
        self.assertNotIn('upsell_0001_g', hss_lists.GUEST_PLACES)

    def test_a_yearly_rerun_is_dated_by_its_first_run_unless_its_text_names_its_year(self):
        import hss_lists
        self.assertIn('seasonal_0087_newyears2018', hss_lists.PLAYED_RUN_DATED)
        game = self.game()
        episodes = [dict(chain=c['id'], episode=n + 1, first_run=c['id'], runs=[c['id']])
                    for n, c in enumerate(game.chains())]
        rerun = next(e for e in episodes if e['chain'] == 'seasonal_0002_feb2018')
        rerun['first_run'], rerun['runs'] = 'seasonal_0001_fall', ['seasonal_0001_fall', 'seasonal_0002_feb2018']
        episodes = [e for e in episodes if e['chain'] != 'seasonal_0001_fall']
        out = hss_lists.episode_groups(game, episodes, staging=lambda chain: {}, released=self.RELEASED)
        order = sorted(out['episodes'], key=lambda k: out['episodes'][k][2])
        number = str(rerun['episode'])
        late = str(next(e['episode'] for e in episodes if e['chain'] == 'prim_0012_late'))
        self.assertLess(order.index(number), order.index(late))            # (its first run's 2013 date)

    def test_a_yearly_reruns_name_and_month_date_it(self):
        # (the holiday events' first runs have no date of their own: "valentines2015" and its month do)
        import hss_lists
        game = self.game()
        game.config['quest_chain_list'].insert(-3, dict(id='seasonal_0003_hearts2015', quest_list=[dict(
            id='h15_1', viewing_requirements=dict(game_state_property=dict(key='hss.m2')))]))
        self.assertEqual(hss_lists.YEAR.search('seasonal_0003_hearts2015')[1], '2015')
        _, _, story = self.groups(game=game)
        self.assertGreater(story.index('seasonal_0003_hearts2015'), story.index('premium_0001_story'))

    def test_a_side_story_a_staging_detours_to_is_no_episode(self):
        game = FakeGame()
        game.config['quest_chain_list'] = [dict(id=c, quest_list=[]) for c in ('prim_0006_overnight', 'premium_0003_julian')]
        self.assertEqual([e['chain'] for e in hss.select(game)], ['prim_0006_overnight'])



@unittest.skipUnless(HAS_PIL, 'Pillow')
class DescriptionTests(unittest.TestCase):
    """The add-on's manifest brings its episodes' info cards (hss_descriptions.json; owner, 2026-12-30)."""

    def test_every_staged_story_has_one_in_the_apps_style(self):
        import hss_addon
        texts = json.loads(hss_addon.DESCRIPTIONS.read_text(encoding='utf-8'))
        staged = {path.stem for path in (Path(hss_addon.__file__).parent / 'hss_staging').glob('*.json')}
        self.assertEqual((set(texts) - staged, len(texts)), (set(), 429))
        self.assertEqual(len(set(texts.values())), len(texts))
        for chain, text in texts.items():
            self.assertTrue(text.isascii() and text == text.strip() and text[-1] in '.?!' and '$' not in text, chain)
            self.assertTrue(12 <= len(text.split()) <= 45, chain)

    def test_the_manifest_has_them_by_episode_id(self):
        import hss_addon
        import hss_lists
        from exp_runtime.addon_features import parse
        groups = dict(labels=['Main Story'], episodes={'30': [0, 1, 1]})
        episodes = [dict(chain='tutorial', episode=30), dict(chain='not_described', episode=31)]
        with patch.object(hss_addon.hss, 'select', return_value=episodes), \
                patch.object(hss_lists, 'episode_groups', return_value=groups):
            made = parse(json.dumps(hss_addon.manifest(object())).encode(), 'shs')
        texts = json.loads(hss_addon.DESCRIPTIONS.read_text(encoding='utf-8'))
        self.assertEqual(made['descriptions'], {'30': texts['tutorial']})


if __name__ == '__main__':
    unittest.main()
