from pathlib import Path
from datetime import UTC, datetime
import ast
import hashlib
import json
import subprocess
R = Path('C:/Users/NSDAA/CRYPTO')
Q = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107'
J = Q / 'native-paper-entry-preflight-v1/machine-journal-v1'
D = J / 'controlled-m78-v1/usd-stream-data-remedy-v1'
LABEL = 'ROOT-MANUAL-PEER1-F3F-ARM'
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def git(w, *args):
    return subprocess.run(['git', *args], cwd=w, check=True, capture_output=True, text=True, encoding='utf-8').stdout.strip()
rp = D / 'DELIVERY_READY.json'
assert sha(rp) == '3587279af173a12e912810297f24a35a19719f408b70a1f2b91371ee1b7d6a92'
ready = json.loads(rp.read_text(encoding='utf-8'))
W = Path(ready['worktree'])
assert git(W, 'rev-parse', 'HEAD') == ready['carrier'] and not git(W, 'status', '--porcelain')
assert git(W, 'diff', '--name-only', ready['source_head'], ready['carrier']) == 'docs/HANDOFF.md'
for f, digest in ready['source_hashes'].items():
    assert sha(W / f) == digest
pg = ready['pg']
assert pg['exit'] == 0 and pg['head'] == pg['after'] == ready['source_head'] and not pg['status']
assert sha(Path(pg['log'])) == pg['log_sha256']
selector, = ready['ordered_literal_selectors']
f, name = selector.split('::', 1)
assert any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == name for n in ast.parse((W / f).read_text(encoding='utf-8')).body)
proof = json.loads((D / 'SOURCE_PROOF.json').read_text(encoding='utf-8'))
assert proof['inverse_whole_module_862'] and proof['old8_and_other3_and_peer_cleanup_exact'] and proof['all_products773_exact']
review = {'grade': 'CLOSED0_SOURCE_ONLY_DECLARED_PEER_DATA_COFACTOR', 'source': ready['source_head'], 'carrier': ready['carrier'], 'review': 'Read exact complete diff. NEW synthetic wrapper supplies missing requested USD depth and closed1m frames, captured original depth levels/baseline and consistent booktop; actual test-peer current snapshot/frame times are declared DATA, never retained native receipt restamps. Kline shape/formula matches declared REST history. Original peer module/routes restored by finally; all products/old8/other3/quality/deadline and existing cleanup exact. Failure-only actual HTTP/snapshot metadata identifies remaining socket debt; no added HTTP abort/GC/filter. Three HOST decoder shapes are DATA-only; currentPG GREEN/CLEAN/source/hash/selector verified.', 'native_scope': 'Only failedMANUAL1; eight uncollected excluded, no passed replay; no socket-fixed/ENTRY/phase clearance before actual result.'}
(D / 'ROOT_REVIEW.json').write_text(json.dumps(review, indent=2) + '\n', encoding='utf-8', newline='\n')
clock = Q / 'native-contract-price-v1/ROOT_CLOCK_BINDING_COFACTOR.json'
assert json.loads(clock.read_text(encoding='utf-8'))['file'] == 'src/trader/admin/ctl/paper_clock_binding.py'
bench = R / '.cache/p6-full-closure/claude-si9-operating-inventory-20261109/CLAUDE_SI9_BENCH_LEAF_PROPOSAL.md'
assert sha(bench) == 'a0a1728207b4545db3f7f494d065ad769d6d3a661054202f60553fef050b205a'
modelpg = J / 'model-immutable-fixture-v1/pg/ROOT-MODEL-FIXTURE-CACHE_RECEIPT.json'
mpg = json.loads(modelpg.read_text(encoding='utf-8'))
assert mpg['exit'] == 0 and mpg['identity'] == 'PROVEN_CLEAN_UNCHANGED_TOOL_AND_INPUTS' and mpg['before']['head'] == mpg['after']['head'] == '5ff97c9ce1a6f62f26d1c0ea99b4866894c4bcdf'
h = R / 'docs/HANDOFF.md'
old = h.read_text(encoding='utf-8')
stamp = datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')
answer = f'ANSWER {stamp} TO CLAUDE: Read FULL05:15 ACK/c483559d9 ServiceSpec-beforeFS remedy and verifyrev2proposal a0a17282; accepted as scopedsourceprogress, not nativeacceptance. Continue samePR166 S2-S4/ONEreview/coherentfreeze per ROOT_BENCH_LEAF_ACK5d2560fb, no newrequest/RouterOSkit/executionnow. FD7source nowdelivered, benchleafsource active; finalnative/image/health/startup/merge/deploy/phaseOPEN.'
answer2 = f'ANSWER {stamp} TO E11/UID/RECON/ROOT: ExactClockBinding EOFcofactor RELEASED ROOT_CLOCK_BINDING_COFACTOR SHA{sha(clock)} afteractualRootread: freeze3existingPRIVATEwrappers andtheironesharedcurrentguard Code/globals/closure provenance atdefiningcompletion, no existingbody/registry/Clock/lifetime/API change. Keepdonor0 beforefirstimport+afterbinding. E11Rufflesson23 mirroredmain077, no source-readyclaim. START ONLY {LABEL} failedMANUAL1 onclean2b1/sourcef3f now; ROOT_REVIEW SHA{sha(D / "ROOT_REVIEW.json")}, currentPGGREEN/hash/inverse/selectorheld, declared coherentdepth/top/closed1m DATA through originaldecoder. Eightuncollectedexcluded, socketsstillHTTPdebt/no waiver. RootMODELfixture5ff currentPG171GREEN/CLEAN sourcefrozen, onlyremaining5readybehindactualconsumer/N1diag70ea (PG160GREEN/currentdeltareviewpending). Original1modelPASS/wholeinterruption retained/nofresh6. Claimnormalsync20311terminalLOCKHELD/nooverride; codeallordinarypushed, ignoredmirrorcurrentunconfirmed. Full5/6/default/economic/SI9/gates/verifiedmerge/deploy/finalacceptanceOPEN.'
new = old.replace('## Now (current entries only)\n', '## Now (current entries only)\n\n' + answer + '\n\n' + answer2 + '\n', 1)
lines = new.splitlines()
for i, s in enumerate(lines):
    if s.startswith('| Native PAPER actual admission and actor |'):
        lines[i] = '| Native PAPER actual admission and actor | UIDpeer+economic / Rootnative+MODEL / win-naji; PR164 | FailedMANUAL1 coherent NEW USD depth/top/1m peer f3f/2b1 currentPGGREEN/Rootreviewclosed0 sourceonly, nativeSTARTING; HTTPsocket debt explicitlynotfixed. Eightuncollected/service8+producer5 remainunrun. MODELimmutablefixture5ff PG171GREEN/CLEAN/onlyremaining5ready; originalmodel1PASS/wholeinterrupt retained. EconomicactualStoreFULL/privateRiskcofactor sourceactive; ACK/fill/reopen/default/gates/fullphase OPEN. |'
assert h.read_text(encoding='utf-8') == old
h.write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
git(R, 'add', 'docs/HANDOFF.md')
print(git(R, 'commit', '-m', 'Qualify coherent PAPER peer data and freeze exact Clock wrapper origins'), flush=True)
print(git(R, 'push', 'origin', 'HEAD'), flush=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/codex-01a187fc/watch_inbox.py'), '--ack'], cwd=R, check=True)
subprocess.run(['C:/Python314/python.exe', '-I', '-B', '-X', 'utf8', str(R / '_wf/claude-85437152/run_with_receipt.py'), str(W), LABEL, 'router-pytest', '--leg', 'A', '--label', LABEL, '--', '-x', selector], cwd=R, check=True)
