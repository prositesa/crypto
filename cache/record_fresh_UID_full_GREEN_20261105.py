from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/uid-peer-close';archive=root/'.cache/continuation-20261024/linux-archives/UID-PEER-INITIAL-CLOSE-REMEDY';label='UID-PEER-EXCLUSIVE-FULL-D4B'
r=json.loads((archive/('gate-'+label+'-result.json')).read_text(encoding='utf-8'));assert r['exit']==0 and r['acceptance_exit']==0 and r['source_unchanged'] and r['log_sha256']=='ee06d6e8ea26bfa005120e8042e7bab7cc9ab7e36e26abd62ad53d5dbbbb4166'
receipt=archive/'source/.cache/linux-gate'/label/'run-0001';summary=json.loads((receipt/'summary.json').read_text(encoding='utf-8'));assert summary['verdict']=='GREEN' and summary['findings']==[] and summary['counts']=={'pytest-A':{'passed':47109,'skipped':1},'pytest-B':{'passed':47109,'skipped':1}}
assert len(summary['policy']['allowed_nonwindows_skips'])==1 and 'router-target only' in next(iter(summary['policy']['allowed_nonwindows_skips']))
manifest=json.loads((archive/'manifest.json').read_text(encoding='utf-8'));assert manifest['head']=='d4b680e834df99ea5768eb213dead469d03776de'
for name in ['scripts/linux_uid_peer_fixture.py','tests/unit/scaffold/test_uid_peer_first_send.py']:assert hashlib.sha256((tree/name).read_bytes()).hexdigest()==manifest['files'][name]
out=root/'.cache/p6-full-closure/uid-peer-ready-race-20261105/fresh-full-GREEN-d4b';out.mkdir(exist_ok=False)
for name in ['summary.json','tools.log','pytest-A.log','pytest-B.log']:(out/name).write_bytes((receipt/name).read_bytes())
result='FRESHauthoritativeUID-PEER-EXCLUSIVE-FULL-D4B TERMINAL GREEN exactd4b/sourceheld/logee06d6e8: ToolsGREEN/A47109PASS1documentedrouterSI5skip/Bsame, strictfindings[]. No otherDockerchecks duringcontrolledrun; no changedlimits/defaults/ledger/store/timeout. Originalfull36480 RED3c9 A47108P1F/B47109P atnative_fill_rig journal.mark_sent BEFOREfaultbody preserved/causeUNKNOWN; newwholeGREEN doesNOTretroactivelyupgradeoldrun orprovepastresourcecause. Originalnative268PASS EACH+source52bbclosed/currentinput455eeclosed retained. Currentown2pins exactd4b, mainproductunchanged apartownfixture/coordpriority; actualPR96a5 ordinarymainintegration/source76ALLtracked beforethisdocs. Finalindependentreadiness/actualHEAD/size/expectedGHhead/verifiedordinarymerge pending; no whole5/6acceptance. Canonicalfresh-full-GREEN-d4b retainsalltool/nativeleg receipts, innerheadunknown unchanged/externald4bGitmanifest authoritative.'
def update(target):
 assert subprocess.check_output(['git','status','--porcelain'],cwd=target)==b''
 p=target/'docs/HANDOFF.md';raw=p.read_bytes();lines=raw.decode('utf-8').splitlines();hits=0
 for i,line in enumerate(lines):
  if line.startswith('- **P5/P6 native UID peer fixture initial-close repair CURRENT'):lines[i]='- **P5/P6 native UID peer fixture initial-close repair CURRENT (Rootp8 / win-naji; PR96DRAFT):** '+result;hits+=1
  elif line.startswith('| Native UID fixture initial peer close |'):
   c=line.split('|');c[3]=' '+result+' ';lines[i]='|'.join(c);hits+=1
  elif line.startswith('- ROOT current2026-11-05:'):
   line=line.replace('الاختبار السابق محفوظ وسببه مجهول','الاختبار السابق محفوظ وسببه مجهول').replace('والبوابة الكاملة الجديدة59205 تعمل دون بوابات Docker أخرى','والبوابة الكاملة الجديدة59205 نجحت47109 لكل ساق مع حفظ الإخفاق السابق').replace('بوابته الكاملة ما زالت تعمل','بوابته الكاملة الجديدة ناجحة');lines[i]=line+' '+result;hits+=1
  elif line.startswith('- **ROOT priority merge queue CURRENT'):
   lines[i]=line.replace('freshsameD4b AUTHORITATIVEexclusive59205 RUNNING/nootherDockerchecks','freshsameD4b AUTHORITATIVEexclusive59205 GREEN47109each ee06/sourceheld; original3c9RED/causeUNKNOWNpreserved, finalreadiness/expectedhead/verifiedmerge next')
 assert hits==3;assert p.read_bytes()==raw;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
 for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: record fresh authoritative UID gate green and preserve original failure'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=target,check=True)
update(tree);update(root)
head=subprocess.check_output(['git','rev-parse','HEAD'],cwd=tree,text=True).strip();(out/'terminal-record.json').write_bytes(json.dumps({'source':'d4b680e834df99ea5768eb213dead469d03776de','current_head':head,'full_gate':'GREEN','fresh_log':r['log_sha256'],'old_gate':'RED3c9/causeUNKNOWN','acceptance':'boundedfixturecomponent readyforfinalsource/head/scope review; phasefalse'},indent=2).encode('utf-8'));print(json.dumps({'head':head,'gate':'GREEN','eachpassed':47109}))
