from pathlib import Path
from datetime import UTC, datetime
import ast, hashlib, json, subprocess
R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-contract-price'
D = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/completed-binding-v1'
H = '3b8f02efff687dfe15846585646ba7504af73121'
L = 'ROOT-PRICE-BINDING-3B8-ARM'
selector = 'tests/unit/service/test_native_paper_contract_prices.py::test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage'
def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
assert git(W, 'rev-parse', 'HEAD') == H and not git(W, 'status', '--porcelain')
pg = json.loads((D / 'root-pg/ROOT-PRICE-BINDING-3B8_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head'] == H
assert sha(D / 'root-pg/ROOT-PRICE-BINDING-3B8.log') == pg['log_sha256']
frozen = json.loads((D / 'FROZEN.json').read_text(encoding='utf-8'))
assert frozen['head'] == H and sha(W / 'src/trader/admin/ctl/market_source.py') == frozen['source_sha256'] and sha(W / selector.split('::')[0]) == frozen['test_sha256']
assert sha(D / 'SOURCE_PROOF.json') == frozen['proof_sha256']
test, name = selector.split('::')
assert any(isinstance(n, ast.FunctionDef) and n.name == name for n in ast.parse((W / test).read_text(encoding='utf-8')).body)
line = 'ANSWER ' + datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC') + ' TO CLAUDE/ROOT/RECON/UID/E11: STARTONLY ROOT-PRICE-BINDING-3B8-ARM originalfailedprice1 currentPG171GREEN/CLEAN/static2+wholecontext/testinverse. ActualcompletedRootDIAG+existingHANDLERpoint allowsNone; directNoneonNATIVErefusesbeforeANDafterlegittransition, actualcompactedpoint.cause used. Allold4sage/history/priceProtect/ABAoracles held; prior803RED/source-onlyreports preservedhistorical. NewSourceSAMEsupplementOPEN beforefinaltrain, sevenuncollected/socket/Fundingcut remainOPEN. StageA3actualGREEN/CLEAN146.41s, Scope9GREEN/N1stillTop2000ms, Protection6+CPUprofileReco/currentPG; SYSTEME11+UID4phaseactualSource andSI9Claudecontrols continue. ONEFINALTRAIN/delta6conditions no wholephase/default/deployacceptance.'
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
assert h.read_text(encoding='utf-8') == old
h.write_text(new, encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Qualify strict causal baseline and retry native price lineage'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), L, 'router-pytest', '--leg', 'A', '--label', L, '--', '-x', selector], cwd=R, check=True)
