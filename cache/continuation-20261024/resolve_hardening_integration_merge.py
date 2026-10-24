from pathlib import Path
import ast
import json
import re
import subprocess

root = Path('C:/Users/NSDAA/CRYPTO')
tree = root / '.claude/worktrees/codex-phase4-integration'
path = tree / 'docs/HANDOFF.md'
text = path.read_text(encoding='utf-8')
blocks = re.findall(r'^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n', text, re.M | re.S)
assert len(blocks) == 4
assert '1007' in blocks[0][0] and '1007' not in blocks[0][1]
assert all(not right.strip() for _, right in blocks[1:])
text = re.sub(r'^<<<<<<< [^\n]*\n(.*?)^=======\n(.*?)^>>>>>>> [^\n]*\n', lambda m: m[1], text, flags=re.M | re.S)
assert not any(x in text for x in ('<<<<<<< ', '\n=======\n', '>>>>>>> '))
path.write_text(text, encoding='utf-8', newline='\n')
money = (tree / 'src/trader_domain/risk_money.py').read_text(encoding='utf-8')
source = ast.parse(money)
nodes = {n.name: n for n in source.body if isinstance(n, ast.FunctionDef)}
kernel = nodes['opening_cost']
outer = nodes['cost_to_open']
assert len(outer.body) == 2 and isinstance(outer.body[1], ast.Return)
call = outer.body[1].value
assert isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == '_up'
assert isinstance(call.args[0], ast.Call) and call.args[0].func.id == 'opening_cost'
assert 'KRAKEN_PF' in ast.get_docstring(outer)
assert 'the venue plans give none' in ast.get_source_segment(money, kernel)
receipt = {'status': 'FOUR_BRANCHES_ASSEMBLED_BEFORE_NEW_REFUSAL_FIX',
           'handoff_conflicts': 4, 'newer_summary_preserved': True,
           'all_additive_claims_preserved': True, 'cost_kernel_git_merge_kept_raw_fraction': True,
           'outer_rounding_once': True, 'kraken_no_cost_row_wording_preserved': True,
           'main_merged': False}
(root / '.cache/continuation-20261024/integration-merge-resolution.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
print(json.dumps(receipt))
