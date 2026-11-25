from pathlib import Path
import importlib.util,json
from datetime import datetime,timezone
R=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');C=Path('C:/Users/NSDAA/CRYPTO')
def mod(name,p):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
g=mod('running_combined_git',R/'.cache/p5-closure-20261123/checked_git_evidence.py');c=mod('running_combined_commit',C/'_wf/codex-01a20b61/checked_commit.py')
head=g.git(R,'rev-parse','HEAD');assert head=='d9cf8be211c017369ed6723066518c313cea7e8a' and not g.git(R,'status','--porcelain')
review=json.loads((R/'.cache/p5-closure-20261123/review/p5-financial-8314.json').read_text());assert review['head']=='42f4ef4a2380ee73d932efedc0b7679f1ddf64e0' and not review['findings']
receipts={}
for suffix in ('CAUSAL','NEW4'):
    label='DIAG-P5-COMBINED-42f4ef-'+suffix
    v=json.loads((C/'.cache/integration/receipts'/(label+'.json')).read_text());assert v['before']['head']==review['head']
    receipts[suffix]={'label':label,'observed_state':v['state'],'exit':v.get('exit')}
a='Same integrated review is in progress; current combined causal test, four genuine NEW/reuse/foreign/rollback controls and original delayed-fill x86/test3 with actual load are NEXT, no current runtime result yet.'
b='SAME integrated source review CLOSED0/dddf3e08 on actual42f4, no runtime/phase credit. Root current changed CAUSAL and NEW4 diagnostics are dispatched via official receipts on separate frozen42f4 trees; observed RUNNING, no outcome yet, each own predeclared180s host pytest-observation window. Sessions1992/58903, monitors76590/34019; original delayed-fill x86/test3+actual load follows directed terminal results. Latest Root normal sync7984 terminal LOCK_HELD; original lock preserved, no override.'
for f,count in (('docs/HANDOFF.md',9),('docs/evidence/phase-5/report.md',1)):
    p=R/f;raw=p.read_text();assert raw.count(a)==count;p.write_text(raw.replace(a,b),newline='\n')
c.pipeline(R,'docs: bind current P5 source review and changed-control dispatch',['docs/HANDOFF.md','docs/evidence/phase-5/report.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=head)
new=g.git(R,'rev-parse','HEAD');p=C/'.cache/integration/p5-continuity-20261124/current-v7.json';v=json.loads(p.read_text());v.update(p5_root_head=new,p5_live_runtime_jobs=sum(x['observed_state']!='TERMINAL' for x in receipts.values()),p5_combined_source_review={'head':review['head'],'sha256':'dddf3e08061b3533981b7cc97a5d392420e5a5129ba719f7cc05491d2cb2320b','status':'CLOSED0_SOURCE_REVIEW_ONLY'},p5_combined_controls={'head':review['head'],'receipts':receipts,'sessions':{'CAUSAL':1992,'NEW4':58903,'monitor_CAUSAL':76590,'monitor_NEW4':34019},'qualification':False},updated_utc=datetime.now(timezone.utc).isoformat());p.write_text(json.dumps(v,indent=2)+'\n')
print(json.dumps({'root':new,'receipts':receipts,'phase_acceptance':False}))
