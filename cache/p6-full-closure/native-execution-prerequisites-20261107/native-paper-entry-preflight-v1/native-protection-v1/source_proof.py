"""Explicit-path, static-only ownership/inverse proof. No product import."""
from __future__ import annotations

import ast
import copy
import hashlib
import json
import subprocess
from pathlib import Path

W = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-paper-protection')
E = Path(__file__).parent
BASE = '04e44aca2cf5d8800bfcb067523dabd0cea14058'
VENUE = 'src/trader/adapters/paper/venue.py'

def git(*args: str) -> bytes:
    return subprocess.run(['git', *args], cwd=W, check=True, capture_output=True).stdout

def dump(node: ast.AST) -> str:
    return ast.dump(node, include_attributes=False)

def main() -> None:
    integration = json.loads((E/'INTEGRATION_WIP.json').read_text(encoding='utf-8'))
    held = {}
    for path, row in integration['files'].items():
        original = git('show', f'{BASE}:{path}')
        actual = (W/path).read_bytes()
        # Git text can have checkout line endings; source bytes must otherwise match.
        assert actual.replace(b'\r\n', b'\n') == original.replace(b'\r\n', b'\n'), path
        proposed = (E/'integration-shadows'/path).read_bytes()
        assert hashlib.sha256(proposed).hexdigest() == row['proposed_sha256'], path
        ast.parse(proposed, filename=path)
        held[path] = {'physical_unchanged': True, 'proposed_sha256': row['proposed_sha256']}
    before = ast.parse(git('show', f'{BASE}:{VENUE}'))
    current = ast.parse((W/VENUE).read_text(encoding='utf-8'))
    inverse = copy.deepcopy(current)
    inverse.body = [n for n in inverse.body if not (isinstance(n, ast.ImportFrom) and n.module == 'trader_domain.guard_wire')]
    old_class = next(n for n in before.body if isinstance(n, ast.ClassDef) and n.name == 'PaperVenue')
    new_class = next(n for n in inverse.body if isinstance(n, ast.ClassDef) and n.name == 'PaperVenue')
    old = {n.name:n for n in old_class.body if isinstance(n,(ast.FunctionDef, ast.AsyncFunctionDef))}
    new = {n.name:n for n in new_class.body if isinstance(n,(ast.FunctionDef, ast.AsyncFunctionDef))}
    changed = {name for name in old if dump(old[name]) != dump(new[name])}
    assert changed == {'_write','submit_order','submit_algo','cancel_order','cancel_algo'}, changed
    # Remove only new prefix branches; the complete old paths are retained.
    del new['submit_order'].body[1]
    del new['submit_algo'].body[:2]
    for name in ('cancel_order','cancel_algo'):
        del new[name].body[1:3]
    outer = next(n for n in ast.walk(new['_write']) if isinstance(n,ast.If) and any(isinstance(x,ast.If) and any(isinstance(c,ast.Constant) and c.value=='protection_in_task' for c in ast.walk(x.test)) for x in n.body))
    changed_branch = next(n for n in outer.body if isinstance(n,ast.If) and any(isinstance(c,ast.Constant) and c.value=='protection_in_task' for c in ast.walk(n.test)))
    at = outer.body.index(changed_branch)
    outer.body[at:at+1] = changed_branch.orelse
    assert dump(inverse) == dump(before), 'Original venue inverse changed'
    test = W/'tests/unit/service/test_native_paper_protection.py'
    tree = ast.parse(test.read_text(encoding='utf-8'))
    selectors, counts = [], []
    for node in tree.body:
        if not isinstance(node,ast.FunctionDef) or not node.name.startswith('test_'):
            continue
        selectors.append(node.name)
        count = 1
        for decorator in node.decorator_list:
            if isinstance(decorator,ast.Call) and isinstance(decorator.func,ast.Attribute) and decorator.func.attr == 'parametrize':
                literal = ast.literal_eval(decorator.args[0])
                assert 'request' not in [x.strip() for x in literal.split(',')]
                count *= len(ast.literal_eval(decorator.args[1]))
        counts.append(count)
    assert sum(counts)==21, counts
    original_tests = ast.parse(git('show', '8ba16f241c27131a38611abfebe32203955d3132:tests/unit/service/test_native_paper_protection.py'))
    definitions = {n.name:n for n in tree.body if isinstance(n, ast.FunctionDef)}
    for node in original_tests.body:
        if isinstance(node, ast.FunctionDef):
            assert dump(node) == dump(definitions[node.name]), node.name
    helper = ast.parse((W/'src/trader/store/repos/paper_protection.py').read_text(encoding='utf-8'))
    assert not any(isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in {'sorted', 'heapify'} for n in ast.walk(helper))
    for node in ast.walk(helper):
        if not isinstance(node, ast.comprehension):
            continue
        observed = ast.unparse(node.iter)
        if observed in {"(trade_id, digest, image)", "fields - {'event_ordinal', 'previous_cover_sha256'}", "fields - {'transition_audit_sequence'}"}:
            continue  # Closed three-cell/closed schema field checks, no history growth.
        assert 'read_items(writer,' in observed or 'ordered_keys(writer,' in observed, observed
    # Protected NAME metadata only; never form its filesystem Path.
    oid = git('rev-parse', f'{BASE}:deploy/router/bootstrap.toml').decode().strip()
    assert oid == '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
    proof = {'base':BASE,'qualification':'STATIC_ONLY_RUNTIME_UNRUN',
             'leased_physical_files':held,'venue_inverse_ast_exact':True,
             'changed_venue_functions':sorted(changed), 'literal_selectors':selectors,
             'literal_cases':sum(counts), 'all_8ba_original_tests_held':True, 'new_history_comprehensions_budgeted':True, 'no_whole_sorted_or_heapify':True, 'protected_metadata_oid':oid,
             'integration_patch_sha256':hashlib.sha256((E/'integration.patch').read_bytes()).hexdigest()}
    (E/'SOURCE_PROOF.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(proof,indent=2))

if __name__=='__main__':
    main()
