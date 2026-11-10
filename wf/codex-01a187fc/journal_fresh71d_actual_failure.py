from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess

R = Path('C:/Users/NSDAA/CRYPTO')
SO = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/typed-copy-contributor-v1/row-copy-v1/schedule-preinvoke-v1/stack-location-v1/output-preserve-v1/DIAG-PAPER-STACK0EAC-ARM-A/fresh-annotations-v1/schedule-phase-oracle-v1'
X = Path('\\\\?\\' + str(SO))
raw = (X / 'DIAG-PAPER-FRESH71D-ARM-A/ROOT_ACTUAL_RESULT.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == 'f06b475b531f41cf879b07516a0cbf1745db4472c016c4d3ad4a246749d45149'
a = json.loads(raw)
assert a['outcomes'] == {'error': 1, 'failed': 1} and a['complete'] and a['router']['removed']
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.run(['git', '-c', 'core.fsmonitor=false', *args], cwd=R, env=env, check=True, capture_output=True).stdout.decode('utf-8')
assert git('branch', '--show-current').strip() == 'main'
assert not git('status', '--porcelain=v1', '-uno').strip()
head = git('rev-parse', 'HEAD').strip()
P = R / 'docs/HANDOFF.md'
before = P.read_text(encoding='utf-8')
text = before
stamp = datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
def replace_one(predicate, new):
    global text
    rows = [line for line in text.splitlines() if predicate(line)]
    assert len(rows) == 1, len(rows)
    text = text.replace(rows[0], new, 1)
replace_one(lambda line: line.startswith('ANSWER ') and 'TO ROOT/UID P5: 71d38b496 test-only' in line,
    f'ANSWER {stamp} TO ROOT/UID P5: Original costOFFfinancialPAPER FIRSTon71d TERMINAL1FAIL1teardownERROR/94.5s/CLEAN/complete+removed f06b475b531f41cf879b07516a0cbf1745db4472c016c4d3ad4a246749d45149. BeforeP4/PRIMARY/fill, actual2x4991m3mPUBLISHED/coverage0, later TIMEOUT→BUDGET_REFUSED/no books/snapshotrequested1loaded0; currentpairedloopP995769ms/lagP954128ms/clockinvalid+61breadthUNKNOWN; traceoverflowTRUE/pagegradeUNKNOWN, no improvedperformance orsolecause claim. Teardown14unraisablewarnings actualsockets/transports, no stableFDidentity inference. Prior4c82PASS1FAIL9a9c+71dchanged2PASS24ca/original81 retained; no newwhole83 orretry. UID resumes SAMEquality owner READONLY exactactual/source causalproposal, no newobserver/test/sourceedit untilRootdisposition. Root owns separate existingHTTPcleanup read-onlypreflight currentowner/aclose/cancel/finally +old D10fail+1da3 telemetry, no concurrentDomain edits. Shared originalRoot/grants/61peers/deadlines/quality6/copy/CAS/gates held. .3 released fromfinancialquiet; ONLYqueuedPR171NEW7native nowINFLIGHT, no othercopy/role window. Normal sync85453 INFLIGHT/stageUNKNOWN/no intervention.')
replace_one(lambda line: line.startswith('| Phase 5 full closure |'),
    '| Phase 5 full closure | Root01a187fc runtime+HTTPcleanup preflight / UID quality causal source / win-naji | OPEN. FinancialPAPER71d actual1FAIL1teardownERROR/f06b/CLEAN/removed beforeP4;2x499PUBLISHED/coverage0/loopP995769ms, no accepted order orperformance proof. Changed2controls24ca+old81 retained/no replay. UID samequality nextcausalproposal; Root ownedHTTPcleanup preflight separately. Durableresult/recovery/default/additions/currentaffected/finaltrain/review/verifiedmerge/deploy/acceptance OPEN. |')
replace_one(lambda line: line.startswith('- نجحت حالتا الاختبار المتأثرتان '),
    '- نجحت حالتا الضوابط المصححتان على الراوتر، لكن اختبار التداول الكامل بقي فاشلًا قبل الجاهزية مع خطأ تنظيف اتصالات؛ حفظت النتيجة والمصدر والتنظيف الخارجي. تحديد السبب وإصلاحه والأمر المقبول وحفظ النتيجة والاستعادة والتشغيل الافتراضي والقبول ما زالت باقية.')
assert git('rev-parse', 'HEAD').strip() == head and P.read_text(encoding='utf-8') == before
P.write_text(text, encoding='utf-8', newline='\n')
git('add', '--', 'docs/HANDOFF.md')
assert git('rev-parse', 'HEAD').strip() == head
print(git('commit', '-m', 'docs: preserve actual paper failure and split causal repairs'))
print(git('push', 'origin', 'main'))
print('MAIN', git('rev-parse', 'HEAD').strip())
