"""Adopt source-proven pure codec reuse and the actual financial lineage oracle."""
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
import ast
import hashlib
import importlib.util
import json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
BASE='22efb1970c3c6df26115e9d6c6c47eb36cdd56b4'
BEFORE='6bdfdf8affe5fd08b5bb73d1efd0c27abcdc8f93'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
def sha(raw):return hashlib.sha256(raw).hexdigest()
def definitions(tree):return {n.name:n for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
g=module('codec_lineage_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('codec_lineage_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BEFORE and not g.git(R,'status','--porcelain')
assert not g.git(R,'diff','--name-only',BASE,BEFORE,'--','.',':(exclude)docs/**')
core=R/'.cache/p5-workers/runtime-retirement-test-20261125/.cache/protection-codec-job-20261125'
oracle=R/'.cache/p5-primary-reservation-lineage-20261125/final'
assert sha((core/'final-delivery.json').read_bytes())=='431c4b65c4438602045698d3959b6c87da8475c06b454dbbcbb9456d44516ec3'
assert sha((oracle/'packet.json').read_bytes())=='11caf4f6a3c84fbbc051ad99a1733a12571efe07deeaeaa882892fe5d9d3073e'
rows=[
 {'path':'src/trader_domain/paper_protection.py','candidate':str(core/'paper_protection.candidate.py'),'sha256':'c0386856e5ce8c50dd70c25edeadf5f539a5d2932968235122715ef6b0fae7e0','patch':str(core/'codec.patch'),'patch_sha256':'38ea204b6e559a357dc37c1c8811980326fc8eac16ac160fdf788ca69570ca49'},
 {'path':'tests/unit/service/test_native_paper_primary_observed.py','candidate':str(oracle/'candidate.py'),'sha256':'236e366d177ae7492e88b2a35b838b43e637ad6cd97fb10feffd18e6d351cc3b','patch':str(oracle/'proposal.patch'),'patch_sha256':'7fbbf215229e5b12a6939dc5e2e66bf750d16a7a60797413b9955a27f1db676d'},
]
area=A/'guard-codec-reservation-20261125'
area.mkdir(exist_ok=False)
for row in rows:
    old=(R/row['path']).read_bytes()
    assert old==g.runner(['git','-C',str(R),'show',BASE+':'+row['path']]).stdout
    raw=Path(row['candidate']).read_bytes()
    assert sha(raw)==row['sha256'] and sha(Path(row['patch']).read_bytes())==row['patch_sha256']
    a,b=ast.parse(old),ast.parse(raw)
    left,right=definitions(a),definitions(b)
    assert left.keys()<=right.keys()
    if row['path'].startswith('src/'):
        assert [name for name in left if ast.dump(left[name])!=ast.dump(right[name])]==['protection_journal_data']
        full=right['_protection_journal_data_full']
        full.name='protection_journal_data'
        assert ast.dump(full)==ast.dump(left['protection_journal_data'])
        assert Counter(ast.dump(n) for n in ast.walk(a) if isinstance(n,ast.Assert))==Counter(ast.dump(n) for n in ast.walk(b) if isinstance(n,ast.Assert))
    else:
        assert [name for name in left if ast.dump(left[name])!=ast.dump(right[name])]==['_actual_primary_scenario']
        removed=Counter(ast.dump(n) for n in ast.walk(left['_actual_primary_scenario']) if isinstance(n,ast.Assert))-Counter(ast.dump(n) for n in ast.walk(right['_actual_primary_scenario']) if isinstance(n,ast.Assert))
        expected=ast.parse('assert len(reservations) == 1').body[0]
        assert removed==Counter({ast.dump(expected):1})
    row['base_sha256']=sha(old)
    g.runner(['git','-C',str(R),'apply','--check',row['patch']])
    stem=Path(row['path']).stem
    (area/(stem+'.before.py')).write_bytes(old)
    (area/(stem+'.candidate.py')).write_bytes(raw)
    (area/(stem+'.patch')).write_bytes(Path(row['patch']).read_bytes())
native_area=A/'writer-cost-baseline/DIAG-P5-FIX-22efb1-NBR1'
native_receipt=json.loads((C/'.cache/integration/receipts/DIAG-P5-FIX-22efb1-NBR1.json').read_text())
assert native_receipt['state']=='TERMINAL' and native_receipt['identity']=='PROVEN_CLEAN_AND_UNCHANGED'
assert json.loads((native_area/'cleanup.json').read_text())['removed']
native={'head':BASE,'receipt_exit':native_receipt['exit'],'archive':json.loads((native_area/'archive.json').read_text()),'summary':json.loads((native_area/'terminal-summary.json').read_text()),'measured':json.loads((native_area/'after-measured.json').read_text()),'qualified':False,'owned_frozen_removed':True}
load_area=A/'native-load-observations/DIAG-P5-FIX-22efb1-NBR1'
samples=[json.loads(path.read_text()) for path in sorted(load_area.iterdir()) if path.suffix=='.json' and path.name[:3].isdigit()]
assert any(row.get('status')=='TIMEOUT_INCOMPLETE' for row in samples) and not (load_area/'terminal.json').exists()
native['load']={'complete':False,'session':69379,'exit':1,'samples':samples,'terminal_receipt_observed':False,'load_attribution':'UNKNOWN','timeout_persistence_guard_actually_exercised':True}
(area/'prior-native22-result.json').write_text(json.dumps(native,indent=2)+'\n')
ack={'base':BASE,'before':BEFORE,'paths':rows,'source_ACK':'P5-GUARD-CODEC-AND-RESERVATION-ORACLE-20261125','root_claim':'Root01a20925/NAJI','independent_review':'PENDING_ACTUAL_ADOPTED_SOURCE','phase_acceptance':False,'runtime_after_actual_static_and_source_review_only':True,'no_native_savings_claim':True}
(area/'source-ack-before-write.json').write_text(json.dumps(ack,indent=2)+'\n')
for row in rows:
    (R/row['path']).write_bytes(Path(row['candidate']).read_bytes())
    g.runner(['git','-C',str(R),'apply','--reverse','--check',row['patch']])
message=('ROOT SOURCE ACK P5-GUARD-CODEC-AND-RESERVATION-ORACLE-20261125: exact domain codec c038/38ea and primary fixture236e/7fbb adopted over22ef. Same-text protection_journal_data pure parse uses existing once_by_bytes per-job scope only; old full strict parser body unchanged after rename, first/new text/error behavior held, result declared deeply immutable, all real source/parent/FULL/currentness/stage/money/readbudget checks remain outside cache. No new cache implementation/authority, no origin19 duplicate assumption, no claimed savings. Fixture replaces only invalid total-row assertion1 with bounded committed evaluation/recheck lineage proof: every old EXPIRED revoked row zero-held/unbound/no events/conflicts, one latest PRIMARY dispatch, WHOLE-book canonical projection singleton and quantity/margin/retained units, all23 other original assertions/knownfilled held. No product reservation/ledger history change. Prior original22 native actually reran after former holder GREEN1492: RED1/102.84s pytest/107.3runner/archive7420507b; commit2.593809553+origin1.510949844=4.104759397s preGuard, begin succeeds then initial checkpoint physical deadline at protection_origin→risk._event/read_events/query. This is prior source22, not new-code evidence. Retry load incomplete: one SSH0, one255, then original25s timeout; new timeout-evidence guard actually preserved partial metadata, no load attribution/fake terminal. All Root runtime/aux jobs terminal/archived/owned cleanup. ONE current full frozen PG and SAME actual integrated source review pending, then changed original x86/test3+load and NEW4. Original5s6s/TTL/FULL held. All18/broaderB/A/fullLinux/native/hardening/mutations/finalreview/merge/release/deploy OPEN.')
for file,prefixes in (
 ('docs/HANDOFF.md',('- **Current P5 source:**','| Phase5 full closure |','| P5-FILL-PROTECTION-20261124 |','| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |','| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |')),
 ('docs/evidence/phase-5/report.md',('Current checkpoint (2026-11-24):',)),
):
    path=R/file
    lines=path.read_text().splitlines(keepends=True)
    for prefix in prefixes:
        index,=[i for i,line in enumerate(lines) if line.startswith(prefix)]
        lines[index]=prefix+(' Root Codex01a20925 / NAJI | '+message+' |\n' if prefix.startswith('|') else ' '+message+'\n')
    path.write_text(''.join(lines),newline='\n')
path=R/'docs/spec/mistakes-ledger.md'
path.write_text(path.read_text()+'\n\n### 2026-11-25 — Count money-bearing reservations, preserve revoked history, and reuse only proven pure text parsing\n\nAfter the real-peer repair all four controls passed the old STALE boundary but the fixture assumed one total ledger row. Actual complete rows and L0 contracts prove a zero-held EXPIRED revocation tombstone plus the replacement bound to PRIMARY dispatch. Keep both histories; replace only the invalid count with bounded committed receipt lineage, revocation timestamps, whole-book positive-held conservation and existing filled quantity checks. Separately the reached SYSTEM Writer constructs and verifies the same immutable protection origin text repeatedly. Its pure strict codec may use the existing owned-job exact-text cache; retain the first full parse and every real parent/current/FULL/budget check. This proves duplicate work, not exact milliseconds saved, and gives no reason to cache19 distinct historical risk events or lift the5s6s product limits.\n',newline='\n')
files=[row['path'] for row in rows]+['docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md']
assert set(g.git(R,'diff','--name-only').splitlines())==set(files)
c.pipeline(R,'fix: preserve reservation lineage and reuse pure protection codec',files,'HEAD:claude/p5-path-merge',g.runner,expected_head=BEFORE)
head=g.git(R,'rev-parse','HEAD')
ack.update(head=head,clean=not bool(g.git(R,'status','--porcelain')))
(area/'source-proof.json').write_text(json.dumps(ack,indent=2)+'\n')
path=A/'current-v7.json'
value=json.loads(path.read_text())
value.update(p5_root_head=head,p5_current_root_code_head=head,p5_guard_codec_reservation_union=ack,p5_live_runtime_jobs=0,p5_native22_retry_terminal={'head':BASE,'archive_sha256':native['archive']['sha256'],'exit':native_receipt['exit'],'owned_frozen_removed':True,'load_complete':False},updated_utc=datetime.now(timezone.utc).isoformat(),next='Actual full frozen PG and SAME actual source review for guard codec +lineage fixture; changed original x86/test3+load and NEW4 next. All18/fullphase acceptance OPEN.')
path.write_text(json.dumps(value,indent=2)+'\n')
(C/'.cache/p5-closure-20261123/adopt_guard_codec_and_reservation_oracle_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'head':head,'base':BASE,'paths':len(rows),'all_prior_native22_jobs_terminal':True,'phase_acceptance':False}))
