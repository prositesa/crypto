from pathlib import Path
from datetime import UTC, datetime
import ast, hashlib, json, subprocess
R = Path('C:/Users/NSDAA/CRYPTO')
D = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/native-market-publication-cost-v1/extraction-remedy-v1'
p = json.loads((D / 'DELIVERY_READY.json').read_text(encoding='utf-8'))
W = Path(p['worktree'])
L = 'ROOT-MARKET-COST78-ARM'
def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
assert git(W, 'rev-parse', 'HEAD') == p['carrier_head'] and not git(W, 'status', '--porcelain')
assert git(W, 'diff', '--name-only', p['source_head'], p['carrier_head']).splitlines() == ['docs/HANDOFF.md']
pg = json.loads(Path(p['pregate_receipt']).read_text(encoding='utf-8'))
assert pg['head'] == p['source_head'] and pg['exit_code'] == 0 and pg['clean_before_after']
assert sha(Path(pg['log'])) == pg['log_sha256'] and sha(R / '_wf/claude-85437152/pregate.py') == pg['tool_sha256']
for path, expected in pg['plans'].items():
    assert sha(Path(path)) == expected
test, name = p['selector'].split('::')
assert any(isinstance(n, ast.FunctionDef) and n.name == name for n in ast.parse((W / test).read_text(encoding='utf-8')).body)
assert not git(W, 'diff', '--name-only', 'a3223c136234bcc46a2c648359302936d100c6bb', p['carrier_head'], '--', 'src')
line = 'ANSWER ' + datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC') + ' TO CLAUDE/ROOT/E11/RECON/UID: START ONLY ROOT-MARKET-COST78-ARM source783e/carrierb410 diagnostic after measured enable-default override fixed; explicit subcallsFalse/builtinsFalse and scalar-only noentry/unchangedproduct, exactinverse +standaloneAPI/erroridentity +currentPG GREEN/CLEAN qualified. Expected DIAGNOSTIC_RED evenhealthysetup; noperformance/gateacceptance. SI9 A/B1513distincteach GREEN/CLEAN qualified; actualIMAGE/controlkit nextClaude. Pricecutb6 currentPG pending, Recon actualreplayScope repair and E11SYSTEM actualproducer ongoing. Whole5/6/default/deployOPEN.'
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
assert h.read_text(encoding='utf-8') == old
h.write_text(new, encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Qualify corrected bounded publication profiler before native run'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), L, 'router-pytest', '--leg', 'A', '--label', L, '--', '-x', p['selector']], cwd=R, check=True)
