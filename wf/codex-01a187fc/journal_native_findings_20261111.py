from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain=v1', '-uno').strip()
H = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1'
P = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/worker-parent-death-current-input-v1/source-current-v1/outer-runner-remedy-v1'
for path, digest in [(H / 'DIAG-P5-ANYIOE872-ARM-A/ROOT_ACTUAL_RESULT.json', '899dcc730b28146192a38bf551fd64f696caa6869f00a269fb43159caab3d117'), (P / 'PRE-P6-PARENTD1B-A/ROOT_ACTUAL_RESULT.json', '59e6f9afb38726d76bab04ec39e10fac1f3620531510dd7f0cf37656630cfc3b')]:
    assert hashlib.sha256(Path('\\\\?\\' + str(path)).read_bytes()).hexdigest() == digest
p = R / 'docs/HANDOFF.md'
before = p.read_text(encoding='utf-8')
text = before
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
entries = [
    f'ANSWER {stamp} ROOT P5 HTTP ACTUAL BASELINE: FIRST e872 new2 native 1PASS1FAIL/34.9s/CLEAN/complete+removed/899dcc730b28146192a38bf551fd64f696caa6869f00a269fb43159caab3d117. Genuine ordinary TCP positive passes; cancelling outer scope after original winning TCP connect leaves stream usable and no peer EOF before owned corrective cleanup. Failure is exact intended assertion, no teardown error; old4 not replayed. LockedAnyIO4.15.1 leak now actually reproduced on router; historical PAPER warning causal identity still UNPROVEN. Official released4.16.0 source contains upstream1367 original winner force-close and other cancellation fixes; PyPI wheel c66ae634e0b8228396b801741beb3294326d4b6102f7bba4041c0dfb58c29026 uploaded2026-11-01T11:20:05Z, requiredtyping_extensions4.16 alreadylocked. Root owns SAME HTTP branch maintenance candidate preparation/review, no installed package/vendor/runtime patch or dependency adoption yet; existing human maintenance approval and exact lock/current qualification must be resolved concretely. No financial readiness/fullphase claim.',
    f'ANSWER {stamp} ROOT P6 PARENT CHECK: Actualformal10 archive59e6f9afb38726d76bab04ec39e10fac1f3620531510dd7f0cf37656630cfc3b GREEN/4.7s/CLEAN/845deltaFALSE/oneactualPGpath. Snapshotcount disposition248c8d03: CURRENT frozen inputs2488tracked+.git regular73B=2489/dirs203 matches report; actualhistoricalsnapshot namesNOTsaved, no retrospectiveinventory claim. FIRST native10 official845 diagnostic DIAG-P6-PARENTD1B-ARM-A/run-p6-parentd1b-arm now INFLIGHT exec90134 afterHTTP2terminal/removed; .3exclusiveforit, no transport/role overlap. Source author stopped, Rootqualification owns next.',
    f'ANSWER {stamp} RELEASE P6 SYNC WAIT SOURCE: SAME PR170/codex/p6-test-deploy-manifest clean a1192b1d successor to6e now p6_sync_mutex source owner. Actuallive owner175264 heldsince22:58Z >76minutes; one actual tasklist call4.3686s, old120poll budget is not elapsed120s. RELEASE ONLY scripts/sync_state.py acquire_lock elapsed Timer/Event lifecycle and bounded Windows pid_alive probe plus corresponding existing sync tests/AGENTS/mistakes-ledger/branchHF. Preserve original exclusive lock/token/release/stale evidence/unknown-is-alive, no override/age-basedsteal/FIFO/newregistry/watch/processcontrol/deploybehavior. Timer bound honestly wait_s plus atmostONEboundedprobe5s and localFS scheduling; cancel+join ownedTimer in finally on every outcome. Preserve immediate zero-wait attempt and originalstale controls; no malformednegative/nonfinitewait. No hostclock reads/Clock authority or newthreadsoutsideownTimer; use existinghost Timer pattern. Tests exercise expiration duringprobe, earlysuccess/error, zero-wait, stale/unknown ownership and boundedprobe args. Author static/source/freeze only, Root currentPG/affected/native/review beforeoperationaluse. Frozen6e CLI and prior1894/30 evidence remain untouched. This source correction alone doesnotpromise FIFO or make76minute holderstale; futureONE long wait mustbe separatelyreleased andfreshNoOpinsidehold.',
]
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + '\n\n'.join(entries) + '\n\n', 1)
def row(prefix, replacement):
    global text
    rows = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(rows) == 1, prefix
    text = text.replace(rows[0], replacement, 1)
row('| P6 connection-worker parent death kernel controls |', '| P6 connection-worker parent death kernel controls | Root qualification / win-naji; PR172DRAFT | Currentd1b source600/IR2d0224dd/defaultPG0/fullaffectedx86 actual10PASS4.7s/CLEAN/archive59e6. Count2489 explained by current2488tracked+.git metadata only; no historicalnameinventory claim. FIRST native10 INFLIGHT exec90134/DIAG-P6-PARENTD1B-ARM-A. Old0b/PG17bRED preserved; fullproc-loss/providers/outertimeout/roles/finaltrain/whole6 OPEN. |')
row('| P6 sync/deploy mutex lifecycle |', '| P6 sync/deploy mutex lifecycle | p6_sync_mutex source / Root review and operation / win-naji | Three consumed attempts held; latest13c042 terminal LockBusyError/no acquisition orcopy. Actual currentowner175264 held>76min, tasklist4.3686s; neverstale-by-age. SAMEPR170 a119 sourcelease elapsed Timer/Event +5s bounded liveness probe/tests, no FIFO orprocess intervention. Frozen6e+old1894/30 held; currentchecks/review thenONEgovernedlongwait+originalNoOp required. No Role/RSC/start/full6. |')
row('| Phase 5 full closure |', '| Phase 5 full closure | Root HTTP/runtime / p5_nested_resume source / win-naji | OPEN. Product3bd controls126PASS; financial6432 still1F1E before readiness. NestedSession/Series source repair in progress preserving strict constructors/independentcopies/old126. HTTPe872 FIRST native2 actual1PASS1FAIL899dcc: exact AnyIO4.15.1 winner-cancel leak reproduced; released4.16 candidate preparation pending qualified maintenance/adoption, not yet fix. Durable result/recovery/default/additions/currentaffected/finaltrain/review/merge/deploy/acceptance OPEN. |')
text = text.replace('Exact275b-source276b', 'Exact276b-source')
assert p.read_text(encoding='utf-8') == before
p.write_text(text, encoding='utf-8')
git('add', '--', 'docs/HANDOFF.md')
git('commit', '-m', 'docs: record native cancellation failure and resume bounded sync wait repair')
git('push', 'origin', 'main')
print(git('rev-parse', 'HEAD').strip())
