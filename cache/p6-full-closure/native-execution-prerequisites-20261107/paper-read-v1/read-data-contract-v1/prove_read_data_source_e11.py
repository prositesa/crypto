"""Read source bytes/AST only; never import a product or test module."""

import ast
import copy
import hashlib
import io
import json
import subprocess
import tarfile
from pathlib import Path

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-paper-read-data'
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/paper-read-v1/read-data-contract-v1'
BASE = 'a07aa3a90591dfba68bc38134966cf13c9d7076c'
CLAIM = '3ea2c932e4791f8a4d2602d7b652f49786c35e01'
TARGETS = {
    'src/trader/risk/native_paper.py': ('NativePaperWork', 'check'),
    'src/trader/risk/paper_config.py': ('NativePaperConfigurationOwner', 'observe_native_read'),
}
TEST = 'tests/unit/service/test_native_paper_read_data.py'

def git(*args):
    return subprocess.check_output(['git', *args], cwd=W)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def dump(node):
    return ast.dump(node, include_attributes=False)

def method(module, cls, name):
    group = next(node for node in module.body if isinstance(node, ast.ClassDef) and node.name == cls)
    return next(node for node in group.body if isinstance(node, ast.FunctionDef) and node.name == name)

assert git('merge-base', BASE, CLAIM).decode().strip() == BASE
archive = git('archive', '--format=tar', BASE)
with tarfile.open(fileobj=io.BytesIO(archive)) as source:
    before = {member.name: source.extractfile(member).read() for member in source.getmembers() if member.isfile()}
tracked = git('ls-files', '-z').decode('utf-8').split('\0')[:-1]
allowed = {*TARGETS, 'AGENTS.md', 'docs/HANDOFF.md'}
unchanged = []
for name in tracked:
    if name in allowed or name == TEST:
        continue
    assert (W / name).read_bytes() == before[name], name
    unchanged.append(name)

proofs = {}
for name, (cls, function) in TARGETS.items():
    old = ast.parse(before[name].decode('utf-8'))
    current = ast.parse((W / name).read_text(encoding='utf-8'))
    left, right = method(old, cls, function), method(current, cls, function)
    full = copy.deepcopy(current)
    group = next(node for node in full.body if isinstance(node, ast.ClassDef) and node.name == cls)
    index = next(i for i, node in enumerate(group.body) if isinstance(node, ast.FunctionDef) and node.name == function)
    group.body[index] = copy.deepcopy(left)
    assert dump(full) == dump(old), name
    normalized = copy.deepcopy(right)
    original_checks = [node for node in ast.walk(left) if isinstance(node, ast.If)]
    if function == 'check':
        new_if = next(node for node in normalized.body if isinstance(node, ast.If) and '._capture_root()' in ast.unparse(node.test))
        old_if = next(node for node in left.body if isinstance(node, ast.If) and '._capture_root()' in ast.unparse(node.test))
        assert isinstance(new_if.test, ast.BoolOp) and isinstance(old_if.test, ast.BoolOp)
        new_values, old_values = new_if.test.values, old_if.test.values
        changed = next(i for i, item in enumerate(old_values) if '._capture_root()' in ast.unparse(item))
        assert list(map(dump, new_values[:changed])) == list(map(dump, old_values[:changed]))
        assert list(map(dump, new_values[changed + 2:])) == list(map(dump, old_values[changed + 1:]))
        assert len(new_values) == len(old_values) + 1
        new_if.test = copy.deepcopy(old_if.test)
    else:
        addition = normalized.body.pop(0)
        assert isinstance(addition, ast.ImportFrom) and addition.module == 'trader.risk.memory_store'
        assert [alias.name for alias in addition.names] == ['_Root']
        tail = normalized.body.pop(-2)
        assert isinstance(tail, ast.If) and ast.unparse(tail.test) == 'current is not work._before'
        assert ast.unparse(tail.body[0]) == 'self._observations.pop(task, None)'
        assert isinstance(tail.body[1], ast.Return) and tail.body[1].value is None
        old_if = next(node for node in original_checks if isinstance(node.test, ast.BoolOp) and any('._capture_root()' in ast.unparse(value) for value in node.test.values))
        new_if = next(node for node in ast.walk(normalized) if isinstance(node, ast.If) and isinstance(node.test, ast.BoolOp) and any('._capture_root()' in ast.unparse(value) for value in node.test.values))
        assert len(new_if.test.values) == len(old_if.test.values)
        changes = [i for i, (a, b) in enumerate(zip(old_if.test.values, new_if.test.values, strict=True)) if dump(a) != dump(b)]
        assert len(changes) == 1
        new_if.test.values[changes[0]] = copy.deepcopy(old_if.test.values[changes[0]])
    assert dump(normalized) == dump(left), name
    root_calls = [node for node in ast.walk(right) if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == '_capture_root']
    assert len(root_calls) == 1
    proofs[name] = {
        'before_sha256': digest(before[name]),
        'after_sha256': digest((W / name).read_bytes()),
        'only_changed_node': f'{cls}.{function}',
        'whole_module_inverse': 'EXACT',
        'all_other_statements_and_original_guards_inverse': 'EXACT',
        'single_original_root_call': len(root_calls),
        'node_line': right.lineno,
    }

