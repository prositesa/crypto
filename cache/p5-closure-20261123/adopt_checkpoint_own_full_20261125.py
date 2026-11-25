from pathlib import Path
from datetime import datetime, timezone
import ast
import difflib
import hashlib
import importlib.util
import json
import subprocess
import sys

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO'); C=Path('C:/Users/NSDAA/CRYPTO'); A=C/'.cache/integration/p5-continuity-20261124'
BASE='59a039a5976ee72dd6b93c0a6d474bbe8cbb4f99'; BEFORE='5281d5fc0055bbc589f195e5ad71f0af6993b382'
CORE=R/'.cache/p5-workers/runtime-retirement-test-20261125/.cache/checkpoint-own-full-reuse-20261125'

def sha(raw): return hashlib.sha256(raw).hexdigest()
def module(name,path):
    s=importlib.util.spec_from_file_location(name,path); v=importlib.util.module_from_spec(s); s.loader.exec_module(v); return v

g=module('own_full_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py'); c=module('own_full_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BEFORE and not g.git(R,'status','--porcelain')
assert not g.git(R,'diff','--name-only',BASE,BEFORE,'--','.',':(exclude)docs/**')
out=A/'checkpoint-own-full-20261125'; out.mkdir(exist_ok=False); packet_out=out/'author'; packet_out.mkdir()
manifest=CORE/'final-delivery.json'; digest='6765798a767571edd4db2af8130a412e089239c424380f72dd1f2a627ade7140'
p=subprocess.run([sys.executable,'-I','-X','utf8',str(R/'.cache/p5-closure-20261123/preserve_source_packet.py'),str(manifest),digest,str(packet_out)],capture_output=True)
(out/'custody.stdout.txt').write_bytes(p.stdout); (out/'custody.stderr.txt').write_bytes(p.stderr); assert p.returncode==0,p.stderr.decode('utf-8','replace')
value=json.loads(manifest.read_text()); assert value['status']=='FROZEN_CACHE_V2_SOURCE_LEASE_RELEASED_TO_ROOT' and value['pin']==BASE
specs=(('src/trader/store/repos/paper.py','paper.candidate.py','7ad64958ce7546375c267d21f01145fd6cfea853162d46ec8ac2bae28725985b'),('src/trader/store/repos/paper_protection.py','paper_protection.candidate.py','3f5430e985ff200364d168b57d06c4409927548d014a5829d2f9eefaf24c1f95'))
old={}; new={}; paths=[]
for target,name,new_digest in specs:
    old[target]=(R/target).read_bytes(); new[target]=(CORE/name).read_bytes()
    assert old[target]==g.runner(['git','-C',str(R),'show',BASE+':'+target]).stdout
    original_name=name.replace('.candidate.py','.original.py'); assert sha(old[target])==value['files'][original_name]['sha256']
    assert sha(new[target])==new_digest==value['adoption_files'][target]['sha256']; ast.parse(new[target])
    paths.append(dict(path=target,base_sha256=sha(old[target]),sha256=new_digest))
raw=(CORE/'checkpoint-own-full.patch').read_bytes(); assert sha(raw)==value['patch_sha256']; normalized=raw.replace(b'\r\n',b'\n'); assert b'\r' not in normalized
expected=''.join(''.join(difflib.unified_diff(old[t].decode().splitlines(keepends=True),new[t].decode().splitlines(keepends=True),fromfile='a/'+t,tofile='b/'+t)) for t,_,_ in specs).encode(); assert normalized==expected
patch=out/'checkpoint-own-full.lf.patch'; patch.write_bytes(normalized); g.runner(['git','-C',str(R),'apply','--check',str(patch)])
assert sha((CORE/'source-proof.json').read_bytes())==value['source_proof_sha256']
proof=dict(base=BASE,before=BEFORE,paths=paths,clean=False,source_ACK='P5-CHECKPOINT-OWN-FULL-VALIDATION-REUSE-20261125',author_packet_sha256=digest,packet_files_verified=len(value['files']),tests_changed=False,independent_review='OPEN_REQUIRED',runtime=False,patch_original_sha256=sha(raw),patch_LF_sha256=sha(normalized),exact_original_to_candidate_diff=True,autocommit_gap='v1 preserved UNADOPTED; v2 checks same real Writer and fresh fingerprint at actual reuse read; old full scan on change',retained_contracts='_Trust/_sync/_reset/_trusted/_fingerprint byte-held; checkpoint closed schema/canonical/digest/trade/fill/binding and actual event/audit/predecessor/budget retained; own-entry finally cleanup')
for target,data in new.items():
    assert (R/target).read_bytes()==old[target]; (R/target).write_bytes(data)
msg=('Current own-FULL checkpoint repair adopts v2 only: extend existing _Known with validated historical origin DATA, registered only under original same-Writer/trust/fingerprint/data_version successful own-FULL guard. At the exact reuse read require same actual Writer and fresh fingerprint against guarded after mark; changed/untrusted/unknown SQL/foreign/rollback/historical paths run original full origin scan. _Trust/_sync/_reset/_trusted/_fingerprint byte-held; all remaining checkpoint schema/canonical/digest/trade/fill/binding and actual event/audit/predecessor/budget checks held, entry cleared finally after whole synchronous post-FULL replay. No new registry, authority cache, snapshot assumption or deadline lift. V1 missed the autocommit gap and remains UNADOPTED; actual Writer open/query/read_budget source proves no read snapshot, v2 addresses that real race. All42author files verified/preserved; read-only actual59a paper_risk typing dependency not adopted. Tests unchanged; existing NEW4 shared machinery/59aGREEN4 retained source-bound, not checkpoint-specific proof. Actual full frozen PG/SAME source review then changed original Fill x86/P5test3 required next. All18/broader gates/mutations/final merged-tree qualification/review/merge/release/deploy OPEN. No runtime or isolated saving claimed.')
replacements={
'- **P5-VERIFIED-SOURCE-UNION-':'- **P5-VERIFIED-SOURCE-UNION-20261125:** Current two-source own-FULL checkpoint-origin DATA reuse v2 adopted with actual reuse-point Writer/fingerprint check and old full fallback. Tests unchanged; actual frozen static/source review/genuine Fill regressions next.\n',
'- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Current guarded own-FULL v2 source adopted; actual checks pending. Prior59aNEW4GREEN4/FilldeadlineRED retained. Final integration/all18OPEN.\n',
'- **Current P5 source:**':'- **Current P5 source:** '+msg+'\n',
'| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / win-naji | Guarded own-FULL checkpoint-origin v2 adopted; actual full static, SAME source review and changed Fill x86/test3 next. All18OPEN. |\n',
'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |':'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / win-naji | Own-FULL v2 two-source repair adopted after packet6765/42files and exact diff/applycheck. Actual reuse-point Writer/fingerprint recheck, original full fallback and all cover/audit/FULL guards held. Core leases returned; Root gates/runtime next. |\n',
}
p=R/'docs/HANDOFF.md'; raw_h=p.read_bytes(); rows=raw_h.decode().splitlines(keepends=True)
for prefix,text in replacements.items():
    i,=[i for i,line in enumerate(rows) if line.startswith(prefix)]; rows[i]=text
assert p.read_bytes()==raw_h; p.write_text(''.join(rows),newline='\n')
p=R/'docs/evidence/phase-5/report.md'; rows=p.read_text().splitlines(keepends=True); i,=[i for i,line in enumerate(rows) if line.startswith('Current checkpoint (2026-11-24):')]; rows[i]='Current checkpoint (2026-11-24): '+msg+'\n'; p.write_text(''.join(rows),newline='\n')
p=R/'docs/spec/mistakes-ledger.md'; p.write_text(p.read_text()+'\n\n### 2026-11-25 — Reuse a validated own checkpoint only across a proven unchanged physical prefix\n\nRepeated post-FULL checkpoint validation rebuilt its already validated historical origin. Reuse only that DATA through existing known-own-commit machinery, retain every other checkpoint predicate and physical audit/row/predecessor check, and clear the own entry finally on all paths. The first CACHE draft assumed _sync entry fingerprint pinned later reads; actual autocommit query/read_budget opens no read snapshot. Preserve it UNADOPTED and require same Writer plus fresh fingerprint at the reuse read, falling back to the original full scan on change. No new authority cache or enlarged deadline. Shared own-write/foreign/rollback controls alone do not prove the new checkpoint branch; genuine changed lifecycle and broader required gates remain necessary.\n',newline='\n')
files=[t for t,_,_ in specs]+['docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md']; assert set(g.git(R,'diff','--name-only').splitlines())==set(files)
c.pipeline(R,'fix: reuse guarded own full checkpoint history within its replay',files,'HEAD:claude/p5-path-merge',g.runner,expected_head=BEFORE)
head=g.git(R,'rev-parse','HEAD'); proof.update(head=head,clean=not bool(g.git(R,'status','--porcelain'))); (out/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
p=A/'current-v7.json'; state=json.loads(p.read_text()); assert state['p5_root_head']==BEFORE
state.update(p5_root_head=head,p5_current_root_code_head=head,p5_checkpoint_own_full_union=proof,updated_utc=datetime.now(timezone.utc).isoformat(),next='Actual full frozen static and SAME independent source review; then changed original Fill x86/P5test3. All18OPEN.')
state['p5_checkpoint_own_full_claim'].update(state='SOURCE_V2_ADOPTED_ROOT_GATES_NEXT',source_head=head); p.write_text(json.dumps(state,indent=2)+'\n')
(C/'.cache/p5-closure-20261123'/Path(__file__).name).write_bytes(Path(__file__).read_bytes()); print(json.dumps(dict(head=head,base=BASE,paths=2,phase_acceptance=False)))
