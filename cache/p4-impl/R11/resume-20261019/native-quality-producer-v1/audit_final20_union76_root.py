"""Independent root audit of completed raw results and exact bounded reuse."""
import ast
import hashlib
import json
import re
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
dump = lambda n: ast.dump(n, include_attributes=False)
pins = {
    'candidate-bundle-source20-test24-pinned.json': 'f19ca78a34276e74da4c98de9bbbc258f404a8be88c2c450b9f98590d6d1225e',
    'quality-runtime76-fresh-root-v21.json': 'eb5ef382bbba60dbc639538bab30dbd0101e72e416a7c0c75fc66764e57b1dd6',
    'source20-test24-final20-union76-completed-audit.json': '747364ced12ca9027645690dee557d3fb0c55bd8cf62d7ce99b83d8f7dd527f3',
    'final20-union76-independent-terminal-peer-r11-v2.json': '8fe9821c9958e80b59495e7505863c5e1a159db9352aec4754a5bfa0ecad7d6f',
    'native-quality-test24-phase-delta-independent-peer-r11-v1.json': '160431e01acf164625be8f4eab717b4289822c65621127fc701bf943f78bc86a',
    'root-source20-bounded-CAS-delta-review.json': '8cd089b907ecf8250e6d314b292a1b44ac375774b7d86c9ac3cd2cc58f6cef4f',
}
for name, digest in pins.items():
    assert sha(here / name) == digest, name
freeze = load(here / 'quality-runtime76-fresh-root-v21.json')
bundle = load(here / 'candidate-bundle-source20-test24-pinned.json')
before = load(here / 'candidate-bundle-source20-test21-pinned.json')
for name, row in bundle['paths'].items():
    assert sha(here / 'candidates-v24' / name) == row['candidate_sha256']
    if name != 'tests/unit/ctl/test_native_quality_producer.py':
        assert row['candidate_sha256'] == before['paths'][name]['candidate_sha256']
fnname = 'test_late_original_metadata_change_is_refused_by_the_initial_cas_predicate'
test = 'tests/unit/ctl/test_native_quality_producer.py'
old = ast.parse((here / 'candidates-v21' / test).read_bytes())
new = ast.parse((here / 'candidates-v24' / test).read_bytes())
assert dump(ast.Module(body=[n for n in old.body if getattr(n, 'name', '') != fnname])) == dump(ast.Module(body=[n for n in new.body if getattr(n, 'name', '') != fnname]))
old_asserts = [dump(n) for n in ast.walk(next(n for n in old.body if getattr(n, 'name', '') == fnname)) if isinstance(n, ast.Assert)]
new_asserts = [dump(n) for n in ast.walk(next(n for n in new.body if getattr(n, 'name', '') == fnname)) if isinstance(n, ast.Assert)]
assert all(a in new_asserts for a in old_asserts) and len(new_asserts) == len(old_asserts) + 2
oldrun = root / '.cache/linux-gate/R11-NATIVE-QUALITY-MATRIX76/run-0001'
newrun = root / '.cache/linux-gate/R11-NATIVE-QUALITY-FINAL20/run-0001'
def raw_result(directory, prefix):
    raw = (directory / 'run.log').read_text(encoding='utf-8')
    matches = [json.loads(line.split(' ', 1)[1]) for line in raw.splitlines() if line.startswith(prefix + ' ')]
    assert len(matches) == 1
    marker = matches[0]
    assert hashlib.sha256((json.dumps(marker['receipt'], indent=2) + '\n').encode()).hexdigest() == marker['sha256']
    return raw, marker['receipt'], marker['sha256']
old_audit = load(here / 'matrix76-source20-test21-completed-RED-audit.json')
assert sha(oldrun / 'run.log') == old_audit['raw_sha256']
oldraw = (oldrun / 'run.log').read_text(encoding='utf-8')
passed = set(re.findall(r'^(tests/[^\n]+?) PASSED\s*$', oldraw, re.M))
failed = set(re.findall(r'^(tests/[^\n]+?) FAILED\s*$', oldraw, re.M))
assert len(passed) == 56 and len(failed) == 20 and passed == set(old_audit['unique_pass_ids']) and failed == set(old_audit['unique_fail_ids'])
raw, result, inner_sha = raw_result(newrun, 'QUALITY-FINAL20-RESULT')
fresh = re.findall(r'^(tests/[^\n]+?) PASSED\s*$', raw, re.M)
assert len(fresh) == len(set(fresh)) == 20 and set(fresh) == failed and not passed & set(fresh)
report = result['pytest_report']
assert result['expected_cases'] == 20 and result['pytest_exit'] == report['exit_status'] == 0
assert report['outcomes'] == {'passed': 20} and report['deselected'] == 0 and report['failures'] == [] and report['skips'] == {}
assert all(result['source_stable'].values()) and result['bundle_sha256'] == pins['candidate-bundle-source20-test24-pinned.json'] and result['freeze_sha256'] == pins['quality-runtime76-fresh-root-v21.json']
host = load(here / 'final20-host-result-source20-test24.json')
summary = load(newrun / 'summary.json')
assert host['exit'] == 0 and host['actual969_same2_inventory970_exact_after']
assert summary['verdict'] == 'GREEN' and summary['head'] == freeze['head'] and summary['steps']['snapshot']['files'] == 970
for name, digest in freeze['pins'].items():
    assert sha(root / name) == digest, name
for name, digest in freeze['shared_memory_pins'].items():
    assert sha(Path(name)) == digest
for name, digest in freeze['ignored_extra_file_pins_hash_only_no_config_content'].items():
    assert sha(root / name) == digest
git = lambda *args: subprocess.check_output(['git', *args], cwd=root, text=True).strip()
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head'] and not git('status', '--porcelain')
assert len(git('ls-files').splitlines()) == len(freeze['pins']) == 969
out = here / 'final20-union76-root-review.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLOSED_BOUNDED_CACHE_UNION76', 'reviewer': '/root', 'pins': pins,
    'raw': {'old76': sha(oldrun / 'run.log'), 'fresh20': sha(newrun / 'run.log'), 'fresh20_inner': inner_sha},
    'passed56_reused_exact_test_AST_and_source': sorted(passed), 'fresh20_aftercopy_once': sorted(fresh),
    'union_unique': 76, 'single_final76_run_claimed': False, 'wrong_phase_old10_reused': False,
    'old_RED76_and_RED20_preserved': True, 'actual969_same2_head_clean_exact': True,
    'source_review': 'Source20 root CAS/legacy delta review8cd remains exact. Fixture24 old assertions preserved, only this20 function changed; independent phase peer1604 fully closes AST normalization and arming after original controller historycopy once.',
    'next': 'Run only declared4 affected original modules against same frozen7 candidate bytes; no actual adoption or fullR11 acceptance yet.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'status': 'CLOSED_UNION76'}))
