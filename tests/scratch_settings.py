"""A settings file of a test's own (ROADMAP 9.9): an `Application` built without `settings_path` reads and writes the
real app-data settings.json, so one test's choices (episode order, Preferred Language...) carried into the next local
run. Pass `settings_path=scratch_settings(self)`."""
import tempfile
from pathlib import Path


def scratch_settings(case):
    """A settings.json path in a temporary folder that `case` (a TestCase) removes when it ends."""
    folder = tempfile.TemporaryDirectory()
    case.addCleanup(folder.cleanup)
    return Path(folder.name) / 'settings.json'
