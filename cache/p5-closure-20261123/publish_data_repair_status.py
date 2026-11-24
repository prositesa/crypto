"""Publish bounded runtime results and the reviewable draft without stale board replacement."""
from pathlib import Path
import subprocess

repo=Path('C:/Users/NSDAA/CRYPTO')
def git(*args):
    return subprocess.run(['git','-C',str(repo),*args],capture_output=True,text=True,check=True).stdout.strip()
assert git('branch','--show-current')=='main' and not git('status','--porcelain')
git('fetch','origin','main')
git('merge','--ff-only','origin/main')
head=git('rev-parse','HEAD')
path=repo/'docs/HANDOFF.md'
before=path.read_bytes()
lines=before.decode().splitlines(keepends=True)
found=set()
for i,line in enumerate(lines):
    if line.startswith('- **Current source:**'):
        lines[i]='- **Current P5 source:** carrier6b09955d0b, helper repair inprogress on codex/p5-economic-cut-20261124. Actual causal path advanced through conservative FULL recheck, atomic reservation, current guard view, paired PRIMARY funding clock, direct Source observation and durable PRIMARY RECORDED/ACKED; no phase qualification inferred. Next actual fixture must supply a genuinely crossing BTC book before expecting delayed BUY LIMIT fill. Prior noncross book82763.80/90 correctly did not fill LIMIT82760. All18 exits remain OPEN; helper lease excludes P6 schema blocks. Final coherent integration/gates/review/mutations/native/release remain.\n'
    elif line.startswith('- **ROOT-NATIVE-DATA-RESERVATION-20261124:**'):
        lines[i]='- **ROOT-NATIVE-DATA-RESERVATION-20261124:** Data nativeB257c terminated1527PASS/1FAIL; original archived/frozen removed. Measured same-size foreign ZIP overwrite32times:25 identical-stat false cache hits, actualctime step9999920ns. Fix5ec native history78/78GREEN, sourceclean/unchanged/officialcleanup. Root test3 reserved for next ready actual P5 PAPER path; final integrated Data native waits repairs. P7 owns its test2 claim; globalmax2, checkactualrunnerlocks beforelaunch. No RouterOS act needed.\n'
    elif line.startswith('| DATA-QUICK-SOURCE-20261124 |'):
        lines[i]='| DATA-QUICK-SOURCE-20261124 | Root Codex01a20925 | DraftPR215 carrier0f4ea93974. Corex86a755 B1606/A382 GREEN; native1527/1 RED preserved, measuredarchivefix native78GREEN. Six-mode actualstartup13GREEN. Reconcile source37GREEN but independentreviewOPEN2 +cacheconsumerupgrade underauthorrepair; Deribit HTTPErrorclosurefix changed-sourceDIAG running. Finalcoherent gates/review/officialdeploy pending; no new collector deployed. |\n'
        found.add('data')
    elif line.startswith('| DATA-HISTORY-SOURCE-20261124 |'):
        lines[i]='| DATA-HISTORY-SOURCE-20261124 | Root Codex01a20925 | Current saved50plan3408ZIPs306048977828bytes,493879701unpartitioned preserved; no relisting or longdownload replay. Measuredcoarsectime cachebug repaired5ec/native78GREEN with bounded physicaltickbarrier beforebyteverification; not a universal monotonicfileversion through clockrollback. Reconciler sealedmark/indexconsumerupgrade pending. Longhistory starts officialnightloop after finaldeploy. |\n'
    elif line.startswith('| P5-ECONOMIC-CUT-20261124 |'):
        lines[i]='| P5-ECONOMIC-CUT-20261124 | Root Codex01a20925 / p5_waveb_core helper | Actual FULLrecheck+reservation/guard and PRIMARY pairedfunding/directobservation/durablestate nowprogressRECORDED/ACKED in causalDIAG. Canceled snapshotidentityauth removednarrowly; realTask/actor/order/sourceguardskept. Current fixture expectedfillfromnoncrossbook; approved externalBTCpeer −4.00 atnormalrefresh withreal U/u/pu andBookViewcondition, no forcedfill/model/clock write. Helpernotintegrated/qualified; sharedfixtureconsolidation/nativefirstreadypriority remain. |\n'
        found.add('p5')
assert found=={'data','p5'} and path.read_bytes()==before and git('rev-parse','HEAD')==head
path.write_text(''.join(lines),encoding='utf-8',newline='')
git('add','docs/HANDOFF.md')
git('diff','--cached','--check')
git('commit','-m','docs: record measured native archive repair and current P5 progress')
git('push','origin','main')
print(git('rev-parse','HEAD'))
