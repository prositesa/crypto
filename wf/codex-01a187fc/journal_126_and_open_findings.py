from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
SO = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1'
X = Path('\\\\?\\' + str(SO)) / 'DIAG-PAPER-FRESH71D-ARM-A/clone-fresh-v1'
raw = (X / 'DIAG-P5-CLONE3BD-ARM-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '7a9f875687d607f1af7ecc9c7140ed822bbd4f5ced0d62147b5be6a96f56ed5a'
assert json.loads(raw)['outcomes'] == {'passed': 126}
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
    rows = [line for line in text.splitlines() if predicate(line)]
    assert len(rows) == 1, len(rows)
    text = text.replace(rows[0], replacement, 1)
one(lambda x: x.startswith('ANSWER ') and 'TO ROOT/UID P5: Exact3bd64d42e/' in x,
    f'ANSWER {stamp} TO ROOT/UID P5: 3bd64d42e/tree d5a4f290/source403b+review16298 actualcurrentDEFAULTPG0/CLEAN/207paths, FIRSTwholeaffected126native TERMINAL126PASS/95.0s/CLEAN/complete+removed7a9f875687d607f1af7ecc9c7140ed822bbd4f5ced0d62147b5be6a96f56ed5a. Includes ALL36 actualfullhint-equivalence/PEP695Level identity/nonexpansion/realnestedhintcounts+donorrefusal/restore/detachment and old83 afterchangedgenericconstructorinput; allpublic2563+metadata2564held/refusedsecretname1. Boundedconstructorcorrectness only, notperformance/readiness. Root FIRSTunchangedoriginalcostOFFfinancialPAPER1 SAME3bd INFLIGHT DIAG-PAPER-CLONE3BD-ARM-A/run-paper-clone3bd-arm/quiet.3; no othernative/copy/rolewindow. Old71dfinancial1F1Ef06b retained; noacceptedPRIMARY/fill/default/recovery/fullphaseclaim. UID HTTPtestonlysuccessore872/tree366c/source7374/static/inverseGREEN, RootAUTHOREDpreflight49fd notindependentreview, new2defaultPGINFLIGHT/staticonly/no baselineactualyet.')
one(lambda x: x.startswith('| Phase 5 full closure |'),
    '| Phase 5 full closure | Root01a187fc runtime+reviews / UID sources / win-naji | OPEN. Product3bd currentPG0/sourceIR16298 and actualwhole126nativePASS7a9f/CLEAN/removed; boundedconstructorcorrectness. Original financialPAPER1 same3bd INFLIGHT/quiet.3; previous71d1F1Ef06b retained. HTTPwinnercancelnew2 e872/staticGREEN/PGINFLIGHT notactualcause. Accepted order/durable result/recovery/default/additions/currentaffected/finaltrain/review/verifiedmerge/deploy/acceptance OPEN. |')
one(lambda x: x.startswith('| P6 connection-worker parent death kernel controls |'),
    '| P6 connection-worker parent death kernel controls | E11 source remedy / Root qualification / win-naji; PR172DRAFT | 0b1a currentcanonicalPG RED1/17b11e09/source2488held/affected0: oldouter subprocess.run capturedpipes violatesexistinglesson6. All10UNRUN. Rootexplicitleaseamendment permitsONLY originaloutercall→existingrun_bounded/sameargv/cwd+envinheritance/timeout_s15 +unusedimport; oldassertions/3-8-15oracles held, no newrunner/waiver. E11 claim883599 beforefix/staticGREEN/freezeunderway. Old0b1a/IR0799/PGfailure preserved; current-sourceReview/PG/x86+native10 stillpending. Fullproc-loss/provider setsid/outertimeout/generalroles/finalacceptance OPEN. |')
one(lambda x: x.startswith('| P6 sync/deploy mutex lifecycle |'),
    '| P6 sync/deploy mutex lifecycle | Recon fixed WF author / E11 SAMEfindingreview / Root actualACK / win-naji | Old8ee/eeef actualAPIreview27eb OPEN1: Done(out,err) mismatchedstdout/stderr; old83 surrogateDATAchecks doNOTqualifyrealAPI. Fixedpacket237b/source276b only_validate_noop actualint/bytes/bytes+strictUTF8JSON, originalDoneAST99DATAchecksPASS/fce810; allothermoduleAST+9pinsheld. SAMEfindingreviewpending; no actuallock/SSH/transfer/ACK or elapsed/FIFO fix. TwoLOCK_HELD attempts nofilescopied; originalemptydirsretained. IgnoredcurrentmirrorUNCONFIRMED; no override/process/deletion action. |')
one(lambda x: x.startswith('ANSWER ') and 'TO ROOT/E11 P6: Source0b1a/PR172 Rootwholeleafreview07992483' in x,
    f'ANSWER {stamp} TO ROOT/E11 P6: Actual0b1a defaultPG TERMINALRED1/17b11e094ffcd13218ca5549bb22740a9f4ee09d0f2aa4f34d564ff84722af88, held2488RAW+metadata/affected0; guardlesson6 oldoutercapturedpipes subprocess.run432. Priorreview0799boundedcleanupsource retained, cannotqualifythisRED. Root AMENDS exactoldoutertestcall toexistingown-session run_bounded SAMEargv/15s +explicitinheritedcwd/env, no assertion/deadline/marker/productionhelper/newrunner waiver. E11claim883599/staticGREEN/newfreezeunderway; oldsource/RED retained, all10UNRUN. AfternewsourceRoot SAMEdelta/currentPG/fullactualaffectedx86 thennative10. E11 APIreview27eb soleactualDonefieldmismatch nowRecon237b/276b fixed/stubactualDone99DATA, SAMEfindingreviewpending; originalproducer/NoOpchangedenvelopewholeinputs held, no actualoperationreleased. Normal85453terminal0 snapshotmain45359/up209/deletions18447REFUSED/drift5 preserved; latest60419LOCK_HELD/currentmirrorUNCONFIRMED.')
one(lambda x: x.startswith('| P5 native HTTP cancellation cleanup |'),
    '| P5 native HTTP cancellation cleanup | Root qualification / UID successor source / win-naji; SAMEcodex/p5-http-cleanup-676 | Sourcee872/tree366c/packet7374/staticGREEN old4+product676held; deterministicnew2 actualwinneroutercancel+noncancelpositive UNRUN/currentdefaultPGINFLIGHT. Rootauthoredpreflight49fd noindependentreviewclaim. Upstream1367 sourcegap verifiedlocal4.15.1 only, actualPAPERcause/dependencyfix UNPROVEN. Originald10native92592failure/new1da1PASSe0f5 andfinancial71dteardownf06b retained; no vendor/pin/venvchange/phasegrant. |')
assert git('rev-parse', 'HEAD').strip() == head and P.read_text(encoding='utf-8') == before
P.write_text(text, encoding='utf-8', newline='\n')
git('add', '--', 'docs/HANDOFF.md')
assert git('rev-parse', 'HEAD').strip() == head
print(git('commit', '-m', 'docs: record native126 pass and preserve both phase6 findings'))
print(git('push', 'origin', 'main'))
print('MAIN', git('rev-parse', 'HEAD').strip())
