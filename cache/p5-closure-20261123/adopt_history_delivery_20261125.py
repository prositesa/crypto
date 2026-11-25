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
BASE='76bcee2c7f081e849f8bc66247e1505c9fa92fee'; BEFORE='e522216fb5e0542a422b4f9b6838d255d57de25a'
CORE=R/'.cache/p5-workers/runtime-retirement-test-20261125/.cache/protection-history-fold-20261125'
assert len(sys.argv)==3
source_manifest=Path(sys.argv[1]).resolve(strict=True); source_manifest_sha=sys.argv[2]
assert source_manifest.parent==R/'.cache/p5-protected-query-lifecycle-20261125/frozen-v7'
SOURCE=source_manifest.parent
def sha(raw): return hashlib.sha256(raw).hexdigest()
def module(name,path):
    s=importlib.util.spec_from_file_location(name,path); v=importlib.util.module_from_spec(s); s.loader.exec_module(v); return v
g=module('history_delivery_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py'); c=module('history_delivery_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BEFORE and not g.git(R,'status','--porcelain')
assert not g.git(R,'diff','--name-only',BASE,BEFORE,'--','.',':(exclude)docs/**')
out=A/'history-delivery-20261125'; out.mkdir(exist_ok=True); assert not (out/'source-proof.json').exists()
for manifest,digest,target in ((CORE/'final-delivery.json','655327946d500b0884ae16ef6feeb1ebd287fc24fb87c95ffc99635977a07b1b',out/'core'),(source_manifest,source_manifest_sha,out/'source')):
    target.mkdir(exist_ok=True)
    p=subprocess.run([sys.executable,'-I','-X','utf8',str(R/'.cache/p5-closure-20261123/preserve_source_packet.py'),str(manifest),digest,str(target)],capture_output=True)
    (out/(target.name+'-custody.stdout.txt')).write_bytes(p.stdout); (out/(target.name+'-custody.stderr.txt')).write_bytes(p.stderr); assert p.returncode==0,p.stderr.decode('utf-8','replace')
core=json.loads((CORE/'final-delivery.json').read_text()); assert core['pin']==BASE
specs=(('src/trader/store/repos/paper.py',CORE/'paper.candidate.py','231641be2d87b3b7de9e5361edb36c79736b6fa26cc0f1009cd9ef3a7c99980b'),('src/trader/store/repos/paper_protection.py',CORE/'paper_protection.candidate.py','2fef599a3d82499431b98e652a621146107c025d90b9435048f7b44d581eddf9'),('src/trader/sys/service/paper_financial_source.py',SOURCE/'candidate.py','b3ac8464ab71b6ac94d4293b9556af885bcbc7d5f11ad42cff18f47f98545158'))
old={}; new={}; paths=[]
for target,candidate,digest in specs:
    old[target]=(R/target).read_bytes(); new[target]=candidate.read_bytes()
    assert old[target]==g.runner(['git','-C',str(R),'show',BASE+':'+target]).stdout
    assert sha(new[target])==digest; ast.parse(new[target]); paths.append(dict(path=target,base_sha256=sha(old[target]),sha256=digest))
for name,patch_path,targets in (('history',CORE/'history-fold.patch',[specs[0][0],specs[1][0]]),('delivery',SOURCE/'proposal.patch',[specs[2][0]])):
    raw=patch_path.read_bytes(); normalized=raw.replace(b'\r\n',b'\n'); assert b'\r' not in normalized
    expected=''.join(''.join(difflib.unified_diff(old[t].decode().splitlines(keepends=True),new[t].decode().splitlines(keepends=True),fromfile='a/'+t,tofile='b/'+t)) for t in targets).encode()
    assert normalized==expected
    target=out/(name+'.lf.patch'); target.write_bytes(normalized); g.runner(['git','-C',str(R),'apply','--check',str(target)])
proof=dict(base=BASE,before=BEFORE,paths=paths,clean=False,source_ACK=['P5-REPLAYED-PROTECTION-HISTORY-LOOKUP-20261125','P5-ACTIVE-PAPER-DELIVERY-QUERY-20261125'],author_packets=dict(core='655327946d500b0884ae16ef6feeb1ebd287fc24fb87c95ffc99635977a07b1b',source=source_manifest_sha),tests_changed=False,independent_review='OPEN_REQUIRED',runtime=False,Root_direct_review='Actual three-file diffs reviewed, sparse historical state with original full fallback, private actual operational QUERY and separate real lifecycle custody/retirement, no new startup/S9 grant, whole raw debt census before cursor ACK; full independent/genuine runtime pending')
for target,data in new.items():
    assert (R/target).read_bytes()==old[target]; (R/target).write_bytes(data)
msg=('Current combined historical lookup/operational QUERY source adopted, tests unchanged. Store projects sparse per-dispatch historical DATA only AFTER original physical Risk/effect verification, binary-searches source limit only under completed same-Writer existing trust/fresh fingerprint/current journal+projection head/_after checks, otherwise original full loop. Original full fallback/error/limit/current-order and every plan/Saved/fill/quantity check remain; reset/failure invalidates eligibility. PFS active PAPER TRADE delivery now uses original retained query/readback/whole-effect FULL before cursor ACK within SAME original outer observation deadline; intrinsic first-fill5s protection unchanged. Operational delivery_primary custody is separate from startup primary/s9_started; existing startup transfer block never consumes its terminal. Actual admission/caller/boot/role/loan/currentness guards, two-role close/quiesce and captured-binding failure joins remain; fresh raw-empty READY physically retired delivery releases strong caller slot, HELD/FAULTED debt stays. Admission refusals have no unrelated-role side effect; setup failures release/join exact owned child. No raw debt filtering, partial/fake completion, new LIVE authority or timer lift. Both immutable packets verified before writes and complete normalized diffs apply-check GREEN. Source-only author static is preparation; actual full frozen PG, SAME integrated source review and changed genuine NEW4/Fill x86/P5test3 required next. Prior76 results retained. All18/broader gates/mutations/final merged-tree qualification/review/verifiedmerge/release/deploy remainOPEN; no current runtime/saving/5s acceptance claim.')
replacements={
'- **P5-VERIFIED-SOURCE-UNION-':'- **P5-VERIFIED-SOURCE-UNION-20261125:** Combined replayed historical DATA lookup and operational PAPER QUERY closure adopted on three source files; tests unchanged. Actual full static/SAME review/genuine changed regressions next.\n',
'- **P5-PR216-CURRENT-MAIN-DOC-UNION-':'- **P5-PR216-CURRENT-MAIN-DOC-UNION-20261125:** Combined three-source history/QUERY repair adopted, actual checks pending. Prior76 failure/evidence retained; all18/final integration/release/deployOPEN.\n',
'- **Current P5 source:**':'- **Current P5 source:** '+msg+'\n',
'| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / win-naji | Combined three-source history/QUERY repair adopted; full static, SAME source review and actual changed NEW4/Fill x86/test3 next. All18OPEN. |\n',
'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |':'| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Root Codex01a20925 / win-naji | Core historical DATA fold adopted after full packet6553/39file custody. Original verify/replay and full fallback/live checks held; author lease returned. Root combined gates/regression next. |\n',
'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |':'| P5-JOURNAL-OWN-FULL-LATENCY-CACHE | Root Codex01a20925 / win-naji | Separate operational PAPER query role and whole-effect closure adopted after frozen v7 proof; startup/S9 grant unchanged, real ownership/joins/readiness kept, no debt masking/timer lift. Source author lease returned; Root combined gates/runtime next. |\n',
}
p=R/'docs/HANDOFF.md'; raw=p.read_bytes(); rows=raw.decode().splitlines(keepends=True)
for prefix,text in replacements.items():
    i,=[i for i,x in enumerate(rows) if x.startswith(prefix)]; rows[i]=text
assert p.read_bytes()==raw; p.write_text(''.join(rows),newline='\n')
p=R/'docs/evidence/phase-5/report.md'; rows=p.read_text().splitlines(keepends=True); i,=[i for i,x in enumerate(rows) if x.startswith('Current checkpoint (2026-11-24):')]; rows[i]='Current checkpoint (2026-11-24): '+msg+'\n'; p.write_text(''.join(rows),newline='\n')
p=R/'docs/spec/mistakes-ledger.md'; p.write_text(p.read_text()+'\n\n### 2026-11-25 — Close actual operational debt without borrowing startup authority\n\nA real STREAM fill emits PROTECT_FILL plus VERIFY_ORDER. Physical protection alone cannot clear the whole debt: run the original causal PRIMARY QUERY/FULL/readback before cursor ACK within the existing outer observation horizon, while keeping cover at first-fill5s. Startup admission deliberately forbids active market work; operational read custody therefore has its own real lifecycle slot and must never supply the startup/S9 grant. Preserve role-specific caller/loan/boot/currentness checks, join both actual roles on close, retain captured cleanup ownership after Source closes, and release only fresh raw-empty physically retired READY state. Do not mask pending effects, invent evidence or weaken the assertion. Separately, repeatedly walking the entire verified Risk history is algorithmic cost: project only already-verified historical DATA, enforce live prefix/fingerprint eligibility, and retain the complete old scan for untrusted/error cases. Actual integration/native/broader gates remain required.\n',newline='\n')
files=[t for t,_,_ in specs]+['docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md']; assert set(g.git(R,'diff','--name-only').splitlines())==set(files)
c.pipeline(R,'fix: close operational paper effects and index verified protection history',files,'HEAD:claude/p5-path-merge',g.runner,expected_head=BEFORE)
head=g.git(R,'rev-parse','HEAD'); proof.update(head=head,clean=not bool(g.git(R,'status','--porcelain'))); (out/'source-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
p=A/'current-v7.json'; v=json.loads(p.read_text()); assert v['p5_root_head']==BEFORE
v.update(p5_root_head=head,p5_current_root_code_head=head,p5_history_delivery_union=proof,updated_utc=datetime.now(timezone.utc).isoformat(),next='Actual full frozen static plus SAME combined source review, then genuine changed NEW4/Fill x86/P5test3; all18OPEN.'); v['p5_followup_claims'].update(state='COMBINED_SOURCE_ADOPTED_AUTHORS_RELEASED_ROOT_GATES',source_head=head); p.write_text(json.dumps(v,indent=2)+'\n')
(C/'.cache/p5-closure-20261123'/Path(__file__).name).write_bytes(Path(__file__).read_bytes()); print(json.dumps(dict(head=head,base=BASE,paths=3,phase_acceptance=False)))
