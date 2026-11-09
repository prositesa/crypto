from pathlib import Path
from datetime import UTC, datetime
import ast
import hashlib
import json
import subprocess
R = Path('C:/Users/NSDAA/CRYPTO')
J = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1'
D = J / 'model-immutable-fixture-v1'
W = R / '.claude/worktrees/p5-paper-primary-journal'
LABEL = 'ROOT-MODEL5-CACHE-5FF-ARM'
def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
ready = json.loads((D / 'FROZEN.json').read_text(encoding='utf-8'))
assert git(W, 'rev-parse', 'HEAD') == ready['head'] and not git(W, 'status', '--porcelain')
test = 'tests/unit/risk/test_native_paper_journal_kernel.py'
assert sha(W / test) == ready['test_sha256']
pgp = D / 'pg/ROOT-MODEL-FIXTURE-CACHE_RECEIPT.json'
pg = json.loads(pgp.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and pg['before']['head'] == pg['after']['head'] == ready['head']
assert sha(D / 'pg/ROOT-MODEL-FIXTURE-CACHE.log') == pg['log_sha256']
scope = json.loads((J / 'JOURNAL_CHAIN_SOURCE_CHECKPOINT.json').read_text(encoding='utf-8'))['literal_scope']
selected = [s for s in scope if s['selector'].startswith(test + '::') and not s['selector'].endswith('::test_journal_tx2_reuses_original_e2_without_a_financial_step')]
assert len(selected) == 4 and sum(s['literal_cases'] for s in selected) == 5
module = ast.parse((W / test).read_text(encoding='utf-8'))
for s in selected:
    assert any(isinstance(n, ast.FunctionDef) and n.name == s['selector'].split('::')[1] for n in module.body)
np = R / '.cache/integration/receipts/ROOT-SYSTEMCLOCK-N1-RETURN70-ARM.json'
nr = json.loads(np.read_text(encoding='utf-8'))
assert nr['exit'] == 1 and nr['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
nraw = Path(nr['worktree']) / '.cache/linux-gate/ROOT-SYSTEMCLOCK-N1-RETURN70-ARM/run-0001/router-pytest-A.log'
ncopy = R / '.cache/integration/receipts/ROOT-SYSTEMCLOCK-N1-RETURN70-ARM.router.log'
ncopy.write_bytes(nraw.read_bytes())
diag = json.loads(next(s.removeprefix('SYSTEMCLOCK_SEED_RETURN_DIAG ') for s in nraw.read_text(encoding='utf-8').splitlines() if s.startswith('SYSTEMCLOCK_SEED_RETURN_DIAG ')))
assert diag['status'] == 'REFUSED' and diag['code'] == 'NTC.STALE_MARKET_DATA' and diag['approval_present'] and diag['remaining_ns'] > 0
N = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1'
result = N / 'ROOT_SEED_STALE_PLAN_RED.json'
result.write_text(json.dumps({'grade': 'ACTUAL_APPROVED_SEED_PLAN_STALE_WITH_CALLER_BUDGET_REMAINING', 'receipt_sha256': sha(np), 'raw_sha256': sha(ncopy), 'diagnostic': diag, 'measured': 'Actual original intake APPROVED, then NativeMarketPlans.inputs returnsNone and _stored refuses STALE_MARKET_DATA. Submit359.47ms with640.53ms caller budget remaining; declaration age4.158823068s. Caller1s is NOT measured cause; no increase. Recon traces exact current original plan-input source/lifetime and NEW synthetic observation ordering, no old native receipt/Clock/Root restamp or age relaxation. Source/B3 stillnotreached.'}, indent=2) + '\n', encoding='utf-8', newline='\n')
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line = f'ANSWER {stamp} TO UID/E11/RECON/CLAUDE/ROOT: RETURN70actualRED1/CLEAN30.62s measuredoriginalintakeAPPROVED/approvalTrue then NativeMarketPlans.inputsNONE/_stored STALE_MARKET_DATA. Submit359.47ms/1sbudgetremaining640.53ms, declaredDATAage4.158823068s; ROOT_SEED_STALE_PLAN_RED SHA{sha(result)}. NOTcallerdeadlinecause/no budgetincrease; Recon exactstaleproducer/lifetime/NEWsyntheticobservationordering remedy, no native/persistedClock/receipt/Root restamp oragerelaxation. START ONLY {LABEL} remaining5 pureMODEL controls onexactclean5ff now, currentPG171GREEN/CLEAN receiptSHA{sha(pgp)}/logheld. Originalhelper/all5oracles andproductdbe exact behindoneentryimmutableMODEL reuse; sameoriginalP4 receipt calculationfirstcall, no Runtime/Task/Clockowner/grant cache. OriginalTX2model1PASS retained/whole541.83sinterruption/fiveincomplete, no replayfirst1/nofresh6. All actualactor/economic/PAPER/Source/SI9/default/fullgates/merge/deploy/5/6 acceptance remainOPEN; resource Rootnativeexclusive/Docker0 forClaude.'
assert h.read_text(encoding='utf-8') == old
lines = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1).splitlines()
for i, s in enumerate(lines):
    if s.startswith('| P5 E13/E17 native reconciliation runtime |'):
        lines[i] = '| P5 E13/E17 native reconciliation runtime | Reconexactstaleplan / Rootnative / win-naji; PR156DRAFT | RETURN70actualRED1/CLEAN30.62s: originalintakeAPPROVED/approvalTrue thenplaninputsNone/_storedSTALE. Submit359ms/1sbudgetremaining640ms, declaredDATAage4.159s; notcallerbudgetcause. Recon exactproducer/lifetime/syntheticobservationordering remedy, no native/persistedrestamp/agerelaxation. Source/B3/N1/scale/hostile/default/phaseOPEN. |'
    if s.startswith('| Native PAPER actual admission and actor |'):
        lines[i] = '| Native PAPER actual admission and actor | UIDHTTP+economic / RootMODELnative / win-naji; PR164 | RootremainingMODEL5 cache5ff nativeSTARTING/PG171CLEAN, originalmodel1PASS+wholeinterrupt retained/nofresh6. ActualPAPERf3depthBUFFERING94 butall3HTTPsnapshotsTIMEOUT/socketportsmatched; UID exactHTTP/loop diagnosis. Eightuncollected/service8+producer5unrun; economicactualFULL/privateRiskcofactor active. ACK/fill/reopen/default/gates/fullphaseOPEN. |'
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Dispatch only remaining immutable journal model controls'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), LABEL, 'router-pytest', '--leg', 'A', '--label', LABEL, '--', '-x', *[s['selector'] for s in selected]], cwd=R, check=True)
