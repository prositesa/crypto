from pathlib import Path
import hashlib
import json
import subprocess
R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p6-control-native-tail';Q=R/'.cache/p6-full-closure/control-fallback-tail-count-v1';label='ROOT158-CONTROL4-2363'
receipt=R/'.cache/integration/receipts'/f'{label}.json';r=json.loads(receipt.read_text(encoding='utf-8'));head='2363d3cdc34a4724311baa555ceaf9832b866207'
assert r['exit']==0 and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED' and r['before']['head']==r['after']['head']==head
assert not r['before']['status_porcelain'] and not r['after']['status_porcelain']
run=W/'.cache/linux-gate'/label/'run-0001';summary=json.loads((run/'summary.json').read_text(encoding='utf-8'));p=summary['steps']['pytest-A']['report']
assert p['outcomes']=={'passed':106} and not p['failures'] and not p['skips'] and p['deselected']==0
raw=run/'pytest-A.log';lines=raw.read_text(encoding='utf-8').splitlines();observations=[json.loads(line.split('PREFIX16M-OBSERVATION ',1)[1]) for line in lines if 'PREFIX16M-OBSERVATION ' in line];assert len(observations)==1;obs=observations[0]
assert obs['captured_product_timeout_ms']==500 and obs['declared_historical_rows']==2048 and obs['capacity_bytes']==16*1024*1024 and obs['stop_durable_note_returned'] is True
assert obs['stop_original_note_io_ns']<=500_000_000
own=subprocess.check_output(['docker','ps','-a','-q','--filter','label=trader.linux-gate.label='+label],cwd=R).decode().splitlines();assert own==[]
exitproof=json.loads((Q/'NATIVE4_EXIT.json').read_text(encoding='utf-8'));assert exitproof=={'exit':0,'outer_source_tool_inputs_held':True}
record={'status':'ACTUAL_BOUNDED_NATIVE_LINUX_GREEN106_NOT_ARM_OR_WHOLE_PHASE','source':head,'label':label,'outcomes':p['outcomes'],'failures':p['failures'],'skips':p['skips'],'deselected':0,'identity':r['identity'],'raw_sha256':hashlib.sha256(raw.read_bytes()).hexdigest(),'receipt_sha256':hashlib.sha256(receipt.read_bytes()).hexdigest(),'own_label_cids_after':own,'actual_default_observation':obs,'ordering_clarification':'Four literalmodules; runtime modulefirst, casesinoriginalsourceorder (16MiBcasewithinit). Dispatchdescriptivewordfirst isnotfirstcase; originaltestsourceorder unchanged.','source_review':'E11CLOSED0 f6ba866d','hardening_qualification':'915ff32c fixed51roots/736closure/callees/catalogue inputs qualify noadditionalH1-H5specificreplay forsolepredicate; requiredwholeTrain7 gate remains.','remaining':'CurrentARMoriginalbaselineandcandidate/default500qualification, combinedTrain7full/native/review/verifiedmerge/build/deploy/phase5+6 acceptanceOPEN.'}
out=Q/'TERMINAL_NATIVE106.json';out.write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8');print(json.dumps({'status':record['status'],'passed':106,'stop_note_ms':obs['stop_original_note_io_ns']/1e6,'own_cids':own,'sha256':hashlib.sha256(out.read_bytes()).hexdigest()}))
