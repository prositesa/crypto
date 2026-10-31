from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO');WORK=Path('C:/Users/NSDAA/.codex/worktrees/p6-status-intent/CRYPTO');HERE=Path(__file__).resolve().parent
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*a):return subprocess.check_output(['git',*a],cwd=WORK,encoding='utf-8').strip()
assert git('branch','--show-current')=='codex/p6-status-intent' and git('rev-parse','HEAD')=='a7f2833a8fe11e9c084579bc596081214c3dfe96' and not git('status','--porcelain')
assert sha(HERE/'READY.json')=='1eb3e842965908cf2ccbc5f298095af1467b7e665048edbeb5ca8a38691b6e4a'
ready=json.loads((HERE/'READY.json').read_text(encoding='utf-8'));inputs=json.loads((HERE/'inputs.json').read_text(encoding='utf-8'))
for n,pin in ready['evidence_sha256'].items():assert sha(HERE/n)==pin,n
for n,pin in ready['source_pins'].items():assert sha(HERE/'files'/n)==pin,n
subprocess.run(['git','fetch','origin','main'],cwd=WORK,check=True)
branch='codex/si5-session-secret-echo';assert subprocess.run(['git','show-ref','--verify','--quiet','refs/heads/'+branch],cwd=WORK).returncode==1
subprocess.run(['git','switch','-c',branch,'origin/main'],cwd=WORK,check=True)
for n,pin in ready['before_CAS'].items():assert sha(WORK/n)==pin,n
diffs={n:dict(expected=pin,actual=sha(WORK/n)) for n,pin in inputs['readonly_dependencies'].items() if sha(WORK/n)!=pin}
assert set(diffs)<= {'pyproject.toml'},diffs
test='tests/safebox/gate/test_websock.py';(WORK/test).write_bytes((HERE/'files'/test).read_bytes())
adoption=dict(format='si5.auth-echo-parent-causal-tests-adoption.v1',preserved_PR70_head='a7f2833a8fe11e9c084579bc596081214c3dfe96',same_managed_WT_reused=True,branch=branch,base=git('rev-parse','HEAD'),test_sha256=sha(WORK/test),production_unchanged=sha(WORK/'src/trader_safebox/gate/websock.py')==ready['before_CAS']['src/trader_safebox/gate/websock.py'],readonly_input_differences=diffs,statics='P6 packet has different pyproject; actual-main-config scoped static qualification NEXT, no inherited config acceptance.',native='FIRST baseline-compatible TLS40 ONLY NEXT; repair-only5 bodies not selected and no new production symbol imported at collection.',phase_closed=False)
(HERE/'parent-causal-adoption.json').write_text(json.dumps(adoption,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
for i,l in enumerate(lines):
    if l.startswith('| P5 SI5 session authentication echo boundary |'):lines[i]='| P5 SI5 session authentication echo boundary | ROOT01a187fc / win-naji; codex/si5-session-secret-echo | Same managed PR70 worktree reused on NEW ordinary branch from actual main; preserved PR70 ref a7f2833 intact. READY1eb3 causal tests adopted; actual production websock512cc held unchanged. FIRST TLS40 baseline native NEXT; repair-only5 not selected. Actual main pyproject differs from P6 packet, scoped main-config statics NEXT; all other ten readonly dependencies held. Separate bugfix goal, no actual credentials/venues/LIVE/phase pass. |'
    if l.startswith('- **Phase5 CURRENT FULL CLOSURE'):lines[i]+=' SI5 KIMI-SI5-WS-01 separate ordinary branch codex/si5-session-secret-echo now claimed and tests-only causal baseline adopted; original production512cc unchanged, selected40 firstnative NEXT, main-config statics required. Original PR70 a7f2833 ref preserved; no P6 source takeover in this WT.'
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','add',test,'docs/HANDOFF.md'],['git','commit','-m','test(si5): capture private-session authentication echo boundary regressions'],['git','push','-u','origin',branch]]:subprocess.run(args,cwd=WORK,check=True)
print(json.dumps(dict(head=git('rev-parse','HEAD'),branch=branch,config_differences=diffs,production_unchanged=True,native='UNRUN')),flush=True)
