"""Adopt only the Root-delegated caller/test pair from byte-bound CACHEv2."""
from pathlib import Path
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-scaffold-reconcile-01a20b61'
I = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/portal-single-owner-v2'
O = I.parent / 'portal-actual-adoption-v1'
H = '094bb59116130a7d53c606bc67415e689aac84be'
CLAIM = 'a52c1595ca6980968c2d2e07bc5b0c62ed645383'
FILES = ['scripts/linux_default_ca_control.py', 'tests/unit/scaffold/test_default_ca_library_copy.py']
sha = lambda b: hashlib.sha256(b).hexdigest()
git = lambda *args: subprocess.check_output(['git', '-C', str(R), *args])
assert git('rev-parse', 'HEAD').decode().strip() == H
assert not git('status', '--porcelain').strip()
claim = git('show', CLAIM + ':docs/HANDOFF.md').decode()
assert 'P6-SCAFFOLD-PORTAL-SINGLE-OWNER-CORRECTION-CLAIM-20261124' in claim
assert all(name in claim for name in FILES)
assert sha((I / 'MANIFEST.json').read_bytes()) == '89adc601618e527cb2d20bc51afd811f0f58434f630a16cf0e11738355b444d3'
assert sha((I / 'source' / FILES[0]).read_bytes()) == '059fd5b16be1f3209f08f62c6c8fd4b9fce84d6b3b646f3bf02fabe84656823c'
assert sha((I / 'source' / FILES[1]).read_bytes()) == '82f3ee56f9ee6fa88964c4ab7c807a03456ae2a2ed37ccafdb22ee5d2c09060f'
assert (R / FILES[0]).read_bytes() == (I / 'before.py').read_bytes()
assert not (R / FILES[1]).exists()
assert not O.exists()
O.mkdir(parents=True)
before = {name: sha(git('show', H + ':' + name)) for name in ['scripts/linux_si9_root_control.py', 'tests/unit/scaffold/test_linux_gate_precondition.py', 'tests/unit/scaffold/test_linux_gate_retire.py', 'tests/unit/scaffold/test_linux_gate_router.py']}
for name in FILES:
    (R / name).write_bytes((I / 'source' / name).read_bytes())
(O / 'ADOPTION.json').write_bytes((json.dumps({'base': H, 'root_claim': CLAIM, 'post_claim_sync': {'session': 75870, 'exit': 1, 'result': 'LOCK_HELD_PRESERVED_ROOT_REPORTED'}, 'cache_manifest_sha256': sha((I / 'MANIFEST.json').read_bytes()), 'files': {name: sha((R / name).read_bytes()) for name in FILES}, 'existing_four_held': before, 'runtime': 'UNRUN'}, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps({'adopted_two': FILES, 'runtime': 'UNRUN'}))
