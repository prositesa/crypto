from pathlib import Path
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json
R = Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C = Path('C:/Users/NSDAA/CRYPTO')
A = C / '.cache/integration/p5-continuity-20261124'
D = A / 'paper-local-operating-20261125/core'
BASE = 'c1af5771692a2ef5ea03490a730bac4b40369749'
def mod(name, path):
    spec = importlib.util.spec_from_file_location(name,path)
    obj = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(obj)
    return obj
g = mod('paper_local_adopt_git',R / '.cache/p5-closure-20261123/checked_git_evidence.py')
c = mod('paper_local_adopt_commit',C / '_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD') == BASE and not g.git(R,'status','--porcelain')
raw = (D / 'manifest.json').read_bytes()
assert hashlib.sha256(raw).hexdigest() == '9e1da30fdad7b26d827c9cc9d06c9f553bcca1e4fe1b5739ea792f4341a347a9'
m = json.loads(raw)
assert m['base_code'] == '36bd8beda58923e756033f625fb96e0abd87dc32'
pending = {}
for row in m['adopt_files']:
    name = row['path']
    candidate = (D / Path(row['candidate']).name).read_bytes()
    assert hashlib.sha256(candidate).hexdigest() == row['sha256']
    ast.parse(candidate)
    if row['before_sha256'] is None:
        assert not (R / name).exists()
    else:
        assert hashlib.sha256((R / name).read_bytes()).hexdigest() == row['before_sha256']
        assert g.runner(['git','-C',str(R),'show',BASE+':'+name]).stdout == (R / name).read_bytes()
    pending[name] = candidate
source_proof = json.loads((D / 'source-proof.json').read_text())
for name,row in source_proof['held_positive_fixtures'].items():
    assert hashlib.sha256((R / name).read_bytes()).hexdigest() == row['sha256']
for name,candidate in pending.items():
    (R / name).write_bytes(candidate)
status = 'User PAPER-local operating decision is now implemented in the real default PAPER composition: two source files and one genuine local-producer test. Readiness comes from the actual live/staged keyless PaperVenue execution, same physical Store/Writer health and captured reconciliation; missing/closed/mismatched evidence refuses. Market/risk checks and AI producer stay unchanged, live_lock stays None; the new control requires AI_UNKNOWN still reject. Five original positive execution/settings/recovery cases and their assertions remain byte-held, awaiting a genuine external-brain functional installation profile; no UID/image/installation/status proof is fabricated and no broker extension is implemented. Previous c1af invalidation fullPG GREEN B33/A0/archive59ac161f and SAME integrated23path source C0/744f0efd are actual; qualifying B33 is running on its frozen c1af source, independent of current edits. Native guard-inner diagnostic runs frozen c577 (product=c1af) on test3 with bounded actual load observations; it preserves original5s/6s, engine results/errors and all test subjects. New local3 fullPG/runtime/SAME delta review pending. Combined source delta since002 is26 paths (8 src/18 tests); all18 phase exits/hardening/mutations/whole V/verifiedmerge/release/officialdeploy remain OPEN. Normal startup sync75739 ended LOCK_HELD; earlier24623 failed sync-state server500/refused large deletions, no bypass. Policy/docs main push recovered unchanged at abaf95b5.'
p = R / 'docs/HANDOFF.md'
old = p.read_text(encoding='utf-8')
rows = old.splitlines(keepends=True)
replacements = {
 '- **Current P5 source:**':'- **Current P5 source:** '+status+'\n',
 '| Phase5 full closure |':'| Phase5 full closure | Root Codex01a20925 / win-naji | PAPER-local3 adopted; current static/runtime/delta review pending. Invalidation B33 and native guard-inner diagnostic running on their frozen sources. Genuine external AI positive fixture and original native5s protection remain; all18 full phase exits OPEN. |\n',
 '| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 |':'| P5-NATIVE-OPERATING-PRODUCERS-CACHE-20261125 | Root coordinator / Codex01a20925 / win-naji | Returned manifest9e1da30f source2/newtest1 adopted. Actual local evidence with AI_UNKNOWN refusal/LIVE lock unknown retained. Original five positive oracles byte-held; actual external-brain installation profile remains explicit prerequisite. Current official gates/SAME delta review pending. |\n',
 '| P5-INVALIDATION-PRODUCER-CACHE-20261125 |':'| P5-INVALIDATION-PRODUCER-CACHE-20261125 | Root coordinator / Codex01a20925 / win-naji | Actual c1af source4/newtest3 fullPG GREEN B33/A0/archive59ac161f; SAME source C0/744f0efd. Full selected B33 running on clean frozen c1af; no runtime/phase pass inferred. |\n',
}
for prefix,value in replacements.items():
    i, = [i for i,row in enumerate(rows) if row.startswith(prefix)]
    rows[i] = value
