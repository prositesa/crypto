from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO'); tree=root/'.claude/worktrees/gate-timeout-producer'
out=root/'.cache/p6-full-closure/p5-gate-timeouts-20261104/main-integration-eb236';out.mkdir(exist_ok=False)
def git(*args): return subprocess.check_output(['git',*args],cwd=tree)
unmerged=git('diff','--name-only','--diff-filter=U').decode().splitlines();assert unmerged==['docs/HANDOFF.md'],unmerged
for stage in (1,2,3): (out/f'HANDOFF-stage{stage}.md').write_bytes(git('show',f':{stage}:docs/HANDOFF.md'))
text=git('show','origin/main:docs/HANDOFF.md').decode('utf-8'); assert 'dbeb8f18' in text and '5814c160' in text
lines=text.splitlines(); result=' Currentmain integrated with all source/tests byte-exact f570; next include sharedUIDd4b dependency before authoritative full gate; no GREEN/review/merge inferred.'
for i,line in enumerate(lines):
 if line.startswith('- **P5 AM5 actual gate timeout producer'): lines[i]=line+result
 elif line.startswith('| P5 actual gate timeout producer |'):
  c=line.split('|');c[3]=c[3].rstrip()+result+' ';lines[i]='|'.join(c)
 elif line.startswith('- ROOT current2026-11-05:'): lines[i]=line+result
(tree/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True)
subprocess.run(['git','commit','-m','merge: qualify current main before gate timeout whole checks'],cwd=tree,check=True)
paths=git('diff','--name-only','f570718c88d5dcaac474b5d2f15b1cebdfd0bdbf','HEAD').decode().splitlines()
assert all(p in ('docs/HANDOFF.md','docs/spec/readme-answers.md') for p in paths),paths
(out/'input-qualification.json').write_bytes(json.dumps({'head':git('rev-parse','HEAD').decode().strip(),'delta_paths':paths,'all_product_source_tests_unchanged':True,'review_focused_evidence_retained':True,'whole_gate':'pendingUIDdependency'},indent=2).encode())
subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
