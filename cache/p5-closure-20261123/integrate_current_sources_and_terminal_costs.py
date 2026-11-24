"""Join the two reviewed disjoint branches; record actual measured causes before repair."""
from datetime import datetime,timezone
from pathlib import Path
import hashlib,importlib.util,json
root=Path('C:/Users/NSDAA/.codex/worktrees/d4ff/CRYPTO');canon=Path('C:/Users/NSDAA/CRYPTO');coord=root/'.cache/market-data-recorder-20261124'
def module(name,path):
 s=importlib.util.spec_from_file_location(name,path);v=importlib.util.module_from_spec(s);s.loader.exec_module(v);return v
g=module('g',root/'.cache/p5-closure-20261123/checked_git_evidence.py');commit=module('c',canon/'_wf/codex-01a20b61/checked_commit.py')
before='97bd3d752ffd97a68c971750e651315f61df9ece';core='b6de3da30760ae695fe598418b95d9b6d1ca0b9f';core_source='8926b95b2fb7050586f5a258aeb3aec91a73b32b';cycle='72638511d7c0ecc3c495538a71401456e8b4b499';cycle_source='97a7f7cd9610d1dff7685cb1ce053d5b0fdfd274'
assert g.git(root,'rev-parse','HEAD')==before and g.git(root,'rev-parse','MERGE_HEAD')==core
assert not g.git(root,'diff','--name-only','--diff-filter=U') and not g.git(root,'diff',core_source,'--','src','tests','scripts')
base=canon/'.cache/integration/p5-continuity-20261124/writer-cost-baseline'
for suffix,digest in [('B','29a5d2d00713422b6199eee025da879e9953cb29e26737dc85a435fa7bbd72dd'),('NB','cab3c27b7a953a210b7cc1c3166798781e80cbc1f406fba0953d189359e729f9')]:
 p=base/('DIAG-P5-INITIAL-8926b9-'+suffix);assert json.loads((p/'archive.json').read_text())['sha256']==digest and json.loads((p/'cleanup.json').read_text())['removed']
native=json.loads((base/'DIAG-P5-INITIAL-8926b9-NB/cost-measured.json').read_text())
jobs=native['events'][0]['jobs'];assert len(jobs)==2 and [j['phase'] for j in jobs]==['TX1','TX2']
metrics=[{'phase':j['phase'],'remaining_s':j['calls']['start']['remaining_s'],'spans_ms':{name:{'wall':s['wall_ns_inclusive']/1e6,'cpu':None if s['thread_cpu_ns_inclusive'] is None else s['thread_cpu_ns_inclusive']/1e6,'completed':s['completed']} for name,s in j['spans'].items()}} for j in jobs]
loads=canon/'.cache/integration/p5-continuity-20261124/native-load-observations/DIAG-P5-INITIAL-8926b9-NB'
samples=[json.loads(p.read_text()) for p in sorted(loads.glob('[0-9][0-9][0-9]-*.json'))];assert len(samples)==17 and all(v['exit']==0 for v in samples)
area=canon/'.cache/integration/p5-continuity-20261124/current-source-union';area.mkdir(exist_ok=False)
(area/'native-initial-measured.json').write_text(json.dumps({'metrics':metrics,'load_samples':17,'scope':'DIAGNOSTIC_NOT_QUALIFYING','inclusive_nonadditive':True,'observer_overhead':'NOT_ISOLATED'},indent=2)+'\n',encoding='utf-8')
note=('- **P5-INITIAL-SYSTEM-COST-ACTUAL-TERMINAL-20261124:** Exact8926 diagnostics naturally RED: x8631.06s/runner33.5/archive29a5d2d0, native64.00s/runner68.2/archivecab3c27b; unchanged/officialownedcleanup/frozenremoved. Native initialSETTING_LEVERAGE TX1/TX2 startremaining5.928922/2.901205s under original6s, retainedworker2947.452/2966.873ms. Writeroperation2742.275/2770.801ms wall and2245.257/2285.509ms threadCPU; nested consume1187.792/1179.679ms, capture_source TWO625.747/623.963ms, publish_pending544.792/542.246ms, prepare_system34.026/37.331ms. These are hierarchical INCLUSIVE/nonadditive, overheadNOT_ISOLATED; no pureJSONCPU inference. Tinyconstructor-only Linux probe actualReservationLedger TypeAdapter2.0–4.1ms wall, archive63d7903e/GREENdiagnostic/ownedcleanup: ruled OUT as materialcost; no adaptercache change. Native still timesout TX2 beforefirstfill/protection; laterlifetime/config errorssecondary. Seventeen actualreadonly routerload samples saved; not causal attribution. Core8926 literal-only selforacle correction actualPG0/e48e/C0464 held; original44efREDa698 preserved. Normalcover/emergency/FULLmoney/fullgates/all18OPEN.\n\n')
def replace(text,prefix,value):
 lines=text.splitlines(keepends=True);ids=[i for i,line in enumerate(lines) if line.startswith(prefix)];assert len(ids)==1,(prefix,ids);lines[ids[0]]=value+'\n';return ''.join(lines)
def add(repo,text):
 p=repo/'docs/HANDOFF.md';raw=p.read_bytes();v=raw.decode('utf-8');assert text.split(':',1)[0] not in v;v=v.replace('# HANDOFF: current work\n\n','# HANDOFF: current work\n\n'+text,1);assert p.read_bytes()==raw;p.write_text(v,encoding='utf-8',newline='\n')
add(root,note)
commit.pipeline(root,'test: integrate initial SYSTEM measurements and actual native cost',['tests/unit/service/test_native_paper_fill_protection.py','docs/HANDOFF.md','docs/spec/mistakes-ledger.md'],'HEAD:claude/p5-path-merge',g.runner,expected_head=before)
core_head=g.git(root,'rev-parse','HEAD');assert not g.git(root,'diff',core_source,core_head,'--','src','tests','scripts')
for name in ('docs/HANDOFF.md','docs/spec/mistakes-ledger.md'):
 for label,ref in [('root',core_head),('incoming',cycle),('base',g.git(root,'merge-base',core_head,cycle))]:
  (area/(label+'-'+Path(name).name)).write_bytes(g.runner(['git','-C',str(root),'show',ref+':'+name]).stdout)
r=g.runner(['git','-C',str(root),'merge','--no-ff','--no-commit',cycle],check=False);(area/'merge.stdout.txt').write_bytes(r.stdout);(area/'merge.stderr.txt').write_bytes(r.stderr);assert r.returncode in (0,1)
conflicts=g.git(root,'diff','--name-only','--diff-filter=U').splitlines();assert all(p in ('docs/HANDOFF.md','docs/spec/mistakes-ledger.md') for p in conflicts),conflicts
for name in conflicts:
 for stage in (1,2,3):
  (area/(Path(name).name+'.stage'+str(stage))).write_bytes(g.runner(['git','-C',str(root),'show',':'+str(stage)+':'+name]).stdout)
plan={'before_core':before,'core_source':core_source,'core_merge':core_head,'cycle':cycle,'cycle_source':cycle_source,'conflicts':conflicts}
(area/'plan.json').write_text(json.dumps(plan,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'core_merge':core_head,'cycle_merge_exit':r.returncode,'conflicts':conflicts,'native_metrics':metrics}))
