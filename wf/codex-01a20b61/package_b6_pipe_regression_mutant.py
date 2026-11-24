"""Package one literal x86 diagnostic plan and byte-verified existing fixed evidence."""
from pathlib import Path
import ast
import hashlib
import json
import zipfile

C = Path('C:/Users/NSDAA/CRYPTO')
O = C / '.cache/integration/p6-scaffold-reconcile-01a20b61/b6-partial-pipe-mutant-v1'
H = 'e191dd12a31089c465ce56c54016e378a58c9b56'
P = 'tests/unit/deploy/test_brain_spawn_helper.py'
T = 'tests/unit/scaffold/test_linux_gate_brain_composed.py'
N = 'test_partial_worker_pipe_acquisition_retires_the_first_owned_pair'
S = T + '::' + N
sha = lambda raw: hashlib.sha256(raw).hexdigest()
guard = json.loads((O / 'SOURCE-GUARD.json').read_bytes())
assert guard['selector'] == S and guard['source_head'] == H
assert (O / 'before' / T).read_bytes() == (O / 'source' / T).read_bytes()
static = json.loads((O / 'STATIC.json').read_bytes())
assert all(row['exit'] == 0 for row in static['results'])
archive_path = C / '.cache/integration/run-logs/DIAG-P6-B6-E191-20261125.zip'
assert sha(archive_path.read_bytes()) == 'a5ae227256483dae52c245a52b38da890903a9d4cbf647e17abf5565d26dad8f'
with zipfile.ZipFile(archive_path) as archive:
    assert archive.testzip() is None
    summary = json.loads(archive.read('linux-gate/run-0001/summary.json'))
    diagnostic = json.loads(archive.read('workflow/diagnostic.json'))
    log = archive.read('workflow/diagnostic.stdout.txt').decode()
    assert summary['head'] == diagnostic['head'] == diagnostic['head_after'] == H
    assert diagnostic['status_before'] == diagnostic['status_after'] == []
    assert diagnostic['status'] == 'DIAGNOSTIC_NOT_QUALIFYING'
    assert diagnostic['exit'] == 0 and diagnostic['target'] == 'x86'
    assert summary['machine'] == 'x86_64' and summary['python'] == '3.14.8'
    assert summary['steps']['pytest-B']['report']['outcomes'] == {'passed': 21}
    assert summary['steps']['pytest-B']['report']['deselected'] == 0
    assert summary['steps']['pytest-B']['report']['skip_ids'] == {}
    command_line = next(line for line in log.splitlines() if line.startswith('===== pytest-B: '))
    assert T in command_line.split()
    fixed_evidence = {'archive': str(archive_path), 'archive_sha256': sha(archive_path.read_bytes()), 'CRC': 'GREEN', 'members': len(archive.namelist()), 'head': H, 'before_after_source_clean': True, 'target': 'x86', 'machine': summary['machine'], 'python': summary['python'], 'outcomes': {'passed': 21}, 'pytest_process_seconds': summary['steps']['pytest-B']['seconds'], 'selected_module_containing_exact_oracle': T, 'selected_module_entirely_collected_no_deselection': True, 'command_line': command_line, 'scope': 'DIAGNOSTIC_NOT_QUALIFYING; existing evidence reused, no replay'}
