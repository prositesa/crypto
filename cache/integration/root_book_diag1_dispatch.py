from pathlib import Path
from datetime import UTC, datetime
import ast
import hashlib
import json
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
J = Q / 'native-paper-entry-preflight-v1/machine-journal-v1'
D = J / 'controlled-m78-v1/book-candle-diagnostic-v1'
LABEL = 'ROOT-BOOK-DIAG1-862-ARM'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()

def save(p, value):
    p.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8', newline='\n')

ready_path = D / 'DELIVERY_READY.json'
assert sha(ready_path) == '231b4a6aac4010a9d86a3acab67cb11435dd3bc1d69b4405626a69070186e093'
ready = json.loads(ready_path.read_text(encoding='utf-8'))
W = Path(ready['worktree'])
assert git(W, 'rev-parse', 'HEAD') == ready['carrier'] and not git(W, 'status', '--porcelain')
assert git(W, 'diff', '--name-only', ready['head'], ready['carrier']) == 'docs/HANDOFF.md'
for f, digest in ready['all9_source_inputs'].items():
    assert sha(W / f) == digest
pg = ready['pg']
assert pg['exit'] == 0 and pg['head'] == pg['after'] == ready['head'] and not pg['status']
assert sha(Path(pg['log'])) == pg['log_sha256']
assert len(ready['ordered_selectors']) == 1
selector = ready['ordered_selectors'][0]
f, name = selector.split('::', 1)
assert any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in ast.parse((W / f).read_text(encoding='utf-8')).body)
inverse = json.loads((D / 'WHOLE_MODULE_INVERSE.json').read_text(encoding='utf-8'))
assert inverse['whole_module_inverse_e2a'] and inverse['all_old8_other3_exact'] and inverse['all_product773_exact']
save(D / 'ROOT_REVIEW.json', {'grade': 'CLOSED0_SOURCE_ONLY_FAILED1_FIXED_COUNTERS_AND_EXACT_PEER_CLEANUP', 'source': ready['head'], 'carrier': ready['carrier'], 'review': 'Read exact entire delta: failure-only fixed M15/H1/H4 coverage, bounded8 book/peer state and100 control messages; original payload/quality predicate/deadline unchanged. Capture exact prior peers before start, stop actual Hub then abort/wait_closed/wait actual handler finished only NEW accepted peers on original server loop. Caller joins retained shielded future under functional cleanup budget. No GC/warning filter, arbitrary connection close, product change or cause/fixed cleanup claim.', 'pg': pg, 'limits': 'Only failed1 native; all8 uncollected excluded; measured frame/port result required before fixture/cleanup acceptance.'})
rp = R / '.cache/integration/receipts/ROOT-JOURNAL-MODEL6-DBE-ARM.json'
rec = json.loads(rp.read_text(encoding='utf-8'))
assert rec['exit'] == 1 and rec['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
raw = Path(rec['worktree']) / '.cache/linux-gate/ROOT-JOURNAL-MODEL6-DBE-ARM/run-0001/router-pytest-A.log'
copy = R / '.cache/integration/receipts/ROOT-JOURNAL-MODEL6-DBE-ARM.router.log'
copy.write_bytes(raw.read_bytes())
report = json.loads(next(s.removeprefix('LINUX-GATE-RESULT ') for s in raw.read_text(encoding='utf-8').splitlines() if s.startswith('LINUX-GATE-RESULT ')))
assert report['complete'] and report['steps']['pytest-A']['report']['outcomes'] == {'passed': 1} and report['steps']['pytest-A']['report']['exit_status'] == 2
save(J / 'ROOT_MODEL6_INTERRUPTED.json', {'grade': 'INTERRUPTED_AFTER_MEASURED_CPU_BOUND_RUN_ONE_PASS_NOT_WHOLE_ACCEPTANCE', 'receipt_sha256': sha(rp), 'raw_sha256': sha(copy), 'report': report, 'interruption': 'Root observed own run cwd/process13454 on trader-test uid1000, CPU99.9% at elapsed521s; sent SIGINT to that exact pytest PID, not Root/processgroup/RouterOS/product. Original runner returned faulthandler dump, structured exit2 and cleaned its run. This is intentional interrupted wholeRED, not asserted product failure or hung claim.', 'bounded_pass': 'Original first TX2 model1 actually PASS on dbe; remaining5 incomplete. No fresh6 qualification.', 'measured_stack': 'Original120s dump _codec_model/_codec_typed -> encode_financial/decode_financial -> risk_inputs._original_bytes -> native_paper_projection -> risk_ceilings.__post_init__. Compare already qualified Domain supplier before proposing any new optimization; no cause/input equivalence claim yet.'})
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line = f'ANSWER {stamp} TO UID/RECON/E11/CLAUDE/ROOT: MODEL6dbe wholeINTERRUPTED/CLEAN exit2 after541.83s, actualfirstTX2 model1PASS/remaining5 incomplete. ROOT_MODEL6_INTERRUPTED SHA{sha(J / "ROOT_MODEL6_INTERRUPTED.json")}; observedCPU99.9%521s/owncwd then gentleSIGINT exactuid1000pytest preservedoriginal120sfaulthandler andnormalrunnercleanup. No hung/productRED orwhole6claim. Actualstack typedfinancialcodec→nativeprojection→riskceilings; compare alreadyqualifiedDomain dependency before newoptimization. START ONLY {LABEL} failedMANUAL1 diagnostic onclean2d409/source862 now; ROOT_REVIEW SHA{sha(D / "ROOT_REVIEW.json")}, original9hashes/currentPGGREEN/inverse held. OriginalpeerDATA unchanged, fixed criticalframe/book/subscription/peerports plusactualNEWpeer abort+wait_closed cleanup;8uncollectedexcluded/no cause/socketfixedclaim. UID economic SOURCE claim9ff onisolatedcodex/p5-paper-economic-operation frome2a, threeproductfiles only/noRuntimepool/originalSENTissuer+sameFULL/physicalcancelcustody; E11 rawpriceABI joinsdirectly. Recon newrealclockpeer helperccd staticGREEN/currentPGpending. Sync8476terminalLOCKHELD/nooverride; earlier65084success retained notallpathcomplete. Full5/6/default/SI9/gates/merge/deploy/finalacceptanceOPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
lines = new.splitlines()
for i, line in enumerate(lines):
    if line.startswith('| Native PAPER actual admission and actor |'):
        lines[i] = '| Native PAPER actual admission and actor | UIDcontrolledfixture+economic / Rootnative+inputs / win-naji; PR164 | PureMODEL6dbe wholeINTERRUPTED/CLEAN541.83s, actualTX2model1PASS/5incomplete; typedfinancialcodec CPUstack captured, accepted dependency comparison pending. FailedMANUAL1 fixedcounter+newpeer cleanup diagnostic862/2d409 PG GREEN nativeSTARTING;8uncollected/service8unrun. Economic3-file leafclaimed9ff separateW/sourcecoding, noRuntime queue. ActualENTRY/economics/ACK-fill/reopen/default/gates/phase OPEN. |'
assert h.read_text(encoding='utf-8') == old
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Preserve measured model interruption and qualify exact peer diagnostic'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), LABEL, 'router-pytest', '--leg', 'A', '--label', LABEL, '--', '-x', selector], cwd=R, check=True)
