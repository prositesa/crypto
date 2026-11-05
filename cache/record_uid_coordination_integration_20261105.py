from pathlib import Path
import subprocess,json
root=Path('C:/Users/NSDAA/CRYPTO');out=root/'.cache/p6-full-closure/uid-peer-ready-race-20261105/current-coordination-integration-20261105';proof=json.loads((out/'source-proof.json').read_text(encoding='utf-8'))
meta=json.loads(subprocess.check_output(['C:/Program Files/GitHub CLI/gh.exe','pr','view','96','--repo','prositesa/crypto','--json','headRefOid,isDraft,autoMergeRequest'],encoding='utf-8'));assert meta['headRefOid']==proof['head'] and meta['isDraft'] and meta['autoMergeRequest'] is None
(out/'publish-receipt.json').write_bytes(json.dumps({'first_push':{'exit':1,'detail':'checked subprocess stopped; stderr not retained, no cause inferred'},'retry_push':{'exit':0,'porcelain':'247d74ff6..a5bffa2e4 ordinary fast-forward'},'actual_github':meta,'gate':'PENDING59205; no readiness implied'},indent=2).encode('utf-8'))
p=root/'docs/HANDOFF.md';raw=p.read_bytes();lines=raw.decode('utf-8').splitlines();result=' ActualPR96currentmain coordinationordinarymergea5bffa2e4 nowGitHubverifiedDRAFT/nullautoMerge; ALLtracked76 vs900e (source27+whole43test+coord6), own2sourceexactd4b. ConflictHANDOFF3stages preserved/cachecurrent-coordination-integration; readmepriorityonly455ee sourcequalification. Firstpushcheckedexit1 stopped, ordinaryretrypush0/GitHubheadverified; no hiddenfallthrough. Freshsourcegate59205PENDING/nootherDockerchecks; archiveuntouched, oldwholeRED/causeUNKNOWN remain. FinalactualfreshGREEN/currenthead/size/independentreview/verifiedmerge mandatory.';hits=0
for i,line in enumerate(lines):
 if line.startswith('- **P5/P6 native UID peer fixture initial-close repair CURRENT'):
  lines[i]=line+result;hits+=1
 elif line.startswith('| Native UID fixture initial peer close |'):
  c=line.split('|');c[3]=c[3].rstrip()+result+' ';lines[i]='|'.join(c);hits+=1
 elif line.startswith('- ROOT current2026-11-05:'):
  lines[i]+=' PR96 دُمجت وثائق التنسيق الحالية في فرعه مع حفظ المصدر نفسه، وحجمه76، وبوابته الكاملة ما زالت تعمل.';hits+=1
assert hits==3;assert p.read_bytes()==raw;p.write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
for args in [['git','add','docs/HANDOFF.md'],['git','commit','-m','docs: record verified UID coordination merge without gate readiness claim'],['git','push','origin','HEAD']]:subprocess.run(args,cwd=root,check=True)