test = ast.parse((W / TEST).read_text(encoding='utf-8'))
selectors = []
for node in test.body:
    if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
        continue
    params = []
    for decorator in node.decorator_list:
        if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
            keys = ast.literal_eval(decorator.args[0])
            assert 'request' not in [part.strip() for part in keys.split(',')]
            params = ast.literal_eval(decorator.args[1])
    if params:
        selectors.extend(f'{TEST}::{node.name}[{value}]' for value in params)
    else:
        selectors.append(f'{TEST}::{node.name}')
assert len(selectors) == 7
out = {
    'grade': 'SOURCE_ONLY_NATIVE_AFTER_ALL7_UNRUN',
    'base': BASE,
    'pre_code_claim_head': CLAIM,
    'worktree': str(W),
    'branch': git('branch', '--show-current').decode().strip(),
    'lease_sha256': digest((Q / 'ROOT_READ_DATA_SOURCE_LEASE.json').read_bytes()),
    'source': proofs,
    'all_original_other_files_byte_exact': len(unchanged),
    'all_original_other_src_byte_exact': sum(name.startswith('src/') for name in unchanged),
    'all_original_tests_byte_exact': sum(name.startswith('tests/') for name in unchanged),
    'method': 'One git archive BASE -> bytes comparison; no checkout/import/product execution',
    'new_whole_test': {'path': TEST, 'sha256': digest((W / TEST).read_bytes()), 'selectors': selectors, 'reserved_parametrize_names': 'CHECKED_NO_REQUEST'},
    'genuine_positive': 'Actual Core/Store/SystemClock/publicHTTPX2+WS bootstrap -> GR1 -> S9 -> original ACTIVE FULL; held actual Writer. Original Clock.invalidate or native wiring.paper_runtime binds genuine market. No supplied Root/value/callback is used to grant a positive.',
    'negative_DATA_mutations': 'Only restrictive negative controls replace original owner Root with dataclasses.replace or replace actual proof/publication/cut/result/fields. Restore original before real READ continuation; no tampered object grants authority.',
    'unchanged_guards': 'Physical original Store return/publication/economiccut/digest/fingerprint, owner/backend/registry/task/config/epoch/deadline and nonREAD strict fullRoot; cfg.capture/check_executable, Plans/Engine and Runtime unchanged.',
    'current_cfg': 'Volatile-only authentic old observation is absent, never rebased; stable sameTask original observation ACTIVE. No executable permission or original finalACTIVE proof claim.',
    'checks': {'ruff3': 'GREEN', 'format3': 'GREEN', 'strict_mypy3': 'GREEN', 'native7': 'UNRUN', 'current_default_pregate': 'NEXT_AFTER_CLEAN_FREEZE', 'independent_review': 'ROOT_ONE_BATCH_PENDING'},
    'preparation_failures_preserved': ['Initial new-test lint: imports/local sys/statement count/temporary loop construction', 'Initial new-test mypy9: wrong WriterConnection defining import, unused imported BTC export, dynamic Root replace kwargs. Corrected by source imports and explicit typed replace arguments before native. No native RED invented.', 'Proof preparation selected the first ENTRY If rather than the root-containing If; assertion stopped before proof/result/HF writes. Corrected AST selector to exact root call, no product change.', 'Normal sync20164 terminal LOCK_HELD; no mirror-success/force/override.'],
    'scope_not_closed': ['Original final ACTIVE current-market oracle', 'Approved ENTRY/default wiring/full phase5/6', 'Authoritative current native/gates/integrated review/merge/deploy'],
}
path = Q / 'SOURCE_PROOF_E11.json'
path.write_text(json.dumps(out, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
(Q / 'NEW_SELECTORS_E11.json').write_text(json.dumps(selectors, indent=2) + '\n', encoding='utf-8')
(Q / 'READ_DATA_DELTA.patch').write_bytes(git('diff', BASE, '--', *TARGETS))
print(json.dumps({'proof': str(path), 'sha256': digest(path.read_bytes()), 'source': proofs, 'new_cases': len(selectors), 'unchanged_files': len(unchanged)}, indent=2))
