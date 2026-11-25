from pathlib import Path
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
BASE = '95cdbf7d0d0b7e4884203e2b2168f333270a6f8d'
FILE = 'tests/unit/service/test_default_paper_operating_producers.py'
LABEL = 'DIAG-P5-GUARD-INNER-c577b0-NB'
def mod(name,path):
    s=importlib.util.spec_from_file_location(name,path)
    o=importlib.util.module_from_spec(s)
    s.loader.exec_module(o)
    return o
g=mod('local_oracle_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=mod('local_oracle_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD') == BASE
old=g.runner(['git','-C',str(R),'show',BASE+':'+FILE]).stdout
new=(R/FILE).read_bytes()
assert old.replace(b'RiskCode.AI_UNAVAILABLE in gates.codes',b'RiskCode("NTC.AI_UNAVAILABLE") in gates.codes',1)==new
pg=json.loads((A/'integrated-p5-current/PG-P5-PAPER-LOCAL-95cdbf/result.json').read_text())
assert pg['exit']==1
out=A/'writer-cost-baseline'/LABEL
assert json.loads((out/'cleanup.json').read_text())['removed']
archive=json.loads((out/'archive.json').read_text())
assert archive['sha256']=='ae64e0e313cbecccb08005f6647c4b1f0055e545be52beffae9692de5ed5c962'
raw=(C/'.cache/integration/receipts'/(LABEL+'.stdout.txt')).read_text(encoding='utf-8',errors='replace')
lines=[x for x in raw.splitlines() if x.startswith('CURRENT-GUARD-RESULT ')]
assert len(lines)==1
observation=json.loads(lines[0].split(' ',1)[1])
observer=json.loads((A/'router-load-cat'/LABEL/'000.json').read_text())
result={'head':'c577b09972fdd4556b037cb6b9465a3a436f7df0','product_head':'c1af5771692a2ef5ea03490a730bac4b40369749','exit':1,'pytest_seconds':97.19,'runner_pytest_seconds':101.4,'archive':archive,'observation':observation,'observer':observer,'whole_router_load':'UNKNOWN_INCOMPLETE_BANNER_TIMEOUT','adapter_success':'NOT_ESTABLISHED_BY_SYSTEM_RECORDED','qualified':False,'phase_acceptance':False}
(A/'current-guard-inner-diagnostic-20261125/results.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
status='PAPER-local producer2/newtest1 adopted at95cdbf. Full official PG correctly refused only one unpinned AI risk-code test oracle (archive7f613a25); constructor now uses independent glossary literal NTC.AI_UNAVAILABLE, preserving the same refusal assertion and all product bytes. Current complete PG rerun pending. Actual SAME c1af23path source C0/744f0efd remains valid for its unchanged scope; local3 successor review pending. Native guard-inner c577(product=c1af) terminal RED97.19s, original a33b4687 COVER_OR_FLAT_STILL_OWED, archiveae64e0e, source clean and owned freeze removed. Observed two SYSTEM RECORDED reports with results, then actual economic revoked and final stage horizon expired; RECORDED is NOT adapter success and first underlying cause remains unresolved. Bounded load observer failed SSH banner exchange (zero complete samples), so current router load/isolated gain UNKNOWN. Qualifying invalidation B33 remains running on frozen c1af. Real external-brain policy fixture now authors actual Runtime/account/canary/journal health through explicit deterministic functional seams with no production change or kernel/install proof claim; actual OS/install/native phase acceptance stays required. All original positive assertions and production AI_UNKNOWN refusal remain. All18 phase exits/hardening/mutations/whole V/merge/release/officialdeploy OPEN.'
p=R/'docs/HANDOFF.md'
original=p.read_text(encoding='utf-8')
rows=original.splitlines(keepends=True)
for prefix,value in {
 '- **Current P5 source:**':'- **Current P5 source:** '+status+'\n',
 '| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 |':'| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 | Root coordinator; p5_waveb_core / Codex01a20925 / win-naji | Local source2/newtest adopted; independent-literal test repair/fullPG pending. D-P5-BRAIN-POLICY-FIXTURE-20261125 CACHE-only lease default execution/fullpath2 +NEW tests/support/paper_brain_policy.py. Actual Runtime canary/account/journal→health; modeled external protocol is functional policy evidence only, no kernel/install/production readiness claim. Preserve original assertions and actual full OS gates. |\n',
}.items():
    i,=[i for i,row in enumerate(rows) if row.startswith(prefix)]
    rows[i]=value
decision='- **P5 BRAIN POLICY FIXTURE DECISION, 2026-11-25:** D-P5-BRAIN-POLICY-FIXTURE-20261125 scopes the five SERVICE policy positives to their actual subject: genuine BrainRuntime account/canary parsing/journal transitions and BrainJournalHealth→BoundAiHealth, through the documented trusted transport/charter/scanner composition seams. A deterministic external test backend/RunnerChannel or modeled peer is explicitly POLICY TEST ONLY, never real kernel UID, vendor login, installation or SafeBox proof. No direct healthy facts/forged journal success or altered production attach/installation/health gate is permitted. Existing real kernel/AF_UNIX/installation checks and every whole-phase OS/native gate remain separately mandatory; no broker/root harness extension merely to duplicate them in every service-positive case. This corrects an overbroad coordinator fixture requirement, not real production safety. Core CACHE-only lease is exact default execution/fullpath2 plus NEW tests/support/paper_brain_policy.py if needed; before hashes from actual95cdbf, original assertions/FJW/deadlines preserved. Return a concrete public-policy boundary gap if it cannot produce genuine canary health. Root owns integration and actual execution.\n'
assert not any(row.startswith('- **P5 BRAIN POLICY FIXTURE DECISION,') for row in rows)
i,=[i for i,row in enumerate(rows) if row.startswith('- **Current P5 source:**')]
rows[i:i]=[decision,'\n']
assert p.read_text(encoding='utf-8')==original
p.write_text(''.join(rows),encoding='utf-8',newline='\n')
p=R/'docs/evidence/phase-5/report.md'
rows=p.read_text(encoding='utf-8').splitlines(keepends=True)
i,=[i for i,row in enumerate(rows) if row.startswith('Current checkpoint (')]
rows[i]='Current checkpoint (2026-11-25): '+status+'\n'
p.write_text(''.join(rows),encoding='utf-8',newline='\n')
p=R/'docs/spec/mistakes-ledger.md'
old=p.read_text(encoding='utf-8')
marker='### P5-INDEPENDENT-AI-ORACLE-AND-POLICY-PROOF-SCOPE-20261125'
assert marker not in old
p.write_text(old+'\n\n'+marker+'\n\nThe official fullPG rejected a new test that borrowed subject RiskCode.AI_UNAVAILABLE without a local independent pin. Use the independently specified NTC.AI_UNAVAILABLE literal through the original enum constructor, preserving the same missing-AI refusal. The existing self-oracle pre-gate is the automated guard; no exemption or extra mirrored test. Separately the coordinator initially over-scoped service policy positives to full kernel/install attestation. Preserve actual production admission and phase OS gates, but explicitly label trusted-seam deterministic external protocol fixtures as policy-only and run the real canary/account/journal/health behavior; never fabricate healthy facts or claim modeled peer values are actual kernel evidence. Original95 PG RED and native/observer failures remain immutable.\n',encoding='utf-8',newline='\n')
c.pipeline(R,'test: pin the PAPER missing-AI refusal independently',[FILE,'docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=BASE)
head=g.git(R,'rev-parse','HEAD')
proof={'base':BASE,'head':head,'clean':not g.git(R,'status','--porcelain'),'paths':[{'path':FILE,'sha256':hashlib.sha256(new).hexdigest()}],'product_unchanged':True,'runtime':False,'phase_acceptance':False}
(A/'paper-local-operating-20261125/oracle-source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p=A/'current-v7.json'
v=json.loads(p.read_text())
assert v['p5_root_head']==BASE
v.update(p5_root_head=head,p5_current_root_code_head=head,p5_paper_local_oracle_union=proof,updated_utc=datetime.now(timezone.utc).isoformat())
v['p5_current_source_review'].update(current_head=head)
v['p5_current_diagnostics'].update(all_terminal=True)
v['p5_current_diagnostics']['current_guard_inner'].update(state='TERMINAL_RED_DIAGNOSTIC',result=result,owned_cleanup=True)
v['p5_carrier_pr'].update(head=head)
p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'native_archive':archive['sha256'],'current_router_load':'UNKNOWN','phase_acceptance':False}))
