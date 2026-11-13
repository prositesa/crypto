from pathlib import Path
import ast
import hashlib
import json

R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p6-current-status-startup'
E = R / '.cache/p6-full-closure/canary-schedule-20261113/startup-vertical-source-lease-v1/root-startup-formal54-v1/failed23-fixture-repair-v1'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
preparation = json.loads((E / 'PREPARATION.json').read_text(encoding='utf-8'))
initial = preparation['after']
assert {rel: sha((W / rel).read_bytes()) for rel in initial} == initial
static = json.loads((E / 'static-001/RESULT.json').read_text(encoding='utf-8'))
assert static['checks']['ruff']['exit'] == 1
assert static['checks']['format']['exit'] == static['checks']['mypy']['exit'] == 0
assert 'Found 1 error.' in static['checks']['ruff']['output']
rel = 'tests/unit/service/test_brain_context_startup_recovery.py'
raw = (W / rel).read_bytes()
text = raw.decode('utf-8')
added = ('from tests.unit.service.test_brain_account_status import (\n'
         '    status_files as status_files,  # noqa: PLC0414 -- Explicit opt-in pytest fixture re-export.\n'
         ')\n')
anchor = 'from tests.unit.service.test_brain_installation_factory import Log, _hello\n'
assert text.count(added) == text.count(anchor) == 1
new = text.replace(added, '', 1).replace(anchor, added + anchor, 1)
before_tree, after_tree = ast.parse(text), ast.parse(new)
old_imports = sorted(ast.dump(n, include_attributes=False) for n in before_tree.body if isinstance(n, (ast.Import, ast.ImportFrom)))
new_imports = sorted(ast.dump(n, include_attributes=False) for n in after_tree.body if isinstance(n, (ast.Import, ast.ImportFrom)))
assert old_imports == new_imports
assert [ast.dump(n, include_attributes=False) for n in before_tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))] == [ast.dump(n, include_attributes=False) for n in after_tree.body if not isinstance(n, (ast.Import, ast.ImportFrom))]
(E / 'REFINEMENT_001_BEFORE_RECOVERY.py').write_bytes(raw)
assert (W / rel).read_bytes() == raw
(W / rel).write_bytes(new.encode('utf-8'))
final = {name: sha((W / name).read_bytes()) for name in initial}
assert {name: sha((W / name).read_bytes()) for name in preparation['dependencies']} == preparation['dependencies']
record = {'before': initial, 'after': final, 'only_new_import_placement': rel, 'imports_multiset_AST_and_all_nonimport_AST_held': True, 'static001_preserved': sha((E / 'static-001/RESULT.json').read_bytes()), 'no_business_or_guard_change': True}
(E / 'REFINEMENT_001.json').write_text(json.dumps(record, indent=2) + '\n', encoding='utf-8', newline='\n')
workflow = R / '_wf/codex-01a187fc/static_formal54_failed23_fixture_source4_20261114.py'
v2 = workflow.read_text(encoding='utf-8')
assert v2.count("sources = preparation['after']") == 1
v2 = v2.replace("sources = preparation['after']", "sources = json.loads((E / 'REFINEMENT_001.json').read_text(encoding='utf-8'))['after']", 1)
assert v2.count("out = E / 'static-001'") == 1
v2 = v2.replace("out = E / 'static-001'", "out = E / 'static-002'", 1)
target = workflow.with_name('static_formal54_failed23_fixture_source4_v2_20261114.py')
assert not target.exists()
target.write_text(v2, encoding='utf-8', newline='\n')
print(json.dumps({'sources': final, 'refinement_sha256': sha((E / 'REFINEMENT_001.json').read_bytes()), 'old_static_preserved': record['static001_preserved']}, indent=2))
