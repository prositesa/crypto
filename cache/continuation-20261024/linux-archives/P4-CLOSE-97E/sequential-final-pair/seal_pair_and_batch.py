"""Read actual completed official gate artifacts; seal pair and bounded evidence batch."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path('C:/Users/NSDAA/CRYPTO/.cache/continuation-20261024')
ARCHIVE = ROOT / 'linux-archives/P4-CLOSE-97E'
SOURCE = ARCHIVE / 'source'
PAIR = ARCHIVE / 'sequential-final-pair'
HEAD = '97e636807182ccfc19058232b848c98509e4faf6'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def save(path, value):
    assert not path.exists(), str(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def pinned(path, expected):
    assert sha(path) == expected, str(path)
    return read(path)


def last_native(path):
    text = path.read_text(encoding='utf-8')
    lines = [line.removeprefix('LINUX-GATE-RESULT ') for line in text.splitlines()
             if line.startswith('LINUX-GATE-RESULT ')]
    assert len(lines) == 1, str(path)
    return json.loads(lines[0])


def failures_key(row):
    return row['id'], row['kind'], row['leg'], row['fingerprint']


def full_raw_fingerprints(path):
    # Match the native frozen driver's documented normalization on FULL traceback lines.
    # failures.json diagnostics deliberately cap each line at400 and cannot be rehashed.
    patterns = [(re.compile(r'0x[0-9a-fA-F]+'), '0x?'),
                (re.compile(r'(?:/scratch|/tmp|/var/tmp)/[^\s\'"`,;:()\[\]{}]*'), '<tmp>'),
                (re.compile(r'\.py:\d+'), '.py:N'), (re.compile(r'\bline \d+'), 'line N'),
                (re.compile(r'\bpid[=: ]+\d+'), 'pid=N')]
    groups = []
    current = []
    for line in path.read_text(encoding='utf-8').splitlines():
        if line == 'E' or line.startswith('E '):
            for pattern, replacement in patterns:
                line = pattern.sub(replacement, line)
            current.append(line.rstrip())
        elif current:
            groups.append(current)
            current = []
    if current:
        groups.append(current)
    return Counter(hashlib.sha256('\n'.join(group).encode('utf-8', errors='backslashreplace')).hexdigest()
                   for group in groups)


manifest_path = ARCHIVE / 'manifest.json'
manifest = pinned(manifest_path, '5992d00f3390c82410b767a27d87c12caa97ed539e61d645153915de0b85afe3')
assert manifest['head'] == HEAD and len(manifest['files']) == 1279
assert sha(ARCHIVE / 'source.zip') == '6957b2f92d0960a31b8b7c155364e985c6fcc7364d8c865366160a7085d4e6b7'
assert all(sha(SOURCE / name) == pin for name, pin in manifest['files'].items())
ledger_path = SOURCE / 'scripts/linux_ledger.json'
ledger = read(ledger_path)
ledger_keys = Counter(failures_key(row) for row in ledger['pytest'])
expected_counts = {'collect': 3, 'failed': 5, 'passed': 33493, 'skipped': 115}
expected_skips = {row['reason']: row['ceiling'] for row in ledger['skips']}
records = []
old_v1 = PAIR / 'v1-verified.json'
old_v1_pin = sha(old_v1)
for label, expected_outer in (
    ('P4-CLOSE-V1', 'f5a687e0710bd6422819ed6aa5cd0a1f05b0041e04e3a791d2707bf3ea9d0a1c'),
    ('P4-CLOSE-V2', '56b6f71b97352c9503b2b9f268ebf8eca802849ec15e6a4493684ca050591433'),
):
    result_path = ARCHIVE / f'gate-{label}-result.json'
    outer = read(result_path)
    outer_log = ARCHIVE / f'gate-{label}.log'
    assert outer['head'] == HEAD and outer['exit'] == 0 and outer['source_unchanged'] is True
    assert sha(outer_log) == outer['log_sha256'] == expected_outer
    directory = SOURCE / f'.cache/linux-gate/{label}/run-0001'
    summary_path = directory / 'summary.json'
    summary = read(summary_path)
    assert summary['label'] == label and summary['verdict'] == 'GREEN' and summary['findings'] == []
    assert summary['head'] == 'unknown'  # exact immutable source archive has no Git checkout
    assert summary['ledger_sha256'] == sha(ledger_path)
    assert summary['counts'] == {'pytest-A': expected_counts, 'pytest-B': expected_counts}
    observed_path = directory / 'observed-ledger.json'
    observed = read(observed_path)
    for category in ('pytest', 'mypy', 'skips'):
        canonical = lambda rows: sorted(json.dumps(row, sort_keys=True) for row in rows)
        assert canonical(observed[category]) == canonical(ledger[category]), (label, category)
    failure_path = directory / 'failures.json'
    actual_failures = read(failure_path)['failures']
    assert Counter(failures_key(row) for row in actual_failures) == ledger_keys
    tools_path = directory / 'tools.log'
    tools = last_native(tools_path)
    assert tools['machine'] == 'x86_64' and tools['python'] == '3.14.8'
    assert tools['steps']['snapshot']['files'] == 1279 and tools['steps']['snapshot']['skipped'] == 0
    for step in ('snapshot', 'install', 'ruff-check', 'ruff-format', 'lint-imports', 'lock-verify'):
        assert tools['steps'][step]['exit'] == 0
    mypy = tools['steps']['mypy']
    assert mypy['exit'] == 1 and len(mypy['errors']) == sum(row['count'] for row in ledger['mypy']) == 6
    for expected in ledger['mypy']:
        matching = [row for row in mypy['errors'] if row['file'] == expected['file']
                    and row['code'] == expected['code'] and row['message'].startswith(expected['message'])]
        assert len(matching) == expected['count']
    raw_failures = []
    per_leg = {}
    for leg in ('A', 'B'):
        raw_path = directory / f'pytest-{leg}.log'
        native = last_native(raw_path)
        assert native['machine'] == 'x86_64' and native['python'] == '3.14.8'
        assert native['steps']['snapshot']['files'] == 1279 and native['steps']['snapshot']['skipped'] == 0
        step = native['steps'][f'pytest-{leg}']
        report = step['report']
        assert step['exit'] == report['exit_status'] == 1  # exact retained Linux transition debt
        assert report['outcomes'] == expected_counts and report['deselected'] == 0
        assert report['skips'] == expected_skips
        assert full_raw_fingerprints(raw_path) == Counter(row['fingerprint'] for row in ledger['pytest'] if row['leg'] == leg), (label, leg, 'full traceback fingerprints')
        for row in report['failures']:
            raw_failures.append({**row, 'leg': leg})
        per_leg[leg] = {'counts': report['outcomes'], 'deselected': report['deselected'],
                        'raw_log': str(raw_path), 'raw_log_sha256': sha(raw_path),
                        'runtime': {'machine': native['machine'], 'python': native['python']}}
    assert Counter(failures_key(row) for row in raw_failures) == ledger_keys
    artifacts = [result_path, outer_log, ARCHIVE / f'gate-{label}-process.json', summary_path,
                 observed_path, failure_path, tools_path]
    records.append({'label': label, 'outer_exit': 0, 'source_unchanged': True,
                    'official_verdict': 'GREEN', 'findings': [], 'inner_head': summary['head'],
                    'image': summary['image'], 'locks': summary['locks'],
                    'ledger_sha256': summary['ledger_sha256'], 'baseline_sha256': summary['baseline_sha256'],
                    'all_raw_failure_fingerprints_recomputed': True,
                    'observed_ledger_exact_all_three_categories': True,
                    'known_mypy_diagnostics': 6, 'all_other_tools_exit0': True, 'legs': per_leg,
                    'official_notes_preserved': summary['notes'],
                    'artifacts_sha256': {str(path): sha(path) for path in artifacts}})
assert records[0]['image'] == records[1]['image']
assert records[0]['locks'] == records[1]['locks']
assert records[0]['baseline_sha256'] == records[1]['baseline_sha256']
assert sha(old_v1) == old_v1_pin
pair = {
    'status': 'AUTHORITATIVE_SAME_SOURCE_PAIR_GREEN_LEDGER_EXACT', 'head': HEAD,
    'manifest_sha256': sha(manifest_path), 'archive_sha256': sha(ARCHIVE / 'source.zip'),
    'source_files': 1279, 'all_source_pins_rehashed_at_seal': True,
    'runs': records, 'same_test_cohort_repetitions_not_added_as_distinct_passes': True,
    'known_debt_per_leg': {'pytest_failures': 5, 'collection_errors': 3, 'skips': 115, 'mypy_diagnostics': 6},
    'gate_GREEN_is_exact_transition_ledger_GREEN_not_zero_failures': True,
    'inner_head_unknown_qualified_by_manifest_and_outer_binding': True,
    'audit_note': 'Initial seal-only attempt rejected rehashing capped400-character diagnostic lines before writing any receipt. Final proof hashes full raw traceback groups and matches native-ledger fingerprints; no source/raw/test rerun.',
    'old_v1_verified_preserved_sha256': old_v1_pin,
    'phase_acceptance': False, 'remaining': ['ROOT report/docs adoption', 'final integrated peer eligibility', 'formal phase API and verified publication'],
    'actions': {'new_tests': 0, 'new_mutants': 0, 'source_or_docs_or_git_edits': 0, 'raw_overwrites': 0},
}
pair_path = PAIR / 'pair-verified.json'
save(pair_path, pair)
print(json.dumps({'status': pair['status'], 'pair_path': str(pair_path), 'pair_sha256': sha(pair_path)}), flush=True)

thorough_path = ROOT / 'thorough-A70-diagnosis/thorough40-final-evidence.json'
thorough = pinned(thorough_path, '2cafb852a5756aa98a5ba38eae93f69d740f89b8876670087435187a47ccf48f')
assert thorough['status'] == 'THOROUGH40_EVIDENCE_COMPLETE_SOURCE_BOUND'
assert thorough['current_head'] == HEAD and thorough['distinct_properties'] == 40
assert thorough['actual_new_native_properties'] == 37 and thorough['qualified_existing_native_properties'] == 3
assert thorough['actual_passing_examples_per_property'] == 10000
for row in thorough['properties']:
    assert row['passing_examples'] == 10000 and row['failing_examples'] == 0
    if row['kind'] == 'ACTUAL_NATIVE_CURRENT_SOURCE':
        assert sha(Path(row['native_raw_log'])) == row['native_raw_log_sha256']
    else:
        assert row['fresh_current_source_execution_claimed'] is False
h4_path = ROOT / 'h4-execution/acceptance/source-bound-obligations-final-97e.json'
h4 = pinned(h4_path, '7a64518b99e48d14aadf35b97f63f62a1729914cb3883802af428122a4d96814')
assert h4['source'] == HEAD and h4['original_obligations'] == 1031 and h4['distinct_payloads'] == 1005
assert h4['causal_obligations'] == 1015 and h4['equivalences_no_kill_credit'] == 14
assert h4['approved_supersessions_no_kill_credit'] == 2
assert h4['new_mutant_executions'] == h4['new_kill_credit'] == 0
for path, pin in h4['refs_sha256'].items():
    assert sha(ROOT / path) == pin
arm_path = ROOT / 'final-integrated-batch-review/dddaf3b505/arm64-applicability-97e/review.json'
arm = pinned(arm_path, '5a239c4c84240fe2f470d50e5fc09c7007a9f2ae5aa5f46d2673a78b024c91c0')
assert arm['after']['head'] == HEAD and arm['new_ARM_runs'] == 0
actual_arm = arm['actual_historical_ARM']
assert actual_arm['exit'] == 0 and actual_arm['source_unchanged'] is True
assert actual_arm['passed'] == 1102 and actual_arm['failed'] == actual_arm['skipped'] == actual_arm['deselected'] == 0
assert actual_arm['machine'] == 'aarch64' and actual_arm['fresh_97e_ARM_execution'] is False
for key in ('wrapper', 'log'):
    assert sha(Path(actual_arm[key]['path'])) == actual_arm[key]['sha256']
batch = {
    'status': 'INDEPENDENT_FINAL_EVIDENCE_BATCH_CLOSED_FINDINGS_EMPTY_DOCS_API_PENDING',
    'source': HEAD, 'findings': [], 'pair_receipt': str(pair_path), 'pair_sha256': sha(pair_path),
    'evidence': {'thorough40': {'path': str(thorough_path), 'sha256': sha(thorough_path), 'actual37_plus_qualified3': True},
                 'H4_source_binding': {'path': str(h4_path), 'sha256': sha(h4_path), '1031_resolved_1005_distinct_0_new_credit': True},
                 'ARM': {'path': str(arm_path), 'sha256': sha(arm_path), 'historical1102_source_qualified_not_a_new97e_run': True}},
    'evidence_prerequisites': {'same_source_authoritative_gate_twice': True, 'property10000_each40': True,
                               'qualified_H4_original_obligations': True, 'qualified_ARM_spot_scope': True},
    'scope': 'Saved artifacts and source binding only; no old campaign replay or whole-catalogue oracle review.',
    'phase_acceptance': False,
    'required_before_formal_closure': ['ROOT updated accurate report/docs', 'final peer report/eligibility review',
                                      'formal phase API actual boolean results', 'verified authorized publication/merge'],
    'limitations': ['Known Linux transition debt remains exact and explicit', 'ARM1102 and threeR14 are qualified historical evidence',
                    'Publiccheck production gaps and weight56 engineering-expectation miss must remain disclosed by finalreport'],
}
batch_path = ROOT / 'final-integrated-batch-review/97e6368071/handoff-evidence-review.json'
save(batch_path, batch)
print(json.dumps({'status': batch['status'], 'batch_path': str(batch_path), 'batch_sha256': sha(batch_path), 'findings': []}))
