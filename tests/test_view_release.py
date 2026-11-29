"""An episode's view lets go when the next starts (episode_thumbnails.release_episode_caches)."""
import ast
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1] / 'packages'


class StackedCacheTests(unittest.TestCase):
    def test_no_method_has_two_lru_caches(self):
        # cache_clear reaches only the outer one, so the inner keeps its `self` and every view it saw: note_image's two
        # kept each episode's whole view alive (about 115 MB an episode, on a phone), while the method its first
        # decorator had been written for, frame_native, went uncached.
        stacked = []
        for path in ROOT.rglob('*.py'):
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    caches = [d for d in node.decorator_list if 'lru_cache' in ast.unparse(d) or ast.unparse(d) == 'cache'
                              or ast.unparse(d).startswith('cache(')]
                    if len(caches) > 1:
                        stacked.append(f'{path.name}:{node.lineno} {node.name}')
        self.assertEqual(stacked, [])

    def test_the_frames_are_cached_once(self):
        from exp_runtime.desktop_dialogue import DialogueRenderer
        self.assertTrue(callable(getattr(DialogueRenderer.frame_native, 'cache_clear', None)))
        self.assertFalse(hasattr(DialogueRenderer.note_image.__wrapped__, 'cache_clear'))


class DroppedGameTests(unittest.TestCase):
    def test_a_dropped_story_leaves_the_method_caches(self):
        # The g54, 2026-11-29: an ended episode's DialogueRenderer stayed in bottom_bar_layer's cache (its `self`), and
        # with it the Desktop (`image` is Desktop._image) and the story's art, until the next episode started.
        import gc
        import sys
        import types
        import weakref
        from functools import lru_cache
        from exp_runtime.application import Application

        module = types.ModuleType('exp_runtime.dropped_story_fixture')

        class Renderer:
            def __init__(self, view):
                self.view = view

            @lru_cache(maxsize=4)
            def layer(self, text):
                return text

        Renderer.__module__ = module.__name__
        module.Renderer = Renderer
        sys.modules[module.__name__] = module
        self.addCleanup(sys.modules.pop, module.__name__, None)

        class View:
            pass

        view = View()
        Renderer(view).layer('bar')                 # (the cache now keeps that renderer, and its view)
        gone = weakref.ref(view)
        del view
        gc.collect()
        self.assertIsNotNone(gone())
        app = types.SimpleNamespace(game=object())
        Application.drop_game(app)
        gc.collect()
        self.assertIsNone(app.game)
        self.assertIsNone(gone())


if __name__ == '__main__':
    unittest.main()
