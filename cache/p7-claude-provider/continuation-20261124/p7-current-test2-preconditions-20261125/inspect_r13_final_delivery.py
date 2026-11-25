import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
packet = root / '.cache/p7-claude-provider/continuation-20261124/b6-journal-own-seal-adoption-r13-01a20b62'
sha = lambda b: hashlib.sha256(b).hexdigest()
git = lambda *a: subprocess.check_output(['git', *a], cwd=root)
out = Path(__file__).resolve().parent / 'R13_FINAL_DELIVERY_PARENT_INSPECTION.json'
assert not out.exists()
raw = (packet / 'MANIFEST.json').read_bytes()
assert sha(raw) == '0e4efda3e90540e00c351ec81ba56d2e36b739772a8577109c07ecd72d021e30'
manifest = json.loads(raw)
archive = packet / 'R13_LEASED_SOURCE2_CONTROLLED_DELIVERY.zip'
assert sha(archive.read_bytes()) == '8a11d17c7ba80361ff8347aca1ffc578c270bbe1652e8899df216adcba80a469'
assert len(manifest['artifacts']) == 65
with zipfile.ZipFile(archive) as z:
    assert len(z.namelist()) == len(set(z.namelist())) == 66 and z.testzip() is None
    assert z.read('MANIFEST.json') == raw
    for row in manifest['artifacts']:
        data = (packet / row['path']).read_bytes()
        assert len(data) == row['bytes'] and sha(data) == row['sha256']
        assert z.read(row['path']) == data
    for row in manifest['source_payload']:
        path = row['path'].removeprefix('source/')
        data = git('show', f"{manifest['clean_pushed_return_head']}:{path}")
        assert sha(data) == row['sha256'] and z.read(row['path']) == data
delivery = json.loads((packet / 'DELIVERY.json').read_bytes())
assert delivery['clean_pushed_head'] == 'c3c43eee859fdcf32f86c764468cdbc0bb43624c'
assert delivery['actual_source_reviewed_tested_head'] == 'bb06d5baadbdecaa69e264a61f4fdb14db1869fb'
assert set(git('diff', '--name-only', manifest['reviewed_tested_source_head'], manifest['clean_pushed_return_head']).decode().splitlines()) <= {'docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md'}
assert set(git('diff', '--name-only', manifest['full_base'], manifest['clean_pushed_return_head']).decode().splitlines()) == {'src/trader/agent/brain/journal.py', 'tests/unit/brain/test_journal_own_seal_cost_r13.py', 'docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md'}
for key in ('lease_proof', 'source_guard', 'same_integrated_source_review', 'Root_parent_completed_cases_proof', 'actual_controlled_pair_proof'):
    row = delivery[key]
    assert sha(Path(row['path']).read_bytes()) == row['sha256']
assert delivery['original_full_bounded_PG']['B_count'] == 31
assert delivery['original_full_bounded_PG']['A_count'] == 1
cleanup = json.loads(Path(delivery['mutant']['owned_attached_worktree_cleanup']).read_bytes())
mutant_path = root / '.claude/worktrees/p7-journal-append-r13-mutant-01a20b62'
assert not mutant_path.exists()
assert git('status', '--porcelain', '--untracked-files=all') == b''
branch = 'codex/p7-journal-append-r13-01a20b62'
remote = git('ls-remote', '--heads', 'origin', branch).decode().split()
assert len(remote) == 2 and remote[0] == delivery['clean_pushed_head']
result = {
    'format': 'p7.r13.final-delivery.parent-inspection.v1',
    'manifest_sha256': sha(raw), 'delivery_sha256': sha((packet / 'DELIVERY.json').read_bytes()),
    'archive_sha256': sha(archive.read_bytes()), 'archive_unique_CRC_byte_members': 66,
    'actual_source_payload2_matches_clean_return_git': True,
    'outside_source2_held_docs3_only': True, 'remote_branch_head': remote[0],
    'owned_mutant_worktree_absent': True,
    'original_raw_cleanup_and_Ruff_archive_verified_in_packet': True,
    'completed_cases_parent_sha256': manifest['Root_parent_actual_completed_cases_proof_sha256'],
    'explicit_test_adoption_release': 'Root P7 released exactc37 test to P6 after frozen packet publication; canonical HANDOFF and authorized message preserve this later decision',
    'runtime_or_whole_qualification_or_native_or_phase_granted': False,
}
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': sha(out.read_bytes()), 'archive_members': 66, 'remote_return_head': remote[0]}))
