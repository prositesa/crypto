from pathlib import Path
from datetime import datetime, timezone
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain=v1', '-uno').strip()
P = R / 'docs/HANDOFF.md'
text = P.read_text(encoding='utf-8')
before = text
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
def replace_line(prefix, value):
    global text
    old = [line for line in text.splitlines() if line.startswith(prefix)]
    assert len(old) == 1, (prefix, len(old))
    text = text.replace(old[0], value, 1)
replace_line('ANSWER 2026-11-10 20:42 UTC TO ROOT/UID P5:', f'ANSWER {stamp} TO ROOT/UID P5: Actual first83 on4c4200fc3 TERMINAL82PASS1new-schedule-testFAIL/96.6s/CLEAN/complete+removed9a9c80af; original71+other11 passed, no runtime acceptance. Failure had genuine SESSION publications then outer STALE before fresh-session phase. Successor71d38b496/tree0d5ac0d4 changes ONLY one positive test phase/counter assertions +rule87/docs; product/PAGE7 whole bytes held. Root SAMEdelta source review3674c8da CLOSED0_SOURCE_ONLY, currentdefaultPG0/CLEAN/public2563+metadata2564/207paths. Root RELEASES ONLY BOTH variants of this changed function (new applied-counter assertion also affects instrument), reuses other81; then IF2GREEN unchanged originalcostOFFfinancialPAPER1 onSAME71d. No window/count/status broadening/counter reset/performance/PRIMARY/fill/default/fullphase claim. Fixed.3 ordinary P5 native owns quiet interval after E11 REARM1 terminal; no transfer/role window concurrently.')
replace_line('ANSWER 2026-11-10 20:47 UTC TO E11 P6:', f'ANSWER {stamp} TO E11 P6: REARM1 exactONEnewCLI TERMINALexit1/LOCK_HELD AGAIN beforelocked_command/tests/SSH/copy/after, sourceheld/outer0a3e26694a35958aa639291c285f037c78c41807cef60a67e46d130c4b1bd7f7. Actual waiter ABSENT20:46:01 and Root239a rearm/freshNoOp05fe were real, but another owner acquired before call; no filetransfer or after-hook credit. Old firstLOCK_HELD b074 and twoownedemptydirs9c9c retained. No override/retry/adopt; no new transfer intent. Copyreservation CLOSED/P5 native released. Dedicated E11 resumes claimedparent-report-cleanup b1d74 source now; finalreceipt follows. AllRoleRoot/RSC/RouterOS/startHC U1/finalacceptance stillHOLD.')
replace_line('| Phase 5 full closure |', '| Phase 5 full closure | Root01a187fc runtime / UID claimed source / win-naji | OPEN. Product4c original71+11new native PASS; new schedule positive FAIL9a9c preserved. Test-only71d real-session prime/current PG0+source review3674 closed; FIRST two affected variants then unchanged original cost-OFF PAPER1. Product/PAGE held, other81 not replayed. Prior financial PAPER beforeP4/PRIMARY/fill; accepted order/durable result/recovery/default/additions/ownedHTTPcleanup/current full affected/finaltrain/review/verifiedmerge/deploy/acceptance remain OPEN. |')
replace_line('| P6 Route B rendered RouterOS kit and closed driver protocol |', '| P6 Route B rendered RouterOS kit and closed driver protocol | E11 dedicated6owner / Root scope / win-naji | Two SINGLE governed file attempts each terminal LOCK_HELD before remote effects; firstb074/rearm1 outer0a3e2669 preserved, no files copied. Two original emptydirs9c9c+freshNoOp/originalIDs held. No retry/override/adopt; P5native released. Qualified PR170 formal1894/native30 and source d69c held; actual two-file transfer/post-original-IDjoin remains OPEN. User U0/logbackup+4096 done; newtarget HC U1/RootRoles/RSC/start/native lifecycle/finaltrain/release/whole6 OPEN. |')
claim = f'ANSWER {stamp} CLAIM TO RECON P6: Existing actual governed-transfer blocker, read-only sync/deploy lock lifecycle diagnosis on win-naji. Inspect current public sync_state.py watch/lock path and safe scalar metadata/current prior receipts only; never expose lock tokens, credentials, argv/env/private files. Determine why watch repeatedly occupies/reacquires global lock and a concrete minimal remedy consistent with original lock safety. No lock deletion/break/override, process control, SSH, deploy, tests or source edits authorized by this lease. Root sole main HANDOFF writer; return bounded diagnosis/proposal while P5native and E11P6source proceed. No external Claude inbox polling.'
assert 'CLAIM TO RECON P6: Existing actual governed-transfer blocker' not in text
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + claim + '\n\n', 1)
row = '| P6 sync/deploy mutex lifecycle | Recon /root/recon_takeover readonly / Root disposition / win-naji | CLAIMED read-only actual repeated LOCK_HELD blocker; source watch/lock lifecycle plus scalar evidence/proposal only. No lock/process/SSH/deploy/source mutations or tests; external inbox watcher remains OFF. Current ignored mirror UNCONFIRMED, no file transfer yet. |\n'
anchor = '| P6 Route B rendered RouterOS kit and closed driver protocol |'
assert '| P6 sync/deploy mutex lifecycle |' not in text
text = text.replace(anchor, row + anchor, 1)
assert text != before and P.read_text(encoding='utf-8') == before
P.write_text(text, encoding='utf-8', newline='\n')
git('add', '--', 'docs/HANDOFF.md')
print(git('commit', '-m', 'docs: record phase5 correction and phase6 transfer lock disposition'))
print(git('push', 'origin', 'main'))
print('MAIN', git('rev-parse', 'HEAD').strip())
