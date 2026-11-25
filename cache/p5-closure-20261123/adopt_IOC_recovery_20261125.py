from pathlib import Path
from datetime import datetime,timezone
import hashlib,importlib.util,json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');A=C/'.cache/integration/p5-continuity-20261124';D=A/'IOC-recovery-current-20261125/core';BASE='8166414b4d4d80fe9ef0064132182c0451d115cb'
def mod(name,path):
 s=importlib.util.spec_from_file_location(name,path);o=importlib.util.module_from_spec(s);s.loader.exec_module(o);return o
g=mod('ioc_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=mod('ioc_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BASE and not g.git(R,'status','--porcelain')
raw=(D/'manifest.json').read_bytes();assert hashlib.sha256(raw).hexdigest()=='1a392a674f611cc91450d3a55e6a9c69f7e5e717d60c11ee8100098ea57ec248';m=json.loads(raw);pending={}
for n in m['proposed_changed_paths']:
 assert (R/n).read_bytes()==(D/'before'/n).read_bytes(); b=(D/'candidate'/n).read_bytes();row=next(r for r in m['proofs'] if r['path']==n);assert hashlib.sha256(b).hexdigest()==row['candidate_sha256'];pending[n]=b
assert len(pending)==3
for n,b in pending.items():(R/n).write_bytes(b)
status='Root adopts measured IOC/recovery packet1a392a67: LIMIT IOC/FOK may expire without crossing; MARKET/GTX and real cap/band/tick/quantity/freshness/FULL/LIVE limits held. Original IOC expiry oracle unchanged. Recovery fixture scopes retained cancellation to actual teardown, proves all five physical cleanup returns/reaped native job/empty ledger and first Task error custody; all original durable boundary/reopen assertions held. Previous PRIMARY/settings actual2PASS reused. Changed3 positive controls and16 planner cases pending. B33 final2 fixtures staticGREEN76d5f301, exact2 diagnostic running; native finite observer Linux lifecycle1PASS/7.20s/77b04dab, native measured run running. Same independent reviewer checks final combined delta. Assemble before required full gates; all18 exits/hardening/mutations/verifiedmerge/release/officialdeploy OPEN. Today fullclosure/deploy priority.'
def replace(path,prefix,value):
 old=path.read_text(encoding='utf-8');rows=old.splitlines(keepends=True);i,=[i for i,r in enumerate(rows) if r.startswith(prefix)];rows[i]=value+'\n';assert path.read_text(encoding='utf-8')==old;path.write_text(''.join(rows),encoding='utf-8',newline='\n')
replace(R/'docs/HANDOFF.md','- **Current P5 source:**','- **Current P5 source:** '+status)
replace(R/'docs/evidence/phase-5/report.md','Current checkpoint (','Current checkpoint (2026-11-25): '+status)
replace(R/'docs/HANDOFF.md','| Phase5 full closure |','| Phase5 full closure | Root Codex01a20925 / win-naji | IOC/recovery source1+tests2 adopted; changed3 positive controls and16 planner cases pending. B33 exact2 + finite native measurement running; integrated review active. Full18 exits/merge/release/officialdeploy OPEN. |')
p=R/'docs/spec/mistakes-ledger.md';old=p.read_text(encoding='utf-8');marker='### P5-IOC-EXPIRY-AND-RETIRED-CANCELLATION-CUSTODY-20261125';assert marker not in old
p.write_text(old+'\n\n'+marker+'\n\nMeasured positive controls2PASS3FAIL exposed actual IOC planning refusal plus two fixture teardown mismatches. A nonmarketable LIMIT IOC/FOK is valid and may expire; requiring crossing incorrectly rejects it before the real venue. Keep MARKET crossing, GTX noncrossing, directional price caps, tick/band limits and the original unchanged physical expiry/restart assertions. Sixteen meaningful BUY/SELL IOC/FOK/cap/band/MARKET controls guard this correction. Original service retirement retains cancellation after all actual cleanup: scope acknowledgment to AsyncExitStack.aclose, prove all resource returns/job reap/empty ledger, then compare only the first cancelled Task result with the sole actual drained error. No blanket cancellation catch or forged success. Reuse original two positive passes; new runtime and integrated review remain required.\n',encoding='utf-8',newline='\n')
c.pipeline(R,'fix: permit bounded IOC expiry and verify recovery teardown custody',[*pending,'docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md'],None,g.runner,expected_head=BASE)
head=g.git(R,'rev-parse','HEAD');assert g.git(R,'diff','--name-only',BASE,head,'--','src','scripts').splitlines()==['src/trader_domain/exec_plan.py']
proof={'base':BASE,'head':head,'clean':not g.git(R,'status','--porcelain'),'paths':[{'path':n,'sha256':hashlib.sha256(b).hexdigest()} for n,b in pending.items()],'manifest':str(D/'manifest.json'),'manifest_sha256':hashlib.sha256(raw).hexdigest(),'runtime':False,'phase_acceptance':False}
(D.parent/'adopted-union-source-proof.json').write_text(json.dumps(proof,indent=2)+'\n')
p=A/'current-v7.json';v=json.loads(p.read_text());assert v['p5_current_root_code_head']==BASE
v.update(p5_root_head=head,p5_current_root_code_head=head,p5_IOC_recovery_union=proof,updated_utc=datetime.now(timezone.utc).isoformat(),next='Exact3 remaining positive controls + planner controls, actual finite native measurement, SAME integrated reviewer, then final required gates. All18 exits/deployment OPEN.')
v['p5_current_source_review'].update(current_head=head,status='OPEN_FINAL_COMBINED_DELTA_REVIEW')
v['p5_current_diagnostics'].update(all_terminal=False,B33_two_controls={'state':'RUNNING','label':'DIAG-P5-B33-TWO-816641-CAUSAL-B'},finite_guard={'state':'RUNNING','label':'DIAG-P5-GUARD-FINITE-9d2d2c-NB','unit_pass':True,'unit_archive_sha256':'77b04dabc26c7ae291864625f9d4a5e33ea9d3af201f261bb56e7c6a33ee5daa'})
v['p5_carrier_pr'].update(head=head,push_state='COMMITTED_PUSH_PENDING');p.write_text(json.dumps(v,indent=2)+'\n')
g.runner(['git','-C',str(R),'push','origin','HEAD:claude/p5-path-merge']);v=json.loads(p.read_text());v['p5_carrier_pr']['push_state']='PUSHED';p.write_text(json.dumps(v,indent=2)+'\n');print(json.dumps(proof))
