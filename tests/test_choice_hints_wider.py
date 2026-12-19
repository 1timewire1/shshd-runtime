"""Choice Hints beyond scores and cues (reference/CHOICE_HINTS_PLAN.md, owner's decisions 2026-11-27): kept evidence (W2),
track notices (W8), translated packs' cues and stats (W6), authored marks (W9), retry loops and chains of picks (W4), and
add-on manifests that declare them (W10). Authored projects only; no original content."""
import json
from pathlib import Path
from types import SimpleNamespace
import unittest

from exp_runtime.choice_hints import HINT_MARKS, preview_choices
from exp_runtime.content import digest
from exp_runtime.creator import Choice, Node, Project, compile_project
from exp_runtime.engine import HINT_MARK_SOUNDS
from exp_runtime.exp import ExpArchive
from exp_runtime.presentation import presentation_record
from exp_runtime.runtime import Session


def session_for(project, *, presentation=None):
    """The project compiled and started, with the record and presentation the library would give it."""
    data = compile_project(project)
    archive = ExpArchive(data)
    resources = SimpleNamespace(library=SimpleNamespace(game_id=project.game, directory=Path('.')),
                                record={'pack_id': project.pack_id, 'titles': ['']},
                                presentation=presentation_record(archive) if presentation is None else presentation,
                                identity=dict(profile='authored', episode_sha256=digest(data)),
                                program=archive.programs().__getitem__, exists=lambda key: key in archive.entries)
    session = Session(resources, ephemeral=True)
    session.advance()
    return session


def kinds(session, **kwargs):
    return [hint.kind for hint in preview_choices(session, **kwargs)]


def to_choice(session):
    """Answer panels (as taps do) up to the next choice."""
    for _ in range(50):
        action = session.pending
        if action is None or action.name == 'choice':
            return action
        if session.transitioning:
            session.tick(session.engine.scene_transition.duration_ms)
            continue
        session.tick(4000)
        if session.pending is action:
            session.answer()
    return session.pending


def choose(session, index):
    session.tick(300)                           # (a choice takes answers after its 250 ms)
    session.answer(index)
    return to_choice(session)


def line(node_id, text, next_id):
    return Node(node_id, text=text, next=next_id)


class KeptEvidenceAndTrackTests(unittest.TestCase):
    def project(self, first, second):
        return Project(title='Hints', start='ask', nodes=[
            Node('ask', 'choice', text='Which?', options=[Choice('First', first[0].id), Choice('Second', second[0].id)]),
            *first, *second, Node('end', 'end')])

    def test_a_score_seen_before_the_panel_budget_runs_out_still_counts(self):
        project = self.project([Node('up', 'notice', text='Score Up!', next='a1'), line('a1', 'One.', 'a2'),
                                line('a2', 'Two.', 'a3'), line('a3', 'Three.', 'end')],
                               [line('b1', 'One.', 'b2'), line('b2', 'Two.', 'b3'), line('b3', 'Three.', 'end')])
        session = session_for(project)
        # Cut off after one panel: the first option's notice was seen; the second's silence proves nothing.
        self.assertEqual(kinds(session, max_panels=1), ['gain', 'unknown'])
        self.assertEqual(kinds(session), ['gain', 'no_gain'])

    def test_a_track_notice_is_amber_unless_every_option_has_it(self):
        session = session_for(self.project([Node('order', 'notice', text='Order Up!', next='end')], [line('b', 'Hm.', 'end')]))
        self.assertEqual(kinds(session), ['track', 'unknown'])
        same = session_for(self.project([Node('o1', 'notice', text='Order Up!', next='end')],
                                        [Node('o2', 'notice', text='Order Up!', next='end')]))
        self.assertEqual(kinds(same), ['unknown', 'unknown'])
        beside = session_for(self.project([Node('s', 'notice', text='Score Up!', next='end')],
                                          [Node('o3', 'notice', text='Chaos Up!', next='end')]))
        self.assertEqual(kinds(beside), ['gain', 'track'])

    def test_high_school_storys_quest_complete_notice_is_no_track(self):
        # (TRANSLATED_QUIET_NOTICES: the answer that ends its quest sooner is no different; H6, 2026-12-01)
        first = [Node('done', 'notice', text='The Heist: complete!', next='end')]
        session = session_for(self.project(first, [line('b', 'Hm.', 'end')]))
        self.assertEqual(kinds(session), ['track', 'unknown'])          # (in another pack, a notice like any)
        session.resources.record['pack_id'] = 31650
        self.assertEqual(kinds(session), ['unknown', 'unknown'])
        order = session_for(self.project([Node('o', 'notice', text='Order Up!', next='end')], [line('c', 'Hm.', 'end')]))
        order.resources.record['pack_id'] = 31650
        self.assertEqual(kinds(order), ['track', 'unknown'])            # (its other notices still count)


