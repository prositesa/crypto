from pathlib import Path
import subprocess,json
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/reader-abort-snapshot';packet=root/'.cache/p6-full-closure/admin-reader-isolation-candidate-20261105/natural-producer-A';archive=root/'.cache/continuation-20261024/linux-archives/P5-READER-SNAPSHOT-A-REMEDY';label='P5-READER-SNAPSHOT-A-NEW44-OLD-ARM';r=json.loads((archive/(label+'-result.json')).read_text(encoding='utf-8'));assert r['exit']==0 and r['source_archive_identity_held_before_after']
receipt=tree/'.cache/linux-gate'/label/'run-0001';d=json.loads((receipt/'summary.json').read_text(encoding='utf-8'));assert d['verdict']=='GREEN' and d['router']['removed'] and d['steps']['pytest-B']['report']['outcomes']=={'passed':95}
out=packet/'native-remedy-ARM-9b995';out.mkdir(exist_ok=False)
for n in ['summary.json','router-pytest-B.log']:(out/n).write_bytes((receipt/n).read_bytes())
result='PR105DRAFT actual9b995 AFTERcausalprototype1fc7 ARM1FAILclosedFalse543fefea preserved, exactV2683558/WHOLE218test195d6 unchanged FIRSTARM44new+51oldReader=95PASS209a3ed6/source2046ZIPfbfa3f29/prepostheld/strictremovedtrue. Canonicalnative-remedy-ARM-9b995; safeactualSQLiteauthorizer denial/control/freshreader recovery allpassed, notfakeSQLdata. IR91f9 sourceCLOSED0/static2GREEN, actualnativebatch supplementpending. Source277/ALLtracked283vs5b beforelatestdocs; x86same95/currentfullgate/currentinputs/finalsize/expectedhead/verifiedmerge OPEN. Whole532/265consumer andC-SUBMITdebt separatepreserved; no actualAdmin/runtime/fullphaseclosure.'
p=tree/'docs/HANDOFF.md';lines=p.read_text(encoding='utf-8').splitlines();hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5 Store cancellable reader snapshots CURRENT'):lines[i]='- **P5 Store cancellable reader snapshots CURRENT (Rootp8 / win-naji; PR105DRAFT):** '+result;hits+=1
 elif line.startswith('| P5 Store cancellable reader snapshots |'):
  c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+' '+result;hits+=1
assert hits==3;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: record actual reader rollback remedy and existing native regressions'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=tree,check=True)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip();(out/'ROOT-NATIVE-REMEDY-PASS.json').write_bytes(json.dumps({'source_head':'9b9956751bef341690599d59b01e13cc4c30f93a','current_docs_head':head,'passed':95,'new':44,'old':51,'log':r['log_sha256'],'baseline':'1FAIL543fefea preserved','x86':'UNRUN','full_gate':'PENDING','canonical_pointer':'Root update afterPR96finalbase-frozen review/merge; no othercanonicalwriter'},indent=2).encode('utf-8'));print(json.dumps({'head':head,'ARM':95,'x86':'UNRUN'}))
