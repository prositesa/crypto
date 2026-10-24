from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024';archive=base/'linux-archives/P6-B5-SUBSET'
out=base/'p6-b5-subset-implementation/native-7b245735-root'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
manifest=json.loads((archive/'manifest.json').read_text(encoding='utf-8'));result=json.loads((archive/'P6-B5-NATIVE/result.json').read_text(encoding='utf-8'))
assert manifest['head']==result['head']=='7b245735112faef21578f7b08ab9814a8e47ce89'
assert result['exit']==0 and result['source_unchanged'] is True and result['log_sha256']=='16d9fe44400736695b0c06423820d477b9e967b832a4f5b1ffa290fb58e241e7'
assert len(manifest['files'])==1356
for name,digest in manifest['files'].items():assert sha(archive/'source'/name)==digest,name
log=archive/'P6-B5-NATIVE/run.log';assert sha(log)==result['log_sha256']
native=json.loads(next(x.removeprefix('LINUX-GATE-RESULT ') for x in log.read_text(encoding='utf-8').splitlines() if x.startswith('LINUX-GATE-RESULT ')))
report=native['steps']['pytest-B']['report'];assert native['machine']=='x86_64' and native['python']=='3.14.8'
assert report['outcomes']=={'passed':8} and report['exit_status']==report['deselected']==0 and not report['failures'] and not report['skips']
peer=base/'p6-b5-subset-implementation/kr4-source-review.json';assert sha(peer)=='9d5aa0a11b206d247c50b95f74d186f384e670d20e1a368552a9a10eb5a8f7e0'
out.mkdir();receipt={'head':manifest['head'],'source_files':1356,'all_pins_unchanged':True,'raw_sha256':sha(log),'native':native,'independent_source_peer_sha256':sha(peer),'acceptance':'ONLY_B5_NO_FILE_AND_STATIC_SUBSET_BINDING','prior_SI8_149_retained_except_one_changed_comparison_reverified_in_eight':True,'full_Phase6':False}
(out/'verification.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
note='''
- 2026-10-24, Codex01a16a93 ROOT / handoff_audit / kr4_review / win-naji: B5 migration8 CLOSED.
  ActualnativeLinuxx86_64/Python3.14.8 source7b2457351:8PASS/0fail/skip/deselect,1356pins unchanged,
  raw16d9fe44400736695b0c06423820d477b9e967b832a4f5b1ffa290fb58e241e7; immutableP6-B5-SUBSET
  ZIP5a99dadf34dd1bac46f812aa1ded9764ca7948ac47b28e6dc45f16fa453cbd7c. Independentpeer9d5aa0a11b206d247c50b95f74d186f384e670d20e1a368552a9a10eb5a8f7e0 clean.
  OnlyCodex-o removed, literalrawprofile/subsetmirrorpins added; all19productiondefinitions
  ASTexact, otherprovider/parser/prep/B6/SI8production/data retained. ROOT1existingFILEdigest
  updated withno kind/grantchange. SI8actual149 retained, only1changedcomparison reverified in8;
  no2327/145/97/70/128replay. Next claimedSI6Aserver/slots4 aftersuccesssync; no fullPhase6,
  realattest/IMAGE/release/ledger/watcher/contextadapter acceptance invented.
'''
heads={}
for place,branch in [(root/'.claude/worktrees/kimi-p6-chatgpt','kimi/p6-chatgpt-provider'),(root,'claude/project-status-remaining-dd262f')]:
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8');marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+note,1);old=next(x for x in after.splitlines() if x.startswith('| Phase6 B5 profile subset migration |'))
 row='| Phase6 B5 profile subset migration | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review; SAME PR13 | CLOSED boundedmigration: actualnative8PASS/1356pins exact/staticGREEN/peer9d5aa0; onlyCodex-o removal/literalmirrorpins. FullPhase6 remainsOPEN. |'
 after=after.replace(old,row,1);assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=place,check=True)
 assert git(place,'diff','--cached','--name-only')=='docs/HANDOFF.md'
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: close verified B5 no-file and subset migration'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
(out/'heads.json').write_text(json.dumps(heads,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'heads':heads,'verification_sha256':sha(out/'verification.json'),'actual_passed':8}),flush=True)
