"""Independent completed actual77 and seven-file adoption audit, without reruns."""
import hashlib
import json
import runpy
import subprocess
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *args: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root).decode().strip()
freeze_path = here / 'actual77-before.json'
freeze = load(freeze_path)
host_path = here / 'actual77-host-result.json'
assert sha(host_path) == 'ba23e5deaf7e7cd8bec11007719cb83bc46cc59be1cf332c55aa4bd7150d434c'
host = load(host_path)
assert host['exit'] == 0 and host['freeze_sha256'] == sha(freeze_path) and host['all971_same2_inventory972_hashonly_head_status_exact']
pins = freeze['actual_expected971_pins']
extras = freeze['ignored_extra_file_pins_hash_only_no_config_content']
inventory = runpy.run_path(str(here.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
assert len(pins) == 971 and all(sha(root / name) == digest for name, digest in pins.items())
assert all(sha(Path(name)) == digest for name, digest in freeze['shared_memory_pins'].items())
assert all(sha(root / name) == digest for name, digest in extras.items()) and inventory() == set(pins) | set(extras)
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == freeze['published_claim_head'] and git('status', '--porcelain') == freeze['status_porcelain']
adoption = here / 'actual7-adoption.json'
assert sha(adoption) == '63968226ff1681f5cd7c8f340eb8cbd05f1ffba2c22c9e564adba9dfa10f23ec'
bundle = load(here / 'candidate-bundle-source20-test24-pinned.json')
old = load(here / 'quality-runtime76-fresh-root-v21.json')['pins']
for name, row in bundle['paths'].items():
    assert sha(root / name) == row['candidate_sha256'] == sha(Path(row['candidate']))
    if row['actual_preimage_sha256'] is not None:
        assert sha(here / 'actual7-preimages' / name) == row['actual_preimage_sha256'] == old[name]
    else:
        assert name not in old
assert all(digest == old[name] for name, digest in pins.items() if name not in bundle['paths'])
assert set(git('diff', '--name-only').splitlines()) == set(bundle['paths']) - set(freeze['new_paths'])
assert set(git('ls-files', '--others', '--exclude-standard').splitlines()) == set(freeze['new_paths']) and not git('diff', '--cached', '--name-only')
run = root / '.cache/linux-gate' / freeze['label'] / 'run-0001'
raw = (run / 'pytest-B.log').read_text(encoding='utf-8')
markers = [json.loads(s.split(' ', 1)[1]) for s in raw.splitlines() if s.startswith('LINUX-GATE-RESULT ')]
assert len(markers) == 1
inner = markers[0]
summary = load(run / 'summary.json')
assert all(summary[k] == v for k, v in inner.items())
assert summary['label'] == freeze['label'] == 'R11-NATIVE-QUALITY-ACTUAL77' and summary['head'] == freeze['published_claim_head']
assert summary['verdict'] == 'GREEN' and not summary['findings']
assert inner['python'] == '3.14.8' and inner['machine'] == 'x86_64'
assert set(inner['steps']) == {'snapshot', 'install', 'pytest-B'}
assert all(v['exit'] == 0 for v in inner['steps'].values())
assert inner['steps']['snapshot']['files'] == 972 and inner['steps']['snapshot']['skipped'] == 0
report = inner['steps']['pytest-B']['report']
assert report == {'exit_status': 0, 'outcomes': {'passed': 77}, 'deselected': 0, 'failures': [], 'skips': {}} and '77 passed in ' in raw
assert host['command'] == freeze['command']
assert host['command'][10:] == ['tests/unit/ctl/test_native_quality_producer.py', 'tests/unit/marketdata/test_native_quality_inputs.py', 'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src']
statics = here / 'actual-statics-run0001/receipt.json'
assert sha(statics) == freeze['statics_sha256'] == 'dd37a458e5e710f4da28ef889438888604b66dbe44b7a949203ffd8643f643f7'
s = load(statics)
assert len(s['rows']) == 3 and s['adoption_sha256'] == sha(adoption) and s['all971_same2_inventory972_head_status_exact']
for row in s['rows']:
    assert row['exit'] == 0
    for stream in ['stdout', 'stderr']:
        assert sha(statics.parent / (row['label'] + '.' + stream)) == row[stream + '_sha256']
assert sha(root / 'scripts/linux_ledger.json') == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
out = here / 'actual77-root-completed-audit.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLOSED_ACTUAL77_ONLY', 'actual77_pass': True, 'whole_or_full_R11_acceptance': False,
    'freeze_sha256': sha(freeze_path), 'host_sha256': sha(host_path), 'adoption_sha256': sha(adoption),
    'actual7_and_other964_exact': True, 'actual971_same2_inventory972_head_status_hashonly_stable': True,
    'actual_statics3_all0': True, 'report': report, 'seconds': inner['steps']['pytest-B']['seconds'],
    'raw_sha256': {p.name: sha(p) for p in run.iterdir() if p.is_file()},
    'next': 'After peer close update existing HF/SAME2, commit+ordinarysync, freeze clean published971/SAME2/972 then run one normal wholegate; expected24245 perleg only forecast.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'actual77_pass': True}))
