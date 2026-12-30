"""Import first in a tool that writes something shipped: this checkout's own packages, not whichever `exp_runtime` is
installed (an editable install can point at another checkout, whose code and tables would then be written here without a
word; audit TOOL-8)."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(path) for path in sorted((ROOT / 'packages').glob('*/src'))]

import exp_runtime  # noqa: E402

if ROOT not in Path(list(exp_runtime.__path__)[0]).resolve().parents:
    raise SystemExit(f'exp_runtime comes from {list(exp_runtime.__path__)[0]}, not this checkout ({ROOT})')
