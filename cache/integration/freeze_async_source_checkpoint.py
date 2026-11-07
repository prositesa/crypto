from pathlib import Path
import ast
import subprocess
import json
R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1'
files=['src/trader/execution/engine.py','src/trader/execution/tools.py','src/trader/execution/system.py','tests/unit/execution/test_async_native_publication.py','tests/unit/execution/test_async_slice_lifecycle.py','tests/hardening/h5/rows/exec.json','docs/HANDOFF.md']
cases=0
for name in files[3:5]:
    tree=ast.parse((W/name).read_text(encoding='utf-8'))
    for node in tree.body:
        if not isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) or not node.name.startswith('test_'):continue
        count=1
        for dec in node.decorator_list:
            if isinstance(dec,ast.Call) and isinstance(dec.func,ast.Attribute) and dec.func.attr=='parametrize':
                names=ast.literal_eval(dec.args[0]); names=names.split(',') if isinstance(names,str) else names
                assert 'request' not in [x.strip() for x in names]
                values=ast.literal_eval(dec.args[1]); assert isinstance(values,(list,tuple)); count*=len(values)
        cases+=count
assert cases==14,cases
subprocess.run(['C:/Python314/python.exe','-I','-B','-X','utf8',str(R/'.cache/integration/qualify_async_recovery_mutation_v2.py')],cwd=R,check=True)
p=W/'docs/HANDOFF.md';old=p.read_bytes();lines=old.decode('utf-8').splitlines()
status=('SOURCE CANDIDATE, native UNRUN: actual optional async TX1/TX2/SYSTEM/slice open/commit/release/END waits authored in three original execution files; current fourteen new literal cases in two whole files, old engine/tools/protection tests unchanged. Ruff/format/strictmypy5 GREEN (SOURCE_TEST_STATICS_V5.txt). Async commit consumes same-Task original receipt internally; Engine never repeats commit. Actual post-await K3/current original deadlines, partial-capability refusal and scoped recovery finish before logical end implemented; no new Writer/threadpool/riskmath/LIVEguard change. Original commit/release predicates shared once; exact222 current anchors match once. Only exec.json M5-04 retarget preserves exact two-guard-only fault and E14R-R12 only adds await to the same original whole-NOT_SENT-branch deletion; other rows/killer nodes exact. Reviewed516f dependency ordinary-integrated8e316; original whole1305P19F and failed/affected23PASS retained separately. Actual source native PAPER receiver remains UID scope, not qualified by synthetic async fixture. NEXT frozen actual14new+concretelyaffected legacy/real mutation controls, one integrated review then actual currentfullgates/ARM/MAIN/factory/phase5/6 OPEN. All preparation/static failures saved, no native launched before completepreflight.')
for i,line in enumerate(lines):
    if line.startswith('- **ROOT native async publication seam CURRENT:**'):lines[i]='- **ROOT native async publication seam CURRENT:** '+status
    if line.startswith('| Native async publication seam |'):lines[i]='| Native async publication seam | Root01a187fc / win-naji | '+status+' |'
assert p.read_bytes()==old;p.write_text('\n'.join(lines)+'\n',encoding='utf-8',newline='\n')
(Q/'LITERAL_NEW14_SOURCE_PREFLIGHT.json').write_text(json.dumps({'new_cases':cases,'native':'UNRUN','source_scope':files[:-1]},indent=2)+'\n',encoding='utf-8')
for a in [['git','diff','--check'],['git','add','--',*files],['git','commit','-m','feat: await native publication and scoped slice cleanup before execution effects'],['git','push','origin','HEAD']]:subprocess.run(a,cwd=W,check=True)
assert not subprocess.check_output(['git','status','--porcelain'],cwd=W)
print(subprocess.check_output(['git','rev-parse','HEAD'],cwd=W,text=True).strip())
