"""Apply one authorized never-merge fixture body after terminal claim sync."""
from pathlib import Path
import ast
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-b6-pipe-mutant-01a20b61-never-merge'
I = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-v1'
O = I.parent / 'b6-partial-pipe-mutant-actual-v1'
H = '5a6b36d204b3b9393d946b786c92ecef643c0031'
B = 'e191dd12a31089c465ce56c54016e378a58c9b56'
P = 'tests/unit/deploy/test_brain_spawn_helper.py'
T = 'tests/unit/scaffold/test_linux_gate_brain_composed.py'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
git = lambda *args: subprocess.check_output(['git', '-C', str(R), *args])
assert git('rev-parse', 'HEAD').decode().strip() == H
assert not git('status', '--porcelain').strip()
sync = json.loads((O / 'CLAIM-SYNC.json').read_bytes())
assert sync['terminal'] is True and sync['session'] == 61231 and sync['exit'] in (0, 1)
assert sync['claim_commit_already_pushed'] == H
assert sync['exit'] == 0 or sync['result'] == 'LOCK_HELD_PRESERVED'
assert sha((I / 'B6_PARTIAL_PIPE_NEVER_MERGE.full-index.patch').read_bytes()) == 'a8850a211c298cfd1d1d0db55a3347a36c6b01231d18dfac043042b95a21860a'
assert (R / P).read_bytes() == (I / 'before' / P).read_bytes()
assert (R / T).read_bytes() == (I / 'before' / T).read_bytes() == git('show', B + ':' + T)
assert set(git('diff', '--name-only', B).decode().splitlines()) == {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
subprocess.run(['git', '-C', str(R), 'apply', '--check', str(I / 'B6_PARTIAL_PIPE_NEVER_MERGE.full-index.patch')], check=True, capture_output=True)
subprocess.run(['git', '-C', str(R), 'apply', str(I / 'B6_PARTIAL_PIPE_NEVER_MERGE.full-index.patch')], check=True, capture_output=True)
assert (R / P).read_bytes() == (I / 'source' / P).read_bytes()
assert sha((R / P).read_bytes()) == '96f1e554126d0e386b236665d32e16872a1cfba900aa6a98332be03d9be365e2'
entry = '- **P6-B6-PIPE-MUTANT-ACTUAL-NEVER-MERGE-20261125:** Root-a175 authorized isolated branch codex/p6-b6-pipe-mutant-01a20b61-never-merge; docs-only claim5a6b36 committed/pushed and own postclaim sync61231 TERMINAL preceded mutation without lock override. ONLY _b6_start_worker body restored from preserved CACHE patcha8850a21; actual fixture96f1e554, allothercode/scaffold oracle/current22/default/Kernel/55/Gate byte-held. Nativepin a3e4 unchanged makes this intentionally NOTnativeeligible. One original x86 DIAG-P6-B6-PIPE-MUTANT-20261125 is authorized for exact existing partial-pipe oracle; runtime UNRUN at this commit, expected actual FD identity assertion before fork. Existing fixed21/a5ae reused; no native/SSH/Rootcase/fullqual/provider/phase/deploy. NEVER MERGE; no source authority or safety waiver.\n\n'
p = R / 'docs/HANDOFF.md'
old = p.read_bytes()
assert entry.encode() not in old
p.write_bytes(entry.encode() + old)
(O / 'MUTATION.json').write_bytes((json.dumps({'claim_head': H, 'source_base': B, 'claim_sync': sync, 'only_source_path': P, 'mutant_sha256': sha((R / P).read_bytes()), 'oracle_sha256': sha((R / T).read_bytes()), 'HF_entry': entry, 'HF_before_sha256': sha(old), 'HF_after_sha256': sha(p.read_bytes()), 'never_merge': True, 'native_eligible': False, 'runtime': 'UNRUN'}, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps({'mutant_adopted': True, 'runtime': 'UNRUN', 'native_eligible': False}))
