"""Current complete affected scope through the original formal receipt wrapper."""
from pathlib import Path
import ast
import hashlib
import json
import os
import stat
import subprocess
import sys

R = Path('C:/Users/NSDAA/CRYPTO')
E0 = R / '.cache/p6-full-closure/native-execution-prerequisites-20261107/native-contract-price-v1/handler-invalidation-remedy-v1/quality-copy-v1/http-cleanup-676-v1/anyio-winner-handoff-v1/maintenance-approved-v1/resolver-only-v1/native-transport-v3-6c8/after-r2-resolver-v1'
E = Path('\\\\?\\' + str(E0))
P = E / 'current-bounded-http-pregate-dfa'
pg_raw = (P / 'RESULT.json').read_bytes()
pg = json.loads(pg_raw)
HEAD, TREE, expected_count = pg['head'], pg['tree'], pg['git_metadata_count']
assert HEAD == 'dfa3288198fbfa5af57d5073b2556ab6e70ebbd7' and TREE == '0273fda2c3a09cebe4dd8f7582c7ee82c2417762' and expected_count == 2487
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
F = Path(pg['worktree'])
LABEL = 'PRE-HTTP-ANYIO-DFA-A'
N = E / LABEL
T = R / '_wf/claude-85437152/pregate.py'
TSHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
W = R / '_wf/claude-85437152/run_with_receipt.py'
WSHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
C = R / '_wf/codex-01a187fc/run_primary_current_source_pregate_2588_20261113.py'
CSHA = 'a8abbcfbd5a3ce1ab08c91324fc32d2f8b4617d6a6c38e5089410467cc2ea5b4'
PROTECTED = 'deploy/router/bootstrap.toml'
OID = '007735c8c2f6a76bc7e5788597dbf8b32228b47f'
sha = lambda raw: hashlib.sha256(raw).hexdigest()
env = dict(os.environ, GIT_OPTIONAL_LOCKS='0')
assert sha(C.read_bytes()) == CSHA and sha(W.read_bytes()) == WSHA
definitions = [node for node in ast.parse(C.read_text(encoding='utf-8')).body
               if isinstance(node, ast.FunctionDef) and node.name in {'git', 'capture'}]
assert len(definitions) == 2
exec(compile(ast.Module(body=definitions, type_ignores=[]), '<original-public-capture>', 'exec'))
before = capture()
assert before == json.loads((P / 'AFTER.json').read_bytes())
scope = pg['actual_affected_paths']
assert scope == ['tests/architecture', 'tests/contract/transport/test_lifecycle.py', 'tests/safebox/gate/test_si5c_system.py', 'tests/unit/scaffold/test_linux_gate.py', 'tests/unit/scaffold/test_linux_gate_router.py', 'tests/unit/scaffold/test_linux_gate_serial.py', 'tests/unit/scaffold/test_linux_si9_root_control.py', 'tests/unit/scaffold/test_lock.py', 'tests/unit/scaffold/test_root_namespace_view.py']
for name in scope:
    files = [name] if name.endswith('.py') else [s for s in before['files'] if s.startswith(name + '/') and s.endswith('.py')]
    assert files
    for filename in files:
        assert filename != PROTECTED
        for node in ast.walk(ast.parse((F / filename).read_text(encoding='utf-8'))):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == 'parametrize' and node.args:
                try: names = ast.literal_eval(node.args[0])
                except (ValueError, TypeError): continue
                names = names.split(',') if isinstance(names, str) else names
                assert all(n.strip() != 'request' for n in names)
assert not N.exists() and not (F / '.cache/linux-gate' / LABEL).exists()
N.mkdir()
command = ['pytest', '--leg', 'A', '--label', LABEL, '--', *scope]
(N / 'BEFORE.json').write_text(json.dumps(before, indent=2) + '\n', encoding='utf-8')
(N / 'START.json').write_text(json.dumps({'head':HEAD, 'tree':TREE, 'worktree':str(F), 'label':LABEL,
    'command':command, 'actual_affected_paths':scope, 'scope':'CURRENT_FULL_AFFECTED_NO_DIAGNOSTIC_OR_BASE_OVERRIDE',
    'pregate_result_sha256':sha(pg_raw), 'wrapper_sha256':WSHA, 'no_reserved_literal_request':True},indent=2)+'\n',encoding='utf-8')
with (N / 'OUTER.stdout.log').open('xb') as out, (N / 'OUTER.stderr.log').open('xb') as err:
    child = subprocess.Popen([sys.executable,'-I','-B','-X','utf8',str(W),str(F),LABEL,*command],cwd=R,env=env,stdout=out,stderr=err)
    (N / 'PROCESS.json').write_text(json.dumps({'workflow_pid':os.getpid(),'wrapper_pid':child.pid}),encoding='utf-8')
    print('CURRENT_FULL_AFFECTED_RUNNING', LABEL, child.pid, flush=True)
    code = child.wait()
after = capture()
exact = before == after and sha(C.read_bytes()) == CSHA and sha(W.read_bytes()) == WSHA
(N / 'AFTER.json').write_text(json.dumps(after,indent=2)+'\n',encoding='utf-8')
result = {'head':HEAD,'label':LABEL,'exit':code,'included_RAW_and_all_metadata_before_after_exact':exact,
          'scope':'CURRENT_FULL_AFFECTED_NO_DIAGNOSTIC_OR_BASE_OVERRIDE',
          'stdout_sha256':sha((N/'OUTER.stdout.log').read_bytes()),'stderr_sha256':sha((N/'OUTER.stderr.log').read_bytes())}
(N / 'OUTER_RESULT.json').write_text(json.dumps(result,indent=2)+'\n',encoding='utf-8')
print(json.dumps(result),flush=True)
print((N / 'OUTER.stdout.log').read_text(encoding='utf-8')[-2500:],flush=True)
assert exact
raise SystemExit(code)