class AuthoredMarkTests(unittest.TestCase):
    def test_right_wrong_better_worse_are_silent_marks_the_preview_reads(self):
        from exp_runtime.choice_hints import HINT_MARK_NAMES
        from exp_runtime.creator import compiler
        self.assertEqual(set(HINT_MARKS), set(HINT_MARK_SOUNDS))
        self.assertEqual(compiler.HINT_MARK_NAMES, HINT_MARK_NAMES)
        project = Project(title='Quiz', start='ask', nodes=[
            Node('ask', 'choice', text='Who?', options=[Choice('Ann', 'end', hint='right'), Choice('Bo', 'end', hint='wrong'),
                                                        Choice('Cy', 'end', hint='better'), Choice('Di', 'end', hint='worse'),
                                                        Choice('Ed', 'end')]),
            Node('end', 'end')])
        session = session_for(project)
        self.assertEqual(kinds(session), ['gain', 'loss', 'gain', 'loss', 'no_gain'])
        session.tick(300)
        session.answer(0)
        self.assertFalse(set(session.engine.sound_ids) & HINT_MARK_SOUNDS)   # the mark plays nothing
        self.assertNotIn(session.engine.sound_id, HINT_MARK_SOUNDS)

    def test_a_project_saved_before_hints_loads_with_none(self):
        from exp_runtime.creator import load_project, save_project
        import tempfile
        project = Project(title='Old', start='ask', nodes=[
            Node('ask', 'choice', text='?', options=[Choice('A', 'end'), Choice('B', 'end')]), Node('end', 'end')])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'old.expproj'
            save_project(project, path)
            data = json.loads(path.read_text(encoding='utf-8'))
            for node in data['nodes']:
                for option in node.get('options', ()):
                    option.pop('hint', None)
            path.write_text(json.dumps(data), encoding='utf-8')
            self.assertEqual([o.hint for o in load_project(path).node('ask').options], ['', ''])


