from pathlib import Path
import subprocess,json
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/fresh-replay-validation';out=root/'.cache/p5-financial-load-diagnostic1/validation-remedy-candidate/main-integration-0a8';out.mkdir(exist_ok=False)
def git(*a):return subprocess.check_output(['git',*a],cwd=tree)
assert git('diff','--name-only','--diff-filter=U').decode().splitlines()==['docs/HANDOFF.md']
for n in (1,2,3):(out/f'HANDOFF-stage{n}.md').write_bytes(git('show',f':{n}:docs/HANDOFF.md'))
text=git('show','origin/main:docs/HANDOFF.md').decode('utf-8');lines=text.splitlines();result=' Actualpureb863 broaderaffected risk/context/architecture3478PASS x86/log4b3249eb, frozen2046 identityheld; nativefocused6each/review76eb retained, no native3478/fullgate claim. Currentmain inputmerge ONLYcoorddocs, all5pure source/test blobs exactb863; sharedUIDd4b dependency next beforecurrentwholegate. Composeda505 affected43x86PASS9eeedaa7/ARMpending separately, original5001PASS each retained.'
for i,line in enumerate(lines):
 if line.startswith('- **P5 financial decode/read-wait composition'):lines[i]=line+result
 elif line.startswith('| P5 fresh anchored financial replay producer |'):
  c=line.split('|');c[3]=c[3].rstrip()+result+' ';lines[i]='|'.join(c)
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+result
(tree/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True);subprocess.run(['git','commit','-m','merge: qualify current main and retain 3478 affected replay passes'],cwd=tree,check=True)
paths=git('diff','--name-only','b863e2db12b14aad27ca17b9de119f404af5d2dd','HEAD').decode().splitlines();assert set(paths)<={'docs/HANDOFF.md','docs/spec/readme-answers.md'},paths
(out/'qualification.json').write_bytes(json.dumps({'head':git('rev-parse','HEAD').decode().strip(),'delta':paths,'product_tests_all_exact_b863':True,'broad_x86':3478,'log_sha256':'4b3249ebf58cf39b9292fa11d530e9d6a17e1c12afecd3f1bbd410e7dfc3ce38','full_gate':'pendingUIDdependency'},indent=2).encode('utf-8'))
subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
