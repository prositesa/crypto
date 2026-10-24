"""Read-only Git/blob/history evidence for PR10; no imports, tests, fetch or tracked mutation."""
import hashlib
import json
import re
import subprocess
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).resolve().parent
HEAD = 'c7a1c250d3baa43b91fc599004d5795cb685d177'
MAIN = '270653e74cfe4a5d63a47f6a66523940f96ed571'
PR9 = 'dddaf3b50576d68acd9c160b73c90c92e42835b2'
NATIVE = ROOT / '.cache/continuation-20261024/linux-archives/KR6-FOUNDATION'

def git(*args, okay=(0,)):
    done = subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    assert done.returncode in okay, (args, done.stderr.decode(errors='replace'))
    return done.stdout

def text(*args, **kwargs):
    return git(*args, **kwargs).decode('utf-8').strip()

def ancestor(first, second):
    done = subprocess.run(['git', '-c', 'core.fsmonitor=false', 'merge-base', '--is-ancestor', first, second], cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=False)
    assert done.returncode in (0, 1)
    return done.returncode == 0

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def save(name, data):
    file = HERE / name
    file.write_text(json.dumps(data, indent=2, sort_keys=True) + '\n', encoding='ascii')
    return {'path': str(file), 'sha256': sha(file.read_bytes())}

initial = text('diff-tree', '--no-commit-id', '--name-status', '-r', '82d08ec3eaf294eab90245d78e1fb2c2bb6931f7')
fixture_commit = text('diff-tree', '--no-commit-id', '--name-status', '-r', 'e9f7818680fb56806b11f4a89cfa9d5ca20d1659')
scope = sorted({line.split('\t')[-1] for line in (initial + '\n' + fixture_commit).splitlines() if '/adapters/kraken/' in line})
native_manifest = json.loads((NATIVE / 'manifest.json').read_bytes())
rows = []
for path in scope:
    sha1 = text('rev-parse', HEAD + ':' + path)
    raw = git('cat-file', 'blob', sha1)
    versions = {}
    for ref in (MAIN, PR9, native_manifest['head']):
        value = text('ls-tree', ref, '--', path)
        if not value:
            versions[ref] = {'exists': False, 'same_blob_as_PR10': False}
        else:
            blob = value.split()[2]
            versions[ref] = {'exists': True, 'git_blob': blob, 'same_blob_as_PR10': blob == sha1}
    rows.append({'path': path, 'PR10_blob': sha1, 'PR10_sha256': sha(raw), 'bytes': len(raw), 'versions': versions})
assert all(row['versions'][native_manifest['head']]['same_blob_as_PR10'] for row in rows)
native_result = json.loads((NATIVE / 'result.json').read_bytes())
native_log = (NATIVE / 'run.log').read_text(encoding='utf-8')
matches = re.findall(r'^LINUX-GATE-RESULT (.*)$', native_log, re.M)
assert len(matches) == 1
native_gate = json.loads(matches[0])
native_report = native_gate['steps']['pytest-B']['report']
assert native_report['outcomes'] == {'passed': 117}
assert not native_report['failures'] and not native_report['skips']

relations = {
    'PR10_is_ancestor_PR9': ancestor(HEAD, PR9),
    'PR9_is_ancestor_PR10': ancestor(PR9, HEAD),
    'native117_is_ancestor_PR10': ancestor(native_manifest['head'], HEAD),
    '61e_is_ancestor_PR10': ancestor('61e0779420724c05fb7285732558bba768c7e846', HEAD),
    '61e_is_ancestor_PR9': ancestor('61e0779420724c05fb7285732558bba768c7e846', PR9),
    'PR10_PR9_merge_base': text('merge-base', HEAD, PR9),
    'PR10_main_merge_base': text('merge-base', HEAD, MAIN),
    'PR10_main_ahead_behind': text('rev-list', '--left-right', '--count', HEAD + '...' + MAIN),
    'PR10_changes_after_61e': text('diff', '--name-status', '61e0779420724c05fb7285732558bba768c7e846', HEAD).splitlines(),
    'PR10_docs_only_since_native117': text('diff', '--name-status', native_manifest['head'], HEAD).splitlines(),
}