class RetryLoopTests(unittest.TestCase):
    def puzzle(self, game='shs'):
        """A wrong answer says so and asks again; the right one goes on."""
        return Project(title='Puzzle', game=game, start='ask', nodes=[
            Node('ask', 'choice', text='Which flower?', options=[Choice('Rose', 'no'), Choice('Lily', 'yes'),
                                                               Choice('Iris', 'no')]),
            line('no', "That's not it.", 'ask'), line('yes', "That's it.", 'end'), Node('end', 'end')])

    def test_a_wrong_answer_that_asks_again_is_red_in_a_creator_story(self):
        for game in ('shs', 'cod'):
            with self.subTest(game=game):
                self.assertEqual(kinds(session_for(self.puzzle(game))), ['loss', 'gain', 'loss'])

    def test_only_episodes_that_ask_for_it_read_loops(self):
        self.assertEqual(kinds(session_for(self.puzzle(), presentation={})), ['unknown', 'unknown', 'unknown'])
        self.assertEqual(kinds(session_for(self.puzzle()), loops=False), ['unknown', 'unknown', 'unknown'])

    def test_a_menu_that_remembers_what_was_looked_at_is_not_a_puzzle(self):
        project = Project(title='Hub', start='ask', nodes=[
            Node('ask', 'choice', text='Look around?', options=[Choice('The desk', 'seen'), Choice('Leave', 'end')]),
            Node('seen', 'set', variable='desk', value=1, next='desc'), line('desc', 'Papers.', 'ask'), Node('end', 'end')])
        self.assertEqual(kinds(session_for(project)), ['unknown', 'unknown'])

    def vision(self):
        """Two picks of three, A and C right; a wrong pair starts over from the first pick (User Test's vision, made small)."""
        def pick(node_id, a, c):
            return Node(node_id, 'choice', text=f'Pick {node_id}', options=[Choice('A', a), Choice('B', node_id + 'b'),
                                                                          Choice('C', c)])
        plus = lambda node_id, next_id: Node(node_id, 'set', variable='right', params={'expression': '(right + 1)'},
                                             next=next_id)
        return Project(title='Vision', start='reset', nodes=[
            Node('reset', 'set', variable='right', value=0, next='p1'),
            pick('p1', 'p1a', 'p1c'), plus('p1a', 'p2'), plus('p1c', 'p2'), Node('p1b', 'set', variable='spare', value=0,
                                                                                 next='p2'),
            pick('p2', 'p2a', 'p2c'), plus('p2a', 'check'), plus('p2c', 'check'), Node('p2b', 'set', variable='spare',
                                                                                       value=0, next='check'),
            Node('check', 'branch', params={'expression': '(right == 2)'}, next='yes', otherwise='no'),
            line('no', "That's not it.", 'reset'), line('yes', 'It comes into focus.', 'end'), Node('end', 'end')])

    def test_a_right_set_whose_story_runs_long_still_goes_on(self):
        # User Test's rebuilt vision (2026-11-27): after the right pair, more lines than a preview's 48 panels before the next
        # decision. A branch cut off that far past the chain has gone on; it used to leave every pick unmarked.
        project = self.vision()
        project.nodes = [n for n in project.nodes if n.id != 'yes']
        project.nodes += [line('yes', 'It comes into focus.', 'l0')] + [
            line(f'l{k}', f'Line {k}.', f'l{k + 1}' if k < 59 else 'end') for k in range(60)]
        self.assertEqual(kinds(session_for(project)), ['gain', 'loss', 'gain'])

    def test_a_new_attempt_is_not_misled_by_the_last_ones_picks(self):
        # The g54 round (2026-11-27): after a wrong set that began with a right item, the next attempt's first pick showed
        # that item red: going there reached the old attempt's second pick, which the chain still held, and read as a way
        # back. Only the picks before the current one lead here.
        session = session_for(self.vision())
        for _ in range(3):
            choose(session, 0)                  # A (right), then
            self.assertEqual(kinds(session), ['gain', 'loss', 'gain'])
            choose(session, 1)                  # B (wrong): "That's not it." and the first pick again
            self.assertEqual(session.pending.details['text'], 'Pick p1')
            self.assertEqual(kinds(session), ['gain', 'loss', 'gain'])

    def test_a_chain_of_picks_marks_each_pick_and_a_lost_one_all_red(self):
        session = session_for(self.vision())
        self.assertEqual(kinds(session), ['gain', 'loss', 'gain'])
        right = session_for(self.vision())
        choose(right, 0)
        self.assertEqual(right.pending.details['text'], 'Pick p2')
        self.assertEqual(kinds(right), ['gain', 'loss', 'gain'])     # B sends the pair back to the first pick
        wrong = session_for(self.vision())
        choose(wrong, 1)
        self.assertEqual(kinds(wrong), ['loss', 'loss', 'loss'])     # no right pair is left (decision 8)
        # Starting over after "That's not it.", the first pick is marked again.
        choose(wrong, 0)
        self.assertEqual(wrong.pending.details['text'], 'Pick p1')
        self.assertEqual(kinds(wrong), ['gain', 'loss', 'gain'])


