"""Bind actual committed mutant metadata before the original one-case DIAG."""
from pathlib import Path
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-b6-pipe-mutant-01a20b61-never-merge'
O = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-actual-v1'
H = 'eb527d60096a482acb9ea8157c6b66c28e8cbef3'
B = 'e191dd12a31089c465ce56c54016e378a58c9b56'
P = 'tests/unit/deploy/test_brain_spawn_helper.py'
T = 'tests/unit/scaffold/test_linux_gate_brain_composed.py'
LABEL = 'DIAG-P6-B6-PIPE-MUTANT-20261125'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
git = lambda *args: subprocess.check_output(['git', '-C', str(R), *args])
assert git('rev-parse', 'HEAD').decode().strip() == H
assert not git('status', '--porcelain').strip()
assert git('rev-parse', H + '^').decode().strip() == '5a6b36d204b3b9393d946b786c92ecef643c0031'
assert git('ls-remote', 'origin', 'refs/heads/codex/p6-b6-pipe-mutant-01a20b61-never-merge').decode().split()[0] == H
assert set(git('diff', '--name-only', B, H).decode().splitlines()) == {P, 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
assert (R / T).read_bytes() == git('show', B + ':' + T)
assert sha((R / P).read_bytes()) == '96f1e554126d0e386b236665d32e16872a1cfba900aa6a98332be03d9be365e2'
argv = ['C:/Python314/python.exe', '-I', str(C / '_wf/codex-01a20b61/run_named_diagnostic.py'), str(R), LABEL, '--head', H, T + '::test_partial_worker_pipe_acquisition_retires_the_first_owned_pair']
record = {'source_head': H, 'source_clean': True, 'remote_exact_head': True, 'source_base': B, 'source_fixture_sha256': sha((R / P).read_bytes()), 'whole_oracle_sha256': sha((R / T).read_bytes()), 'all_other_code_byte_held': True, 'native_eligible': False, 'never_merge': True, 'source_guard_sha256': sha((O / 'ACTUAL-SOURCE-GUARD.json').read_bytes()), 'claim_before_mutation_sync': json.loads((O / 'CLAIM-SYNC.json').read_bytes()), 'label': LABEL, 'argv': argv, 'target': 'x86', 'selectors': [T + '::test_partial_worker_pipe_acquisition_retires_the_first_owned_pair'], 'scope': 'ONE original DIAG, explicitly NOT qualifying; fixed21 NOT repeated', 'windows_product_tests_or_imports': False}
(O / 'RUNTIME-COMMAND.json').write_bytes((json.dumps(record, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps(record))
