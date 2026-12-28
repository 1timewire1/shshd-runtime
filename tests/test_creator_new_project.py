"""A pack number of its own for each new Creator project (owner, 2026-12-28; audit IMP-3): every one was pack 30000, episode
1, and two episodes with the same numbers are versions of one another."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from exp_runtime.creator.model import NEW_PACKS, Project, load_project, new_project
from exp_runtime.creator.workspace import Workspace
from exp_runtime.presentation import TRANSLATION_PACKS


class NewProjectTests(unittest.TestCase):
    def test_new_projects_get_their_own_number_clear_of_the_games(self):
        self.assertEqual(set(NEW_PACKS) & {0, 100, 10000, 11000, 12000, 20000, 23345, 30000, 30998, 30999, 32000,
                                           *TRANSLATION_PACKS}, set())
        self.assertTrue(all(0 < pack <= 32767 for pack in NEW_PACKS))
        numbers = {new_project().pack_id for _ in range(20)}
        self.assertLessEqual(numbers, set(NEW_PACKS))
        self.assertGreater(len(numbers), 1)
        self.assertEqual((new_project(pack_id=0).pack_id, new_project(pack_id=5).pack_id), (0, 5))
        self.assertEqual(Project().pack_id, 30000)                  # (what a project file saved without one means)

    def test_mcps_new_project_too(self):
        with tempfile.TemporaryDirectory() as directory, patch('secrets.choice', return_value=24680):
            workspace = Workspace(Path(directory))
            self.assertEqual(workspace.create('a.expproj', 'One')['pack_id'], 24680)
            self.assertEqual(workspace.create('b.expproj', 'Two', pack_id=77, episode_id=2)['pack_id'], 77)
            self.assertEqual(load_project(Path(directory) / 'a.expproj').pack_id, 24680)


if __name__ == '__main__':
    unittest.main()
