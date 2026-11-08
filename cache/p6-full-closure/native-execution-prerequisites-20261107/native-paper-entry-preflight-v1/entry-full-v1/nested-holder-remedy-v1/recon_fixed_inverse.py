from __future__ import annotations

import ast
import copy
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

Q = Path(__file__).parent
W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-plans')
BASE = 'eb077f25f4bed01aeb1f636cd75e44d8ab20e293'
HEAD = 'c1d051b4ce51e2137d273a7d11231ef8af4281cc'
frozen = json.loads((Q / 'FROZEN.json').read_text(encoding='utf-8'))


def git(*args: str) -> bytes:
    return subprocess.check_output(['git', *args], cwd=W)


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)


def functions(node: ast.AST, prefix: str = '') -> dict[str, ast.AST]:
    result = {}
    for child in ast.iter_child_nodes(node):
        name = prefix
        if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            name = prefix + child.name
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                result[name] = child
            name += '.'
        result.update(functions(child, name))
    return result


def assignment_name(node: ast.AST) -> str | None:
    target = node.target if isinstance(node, ast.AnnAssign) else (
        node.targets[0] if isinstance(node, ast.Assign) and len(node.targets) == 1 else None
    )
    return target.id if isinstance(target, ast.Name) else None


allowed = {
    'src/trader/risk/paper_prepared.py': {
        'functions': {
            '_EntryPlanMetadata.check', '_complete_paper_entry_plan_metadata',
            '_claim_native_paper_entry', '_check_native_paper_entry',
            '_finish_native_paper_entry',
        },
        'new_functions': {
            '_entry_plan_originals_type', '_entry_plan_data_type',
            '_entry_plan_metadata_type', '_entry_loan_type',
        },
        'assignments': {'_ENTRY_CLAIMED', '_ENTRY_PLAN_METADATA_SURFACE', '_ENTRY_LOAN_SURFACE'},
        'new_assignments': {'_ENTRY_PLAN_ORIGINALS_SURFACE', '_ENTRY_PLAN_DATA_SURFACE'},
        'new_imports': set(),
    },
    'src/trader/sys/service/paper_plans.py': {
        'functions': {'_take_native_paper_entry_stage', '_check_native_paper_entry_stage'},
        'new_functions': {'_entry_stage_type'},
        'assignments': {'_ENTRY_STAGE_SURFACE'},
        'new_assignments': set(),
        'new_imports': {'_entry_plan_data_type'},
    },
    'src/trader/sys/service/paper_entry_publication.py': {
        'functions': {'NativePaperEntryPublication.__init__', 'NativePaperEntryPublication.commit_async'},
        'new_functions': {'_publication_owner_type'},
        'assignments': {'_PUBLICATION_SURFACE'},
        'new_assignments': {'_PUBLICATION_OWNER_SURFACE'},
        'new_imports': {'_prepared_capture'},
    },
}
facts = {}
for path, info in frozen['inputs'].items():
    before = git('show', BASE + ':' + path)
    after = git('show', HEAD + ':' + path)
    assert sha(after) == info['sha256'], path
    old = ast.parse(before.decode('utf-8'))
    new = ast.parse(after.decode('utf-8'))
    old_functions = functions(old)
    new_functions = functions(new)
    assert old_functions.keys() <= new_functions.keys(), path
    changed = {name for name, node in old_functions.items() if dump(node) != dump(new_functions[name])}
    if path in allowed:
        scope = allowed[path]
        assert changed == scope['functions'], (path, changed)
        original_assignments = {assignment_name(n): n for n in old.body if assignment_name(n)}

        class Inverse(ast.NodeTransformer):
            prefix = ''

            def visit_ClassDef(self, node: ast.ClassDef) -> ast.AST:
                previous = self.prefix
                self.prefix += node.name + '.'
                self.generic_visit(node)
                self.prefix = previous
                return node

            def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST | None:
                name = self.prefix + node.name
                if not self.prefix and node.name in scope['new_functions']:
                    return None
                if name in scope['functions']:
                    return copy.deepcopy(old_functions[name])
                return node

            visit_AsyncFunctionDef = visit_FunctionDef

            def visit_ImportFrom(self, node: ast.ImportFrom) -> ast.AST:
                node.names = [n for n in node.names if n.name not in scope['new_imports']]
                return node

            def visit_Assign(self, node: ast.Assign) -> ast.AST | None:
                name = assignment_name(node)
                if name in scope['new_assignments']:
                    return None
                if name in scope['assignments']:
                    return copy.deepcopy(original_assignments[name])
                return node

            visit_AnnAssign = visit_Assign

        inverse = Inverse().visit(copy.deepcopy(new))
        assert dump(inverse) == dump(old), ('whole-module inverse', path)
        facts[path] = {'whole_module_inverse_AST_exact': True, 'changed_functions': sorted(changed),
                       'other_old_function_count_exact': len(old_functions) - len(changed), 'sha256': sha(after)}
    elif path.endswith('test_native_paper_entry_publication.py'):
        assert not changed
        old_body = [dump(n) for n in old.body]
        retained = []
        for node in new.body:
            if isinstance(node, ast.ImportFrom) and node.module == '__future__':
                continue
            if isinstance(node, ast.ImportFrom) and any(n.name in {'paper_prepared', 'paper_entry_publication', 'paper_plans'} for n in node.names):
                continue
            if isinstance(node, ast.If) and isinstance(node.test, ast.Name) and node.test.id == 'TYPE_CHECKING':
                node = copy.deepcopy(node)
                node.body = [n for n in node.body if not (isinstance(n, ast.ImportFrom) and n.module in {'collections.abc', 'types'})]
            if len(retained) < len(old_body):
                retained.append(dump(node))
        assert retained == old_body, 'whole old test prefix inverse'
        facts[path] = {'whole_old_module_prefix_AST_exact_after_only_new_imports': True,
                       'all_old_functions_AST_exact': True, 'sha256': sha(after)}
    else:
        assert before == after, path
        facts[path] = {'byte_exact': True, 'sha256': sha(after)}

