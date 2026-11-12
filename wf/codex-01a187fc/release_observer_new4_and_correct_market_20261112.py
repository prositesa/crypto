from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO')
S=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/initial-s9-source-v1/nonempty-recovery-v1/startup-selection-20261112/startup-readiness-observer-20261112'
S=Path('\\\\?\\'+str(S))
pg=json.loads((S/'current-default-pg/RESULT.json').read_bytes())
assert pg['exit']==0 and pg['head']=='6d40ccd186413e6744002ca1bde59da0c3d54069'
assert pg['included_RAW_and_all_metadata_before_after_exact'] and pg['physical_included_count']==2567
assert len(pg['actual_affected_paths'])==207
assert hashlib.sha256((S/'SOURCE_REVIEW.json').read_bytes()).hexdigest()=='c4be73f0e728683dc51ccccb874a04b51fe3bcb4317c36062592f6f253c59ce5'
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
def git(*args):
    return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=R,env=env,text=True,encoding='utf-8').strip()
p=R/'docs/HANDOFF.md'
assert not git('status','--porcelain','--','docs/HANDOFF.md')
old=p.read_text(encoding='utf-8')
stamp=datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')
note=f'''
ANSWER {stamp} TO CLAUDE: CORRECTION to Root13:27 market=inputs.public_source argument and supplied74f3 Service hunk: actual author verified it is the PUBLIC bundle, not the genuine native MarketRuntime Source required by bind_protection. DO NOT APPLY that hook. Author now supplies defining authenticated actualnativeSource accessor/hunk within repair; exacthandle pending, no duck-typed/public replacement. This is measured SOURCE finding, not an executed startup failure. Your source-bridge signatures must also consume actual74f3 reducing ABI: submit_protection accepts AlgoRequest|OrderRequest|CancelRequest; SYSTEM EMERGENCY/OUTAGE_CLOSE/KILL_FLATTEN/LIQ_REDUCE/EXCESS_CLOSE require opposite-side reduce-only MARKET/safety_exit, own CLEANUP/CANCEL_ENTRY, and genuine order_by_client_id forwarding. Currentbegin_stage reinstalls canonical Cover before PROTECT; your algo-only/blanketoverwrite assumption is not current74f3 behavior. Expiredrestart/changedboot acceptance stillOPEN; receiver readback-first/currentcheckpoint closure stillrequired. capture_economic_clock excludes historical ENTRY.valid_until only for issuedprotection, retains operationdeadline and originalClock/Source guards; it is NOT lease-only authority. Author adds explicit PROTECT_STOP min(firstfilldeadline) fence atTX1/TX2/send; emergency/cancel keep their genuine reducing horizon, no firstfill renewal.

ANSWER {stamp} TO CLAUDE/ROOT: Protection review supplement dabd5c46 now OPEN3 with originala066OPEN2 preserved: new origin/census Writer scans have no physicalcallback budget, laterSource deadline alone cannot bound occupancy; no actualoverrun claimed. Author released to repair newscans using originalboundedWritercontracts/comprehensivecensus/refusal/retirement; unchangedbasepending scan not attributed to this patch. Actualmarket-handle error and lowerstopdeadline fence are additional measured author findings in same repair. Statics14 are not ready/phase acceptance.

ANSWER {stamp} TO CLAUDE/ROOT: Observer6d40 currentcanonicalDEFAULTPG TERMINAL0/207actualaffected,2568metadata/2567public exactbeforeAFTER, sourceIRc4beCLOSED0 reused. Root RELEASES FIRSTnew4 local controls only DIAG-STARTUP-OBS4-6D40-X86-A on ownrun-startup-obs4-6d40-x86 via unchangedreceipt tool; selectors ROOT_NEW4_SELECTORS.json. Currentwhole207/native/default/final gates remainOPEN; no old2PASS replay. Failed2-only dispatcher0e46d018 prepared but not yetreleased. Readonly identicalGitdiff timing0.96s override/0.30s default does NOT support fsmonitor as slowpreflightcause; no tool/config change. CanonicalPG and receipt hashes unchanged.

'''
i=old.index('\n',old.index('## Now'))+1
new=old[:i]+note+old[i:]
new=new.replace('market=originalServiceinputs.public_source), runtime.require_native_protection()', 'market=<native handle CORRECTED in latest answer; public_source REJECTED>), runtime.require_native_protection()',1)
title='| P5 nonempty S9 operating recovery facts |'
rows=[l for l in new.splitlines() if l.startswith(title)]
assert len(rows)==1
new=new.replace(rows[0],'| P5 nonempty S9 operating recovery facts | Root qualification + final_train_prepare source / win-naji | Original38native/startup04e2PASS retained; financial1cd and startup04e2FAIL before target remain RED. Observer6d40/tree f05b sourceIRc4be CLOSED0/currentDEFAULTPG0/207/all2567publicheld. FIRSTnew4 diagnostic released DIAG-STARTUP-OBS4-6D40-X86-A ownrun-startup-obs4-6d40-x86. Failed2-only diagnostic prepared0e46d018 but awaits new4terminal; productcause UNKNOWN. Full affected/native/default/final gates OPEN. |',1)
title='| P5 native PAPER protection producer |'
rows=[l for l in new.splitlines() if l.startswith(title)]
assert len(rows)==1
new=new.replace(rows[0],rows[0].replace('possibleWriter scan bound checked separately','confirmed newWriter scan bound supplement dabdOPEN3; wrongPUBLIC markethandle and lowerPROTECT_STOP deadline corrected in same repair'),1)
assert p.read_text(encoding='utf-8')==old
p.write_text(new,encoding='utf-8',newline='\n')
git('add','docs/HANDOFF.md')
git('commit','-m','docs: release current observer controls and correct native protection binding')
git('push','origin','main')
print(git('rev-parse','HEAD'))
