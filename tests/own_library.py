"""The SHS library the checks on real episodes read (MAINTAINERS.md, "Testing with your own game files"): SHSHD_TEST_LIBRARY's
folder, or `.shs-library` in the repository root. Nothing here writes to it."""
import os
from pathlib import Path

LIBRARY = Path(os.environ.get('SHSHD_TEST_LIBRARY') or Path(__file__).resolve().parents[1] / '.shs-library')
