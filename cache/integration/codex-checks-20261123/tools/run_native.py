"""Dispatch existing failed controls through the shared native receipt runner."""
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import subprocess
import sys

repo = Path('C:/Users/NSDAA/CRYPTO')
frozen = repo / '.claude/worktrees/fz-codex/newfail-6c383c93'
receipts = repo / '.cache/integration/receipts'
evidence = repo / '.cache/integration/codex-checks-20261123'
label = 'NATIVE-NEWFAIL-6c383c93-B'
assert not (receipts / f'{label}.json').exists(), 'terminal receipt already exists; do not replay'
labels = ['PRE-SYSINC-6c383c93-B', 'PRE-SYSCAP-f10b4f55-B', 'PRE-PMERGE-f8057066-B']
reports = {}
inputs = {}
for name in labels:
    path = receipts / f'{name}.stdout.txt'
    raw = path.read_bytes()
    reports[name] = json.loads(next(line[len('LINUX-GATE-RESULT '):]
                                   for line in raw.decode('utf-8').splitlines()
                                   if line.startswith('LINUX-GATE-RESULT ')))
    inputs[name] = hashlib.sha256(raw).hexdigest()

def failed(name):
    return {row['id'] for key, step in reports[name]['steps'].items()
            if key.startswith('pytest') for row in step['report']['failures']}

new = failed(labels[0]) - (failed(labels[1]) | failed(labels[2]))
assert len(new) == 22
functions = {
    'test_two_actual_selected_keys_start_and_publish_without_subset',
    'test_actual_never_primary_flat_market_cold_writer_reopens_without_genesis_or_primary',
    'test_genuine_single_commit_refuses_only_restricting_content',
    'test_genuine_expired_horizon_issues_no_read_or_native_work',
    'test_genuine_finish_delivery_after_horizon_never_claims_fresh_census',
    'test_genuine_open_budget_cut_stops_reads_with_unfresh_held_terminal',
    'test_genuine_query_failure_uses_actual_rollback_or_committed_receipt',
    'test_genuine_receiver_query_uses_one_active_read_and_original_writer_budget',
    'test_actual_query_v2_same_full_visibility_rollback_and_retirement',
    'test_genuine_primary_prefix_hides_later_synthetic_completions_and_rejects_them_after_restore',
}
selectors = sorted(item for item in new if item.split('::')[-1].split('[')[0] in functions)
assert len(selectors) == 15
validation = []
for selector in selectors:
    file, test = selector.split('::')
    name = test.split('[')[0]
    source = (frozen / file).read_text(encoding='utf-8')
    definitions = [node for node in ast.parse(source).body
                   if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name]
    assert len(definitions) == 1, selector
    node = definitions[0]
    decorators = [ast.get_source_segment(source, dec) for dec in node.decorator_list]
    if '[' in test:
        parameter = test.split('[', 1)[1][:-1]
        values = {entry.value for dec in node.decorator_list for entry in ast.walk(dec)
                  if isinstance(entry, ast.Constant) and isinstance(entry.value, str)}
        assert parameter in values, f'literal parametrization unavailable: {selector}'
    validation.append({'selector': selector, 'line': node.lineno, 'decorators': decorators})

wrapper = repo / '_wf/claude-85437152/run_with_receipt.py'
command = [sys.executable, '-I', str(wrapper), str(frozen), label, '--diagnostic',
           'router-pytest', '--leg', 'B', '--label', label, '--', *selectors]
evidence.mkdir(parents=True, exist_ok=True)
preparation = {
    'utc': datetime.now(timezone.utc).isoformat(),
    'source': '6c383c937c7d219758e26dc366b321e98d1fe1ef',
    'scope': 'DIAGNOSTIC_NOT_QUALIFYING',
    'reason': 'Previously unrun target-hardware diagnosis of real financial/deadline/recovery failures; no GREEN replay',
    'raw_report_sha256': inputs,
    'all_22_ids': sorted(new),
    'selected': validation,
    'wrapper_sha256': hashlib.sha256(wrapper.read_bytes()).hexdigest(),
    'command': command,
}
(evidence / 'preparation.json').write_text(json.dumps(preparation, indent=2), encoding='utf-8')
(evidence / 'selectors.txt').write_text('\n'.join(selectors) + '\n', encoding='utf-8')
print(f'Dispatching {label}: {len(selectors)} validated native diagnostic selectors', flush=True)
result = subprocess.run(command, cwd=repo)
raise SystemExit(result.returncode)