counts = {}
for path in [p for p in frozen['inputs'] if p.startswith('tests/')]:
    tree = ast.parse(git('show', HEAD + ':' + path).decode('utf-8'))
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or not node.name.startswith('test_'):
            continue
        count = 1
        for decorator in node.decorator_list:
            if isinstance(decorator, ast.Call) and isinstance(decorator.func, ast.Attribute) and decorator.func.attr == 'parametrize':
                names = ast.literal_eval(decorator.args[0])
                names = names.split(',') if isinstance(names, str) else names
                assert 'request' not in [n.strip() for n in names]
                count *= len(ast.literal_eval(decorator.args[1]))
        counts[path + '::' + node.name] = count
assert sum(counts.values()) == 31
pg = json.loads((Q / 'PG_RESULT.json').read_text(encoding='utf-8'))
log = Path(pg['log']).read_bytes()
assert sha(log) == pg['log_sha256']
assert pg['head'] == HEAD and pg['exit_code'] == 0
assert pg['clean_before_after'] and pg['all8_input_hashes_held']
assert b'PREGATE GREEN (static)' in log and b'171 affected paths' in log
current = git('rev-parse', 'HEAD').decode().strip()
current_diff = git('diff', '--name-only', HEAD, current).decode().splitlines()
assert set(current_diff) <= {'docs/HANDOFF.md'}, current_diff
assert not git('status', '--porcelain').strip()
for path in frozen['inputs']:
    assert git('show', current + ':' + path) == git('show', HEAD + ':' + path)
packet = {
    'grade': 'INDEPENDENT_SOURCE_AST_FIXED_DELTA_ONLY_NO_EXECUTION',
    'utc': datetime.now(timezone.utc).isoformat(), 'base': BASE, 'source_head': HEAD,
    'current_carrier': current, 'carrier_diff': current_diff, 'clean': True,
    'files': facts, 'literal_case_counts': counts, 'expected_cases': 31,
    'current_static': {'status': 'GREEN_STATIC171_CLEAN', 'receipt_sha256': sha((Q / 'PG_RESULT.json').read_bytes()), 'log_sha256': sha(log)},
    'native': 'ALL31_UNRUN', 'tests_imported_or_executed_by_reviewer': False,
}
(Q / 'RECON_FIXED_DELTA_INVERSE.json').write_text(json.dumps(packet, indent=2) + '\n', encoding='utf-8')
print(json.dumps({'path': str(Q / 'RECON_FIXED_DELTA_INVERSE.json'), 'sha256': sha((Q / 'RECON_FIXED_DELTA_INVERSE.json').read_bytes()), 'current_carrier': current, 'cases': sum(counts.values())}, indent=2))
