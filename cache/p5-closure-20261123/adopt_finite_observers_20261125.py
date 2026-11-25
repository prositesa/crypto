"""Contextual exact two-observer adoption; product bytes remain current42f4."""
from pathlib import Path
from collections import Counter
from datetime import datetime,timezone
import ast,hashlib,importlib.util,json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO');BASE='42f4ef4a2380ee73d932efedc0b7679f1ddf64e0'
def mod(n,p):
    s=importlib.util.spec_from_file_location(n,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
g=mod('observer_union_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=mod('observer_union_commit',C/'_wf/codex-01a20b61/checked_commit.py')
head=g.git(R,'rev-parse','HEAD');assert head=='f40dd64ab59ab8f173615e384680f4eb6e8613fa' and not g.git(R,'status','--porcelain')
assert not g.git(R,'diff','--name-only',BASE,head,'--','.',':(exclude)docs/**')
area=C/'.cache/integration/p5-continuity-20261124/combined-observers-20261125';area.mkdir(exist_ok=False)
core=R/'.cache/p5-workers/runtime-retirement-test-20261125/.cache/native-step-reconstruction-20261125';new=R/'.cache/p5-primary-new4-observer/final'
rows=(('tests/unit/service/test_native_paper_fill_protection.py',core/'candidate_test.py','2cd265308406091b7fce631d48ee32e0fc34f432966623a6dabd874375c826ec',core/'observer.patch','7b2aa311ab692965361a2eb342b5d8d77ca3b583bee1497f0ac3ba0549390658','protection_cause',0),('tests/unit/store/test_primary_observed_source_after_own_full.py',new/'candidate.py','bebba71ebb3c4a490f7eaaf3b08b4dae21ed21874e72a024937c43f5dd256b7d',new/'observer.patch','b18db7590794398c12fa0cb6ac321259d8c637cd1faf894f5b3e0bb9415dc208','test_genuine_primary_new_source_reuses_only_its_own_full_and_matches_original_bytes',1))
checks=[]
for target,candidate,digest,patch,patchdigest,changed,timers in rows:
    old=(R/target).read_bytes();raw=candidate.read_bytes();assert hashlib.sha256(raw).hexdigest()==digest and hashlib.sha256(patch.read_bytes()).hexdigest()==patchdigest
    assert old==g.runner(['git','-C',str(R),'show',BASE+':'+target]).stdout
    before,after=ast.parse(old),ast.parse(raw)
    def defs(t):return {n.name:n for n in t.body if isinstance(n,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef))}
    a,b=defs(before),defs(after);assert set(a)<=set(b);assert [k for k in a if ast.dump(a[k])!=ast.dump(b[k])]==[changed]
    assert Counter(ast.dump(n) for n in ast.walk(before) if isinstance(n,ast.Assert))==Counter(ast.dump(n) for n in ast.walk(after) if isinstance(n,ast.Assert))
    def count(t,name):return sum(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute) and n.func.attr==name for n in ast.walk(t))
    for label in ('create_task','sleep','monotonic_ns','utc_ns','execute','query','_active'):
        assert count(before,label)==count(after,label),(target,label)
    assert count(after,'call_later')==count(before,'call_later')+timers
    g.runner(['git','-C',str(R),'apply','--check',str(patch)])
    (area/(Path(target).stem+'.before.py')).write_bytes(old);(area/(Path(target).stem+'.candidate.py')).write_bytes(raw);(area/(Path(target).stem+'.patch')).write_bytes(patch.read_bytes())
    checks.append({'path':target,'sha256':digest,'base_sha256':hashlib.sha256(old).hexdigest(),'patch_sha256':patchdigest,'changed_existing_definition':changed,'all_other_definitions_AST_held':len(a)-1,'all_old_assertions_AST_multiset_held':True,'control_SQL_clock_calls_held':True})
ack={'root_claim':'Root01a20925/NAJI existing Phase5 source lease','base':BASE,'before':head,'paths':checks,'product_source_unchanged':True,'source_ACK':'P5-FINITE-OBSERVERS-20261125','runtime_authorized_after_actual_static_and_source_review_only':True,'qualifying':False,'phase_acceptance':False}
(area/'source-ack-before-write.json').write_text(json.dumps(ack,indent=2)+'\n')
for target,candidate,digest,patch,patchdigest,changed,timers in rows:
    (R/target).write_bytes(candidate.read_bytes());g.runner(['git','-C',str(R),'apply','--reverse','--check',str(patch)])
