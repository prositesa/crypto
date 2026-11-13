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
E = R / '.cache/p6-full-closure/canary-context-current-20261113'
P = E / 'repair-pregate'
pg_raw = (P / 'RESULT.json').read_bytes()
pg = json.loads(pg_raw)
HEAD, TREE, expected_count = pg['head'], pg['tree'], pg['git_metadata_count']
assert HEAD == '39018634e7c2e29489bbeeec6dab952ed214f5ed'
assert pg['exit'] == 0 and pg['included_RAW_and_all_metadata_before_after_exact']
F = Path(pg['worktree'])
LABEL = 'PRE-P6-CANARY-CURRENT-A'
N = E / LABEL
T = R / '_wf/claude-85437152/pregate.py'
TSHA = '3da9edf5b6d2d97064aad9a93ee663cfe420ef5da864555a432aeb31927206d7'
W = R / '_wf/claude-85437152/run_with_receipt.py'
WSHA = '845695485b40e79b69cfa258260bb698f6058bab58610603cee364f03132d3db'
C = R / '_wf/codex-01a187fc/run_primary_current_source_pregate_2584_20261113.py'
CSHA = 'cf392f219dc57ec3591b8093fd7973cfc4c6de2944cb7a882da14e153608f25e'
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
assert scope == ['tests/architecture', 'tests/integration/brain/test_core_runner_loopback.py', 'tests/unit/brain/test_account_context_cleanup.py', 'tests/unit/brain/test_account_operation_current_rpc.py', 'tests/unit/brain/test_account_operation_journal.py', 'tests/unit/brain/test_admin.py', 'tests/unit/brain/test_admin_account_rules.py', 'tests/unit/brain/test_admin_accounts.py', 'tests/unit/brain/test_canary_context_current.py', 'tests/unit/brain/test_cycle.py', 'tests/unit/brain/test_cycle_repair.py', 'tests/unit/brain/test_invocation_runtime.py', 'tests/unit/brain/test_link_server.py', 'tests/unit/brain/test_pool_runtime.py', 'tests/unit/brain/test_runtime.py', 'tests/unit/brain/test_status_cancel_cleanup_lifetime.py', 'tests/unit/service']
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
