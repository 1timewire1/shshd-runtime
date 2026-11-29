"""G5 (owner, 2026-11-29): Extras' trophy count and its list, for the open game."""
from types import SimpleNamespace
import unittest


class TrophyListTests(unittest.TestCase):
    def app(self, earned):
        from exp_runtime.application import Application
        episodes = [dict(id='a', name='a.exp', pack_id=1, episode_id=1, titles=['2: Beta']),
                    dict(id='a2', name='a.exp', pack_id=1, episode_id=1, titles=['2: Beta']),      # an older copy
                    dict(id='b', name='b.exp', pack_id=1, episode_id=2, titles=['1: alpha']),
                    dict(id='c', name='c.exp', pack_id=1, episode_id=3, titles=['Gamma']),
                    dict(id='x', name='x.exp', pack_id=9, episode_id=1, titles=['Other game'])]
        app = SimpleNamespace(library=SimpleNamespace(episodes=episodes),
                              state=SimpleNamespace(title_language='en', trophies=set(earned)))
        app.episode_filter = lambda: (lambda record: record['pack_id'] == 1)
        app.trophy_eligible = lambda: frozenset({'a', 'a2', 'b', 'x'})
        app.trophy_summary = lambda: Application.trophy_summary(app)
        return app, Application

    def test_one_per_episode_file_sorted_by_title_for_the_open_game(self):
        app, Application = self.app({'a2'})
        earned, left = Application.trophy_summary(app)
        self.assertEqual((earned, left), (['Beta'], ['alpha']))            # an older copy's trophy counts; c can't earn one
        text = Application.trophy_list_text(app)
        self.assertEqual(text.split('\n'), ['Still to earn (1):', 'alpha', '', 'Earned (1):', 'Beta'])

    def test_none_earned_yet(self):
        app, Application = self.app(set())
        self.assertEqual(Application.trophy_list_text(app).split('\n')[-1], 'None yet.')


if __name__ == '__main__':
    unittest.main()
