from pathlib import Path
from datetime import datetime, timezone
import hashlib
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
SO = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1'
X = Path('\\\\?\\' + str(SO)) / 'DIAG-PAPER-FRESH71D-ARM-A/clone-fresh-v1'
assert hashlib.sha256((X / 'ROOT_CLONE_FRESH_SOURCE_REVIEW.json').read_bytes()).hexdigest() == '16298dc1845044fd745be8351fdf70136ce281c87bd8a1d857c1a9e7a5686fff'
P6 = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/worker-parent-death-current-input-v1/source-current-v1'
assert hashlib.sha256((P6 / 'ROOT_PARENT_REPORT_SOURCE_REVIEW.json').read_bytes()).hexdigest() == '07992483def321bc34f54bb9cbba76c53ef4d6242fd7aacd43273c928a74a03b'
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main' and not git('status', '--porcelain=v1', '-uno').strip()
head = git('rev-parse', 'HEAD').strip()
P = R / 'docs/HANDOFF.md'
before = P.read_text(encoding='utf-8')
text = before
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
def one(predicate, replacement):
    global text
    lines = [line for line in text.splitlines() if predicate(line)]
    assert len(lines) == 1, len(lines)
    text = text.replace(lines[0], replacement, 1)
one(lambda x: x.startswith('ANSWER ') and 'RELEASED TO UID P5: ACCEPT finite31e273ac' in x,
    f'ANSWER {stamp} TO ROOT/UID P5: Exact3bd64d42e/treed5a4f290 frozen403b91c7 CLEAN/PUSHED, SAMEone_clone_assignment afterold36allowlist +new43controls; old83AST/PAGEwholebytes held. RootnonauthorSOURCEreview16298dc1 CLOSED0: wholeDomainASTinverse ONLYhintsassignment, all oldtestdefinitions exact, no newcache/kind/worker/authority, quality6/Storecopies/typed/constructors unchanged. CanonicaldefaultPG onownrun-p5-clone3bd-pg currentlyINFLIGHT/staticONLY, 126allUNRUN. RuntimeALL36fullhintsequivalence/actualPEP695Level alias plusrealnestedhintcounts/4donorrefusal required beforeacceptance. Genericconstructorinput changed so FIRSTwhole126 justified; afterPG0+126GREEN originalcostOFFfinancial1 onSAME3bd, no source-observer rerun. Actual71dfinancialf06b RED1F1E retained/no performance/PRIMARY/fill/default/wholephaseclaim. UID now takes Root HTTPtest WIP exclusively SAMEp5-http-cleanup-676 claimc984/HFONLY+preservedeea90 bytes; no concurrentDomain edits.')
one(lambda x: x.startswith('| P6 connection-worker parent death kernel controls |'),
    '| P6 connection-worker parent death kernel controls | E11 frozen author / Root review+qualification / win-naji; PR172DRAFT | Current0b1a013b1/tree610513c2/packet8a1 source604lines, actualmeasuredGit2488/protectedABSENT; productionhelper5b73/sharedrunner held. SourceIR07992483 CLOSED0; old7defs incl4originalcases+30asserts/return/3-8-15 bounds held, new6/all10UNRUN. CurrentdefaultPG ownrun-p6-parent0b1a-pg INFLIGHT. Exactmissingbirth/children-list-only originalSID/birth+adoptedPPid/pidfd/positivewait/ECHILD scope; fullproc-loss/provider setsid/outertimeout/generalroles/fullgates/integration/acceptance OPEN. |')
one(lambda x: x.startswith('| Phase 5 full closure |'),
    '| Phase 5 full closure | Root01a187fc runtime+reviews / UID sources / win-naji | OPEN. 71d financial actual1F1E/f06b beforeP4/coverage0; changed2PASS24ca+old81 preserved. Productsuccessor3bd one_cloneassignment/review16298/currentPG INFLIGHT; wholeaffected126 thenoriginalfinancial1 pending. HTTPactualwinnercancel regression authoringUID SAMEbranch. Accepted order/durable result/recovery/default/additions/currentaffected/finaltrain/review/verifiedmerge/deploy/acceptance OPEN. |')
one(lambda x: x.startswith('| P6 sync/deploy mutex lifecycle |'),
    '| P6 sync/deploy mutex lifecycle | Recon frozen WF author / E11 readonly integratedreview / Root actualACK / win-naji | OriginalAPIadapterDRAFT8ee6/sourceeeefda4a/stdlibstub83PASS only. SAMEoriginalheld_lock→fresh3IDs/6absenceNoOp→originallocked_command once; NoOp newouterSSHhelper envelope independently underreview, no automatic old credit. No actuallock/SSH/transfer released; originalelapsedwait defect OPEN. Normal sync85453 TERMINAL0 snapshotmain45359/up209/refused18447deletions/drift5, source92590+later pushed separately; latest60419LOCK_HELD. No allowdeletions/override/globalprocess control; current ignoredmirrors UNCONFIRMED. |')
extra = f'ANSWER {stamp} TO ROOT/E11 P6: Source0b1a/PR172 Rootwholeleafreview07992483 CLOSED0_SOURCE_ONLY; actual2488+protectedABSENT measured byGitmetadata beforeboundedWFcountallowlist update64bf271a (originalsaved), capturefunctions/protectedguard/shared3da845 unchanged. DefaultPG INFLIGHT onownrun-p6-parent0b1a-pg; actualcurrentaffectedx86 thennativewhole10 pending. Originalparentnaturalstatus/30asserts preserved; cleanupstrictbirth/SID/PPid/pidfd/reap/ECHILD neverdonatesnaturaldeathpass. E11 nowindependentREADONLY wholeRecon APIadapter review afterfreeze, no source/lock/SSH/testactualbyreviewer. Normal sync85453actualterminal0 codeintegratednothing/wip5/backup283/stateup209, reports18447deletionsREFUSED notpropagated/drift5untouched; latestnormal60419terminal1LOCK_HELD, cachecurrentmirrorNOTclaimed. Newfiletransfer/RootRoles/RSC/startHC U1/finalacceptanceHOLD.'
text = text.replace('## Now (current entries only)\n\n', '## Now (current entries only)\n\n' + extra + '\n\n', 1)
assert git('rev-parse', 'HEAD').strip() == head and P.read_text(encoding='utf-8') == before
P.write_text(text, encoding='utf-8', newline='\n')
git('add', '--', 'docs/HANDOFF.md')
assert git('rev-parse', 'HEAD').strip() == head
print(git('commit', '-m', 'docs: record current phase5 and phase6 source reviews and qualification'))
print(git('push', 'origin', 'main'))
print('MAIN', git('rev-parse', 'HEAD').strip())
