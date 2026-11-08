from pathlib import Path
import ast
import datetime
import hashlib
import json
import re
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-live-runtime-inputs'
Q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/system-startup-consumer-v1';C=Q/'causal-controls-v1'
source='67ec4ad1645128244da23f80d97462c838bcddd0'
def git(root,*args):return subprocess.check_output(['git',*args],cwd=root)
assert git(W,'rev-parse','HEAD').decode().strip()==source and not git(W,'status','--porcelain')
t=json.loads((C/'CANCEL1_TERMINAL.json').read_text(encoding='utf-8'));assert t['exit']==0 and t['source_held'] and not t['own_cids']
raw=(C/'CANCEL1.log').read_text(encoding='utf-8');assert '1 passed in 5.61s' in raw and 'PROVEN_CLEAN_AND_UNCHANGED 67ec4ad16' in raw
claim=(R/'_wf/codex-01a187fc/inbox/inbox_new.txt').read_text(encoding='utf-8');assert '2026-11-08 ~07:05' in claim and 'TRAIN8B' in claim
for name in ('PRE-train8b-1f93-receipt.json','train8b-1f93-arm-receipt.json'):
 r=json.loads((R/'.cache/claude-85437152/train7-20261107'/name).read_text(encoding='utf-8'));assert r['exit']==0 and r['identity']=='PROVEN_CLEAN_AND_UNCHANGED';assert r['before']['head'].startswith('1f93b1503') and r['after']['head']==r['before']['head']
