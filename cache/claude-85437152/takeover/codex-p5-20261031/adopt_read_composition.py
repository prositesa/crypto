from pathlib import Path
import hashlib
import json
import subprocess

ROOT=Path('C:/Users/NSDAA/CRYPTO'); WORK=ROOT/'.claude/worktrees/project-status-remaining-dd262f'
HERE=Path(__file__).resolve().parent; PACK=HERE/'e17-read-service-composition-20261031'
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
def git(*args): return subprocess.check_output(['git',*args],cwd=WORK,encoding='utf-8').strip()
assert git('branch','--show-current')=='codex/p5-e17-admin-reads' and not git('status','--porcelain')
assert (ROOT/'.cache/p5-reads-fix1/manifest.json').is_file(), 'wait for completed prior source freeze'
assert sha(PACK/'READY.json')=='5842492bececba8d227bef3b8989740b86d3eb3126ce5c55302af2425f863b3d'
ready=json.loads((PACK/'READY.json').read_text(encoding='utf-8'))
assert sha(PACK/'CLAIM.json')==ready['claim_sha256']
for name,pin in ready['evidence_sha256'].items(): assert sha(PACK/name)==pin,name
for name,pin in ready['before_CAS'].items(): assert sha(WORK/name)==pin,name
for name,pin in ready['source_pins'].items():
    assert sha(PACK/'files'/name)==pin,name
    if name not in ready['before_CAS']: assert not (WORK/name).exists(),name
inputs=json.loads((PACK/'inputs.json').read_text(encoding='utf-8'))
reads={name:sha(WORK/name) for name in ('src/trader/store/repos/admin.py','src/trader/sys/service/admin_reads.py','tests/unit/service/test_admin_reads.py')}
before_head=git('rev-parse','HEAD')
for name,pin in ready['source_pins'].items():
    target=WORK/name;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes((PACK/'files'/name).read_bytes());assert sha(target)==pin
assert all(sha(WORK/name)==pin for name,pin in reads.items())
receipt=dict(format='p5.e17-composition-parent-adoption.v1',before_head=before_head,ready_sha256=sha(PACK/'READY.json'),before3_CAS_exact=True,new2_absent_before=True,source_pins=ready['source_pins'],reads3_unchanged=reads,statics='Reuse exact source/config/input packet GREEN; no native acceptance',review='Parent checked deferred one-owner binding, pure absent-port refusal before effect/audit and preserved actual ports/UID/verb/deadline/confirmation/HUMAN redirect/lifecycle interfaces. ONE independent integrated P5 Reads+composition review NEXT.',native='New22 plus concrete affected old selectors and architecture NEXT; original Reads37 and failed order repair separate source receipts.',phase_closed=False)
(PACK/'parent-adoption.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
p=WORK/'docs/HANDOFF.md';before=p.read_bytes();lines=before.decode('utf-8').splitlines()
for i,line in enumerate(lines):
    if line.startswith('- **Phase5 CURRENT FULL CLOSURE'):
        lines[i]=line.replace('Actual service composition5 READY584249/cache only, adoption/native/review NEXT.', 'Actual read-service composition5 SOURCE ADOPTED from READY584249 after before3/absence2 CAS: same native core_writer, deferred real AdminServerFactory/AdminApi and absent effect ports UNAVAILABLE. Scoped statics/AST held; FIRST22+actually affected old/architecture native NEXT; ONE integrated Reads+composition review pending. Native Core/portal UID roundtrip and actual controls/account.subscribe remain OPEN.')
    if line.startswith('| P5 E17 actual read-service composition |'):
        lines[i]='| P5 E17 actual read-service composition | ROOT01a187fc / win-naji; author /root/p6_helper_runtime completed | Five files SOURCE ADOPTED from immutable READY584249; before3/absence2 CAS and Reads3 held. Same native already-open writer/deferred real CoreServer AdminApi; explicit None producers return UNAVAILABLE. Statics/old AST proof GREEN. FIRST22+affected old/architecture and ONE integrated Reads+composition review NEXT; actual peer/full controls/engine/account subscriptions/portal/phase still OPEN. |'
    if line.startswith('- 2026-10-30 (ROOT '):
        lines[i]=line.replace('failed case NEXT.', 'failed case NEXT. Read-service composition5 adopted READY584249 with same-owner/deferred factory; first22+affected and integrated review pending.')
assert p.read_bytes()==before;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
for args in [['git','add',*ready['source_pins'],'docs/HANDOFF.md'],['git','commit','-m','feat(p5): compose bounded admin reads on the Core service writer'],['git','push','origin','codex/p5-e17-admin-reads']]: subprocess.run(args,cwd=WORK,check=True)
print(json.dumps(dict(head=git('rev-parse','HEAD'),files=5,new=2,first_native='UNRUN')),flush=True)
