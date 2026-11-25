import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
packet = root / '.cache/p7-claude-provider/continuation-20261124/p7-b6-worker-cwd-source-20261125'
digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
assert digest(packet / 'MANIFEST.json') == '218b3b83b49fb6cbc7ba0cb31980dd39e6803a89109f788f8720569af4cd51df'
manifest = json.loads((packet / 'MANIFEST.json').read_bytes())
for name, row in manifest['files'].items():
    path = packet / name
    assert path.is_file() and digest(path) == row['sha256'] and path.stat().st_size == row['bytes'], name
archive = packet / 'P7-B6-WORKER-CWD-SOURCE.zip'
assert digest(archive) == 'fa04561fd6be24f03de1e76dbb074ad64046c59472098a0ac2d439c60c6ac357'
with zipfile.ZipFile(archive) as saved:
    names = saved.namelist()
    assert saved.testzip() is None and len(names) == len(set(names)) == 46
    for name in names:
        path = packet / name
        if name.startswith('original-official-runs/'):
            assert len(Path(name).parts) == 2
            path = root / '.cache/integration/run-logs' / Path(name).name
        assert path.is_file() and saved.read(name) == path.read_bytes(), name
code = 'a24cc8f3db8def1c113cc9bd988cc8fd99e5b1e0'
returned = '6c4ce7ee98ea9896c5533b26a4f18d195d7da030'
changed = subprocess.run(['git', '-C', str(root), 'diff', '--name-only', code, returned], check=True, capture_output=True, text=True).stdout.splitlines()
assert set(changed) <= {'docs/HANDOFF.md', 'docs/spec/mistakes-ledger.md'}
review = json.loads((packet / 'independent-source-review.json').read_bytes())
assert review['actual_source_closed0_in_stated_scope'] and not review['findings']
assert review['actual_source_sha256'] == manifest['source3']
result = {
    'CODE': code, 'RETURN_HEAD': returned, 'CODE_to_RETURN_docs_only': changed,
    'manifest_sha256': digest(packet / 'MANIFEST.json'), 'all_manifest_files_verified': len(manifest['files']),
    'archive_sha256': digest(archive), 'archive_unique_CRC_all_source_bytes_verified': 46,
    'original_official_run_members_compared_to_canonical_run_logs_not_packet_local_paths': True,
    'initial_parent_local_path_assumption_failure_preserved_in_tool_output': True,
    'same_source_review_sha256': digest(packet / 'independent-source-review.json'),
    'source3_exact_reviewed_bytes': manifest['source3'],
    'native_TTL_or_phase_acceptance_granted': False,
    'RETURN3_record_and_shared_owner_consumption_required_before_adoption': True,
}
out = Path(__file__).resolve().parent / 'CWD_SOURCE_RETURN_PARENT.json'
assert not out.exists()
out.write_bytes((json.dumps(result, indent=2) + '\n').encode())
print(json.dumps({'path': str(out), 'sha256': digest(out), 'members': 46, 'CODE': code, 'RETURN_HEAD': returned}))
