from __future__ import annotations

import ast
import copy
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

Q = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/root-g1-funddiag201')
HEAD = '36a139614923a1aaf5844d531b080350e8ebcf96'


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


source = 'src/trader_domain/venue_gap.py'
test = 'tests/unit/paper/test_gap_native_flat_restore.py'
frozen = json.loads((Q / 'FROZEN.json').read_text(encoding='utf-8'))
before = git('show', HEAD + '^:' + source)
after = git('show', HEAD + ':' + source)
test_bytes = git('show', HEAD + ':' + test)
assert sha(after) == frozen['files'][source]
assert sha(test_bytes) == frozen['files'][test]
old = ast.parse(before.decode('utf-8'))
new = ast.parse(after.decode('utf-8'))
inverse = copy.deepcopy(new)
kind = next(n for n in inverse.body if isinstance(n, ast.ClassDef) and n.name == 'GapReplayCore')
ctor = next(n for n in kind.body if isinstance(n, ast.FunctionDef) and n.name == '__init__')
offset = next(i for i, n in enumerate(ctor.args.kwonlyargs) if n.arg == 'native_flat_pool')
assert dump(ctor.args.kw_defaults[offset]) == dump(ast.Constant(False))
assert isinstance(ctor.args.kwonlyargs[offset].annotation, ast.Name)
assert ctor.args.kwonlyargs[offset].annotation.id == 'bool'
del ctor.args.kwonlyargs[offset]
del ctor.args.kw_defaults[offset]
call = ctor.body[0].value
assert isinstance(call, ast.Call) and isinstance(call.func, ast.Attribute) and call.func.attr == '__init__'
keyword = next(n for n in call.keywords if n.arg == 'native_flat_pool')
assert isinstance(keyword.value, ast.Name) and keyword.value.id == 'native_flat_pool'
call.keywords.remove(keyword)
assert dump(inverse) == dump(old)
parent_path = 'src/trader_domain/venue_core.py'
parent = git('show', HEAD + ':' + parent_path)
assert parent == git('show', HEAD + '^:' + parent_path)
parent_tree = ast.parse(parent.decode('utf-8'))
base_class = next(n for n in parent_tree.body if isinstance(n, ast.ClassDef) and n.name == 'VenueCore')
base_ctor = next(n for n in base_class.body if isinstance(n, ast.FunctionDef) and n.name == '__init__')
restore = next(n for n in base_class.body if isinstance(n, ast.FunctionDef) and n.name == 'restore_snapshot')
test_tree = ast.parse(test_bytes.decode('utf-8'))
test_node = next(n for n in test_tree.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test_'))
decorator = test_node.decorator_list[0]
assert isinstance(decorator, ast.Call) and ast.literal_eval(decorator.args[0]) == 'native_flat_pool'
assert ast.literal_eval(decorator.args[1]) == [False, True]
for path, digest in frozen['files'].items():
    assert sha(git('show', HEAD + ':' + path)) == digest, path
packet = {
    'status': 'CLOSED0_SOURCE_ONLY', 'reviewer': '/root/recon_takeover',
    'utc': datetime.now(timezone.utc).isoformat(), 'head': HEAD,
    'scope': 'One bounded original GapReplayCore constructor compatibility delta plus whole new two-case restoration test.',
    'source_sha256': sha(after), 'test_sha256': sha(test_bytes),
    'independent_whole_module_inverse_exact': True,
    'inverse_delta': ['Remove only explicit bool=False keyword-only native_flat_pool argument', 'Remove only native_flat_pool=native_flat_pool from original super call'],
    'original_parent_bytes_unchanged': True,
    'original_parent_sha256': sha(parent),
    'original_base_constructor_AST_sha256': sha(dump(base_ctor).encode('utf-8')),
    'original_restore_AST_sha256': sha(dump(restore).encode('utf-8')),
    'reviewed_causal_contract': [
        'Original inherited VenueCore.restore_snapshot calls actual cls with native_flat_pool derived from its detached validated snapshot allocation variant. Previous GapReplayCore constructor rejected that exact keyword before original restoration.',
        'New argument defaults False and is forwarded without coercion to original base constructor. Exact bool validation and PAPER/zero allocation/leverage=1 constraints remain in the unchanged base.',
        'Existing callers omit the flag and still receive original False; all replay/math/policy/chronology/state-copy code remains AST exact.',
        'Whole new test exercises actual inherited restore for both omitted legacy constructor and explicit native constructor, checks complete snapshot equality, exact GapReplayCore type, distinct instance and native allocation principal/unselected leverage.',
        'No ownership, admission, Source-currentness, native availability or physical financial authority is supplied by the allocation flag or test DATA.',
    ],
    'new_findings': [],
    'literal_selectors': [test + '::' + test_node.name + '[False]', test + '::' + test_node.name + '[True]'],
    'native': 'BOTH_NEW_CASES_AND_FAILED_HARDENING_REMEDY_UNRUN_ON_THIS_SOURCE',
    'known_evidence_limits': [
        'Original actual H1-H5 aggregate 164PASS/1FAIL retained; unchanged successes need no replay merely for this constructor fix.',
        'HOST package-import failure remained unqualified and is not a product refusal or passing test.',
        'Current PG2397 was reported running when review assigned; source closure is not PG/native/full-gate qualification.',
        'No complete PAPER factory/default/phase5/phase6 acceptance inferred.',
    ],
    'reviewer_actions': {'product_or_test_imports': False, 'tests_or_native_executed': False, 'Root_tracked_files_modified': False},
    'source_read_preparation_note': 'A bounded numeric file read initially exceeded EOF, preserved tool IndexError; corrected to exact AST-named restore method extraction. No product/test was executed or changed.',
}
path = Q / 'RECON_GAP_CTOR_SOURCE_REVIEW.json'
path.write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(path), 'sha256': sha(path.read_bytes())}, indent=2))