class TranslatedPackTests(unittest.TestCase):
    def stats(self, first, second):
        def score(node_id, key, value, next_id):
            return Node(node_id, 'score', params=dict(owner=0, key=key, operation='add', value=value, notification='',
                                                      result='r'), next=next_id)
        nodes = [Node('ask', 'choice', text='?', options=[Choice('One', 'a0'), Choice('Two', 'b0')])]
        for prefix, changes in (('a', first), ('b', second)):
            for k, (key, value) in enumerate(changes):
                nodes.append(score(f'{prefix}{k}', key, value, f'{prefix}{k + 1}' if k + 1 < len(changes) else 'end'))
        return Project(title='Stats', start='ask', pack_id=31700, nodes=[*nodes, Node('end', 'end')])

    def test_surviving_hollywoods_stats_weighed_against_each_other(self):
        money, looks, body, stress = 32000, 32001, 32002, 32003
        cases = ((((looks, 2),), ((stress, 2),), ['gain', 'loss']),
                 (((body, 1), (stress, -2)), ((money, -10),), ['gain', 'loss']),
                 (((money, -10), (body, 1), (stress, -2)), ((money, 5), (stress, 1)), ['gain', 'mixed']))
        for first, second, expected in cases:
            with self.subTest(first=first, second=second):
                self.assertEqual(kinds(session_for(self.stats(first, second))), expected)

    def test_a_change_every_option_shares_says_nothing(self):
        # Decision (c), 2026-11-27: Surviving Hollywood's map, where every trip costs a point of stress. The trips go
        # unmarked, the job is judged by its own money and the stress beyond the trip's, and a page that only comes back to
        # the question (Stats) takes no part.
        money, stress = 32000, 32003

        def score(node_id, key, value, next_id):
            return Node(node_id, 'score', params=dict(owner=0, key=key, operation='add', value=value, notification='',
                                                      result='r'), next=next_id)

        def where(job_stress):
            return Project(title='Map', start='ask', pack_id=31700, nodes=[
                Node('ask', 'choice', text='Where to?', options=[Choice('Park', 'p'), Choice('Gym', 'g'), Choice('Job', 'j0'),
                                                               Choice('Stats', 'stats')]),
                score('p', stress, 1, 'end'), score('g', stress, 1, 'end'),
                score('j0', money, 30, 'j1'), score('j1', stress, job_stress, 'end'),
                line('stats', 'Money: $40.', 'ask'), Node('end', 'end')])
        for job_stress, job in ((7, 'mixed'), (5, 'gain'), (9, 'loss')):     # $30 = 6 points against 6, 4 or 8 more stress
            with self.subTest(job_stress=job_stress):
                self.assertEqual(kinds(session_for(where(job_stress))), ['unknown', 'unknown', job, 'unknown'])
        both = self.stats(((stress, 7),), ((stress, 7),))                   # "Left" / "Right", both stress +7
        self.assertEqual(kinds(session_for(both)), ['unknown', 'unknown'])
        more = self.stats(((stress, 1),), ((stress, 3),))                   # the same way, one further
        self.assertEqual(kinds(session_for(more)), ['unknown', 'loss'])
        free = Project(title='Free day', start='ask', pack_id=31700, nodes=[    # a day whose trips cost nothing
            Node('ask', 'choice', text='Where to?', options=[Choice('Park', 'p'), Choice('Job', 'j')]),
            line('p', 'The park.', 'end'), score('j', money, 30, 'end'), Node('end', 'end')])
        self.assertEqual(kinds(session_for(free)), ['unknown', 'gain'])     # no red beside the job in a stat pack

    def test_turning_tony_down_or_ignoring_mike_counts_against_them(self):
        # Owner, 2026-11-28: the epilogue's verdicts read the times you turned Tony down (84 + 86) and ignored Mike
        # (83 + 85); bedtime moves this week's into the other pair, which is no change at all.
        mike, tony, mike_before, tony_before, looks = 32083, 32084, 32085, 32086, 32001
        self.assertEqual(kinds(session_for(self.stats(((tony, 1),), ((looks, 0),)))), ['loss', 'unknown'])
        self.assertEqual(kinds(session_for(self.stats(((mike, 1),), ((looks, 1),)))), ['loss', 'gain'])
        bedtime = ((mike, -2), (tony, -2), (mike_before, 2), (tony_before, 2))
        self.assertEqual(kinds(session_for(self.stats(bedtime, ((looks, 1),)))), ['unknown', 'gain'])

    def test_a_tone_alone_beside_a_stat_says_nothing(self):
        # Owner, 2026-11-28 ("Tony"): "Yeah" costs a point of stress, "No, it's The Jeff" only plays the fail tone. Where
        # an answer moves a stat, a tone alone isn't a verdict; with no stat in the question, the tone still is.
        from test_choice_hints import choice_session
        from test_runtime import host_call
        fail = 26906
        both = choice_session(lambda _: host_call(52, 0, 32003, 1), lambda _: host_call(79, fail))
        both.resources.record['pack_id'] = 31700
        self.assertEqual(kinds(both), ['loss', 'unknown'])
        alone = choice_session(lambda _: [], lambda _: host_call(79, fail))
        alone.resources.record['pack_id'] = 31700
        self.assertEqual(kinds(alone), ['unknown', 'loss'])

    def test_x360_reactions_and_hollywoods_tones_are_cues(self):
        from test_choice_hints import choice_session
        from test_runtime import host_call
        for pack, right, wrong in ((31400, 26985, 26986), (31400, 26985, 26987), (31400, 26988, 26982),
                                   (31700, 26910, 26906)):
            with self.subTest(pack=pack, wrong=wrong):
                session = choice_session(lambda _: host_call(79, right), lambda _: host_call(79, wrong))
                self.assertEqual(kinds(session), ['unknown', 'unknown'])        # another pack's sounds say nothing
                session.resources.record['pack_id'] = pack
                self.assertEqual(kinds(session), ['gain', 'loss'])

    def test_a_sting_every_x360_answer_plays_says_nothing(self):
        """The X360 fail sting is also a scene's record scratch: in a Monday Planner question every answer plays it, so
        it tells them apart no more than the scene does (TRANSLATED_SHARED_TONES; owner, 2026-11-28)."""
        from test_choice_hints import choice_session
        from test_runtime import host_call
        sting, objective = 26982, 26988
        both = choice_session(lambda _: host_call(79, sting), lambda _: host_call(79, sting))
        both.resources.record['pack_id'] = 31400
        self.assertEqual(kinds(both), ['unknown', 'unknown'])
        one = choice_session(lambda _: host_call(79, sting), lambda _: [])
        one.resources.record['pack_id'] = 31400
        self.assertEqual(kinds(one), ['loss', 'unknown'])
        beyond = choice_session(lambda _: host_call(79, sting) + host_call(79, objective), lambda _: host_call(79, sting))
        beyond.resources.record['pack_id'] = 31400
        self.assertEqual(kinds(beyond), ['gain', 'no_gain'])     # the objective beyond the shared sting; nothing beside it


