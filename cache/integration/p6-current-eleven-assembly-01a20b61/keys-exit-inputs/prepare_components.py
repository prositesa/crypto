"""Pin only native-key2 and reviewed exit-registration components against current Git bytes."""
from __future__ import annotations

import ast
import copy
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess

ROOT = Path('C:/Users/NSDAA/CRYPTO')
OUT = ROOT / '.cache/integration/p6-current-eleven-assembly-01a20b61/keys-exit-inputs'
HEAD = '10c663588a10c8424535e22e306e227dd985e49e'
CODE = '7391ad9a64004bd9ccd32001914b911dc517417b'
KEY_INPUT = ROOT / '.cache/integration/p6-protection-projection-dependency-01a20b61/v1'
EXIT_V1 = ROOT / '.cache/integration/p6-exit-registration-01a20b61/v1'
EXIT_INPUT = ROOT / '.cache/integration/p6-exit-registration-01a20b61/v2-unicode-labels'


def sha(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def blob(raw: bytes) -> str:
    return hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()


def git(*args: str, check: bool = True, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(['git', *args], cwd=ROOT, env=env, check=check,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE)


def at(path: str, *, head: str = HEAD, optional: bool = False) -> bytes | None:
    result = git('show', f'{head}:{path}', check=not optional)
    return None if result.returncode else result.stdout


def save(relative: str, raw: bytes) -> None:
    path = OUT / relative
    assert path.resolve().is_relative_to(OUT.resolve())
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(raw)


def save_json(relative: str, record: object) -> str:
    raw = (json.dumps(record, indent=2, sort_keys=True) + '\n').encode()
    save(relative, raw)
    return sha(raw)


def pin(raw: bytes | None) -> dict[str, object] | None:
    return None if raw is None else {'sha256': sha(raw), 'git_blob': blob(raw), 'bytes': len(raw)}


def patch_for(files: dict[str, tuple[bytes | None, bytes]]) -> bytes:
    return ''.join(
        ''.join(difflib.unified_diff((before or b'').decode().splitlines(keepends=True),
                                     after.decode().splitlines(keepends=True),
                                     fromfile='a/' + path if before is not None else '/dev/null',
                                     tofile='b/' + path))
        for path, (before, after) in files.items()
    ).encode()


def readonly_check(patch: Path, tag: str) -> dict[str, object]:
    env = os.environ.copy()
    env['GIT_INDEX_FILE'] = str(OUT / (tag + '-apply.index'))
    git('read-tree', HEAD, env=env)
    result = git('apply', '--cached', '--check', str(patch), check=False, env=env)
    save(tag + '-apply-check.stdout', result.stdout)
    save(tag + '-apply-check.stderr', result.stderr)
    assert result.returncode == 0, result.stderr.decode()
    return {'exit': result.returncode, 'exact_input_head': HEAD,
            'isolated_index_only_no_source_writes': True, 'stderr_sha256': sha(result.stderr)}


def function(tree: ast.Module, name: str) -> ast.FunctionDef:
    found = [node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == name]
    assert len(found) == 1
    return found[0]


def expected_assignment(fn: ast.FunctionDef) -> ast.Assign:
    found = [node for node in fn.body if isinstance(node, ast.Assign)
             and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name)
             and node.targets[0].id == 'expected']
    assert len(found) == 1
    return found[0]


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


OUT.mkdir(parents=True, exist_ok=True)
frozen = {
    'key2-patch': (KEY_INPUT / 'NATIVE_KEY_SHALLOW_PROJECTION.patch',
                   'b08bca43441562cc446220e84b34e1be293e9c315cc06506e699933199e24291'),
    'key2-proof': (KEY_INPUT / 'PROOF.json',
                   '09d85f60263be32e03ac904427c53eccd028b087d2fabfde0358ddbe93b22b8c'),
    'exit-v2-delivery': (EXIT_INPUT / 'DELIVERY.json',
                         'af4fc8119e3cb15bfb15e35e99e066af17ff14064f87c83fd9fa26ef4fb9e0d2'),
    'exit-v2-patch': (EXIT_INPUT / 'phase6-registration.full-index.patch',
                      '7cb1cbbc506266575464fda6c576a9c3d7e93dadc4bca9a846b6917d8d746aa0'),
    'exit-original-review': (EXIT_V1 / 'CACHE-PROPOSAL-REVIEW.json',
                              'd978dc66766927d2f449af2ff34212403ea4ba38aeb579ec02da97d6c9bb0c15'),
    'exit-P3-closure': (EXIT_INPUT / 'P3-CLOSURE-RECORD.json',
                         '1fa66d30b5db302ce7990e575b954d6d3381bd1b77d5d6e87ae946285364404d'),
}
refs = {}
for tag, (path, expected_sha) in frozen.items():
    raw = path.read_bytes()
    assert sha(raw) == expected_sha, str(path)
    save('frozen-inputs/' + tag + ('.patch' if 'patch' in tag else '.json'), raw)
    refs[tag] = {'original_path': str(path), 'sha256': expected_sha}

# Component 1: precisely two assignments, scoped to the original actual functions.
key_proof = json.loads((KEY_INPUT / 'PROOF.json').read_bytes())
key_path = key_proof['path']
key_before = at(key_path)
assert isinstance(key_before, bytes) and sha(key_before) == key_proof['before_sha256']
assert at(key_path, head=CODE) == key_before
old_tree = ast.parse(key_before)
new_tree = copy.deepcopy(old_tree)
lines = key_before.decode().splitlines(keepends=True)
p5 = ast.parse(at(key_path, head=key_proof['P5_existing_typed_fix_source']))
changes = []
for name in key_proof['changed_functions']:
    old_node = expected_assignment(function(old_tree, name))
    new_node = expected_assignment(function(new_tree, name))
    p5_node = expected_assignment(function(p5, name))
    assert ast.unparse(old_node.value) == "request.model_dump(mode='python')"
    assert ast.unparse(p5_node.value) == 'dict(request)'
    new_node.value = copy.deepcopy(p5_node.value)
    assert old_node.lineno == old_node.end_lineno
    original_line = lines[old_node.lineno - 1]
    before_text = 'request.model_dump(mode="python")'
    assert original_line.count(before_text) == 1
    lines[old_node.lineno - 1] = original_line.replace(before_text, 'dict(request)', 1)
    changes.append({'function': name, 'line': old_node.lineno,
                    'before_assignment_AST': dump(old_node),
                    'after_assignment_AST': dump(new_node), 'original_line': original_line})
key_after = ''.join(lines).encode()
assert dump(new_tree) == dump(ast.parse(key_after))
inverse_lines = key_after.decode().splitlines(keepends=True)
for change in changes:
    inverse_lines[change['line'] - 1] = change['original_line']
assert ''.join(inverse_lines).encode() == key_before
assert sha(key_after) == key_proof['after_sha256']
key_patch = patch_for({key_path: (key_before, key_after)})
assert key_patch == (KEY_INPUT / 'NATIVE_KEY_SHALLOW_PROJECTION.patch').read_bytes()
save('key2/before/' + key_path, key_before)
save('key2/after/' + key_path, key_after)
save('NATIVE_KEY2.context.patch', key_patch)
p5_review_path = ROOT / '.cache/p5-closure-20261123/review/p5-financial-8314.closed-1b6f8e-a7137068.json'
p5_review = json.loads(p5_review_path.read_bytes())
assert p5_review['head'] == key_proof['P5_existing_typed_fix_source']
key_record = {
    'root_head': HEAD, 'root_code_context': CODE, 'path': key_path,
    'before': pin(key_before), 'after': pin(key_after), 'changes': changes,
    'patch': 'NATIVE_KEY2.context.patch', 'patch_sha256': sha(key_patch),
    'whole_current_source_inverse_bytes_exact': True,
    'whole_AST_equals_only_two_expected_assignment_changes': True,
    'all_other_functions_Task_loan_envelope_reduce_only_JSON_deadline_ASTs_held': True,
    'exact_existing_P5_assignment_ASTs': True,
    'P5_original_review': {'path': str(p5_review_path), 'sha256': sha(p5_review_path.read_bytes()),
                           'head': p5_review['head'], 'status': p5_review['status']},
    'original_packet_references': {tag: refs[tag] for tag in ['key2-patch', 'key2-proof']},
    'readonly_apply': readonly_check(OUT / 'NATIVE_KEY2.context.patch', 'key2'),
    'HYG_or_supplement_applied_here': False, 'combined_packet_touched': False,
}
key_record_sha = save_json('KEY2-COMPONENT.json', key_record)

# Component 2: exact reviewed exit v2, against fresh pinned current operands.
exit_delivery = json.loads((EXIT_INPUT / 'DELIVERY.json').read_bytes())
exit_files: dict[str, tuple[bytes | None, bytes]] = {}
for row in exit_delivery['files']:
    path = row['path']
    before = at(path, optional=True)
    assert (sha(before) if before is not None else None) == row['before_sha256'], path
    if before is not None:
        assert at(path, head=CODE) == before, path
    candidate = EXIT_INPUT / 'candidate' / path
    if not candidate.is_file():
        candidate = EXIT_V1 / 'candidate' / path
    after = candidate.read_bytes()
    assert sha(after) == row['after_sha256'], path
    assert blob(after) == row['after_blob'], path
    exit_files[path] = before, after
    if before is not None:
        save('exit-v2/before/' + path, before)
    save('exit-v2/after/' + path, after)

keys_path = 'src/trader/config/keys.py'
keys_before, keys_after = exit_files[keys_path]
assert keys_before is not None
keys_old_tree, keys_new_tree = ast.parse(keys_before), ast.parse(keys_after)
normalised = copy.deepcopy(keys_new_tree)
phase6 = next(node for node in normalised.body if isinstance(node, ast.AnnAssign)
              and isinstance(node.target, ast.Name) and node.target.id == 'PHASE_6_EXIT_NAMES')
specific_names = ast.literal_eval(phase6.value)
assert specific_names == tuple(name for _row, name in exit_delivery['mapping'])
normalised.body.remove(phase6)
mapping = next(node for node in normalised.body if isinstance(node, ast.AnnAssign)
               and isinstance(node.target, ast.Name) and node.target.id == 'PHASE_EXIT_NAMES')
assert isinstance(mapping.value, ast.Call) and isinstance(mapping.value.args[0], ast.Dict)
mapping_dict = mapping.value.args[0]
phase6_index = next(index for index, key in enumerate(mapping_dict.keys)
                    if isinstance(key, ast.Constant) and key.value == 6)
mapping_dict.keys.pop(phase6_index)
mapping_dict.values.pop(phase6_index)
assert dump(normalised) == dump(keys_old_tree)
old_lines, new_lines = keys_before.splitlines(keepends=True), keys_after.splitlines(keepends=True)
opcodes = difflib.SequenceMatcher(a=old_lines, b=new_lines, autojunk=False).get_opcodes()
insertions = [row for row in opcodes if row[0] != 'equal']
assert all(row[0] == 'insert' for row in insertions)
assert [row[4] - row[3] for row in insertions] == [18, 1]
inverse = new_lines[:]
for _tag, _a, _b, start, stop in reversed(insertions):
    del inverse[start:stop]
assert b''.join(inverse) == keys_before

test_path = 'tests/unit/config/test_posture_and_phase_gate.py'
test_before, test_after = exit_files[test_path]
assert test_before is not None and test_after.startswith(test_before)
old_test_tree, new_test_tree = ast.parse(test_before), ast.parse(test_after)
assert [dump(node) for node in new_test_tree.body[:len(old_test_tree.body)]] == [dump(node) for node in old_test_tree.body]
old_assertions = [dump(node) for node in ast.walk(old_test_tree) if isinstance(node, ast.Assert)]
old_test_nodes_held = sum(isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) for node in old_test_tree.body)
new_functions = [node.name for node in new_test_tree.body[len(old_test_tree.body):]
                 if isinstance(node, ast.FunctionDef)]
