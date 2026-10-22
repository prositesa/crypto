"""Close the terminal actual NEW5 test result from frozen bytes and original CLI logs."""
import hashlib
import json
from pathlib import Path
import runpy
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=root).decode().strip()
adoption = here / 'actual5-adoption.json'
a = load(adoption)
hostfile = here / 'actual139-host-result.json'
assert sha(hostfile) == '6721a061836d7b3329bf3382c7746b50c447fe18f3c1918e42a3bdbca3b2f177'
host = load(hostfile)
assert host['exit'] == 0 and host['adoption_sha256'] == sha(adoption)
assert host['all976_SAME2_inventory977_head_status_exact']
pins = a['actual_expected976_pins']
extras = a['ignored_extra_file_pins_hash_only_no_config_content']
inventory = runpy.run_path(str(root / '.cache/p4-impl/R11/resume-20261019/native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')['inventory']
def stable():
    assert len(pins) == 976 and all(sha(root / n) == d for n, d in pins.items())
    assert all(sha(Path(n)) == d for n, d in a['shared_memory_pins'].items())
    assert all(sha(root / n) == d for n, d in extras.items())
    assert inventory() == set(pins) | set(extras)
    assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == a['published_claim_head']
    assert git('status', '--porcelain') == a['status_porcelain']
stable()
claim = load(here / 'actual5-claim.json')
assert all(pins[n] == d == sha(here / 'source' / n) for n, d in claim['candidate5'].items())
assert all(pins[n] == d for n, d in claim['preclaim_tracked971_pins'].items() if n != 'docs/HANDOFF.md')
assert not git('diff', '--name-only') and not git('diff', '--cached', '--name-only')
assert set(git('ls-files', '--others', '--exclude-standard').splitlines()) == set(claim['candidate5'])
run = root / '.cache/linux-gate/R11-CANONICAL-GROUNDING-CONTEXT139/run-0001'
raw = (run / 'pytest-B.log').read_text(encoding='utf-8')
markers = [json.loads(s.split(' ', 1)[1]) for s in raw.splitlines() if s.startswith('LINUX-GATE-RESULT ')]
assert len(markers) == 1
inner = markers[0]
summary = load(run / 'summary.json')
assert all(summary[k] == v for k, v in inner.items())
assert summary['verdict'] == 'GREEN' and not summary['findings']
assert summary['head'] == a['published_claim_head']
assert summary['label'] == 'R11-CANONICAL-GROUNDING-CONTEXT139'
assert inner['python'] == '3.14.8' and inner['machine'] == 'x86_64'
assert set(inner['steps']) == {'snapshot', 'install', 'pytest-B'}
assert all(r['exit'] == 0 for r in inner['steps'].values())
assert inner['steps']['snapshot']['files'] == 977 and inner['steps']['snapshot']['skipped'] == 0
report = inner['steps']['pytest-B']['report']
assert report == {'exit_status': 0, 'outcomes': {'passed': 139}, 'deselected': 0, 'failures': [], 'skips': {}}
assert '139 passed in ' in raw
selectors = ['tests/unit/brain/test_brain_grounding.py', 'tests/unit/brain/test_brain_context.py',
    'tests/architecture/test_tripwires.py::test_no_import_time_side_effect_and_no_mutable_global_in_src']
assert host['command'][10:] == selectors
assert ' '.join(selectors) in raw
assert '--deselect' not in raw and ' -k ' not in raw
assert sha(root / 'scripts/linux_ledger.json') == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
stable()
out = here / 'actual139-root-completed-audit.json'
assert not out.exists()
out.write_text(json.dumps({'status': 'CLOSED_ACTUAL139_FOCUSED_ONLY', 'actual139_pass': True,
    'adoption_sha256': sha(adoption), 'host_sha256': sha(hostfile), 'all976_SAME2_inventory977_head_status_exact': True,
    'new5_and_other971_exact_to_published_claim': True, 'normal_CLI_full_module_selectors': selectors,
    'report': report, 'full_two_modules_sum138_plus_original_HYG1': True,
    'individual_successful_nodeids_or_permodule_counts_recorded_by_gate': False,
    'raw_sha256': {p.name: sha(p) for p in run.iterdir() if p.is_file()},
    'old_native_quality_whole_RED_retained': True, 'component_whole_or_full_R11_acceptance': False,
    'next': 'After peer closes update existing HF/SAME2, commit5+HF and sync. Architecture repair cache continues; fresh combined authoritative whole still required.'}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out)}))
