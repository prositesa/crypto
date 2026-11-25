"""Finite changed-source controls and original-consumer configurations; no old replay."""
from pathlib import Path
import ast,hashlib,importlib.util,json
ROOT=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO')
CANON=Path('C:/Users/NSDAA/CRYPTO')
HEAD='42f4ef4a2380ee73d932efedc0b7679f1ddf64e0'
BASE='984f1fa54a4bea4e3cca2d83b976cfbcf1527e27'
PG=CANON/'.cache/integration/p5-continuity-20261124/integrated-p5-current/PG-P5-OBSERVED-RETIRE-42f4ef/result.json'
spec=importlib.util.spec_from_file_location('combined_controls_git',ROOT/'.cache/p5-closure-20261123/checked_git_evidence.py')
g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
proof=json.loads((CANON/'.cache/integration/p5-continuity-20261124/observed-retirement-current-union-20261125/complete.json').read_text())
assert proof['head']==HEAD and proof['code_paths']==7
assert not g.git(ROOT,'status','--porcelain')
g.runner(['git','-C',str(ROOT),'merge-base','--is-ancestor',HEAD,'HEAD'])
assert not g.git(ROOT,'diff','--name-only',HEAD,'HEAD','--','.',':(exclude)docs/**')
assert set(g.git(ROOT,'diff','--name-only',BASE,HEAD,'--','.',':(exclude)docs/**').splitlines())==set(proof['source_equation'])
for p,ref in proof['source_equation'].items():
    assert (ROOT/p).read_bytes()==g.runner(['git','-C',str(ROOT),'show',ref+':'+p]).stdout
pg=json.loads(PG.read_text());assert pg['head']==HEAD and pg['exit']==0
assert json.loads((PG.parent/'cleanup.json').read_text())['removed']
review=ROOT/'.cache/p5-closure-20261123/review/p5-financial-8314.json'
raw=review.read_bytes();value=json.loads(raw)
assert value['head']==HEAD and value['status']=='CLOSED0_SOURCE_REVIEW_ONLY' and not value['findings'] and value['combined_source_review_complete']
digest=hashlib.sha256(raw).hexdigest()
name='p5-financial-8314.closed-'+HEAD[:8]+'-'+digest[:8]+'.json'
for root in (ROOT,CANON):
    target=root/'.cache/p5-closure-20261123/review'/name
    assert not target.exists() or target.read_bytes()==raw
    if not target.exists():target.write_bytes(raw)
out=ROOT/'.cache/p5-combined-runs-42f4ef-20261125';out.mkdir(exist_ok=False)
config=json.loads((ROOT/'.cache/p5-prelude-runs-984f1fa5/B.json').read_text())
config.update(head=HEAD,source=str(ROOT),context_reference=BASE,pg_result=str(PG),review_path=str(ROOT/'.cache/p5-closure-20261123/review'/name),review_sha256=digest,expected_source_changes=sorted(p for p in proof['source_equation'] if p.startswith('src/')),expected_test_changes=sorted(p for p in proof['source_equation'] if p.startswith('tests/')))
monitor=(ROOT/'.cache/p5-prelude-runs-984f1fa5/monitor-B.py').read_text()
old_label="label = 'DIAG-P5-PRELUDE-984f1fa5-B'";old_head="head = '984f1fa54a4bea4e3cca2d83b976cfbcf1527e27'"
assert monitor.count(old_label)==monitor.count(old_head)==1
cases=(('CAUSAL','x86',['tests/unit/service/test_native_paper_protection.py::test_runtime_error_reaps_publisher_before_joining_protection_child']),('NEW4','x86',['tests/unit/store/test_primary_observed_source_after_own_full.py']),('B','x86',None),('NB','test3',None))
for suffix,target,nodes in cases:
    label='DIAG-P5-COMBINED-42f4ef-'+suffix
    c=dict(config,label=label,target=target)
    if nodes:c['nodes']=nodes
    (out/(suffix+'.json')).write_text(json.dumps(c,indent=2)+'\n')
    if target=='x86':
        m=monitor.replace(old_label,'label = '+repr(label)).replace(old_head,'head = '+repr(HEAD));ast.parse(m)
        (out/('monitor-'+suffix+'.py')).write_text(m)
print(json.dumps({'head':HEAD,'configs':str(out),'review':digest,'labels':[x[0] for x in cases],'qualification':False}))
