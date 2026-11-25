"""Fresh configs for exact adopted finite observers; current product remains42f4."""
from pathlib import Path
import ast,hashlib,importlib.util,json
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO')
HEAD='b2dcca8b125512ed1844d5137e17462aa21d1b25';BASE='d2095fa90ed11a7eb3c6df3a3ba909173baf7d4a'
PG=C/'.cache/integration/p5-continuity-20261124/integrated-p5-current/PG-P5-THREE-REPAIRS-b2dcca/result.json'
s=importlib.util.spec_from_file_location('finite_config_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');g=importlib.util.module_from_spec(s);s.loader.exec_module(g)
assert not g.git(R,'status','--porcelain')
g.runner(['git','-C',str(R),'merge-base','--is-ancestor',HEAD,'HEAD'])
assert not g.git(R,'diff','--name-only',HEAD,'HEAD','--','.',':(exclude)docs/**')
assert g.git(R,'diff','--name-only',BASE,HEAD,'--','src','scripts').splitlines()==['src/trader/store/repos/paper.py','src/trader/store/repos/paper_protection.py']
proof=json.loads((C/'.cache/integration/p5-continuity-20261124/three-concrete-repairs-20261125/source-proof.json').read_text());assert proof['head']==HEAD
paths=sorted(row['path'] for row in proof['paths'] if row['path'].startswith('tests/'));source_paths=sorted(row['path'] for row in proof['paths'] if row['path'].startswith('src/'));assert g.git(R,'diff','--name-only',BASE,HEAD,'--','tests').splitlines()==paths
for row in proof['paths']:assert hashlib.sha256((R/row['path']).read_bytes()).hexdigest()==row['sha256']
pg=json.loads(PG.read_text());assert pg['head']==HEAD and pg['exit']==0
assert json.loads((PG.parent/'cleanup.json').read_text())['removed']
review=R/'.cache/p5-closure-20261123/review/p5-financial-8314.json';raw=review.read_bytes();v=json.loads(raw);assert v['head']==HEAD and v['status']=='CLOSED0_SOURCE_REVIEW_ONLY' and v['combined_source_review_complete'] and not v['findings']
digest=hashlib.sha256(raw).hexdigest();name='p5-financial-8314.closed-'+HEAD[:8]+'-'+digest[:8]+'.json'
for root in (R,C):
    target=root/'.cache/p5-closure-20261123/review'/name;assert not target.exists() or target.read_bytes()==raw
    if not target.exists():target.write_bytes(raw)
out=R/'.cache/p5-three-repair-runs-b2dcca-20261125';out.mkdir(exist_ok=False)
config=json.loads((R/'.cache/p5-combined-runs-42f4ef-20261125/B.json').read_text());config.update(head=HEAD,source=str(R),context_reference=BASE,pg_result=str(PG),review_path=str(R/'.cache/p5-closure-20261123/review'/name),review_sha256=digest,expected_source_changes=source_paths,expected_test_changes=paths,test_sha256='2cd265308406091b7fce631d48ee32e0fc34f432966623a6dabd874375c826ec');config.pop('nodes',None)
monitor=(R/'.cache/p5-prelude-runs-984f1fa5/monitor-B.py').read_text();ol="label = 'DIAG-P5-PRELUDE-984f1fa5-B'";oh="head = '984f1fa54a4bea4e3cca2d83b976cfbcf1527e27'";assert monitor.count(ol)==monitor.count(oh)==1
for suffix,target,nodes in (('NEW4','x86',['tests/unit/store/test_primary_observed_source_after_own_full.py']),('B','x86',None),('NB','test3',None)):
    label='DIAG-P5-THREE-b2dcca-'+suffix;c=dict(config,label=label,target=target)
    if nodes:c['nodes']=nodes
    (out/(suffix+'.json')).write_text(json.dumps(c,indent=2)+'\n')
    if target=='x86':
        m=monitor.replace(ol,'label = '+repr(label)).replace(oh,'head = '+repr(HEAD));ast.parse(m);(out/('monitor-'+suffix+'.py')).write_text(m)
print(json.dumps({'head':HEAD,'configs':str(out),'review_sha256':digest,'targets':['x86','test3'],'diagnostic':True,'replayed_causal_green':False}))
