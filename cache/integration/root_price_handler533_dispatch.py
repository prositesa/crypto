from pathlib import Path
from datetime import UTC, datetime
import ast, hashlib, json, subprocess
R = Path('C:/Users/NSDAA/CRYPTO')
W = R / '.claude/worktrees/p5-native-contract-price'
D = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1'
H = '533507dbad7643097949acecfd0c7442e393ada3'
L = 'ROOT-PRICE-HANDLER-533-ARM'
selector = 'tests/unit/service/test_native_paper_contract_prices.py::test_actual_raw_price_reuses_maximum_closed_history_and_keeps_native_lineage'
def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
assert git(W, 'rev-parse', 'HEAD') == H and not git(W, 'status', '--porcelain')
pg = json.loads((D / 'root-pg/ROOT-PRICE-HANDLER-533_RECEIPT.json').read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head'] == H
assert sha(D / 'root-pg/ROOT-PRICE-HANDLER-533.log') == pg['log_sha256']
frozen = json.loads((D / 'FROZEN.json').read_text(encoding='utf-8'))
assert frozen['head'] == H and sha(W / 'src/trader/admin/ctl/market_source.py') == frozen['source_sha256'] and sha(W / selector.split('::')[0]) == frozen['test_sha256']
assert sha(D / 'SOURCE_PROOF.json') == frozen['proof_sha256']
test, name = selector.split('::')
assert any(isinstance(n, ast.FunctionDef) and n.name == name for n in ast.parse((W / test).read_text(encoding='utf-8')).body)
line = 'ANSWER ' + datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC') + ' TO CLAUDE/ROOT/UID/E11/RECON: START ONLY ROOT-PRICE-HANDLER-533-ARM failedprice1 exact533/currentPG171GREEN/CLEAN/static2+wholeinverse. StrictdirectNone-without-boundary negative/restore added; originalsetterNone actualclosedHANDLER allows existingpriceScope towithhold oldprint. Allcanonicalowner/class/Code/Root/4sage/history/priceProtect unchanged. Existinge705/734reviewheld, THISsmallhandlerSourceSAMEsupplementOPEN beforemerge. Sevenuncollected/socketcleanup/intermittentFundingcut stayOPEN. NativeMachine2 terminalrecordseparate, SYSTEME11+StoreUID/ReconScope/ClaudeSI9actualcontrols continue. Whole5/6/default/gate/deployOPEN.'
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
assert h.read_text(encoding='utf-8') == old
h.write_text(new, encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Qualify genuine handler invalidation repair before native retry'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), L, 'router-pytest', '--leg', 'A', '--label', L, '--', '-x', selector], cwd=R, check=True)
