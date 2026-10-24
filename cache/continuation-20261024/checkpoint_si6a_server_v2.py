from pathlib import Path
import hashlib
import json
import subprocess
import tomllib

root=Path('C:/Users/NSDAA/CRYPTO'); base=root/'.cache/continuation-20261024'
tree=root/'.claude/worktrees/kimi-p6-chatgpt'; out=base/'p6-si6a-server-component/root-checkpoint-v2'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def git(*args): return subprocess.check_output(['git','-c','core.fsmonitor=false',*args],cwd=tree,text=True,encoding='utf-8').strip()
ready=base/'p6-si6a-server-component/v2/source-ready.json'
assert sha(ready)=='d14491903b623c84e88de322019296f54f7283794033a93a18d918d233d30de8'
data=json.loads(ready.read_text(encoding='utf-8')); pins=data['owned4_pins']
assert git('rev-parse','HEAD')=='9876480326690448c60f63175fceedc387b03559'
assert not git('diff','--cached','--name-only')
changed=set(git('diff','--name-only').splitlines())
assert changed==({'src/trader_safebox/data/MANIFEST.toml','tests/architecture/rules/scope_sb.py'} if out.exists() else set())
for name,digest in {**pins,**data['preserved_dependency_pins']}.items(): assert sha(tree/name)==digest,name
manifest=tree/'src/trader_safebox/data/MANIFEST.toml'
mraw=(out/'MANIFEST.before.toml').read_bytes() if out.exists() else manifest.read_bytes()
assert hashlib.sha256(mraw).hexdigest()=='c5ca47dd9d1f6516d7e6bf56b4eacf83fa7e933e84efbfaeb8520986008826e0'
before=tomllib.loads(mraw.decode('utf-8'))
assert not set(pins)&{r['path'] for r in before['file']}
newrows=[{'path':name,'kind':'FILE','sha256':digest} for name,digest in sorted(pins.items())]
suffix=''.join('\n[[file]]\n'+''.join(f'{key} = {json.dumps(value)}\n' for key,value in row.items()) for row in newrows)
scope=tree/'tests/architecture/rules/scope_sb.py'
sraw=(out/'scope_sb.before.py').read_bytes() if out.exists() else scope.read_bytes()
st=sraw.decode('utf-8')
old='SB_GRANTS: tuple[Grant, ...] = ()'
assert st.count(old)==1
new='''SB_GRANTS: tuple[Grant, ...] = (
    Grant(
        "src/trader_safebox/attestd/server.py",
        "SCOPE-NET",
        "imports socket",
        SB_PLAN + " 4.7; SI6A",
        "Read AF_UNIX SO_PEERCRED from the kernel; never a caller-supplied peer identity.",
    ),
    Grant(
        "src/trader_safebox/attestd/server.py",
        "SCOPE-NET",
        "calls start_unix_server",
        SB_PLAN + " 4.7; SI6A",
        "Serve only the explicitly supplied bound AF_UNIX listener inside the safe box.",
    ),
)'''
st=st.replace(old,new,1).replace('one exact row each. Empty after task SI0.','one exact row each. SI6A local transport.')
if not out.exists():
    out.mkdir()
    (out/'MANIFEST.before.toml').write_bytes(mraw); (out/'scope_sb.before.py').write_bytes(sraw)
    assert manifest.read_bytes()==mraw and scope.read_bytes()==sraw
else:
    assert manifest.read_text(encoding='utf-8')==mraw.decode('utf-8')+suffix
    assert scope.read_text(encoding='utf-8') in (
        st.replace('SI6A local transport.','SI6A adds only its two local transport findings.'),
        st.replace('SI6A local transport.','SI6A grants its local transport.'),
    )
