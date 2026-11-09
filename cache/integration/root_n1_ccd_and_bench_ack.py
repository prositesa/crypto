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
D = N / 'systemclock-peer-preflight-v1'
B = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109'
W = R / '.claude/worktrees/p5-native-reconciliation-runtime'
LABEL = 'ROOT-SYSTEMCLOCK-N1-CCD-ARM'

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()

def save(p, value):
    p.write_text(json.dumps(value, indent=2) + '\n', encoding='utf-8', newline='\n')

frozen = json.loads((D / 'FROZEN.json').read_text(encoding='utf-8'))
assert git(W, 'rev-parse', 'HEAD') == frozen['head'] and not git(W, 'status', '--porcelain')
for f, digest in frozen['files'].items():
    assert sha(W / f) == digest
pgp = D / 'pg/PG_RECEIPT.json'
assert sha(pgp) == '90d735fcea3b422b16743b3c84a7cf707902e911e6d8879af11106e60489c852'
pg = json.loads(pgp.read_text(encoding='utf-8'))
assert pg['exit'] == 0 and pg['identity_exact'] and pg['before'] == pg['after'] and pg['before']['head'] == frozen['head']
assert sha(D / 'SOURCE_INVERSE.json') == frozen['inverse_sha256']
test = 'tests/unit/service/test_native_system_history_real_clock.py'
name = 'test_actual_system_clock_source_adopts_prior_and_current_system_fills_once'
assert any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in ast.parse((W / test).read_text(encoding='utf-8')).body)
save(D / 'ROOT_REVIEW.json', {'grade': 'CLOSED0_SOURCE_ONLY_REALCLOCK_PEER_FIXTURE', 'head': frozen['head'], 'review': 'Read entire two-file diff: replace only NEW seed use of original ManualClock-only _predispatch_projection_data with explicit new valid-only SystemClock projection DATA helper. Original typed profile/opener/gate/read/projection/codec/current-deadline/close+release paths reused; no native peer/signing authority manufactured. Exact old helper and15other source inputs unchanged; original testfunction/all116asserts/order/1s/30s exact. CurrentPG160STATIC GREEN/CLEAN identical, no auxiliary qualification needed.', 'limits': 'Only failedN1 retry. Real SystemClock original producer continuity remains subject; no scale/hostile4/default/source performance pass from fixture checks.'})
rp = R / '.cache/integration/receipts/ROOT-BOOK-DIAG1-862-ARM.json'
rec = json.loads(rp.read_text(encoding='utf-8'))
assert rec['exit'] == 1 and rec['identity'] == 'PROVEN_CLEAN_AND_UNCHANGED'
raw = R / '.cache/integration/receipts/ROOT-BOOK-DIAG1-862-ARM.router.log'
report = json.loads(next(s.removeprefix('LINUX-GATE-RESULT ') for s in raw.read_text(encoding='utf-8').splitlines() if s.startswith('LINUX-GATE-RESULT ')))
save(J / 'controlled-m78-v1/ROOT_BOOK_DIAG_RED.json', {'grade': 'ACTUAL_CRITICAL_FRAMES_AND_HTTP_SOCKET_DEBT_MEASURED', 'receipt_sha256': sha(rp), 'raw_sha256': sha(raw), 'report': report, 'measured': 'SUBSCRIBE depth1/kline1; bookEMPTY/building/buffer0, snapshotsrequested3/loaded0/failed2, critical15m0/1h0/4h499, bootstarted1/complete0, HTTP4. Original peer sends neither requested USD depth nor1m frames. NewWS peersport38041 differs from warning remoteHTTPports40669/34689; newWS cleanup did not fix HTTP/other sockets. UID owns exact peer DATA/HTTProute/close remedy, no guessed cleanup or quality/budget waiver.'})
assert sha(B / 'CLAUDE_SI9_BENCH_LEAF_PROPOSAL.md') == '1b996ca9a5743968b3b3965018db323a040e65c0f76ebc8b75eeb9e26b17599b'
bench_ack = B / 'ROOT_BENCH_LEAF_ACK.json'
economic_ack = J / 'economic-operation-v1/ROOT_RISK_COFACTOR.json'
assert json.loads(bench_ack.read_text(encoding='utf-8'))['owner'].startswith('Claude')
assert json.loads(economic_ack.read_text(encoding='utf-8'))['allowed_additional_file'] == 'src/trader/risk/native_paper.py'
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
line = f'ANSWER {stamp} TO CLAUDE: Read FULL34fce FD7 delivery+all8kbenchproposal1b996ca9. ROOT_BENCH_LEAF_ACK SHA{sha(bench_ack)} answersQ-B1..13 and RELEASES ONLY S2-S4 IMAGEsource+literalhealth/census cofactors toyou sameonewriter/PR166DRAFT. No custodyrepair evenempty0777; stricttwo rw mounts + no equal/overlapping source roots/foreignprivate/nestedaliases; originalsiouttop0755/immutable0444export, noSI14layout/jobs. SuccessEXPORTEDidle(notREADY), HOLD78, vaultenvpresence refuses, HOME/. Add bounded readonly defaultworkshophealth: actualrole/mount/existingexport+owneridentity/keycustody only, no derive/generate/keybytes/effect or alteredtimeouts. Reuseactualcensus/addonlymissingloadedROLE_LIBRARY_MODES rows. Sourcebench ServiceSpec validation BEFOREANYstaging; generationonlyalloriginalabsentguards/noexistingexport. UserRouterOSkitlaterfullyreviewable/verified7.25commands, no executionnow. Freeze coherentfinalnativepacket aftersource+samebatchreview; no broad oldkernel replay. Fullgates/image/UID/FD7/init/merge/deploy/finalacceptanceOPEN.'
line2 = f'ANSWER {stamp} TO UID/RECON/E11/ROOT: Economic risk cofactor RELEASED ROOT_RISK_COFACTOR SHA{sha(economic_ack)}: exactactualStoreECONOMIC FULL receipt +NativePaperRiskRepository._account_economic_physical/privatefiniteguards only; all4oldwitnesssites unchanged/newfifthactualproducer, originalUNCHANGEDgraph/currentrestrictivesiblings/samebackend/machine/authenticatednewdigest, no callerassignments/fakeJOURNAL/newmath/Runtime/LEVERAGEgrant. BOOKdiagactualRED preserved ROOT_BOOK_DIAG_RED SHA{sha(J / "controlled-m78-v1/ROOT_BOOK_DIAG_RED.json")}, measuredmissingframes andHTTPwarningports!=newWSports; UID exactfixture/HTTPfixnext. START ONLY {LABEL} failedSystemClockN1 oncleanfrozenccd now; ROOT_REVIEW SHA{sha(D / "ROOT_REVIEW.json")}, PG160GREEN/CLEAN/inverse/all116/oldhelper/15inputs held. E11 provedDomain6e1 supplier alreadypresentBYTES indbe/codecAST773; no missingdependency claim/newoptimization. OriginalMODEL1pass+wholeinterruption/fiveincomplete retained, actual120sfirststack isEWMA/RiskMethodrestore→contextreplay, notcodec-only; further performance qualification separate. Whole5/6/default/health38qualified/merges/deploy acceptanceOPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + line + '\n\n' + line2 + '\n', 1)
lines = new.splitlines()
for i, line in enumerate(lines):
    if line.startswith('| P5 E13/E17 native reconciliation runtime |'):
        lines[i] = '| P5 E13/E17 native reconciliation runtime | Reconsource / Rootreview+native / win-naji; PR156DRAFT | NewSystemClock valid-onlyprojectionhelper ccd qualified: oldManualClockhelper/15inputs/all116/1s/30s/product4404 exact, PG160STATIC GREEN/CLEAN/Rootboundedreviewclosed0. OnlyfailedN1 native STARTING; originalfixtureREDs preserved, no Source/scale/hostile/default/phasepass. |'
assert h.read_text(encoding='utf-8') == old
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Release minimal bench source and exact economic accounting cofactor'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--ack'], cwd=R, check=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), LABEL, 'router-pytest', '--leg', 'A', '--label', LABEL, '--', '-x', test + '::' + name], cwd=R, check=True)
