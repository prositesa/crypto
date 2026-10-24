"""Seal terminal existing native evidence. No imports, tests, network, or source writes."""
import hashlib
import json
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO')
HERE = Path(__file__).parent
ARCHIVE = ROOT / '.cache/continuation-20261024/linux-archives/P4-R12-LIFETIME'
RUN = ARCHIVE / 'P4-R12-LIFETIME-16'
RAW = ARCHIVE / 'source/.cache/linux-gate/P4-R12-LIFETIME-16/run-0001'
WT = ROOT / '.claude/worktrees/codex-phase4-integration'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


manifest = json.loads((ARCHIVE / 'manifest.json').read_text())
summary = json.loads((RAW / 'summary.json').read_text())
host = json.loads((RUN / 'result.json').read_text())
launch = json.loads((HERE / 'native-launch.json').read_text())
receipt = json.loads((HERE / 'receipt.json').read_text())
report = summary['steps']['pytest-B']['report']
assert manifest['head'] == host['head'] == launch['head'] == '7afc7a91c50e1ea627daf45d49299a7524544617'
assert host['exit'] == 0 and host['source_unchanged'] is True
assert report['exit_status'] == 0 and report['outcomes'] == {'passed': 16}
assert report['deselected'] == 0 and not report['failures'] and not report['skips']
assert summary['verdict'] == 'GREEN' and not summary['findings']
assert summary['steps']['snapshot']['files'] == len(manifest['files']) == 1278
assert summary['steps']['snapshot']['skipped'] == 0
assert sha(RUN / 'run.log') == host['log_sha256'] == '49464d77df5b5a1fa70cbebbb2173cce69050dd476f8c39f2b3f9fd40a5a29c1'
assert all(sha(ARCHIVE / 'source' / p) == expected for p, expected in manifest['files'].items())
assert all(sha(WT / p) == expected for p, expected in receipt['owned_paths_sha256'].items())
result = {
    'schema': 'r12-lifetime-weight-native-verification-v1',
    'status': 'CLOSED_FOCUSED_NATIVE16_GREEN',
    'head': manifest['head'],
    'archive_sha256': manifest['archive_sha256'],
    'manifest_sha256': sha(ARCHIVE / 'manifest.json'),
    'source_pins_rehashed_unchanged': 1278,
    'owned_source_test_pins': receipt['owned_paths_sha256'],
    'current_worktree_owned_two_pins_unchanged': True,
    'native': {'label': 'P4-R12-LIFETIME-16', 'machine': summary['machine'],
               'python': summary['python'], 'passed': 16, 'failed': 0, 'skipped': 0,
               'deselected': 0, 'pytest_reported_seconds': 1.60,
               'max_rss_kib': summary['max_rss_kib'],
               'new_cases': 8, 'directly_affected_existing_cases': 8},
    'source_origin_authority': 'Committed git archive manifest, unchanged run_pinned_linux.py full-manifest validation, native no-index/no-deps editable install of /work. Native archive summary head is unknown because it has no .git; authoritative source head is external pinned manifest/host result. No explicit module.__file__ transcript claimed.',
    'artifacts': {str(p.relative_to(ROOT)): sha(p) for p in (
        ARCHIVE / 'manifest.json', RUN / 'result.json', RUN / 'run.log', RUN / 'selection.json',
        RAW / 'summary.json', RAW / 'pytest-B.log', HERE / 'native-launch.json',
        HERE / 'native-selection.json', HERE / 'ast-scope-proof.json',
        HERE / 'static-results.json', HERE.parent / 'static-initial.json')},
    'remaining': 'R12 caller adoption/public actual-run measurement and whole Phase4 final acceptance remain root-owned. No claim of public network result or whole-gate acceptance.',
    'new_public_network_calls': 0,
    'git_index_docs_source_actions_during_execution': False,
    'helper_sha256': sha(Path(__file__)),
}
out = HERE / 'native-verification.json'
out.write_text(json.dumps(result, indent=2, sort_keys=True) + '\n')
print(json.dumps({'status': result['status'], 'path': str(out), 'sha256': sha(out),
                  'passed': 16, 'source_pins_unchanged': 1278}))
