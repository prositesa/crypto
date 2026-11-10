"""FIRST whole gate on a doc carrier, with explicit unchanged preflight inputs."""
from pathlib import Path
import ast
import hashlib
import json
import os
import re
import stat
import subprocess
import sys

R=Path('C:/Users/NSDAA/CRYPTO')
assert len(sys.argv)==7
pg_rel,HEAD,TREE,evidence_rel,work_name,label=sys.argv[1:]
assert re.fullmatch('[0-9a-f]{40}',HEAD) and re.fullmatch('[0-9a-f]{40}',TREE)
assert re.fullmatch('[a-z0-9-]+',work_name) and re.fullmatch('[A-Z0-9-]+',label)
P=R/pg_rel
N=R/evidence_rel
F=R/'.claude/worktrees'/work_name
assert P.is_relative_to(R/'.cache/p6-full-closure') and N.is_relative_to(R/'.cache/p6-full-closure')
assert not N.exists() and not F.exists()
pg=json.loads((P/'RESULT.json').read_bytes())
assert pg['exit']==0 and pg['included_RAW_and_all_metadata_before_after_exact']
expected_count=pg['git_metadata_count']
assert expected_count==2487 and pg['protected_physical'] is None
env=dict(os.environ,GIT_OPTIONAL_LOCKS='0')
ga=['git','-c','core.fsmonitor=false']
delta=subprocess.check_output(ga+['diff','--name-only',pg['head'],HEAD],cwd=R,env=env).decode().splitlines()
assert delta==['docs/HANDOFF.md'],delta
T=R/'_wf/claude-85437152/pregate.py'
W=R/'_wf/claude-85437152/run_with_receipt.py'
TSHA='3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
WSHA='845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
PROTECTED='deploy/router/bootstrap.toml'
OID='007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha=lambda data:hashlib.sha256(data).hexdigest()
assert sha(T.read_bytes())==TSHA and sha(W.read_bytes())==WSHA
N.mkdir()
subprocess.run(ga+['worktree','add','--detach',str(F),HEAD],cwd=R,env=env,check=True,stdout=subprocess.DEVNULL)
source=ast.parse((R/'_wf/codex-01a187fc/run_current_source_pregate.py').read_text(encoding='utf-8'))
functions=[n for n in source.body if isinstance(n,ast.FunctionDef) and n.name in {'git','capture'}]
assert len(functions)==2
namespace=dict(globals())
exec(compile(ast.Module(body=functions,type_ignores=[]),'<same-public-source-capture>','exec'),namespace)
capture=namespace['capture']
before=capture()
pg_after=json.loads((P/'AFTER.json').read_bytes())
assert set(before['files'])==set(pg_after['files'])
assert all(row==pg_after['files'][name] for name,row in before['files'].items() if name!='docs/HANDOFF.md')
reuse={'preflight_head':pg['head'],'whole_gate_head':HEAD,'only_delta':delta,
       'all_other2486_public_RAW_and_Git_metadata_exact':True,
       'reason':'HANDOFF result only; no changed product/test/package/grant/config defining input',
       'affected_paths':pg['actual_affected_paths'],
       'prior_focused':'00a1893PASS1FAIL plus9f repaired1PASS; no fresh whole cohort claimed',
       'scope':'FIRST_AUTHORITATIVE_WHOLE_TOOLS_AND_COMPLETE_A_B_NOT_PHASE_ACCEPTANCE'}
for name,value in [('BEFORE.json',before),('PREFLIGHT_REUSE.json',reuse),('START.json',{'head':HEAD,'tree':TREE,'worktree':str(F),'label':label,'scope':reuse['scope']})]:
    (N/name).write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8')
print('CURRENT_WHOLE_GATE_RUNNING',HEAD,label,flush=True)
with (N/'OUTER.stdout.log').open('xb') as out,(N/'OUTER.stderr.log').open('xb') as err:
    child=subprocess.Popen([sys.executable,'-I','-B','-X','utf8',str(W),str(F),label,'gate','--label',label],cwd=R,env=env,stdout=out,stderr=err)
    (N/'PROCESS.json').write_text(json.dumps({'workflow_pid':os.getpid(),'receipt_pid':child.pid})+'\n',encoding='utf-8')
    code=child.wait()
after=capture()
(N/'AFTER.json').write_text(json.dumps(after,indent=2)+'\n',encoding='utf-8')
assert before==after and sha(T.read_bytes())==TSHA and sha(W.read_bytes())==WSHA
d={'head':HEAD,'tree':TREE,'label':label,'exit':code,'included_RAW_and_all_metadata_before_after_exact':True,'scope':reuse['scope'],'stdout_sha256':sha((N/'OUTER.stdout.log').read_bytes()),'stderr_sha256':sha((N/'OUTER.stderr.log').read_bytes()),'status':'TERMINAL_CHECK_ACTUAL_RECEIPT_AND_WHOLE_SUMMARY'}
(N/'OUTER_RESULT.json').write_text(json.dumps(d,indent=2)+'\n',encoding='utf-8')
print('CURRENT_WHOLE_GATE_TERMINAL',json.dumps(d),flush=True)
raise SystemExit(code)
