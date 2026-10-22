"""One ordinary whole gate on a clean published exact7 quality epoch."""
import hashlib
import json
import stat
import subprocess
import sys
import time
from pathlib import Path

root = Path('C:/Users/NSDAA/CRYPTO')
here = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
load = lambda p: json.loads(p.read_bytes())
git = lambda *args: subprocess.check_output(['git', '-c', 'core.fsmonitor=false', *args], cwd=root).decode().strip()
expected_head, = sys.argv[1:]
assert len(expected_head) == 40 and set(expected_head) <= set('0123456789abcdef')
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == expected_head and not git('status', '--porcelain')
bundle = here / 'candidate-bundle-source20-test24-pinned.json'
assert sha(bundle) == 'f19ca78a34276e74da4c98de9bbbc258f404a8be88c2c450b9f98590d6d1225e'
assert all(sha(root / name) == row['candidate_sha256'] for name, row in load(bundle)['paths'].items())
root_audit = here / 'actual77-root-completed-audit.json'
assert sha(root_audit) == '8353e35f822cc1671d5c6faa9f153d37958af9060958256d1914941eda0cb366'
peer_audit = here / 'actual77-independent-terminal-peer-r11-v1.json'
assert sha(peer_audit) == 'b0b23fe767be9ba4b4d0baf5ef7806c0aed0ba94cfcb4264fc3753e1d3b50c35' and load(peer_audit)['actual77_pass']
prior = root / '.cache/linux-gate/R11-GUARD-BINDING/run-0002/summary.json'
p = load(prior)
assert p['verdict'] == 'GREEN' and not p['findings']
assert p['counts']['pytest-A']['passed'] == p['counts']['pytest-B']['passed'] == 24169
ledger = sha(root / 'scripts/linux_ledger.json')
assert ledger == p['ledger_sha256'] == '0e2b85488931d7e807baaccea0b5aee5a41385072fa241c0f6e15efbd2ef59aa'
baseline = p['baseline_sha256']
assert baseline == '41f3dfa99dda77dc2ccaedaa4a867903b062c316bddc6c01f3314d6caf733cdb'
assert sha(root / 'scripts/linux_gate.py') == load(here / 'actual77-before.json')['actual_expected971_pins']['scripts/linux_gate.py']
names = set(filter(None, subprocess.check_output(['git', 'ls-files', '-z'], cwd=root).decode().split('\0')))
assert len(names) == 971
pins = {name: sha(root / name) for name in sorted(names)}
extras = {'.claude/settings.local.json': sha(root / '.claude/settings.local.json')}
pruned = {'.git', '.venv', '.cache', '_wf', '.pytest_cache', '.hypothesis', '.import_linter_cache', '__pycache__', '.mypy_cache', '.ruff_cache'}
def inventory():
    actual = set()
    for directory, dirs, files in root.walk(top_down=True):
        dirs[:] = sorted(set(dirs) - pruned)
        for name in files:
            path = directory / name
            assert stat.S_ISREG(path.lstat().st_mode)
            actual.add(path.relative_to(root).as_posix())
    return actual
assert inventory() == set(pins) | set(extras)
memory = Path('C:/Users/NSDAA/.claude/projects/C--Users-NSDAA-CRYPTO/memory')
shared = {str(memory / name): sha(memory / name) for name in ['MEMORY.md', 'project_ai-trader-desktop.md']}
label = 'R11-NATIVE-QUALITY'
before = here / 'whole-before.json'
assert not before.exists() and not (root / '.cache/linux-gate' / label / 'run-0001').exists()
freeze = {'head': expected_head, 'label': label, 'pins': pins, 'shared_memory_pins': shared,
    'ignored_extra_file_pins_hash_only_no_config_content': extras, 'expected_snapshot_regular_files': 972,
    'image': 'sha256:b04f04597a1f5fc35beac8ef4b61a2d8080135fdaf3740d476cf50b22d3c70ba',
    'ledger_sha256': ledger, 'baseline_sha256': baseline, 'prior_summary_sha256': sha(prior),
    'actual77_root_sha256': sha(root_audit), 'actual77_peer_sha256': sha(peer_audit), 'bundle_sha256': sha(bundle),
    'expected_passes_per_leg': 24245, 'count_reason': 'Previously observed24169 plus76new cases; forecast until actual collection.',
    'scope': 'Native monotonic quality producer/history/fullrootCAS component. FullR11/69/18P/evaluate-recheck/nativeUTCdependentconsumers/nonflat/durableorders/protection/economic acceptance remain incomplete.'}
before.write_text(json.dumps(freeze, indent=2) + '\n', encoding='utf-8')
command = ['C:/Python314/python.exe', '-I', 'scripts/linux_gate.py', 'gate', '--label', label]
started = time.monotonic()
with (here / 'whole-host.stdout.txt').open('xb') as stdout, (here / 'whole-host.stderr.txt').open('xb') as stderr:
    done = subprocess.run(command, cwd=root, stdout=stdout, stderr=stderr)
assert all(sha(root / name) == digest for name, digest in pins.items())
assert all(sha(Path(name)) == digest for name, digest in shared.items())
assert all(sha(root / name) == digest for name, digest in extras.items()) and inventory() == set(pins) | set(extras)
assert git('rev-parse', 'HEAD') == git('rev-parse', 'origin/main') == expected_head and not git('status', '--porcelain')
out = here / 'whole-host-result.json'
assert not out.exists()
out.write_text(json.dumps({'exit': done.returncode, 'seconds': round(time.monotonic() - started, 3), 'command': command,
    'freeze_sha256': sha(before), 'all971_same2_snapshot972_hashonly_head_status_exact': True,
    'raw_audits_required_before_acceptance': True}, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'receipt': str(out), 'sha256': sha(out), 'exit': done.returncode}), flush=True)
print((here / 'whole-host.stdout.txt').read_text(encoding='utf-8')[-5000:])
print((here / 'whole-host.stderr.txt').read_text(encoding='utf-8')[-2000:])
raise SystemExit(done.returncode)
