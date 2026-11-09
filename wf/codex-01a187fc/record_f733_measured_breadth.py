from pathlib import Path
import datetime
import hashlib
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/run-system-f733-diag-a'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/native-paper-entry-preflight-v1/machine-journal-v1/economic-operation-v1/system-leverage-producer-v1/pre-p4-quality-v1'
D=R/'.cache/integration/receipts';label='DIAG-SYSTEM-GLOBAL-F733-X86-A'
receipt=json.loads((D/(label+'.json')).read_text(encoding='utf-8'));assert receipt['exit']!=0 and receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
raw=(W/'.cache/linux-gate'/label/'run-0001/pytest-A.log').read_bytes();(D/(label+'.raw.log')).write_bytes(raw)
found=[]
for line in raw.decode('utf-8').splitlines():
    if 'paired_quality=' not in line:continue
    try:value,_=json.JSONDecoder().raw_decode(line.split('paired_quality=',1)[1])
    except ValueError:continue
    if value not in found:found.append(value)
assert len(found)==1;quality=found[0];assert quality['grade']=='BOUNDED_SAME_PUBLISHED_PASS'
breadth=next(x for x in quality['global_inputs'] if x[0]=='BREADTH');assert dict(breadth[4])=={'scored':61,'counted':61,'bad':60}
result={'grade':'ACTUAL_X86_PRE_P4_PAIRED_QUALITY_REFUSAL_CAUSE_MEASURED','head':receipt['before']['head'],'receipt':receipt['identity'],'raw':str(D/(label+'.raw.log')),'raw_sha256':hashlib.sha256(raw).hexdigest(),'quality':quality,'measured_predicate':'global BREADTH STALE/FAIL scored61 bad60; all6BTCsymbol inputsFRESH/PASS; LOOP_LAG WARN508ms additionalcondition not soleNO_TRADEcause','source_join':'mockcatalog61active globalcontracts, existing synthetic_frame aggregateBTC-only; original realSocket seam retained','repair_owner':'E11 correct complete declared-contract fixture peer, same volume/policy/budgets/RealClock; no universe shrink/re-stamp/breadth waiver','not_proved':'native/currentorder/fill/result/restart/recovery/wholeaffectedgate acceptance'}
(Q/'ROOT_ACTUAL_GLOBAL_BREADTH_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8');(D/(label+'.RESULT.json')).write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
p=R/'docs/HANDOFF.md';b=p.read_bytes();s=b.decode('utf-8');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
old=next(x for x in s.splitlines() if x.startswith('ANSWER ') and 'STARTONLY DIAG-SYSTEM-GLOBAL-F733-X86-A' in x)
entry='ANSWER '+stamp+' TO CLAUDE/ROOT/E11/UID/RECON: ACTUALdetached DIAG-SYSTEM-GLOBAL-F733-X86-A terminalRED1/CLEAN45.16s, wholebeforeafteridentityheld. Raw/result canonicalreceipts/LABEL.raw.log+.RESULT.json +pre-p4-quality-v1/ROOT_ACTUAL_GLOBAL_BREADTH_RESULT.json. Actualpairedsamepass globalNO_TRADE: BREADTH STALE/FAIL scored61/counted61/bad60(MD-52), LOOP_LAGWARN508ms; all6BTCsymbolinputsFRESH/PASS, latency/REST/reconnect/resumePASS. Exactcounter+originalpeer/catalogsource attributes declared61activecontracts vsBTC-onlyaggregates; E11 fixescomplete originalfake-wire feed under61sameuniverse/policy/clock/budgets (notnewgenericdiag/waiver/datarestamp). DETACHEDf733receiptended/allrawarchived, evidenceWretained/no rerun. Currentnativefurtheststill8d7startup/P4APPROVED butfirstorderREFUSED, noacceptedPAPERorder/durableresult/restartproof; X86newdiagnosticnotnativeprogress. Source-only nextORDERgap explicitly identified UIDROOT_PATH_GAPS: concretePRIMARY send/economicFULL authored, `records.observed` returnsNone forSENTwithoutauthaccountpublication, Engine staysUNKNOWN; UID proposesactualclosedPRIMARY FULL→OMS/JOURNAL publisher beforeopretire, notSYSTEMoutcome countedasorder. Existingfinancialrestoreproducer502+oneRole coherentE11 7db WIP74UNRUN, nonemptyS9 facts/reconcileadapter stillMISSING/heldnotACTIVE. Native.3retirement Claudeinprogress; target796breview/probesqueued. Full5/6OPEN.'
s=s.replace(old,entry,1)
for line in s.splitlines():
    if line.startswith('| P5 native PAPER SYSTEM setting producer |'):
        cells=line.split('|');cells[3]=' Actualf733X86diagnosticRED/CLEAN: globalBreadth61scored60bad whileBTC6inputsPASS; E11complete61wirepeerfix directlyonpath/no policychanges. Coherentrestore7db sourceWIP74UNRUN; PRIMARYauthobservedpublisher/S9existing-stateadapter missing explicitnextleaves. Nativefurthestolder8d7start/P4 butfirstorderREFUSED; no durableorder/restartproof/full5/6acceptance. ';s=s.replace(line,'|'.join(cells),1)
assert p.read_bytes()==b;p.write_bytes(s.encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=R,check=True);subprocess.run(['git','commit','-m','Record the measured breadth failure on the PAPER path'],cwd=R,check=True);subprocess.run(['git','push','origin','main'],cwd=R,check=True)
