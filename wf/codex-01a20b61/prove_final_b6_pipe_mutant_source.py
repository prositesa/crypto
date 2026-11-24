"""Bind final docs head to the distinct original runtime head before owned cleanup."""
from pathlib import Path
import hashlib
import json
import subprocess

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-b6-pipe-mutant-01a20b61-never-merge'
O = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-actual-v1'
H = '9a5cb3cc6c121f662f8e18557aeef7fccbdcc612'
RUN = 'eb527d60096a482acb9ea8157c6b66c28e8cbef3'
B = 'e191dd12a31089c465ce56c54016e378a58c9b56'
BR = 'codex/p6-b6-pipe-mutant-01a20b61-never-merge'
P = 'tests/unit/deploy/test_brain_spawn_helper.py'
T = 'tests/unit/scaffold/test_linux_gate_brain_composed.py'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
git = lambda *args: subprocess.check_output(['git', '-C', str(R), *args])
assert git('rev-parse', 'HEAD').decode().strip() == H
assert not git('status', '--porcelain').strip()
assert git('ls-remote', 'origin', 'refs/heads/' + BR).decode().split()[0] == H
assert git('rev-parse', H + '^').decode().strip() == RUN
assert set(git('diff', '--name-only', RUN, H).decode().splitlines()) == {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
assert set(git('diff', '--name-only', B, H).decode().splitlines()) == {P, 'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
assert (R / T).read_bytes() == git('show', B + ':' + T)
assert (R / P).read_bytes() == git('show', RUN + ':' + P)
documentation = json.loads((O / 'RESULT-DOCUMENTATION.json').read_bytes())
for name, row in documentation['documents'].items():
    assert sha(git('show', RUN + ':' + name)) == row['before_sha256']
    assert sha((R / name).read_bytes()) == row['after_sha256']
    assert (R / name).read_bytes().replace(row['inserted_text'].encode(), b'', 1) == git('show', RUN + ':' + name)
for path in (P, T):
    p = O / 'source' / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes((R / path).read_bytes())
patch = git('diff', '--full-index', '--binary', B, RUN, '--', P)
(O / 'ACTUAL-NEVER-MERGE.full-index.patch').write_bytes(patch)
result = (O / 'ACTUAL-CAUSAL-RESULT.json').read_bytes()
assert sha(result) == '0ded4dbfef3c873570033bc75e96139d017df419e11d6c37b5ba948fe5c05aec'
record = {'status': 'FINAL_CLEAN_PUSHED_NEVER_MERGE_WITH_CAUSAL_EVIDENCE', 'runtime_source_head': RUN, 'final_documentation_head': H, 'source_base': B, 'branch': BR, 'remote_exact_final_head_verified': True, 'current_worktree_clean': True, 'result_commit_docs_only_code_exact_runtime_head': True, 'all_other_code_exact_e191_except_authorized_worker_body': True, 'entire_oracle_file_byte_held': True, 'ledger_file_sha256': sha((R / 'docs/spec/mistakes-ledger.md').read_bytes()), 'HF_file_sha256': sha((R / 'docs/HANDOFF.md').read_bytes()), 'result_documentation_proof_sha256': sha((O / 'RESULT-DOCUMENTATION.json').read_bytes()), 'actual_causal_result_sha256': sha(result), 'original_archive_sha256': json.loads(result)['archive_sha256'], 'source_fixture_sha256': sha((R / P).read_bytes()), 'oracle_sha256': sha((R / T).read_bytes()), 'actual_patch_sha256': sha(patch), 'never_merge': True, 'native_eligible': False, 'custody': 'RETURNED TO ROOT; helper source work complete; no new runtime authorized', 'phase_release_deploy': 'OPEN'}
p = O / 'FINAL-SOURCE-PROOF.json'
p.write_bytes((json.dumps(record, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps({'head': H, 'runtime_head': RUN, 'final_source_proof_sha256': sha(p.read_bytes()), 'ledger_sha256': record['ledger_file_sha256']}))
