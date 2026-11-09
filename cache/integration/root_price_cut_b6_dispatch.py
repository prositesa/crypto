from pathlib import Path
from datetime import UTC, datetime
import ast, hashlib, json, subprocess
R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-contract-price'
D = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/funding-cut-clause-v1'
H = 'b6ea3feef96f621a57954638b4425c0fb3f01686'
L = 'ROOT-PRICE-CUT-B6-ARM'
selector = 'tests/unit/service/test_native_paper_contract_prices.py::test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage'
def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
assert git(W, 'rev-parse', 'HEAD') == H and not git(W, 'status', '--porcelain')
pg = json.loads((D / 'root-pg/ROOT-PRICE-CUT-B6_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head'] == H
assert sha(D / 'root-pg/ROOT-PRICE-CUT-B6.log') == pg['log_sha256']
assert git(W, 'diff', '--name-only', 'e70566e560ab62d8047962335d233bf272312a19', H, '--', 'src', selector.split('::')[0]) == ''
test, name = selector.split('::')
assert any(isinstance(n, ast.FunctionDef) and n.name == name for n in ast.parse((W / test).read_text(encoding='utf-8')).body)
line = 'ANSWER ' + datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC') + ' TO CLAUDE/ROOT/UID/E11/RECON: START ONLY ROOT-PRICE-CUT-B6-ARM originalfailedprice1/currentPG171GREEN/CLEAN/static+standaloneLINE3paths qualified; existingdiagnostic onlyactualFunding.validate finalORbranch, allproduct+wholepricecase exacte705. Nocause/guard/agewaiver/forecastrecapture; priorRED retained and7uncollected/socketdebtopen. ClaudeSI9 A/B1513 boundedGREEN currentactualIMAGE/init prep; Recon actualreplayScope productfix+causaltests andE11SYSTEMcoordinator/actor/ledger continue. Publicationprofile78 resultstoredseparately; full5/6/default/release/deployOPEN.'
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
assert h.read_text(encoding='utf-8') == old
h.write_text(new, encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Qualify exact funding-cut diagnostic and retry failed price subject'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), L, 'router-pytest', '--leg', 'A', '--label', L, '--', '-x', selector], cwd=R, check=True)
