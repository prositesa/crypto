import ast
import hashlib
import json
from pathlib import Path
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-query-publication')
q = Path(__file__).parent
machine = (root / 'src/trader_domain/exec_machine.py').read_text(encoding='utf-8')
tree = ast.parse(machine)
record = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == 'OrderRecord')
fields = [n.target.id for n in record.body if isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name)]
assert 'average_price' not in fields
assert 'average_price' not in machine
old = subprocess.check_output(['git', '-C', str(root), 'show', 'facd48c5d:src/trader/execution/oms.py']).decode('utf-8')
old_tree = ast.parse(old)
row = next(n for n in old_tree.body if isinstance(n, ast.FunctionDef) and n.name == '_query_order_row')
assert any(isinstance(n, ast.Attribute) and n.attr == 'average_price' for n in ast.walk(row))
assert 'SELECTED_QUERY_EVIDENCE_CHANGED' not in old
new = (root / 'src/trader/execution/oms.py').read_text(encoding='utf-8')
assert 'compared = compare(local, read, policy, order_evidence=selected)' in new
assert '(change.before, change.after, change.evidence) for change in orders' in new
proof = {'kind': 'SOURCE_TRACE_NOT_NATIVE_MEASUREMENT',
         'historical_source': 'facd48c5de2951c92dd6a4a835c0df3ad2056482',
         'original_order_record_fields': fields,
         'original_exec_machine_uses_average_price': False,
         'original_oms_query_sql_copies_average_price': True,
         'finding': 'Reduced after-state equality cannot bind all original selected QUERY evidence. Average-price-only alteration can leave the whole original machine transition unchanged while affecting durable SQL.',
         'remedy': 'Original compare sink full selected before/after/evidence tuple equality and exact verdicts, before native mutation; no selector copy or average-price-only special case.',
         'new_control': 'test_same_after_with_changed_query_average_price_refuses_before_any_native_effect',
         'new_control_status': 'AUTHORED_UNRUN',
         'old17': 'UNRUN; old caller not released',
         'original_machine_sha256': hashlib.sha256(machine.encode()).hexdigest()}
(q / 'FULL_EVIDENCE_SOURCE_FINDING_AND_REMEDY.json').write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print('Original DATA/source frontier confirmed; new native negative remains UNRUN')
