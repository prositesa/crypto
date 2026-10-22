"""Close original affected raw audit, then adopt the already published exact7 claim."""
import hashlib
import json
import re
import runpy
import subprocess
from collections import Counter
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *args: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root).decode().strip()
review_pins = {
    'root-source20-bounded-CAS-delta-review.json': '8cd089b907ecf8250e6d314b292a1b44ac375774b7d86c9ac3cd2cc58f6cef4f',
    'final20-union76-root-review.json': 'e22e8a53a0c844c01a223e5a98b1519af889ac8ceebb91565672a8b9ffb8f14b',
    'final20-union76-independent-terminal-peer-r11-v2.json': '8fe9821c9958e80b59495e7505863c5e1a159db9352aec4754a5bfa0ecad7d6f',
    'actual7-impact-affected202-independent-read-review-r11-v1.json': 'c4038450a440c96783cdc646c9fa74b38e2b37836136e28aad1f91c43af996e1',
    'affected202-independent-terminal-peer-r11-v1.json': '6a81dad1a60cd29d38815c3a9d2cc425b8d6dd946fa9c42177e5e38060eb2408',
}
for name, digest in review_pins.items():
    assert sha(here / name) == digest, name
freeze_path = here / 'quality-runtime76-fresh-root-v21.json'
bundle_path = here / 'candidate-bundle-source20-test24-pinned.json'
assert sha(freeze_path) == 'eb5ef382bbba60dbc639538bab30dbd0101e72e416a7c0c75fc66764e57b1dd6'
assert sha(bundle_path) == 'f19ca78a34276e74da4c98de9bbbc258f404a8be88c2c450b9f98590d6d1225e'
freeze, bundle = load(freeze_path), load(bundle_path)
expected_names = {'src/trader/admin/ctl/market_source.py', 'src/trader/marketdata/publisher.py', 'src/trader/risk/market_source.py', 'src/trader_domain/market_source.py', 'src/trader_domain/quality_publication.py', 'tests/unit/ctl/test_native_quality_producer.py', 'tests/unit/marketdata/test_native_quality_inputs.py'}
assert set(bundle['paths']) == expected_names
run = root / '.cache/linux-gate/R11-NATIVE-QUALITY-AFFECTED202/run-0001'
host = load(here / 'affected202-host-result-source20-test24.json')
assert host['exit'] == 0 and host['actual969_same2_inventory970_exact_after']
raw = (run / 'run.log').read_text(encoding='utf-8')
markers = [json.loads(s.split(' ', 1)[1]) for s in raw.splitlines() if s.startswith('QUALITY-AFFECTED202-RESULT ')]
assert len(markers) == 1
inner = markers[0]['receipt']
assert hashlib.sha256((json.dumps(inner, indent=2) + '\n').encode()).hexdigest() == markers[0]['sha256']
assert inner['pytest_report'] == {'exit_status': 0, 'outcomes': {'passed': 202}, 'deselected': 0, 'failures': [], 'skips': {}}
assert inner['bundle_sha256'] == sha(bundle_path) and inner['freeze_sha256'] == sha(freeze_path) and all(inner['source_stable'].values())
passed = re.findall(r'^(tests/\S+) PASSED\s*$', raw, re.M)
counts = {'tests/unit/marketdata/test_quality_publication.py': 76, 'tests/unit/marketdata/test_publisher.py': 70, 'tests/unit/risk/test_market_source.py': 42, 'tests/unit/ctl/test_market_source_wiring.py': 14}
assert len(passed) == len(set(passed)) == 202 and dict(Counter(n.split('::', 1)[0] for n in passed)) == counts
assert not set(passed) & set(load(here / 'final20-union76-root-review.json')['passed56_reused_exact_test_AST_and_source'])
peer = load(here / 'affected202-independent-terminal-peer-r11-v1.json')
assert sorted(passed) == peer['passed202_ids'] and all(sha(run / name) == digest for name, digest in peer['raw_pins'].items())
assert load(run / 'summary.json')['verdict'] == 'GREEN'
observer = here.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'
inventory = runpy.run_path(str(observer), run_name='source_metadata_only')['inventory']
pins = freeze['pins']
extras = freeze['ignored_extra_file_pins_hash_only_no_config_content']
assert len(pins) == 969 and all(sha(root / name) == digest for name, digest in pins.items())
assert all(sha(Path(name)) == digest for name, digest in freeze['shared_memory_pins'].items())
assert all(sha(root / name) == digest for name, digest in extras.items())
assert inventory() == set(pins) | set(extras)
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['head'] == 'ee7a1a83f62f29cf72659cfd93d8b8185d07eef4' and not git('status', '--porcelain')
payloads = {name: Path(row['candidate']).read_bytes() for name, row in bundle['paths'].items()}
for name, row in bundle['paths'].items():
    assert hashlib.sha256(payloads[name]).hexdigest() == row['candidate_sha256']
    if row['actual_preimage_sha256'] is None:
        assert name not in pins and not (root / name).exists()
    else:
        assert sha(root / name) == row['actual_preimage_sha256'] == pins[name]
closed = here / 'affected202-root-completed-review.json'
assert not closed.exists()
closed.write_text(json.dumps({'status': 'CLOSED_CACHE_AFFECTED202_BEFORE_ACTUAL_ADOPTION', 'reviewer': '/root', 'review_pins': review_pins,
    'raw_sha256': sha(run / 'run.log'), 'summary_sha256': sha(run / 'summary.json'), 'host_sha256': sha(here / 'affected202-host-result-source20-test24.json'),
    'counts': counts, 'actual_unique202_pass': True, 'full_source20_and_final_tests24_read': True,
    'all_actual969_same2_inventory970_head_clean_exact': True, 'no_actual_or_R11_acceptance_yet': True}, indent=2) + '\n', encoding='utf-8')
backup = here / 'actual7-preimages'
backup.mkdir(exist_ok=False)
new_paths = []
for name, row in bundle['paths'].items():
    if row['actual_preimage_sha256'] is None:
        new_paths.append(name)
    else:
        dest = backup / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes((root / name).read_bytes())
for name, data in payloads.items():
    row = bundle['paths'][name]
    assert not (root / name).exists() if row['actual_preimage_sha256'] is None else (root / name).read_bytes() == (backup / name).read_bytes()
    (root / name).write_bytes(data)
actual = {**pins, **{name: row['candidate_sha256'] for name, row in bundle['paths'].items()}}
assert len(actual) == 971 and all(sha(root / name) == digest for name, digest in actual.items())
assert inventory() == set(actual) | set(extras)
assert all(sha(Path(name)) == digest for name, digest in freeze['shared_memory_pins'].items())
assert set(git('diff', '--name-only').splitlines()) == expected_names - set(new_paths)
assert set(git('ls-files', '--others', '--exclude-standard').splitlines()) == set(new_paths)
out = here / 'actual7-adoption.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'ACTUAL7_ADOPTED_PENDING_ACTUAL_CHECKS_AND_WHOLE_GATE', 'published_claim_head': freeze['head'],
    'bundle_sha256': sha(bundle_path), 'source_review_pins': review_pins, 'root_affected202_sha256': sha(closed),
    'adopted_paths': sorted(expected_names), 'new_paths': new_paths, 'actual_expected971_pins': actual,
    'shared_memory_pins': freeze['shared_memory_pins'], 'ignored_extra_file_pins_hash_only_no_config_content': extras,
    'status_porcelain': git('status', '--porcelain'), 'all_other964_original_bytes_unchanged': True,
    'no_actual_runtime_or_full_R11_acceptance': True}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'root_affected202_sha256': sha(closed), 'adopted7': True}))
