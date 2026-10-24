from pathlib import Path
import hashlib
import json
import subprocess

root=Path('C:/Users/NSDAA/CRYPTO');base=root/'.cache/continuation-20261024'
archive=base/'linux-archives/P6-SI6A-PROTOCOL'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(place,*args):return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=place,text=True,encoding='utf-8').strip()
manifest=json.loads((archive/'manifest.json').read_text(encoding='utf-8'))
result=json.loads((archive/'P6-SI6A-NATIVE/result.json').read_text(encoding='utf-8'))
assert manifest['head']==result['head']=='d0679be6c7c07e69b093812d9c5942d4dffd65ee'
assert result['exit']==0 and result['source_unchanged'] is True and result['log_sha256']=='7b91fdb1e4063fddecda330597a9c5a227b9c8da4cb11e37dc977c02de27a7bd'
for name,digest in manifest['files'].items():assert sha(archive/'source'/name)==digest,name
assert len(manifest['files'])==1356
log=archive/'P6-SI6A-NATIVE/run.log';assert sha(log)==result['log_sha256']
raw=log.read_text(encoding='utf-8');native=json.loads(next(x.removeprefix('LINUX-GATE-RESULT ') for x in raw.splitlines() if x.startswith('LINUX-GATE-RESULT ')))
report=native['steps']['pytest-B']['report']
assert native['machine']=='x86_64' and native['python']=='3.14.8'
assert report['outcomes']=={'passed':149} and report['exit_status']==report['deselected']==0 and not report['failures'] and not report['skips']
peer=base/'p6-si6a-protocol-profile/kr4-source-review.json'
assert sha(peer)=='fbc0ac31fb58834d0054526db8f039bbea12f3a226f0bf80f97059dc1f0aba40'
out=base/'p6-si6a-protocol-profile/native-d0679be6-root';out.mkdir()
(out/'verification.json').write_text(json.dumps({'source_head':manifest['head'],'source_files':1356,'all_pins_unchanged':True,'native_result':result,'native_machine':native['machine'],'native_python':native['python'],'actual_report':report,'independent_source_peer_sha256':sha(peer),'static_expected156_not_an_actual_count':True,'no_replay':True,'acceptance':'ONLY_PURE_PROTOCOL_PROFILE_AND_AFFECTED_CONTROLS','full_Phase6':False},indent=2),encoding='utf-8',newline='\n')
note='''
- 2026-10-24, Codex01a16a93 ROOT / handoff_audit / kr4_review / win-naji: SI6A protocol/profile149 CLOSED.
  ActualnativeLinuxx86_64/Python3.14.8 on d0679be6c:149PASS/0fail/skip/deselect, all1356sourcepins
  unchanged; raw7b91fdb1e4063fddecda330597a9c5a227b9c8da4cb11e37dc977c02de27a7bd,
  immutablearchiveP6-SI6A-PROTOCOL ZIPc8cb5858baff3795c9fb954007aa57c996984d7dca5ae59c5da0eb333fe759b1.
  Static156 was only a proposed estimate, not execution credit. Existingindependentkr4peerfbc0
  clean; authorrawbookkeeping2afe1e075ee129987323676316908f09098c0beab65447619ded7387eda494a0 is not
  anotherindependentreview. EightFILE manifestrows coherent; kinds/grants unchanged. Purecomponent
  accepted, no actualserver/IMAGE/attest/register/release proof invented. ClaimedB5fourpath migration
  inprogress on SAMEPR13, onlyaffectedargv/bindingchecks next. Old2327/145/97/70 cohorts retained.
  Phase4 CLOSED/MERGED; singleKR6gate18911 and E0gate53913 continue; fullPhase5/6 remainOPEN.
'''
heads={}
for place,branch in [(root/'.claude/worktrees/kimi-p6-chatgpt','kimi/p6-chatgpt-provider'),(root,'claude/project-status-remaining-dd262f')]:
 p=place/'docs/HANDOFF.md';before=p.read_text(encoding='utf-8')
 marker=next(x for x in before.splitlines() if x.startswith('## Now ('))+'\n'
 after=before.replace(marker,marker+note,1)
 old=next(x for x in after.splitlines() if x.startswith('| Phase6 B6/SI6A protocol/profile preparation |'))
 row='| Phase6 B6/SI6A protocol/profile preparation | win-naji; Codex01a16a93 ROOT / handoff_audit / kr4_review; SAME PR13 | Purecomponent CLOSED: actualnative149PASS,1356pins unchanged/staticGREEN/independentpeerfbc0. Realserver/IMAGE/custody/attestation/release/fullPhase6 OPEN; B5migration separate. |'
 after=after.replace(old,row,1)
 assert p.read_text(encoding='utf-8')==before
 p.write_text(after,encoding='utf-8',newline='\n')
 subprocess.run(['git','-c','core.fsmonitor=false','add','--','docs/HANDOFF.md'],cwd=place,check=True)
 assert git(place,'diff','--cached','--name-only')=='docs/HANDOFF.md'
 subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','docs: record actual native attestd protocol verification'],cwd=place,check=True)
 subprocess.run(['git','-c','core.fsmonitor=false','push','origin',branch],cwd=place,check=True)
 heads[branch]=git(place,'rev-parse','HEAD')
(out/'published-heads.json').write_text(json.dumps(heads,indent=2),encoding='utf-8',newline='\n')
print(json.dumps({'heads':heads,'verification_sha256':sha(out/'verification.json'),'actual_passed':149}),flush=True)
