from pathlib import Path
import sys
sys.path.insert(0,'C:/Users/NSDAA/CRYPTO/.venv/Lib/site-packages')
sys.path.insert(0,'C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO')
from scripts import sync_state
assert Path(sync_state.__file__).resolve()==Path('C:/Users/NSDAA/.codex/worktrees/p5-audit-close/CRYPTO/scripts/sync_state.py').resolve()
import pytest
raise SystemExit(pytest.main(sys.argv[1:]))
