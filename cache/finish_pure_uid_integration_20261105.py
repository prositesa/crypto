from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/fresh-replay-validation'
out=root/'.cache/p5-financial-load-diagnostic1/validation-remedy-candidate/uid-integration-406';out.mkdir(exist_ok=False)
def git(*args):return subprocess.check_output(['git',*args],cwd=tree)
assert git('diff','--name-only','--diff-filter=U').decode().splitlines()==['docs/HANDOFF.md']
for n in (1,2,3):(out/f'HANDOFF-stage{n}.md').write_bytes(git('show',f':{n}:docs/HANDOFF.md'))
text=git('show','HEAD:docs/HANDOFF.md').decode('utf-8');lines=text.splitlines()
result=' SharedUIDfixture d4b ordinary dependency merge: ONLY scripts/linux_uid_peer_fixture.py and tests/unit/scaffold/test_uid_peer_first_send.py source added, exactd4b bytes. Source review52bb/native268each retained; its own full36480 stillRUNNING. PureReplay source/tests exactb863, x86affected3478/nativefocused6each/review76eb retained. Currentcombined authoritative full gate next; branch cannot merge before prerequisiteUID and its own fullGREEN/finalsize/currentinput/review qualification.'
for i,line in enumerate(lines):
 if line.startswith('- **P5 AM5 actual gate timeout producer'):lines[i]=line+result
 elif line.startswith('| P5 actual gate timeout producer |'):
  c=line.split('|');c[3]=c[3].rstrip()+result+' ';lines[i]='|'.join(c)
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+result
(tree/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True)
subprocess.run(['git','commit','-m','merge: include reviewed UID fixture prerequisite for whole gate'],cwd=tree,check=True)
paths=git('diff','--name-only','4061633be','HEAD').decode().splitlines();allowed=['docs/HANDOFF.md','scripts/linux_uid_peer_fixture.py','tests/unit/scaffold/test_uid_peer_first_send.py'];assert set(paths)==set(allowed),paths
for p in allowed[1:]:assert git('show','HEAD:'+p)==git('show','d4b680e834df99ea5768eb213dead469d03776de:'+p)
nums=git('diff','--numstat','origin/main','HEAD').decode();total=sum(int(x) for l in nums.splitlines() for x in l.split('\t')[:2]);assert total<=400,total
(out/'qualification.json').write_bytes(json.dumps({'head':git('rev-parse','HEAD').decode().strip(),'delta':paths,'UID_exact':True,'PureReplay_exact':True,'alltracked_vs_main':total,'merge_ready':False,'whole_gate':'next'},indent=2).encode('utf-8'))
subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