assert not g.git(R,'diff','--name-only',BASE,'--','src','scripts')
assert set(g.git(R,'diff','--name-only',BASE,'--','tests').splitlines())=={r[0] for r in rows}
message='ROOT SOURCE ACK P5-FINITE-OBSERVERS-20261125: Root adopts exact Core2cd/patch7b2aa311/proofca660b1a and NEW4bebba/patchb18db759/packeta99a/inverse27d4 into the current PR216 carrier; only two testfiles change, all product/src/scripts exact42f4 and every old assert/SQL/Clock/control call held. Source/Core shadowstatic06/v10GREEN and SAME integrated CACHE advisory0 are preparation, not actual source acceptance. New steps: six exact defining/bound decoder/prepare categories, actual per-invocation operation closure/TLS (not mutable across-await job slot), max4fixedRuntime roles+1existing origin read/max8calls perlabelphase/24deferred refs perscope; original workload/budgets unchanged, grouping after horizon, late/missing/capped UNKNOWN and overheadNOT_ISOLATED, no authority/cache/parent check removal. NEW4 sameTask/originalscenario once/onefunctional30sTimer, actual8Task/48await/24trace/3x160arg caps; follows held context generator/retirement/reap/gather references without census; global HANDLED/PY_THROW filtered to5realboundarycodes and firstevent not automatically causal; final emits then releases refs/monitor. Both source leases remain Root. Next ONE official combined frozen fullPG and SAME actual source review, then changed NEW4/x86 original/test3+actualload diagnostics. Existing6d4e native5.219818573s/NEW4INFRA2837/realretirementGREENa1b69 remain preserved. All18/whole gates/mutations/finaltrain/merge/release/deploy OPEN.'
for f,prefix in (('docs/HANDOFF.md','- **Current P5 source:**'),('docs/evidence/phase-5/report.md','Current checkpoint (2026-11-24):')):
    p=R/f;s=p.read_text();lines=s.splitlines(keepends=True);i,=[i for i,line in enumerate(lines) if line.startswith(prefix)];lines[i]=prefix+' '+message+'\n';p.write_text(''.join(lines),newline='\n')
p=R/'docs/HANDOFF.md';lines=p.read_text().splitlines(keepends=True)
for prefix in ('| Phase5 full closure |','| P5-FILL-PROTECTION-20261124 |','| P5-RUNTIME-PROTECTION-RETIREMENT-CACHE |','| P5-JOURNAL-OWN-FULL-LATENCY-CACHE |'):
    i,=[i for i,line in enumerate(lines) if line.startswith(prefix)];lines[i]=prefix+' Root Codex01a20925 / NAJI | '+message+' |\n'
p.write_text(''.join(lines),newline='\n')
p=R/'docs/spec/mistakes-ledger.md';s=p.read_text();s+='\n\n### 2026-11-25 — Observe the retained async wait, not only idle executor threads\n\nTwo genuine NEW4 attempts ended INFRA at their owned180s observation windows with no Gate/per-case result. Synchronous120s stacks showed idle workers and asyncio.run, which cannot identify the async cause or prove it equals the repaired publisher cycle. The same test now has one finite same-Task30s Timer plus first observed boundary events and capped actual await/context-generator/retirement/reap links. Keep the original scenario/arguments/errors/assertions; a handled/thrown boundary event is not automatically causal, and missing/opaque/capped/faulted observations stay UNKNOWN. No new cancellation, timeout, census, product safety rule or clock lift.\n\n### 2026-11-25 — Measure each actual invocation and patch its actual imported aliases\n\nThe old three named decoder wrappers captured zero, which was not absence of JSON/replay. Current native prelude5.2198s and x86 Writer step-decode stack locate remaining work but do not assign its CPU. Six finite step/prepare hooks now distinguish Retained and Writer phases and group exact held bytes after the horizon. Review caught a proposed mutable job slot across await that could misattribute a concurrently refused operation; each measured original operation now carries its own closure/TLS instead. The paper_risk bound decode alias receives the same defining wrapper exactly once. Original workload/5s6s/FULL/caches are held, sample limits/drops/late spans explicit; this diagnostic does not authorize a new product cache or skipped parent validation.\n';p.write_text(s,newline='\n')
files=[r[0] for r in rows]+['docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md'];assert set(g.git(R,'diff','--name-only').splitlines())==set(files)
c.pipeline(R,'test: observe exact P5 async cause and step reconstruction costs',files,'HEAD:claude/p5-path-merge',g.runner,expected_head=head)
actual=g.git(R,'rev-parse','HEAD');ack.update(head=actual,clean=not bool(g.git(R,'status','--porcelain')));(area/'source-proof.json').write_text(json.dumps(ack,indent=2)+'\n')
p=C/'.cache/integration/p5-continuity-20261124/current-v7.json';v=json.loads(p.read_text());v.update(p5_root_head=actual,p5_current_root_code_head=actual,p5_finite_observer_union=ack,p5_live_runtime_jobs=0,updated_utc=datetime.now(timezone.utc).isoformat(),next='ONE current full static +SAME actual source review for finite2testobserver union; changed NEW4/x86/test3+load only. All18/finaltrain/merge/release/deploy OPEN.');p.write_text(json.dumps(v,indent=2)+'\n')
(C/'.cache/p5-closure-20261123/adopt_finite_observers_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'head':actual,'product_source':BASE,'changed_tests':len(rows),'phase_acceptance':False}))
