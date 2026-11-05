from pathlib import Path
import subprocess,json,hashlib
root=Path('C:/Users/NSDAA/CRYPTO');tree=root/'.claude/worktrees/financial-read-wait'
out=root/'.cache/p5-financial-load-diagnostic1/snapshot-integration-20261105';out.mkdir(exist_ok=False)
def git(*args):return subprocess.check_output(['git',*args],cwd=tree)
assert git('diff','--name-only','--diff-filter=U').decode().splitlines()==['docs/HANDOFF.md']
for n in (1,2,3):(out/f'HANDOFF-stage{n}.md').write_bytes(git('show',f':{n}:docs/HANDOFF.md'))
text=(root/'docs/HANDOFF.md').read_text(encoding='utf-8');lines=text.splitlines()
result=' DEPENDENTCOMPOSITION2026-11-05: snapshot-owner actual95ff new13PASS EACH x864414c050/ARM5ff98768, fullsource2048/ZIP02ce identityheld/remoteremoved. Source-review008fc7CLOSED0 retained. Ordinarymerge into SAMEPR91 preserves original251test BYTES and500ms/zeroargfences, allfullstructural/canonical/cashfield checks. Next rerun ONLY originalfailedpositive500 on actualtarget+x86; earlier93709ARM11P1F/b79 retained. Combineddiff remainsSIZE_HELD until genuinepureproducer+snapshotdependencies merged/gated, no ready/phaseacceptance.'
for i,line in enumerate(lines):
 if line.startswith('- **P5 financial decode performance diagnosis'):lines[i]=line+result
 elif line.startswith('| P5 fresh anchored financial replay producer |'):
  c=line.split('|');c[3]=c[3].rstrip()+result+' ';lines[i]='|'.join(c)
 elif line.startswith('- ROOT current2026-11-05:'):lines[i]=line+result
(tree/'docs/HANDOFF.md').write_bytes(('\n'.join(lines)+'\n').encode('utf-8'))
subprocess.run(['git','add','docs/HANDOFF.md'],cwd=tree,check=True)
subprocess.run(['git','commit','-m','merge: compose owned snapshot replay with original bounded read'],cwd=tree,check=True)
packet=json.loads((root/'.cache/p5-financial-load-diagnostic1/snapshot-scope-candidate/packet.json').read_text(encoding='utf-8'))
for path,sha in packet['candidate_pins'].items():assert hashlib.sha256(git('show','HEAD:'+path)).hexdigest()==sha,path
p='tests/unit/service/test_financial_read_wait.py';assert git('show','HEAD:'+p)==git('show','02c4056685dff978ccca55de607f9675b873c48f:'+p)
changed=git('diff','--name-only','937090598854f2e4973057f20d1cf5269c60c111','HEAD').decode().splitlines();assert set(changed)==set(packet['candidate_pins'])|{'docs/HANDOFF.md'},changed
total=sum(int(x) for line in git('diff','--numstat','origin/main','HEAD').decode().splitlines() for x in line.split('\t')[:2])
(out/'composition-proof.json').write_bytes(json.dumps({'head':git('rev-parse','HEAD').decode().strip(),'changed':changed,'candidate_pins_exact':True,'original251_test_bytes_exact':True,'original500_unchanged':True,'alltracked_vs_main':total,'status':'SIZE_HELD_DEPENDENT_WIP','target500':'pending'},indent=2).encode('utf-8'))
subprocess.run(['git','push','origin','HEAD'],cwd=tree,check=True)
