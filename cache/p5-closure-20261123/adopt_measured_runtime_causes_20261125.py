"""Exact two measured repairs, plus retiring the completed intrusive CPU trace."""
from pathlib import Path
from collections import Counter
from datetime import datetime, timezone
import ast
import difflib
import hashlib
import importlib.util
import json

R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
C=Path('C:/Users/NSDAA/CRYPTO')
A=C/'.cache/integration/p5-continuity-20261124'
BASE='d62a92644cfe9334328df94a4fc113c4ca1370a4'
BEFORE='798890dcebdaf4e8e3c88c573d00c53fcac38241'
PRODUCT='b2dcca8b125512ed1844d5137e17462aa21d1b25'
def module(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    value=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value
def sha(raw):return hashlib.sha256(raw).hexdigest()
def definitions(tree):return {n.name:n for n in tree.body if isinstance(n,(ast.ClassDef,ast.FunctionDef,ast.AsyncFunctionDef))}
g=module('measured_runtime_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py')
c=module('measured_runtime_commit',C/'_wf/codex-01a20b61/checked_commit.py')
assert g.git(R,'rev-parse','HEAD')==BEFORE and not g.git(R,'status','--porcelain')
assert not g.git(R,'diff','--name-only',BASE,BEFORE,'--','.',':(exclude)docs/**')
core=R/'.cache/p5-workers/runtime-retirement-test-20261125/.cache/retained-pure-repeat-20261125'
peer=R/'.cache/p5-primary-live-peer-20261125/final'
assert sha((core/'final-delivery.json').read_bytes())=='5fd348dfd7d4ba3f8807839befba1167751bb04ece013db2087266aa7ce270c1'
assert sha((peer/'packet.json').read_bytes())=='46f9d65eb8968a3234afed2630d64169d95f79f7c2f572d0321df79e1db91858'
rows=[
 {'path':'src/trader/risk/native_paper.py','candidate':str(core/'native_paper.candidate.py'),'sha256':'29dde85e83019afca89d3ebea989cdd260b6d7be70e80d8d7b57f55a3a34507f','patch':str(core/'retained-scope.patch'),'patch_sha256':'c0d7a6f72fe676824aae32e146e21517ef624b982c29d3cef1a65b53d8f050bb'},
 {'path':'tests/unit/service/test_native_paper_primary_observed.py','candidate':str(peer/'candidate.py'),'sha256':'b49ad11094d6784e2d95dedee389a095671f98a72373d2deda6f2a30c16f6ffd','patch':str(peer/'proposal.patch'),'patch_sha256':'11627850c3fdb21b8b3f2aa47519d72cb1987507baba8a7b97233b2cbc24d4b6'},
]
area=A/'measured-runtime-causes-20261125'
area.mkdir(exist_ok=False)
fill_path='tests/unit/service/test_native_paper_fill_protection.py'
old_fill=(R/fill_path).read_bytes()
original_fill=g.runner(['git','-C',str(R),'show',PRODUCT+':'+fill_path]).stdout
assert sha(old_fill)=='15ca35876468fdfebde19aa2fda987478c070deab738b74752d3624dde417999'
assert sha(original_fill)=='2cd265308406091b7fce631d48ee32e0fc34f432966623a6dabd874375c826ec'
retire_patch=''.join(difflib.unified_diff(old_fill.decode().splitlines(keepends=True),original_fill.decode().splitlines(keepends=True),fromfile='a/'+fill_path,tofile='b/'+fill_path)).encode()
(area/'retire-cpu-profile.candidate.py').write_bytes(original_fill)
(area/'retire-cpu-profile.patch').write_bytes(retire_patch)
rows.append({'path':fill_path,'candidate':str(area/'retire-cpu-profile.candidate.py'),'sha256':sha(original_fill),'patch':str(area/'retire-cpu-profile.patch'),'patch_sha256':sha(retire_patch)})
for row in rows:
    old=(R/row['path']).read_bytes()
    assert old==g.runner(['git','-C',str(R),'show',BASE+':'+row['path']]).stdout
    raw=Path(row['candidate']).read_bytes()
    assert sha(raw)==row['sha256'] and sha(Path(row['patch']).read_bytes())==row['patch_sha256']
    before,after=ast.parse(old),ast.parse(raw)
    old_asserts=Counter(ast.dump(n) for n in ast.walk(before) if isinstance(n,ast.Assert))
    new_asserts=Counter(ast.dump(n) for n in ast.walk(after) if isinstance(n,ast.Assert))
    assert old_asserts<=new_asserts
    if row['path'].startswith('src/'):
        left,right=definitions(before),definitions(after)
        changed=[name for name in left if ast.dump(left[name])!=ast.dump(right[name])]
        assert changed==['NativePaperBackend']
        methods_a,methods_b=definitions(left[changed[0]]),definitions(right[changed[0]])
        assert [name for name in methods_a if ast.dump(methods_a[name])!=ast.dump(methods_b[name])]==['publish']
        a,b=methods_a['publish'].body,methods_b['publish'].body
        assert isinstance(b[-1],ast.With) and len(b[-1].items)==1
        call=b[-1].items[0].context_expr
        assert isinstance(call,ast.Call) and isinstance(call.func,ast.Name) and call.func.id=='financial_job_scope' and not call.args and not call.keywords
        prefix=len(b)-1
        assert [ast.dump(n) for n in a[:prefix]]==[ast.dump(n) for n in b[:prefix]]
        assert [ast.dump(n) for n in a[prefix:]]==[ast.dump(n) for n in b[-1].body]
    row['base_sha256']=sha(old)
    g.runner(['git','-C',str(R),'apply','--check',row['patch']])
    stem=Path(row['path']).stem
    (area/(stem+'.before.py')).write_bytes(old)
    (area/(stem+'.candidate.py')).write_bytes(raw)
    (area/(stem+'.patch')).write_bytes(Path(row['patch']).read_bytes())
ack={'base':BASE,'before':BEFORE,'paths':rows,'source_ACK':'P5-MEASURED-RUNTIME-CAUSES-20261125','root_claim':'Root01a20925/NAJI','independent_review':'PENDING_ACTUAL_ADOPTED_SOURCE','phase_acceptance':False,'decisions':['SOURCE-QUALITY-FIRST-REFUSAL-20261125','RETAINED-PURE-REPEAT-20261125','P5-CPU-PROFILE-RETIRE-AFTER-MEASUREMENT-20261125'],'actual_measurement':'causal-observer-terminal-20261125/results.json','runtime_after_actual_static_and_source_review_only':True}
(area/'source-ack-before-write.json').write_text(json.dumps(ack,indent=2)+'\n')
for row in rows:
    (R/row['path']).write_bytes(Path(row['candidate']).read_bytes())
    g.runner(['git','-C',str(R),'apply','--reverse','--check',row['patch']])
message=('ROOT SOURCE ACK P5-MEASURED-RUNTIME-CAUSES-20261125: exact Core29dde/c0d7 native backend scope +SourceReuseb49/1162 live-peer fixture, plus Root exact Fill2cd restoration retiring completed intrusive CPU profiler. SOURCE-QUALITY-FIRST-REFUSAL: original controlled fixture deliberately quiets real stream before yielding; primary scenario now uses existing real live-peer context/production market observation and existing ca81 separate functional submit boundary. Original real freshness, assertions, request arguments and repeat semantics held; no TTL/restamp/product deadline lift. RETAINED-PURE-REPEAT: existing financial_job_scope wraps only unchanged synchronous NativePaperBackend.publish body on actual Retained worker, all checks/order held; six entry checks remain, pure encode may reuse same immutable object within that job, Writer scopes remain separate, no result/authority cache. P5-CPU-PROFILE-RETIRE-AFTER-MEASUREMENT: exact pre-profiler Fill test2cd restores every old assertion/operation/clock and earlier finite observers after actual d62 CPU data archived; profiler Writer AssertionError UNKNOWN and native origin UNREACHED remain preserved, no cost attribution from that data. Author shadow statics are preparation; ONE actual full frozen static +SAME actual integrated source review pending before current unprofiled original x86/test3 and NEW4 diagnostics. No savings/current pass claimed. Source owner Root, no author runtime. All18/full gates/mutations/finalreview/verifiedmerge/release/deploy OPEN.')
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
path.write_text(path.read_text()+'\n\n### 2026-11-25 — Resume the real controlled stream and scope repeated pure work on its actual worker\n\nFour primary-source controls first refused at execution preconditions with NO_TRADE/DISCONNECTED quality; fresh report-asof timestamps did not prove fresh upstream quotes. Source showed the controlled fixture deliberately quieted its peer before yielding, while REST refresh could not feed mark/book canaries. Reuse the existing live-peer and production observation boundaries, with the existing separate functional submit budget, preserving real freshness and request/replay assertions. A separate actual Retained profile recorded six observed-capture/transition encoding checks in one synchronous backend.publish. Open its existing pure financial job scope at that actual worker boundary while retaining every check and separate Writer scope. Do not infer a new origin cache from19 decoder calls without duplicate-key evidence. Once measured, retire the intrusive CPU profiler by exact restoration of the pre-profiler timed test; archive all measurements/faults and judge original5s/6s product behavior without that diagnostic workload.\n',newline='\n')
files=[row['path'] for row in rows]+['docs/HANDOFF.md','docs/evidence/phase-5/report.md','docs/spec/mistakes-ledger.md']
assert set(g.git(R,'diff','--name-only').splitlines())==set(files)
c.pipeline(R,'fix: restore live primary fixture and scope retained pure work',files,'HEAD:claude/p5-path-merge',g.runner,expected_head=BEFORE)
head=g.git(R,'rev-parse','HEAD')
ack.update(head=head,clean=not bool(g.git(R,'status','--porcelain')))
(area/'source-proof.json').write_text(json.dumps(ack,indent=2)+'\n')
path=A/'current-v7.json'
value=json.loads(path.read_text())
value.update(p5_root_head=head,p5_current_root_code_head=head,p5_runtime_cause_repairs_union=ack,p5_live_runtime_jobs=0,updated_utc=datetime.now(timezone.utc).isoformat(),next='Actual frozen full static and SAME exact source review for measured-cause fixes and retired profiler; original x86/test3+load and NEW4 changed diagnostics next. All18/phase acceptance OPEN.')
path.write_text(json.dumps(value,indent=2)+'\n')
(C/'.cache/p5-closure-20261123/adopt_measured_runtime_causes_20261125.py').write_bytes(Path(__file__).read_bytes())
print(json.dumps({'head':head,'base':BASE,'paths':len(rows),'phase_acceptance':False}))
