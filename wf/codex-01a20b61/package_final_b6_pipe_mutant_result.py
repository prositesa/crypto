"""Package the completed causal proof and verified ordinary owned cleanup."""
from pathlib import Path
import hashlib
import json
import subprocess
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
O = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-actual-v1'
H = '9a5cb3cc6c121f662f8e18557aeef7fccbdcc612'
RUN = 'eb527d60096a482acb9ea8157c6b66c28e8cbef3'
BR = 'codex/p6-b6-pipe-mutant-01a20b61-never-merge'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
git = lambda *args: subprocess.check_output(['git', '-C', str(C), *args])
cleanup = json.loads((O / 'OWNED-WORKTREE-CLEANUP.json').read_bytes())
assert cleanup['status'] == 'OWNED_WORKTREE_REMOVED_ORDINARY_GIT_NO_FORCE'
assert cleanup['retention_reasons'] == [] and cleanup['target_exists_after'] is False and cleanup['registered_after'] is False
assert not Path(cleanup['target_absolute_resolved']).exists()
assert git('rev-parse', 'refs/heads/' + BR).decode().strip() == H
assert git('ls-remote', 'origin', 'refs/heads/' + BR).decode().split()[0] == H
assert all(name.startswith('docs/') for name in git('diff', '--name-only', RUN, H).decode().splitlines())
result = json.loads((O / 'ACTUAL-CAUSAL-RESULT.json').read_bytes())
archive = Path(result['archive'])
assert sha(archive.read_bytes()) == '6a37a43d291ed00c16ef7f84a6ef14f181efc98f858470bef3108151253c3bb0'
with zipfile.ZipFile(archive) as verified:
    assert verified.testzip() is None and len(verified.namelist()) == len(set(verified.namelist())) == 6
    archived = json.loads(verified.read('workflow/diagnostic.json'))
    assert archived['head'] == archived['head_after'] == RUN and archived['exit'] == 1
delivery = {'status': 'COMPLETE_BOUNDED_CAUSAL_PROOF_NEVER_MERGE', 'runtime_source_head': RUN, 'final_documentation_head': H, 'final_branch': BR, 'remote_exact_final_head': H, 'source_runtime_head_not_relabelled_as_docs_head': True, 'scope': 'ONE original x86 DIAG selector; ordinary owned FD only', 'selector': result['selector'], 'outcomes': result['outcomes'], 'pytest_seconds': 0.92, 'pytest_process_seconds': 2.6, 'causal_failure': 'scaffold line64: own FD12 still birth identity(14,9398) after second EMFILE, before fork', 'underlying_RED_and_all3_findings_preserved': result['underlying_tool_findings_preserved'], 'original_archive': str(archive), 'original_archive_sha256': result['archive_sha256'], 'actual_result_sha256': sha((O / 'ACTUAL-CAUSAL-RESULT.json').read_bytes()), 'final_source_ledger_proof_sha256': sha((O / 'FINAL-SOURCE-PROOF.json').read_bytes()), 'ledger_sha256': json.loads((O / 'FINAL-SOURCE-PROOF.json').read_bytes())['ledger_file_sha256'], 'owned_worktree_cleanup': cleanup['status'], 'cleanup_proof_sha256': sha((O / 'OWNED-WORKTREE-CLEANUP.json').read_bytes()), 'source_worktree_absent_and_unregistered': True, 'local_and_remote_NEVER_MERGE_branch_preserved': True, 'all_canonical_evidence_preserved': True, 'post_result_sync': json.loads((O / 'POST-RESULT-SYNC.json').read_bytes()), 'fixed21_replayed': False, 'native_eligible': False, 'fullqual_native_SSH_Rootcase_provider_Windows_producttests': False, 'phase_release_deploy': 'OPEN', 'custody': 'RETURNED TO ROOT; no active helper writer/process/container/worktree'}
(O / 'FINAL-DELIVERY.json').write_bytes((json.dumps(delivery, indent=2, sort_keys=True) + '\n').encode())
files = ['FINAL-DELIVERY.json', 'CLAIM.json', 'CLAIM-SYNC.json', 'MUTATION.json', 'ACTUAL-SOURCE-GUARD.json', 'STATIC.json', 'RUNTIME-COMMAND.json', 'ACTUAL-CAUSAL-RESULT.json', 'RESULT-DOCUMENTATION.json', 'FINAL-SOURCE-PROOF.json', 'POST-RESULT-SYNC.json', 'OWNED-WORKTREE-CLEANUP.json', 'ACTUAL-NEVER-MERGE.full-index.patch', 'source/tests/unit/deploy/test_brain_spawn_helper.py', 'source/tests/unit/scaffold/test_linux_gate_brain_composed.py']
manifest = {'format': 'p6-b6-partial-pipe-mutant-final-v1', 'runtime_head': RUN, 'docs_head': H, 'never_merge': True, 'files': {name: {'sha256': sha((O / name).read_bytes()), 'size': (O / name).stat().st_size} for name in files}, 'canonical_original_archive_sha256': result['archive_sha256'], 'source_copies_are_mutant_proof_only_never_adopt': True}
(O / 'FINAL-MANIFEST.json').write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode())
with zipfile.ZipFile(O / 'FINAL-DELIVERY.zip', 'w', compression=zipfile.ZIP_DEFLATED) as archive_file:
    for name in [*files, 'FINAL-MANIFEST.json']:
        archive_file.write(O / name, name)
with zipfile.ZipFile(O / 'FINAL-DELIVERY.zip') as archive_file:
    assert archive_file.testzip() is None and len(archive_file.namelist()) == 16
    for name in archive_file.namelist():
        assert archive_file.read(name) == (O / name).read_bytes()
proof = {'final_delivery_sha256': sha((O / 'FINAL-DELIVERY.json').read_bytes()), 'final_manifest_sha256': sha((O / 'FINAL-MANIFEST.json').read_bytes()), 'final_zip_sha256': sha((O / 'FINAL-DELIVERY.zip').read_bytes()), 'zip_members': 16, 'CRC_and_all_member_bytes_verified': True, 'runtime_head': RUN, 'docs_head': H, 'cleanup_proof_sha256': sha((O / 'OWNED-WORKTREE-CLEANUP.json').read_bytes()), 'source_custody': 'RETURNED_ROOT'}
(O / 'FINAL-PACKAGE-PROOF.json').write_bytes((json.dumps(proof, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps(proof))
