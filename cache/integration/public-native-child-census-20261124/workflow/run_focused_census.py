"""One frozen diagnostic through the shared receipt/archive/cleanup workflow."""
from pathlib import Path
import importlib.util
import json

source = Path(__file__).resolve().parents[1]
canon = Path('C:/Users/NSDAA/CRYPTO')
head = '6772b71adbefb7c0c43f487340677492666ae0da'
label = 'DIAG-PUBLIC-CENSUS-6772-B'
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
assert receipt.git(source, 'rev-parse', 'HEAD').stdout.strip() == head
assert not receipt.git(source, 'status', '--porcelain').stdout.strip()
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
plan = {'head': head, 'label': label, 'target': 'x86', 'selectors': selectors, 'before': before,
        'scope': 'FOCUSED_DIAGNOSTIC_NOT_QUALIFYING', 'frozen': str(frozen)}
(output / 'plan.json').write_text(json.dumps(plan, indent=2) + '\n', encoding='utf-8')
print('RUNNING', label, head, flush=True)
code, run = receipt.run_receipted(frozen, label,
    ['pytest', '--leg', 'B', '--label', label, '--', *selectors], diagnostic=True, expected=before)
summaries = list((frozen / '.cache/linux-gate' / label).glob('run-*/summary.json'))
assert len(summaries) == 1 and run['state'] == 'TERMINAL'
summary = json.loads(summaries[0].read_bytes())
assert summary['head'] == head and run['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
archive, digest = qualify.archive_logs(output, frozen, label)
qualify.cleanup(frozen, parent, source, before)
result = {'head': head, 'label': label, 'exit': code, 'receipt': run, 'summary': summary,
          'archive': str(archive), 'archive_sha256': digest, 'frozen_removed': not frozen.exists(),
          'scope': 'FOCUSED_DIAGNOSTIC_NOT_QUALIFYING'}
(output / 'result.json').write_text(json.dumps(result, indent=2) + '\n', encoding='utf-8')
print(json.dumps({key: result[key] for key in ('head','label','exit','archive_sha256','frozen_removed')}))
raise SystemExit(code)
