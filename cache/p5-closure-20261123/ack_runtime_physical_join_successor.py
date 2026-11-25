"""Grant the exact measured cycle fix and the real pytest group-message repair."""
from pathlib import Path
import ast
import hashlib
import importlib.util
import json

ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON=Path('C:/Users/NSDAA/CRYPTO')
PACKET=ROOT/'.cache/p5-workers/runtime-retirement-test-20261125/.cache/runtime-retirement-fix-20261125'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
g=module('physical_join_ack_git',ROOT/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('physical_join_ack_commit',CANON/'_wf/codex-01a20b61/checked_commit.py')
head=g.git(ROOT,'rev-parse','HEAD')
assert head=='a7a3c458598e8e3cfef0959d7b0829e730e85557' and not g.git(ROOT,'status','--porcelain')
old=CANON/'.cache/integration/p5-continuity-20261124/writer-cost-baseline/DIAG-P5-RETIRE-OLD-328696-B'
assert json.loads((old/'cleanup.json').read_text())['removed']
assert json.loads((old/'archive.json').read_text())['sha256']=='b713b173f02ee20dc39afff7a375edf69a71ccbbd36c2d55f56c604f99af586d'
summary=json.loads((old/'terminal-summary.json').read_text())
assert summary['steps']['pytest-B']['report']['outcomes']=={'failed':1}
lines=(CANON/'.cache/integration/receipts/DIAG-P5-RETIRE-OLD-328696-B.stdout.txt').read_text().splitlines()
marker='RUNTIME-PROTECTION-CYCLE-FAILED-CONTROL '
payload,=[ast.literal_eval(line[len(marker):]) for line in lines if line.startswith(marker)]
assert payload=={'original_writer_error_stored':True,'writer_operation_calls':1,'publisher_reaped':True,'full_close_entered':True,'original_error_reached_child':False,'pending_protection_children':1,'runtime_retirement_done':False,'runtime_fully_retired':False}
assert hashlib.sha256((PACKET/'successor.patch').read_bytes()).hexdigest()=='0df0158e917a75082d8b4c61d2b33d97fc318bd828e21ac5b17ca906a6b86919'
g.git(ROOT,'apply','--check',str(PACKET/'successor.patch'))
note=('ROOT EXPANDED SOURCE ACK P5-PHYSICAL-JOIN-SUCCESSOR-20261125: actual old328696 '
    'causal diagnostic TERMINAL RED1/44.27s/runner46.7/archiveb713b173, clean/ownedcleanup. '
    'Scalar BEFORE cleanup proves error stored, Writer called1, publisher reaped, full '
    'Protection.close entered, pending child1/error-not-delivered, full retirement still '
    'pending. Final reported9589f992 is separate existing fixture Group-message mismatch, '
    'not relabelled Timeout: locked pytest9.1.1 wheel37a86b45 raises uses group.message '
    'without subexception suffix, while initial_state fixture used str(group). Core '
    'may now continue SAME current test worker/branch from released83db/source328696 '
    'AFTER its actual end-sync terminates, author new claim+normal sync before writes. '
    'ONLY exact successorpatch0df0158e: runtime.py69e/2d2c terminal-error await uses '
    'existing RetainedJob.reap; initial_state2171ac39 cleanup match chooses group.message '
    'and ordinary str unchanged. Keep original exception type/identity, real shutdown/'
    'protection/source joins, accounting and all29 other Runtime methods; no new '
    'retirement owner/flag/deadline. Existing d9 regression/all8 controls held. Source '
    'static two-file shadow pending/actual full PG required, then Root ONE changed '
    'causal diagnostic, no identical old replay; integrated review debt OPEN. No '
    'author runtime or Store/SystemJournal edits. Native5s/full18/final release OPEN.')
path=ROOT/'docs/HANDOFF.md'
raw=path.read_bytes()
rows=raw.decode('utf-8').splitlines(keepends=True)
for prefix,value in (
    ('- **Current P5 source:**','- **Current P5 source:** Root product still984f; Core test-only328696 old causal failure is proven and archived. SourceReuse actual7bca4path candidate is separate/unmerged/fullPG pending. '+note+'\n'),
    ('| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |','| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE | Core under Root01a20925 / win-naji | '+note+' |\n'),
):
    index,=[i for i,row in enumerate(rows) if row.startswith(prefix)]
    rows[index]=value
path.write_text(''.join(rows),encoding='utf-8',newline='\n')
path=ROOT/'docs/evidence/phase-5/report.md'
raw=path.read_bytes()
rows=raw.decode('utf-8').splitlines(keepends=True)
index,=[i for i,row in enumerate(rows) if row.startswith('Current checkpoint (2026-11-24):')]
rows[index]=rows[index].rstrip('\n')+' '+note+'\n'
assert path.read_bytes()==raw
path.write_text(''.join(rows),encoding='utf-8',newline='\n')
c.pipeline(ROOT,'docs: record actual retirement cycle and authorize exact physical-join successor',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=head)
new=g.git(ROOT,'rev-parse','HEAD')
area=CANON/'.cache/integration/p5-continuity-20261124/runtime-retirement-successor-20261125'
area.mkdir(exist_ok=False)
(area/'old-causal-state.json').write_text(json.dumps(payload,indent=2)+'\n',encoding='utf-8')
for name in ('successor.patch','successor-proof.json'):
    (area/name).write_bytes((PACKET/name).read_bytes())
ack={'root_claim':new,'old_source':'328696256266a61843d373894e96d5005561dfd3','old_archive':'b713b173f02ee20dc39afff7a375edf69a71ccbbd36c2d55f56c604f99af586d','old_cycle_proven_before_cleanup_mask':True,'patch_sha256':'0df0158e917a75082d8b4c61d2b33d97fc318bd828e21ac5b17ca906a6b86919','paths':['src/trader/sys/service/paper_runtime.py','tests/unit/service/test_native_paper_initial_state.py'],'same_existing_test_branch':True,'author_runtime':False,'phase_acceptance':False}
(area/'root-source-ack.json').write_text(json.dumps(ack,indent=2)+'\n',encoding='utf-8')
path=CANON/'.cache/integration/p5-continuity-20261124/current-v7.json'
value=json.loads(path.read_text())
value.update(p5_root_head=new,p5_live_runtime_jobs=0,p5_runtime_retirement_successor=ack,next='Core exact two-file successor/current static/fullPG then Root changed causal test; SourceReuse7bca fullPG and Root4real controls independently. Full18/5s/current integrated review OPEN.')
path.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
(CANON/'.cache/p5-closure-20261123/ack_runtime_physical_join_successor.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps(ack))