assert len(new_functions) == 7
assert [dump(node) for node in ast.walk(ast.Module(body=new_test_tree.body[:len(old_test_tree.body)], type_ignores=[]))
        if isinstance(node, ast.Assert)] == old_assertions

doc_path = 'docs/evidence/phase-6/exit-checks-proposed.md'
doc_before, doc_after = exit_files[doc_path]
assert doc_before is None
report = at('docs/evidence/phase-6/report.md').decode('utf-8')
report_rows = {line.split('|')[1].strip(): line.split('|')[2].strip()
               for line in report.splitlines() if line.startswith('| P6-')}
proposal_rows = {line.split('|')[1].strip(): line.split('|')[3].strip()
                 for line in doc_after.decode('utf-8').splitlines() if line.startswith('| P6-')}
assert len(report_rows) == len(proposal_rows) == 11 and proposal_rows == report_rows
context_pins = {}
for path, expected_sha in exit_delivery['held']['phase_evaluator_and_Store'].items():
    raw = at(path)
    assert sha(raw) == expected_sha
    context_pins[path] = pin(raw)

exit_patch = patch_for(exit_files)
save('EXIT_REGISTRATION_V2.context.patch', exit_patch)
exit_record = {
    'root_head': HEAD, 'root_code_context': CODE,
    'paths': {path: {'before': pin(before), 'after': pin(after)}
              for path, (before, after) in exit_files.items()},
    'exact_scope': '3 paths = 2 Python + 1 Markdown; no evaluator or Store writes',
    'patch': 'EXIT_REGISTRATION_V2.context.patch', 'patch_sha256': sha(exit_patch),
    'original_v2_patch_sha256': refs['exit-v2-patch']['sha256'],
    'keys_only_two_insertions_lines': [18, 1],
    'remove_two_insertions_full_keys_inverse_bytes_exact': True,
    'remove_constant_and_map6_full_keys_AST_inverse_exact': True,
    'all_current_old_phase_common3_LIVE19_financial_keys_and_defaults_held': True,
    'original_test_entire_prefix_bytes_and_AST_exact': True,
    'original_literal_assertion_AST_count_measured': len(old_assertions),
    'original_literal_assertion_ASTs_exact': True,
    'original_test_helper_class_nodes_measured': old_test_nodes_held,
    'new_functions': new_functions, 'new_declared_cases_from_original_packet': 41,
    'canonical_unicode_requirement_cells_current_report_equal': proposal_rows,
    'evaluator_and_Store_current_before_pins_held': context_pins,
    'readonly_apply': readonly_check(OUT / 'EXIT_REGISTRATION_V2.context.patch', 'exit'),
    'original_review_references': {tag: refs[tag] for tag in ['exit-v2-delivery', 'exit-v2-patch', 'exit-original-review', 'exit-P3-closure']},
    'actual_joined_source_review_still_required': True,
    'phase_result_or_approval_rows_written': False,
}
exit_record_sha = save_json('EXIT-V2-COMPONENT.json', exit_record)
manifest = {
    'status': 'CACHE_ONLY_PINNED_CONTEXTUAL_COMPONENTS_READY_NO_TRACKED_ADOPTION',
    'root_head': HEAD, 'root_code_context': CODE,
    'components': {'key2': {'path': 'KEY2-COMPONENT.json', 'sha256': key_record_sha},
                   'exit-v2': {'path': 'EXIT-V2-COMPONENT.json', 'sha256': exit_record_sha}},
    'HYG_assembly_supplement_and_combined_packet_not_touched': True,
    'original_frozen_inputs_byte_held': refs,
    'tracked_source_writes': False, 'runtime_product_imports_tests_Docker_native_SSH': False,
    'new_semantics_gates_design_or_review_claim': False,
    'static_whole_jobs_run': False,
}
manifest_sha = save_json('MANIFEST.json', manifest)
print(json.dumps({'manifest_sha256': manifest_sha, 'key2_proof_sha256': key_record_sha,
                  'key2_patch_sha256': sha(key_patch), 'exit_proof_sha256': exit_record_sha,
                  'exit_patch_sha256': sha(exit_patch), 'original_assertions_measured': len(old_assertions),
                  'exit_paths': len(exit_files), 'runtime': 'UNRUN'}))
