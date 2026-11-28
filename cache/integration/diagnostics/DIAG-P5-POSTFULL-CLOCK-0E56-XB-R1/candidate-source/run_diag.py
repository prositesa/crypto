"""Run the three original volatile-publication cases on the isolated fixture candidate."""
from pathlib import Path
import hashlib
import importlib.util
import json

canonical = Path('C:/Users/NSDAA/CRYPTO')
root = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
packet = Path(__file__).resolve().parent
label = 'DIAG-P5-POSTFULL-CLOCK-0E56-XB-R1'
worktree = canonical / '.cache/integration/diagnostic-worktrees/P5-CLOCK-AFTER-FULL-0E56-R1'
relative = 'tests/unit/service/test_native_paper_primary_effect_receiver.py'
head = '0e56c4af5fbeedd84bb8227741dd089840a12eff'
sha = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
qualifier = canonical / '_wf/claude-85437152/qualify.py'
assert sha(qualifier) == '53c3dd916d70f6f16006e7e3275bca918d7482663fd1dd863a3702b4c31c73be'
assert sha(qualifier.with_name('run_with_receipt.py')) == 'a64d182f0f8994c3f5c78d376a1b10e7c809155d6ad3bd60118fd8182e7c32be'
spec = importlib.util.spec_from_file_location('p5_original_postfull_clock_diag', qualifier)
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)
before = q.receipt.ident(worktree)
assert before['head'] == head and before['detached'] and not before['status_porcelain']
assert sha(worktree / relative) == 'b87a6b368d62d765c84a370eefdfaf3689e24f2e4185caa49f6ebef4cfc8926c'
assert sha(packet / 'candidate.py') == 'eeef0d1b63b545fe05c5b710d8f7a1fbb9af9f43a60547a2924973945b781854'
original = packet / 'original.py'
assert not original.exists()
original.write_bytes((worktree / relative).read_bytes())
(worktree / relative).write_bytes((packet / 'candidate.py').read_bytes())
expected = [' M ' + relative]
assert q.receipt.ident(worktree)['status_porcelain'] == expected
node = relative + '::test_genuine_volatile_publication_before_full_is_judged_by_content'
exit_code = q.main([str(worktree), label, '--leg', 'B', '--target', 'x86', '--diagnostic', '--show-passing-output', '--', node])
after = q.receipt.ident(worktree)
assert after['head'] == head and after['tree'] == before['tree'] and after['tracked_index_sha256'] == before['tracked_index_sha256'] and after['status_porcelain'] == expected
assert sha(worktree / relative) == sha(packet / 'candidate.py')
q.receipt.write_json(canonical / '.cache/integration/diagnostics' / label / 'candidate-inputs.json', {'qualification': 'NONE_DIAGNOSTIC_FIXTURE_CANDIDATE', 'label': label, 'target': 'x86', 'head': head, 'before': before, 'candidate_path': relative, 'candidate_sha256': sha(packet / 'candidate.py'), 'original_sha256': sha(original), 'node': node, 'expected_parameter_cases': 3, 'exit': exit_code, 'all_product_source_and_other_original_tests_held': True, 'cleanup': 'Root archives exact original/candidate and logs, restores only verified owned modified file, then original q.cleanup'})
print(json.dumps({'label': label, 'exit': exit_code, 'candidate_only': True, 'qualifying': False}))
raise SystemExit(exit_code)
