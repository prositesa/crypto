from pathlib import Path
import json
import ast
import subprocess

R=Path('C:/Users/NSDAA/CRYPTO')
W=R/'.claude/worktrees/p5-native-async-publication'
Q=R/'.cache/p6-full-closure/native-execution-prerequisites-20261107/async-publication-seam-v1'
P=W/'tests/hardening/h5/rows/exec.json'
before=P.read_bytes(); rows=json.loads(before); old={x['id']:x for x in rows}
target=next(x for x in rows if x['id']=='M5-04')
needle='            port.begin_recovery(self)\n            try:\n                return await self._resume()\n'
replacement='            port.begin_recovery(self)\n            try:\n                reports = await self._resume()\n                if isinstance(port, AsyncNativeOrderMachinePort):\n                    await port.finish_recovery_async(self)\n                return reports\n'
for name in ('anchor','replacement'):
    assert target[name].count(needle)==1
    target[name]=target[name].replace(needle,replacement,1)
guard='        if self._submitted:\n            raise ExecEngineError("EXEC_RESUME_AFTER_SUBMIT")\n'
assert target['anchor'].count(guard)==2
assert target['replacement']==target['anchor'].replace(guard,'')
source=(W/'src/trader/execution/engine.py').read_text(encoding='utf-8')
assert source.count(target['anchor'])==1
prior_rows=json.loads(subprocess.check_output(['git','show','516f62fc7:tests/hardening/h5/rows/exec.json'],cwd=W))
assert len(rows)==len(prior_rows)
assert all(a==b for a,b in zip(prior_rows,rows) if a['id']!='M5-04')
assert P.read_bytes()==before
P.write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n',encoding='utf-8',newline='\n')
checks=[]
for path in sorted((W/'tests/hardening/h5/rows').glob('*.json')):
    for row in json.loads(path.read_text(encoding='utf-8')):
        module=W/'src'/Path(*row['module'].split('.')).with_suffix('.py')
        count=module.read_text(encoding='utf-8').count(row['anchor'])
        checks.append({'id':row['id'],'count':count})
(Q/'RECOVERY_ANCHOR_PREFLIGHT.json').write_text(json.dumps({'source':'current uncommitted successor of c9be3f993','all_anchors':checks,'only_M5_04_changed':True,'two_guard_only_inverse':True},indent=2)+'\n',encoding='utf-8')
assert len(checks)==222
bad=[x for x in checks if x['count']!=1]
assert not bad,bad
ast.parse(source)
print('222 anchors match exactly once; only M5-04 retargeted; only two guard removal payload')
