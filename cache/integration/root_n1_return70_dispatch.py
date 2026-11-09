from pathlib import Path
from datetime import UTC, datetime
import ast
import hashlib
import json
import subprocess
R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
J = Q / 'native-paper-entry-preflight-v1/machine-journal-v1'
N = Q / 'native-position-absence-preflight-v1/physical-pass-publisher-v1/system-v2-source-consumer-v1'
D = N / 'systemclock-seed-return-v1'
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
HEAD = '70ea9fcea6cc73375f90ba51a336923da6a2d582'
LABEL = 'ROOT-SYSTEMCLOCK-N1-RETURN70-ARM'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
def save(p, data):
    p.write_text(json.dumps(data, indent=2) + '\n', encoding='utf-8', newline='\n')
assert git(W, 'rev-parse', 'HEAD') == HEAD and not git(W, 'status', '--porcelain')
test = 'tests/unit/service/test_native_system_history_real_clock.py'
assert sha(W / test) == '78c65b622f57a2cfc28e166cb0555256e90cff696018ea9549fe44b18d0165dc'
pgp = D / 'pg/PG_RECEIPT.json'
assert sha(pgp) == 'e384d89b1c8c47f31b89248b578a276a17010444bc74cc0600cafa3e6ed3a3f6'
pg = json.loads(pgp.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity_exact'] and pg['before'] == pg['after'] and pg['before']['head'] == HEAD
assert sha(D / 'SOURCE_INVERSE.json') == '39ee43d45aeb042a409d25f42317e272369c613dbd8e7011befbed97d2169c07'
name = 'test_actual_system_clock_source_adopts_prior_and_current_system_fills_once'
assert any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in ast.parse((W / test).read_text(encoding='utf-8')).body)
save(D / 'ROOT_REVIEW.json', {'grade': 'CLOSED0_SOURCE_ONLY_ORIGINAL_SEED_RETURN_DIAGNOSTIC', 'head': HEAD, 'review': 'Read complete delta: four original local PY_RETURN sites, cap16, actual returned report/intake closedcodes cap32 and actual mono/UTC/pure RepositoryClock readings only on missing original writePY_START. Original pytest.raises and reached assertion remain; finally unregisters all local/return/start events and releases actual monitoring tool. No locals/payload/identity/SQL/sample refresh. Same original1s functional seed delta,3s/30s, entire actual N1function/all116asserts retained. CurrentPG160GREEN/CLEAN exact. Diagnostic has narrow temporary PT012 annotation; remove instrumentation/annotation with measured cause remedy when no longer needed.', 'limits': 'Cause unknown; do not infer deadline or Source/B3 pass. Rule4 exact applicability recorded ec674 but seed budget unchanged until actual result.'})
rp = R / '.cache/integration/receipts/ROOT-MANUAL-PEER1-F3F-ARM.json'
rec = json.loads(rp.read_text(encoding='utf-8'))
assert rec['exit'] == 1 and rec['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
raw = R / '.cache/integration/receipts/ROOT-MANUAL-PEER1-F3F-ARM.router.log'
report = json.loads(next(s.removeprefix('LINUX-GATE-RESULT ') for s in raw.read_text(encoding='utf-8').splitlines() if s.startswith('LINUX-GATE-RESULT ')))
assert report['complete'] and report['steps']['pytest-A']['report']['outcomes'] == {'error': 1, 'failed': 1}
save(J / 'controlled-m78-v1/ROOT_F3_HTTP_TIMEOUT_RED.json', {'grade': 'ACTUAL_DEPTH_FRAMES_ARRIVE_HTTP_ALL_SNAPSHOTS_TIMEOUT', 'receipt_sha256': sha(rp), 'raw_sha256': sha(raw), 'report': report, 'measured': 'Book BUFFERING94events proves fixed depth peer delivers. Native history/quality still refused; snapshot3 all TIMEOUT/loaded0, accepted historyframes0, HTTP callbackentries3; actual HTTPorigin44435 matches all socket warning remoteports, newWS39961 does not. Httpx2Transport inflight2/holders0 at failure. No HTTP lifecycle cause inferred; UID owns exact actual client/server/loop/cancel trace before product cofactor. Original FakeExchange route executes outside lock and closes HTTP response correctly by source.'})
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line = f'ANSWER {stamp} TO UID/RECON/E11/CLAUDE/ROOT: F3failedMANUAL1 actualcallFAIL+teardownERROR/CLEAN step136.7s, ROOT_F3_HTTP_TIMEOUT_RED SHA{sha(J / "controlled-m78-v1/ROOT_F3_HTTP_TIMEOUT_RED.json")}. Actualdepthpeerprogress BOOKBUFFERING94 (wasEMPTY0), snapshots3allTIMEOUT/loaded0/historyaccepted0; actualHTTPorigin44435 matchesallwarningports, newWS39961doesnot; Httpx2Transport inflight2/holders0. No guessedclient/serverleakcause orqualitywaiver; UID owns exactHTTP/loop/cancel diagnostic, controlledfrozenrelease/no productcofactoruntilproved. START ONLY {LABEL} failedSystemClockN1 onclean70ea now; ROOT_REVIEW SHA{sha(D / "ROOT_REVIEW.json")}, exactPG160GREEN/CLEAN/returncodes+4phasecap16/pureclock diagnostics/no payload/SQL, all116/original1s/3s/30s/raises+writepredicate held. Rule4 conditionalapplies onlyactualfunctionalcaller, causeunknown. RootMODEL5ff PG171CLEAN/remaining5queued, actualoldmodel1PASS+wholeinterrupt retained. E11rawprice/UIDeconomic/ClaudeSI9bench continue disjoint; full5/6/default/gates/verifiedmerge/deploy/finalacceptanceOPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n', 1)
lines = new.splitlines()
for i, s in enumerate(lines):
    if s.startswith('| Native PAPER actual admission and actor |'):
        lines[i] = '| Native PAPER actual admission and actor | UIDHTTP+economic / Rootnative+MODEL / win-naji; PR164 | F3actualdepthframes nowBOOKBUFFERING94; firstcase stillFAIL+socketERROR/CLEAN136.7s, all3snapshotsTIMEOUT/HTTPoriginmatcheswarningports/historyunavailable. UID exactHTTPloop/lifecycle diagnosis, no cause/cleanup waiver. Eightuncollected/service8+producer5 unrun. MODEL5ff PG171CLEAN/remaining5queued, original1PASS+wholeinterrupt retained. ActualENTRY/economics/ACK-fill/reopen/default/gates/fullphaseOPEN. |'
    if s.startswith('| P5 E13/E17 native reconciliation runtime |'):
        lines[i] = '| P5 E13/E17 native reconciliation runtime | Reconsource / Rootreview+native / win-naji; PR156DRAFT | FailedN1 missing-send RETURN70 diagnostic currentPG160GREEN/CLEAN/Rootreviewclosed0, nativeSTARTING. Actualreturned report/codes+4phase/clock readings only, original1s/3s/30s/all116/raises+writepredicate exact. No deadlinecause/Source/B3/scale/hostile/default/phasepass yet; earlierfixtureREDs retained. |'
assert h.read_text(encoding='utf-8') == old
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Measure PAPER HTTP timeout and qualify real-clock seed return diagnostic'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), LABEL, 'router-pytest', '--leg', 'A', '--label', LABEL, '--', '-x', test + '::' + name], cwd=R, check=True)