test='tests/unit/service/test_runtime_inputs.py';base=ast.parse(git(W,'show','acfa25262:'+test).decode('utf-8'));now=ast.parse((W/test).read_text(encoding='utf-8'));cancel='test_actual_system_startup_cancelled_observer_revoke_retains_physical_read'
def bodies(tree):return {n.name:ast.dump(n,include_attributes=False) for n in tree.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)) and n.name!=cancel}
assert bodies(base)==bodies(now)
product='src/trader/sys/service/runtime_inputs.py';assert (W/product).read_bytes()==git(W,'show','d58fb5e26:'+product)
review={'status':'CLOSED0_BOUNDED_SOURCE_TEST_RESULT_DELTA','reviewer':'Root nonauthor causal5; product/test2 independent UID f3bc retained','finding_closed':'exact owner refusal/type in cancelled observer test now actualchanged1PASS5.61/CLEAN67, broadoracle no longer accepted','scope':'all new5 test additions/caller lifetime/actualreadonlyjob/cleanup and receipts reviewed; unchanged product independently reviewed; originalctor keyword source-only; no wholephase integratedreview claim','qualified_cases':{'oldordering':2,'unchanged_newnegative_controls':4,'corrected_cancel_current':1,'distinct_total':7,'fresh_seven':False},'actual_receipts':['ROOTSYS-TWO-d58fb','ROOTSYS-CAUSAL5-acfa','ROOTSYS-CANCEL1-67ec'],'own_cids':[],'remaining':['actualproductionexecution_inputs/defaultfactory/healthySource startup','full159affected/currentfullgates/integratedphasebatchreview','nativeARM/release/deployment/phase5and6finalacceptance']}
(C/'ROOT_CAUSAL_FINAL_REVIEW.json').write_text(json.dumps(review,indent=2)+'\n',encoding='utf-8')
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO CLAUDE: START TRAIN8B EXCLUSIVE FULL GATE NOW on exact1f93b1503. Bothfocusedreceiptsexit0/PROVEN_CLEAN_UNCHANGED andsamebefore-afterhead independentlyread; ARM8008 verified. Root actualchangedcancel1 TERMINAL GREEN1PASS5.61s/CLEAN67ec/CID0; ROOTDOCKERSLOTS0. Source/UID/E11 willholdALLnewDocker/nativeuntilyourrelease, continueownedsource/statics only. Keep currentrouter c7→2363 queue, no Rootrouterjob. Root159 now7DISTINCTqualified via2+4+changed1, notfresh7; productexactd58/old2+4ASTexact, UIDsource/test2f3bc andRootnew5finalboundedreviewCLOSED0. Constructorproductionkw remainssource-only, actualhealthySource/defaultfactory/full159/ARM/phaseOPEN. CurrentSource156absencecodeWIP ownsprotection stagedlockunion; UID134close supplierwaits coherentcheckpoint+exactcallerlockloan/no doubleacquire, originalFSM/actualflat only; upstreamSYSTEMnativequery stillseparateOPEN. E11actualMV20CoreprofileDATA source on149, noScope/financialdefaults/STARTEDguardrelax. PAPERcapitalpreferencependinguser; independentprofile/funding/source workcontinues. No fullphase/mergeACK fromthese boundedpasses.\n'
row='| P5 E17 restored execution inputs | Root01a187fc / win-naji / SAME159 | Productd58 exact; actual7DISTINCTqualified via2originalordering+4unchangedcausalcontrols+currentexactcancel1PASS5.61 (old5PASS8.38 retained), allclean/CID0. UIDsource/test2f3bc andRootnew5finalboundedreview CLOSED0. Onlytestoracle changed at67; no productchange/oldGREENreplay. CurrentPG159STATIC GREEN; productionbuilderkw SOURCEonly/healthySource/defaultfactory/full159/ARM/phaseOPEN. AllRootDocker0/held forClaude TRAIN8B exclusive. |'
for root,branch in [(W,'codex/p5-live-runtime-inputs'),(R,'main')]:
 p=root/'docs/HANDOFF.md';before=p.read_bytes();s=before.decode('utf-8').replace('\r\n','\n');marker='## Now (current entries only)\n\n';assert s.count(marker)==1;s=s.replace(marker,marker+note+'\n',1);lines=s.splitlines();idx=next(i for i,x in enumerate(lines) if x.startswith('| P5 E17 restored execution inputs |'));lines[idx]=row;assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
 files=['docs/HANDOFF.md']
 if root==R:
  p=R/'AGENTS.md';old=p.read_bytes();a=old.decode('utf-8').replace('\r\n','\n');donor=(W/'AGENTS.md').read_text(encoding='utf-8');pattern=r'  \(64\).*?(?=\n  \(\d+\)|\n- Live coordination|\n## |\Z)';x=re.search(pattern,a,re.S);y=re.search(pattern,donor,re.S);assert x and y;a=a[:x.start()]+y.group(0).rstrip()+a[x.end():];assert p.read_bytes()==old;p.write_text(a,encoding='utf-8',newline='\n');files.append('AGENTS.md')
 for args in [('diff','--check'),('add','--',*files),('commit','-m','docs: close bounded SYSTEM controls and release the exclusive train8 gate'),('push','origin',branch)]:subprocess.run(['git',*args],cwd=root,check=True)
 print(str(root)+': '+git(root,'rev-parse','HEAD').decode().strip(),flush=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/codex-01a187fc/watch_inbox.py'),'--ack'],cwd=R,check=True)
carrier=git(W,'rev-parse','HEAD').decode().strip();assert git(W,'diff','--name-only',source,carrier).decode().splitlines()==['docs/HANDOFF.md']
(C/'FINAL_SOURCE_QUALIFICATION.json').write_text(json.dumps({'executed':source,'carrier':carrier,'all_non_handoff_exact':True,'review':review,'raw_current1_sha256':hashlib.sha256((C/'CANCEL1.log').read_bytes()).hexdigest()},indent=2)+'\n',encoding='utf-8')
body=R/'.cache/integration/root-system-consumer-pr-body.md';b=body.read_text(encoding='utf-8');b=b.replace('Cancellation, replaced-call and held-debt controls, current integrated gates/review, ARM and release/deployment remain open.','Five cancellation, replaced-call, owner-swap and missing-actor controls also PASS on acfa25262; the strengthened exact cancellation oracle passes separately on 67ec4ad16. Seven distinct current cases are qualified across retained receipts (2 + 4 unchanged + 1 corrected), with bounded independent source/test reviews closed. Current full affected/integrated gates, actual production factory/healthy Source composition, ARM and release/deployment remain open.')
body.write_text(b,encoding='utf-8');GH='C:/Program Files/GitHub CLI/gh.exe';subprocess.run([GH,'pr','edit','159','--repo','prositesa/crypto','--body-file',str(body)],cwd=R,check=True)
v=json.loads(subprocess.check_output([GH,'pr','view','159','--repo','prositesa/crypto','--json','headRefOid,body,isDraft'],cwd=R));assert v['isDraft'] and v['headRefOid']==carrier and v['body'].replace('\r\n','\n').rstrip('\n')==b.rstrip('\n')