manifest.write_text(mraw.decode('utf-8')+suffix,encoding='utf-8',newline='\n')
scope.write_text(st,encoding='utf-8',newline='\n')
after=tomllib.loads(manifest.read_text(encoding='utf-8')); expected=json.loads(json.dumps(before)); expected['file']+=newrows
assert after==expected
assert 'PINNED_SB_RESTRICTED: tuple[tuple[str, str, str], ...] = ()' in scope.read_text(encoding='utf-8')
tools=[([str(root/'.venv/Scripts/ruff.exe'),'check','tests/architecture/rules/scope_sb.py'],'ruff'),([str(root/'.venv/Scripts/ruff.exe'),'format','--check','tests/architecture/rules/scope_sb.py'],'format')]
for cmd,label in tools:
    done=subprocess.run(cmd,cwd=tree,capture_output=True,text=True,encoding='utf-8')
    (out/f'{label}.log').write_text(done.stdout+done.stderr,encoding='utf-8',newline='\n')
    assert done.returncode==0,label
for name,digest in pins.items(): assert sha(tree/name)==digest,name
peer={'reviewer':'Codex01a16a93 ROOT independent of handoff_audit author','source_ready_sha256':sha(ready),'pins':pins,'reviewed':'kernel SO_PEERCRED, explicit whole-frame deadline and bounded close repair, identity leases and atomic shared counters, mandatory exact attestation ack and frame binding, cancellation/disconnect release','issues':[],'qualified_positive_tests':'synthetic profiles/backend/ack; actual uid1000 kernel refusal is negative only','not_full_acceptance':['SI6A','IMAGE','SF1','trusted charter and authority ledger','permitted brn kernel positive','Phase6'],'native_runs':0}
(out/'independent-source-review.json').write_text(json.dumps(peer,indent=2),encoding='utf-8',newline='\n')
p=tree/'docs/HANDOFF.md'; hand=p.read_text(encoding='utf-8'); marker=next(x for x in hand.splitlines() if x.startswith('## Now ('))+'\n'
note='''
- 2026-10-24, Codex01a16a93 ROOT / handoff_audit / win-naji: SI6A server component frozen-v2 checkpoint.
  Four source paths d1449190 retained exactly; ROOT independent source review closed issues[].
  Kernel SO_PEERCRED and actual AF_UNIX listener, explicit trusted whole-frame timeout,
  atomic shared3host/1provider identity leases and exact bound AttestFrame acknowledgement.
  ROOT review found unbounded wait_closed; author repaired only2paths,3new bounded-close
  controls, other2slot paths and all50original test-function ASTs retained. Static4GREEN.
  ROOT appended exactly4FILE MANIFEST rows and2SCOPE-NET findings (imports socket/calls
  start_unix_server) at this one file; all original manifest rows/locks/frozen kinds and
  PINNED_SB_RESTRICTED remain exact. No process/credential/trade/stream grant or runtime call.
  NEXT one immutable archive and53new component cases plus genuinely affected closure,
  inventory, clock and exact-scope controls. No149/8/70/145/97/2327 cohort replay.
  No positive permitted-brn kernel proof, IMAGE/SF1/charter/ledger or fullPhase6 acceptance.
'''
assert p.read_text(encoding='utf-8')==hand
p.write_text(hand.replace(marker,marker+note,1),encoding='utf-8',newline='\n')
files=list(pins)+['src/trader_safebox/data/MANIFEST.toml','tests/architecture/rules/scope_sb.py','docs/HANDOFF.md']
subprocess.run(['git','-c','core.fsmonitor=false','add','--',*files],cwd=tree,check=True)
assert set(git('diff','--cached','--name-only').splitlines())==set(files)
subprocess.run(['git','-c','core.fsmonitor=false','commit','-m','feat: add bounded local attestd server and shared admission slots'],cwd=tree,check=True)
head=git('rev-parse','HEAD'); subprocess.run(['git','-c','core.fsmonitor=false','push','origin','kimi/p6-chatgpt-provider'],cwd=tree,check=True)
receipt={'head':head,'pins':pins,'manifest_only4FILE_added':True,'manifest_sha256':sha(manifest),'scope_only2NET_rows':True,'scope_sha256':sha(scope),'independent_review_sha256':sha(out/'independent-source-review.json'),'native':'PENDING53_NEW_AND_AFFECTED_ONLY'}
(out/'receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8',newline='\n')
print(json.dumps(receipt),flush=True)
