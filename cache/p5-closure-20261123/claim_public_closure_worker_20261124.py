"""Claim the exact released public closure in its own temporary task branch."""
from pathlib import Path
import hashlib
import importlib.util
import json

root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
canon = Path('C:/Users/NSDAA/CRYPTO')
worker = root / '.cache/p5-workers/public-closure'
branch = 'codex/p5-public-closure-20261124'
base = '45eaf1ad8078d0a668def4924f95ed7f54f3b7f0'
manifest_path = canon / '.cache/integration/p6-phase-join-01a20b61/p5-public-closure-v3/MANIFEST.json'
assert hashlib.sha256(manifest_path.read_bytes()).hexdigest() == 'b137f6974080648e5d147ae7e52e1ad863f8a4ccea3640a6a7920d1e251d0e20'
manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
paths = sorted(set(manifest['files']) - {'tests/hardening/h3/test_write_paths.py'})
assert len(paths) == 40
paths.append('tests/unit/service/test_server.py::FakePublicHub three methods + td import only')

def module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value

guard = module('g', root / '.cache/p5-closure-20261123/checked_git_evidence.py')
commit = module('c', canon / '_wf/codex-01a20b61/checked_commit.py')
assert not guard.git(root, 'for-each-ref', 'refs/heads/' + branch, '--format=%(refname)')
try:
    worker.lstat()
except FileNotFoundError:
    pass
else:
    raise RuntimeError('Preserve existing task path: ' + str(worker))
guard.git(root, 'worktree', 'add', '-b', branch, str(worker), base)
assert guard.git(worker, 'rev-parse', 'HEAD') == base
assert not guard.git(worker, 'status', '--porcelain')
path = worker / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
name = 'P5-PUBLIC-CLOSURE-V3-20261124'
assert name not in text
note = ('- **' + name + ' / CLAIM:** Root helper p5_public_closure / session01a20925 / win-naji claims ONLY40 released public/fixture paths from P6 v3manifestb137f697/source694ad, '
        'EXCLUDING active H3 scanner, plus only FakePublicHub three missing public methods and td import in test_server.py per supplied snippet. '
        'Work branch codex/p5-public-closure-20261124, isolated .cache/p5-workers/public-closure based Root45e. Canonical evidence .cache/integration/p5-public-closure-20261124. '
        'Paths: ' + ', '.join(paths) + '. '
        'Contextual public17/wire/page-budget and existing fixture adoption; base6b is comparison only, no reset/stale whole copies. Preserve every unleased byte including Root exactpublicR3serverf501/private950 suffix, all19 metadata/admin/runtime files, financial/protection/newcostfixture and shared tools. '
        'No Source17/Kernel/Gate/IMAGE/watch/privateSTATUS dependencies. Existing packet reviews and GREEN evidence reused; original30b95/9 and F4 remain until actual clean source/static/fullPG/review/Root-run Linux. '
        'Startup sync29563 terminalLOCK_HELD preserved, usage23percent/ordinaryallowed, no matching open PR. This claim commit and normal sync precede source writes; Root owns runtime/native dispatch. No phase acceptance.\n\n')
text = text.replace('# HANDOFF: current work\n\n', '# HANDOFF: current work\n\n' + note, 1)
lines = text.splitlines(keepends=True)
index, = [i for i, line in enumerate(lines) if line.startswith('| Phase5 full closure |')]
lines.insert(index, '| ' + name + ' | Root p5_public_closure / session01a20925 / win-naji | Claimed40 v3 public/fixture paths plus FakePublicHub3 methods/td import; H3/server/private/financial/sharedtools excluded. Claim+sync before contextual integration/static; Root gates/review/native/phase remain OPEN. |\n')
path.write_text(''.join(lines), encoding='utf-8', newline='\n')
commit.pipeline(worker, 'docs: claim bounded P5 public dependency closure integration', ['docs/HANDOFF.md'], 'HEAD:' + branch, guard.runner, expected_head=base)
head = guard.git(worker, 'rev-parse', 'HEAD')
assert not guard.git(worker, 'status', '--porcelain')
area = canon / '.cache/integration/p5-public-closure-20261124'
area.mkdir(exist_ok=True)
claim = {'status': 'CLAIM_CLEAN_PUSHED', 'head': head, 'base': base, 'branch': branch,
         'worker': str(worker), 'owned_paths': paths, 'source_writes': False,
         'manifest_sha256': hashlib.sha256(manifest_path.read_bytes()).hexdigest()}
(area / 'claim.json').write_text(json.dumps(claim, indent=2) + '\n', encoding='utf-8')
print(json.dumps(claim))
