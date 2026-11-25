"""Resume metadata only after the already-created adoption commit was pushed."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
D = A / 'paper-local-operating-20261125/core'
BASE = 'c1af5771692a2ef5ea03490a730bac4b40369749'
HEAD = '95cdbf7d0d0b7e4884203e2b2168f333270a6f8d'
s = importlib.util.spec_from_file_location('resume_local_git',R / '.cache/p5-closure-20261123/checked_git_evidence.py')
g = importlib.util.module_from_spec(s)
s.loader.exec_module(g)
assert g.git(R,'rev-parse','HEAD') == HEAD and not g.git(R,'status','--porcelain')
assert g.git(R,'rev-parse','HEAD^') == BASE
assert g.git(R,'ls-remote','origin','refs/heads/claude/p5-path-merge').split()[0] == HEAD
m = json.loads((D / 'manifest.json').read_text())
pending = {row['path']:(D / Path(row['candidate']).name).read_bytes() for row in m['adopt_files']}
assert set(g.git(R,'diff','--name-only',BASE,HEAD,'--','.',':(exclude)docs/**').splitlines()) == set(pending)
for name,raw in pending.items():
    assert (R / name).read_bytes() == raw
# This tail only records the completed source equation/continuity; it never edits
# tracked files, commits, stages, or dispatches the completed adoption again.
source = (R / '.cache/p5-closure-20261123/adopt_paper_local_operating_20261125.py').read_text()
marker = "head = g.git(R,'rev-parse','HEAD')\n"
assert source.count(marker) == 1
tail = marker + source.split(marker,1)[1]
assert 'c.pipeline(' not in tail and '.write_bytes(' not in tail
exec(compile(tail,'completed_adoption_metadata','exec'))
