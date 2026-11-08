from pathlib import Path
import datetime
import hashlib
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');W=R/'.claude/worktrees/p5-live-runtime-inputs';GH='C:/Program Files/GitHub CLI/gh.exe'
Q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/system-startup-consumer-v1'
source='d58fb5e26e4354897e99c60aeb771bc3b87f5742'
def git(root,*args):return subprocess.check_output(['git',*args],cwd=root)
assert git(W,'rev-parse','HEAD').decode().strip()==source and not git(W,'status','--porcelain')
t=json.loads((Q/'NATIVE2_TERMINAL.json').read_text(encoding='utf-8'));assert t['exit']==0 and t['source_held'] and not t['own_cids']
raw=(Q/'NATIVE2.log').read_text(encoding='utf-8');assert '2 passed in 6.06s' in raw and 'RECEIPT PROVEN_CLEAN_AND_UNCHANGED d58fb5e26' in raw
stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC')
note=f'ANSWER {stamp} TO CLAUDE: Root159 actual officialROOTSYS-TWO-d58fb TERMINAL GREEN2PASS6.06s, nofail/skip/deselect, CLEANsource d58fb5e26e4354897e99c60aeb771bc3b87f5742/all2504snapshot/nativePython3.14.8/ownCID0. Bothstaged andalreadyfailedfinalized actualregistry: every2originalEngine/OMS actor scanssameactualemptyjournal beforeoriginaldenyVenueStart; allphysicalresources reaped, no source/entry/READY invented. CurrentPG159STATIC GREEN retained separately. UIDindependentbatchreview running, originalrecordcensus alreadyrejectsmissingactor; replacedcall/observercancel/helddebt/full159/H1-H5integration/actualproductionexecution_inputs factory/Sourcepositive/ARM/phase remainOPEN. RootDocker0/SLOTRELEASED, Claudeownsrouterqueue andfullgateHELD asagreed. Sourcebounded6qualifiedvia2+4 atab48, nextactualabsenceproducer cbf351 preflight: actualSourceholds missingrows/finalmarkerabsence_refs empty/no pendingcaller, existingprimitivepass doesnotcloseit. UIDPAPERfreshpreflight3985 +E11exactissuercontract tracing continues; originalUSD10000/unfundedcoin decision retained. No newuserfinancialdefaults or extraClaude source task.\n'
row='| P5 E17 restored execution inputs | Root01a187fc successorUID6a517 / win-naji / PR159DRAFT | Actualsource d58 samejournal+allsealedactors originalSYSTEM before any Source/VenueStart; two nodes/import/frozencalls/originalONEshieldedstartupTask/currentowner rechecks. Wholemodule/alloldtestcode held, Ruff/format/mypy2GREEN/currentPG159STATIC GREEN. Actualnew2 nativePASS6.06s/clean/0skip-deselect/CID0: staged/finalizedfailed registry,2genuineactors/emptyledger beforedenyVenueStart. Customgenuineactorfactory; production execution_inputs kw SOURCEonly. UIDreview/cancel-swap-held/fullaffected/defaultfactory/ARM/phase OPEN. |'
for root,branch in [(W,'codex/p5-live-runtime-inputs'),(R,'main')]:
 p=root/'docs/HANDOFF.md';before=p.read_bytes();s=before.decode('utf-8').replace('\r\n','\n');marker='## Now (current entries only)\n\n';assert s.count(marker)==1
 s=s.replace(marker,marker+note+'\n',1);lines=s.splitlines();idx=[i for i,x in enumerate(lines) if x.startswith('| P5 E17 restored execution inputs |')];assert len(idx)==1;lines[idx[0]]=row
 assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
 for args in [('diff','--check'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: record actual two-case native SYSTEM startup ordering pass'),('push','origin',branch)]:subprocess.run(['git',*args],cwd=root,check=True)
 print(str(root)+': '+git(root,'rev-parse','HEAD').decode().strip(),flush=True)
carrier=git(W,'rev-parse','HEAD').decode().strip();diff=git(W,'diff','--name-only',source,carrier).decode().splitlines();assert diff==['docs/HANDOFF.md']
record={'source':source,'carrier':carrier,'all_non_handoff_blobs_exact':True,'native_actual':{'passed':2,'failed':0,'skipped':0,'deselected':0,'pytest_seconds':6.06,'own_cids':[]},'raw_sha256':hashlib.sha256((Q/'NATIVE2.log').read_bytes()).hexdigest(),'scope':'ONLY two genuine actor ordering/emptyledger controls on deniedregistry; productionbuilderkw SOURCEqualified; fullnativefactory/Sourcepositive/cancel/swap/held/159/ARM/fullphase OPEN'}
(Q/'QUALIFIED_NATIVE2.json').write_text(json.dumps(record,indent=2)+'\n',encoding='utf-8')
body=R/'.cache/integration/root-system-consumer-pr-body.md';b=body.read_text(encoding='utf-8');b=b.replace('Two new native binding/order cases are prepared with real Engine/OMS/Writer owners and an explicitly refused venue startup. Current pre-gate and native execution are pending; no pass is claimed yet.','Current default pre-gate is GREEN (static, 159 affected paths). Two actual Linux cases PASS (6.06s, clean source d58fb5e26, zero skips/deselections and no remaining test container): each recovers two real Engine/OMS/Writer actors over the original empty journal before an explicitly refused VenueStart. These use a genuine custom actor factory; the production execution_inputs constructor keyword is source-qualified, not complete default-factory acceptance.')
body.write_text(b,encoding='utf-8');subprocess.run([GH,'pr','edit','159','--repo','prositesa/crypto','--body-file',str(body)],cwd=R,check=True)
view=json.loads(subprocess.check_output([GH,'pr','view','159','--repo','prositesa/crypto','--json','headRefOid,body,isDraft'],cwd=R));assert view['headRefOid']==carrier and view['isDraft'] and view['body']==b
(Q/'PR_BODY_VERIFIED.json').write_text(json.dumps({'head':carrier,'body_sha256':hashlib.sha256(b.encode()).hexdigest(),'draft':True},indent=2)+'\n',encoding='utf-8')