(O / 'EXISTING-FIXED-EVIDENCE-INSPECTION.json').write_bytes((json.dumps(fixed_evidence, indent=2, sort_keys=True) + '\n').encode())
qualifier = C / '_wf/claude-85437152/qualify.py'
tool_raw = qualifier.read_bytes()
tool_tree = ast.parse(tool_raw)
options = next(node for node in tool_tree.body if isinstance(node, ast.FunctionDef) and node.name == 'options')
assert any(isinstance(node, ast.Constant) and node.value == '--diagnostic' for node in ast.walk(options))
assert any(isinstance(node, ast.Constant) and node.value == 'x86' for node in ast.walk(options))
label = 'DIAG-P6-B6-PARTIAL-PIPE-MUTANT-B-20261125'
argv = [str(C / '.venv/Scripts/python.exe'), '-I', str(qualifier), '{ROOT_GRANTED_ISOLATED_MUTANT_WORKTREE}', label, '--leg', 'B', '--target', 'x86', '--base', H, '--diagnostic', '--', S]
plan = {'status': 'PLAN_ONLY_UNBOUND_HEAD_NOT_EXECUTABLE_UNTIL_ROOT_CLAIM_AND_GO', 'source_base': H, 'suggested_never_merge_branch': 'codex/p6-b6-partial-pipe-mutant-01a20b61', 'suggested_isolated_worktree': str(C / '.claude/worktrees/p6-b6-partial-pipe-mutant-01a20b61'), 'root_granted_worktree': None, 'actual_committed_mutant_head': None, 'expected_freeze_and_receipt_head': 'Bind to actual clean pushed mutant HEAD after Root claim+normal sync+GO; never substitute fixed e191 head for mutated bytes', 'expected_source_path_sha256': {P: guard['mutant_sha256'], T: guard['selector_source_sha256']}, 'code_delta_only': P + '::_b6_start_worker body', 'all_other_code_paths': 'Byte-identical to e191, including actual RootMode22/default/Kernel/55/router/Gate and entire oracle file', 'native_fixture_pin': 'Remain a3e4e3c91d3b8215c5f0a1ac91ded90f35477cece1f39fb8068663e55142ada2; do NOT rebind to authorize mutant', 'native_eligible': False, 'command_argv_template': argv, 'literal_selectors': [S], 'qualifier_sha256_at_preparation': sha(tool_raw), 'qualifier_source_AST_options': 'Existing diagnostic closed-selector CLI inspected; no tool execution/import', 'expected_terminal_report': {'outcomes': {'failed': 1}, 'passed': 0, 'skips': 0, 'failure_nodeid': S, 'failure_location': T + ':64', 'failure_expression': 'assert _descriptor_identity(descriptor) != identity', 'first_cause': guard['expected_first_failure']['cause']}, 'invalid_mutation_kills': guard['expected_first_failure']['not_acceptable_as_biting'], 'scope': 'ONE original x86 Linux DIAG case, explicitly non-qualifying; no repeated21, no native, no new independent source review', 'cleanup': 'Existing oracle finally owns only measured first pipe FD births and listener context. Official workflow receipt/archive byte+CRC then owned qualifier cleanup; no global process/FD cleanup and no manual production/native path effects.', 'tracked_source_or_worktree_or_runtime_writes_in_preparation': False, 'start_sync': {'session': 85791, 'exit': 1, 'result': 'LOCK_HELD_PRESERVED'}}
(O / 'COMMAND-PLAN.json').write_bytes((json.dumps(plan, indent=2, sort_keys=True) + '\n').encode())
readme = '''One pre-try worker-pipe regression, NEVER MERGE\n\nSource is exact e191; restore only the original _b6_start_worker body from the preserved P7 CACHE source. The fixed native_composed_case acquisition/retirement changes remain. Entire current scaffold oracle and its genuine first own-UID pipe/second EMFILE/refuse-fork/finally identity cleanup remain byte-held. Existing ordinary21 GREEN archive is independently byte+CRC inspected and reused.\n\nRoot must claim/sync and explicitly grant an isolated mutation branch and ONE x86 DIAG case before tracked work or execution. The command plan intentionally has no actual committed mutant HEAD. Bind receipts to that actual future HEAD. No native fixture hash rebinding, fake Root/UID/caps, native role, account/vendor call or product tests on Windows. The expected bite is the leaked FD identity assertion, not import/collection/source-pin/Root/deadline refusal. No independent source review for a never-merge causal fixture.\n\nOnly B6_PARTIAL_PIPE_NEVER_MERGE.full-index.patch is the mutation payload. source/tests/unit/scaffold/test_linux_gate_brain_composed.py is held oracle evidence, not an additional file to overwrite. RESTORE_FIXED.full-index.patch is an inverse proof, not an instruction to reset shared source. Runtime UNRUN.\n'''
(O / 'README.txt').write_bytes(readme.encode())
files = ['SOURCE-GUARD.json', 'STATIC.json', 'EXISTING-FIXED-EVIDENCE-INSPECTION.json', 'COMMAND-PLAN.json', 'README.txt', 'B6_PARTIAL_PIPE_NEVER_MERGE.full-index.patch', 'RESTORE_FIXED.full-index.patch', 'ORIGINAL-PRE-FIX-FUNCTION.py.txt', 'FIXED-FUNCTION.py.txt', 'before/' + P, 'source/' + P, 'before/' + T, 'source/' + T]
manifest = {'format': 'p6-b6-partial-pipe-mutant-cache-v1', 'status': 'NEVER_MERGE_CACHE_ONLY_RUNTIME_UNRUN', 'source_head': H, 'actual_mutant_head': None, 'mutation_payload': 'B6_PARTIAL_PIPE_NEVER_MERGE.full-index.patch', 'runtime_allowed': False, 'files': {name: {'sha256': sha((O / name).read_bytes()), 'size': (O / name).stat().st_size} for name in files}}
(O / 'MANIFEST.json').write_bytes((json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode())
with zipfile.ZipFile(O / 'MUTANT-PREPARATION.zip', 'w', compression=zipfile.ZIP_DEFLATED) as archive:
    for name in [*files, 'MANIFEST.json']:
        archive.write(O / name, name)
with zipfile.ZipFile(O / 'MUTANT-PREPARATION.zip') as archive:
    assert archive.testzip() is None and len(archive.namelist()) == 14
    for name in archive.namelist():
        assert archive.read(name) == (O / name).read_bytes()
proof = {'manifest_sha256': sha((O / 'MANIFEST.json').read_bytes()), 'zip_sha256': sha((O / 'MUTANT-PREPARATION.zip').read_bytes()), 'zip_members': 14, 'CRC_all_member_bytes_verified': True, 'patch_sha256': sha((O / 'B6_PARTIAL_PIPE_NEVER_MERGE.full-index.patch').read_bytes()), 'source_guard_sha256': sha((O / 'SOURCE-GUARD.json').read_bytes()), 'command_plan_sha256': sha((O / 'COMMAND-PLAN.json').read_bytes()), 'runtime': 'UNRUN', 'source_worktree_branch_writes': False}
(O / 'PACKAGE-PROOF.json').write_bytes((json.dumps(proof, indent=2, sort_keys=True) + '\n').encode())
print(json.dumps(proof))
