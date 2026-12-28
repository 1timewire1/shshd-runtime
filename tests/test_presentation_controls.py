import copy
import importlib.util
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from exp_runtime.runtime import Session
from test_character_picker import picker_resources
from test_runtime import Resources, host_call, text_words
from test_vm import program
from scratch_settings import scratch_settings


@unittest.skipUnless(importlib.util.find_spec('pygame'), 'desktop extra required')
class PresentationControlTests(unittest.TestCase):
    def make_ui(self, resources):
        import pygame
        from exp_runtime.desktop import Desktop
        os.environ['SDL_VIDEODRIVER'] = 'dummy'
        self.addCleanup(pygame.quit)
        ui = Desktop(Session(resources), audio=False)
        ui.viewport = pygame.Rect(0, 0, 480, 720)
        return ui
