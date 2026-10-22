"""Fresh published root source/memory freeze after completed guard whole2 audits."""
from pathlib import Path
import hashlib
import json
import runpy
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *args: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root).decode().strip()
head = git('rev-parse', 'HEAD')
assert head.startswith('ee7a1a83') and head == git('rev-parse', 'origin/main')
assert git('status', '--porcelain') == ''
guard = here.parent / 'native-guard-policy-binding-v1/import-runtime-v21'
assert sha(guard / 'whole2-root-completed-audit.json') == '8bdeb1899831db9b71dfdebfc91263489c7cd54c8fee9e2cce3c4274a06168d3'
assert sha(guard / 'whole2-independent-completed-audit-r11-v1.json') == 'a19bd21dad1755565deb2bc613b4e4a9272bb9497792ac75bce446e3c119b45c'
bundle = here / 'candidate-bundle-source20-test21-pinned.json'
peer = here / 'native-quality-source20-test21-independent-peer-r11-v1.json'
assert sha(bundle) == 'e7f0bccfadb5d3c4c96b84e6aeff315600e20afb0e9be9c66fcf686bee4eed6a'
assert sha(peer) == 'ac0e5f020776287489d811d416f226ab1d2caad61c7e1802ca1cd67e56710556'
paths = [name for name in subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode().split('\0') if name]
assert len(paths) == 969
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
freeze = {'head': head, 'status': '', 'pins': {name: sha(root / name) for name in paths},
    'shared_memory_pins': {str(memory / name): sha(memory / name) for name in ['MEMORY.md', 'project_ai-trader-desktop.md']},
    'ignored_extra_file_pins_hash_only_no_config_content': {'.claude/settings.local.json': sha(root / '.claude/settings.local.json')},
    'expected_actual_tracked': 969, 'expected_original_snapshot': 970,
    'expected_overlay_tracked': 971, 'expected_overlay_snapshot': 972,
    'quality_bundle_sha256': sha(bundle), 'quality_source_peer_sha256': sha(peer),
    'guard_whole2_root_sha256': sha(guard / 'whole2-root-completed-audit.json'),
    'guard_whole2_peer_sha256': sha(guard / 'whole2-independent-completed-audit-r11-v1.json'),
    'scope': 'Root releases CACHE source20/test21 new76 then declared4affected original modules only at published nextactual7 claim. No actualadoption or runtime acceptance. All969/SAME2/hash-only970 remain frozen through both terminal suites/root+peer audits; no guard211/whole routine rerun. Existing normal immutableimage/4GiB/flags/ledger unchanged.'}
meta = runpy.run_path(str(here.parent / 'native-configured-binding-v1/observe_whole_freeze_v1.py'), run_name='metadata_only')
assert meta['inventory']() == set(paths) | set(freeze['ignored_extra_file_pins_hash_only_no_config_content'])
for name, row in json.loads(bundle.read_bytes())['paths'].items():
    assert sha(here / 'candidates-v21' / name) == row['candidate_sha256']
    if row['actual_preimage_sha256'] is None:
        assert name not in freeze['pins'] and not (root / name).exists()
    else:
        assert freeze['pins'][name] == row['actual_preimage_sha256']
out = here / 'root-released-after-guard-whole2.json'
assert not out.exists()
out.write_bytes((json.dumps(freeze, indent=2) + '\n').encode())
assert git('rev-parse', 'HEAD') == head and git('status', '--porcelain') == ''
print(json.dumps({'freeze': str(out), 'sha256': sha(out), 'head': head, 'actual969_same2_inventory970': True,
    'release': 'CACHE76 then declared4affected; hold all actual/memory until terminal dual audits'}))
