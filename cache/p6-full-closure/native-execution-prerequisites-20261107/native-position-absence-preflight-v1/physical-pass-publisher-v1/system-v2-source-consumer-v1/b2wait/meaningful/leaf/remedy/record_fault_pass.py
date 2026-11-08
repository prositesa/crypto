from __future__ import annotations
import hashlib,json,subprocess
from pathlib import Path
W=Path('C:/Users/NSDAA/CRYPTO/.claude/worktrees/p5-native-reconciliation-runtime')
Q=Path(__file__).parent
tested='d916e8da688431c41d6c3944e9f5c0abd18e7fc3'
assert subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()==tested
assert subprocess.check_output(['git','status','--porcelain=v1'],cwd=W,text=True).strip()==''
raw=W/'.cache/linux-gate/ROOT-RECON-FAULT2-D916-ARM/run-0001/router-pytest-A.log'
data=raw.read_bytes()
report=json.loads(next(line.split('LINUX-GATE-RESULT ',1)[1] for line in data.decode('utf-8').splitlines() if line.startswith('LINUX-GATE-RESULT ')))
assert report['complete'] is True and report['steps']['pytest-A']['exit']==0
assert report['steps']['pytest-A']['report']['outcomes']=={'passed':2}
assert report['steps']['pytest-A']['report']['deselected']==0
assert report['steps']['pytest-A']['report']['skips']=={}
result={'grade':'ACTUAL_NATIVE_FAULT2_PASS_ROOT_DISPATCH_CONFIRMED_CLEAN','tested':tested,'product':'7f08ec0b009b7b2c4f02d80a7cce7e3b94af3beb','raw_sha256':hashlib.sha256(data).hexdigest(),'outcomes':{'passed':2},'actual_seconds':200.88,'report':report,'separate_qualified_counts':{'genuineNONE':1,'schema':11,'physical_fault':2,'distinct_total':14},'not_a_new14_run':True,'preserved':'All priorREDs/123asserts/original30s/product unchanged; aggregate Source/default/phase acceptance notclaimed.'}
(Q/'NATIVE_FAULT2_PASS.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
hf=W/'docs/HANDOFF.md'
text=hf.read_text(encoding='utf-8')
state=('SOURCE_WIP product7f/adbe+schema11unchanged, physicaltest799 tested d916. ACTUAL ROOT-RECON-FAULT2-D916-ARM PASS2/CLEAN/complete200.88s/0skip-deselect; samefaultsentinel cause+solequiescefailure and samecancelledlease/COMMIT/finalizedroot/installedtask/jobs/locks/stickyREAD_UNCONFIRMED all123asserts passed. '
       'Retained separateactualNONE1+schema11+fault2=14distinct boundedPASS, NOT new14run orwholeSourcegate. NATIVE_FAULT2_PASS links exactraw; original13RED2/9fPRIMARYRED/earliertimeouts preserved. '
       'Root testdelta reviewb636 CLOSED0_SOURCE and currentPG3 0d0a5801 GREEN159/CLEAN/allbeforeafterequal. No product/debt/30schange; originalNONE executableASTexact andschemafilebytes unchanged. '
       'NEXT ONE nonauthor UID ENTRY integratedsource review exacteb077f25/Qentry-full-v1 claimed/read-only6source+2whole tests, noUIDedits/native; Rootowns currentfinancial6/H1H5/gates/merges/deploy. '
       'HistoricalpriorFULL sourceproposal remainsOPEN/deferredwhile review; metadata16/currentaffectedunion/STREAMbootUnknown/default/fullgates/release/phase5+6OPEN. NormalSync91225LOCK_HELD/nooverride; newnormalSyncafterresultcarrier.')
prefixes=['SOURCE SYSTEM V2 CONSUMER CURRENT / recon_takeover / Root01a187fc / win-naji SAME156:','- **P5 E13/E17 native reconciliation runtime CURRENT:**','| P5 E13/E17 native reconciliation runtime | recon_takeover / Root01a187fc / win-naji SAME156 |']
lines=text.splitlines()
for prefix in prefixes:
    at=[i for i,line in enumerate(lines) if line.startswith(prefix)]
    assert len(at)==1
    lines[at[0]]=prefix+' '+state+(' |' if prefix.startswith('|') else '')
hf.write_text('\n'.join(lines)+'\n',encoding='utf-8')
subprocess.run(['git','diff','--check'],cwd=W,check=True)
subprocess.run(['git','add','--','docs/HANDOFF.md'],cwd=W,check=True)
subprocess.run(['git','commit','-m','Record native physical fault controls passing with retained debt'],cwd=W,check=True)
subprocess.run(['git','push','origin','HEAD'],cwd=W,check=True)
carrier=subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip()
assert subprocess.check_output(['git','diff','--name-only',tested,carrier],cwd=W,text=True).splitlines()==['docs/HANDOFF.md']
(Q/'FAULT_PASS_CARRIER.json').write_text(json.dumps({'tested':tested,'carrier':carrier,'changed_paths':['docs/HANDOFF.md'],'all_product_source_schema_and_testbytes_exact':True,'result_sha256':hashlib.sha256((Q/'NATIVE_FAULT2_PASS.json').read_bytes()).hexdigest(),'no_more_native_by_author':True},indent=2)+'\n',encoding='utf-8')
print(carrier)