class BrewTests(unittest.TestCase):
    """The BREW packs (CHOICE_HINTS_PLAN.md, the Fall '06 analysis; owner 2026-11-27): their own 0-100 relationship value
    (P1) and the two traits their outcomes follow (P2, narrow)."""

    def session(self, first, second, pack=31200, before=()):
        from test_choice_hints import choice_session
        from test_runtime import host_call
        s = choice_session(lambda _: host_call(52, *first), lambda _: host_call(52, *second))
        s.resources.record['pack_id'] = pack
        for owner, key, value in before:
            s.engine.numbers[s.engine.number_key(owner, key)] = value
        return s

    def test_brews_own_relationship_value_is_read_in_its_packs(self):
        for pack in (31000, 31100, 31200):
            with self.subTest(pack=pack):
                s = self.session((42, 30407, 58), (42, 30407, 46), pack, before=[(42, 30407, 50)])     # a tip: +8, -4
                self.assertEqual(kinds(s), ['gain', 'loss'])
        elsewhere = self.session((42, 30407, 58), (42, 30407, 46), 31300, before=[(42, 30407, 50)])
        self.assertEqual(kinds(elsewhere), ['unknown', 'unknown'])
        # In a BREW pack its 407 (the icons, which follow the value in bands) isn't read beside it.
        icons = self.session((3, 407, 1), (3, 407, -1), 31200)
        self.assertEqual(kinds(icons), ['unknown', 'unknown'])

    def test_brains_and_athletics_are_stats_the_other_traits_not(self):
        s = self.session((0, 402, 3), (0, 401, -1))                         # a documentary / a pick that costs athletics
        self.assertEqual(kinds(s), ['gain', 'loss'])
        for key in (403, 404, 405, 406):
            with self.subTest(key=key):
                self.assertEqual(kinds(self.session((0, key, 3), (0, key, -2))), ['unknown', 'unknown'])

    def test_a_brew_answer_with_no_cue_beside_a_right_one_stays_red(self):
        # (Surviving Hollywood's "a change-nothing option is unmarked" is its own: TRANSLATED_SHARED_COSTS.)
        from test_choice_hints import choice_session
        from test_runtime import host_call
        s = choice_session(lambda _: host_call(79, 26911), lambda _: [])
        s.resources.record['pack_id'] = 31100
        self.assertEqual(kinds(s), ['gain', 'no_gain'])

    def test_a_manifest_names_its_relationship_key(self):
        from exp_runtime.addon_features import ManifestError, contributions, parse
        manifest = parse(json.dumps({'version': 1, 'game': 'cod', 'pack': 31950, 'relationship_key': 30500}).encode())
        self.assertEqual(contributions('ust', manifest)['TRANSLATED_RELATIONSHIP_KEYS'], {31950: 30500})
        with self.assertRaises(ManifestError):
            parse(json.dumps({'version': 1, 'game': 'cod', 'pack': 31950, 'relationship_key': 0}).encode())


