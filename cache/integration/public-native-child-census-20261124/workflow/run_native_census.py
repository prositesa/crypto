"""Use only after Root verifies the user-only test3 reset and releases its slot."""
from pathlib import Path
import importlib.util
import json
import subprocess

source = Path(__file__).resolve().parents[1]
canon = Path('C:/Users/NSDAA/CRYPTO')
head = '6772b71adbefb7c0c43f487340677492666ae0da'
label = 'DIAG-PUBLIC-CENSUS-6772-NATIVE-B'
area = canon / '.cache/integration/public-native-child-census-20261124'
output = area / label
output.mkdir()
parent = area / 'frozen'
frozen = parent / label
spec = importlib.util.spec_from_file_location('qualify', canon / '_wf/claude-85437152/qualify.py')
assert spec and spec.loader
qualify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(qualify)
receipt = qualify.receipt
assert not receipt.git(source, 'status', '--porcelain').stdout.strip()
changed = receipt.git(source, 'diff', '--name-only', head, 'HEAD').stdout.splitlines()
assert all(name.startswith('docs/') for name in changed)
assert not frozen.exists()
parent.mkdir(exist_ok=True)
receipt.git(canon, 'worktree', 'add', '--detach', str(frozen), head)
before = receipt.ident(frozen)
selectors = [
    'tests/unit/scaffold/test_owned_subprocess.py::test_private_owner_reaps_multiple_detached_roots_and_preserves_foreign_session',
    'tests/unit/scaffold/test_owned_subprocess.py::test_root_exit_during_discovery_rescans_its_new_actual_adopted_child',
    'tests/unit/scaffold/test_owned_subprocess.py::test_direct_child_discovery_permission_refusal_is_not_empty_ownership',
    'tests/unit/scaffold/test_owned_subprocess.py::test_partial_direct_child_native_binding_refusal_closes_acquired_handles',
    'tests/unit/scaffold/test_owned_subprocess.py::test_private_owner_preserves_real_command_capture_utf8_and_explicit_unreaped_root',
    'tests/unit/scaffold/test_public_market_startup.py::test_default_start_is_idempotent_for_all_actual_cli_modes_with_private_logs',
]

def load(phase):
    command = ['C:/Windows/System32/OpenSSH/ssh.exe', '-o', 'BatchMode=yes', '-o',
               'ConnectTimeout=10', 'trader@172.31.0.5', 'cat /proc/loadavg']
    result = subprocess.run(command, capture_output=True, timeout=30)
    (output / f'load-{phase}.stdout.txt').write_bytes(result.stdout)
    (output / f'load-{phase}.stderr.txt').write_bytes(result.stderr)
    (output / f'load-{phase}.json').write_text(json.dumps({'exit': result.returncode,
        'observation': 'boundary snapshot, not peak or isolated-load proof'}, indent=2) + '\n', encoding='utf-8')
    return result.returncode

plan = {'head': head, 'label': label, 'target': 'test3', 'selectors': selectors, 'before': before,
        'scope': 'FOCUSED_DIAGNOSTIC_NOT_QUALIFYING', 'frozen': str(frozen),
        'router_reason': 'Real native6d first failure ENOENT for task.children; verify portable private child/adoption ownership on actual target kernel.'}
(output / 'plan.json').write_text(json.dumps(plan, indent=2) + '\n', encoding='utf-8')
load_before = load('before')
if load_before:
    archive, digest = qualify.archive_logs(output, frozen, label)
    qualify.cleanup(frozen, parent, source, before)
    (output / 'result.json').write_text(json.dumps({'status': 'LOAD_REFUSED_BEFORE_NATIVE',
        'head': head, 'exit': load_before, 'native_launched': False, 'archive': str(archive),
        'archive_sha256': digest, 'frozen_removed': not frozen.exists()}, indent=2) + '\n', encoding='utf-8')
    raise SystemExit(load_before)
print('RUNNING', label, head, 'target test3', flush=True)
code, run = receipt.run_receipted(frozen, label,
    ['router-pytest', '--leg', 'B', '--target', 'test3', '--label', label, '--', *selectors],
    diagnostic=True, expected=before)
load_after = load('after')
summaries = list((frozen / '.cache/linux-gate' / label).glob('run-*/summary.json'))
assert len(summaries) == 1 and run['state'] == 'TERMINAL'
summary = json.loads(summaries[0].read_bytes())
assert summary['head'] == head and run['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
assert summary['complete'] is True and summary['router']['removed'] is True
archive, digest = qualify.archive_logs(output, frozen, label)
qualify.cleanup(frozen, parent, source, before)
result = {'head': head, 'label': label, 'exit': code, 'receipt': run, 'summary': summary,
          'archive': str(archive), 'archive_sha256': digest, 'frozen_removed': not frozen.exists(),
          'scope': 'FOCUSED_DIAGNOSTIC_NOT_QUALIFYING', 'post_load_exit': load_after}
(output / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: result[key] for key in ('head','label','exit','archive_sha256','frozen_removed')}))
raise SystemExit(code or load_after)
