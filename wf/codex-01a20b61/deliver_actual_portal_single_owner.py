"""Bind the pushed exact successor and existing proof bytes, no product execution."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
R = C / '.claude/worktrees/p6-scaffold-reconcile-01a20b61'
O = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/portal-actual-adoption-v1'
H = '5b656d6898aa14bc4d43fc112ae84311e1b93ed7'
B = '094bb59116130a7d53c606bc67415e689aac84be'
BRANCH = 'codex/p6-scaffold-reconcile-01a20b61'
FILES = ['scripts/linux_default_ca_control.py', 'tests/unit/scaffold/test_default_ca_library_copy.py']
git = lambda *args: subprocess.check_output(['git', '-C', str(R), *args])
sha = lambda raw: hashlib.sha256(raw).hexdigest()
assert git('rev-parse', 'HEAD').decode().strip() == H
assert git('rev-parse', H + '^').decode().strip() == B
assert not git('status', '--porcelain').strip()
remote = git('ls-remote', 'origin', 'refs/heads/' + BRANCH).decode().strip().split()
assert remote == [H, 'refs/heads/' + BRANCH]
guard = (O / 'ACTUAL-SOURCE-GUARD.json').read_bytes()
assert sha(guard) == '707a40a4ba7111af52ffa15e8f9fb68cf9d13087b72589910c8d5043157a3363'
changed = set(git('diff', '--name-only', B, H).decode().splitlines())
assert changed == {*FILES, 'docs/HANDOFF.md', 'docs/spec/lessons.md', 'docs/spec/mistakes-ledger.md'}
files = {}
for name in FILES:
    raw = git('show', H + ':' + name)
    assert raw == (R / name).read_bytes()
    target = O / 'source' / name
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    files[name] = {'sha256': sha(raw), 'size': len(raw)}
patch = git('diff', '--binary', '--full-index', B, H, '--', *FILES)
(O / 'ACTUAL-TWO.full-index.patch').write_bytes(patch)
record = {'status': 'CLEAN_PUSHED_ACTUAL_SUCCESSOR_STATIC_GREEN_RUNTIME_UNRUN', 'head': H, 'base': B, 'branch': BRANCH, 'worktree': str(R), 'remote_exact_head_verified': True, 'source_clean': True, 'files': files, 'patch_sha256': sha(patch), 'source_guard_sha256': sha(guard), 'root_claim': 'a52c1595ca6980968c2d2e07bc5b0c62ed645383', 'root_post_claim_sync': '75870 TERMINAL exit1 LOCK_HELD preserved', 'current_start_sync': '96716 TERMINAL exit1 LOCK_HELD preserved', 'documentation_same_commit': sorted(changed - set(FILES)), 'same_reviewer': 'Root assigns continuation; previous094 review OPEN1P2 preserved', 'runtime_DIAG_Docker_native_SSH_product_tests': 'UNRUN; only after Root explicit exact failed-subset grant', 'source_custody': 'RETURNED_EXPLICITLY_TO_ROOT; helper has no active source writer', 'full_phase_default_native_release_deploy': 'OPEN', 'original_full4c_B': 'Root official TERMINAL RED90/PASS5455/SKIP1/archivea7d preserved; no pass credit inferred'}
(O / 'SOURCE-DELIVERY.json').write_bytes((json.dumps(record, indent=2, sort_keys=True) + '\n').encode())
members = ['SOURCE-DELIVERY.json', 'ACTUAL-SOURCE-GUARD.json', 'ACTUAL-TWO.full-index.patch', 'ADOPTION.json', 'DOCUMENTATION.json', 'STATIC.json', 'START-SYNC.json', *('source/' + name for name in FILES)]
with zipfile.ZipFile(O / 'SOURCE-DELIVERY.zip', 'w', compression=zipfile.ZIP_DEFLATED) as archive:
    for name in members:
        archive.write(O / name, name)
with zipfile.ZipFile(O / 'SOURCE-DELIVERY.zip') as archive:
    assert archive.testzip() is None and len(archive.namelist()) == len(members)
    for name in members:
        assert archive.read(name) == (O / name).read_bytes()
proof = {'source_delivery_sha256': sha((O / 'SOURCE-DELIVERY.json').read_bytes()), 'zip_sha256': sha((O / 'SOURCE-DELIVERY.zip').read_bytes()), 'zip_CRC_and_all_member_bytes_verified': True, 'member_count': len(members), 'head': H, 'source_guard_sha256': sha(guard), 'runtime': 'UNRUN'}
(O / 'DELIVERY-PROOF.json').write_bytes((json.dumps(proof, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps(proof))