class PreviewBudgetTests(unittest.TestCase):
    def test_brew_translations_get_a_larger_instruction_budget(self):
        # The full BREW pass (2026-11-27): their cues come after 6,000 instructions; other packs gained nothing from more.
        from exp_runtime.choice_hints import preview_steps
        from test_choice_hints import choice_session
        from test_runtime import host_call
        session = choice_session(lambda _: host_call(79, 8007), lambda _: host_call(79, 8003))
        self.assertEqual((preview_steps(session), preview_steps(session, 12000)), (6000, 12000))
        for pack, steps in ((31000, 20000), (31100, 20000), (31200, 20000), (31300, 6000), (31700, 6000)):
            with self.subTest(pack=pack):
                session.resources.record['pack_id'] = pack
                self.assertEqual(preview_steps(session), steps)
        session.resources.record['pack_id'] = 31100
        self.assertEqual(preview_steps(session, 12000), 40000)          # (a typed answer's)


class FinishedCopiesTests(unittest.TestCase):
    """The g54 round (2026-11-28): a preview's copies were cyclic garbage. The app's session is attached to its
    RuntimeProcess (session.process, process.current), so each copy got its own process pointing back at it, and only a
    full collection, which a preview holds off, could free them: +177 Sessions and +26 MB a preview, slower each round."""

    @staticmethod
    def live_sessions():
        import gc
        return sum(1 for o in gc.get_objects() if type(o) is Session)

    def previewed(self, session, expected):
        import gc
        from exp_runtime.process import RuntimeProcess
        process = RuntimeProcess()
        process.attach(session, restored=True)
        gc.collect()
        before = self.live_sessions()
        was = gc.isenabled()
        gc.disable()                                    # (as desktop_choice._quietly holds it off)
        try:
            self.assertEqual(kinds(session), expected)
            self.assertEqual(self.live_sessions(), before)      # every copy already freed by its last reference
        finally:
            if was:
                gc.enable()
        self.assertIs(process.current, session)

    def test_a_copy_shares_the_process_and_is_freed_at_once(self):
        import gc, weakref
        from copy import deepcopy
        from exp_runtime.process import RuntimeProcess
        session = session_for(RetryLoopTests().puzzle())
        process = RuntimeProcess()
        process.attach(session, restored=True)
        copy = deepcopy(session, {id(session.resources): session.resources})
        self.assertIs(copy.process, process)
        self.assertIs(process.current, session)
        gone = weakref.ref(copy)
        was = gc.isenabled()
        gc.disable()
        try:
            del copy
            self.assertIsNone(gone())
        finally:
            if was:
                gc.enable()

    def test_previews_leave_no_copies_behind(self):
        # The deferred comparison (an answer scored at the next question) and the retry-loop search, each with its own
        # recursive helper, as well as the first branches.
        later = Project(title='Later', start='ask', nodes=[
            Node('ask', 'choice', text='Which?', options=[Choice('A', 'a'), Choice('B', 'b')]),
            Node('a', 'set', variable='x', value=1, next='ask2'), Node('b', 'set', variable='x', value=0, next='ask2'),
            Node('ask2', 'choice', text='Ready?', options=[Choice('Yes', 'check'), Choice('Sure', 'check')]),
            Node('check', 'branch', params={'expression': '(x == 1)'}, next='up', otherwise='end'),
            Node('up', 'notice', text='Score Up!', next='end'), Node('end', 'end')])
        self.previewed(session_for(later), ['gain', 'no_gain'])
        self.previewed(session_for(RetryLoopTests().vision()), ['gain', 'loss', 'gain'])


class ManifestTests(unittest.TestCase):
    def test_a_manifest_declares_cues_stats_and_retry_loops(self):
        from exp_runtime.addon_features import ManifestError, contributions, parse
        manifest = parse(json.dumps({'version': 1, 'game': 'cod', 'pack': 31950, 'feedback_cues': {'26901': 1, '26902': -1},
                                     'stat_hints': {'40000': 1, '40001': -0.5}, 'choice_loops': True}).encode())
        out = contributions('ust', manifest)
        self.assertEqual(out['TRANSLATED_FEEDBACK_MUSIC'], {31950: {26901: 1, 26902: -1}})
        self.assertEqual(out['TRANSLATED_STAT_HINTS'], {31950: {40000: 1, 40001: -0.5}})
        self.assertEqual(out['CHOICE_LOOP_PACKS'], (31950,))
        for bad in ({'feedback_cues': {'x': 1}}, {'feedback_cues': {'1': 0}}, {'stat_hints': {}}, {'choice_loops': 1}):
            with self.subTest(bad=bad), self.assertRaises(ManifestError):
                parse(json.dumps({'version': 1, 'game': 'cod', 'pack': 31950, **bad}).encode())