previews = {}
for name, other in [('main270', MAIN), ('PR9ddd', PR9)]:
    base = text('merge-base', other, HEAD)
    # Legacy three-tree preview is non-writing: no --write-tree, checkout, merge or index change.
    preview = git('merge-tree', '--trivial-merge', base, other, HEAD, okay=(0, 1)).decode('utf-8')
    path = HERE / f'readonly-three-tree-{name}.txt'
    path.write_text(preview, encoding='utf-8', newline='')
    blocks = re.split(r'(?m)^(?=(?:changed in both|added in both|removed in both|added in remote|added in local|removed in remote|removed in local|merged)\n)', preview)
    conflicts = []
    for block in blocks:
        if '<<<<<<<' not in block:
            continue
        names = re.findall(r'(?m)^  (?:base|our|their)\s+\d+\s+[0-9a-f]+\s+(.+)$', block)
        conflicts.extend(names)
    previews[name] = {'other': other, 'merge_base': base, 'read_only_legacy_preview': {'path': str(path), 'sha256': sha(path.read_bytes())}, 'conflict_paths_with_actual_markers': sorted(set(conflicts)), 'warning': 'non-writing legacy textual merge preview; GitHub mergeablefalse remains authoritative, no actual branch merge performed'}

document = {
    'status': 'READ_ONLY_PR10_FOUNDATION_SCOPE_EVIDENCE',
    'head': HEAD, 'exact_current_main': MAIN, 'PR9_current_source': PR9,
    'foundation_paths': rows, 'foundation_path_count': len(rows),
    'five_main_source_test_readme_count': 5,
    'five_source_test_readme_paths': ['src/trader/adapters/kraken/outcomes.py', 'src/trader/adapters/kraken/budget.py', 'tests/unit/adapters/kraken/test_outcomes.py', 'tests/unit/adapters/kraken/test_budget.py', 'tests/unit/adapters/kraken/data/README.md'],
    'initial_commit_name_status': initial.splitlines(), 'fixture_byte_commit_name_status': fixture_commit.splitlines(),
    'relations': relations, 'readonly_conflict_previews': previews,
    'native117': {'archive': str(NATIVE), 'head': native_manifest['head'], 'files': len(native_manifest['files']), 'manifest_sha256': sha((NATIVE / 'manifest.json').read_bytes()), 'zip_sha256': native_manifest['archive_sha256'], 'result': native_result, 'log_sha256': sha((NATIVE / 'run.log').read_bytes()), 'report': native_report, 'all_own_paths_same_blob_as_PR10': True},
    'independent_review': {'path': '.cache/continuation-20261024/kr6-foundation/independent-review.json', 'sha256': sha((ROOT / '.cache/continuation-20261024/kr6-foundation/independent-review.json').read_bytes())},
    'committed_fixture_preservation': {'path': '.cache/continuation-20261024/kr6-foundation/independent-preservation-review.json', 'sha256': sha((ROOT / '.cache/continuation-20261024/kr6-foundation/independent-preservation-review.json').read_bytes())},
    'tests_imports_fetch_commits_merges_or_tracked_writes_executed': 0,
    'standalone_foundation_does_not_require_unimplemented_full_KR6_features': True,
    'authoritative_full_gate_on_actual_merge_source_still_required': True,
}
receipt = save('evidence.json', document)
print(json.dumps({'receipt': receipt, 'foundation_paths': len(rows), 'main_present': [row['path'] for row in rows if row['versions'][MAIN]['exists']], 'PR9_present': [row['path'] for row in rows if row['versions'][PR9]['exists']], 'relations': relations, 'conflicts': previews, 'native': {'outcomes': native_report['outcomes'], 'head': native_manifest['head'], 'own_blobs_exact': True}}))