assert p.read_text(encoding='utf-8') == old
p.write_text(''.join(rows),encoding='utf-8',newline='\n')
p = R / 'docs/evidence/phase-5/report.md'
rows = p.read_text(encoding='utf-8').splitlines(keepends=True)
i, = [i for i,row in enumerate(rows) if row.startswith('Current checkpoint (')]
rows[i] = 'Current checkpoint (2026-11-25): '+status+'\n'
p.write_text(''.join(rows),encoding='utf-8',newline='\n')
p = R / 'docs/spec/mistakes-ledger.md'
old = p.read_text(encoding='utf-8')
marker = '### P5-PAPER-LOCAL-EVIDENCE-IS-NOT-EXCHANGE-PERMISSION-20261125'
assert marker not in old
p.write_text(old+'\n\n'+marker+'\n\nFive actual default-positive cases refused absent real-exchange network/permission facts even though execution is isolated local PAPER. User PAPER-LOCAL-OPERATING-EVIDENCE-20261125 explicitly separates these domains. The existing default collector now derives local operation from its actual live/staged keyless PAPER engine, same physical storage/Writer health and captured reconciliation. Unknown remains unavailable; actual market/risk/AI gates are retained and LIVE-lock remains unknown. A new genuine service/Store/evaluate control requires healthy local facts still refuse when AI evidence is missing and refuses the port after actual close. Existing positive assertions are not weakened: their missing real external-brain functional installation profile is explicit. Runtime qualification remains pending; local evidence makes no real-account health/permission claim.\n',encoding='utf-8',newline='\n')
files = [*pending,'docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md']
c.pipeline(R,'fix: derive isolated PAPER readiness from its actual local engine',files,'HEAD:claude/p5-path-merge',g.runner,expected_head=BASE)
head = g.git(R,'rev-parse','HEAD')
proof = {'base':BASE,'head':head,'clean':not g.git(R,'status','--porcelain'),'paths':[{'path':name,'sha256':hashlib.sha256(raw).hexdigest()} for name,raw in pending.items()],'manifest':str(D / 'manifest.json'),'manifest_sha256':hashlib.sha256((D / 'manifest.json').read_bytes()).hexdigest(),'original_five_positive_oracles_held':True,'runtime':False,'phase_acceptance':False}
assert set(g.git(R,'diff','--name-only',BASE,head,'--','.',':(exclude)docs/**').splitlines()) == set(pending)
(D.parent / 'adopted-union-source-proof.json').write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
p = A / 'current-v7.json'
v = json.loads(p.read_text())
assert v['p5_root_head'] == BASE and v['p5_current_root_code_head'] == BASE
v.update(p5_root_head=head,p5_current_root_code_head=head,p5_paper_local_operating_union=proof,main_pointer_head='abaf95b57b278abcaa1c584fdb8ead11eb18684c',updated_utc=datetime.now(timezone.utc).isoformat())
v['p5_current_source_review']={'status':'OPEN_LOCAL3_DELTA_REVIEW_DEBT','current_head':head,'previous_head':BASE,'previous_report':str(C / '.cache/p5-closure-20261123/review/p5-financial-c1af57.json'),'previous_report_sha256':'744f0efd4fce719242feef5664e2cdce2be6e2afa98a37297256f41b9ca2c688','unchanged_review_reusable':True}
v['p5_current_diagnostics'].update(all_terminal=False,current_guard_inner={'head':'c577b09972fdd4556b037cb6b9465a3a436f7df0','product_head':BASE,'label':'DIAG-P5-GUARD-INNER-c577b0-NB','session':80522,'observer_session':94714,'config':str(A / 'current-guard-inner-diagnostic-20261125/NB.json'),'state':'RUNNING_NOT_QUALIFYING'})
v['p5_current_invalidation_qualifying']={'head':BASE,'label':'P5-INVALIDATION-c1af57-B','scope':'ACTUAL_TOOL_SELECTED_33_PATHS','session':85239,'state':'RUNNING_NO_TERMINAL_CLAIM'}
v['p5_carrier_pr'].update(head=head,draft=True,merged=False)
p.write_text(json.dumps(v,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'head':head,'paths':3,'runtime':False,'phase_acceptance':False}))