class AuthoredMarksTests(unittest.TestCase):
    """ROADMAP 3.44 (AUTHORED_MARKS_PLAN.md): an add-on's `choice_marks` name a question's right and wrong answers."""

    def test_a_manifest_declares_marks_by_episode(self):
        from exp_runtime.addon_features import ManifestError, contributions, parse
        marks = {'12': [{'title': 'Pop Quiz', 'options': ['A', 'B'], 'marks': {'0': 'right', '1': 'wrong'}}]}
        manifest = parse(json.dumps({'version': 1, 'game': 'shs', 'pack': 31100, 'choice_marks': marks}).encode())
        self.assertEqual(contributions('shsbrew', manifest)['TRANSLATED_CHOICE_MARKS'], {31100: {12: tuple(marks['12'])}})
        both = dict(marks, **{'31000:7': marks['12']})            # (one add-on serving several packs)
        manifest = parse(json.dumps({'version': 1, 'game': 'shs', 'pack': 31100, 'choice_marks': both}).encode())
        self.assertEqual(contributions('shsbrew', manifest)['TRANSLATED_CHOICE_MARKS'],
                         {31100: {12: tuple(marks['12'])}, 31000: {7: tuple(marks['12'])}})
        for bad in ({}, {'x': []}, {'12': []}, {'x:12': marks['12']}, {'0:12': marks['12']}, {'31000:': marks['12']}, {'12': [{'options': ['A'], 'marks': {'1': 'right'}}]},
                    {'12': [{'options': ['A'], 'marks': {'0': 'good'}}]}, {'12': [{'options': 'A', 'marks': {'0': 'right'}}]}):
            with self.subTest(bad=bad), self.assertRaises(ManifestError):
                parse(json.dumps({'version': 1, 'game': 'shs', 'pack': 31100, 'choice_marks': bad}).encode())

    def marked(self, entries):
        from unittest import mock
        session = session_for(Project(title='Marks', start='ask', nodes=[
            Node('ask', 'choice', text='Which?',
                 options=[Choice(' Play it humble. ', 'end'), Choice('Heck yes!', 'end'), Choice('Shrug', 'end')]),
            Node('end', 'end')]))
        to_choice(session)
        session.resources.record['episode_id'] = 5
        real = __import__('exp_runtime.content', fromlist=['pack_setting']).pack_setting

        def setting(resources, table, default=None):
            return {5: entries} if table == 'TRANSLATED_CHOICE_MARKS' else real(resources, table, default)
        with mock.patch('exp_runtime.content.pack_setting', setting):
            return kinds(session)

    def test_authored_marks_show_over_the_preview_for_the_answers_they_name(self):
        self.assertEqual(self.marked([{'options': ['Play it humble.', 'Heck yes!', 'Shrug'], 'marks': {'0': 'better', '1': 'worse'}}]),
                         ['gain', 'loss', 'unknown'])
        self.assertEqual(self.marked([{'options': ['Play it humble.', 'Heck yes!', 'Shrug'],
                                       'marks': {'0': 'wrong', '1': 'right', '2': 'wrong'}}]), ['loss', 'gain', 'loss'])

    def test_a_question_matches_by_its_options_and_any_title_or_text_given(self):
        options = ['Play it humble.', 'Heck yes!', 'Shrug']
        self.assertEqual(self.marked([{'options': options, 'text': 'Which?',
                                       'marks': {'0': 'right'}}])[0], 'gain')
        for entry in ({'options': options[:2]}, {'options': options, 'title': 'Pop Quiz'}, {'options': options, 'text': 'What?'}):
            with self.subTest(entry=entry):
                self.assertEqual(self.marked([dict(entry, marks={'0': 'right'})]), ['unknown'] * 3)


if __name__ == '__main__':
    unittest.main()
