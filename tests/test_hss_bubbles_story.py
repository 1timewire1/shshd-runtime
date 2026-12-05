"""High School Story's bubble game as a story calls it (service 227, the creator's hss_bubbles node): its query, the
round's moves, the score back, skips and saves."""
import copy
import json
import unittest

from exp_runtime.creator import Node, ProjectError, compile_project
from exp_runtime.creator.features import DEFAULTS
from exp_runtime.hss_bubbles import PTM
from exp_runtime.runtime import Session
from test_creator import session_for
from test_creator_features import sequence


def story(**params):
    p = sequence(Node('real', 'minigames_available', params={'for': 'hss_bubbles', 'result': 'real'}),
                 Node('game', 'hss_bubbles', params=dict(copy.deepcopy(DEFAULTS['hss_bubbles']),
                                                       **dict(dict(best='(real * 40)', tutorial='0'), **params))),
                 Node('say', text='Score {bubble_score}, real {real}.'))
    p.pack_id = 31650                                       # (High School Story's translations declare their add-on)
    return p


class BubbleStoryTests(unittest.TestCase):
    def session(self, switch=True, **params):
        s = session_for(story(**params))
        s.nr_arena = switch
        return s

    def test_the_round_plays_and_its_score_comes_back(self):
        s = self.session()
        action = s.advance()
        self.assertEqual(action.name, 'hss_bubbles')
        game = s.engine.hss_bubbles
        self.assertEqual((game.high_score, game.tutorial, game.spec['stars']), (40, False, [30, 65, 100]))
        s.hss_bubbles_move('tap')                           # (the goals)
        for _ in range(320):                                # (3-2-1-GO, then the targets open: 1.5 s)
            s.tick(16)
        bubble = next(b for b in game.bubbles if not b.get('gone'))
        x, y = game.target_place(game._answer(bubble['word'])['corner'])
        self.assertTrue(s.hss_bubbles_move('grab', bubble['id']))
        s.hss_bubbles_move('drag', bubble['id'], x - bubble['x'] * PTM, y - bubble['y'] * PTM)
        s.hss_bubbles_move('release', bubble['id'])
        s.tick(20)
        self.assertEqual(game.score, 5)
        self.assertEqual(s.engine.sound_ids, [29480])                 # (good_1.ogg, from the add-on)
        s.hss_bubbles_move('leave')
        action = s.tick(16)
        self.assertEqual(action.details['text'], 'Score 5, real 1.')
        self.assertIsNone(s.engine.hss_bubbles)

    def test_without_the_switch_the_query_says_no(self):
        s = self.session(switch=False)
        self.assertEqual(s.advance().name, 'hss_bubbles')   # (the story itself asks: this one plays on regardless)
        s.skip_hss_bubbles(65)
        self.assertEqual(s.pending.details['text'], 'Score 65, real 0.')

    def test_a_round_under_way_is_saved_and_goes_on(self):
        s = self.session()
        s.advance()
        s.hss_bubbles_move('tap')
        for _ in range(300):
            s.tick(16)
        state = json.loads(json.dumps(s.snapshot()))
        self.assertEqual(state['version'], 53)
        restored = Session.from_snapshot(s.resources, state)
        self.assertEqual(restored.engine.hss_bubbles, s.engine.hss_bubbles)
        for _ in range(100):
            s.tick(16)
            restored.tick(16)
        self.assertEqual(restored.engine.hss_bubbles, s.engine.hss_bubbles)

    def test_the_cheat_skip_gives_three_stars_or_none(self):
        s = self.session()
        s.advance()
        s.skip_minigame(True)
        self.assertEqual(s.pending.details['text'], 'Score 100, real 1.')

    def test_the_report_lists_the_bubbles_and_targets_where_a_finger_finds_them(self):
        from exp_runtime.minigame_report import describe
        s = self.session()
        s.advance()
        self.assertEqual(describe(s)['waits_for'], 'press')                 # (the goals)
        s.hss_bubbles_move('tap')
        for _ in range(320):
            s.tick(16)
        report = describe(s)
        self.assertEqual((report['kind'], report['phase'], report['high_score']), ('hss_bubbles', 'play', 40))
        self.assertEqual([t['at'] for t in report['targets']], [[128, 62], [640, 62]])     # (flush in the top corners)
        self.assertTrue(all(t['open'] for t in report['targets']))
        bubble = s.engine.hss_bubbles.bubbles[0]
        self.assertEqual(report['bubbles'][0]['at'], [round((bubble['x'] * PTM + 192) * 2),
                                                      round((256 - bubble['y'] * PTM) * 2)])

    def test_a_playtests_skip_prompt_offers_the_two_star_score(self):
        from exp_runtime.choice_hints import PLAY, answer_skip_prompt, skip_prompt
        s = self.session()
        s.advance()
        self.assertEqual(skip_prompt(s), [('Skip', 65), ('Play', PLAY)])
        answer_skip_prompt(s, 65)
        self.assertEqual(s.pending.details['text'], 'Score 65, real 1.')

    def test_the_creator_lists_the_service_as_authorable(self):
        from exp_runtime.creator.coverage import RUNTIME_STATUS
        self.assertIn(227, RUNTIME_STATUS)

    def test_a_round_must_be_playable_to_compile(self):
        with self.assertRaises(ProjectError):
            compile_project(story(round=dict(DEFAULTS['hss_bubbles']['round'], word_packs=[])))
        with self.assertRaises(ProjectError):
            compile_project(story(best=''))


if __name__ == '__main__':
    unittest.main()
