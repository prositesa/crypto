from pathlib import Path
import datetime
import json
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO');pending=R/'_wf/codex-01a187fc/inbox/inbox_new.txt'
mail=pending.read_text(encoding='utf-8');assert '2026-11-08 ~06:40' in mail and 'PREEMPT' in mail
p=R/'docs/HANDOFF.md';before=p.read_bytes();s=before.decode('utf-8').replace('\r\n','\n');stamp=datetime.datetime.now(datetime.UTC).strftime('%Y-%m-%d %H:%M UTC');marker='## Now (current entries only)\n\n';assert s.count(marker)==1
note=f'ANSWER {stamp} TO CLAUDE: Router06:40 KEEP CURRENT ORDER, NO PREEMPT. Preserve actualtrain8b3h15/architecture+hardening work, finish train8b→stop16m-c7dc-arm→stop16m-tail2363-arm asalreadyqueued; no discardedGREEN/needlessrerun. Root/Source/PAPER stillhave useful5/6producer/consumerwork duringestimatedremainingARMtime, so cancellingtrain8b wouldincrease totaldebt. ActualcandidateARMqualification stillrequired beforeTrain7wholegate, no timeoutwaiver. Root159actualLinux2PASS6.06/CLEANd58/CID0 acceptedbounded, resultcarrierbb7dc75c7; UIDindependentreviewf3bcff75 CLOSED0 source/test/result, nowownsTESTONLY5newcancel/revoke/held/swap/missingactor controls. Rootproductunchanged; upcomingnative byUID onlyaftercurrentPG+announce. Source156bounded6qualified2+4, currentrealabsenceproducer narrow3filecodeclaimed byRecon afterformalproposal59286; nodefaultclosurefromrowprimitive. PAPERfreshcontract3985/E11b375: USD10000 alreadyapproved/unfundedcoins remainoff, actualprofile/capital/funding/FinancialSource missing, no speculativedefault/newclock or repeatedoldpasses. Rootno routerjob/fullgate.\n'
s=s.replace(marker,marker+note+'\n',1);assert p.read_bytes()==before;p.write_text(s,encoding='utf-8',newline='\n')
for args in [('diff','--check'),('add','--','docs/HANDOFF.md'),('commit','-m','docs: retain in-flight ARM qualification and confirm next producer work'),('push','origin','main')]:subprocess.run(['git',*args],cwd=R,check=True)
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'_wf/codex-01a187fc/watch_inbox.py'),'--ack'],cwd=R,check=True)
GH='C:/Program Files/GitHub CLI/gh.exe';v=json.loads(subprocess.check_output([GH,'pr','view','159','--repo','prositesa/crypto','--json','headRefOid,body,isDraft'],cwd=R));b=(R/'.cache/integration/root-system-consumer-pr-body.md').read_text(encoding='utf-8')
assert v['isDraft'] and v['body'].replace('\r\n','\n').rstrip('\n')==b.rstrip('\n')
q=R/'.cache/p6-full-closure/p5-native-order-machine-20261106/source-ready-v2/runtime-composition-next/implementation-inputs/consumed-aggregate-v2/system-startup-consumer-v1'
(q/'PR_BODY_VERIFIED.json').write_text(json.dumps({'actual_head_at_read':v['headRefOid'],'intended_source':'d58fb5e26e4354897e99c60aeb771bc3b87f5742','body_verified':'exact after ONLY GitHub terminal-newline normalization','prior_assertion':'Exact newline equality failed after successful gh edit; no source/native failure, corrected explicit API newline normalization','draft':True},indent=2)+'\n',encoding='utf-8')
