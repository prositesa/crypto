"""Prepared normal whole gate for a clean published reviewed actual6 epoch."""
import hashlib
import json
from pathlib import Path
import subprocess
import stat
import sys
import time

repo = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
git = lambda *a: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *a], cwd=repo).decode().strip()
expected_head, = sys.argv[1:]
assert len(expected_head) == 40 and set(expected_head) <= set('0123456789abcdef')
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == expected_head
assert git('status', '--porcelain') == ''
bundle = json.loads((here / 'candidate-bundle-sourcev3-testv8-six.json').read_text())
assert len(bundle['paths']) == 6
assert all(sha(repo / name) == row['candidate_sha256'] for name,row in bundle['paths'].items())
prior = json.loads((repo / '.cache/linux-gate/R11-STAGEA-MINIMUM/run-0001/summary.json').read_text())
assert prior['verdict'] == 'GREEN' and not prior['findings']
assert prior['counts']['pytest-A']['passed'] == prior['counts']['pytest-B']['passed'] == 24071
assert bundle['new_test_total_cases'] == 38
ledger = sha(repo / 'scripts/linux_ledger.json')
assert ledger == prior['ledger_sha256'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
paths = set(filter(None, subprocess.check_output(['git', 'ls-files', '-z'], cwd=repo).decode().split('\0')))
assert len(paths) == 968
pins = {name:sha(repo / name) for name in sorted(paths)}
# The ordinary snapshot also copies one existing ignored project-app setting.
# Pin its bytes only; never mirror, display, relocate or use its contents.
ignored = {'.claude/settings.local.json':sha(repo / '.claude/settings.local.json')}
pruned = {'.git','.venv','.cache','_wf','.pytest_cache','.hypothesis','.import_linter_cache','__pycache__','.mypy_cache','.ruff_cache'}
def inventory():
    actual = set()
    for directory, dirs, names in repo.walk(top_down=True):
        dirs[:] = sorted(set(dirs)-pruned)
        for name in names:
            p = directory/name
            assert stat.S_ISREG(p.lstat().st_mode)
            actual.add(p.relative_to(repo).as_posix())
    return actual
assert inventory() == set(pins)|set(ignored)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
memory_pins = {str(memory / name):sha(memory / name) for name in ('MEMORY.md', 'project_ai-trader-desktop.md')}
label = 'R11-CONFIGURED-BINDING'
before = here / 'whole-before-01a16039.json'
assert not before.exists() and not (repo / '.cache/linux-gate' / label / 'run-0001').exists()
freeze = {'head':expected_head, 'label':label, 'pins':pins, 'shared_memory_pins':memory_pins,
          'ignored_extra_file_pins_hash_only_no_config_content':ignored,
          'expected_snapshot_regular_files':969,
          'image':'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba',
          'expected_passes_per_leg':24109, 'prior_accepted_run':'R11-STAGEA-MINIMUM/run-0001',
          'count_reason':'24071 + new38; existing fee28/native35/StageA47 case counts and ledger unchanged',
          'scope':'Configured policy custody component only; not full R11/ENTRY, disk durability, encrypted vault/mail or economic acceptance.'}
before.write_text(json.dumps(freeze,indent=2)+'\n')
command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'gate', '--label', label]
started = time.monotonic()
with (here / 'whole-host-01a16039.stdout.txt').open('x') as output, (here / 'whole-host-01a16039.stderr.txt').open('x') as errors:
    done = subprocess.run(command, cwd=repo, stdout=output, stderr=errors)
assert all(sha(repo / name) == digest for name,digest in pins.items())
assert all(sha(Path(name)) == digest for name,digest in memory_pins.items())
assert inventory() == set(pins)|set(ignored) and all(sha(repo/name) == digest for name,digest in ignored.items())
assert git('status', '--porcelain') == '' and git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == expected_head
receipt = {'exit':done.returncode, 'seconds':round(time.monotonic()-started,3), 'command':command,
           'freeze_sha256':sha(before), 'all968_tracked_bytes_unchanged':True,
           'same_existing_memory2_unchanged':True, 'head_origin_status_unchanged':True,
           'known_ignored_app_setting_hash_only_and_complete_snapshot_inventory_stable':True,
           'raw_audit_required_before_acceptance':True}
out = here / 'whole-host-01a16039-receipt.json'
assert not out.exists()
out.write_text(json.dumps(receipt,indent=2)+'\n')
print(json.dumps(receipt))
print((here / 'whole-host-01a16039.stdout.txt').read_text()[-5000:])
print((here / 'whole-host-01a16039.stderr.txt').read_text()[-2000:])
raise SystemExit(done.returncode)
