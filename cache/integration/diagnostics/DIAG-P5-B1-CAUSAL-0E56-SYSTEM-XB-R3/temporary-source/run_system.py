"""ONE original SYSTEM observer compatibility check through official Linux DIAG."""
from pathlib import Path
import hashlib
import importlib.util
import json

canonical = Path('C:/Users/NSDAA/CRYPTO')
packet = Path(__file__).resolve().parent
worktree = canonical / '.cache/integration/diagnostic-worktrees/P5-B1-CAUSE-0E56C4-SYSTEM-R3'
label = 'DIAG-P5-B1-CAUSAL-0E56-SYSTEM-XB-R3'
node = 'tests/sim/test_campaign_ex.py::test_ex_t18_closed_market_gate_cancels_own_resting_entry_by_id'
head = '0e56c4af5fbeedd84bb8227741dd089840a12eff'
tree = '00c8f0ce52cf039b480de364abfd1b230cca2dba'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
qualifier = canonical / '_wf/claude-85437152/qualify.py'
assert sha(qualifier) == '53c3dd916d70f6f16006e7e3275bca918d7482663fd1dd863a3702b4c31c73be'
assert sha(qualifier.with_name('run_with_receipt.py')) == 'a64d182f0f8994c3f5c78d376a1b10e7c809155d6ad3bd60118fd8182e7c32be'
spec = importlib.util.spec_from_file_location('p5_original_system_observer_diag', qualifier)
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
before = q.receipt.ident(worktree)
assert before['head'] == head and before['tree'] == tree and before['detached'] and not before['status_porcelain']
files = {
    'conftest.py': ('loader_conftest.py', '95eff05fb101348c559a7b3a0299ff6a1ff78e29aee60d3d7d33e74d8cd6d59e'),
    'tests/support/native_b1_causal_plugin.py': ('native_b1_causal_plugin.py', '53e9e2a4dfea47c5c8c5f36764082e9f55f92b0f129a9f366b9785aa7257cfbc'),
    'tests/support/native_b1_guard_capture.py': ('guard_capture.py', '18a364cc16bdd85af2229e3ac12d11f873243a1300868bdeb94a5a7ed5a7a80f'),
}
assert all(sha(packet / source) == digest and not q.receipt.present(worktree / target) for target, (source, digest) in files.items())
for target, (source, digest) in files.items():
    (worktree / target).write_bytes((packet / source).read_bytes())
allowed = sorted('?? ' + target for target in files)
assert sorted(q.receipt.ident(worktree)['status_porcelain']) == allowed
exit_code = q.main([str(worktree), label, '--leg', 'B', '--target', 'x86', '--diagnostic', '--show-passing-output', '--', node])
after = q.receipt.ident(worktree)
assert after['head'] == head and after['tree'] == tree and after['tracked_index_sha256'] == before['tracked_index_sha256']
assert sorted(after['status_porcelain']) == allowed and all(sha(worktree / target) == digest for target, (source, digest) in files.items())
out = canonical / '.cache/integration/diagnostics' / label
observed = None
for line in (out / 'diagnostic.stdout.txt').read_text(encoding='utf-8').splitlines():
    _, marker, raw = line.partition('P5-B1-CAUSAL ')
    if not marker:
        continue
    try:
        value = json.loads(raw)
    except json.JSONDecodeError:
        continue
    if value.get('stage') == 'ORIGINAL_CALL_REPORT' and value.get('nodeid') == node:
        observed = value
compatibility = observed is not None and not observed['observer_errors'] and not observed['overflow'] and observed['original_return_counts'].get('system.capture', 0) > 0 and observed['original_return_counts'].get('runtime.run_system', 0) > 0
q.receipt.write_json(out / 'observer-inputs.json', {'qualification': 'NONE_DIAGNOSTIC_ONLY', 'label': label, 'target': 'x86', 'head': head, 'tree': tree, 'before': before, 'exit': exit_code, 'nodes': [node], 'staging_sha256': {target: digest for target, (_, digest) in files.items()}, 'source_unchanged': True, 'observer_compatible': compatibility, 'observer_errors': None if observed is None else observed['observer_errors'], 'reused_four_original_captures': 'DIAG-P5-B1-CAUSAL-0E56-XB-R2; exact delta only SYSTEM capture return expression'})
print(json.dumps({'subject_exit': exit_code, 'observer_compatible': compatibility, 'original_nodes_run': 1, 'unchanged_captures_reused': 4}))
raise SystemExit(exit_code)
